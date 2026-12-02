"""Run the cheap-first LLM fallback for unparsed titles (dry-run by default).

Examples:
    # Preview unparsed distinct pairs + estimated token cost (no API call):
    PYTHONPATH=src python3 scripts/llm_title_fallback.py data/full --dry-run

    # Call Gemini on uncached pairs, save cache, export dbt-ready CSV, and grade vs truth:
    GEMINI_API_KEY=... PYTHONPATH=src python3 scripts/llm_title_fallback.py data/full \\
        --provider gemini --apply --export-csv work/llm_title_overrides.csv --eval

How it plugs into dbt (`dbt/models/silver/silver_title_parsed.sql`):
    Load `llm_title_overrides.csv` as a dbt seed (or Snowflake table), left-join on
    `(job_title, department)`, and COALESCE rule outputs with the LLM fallback when
    `confidence in ('high', 'medium')`, setting `function_source = 'llm_fallback'`.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from orgchart.silver.llm_fallback import (
    FallbackCandidate,
    call_provider,
    collect_candidates,
    estimate_cost,
    load_allowed_functions,
    load_cache,
    merge_with_rules,
    run_fallback,
    save_cache,
    write_overrides_csv,
)
from orgchart.silver.title_parser import TitleParser


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _evaluate(emp_rows: list[dict], truth_path: Path, cache: dict[str, dict]) -> None:
    truth = {r["person_id"]: r for r in _read_csv(truth_path)}
    tp = TitleParser()
    rule_ok = rule_cov = llm_ok = llm_cov = 0
    for r in emp_rows:
        p = tp.parse(r["job_title"], r["department"])
        t = truth[r["person_id"]]
        if p.function:
            rule_cov += 1
            rule_ok += int(p.function == t["true_function"])
        key = f"{(r['job_title'] or '').strip().lower()}||{(r['department'] or '').strip().lower()}"
        merged = merge_with_rules(p, cache.get(key))
        if merged.function:
            llm_cov += 1
            llm_ok += int(merged.function == t["true_function"])

    n = len(emp_rows)
    print("\n== Evaluation vs Truth ==")
    print(f"Rule-only  function: {rule_cov}/{n} ({100*rule_cov/n:.2f}% cov), {rule_ok}/{rule_cov} ({100*rule_ok/max(1,rule_cov):.2f}% acc)")
    print(f"Rules+LLM  function: {llm_cov}/{n} ({100*llm_cov/n:.2f}% cov), {llm_ok}/{llm_cov} ({100*llm_ok/max(1,llm_cov):.2f}% acc)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cheap-first LLM fallback for unparsed titles.")
    ap.add_argument("data_dir", nargs="?", default="data/full", help="Dataset root containing bronze/employees.csv")
    ap.add_argument("--provider", choices=("gemini", "openai", "anthropic"), default="gemini")
    ap.add_argument("--model", default=None, help="Override provider model name")
    ap.add_argument("--cache", default="work/llm_title_cache.json", help="Path to JSON response cache")
    ap.add_argument("--batch-size", type=int, default=25)
    ap.add_argument("--apply", action="store_true", help="Call LLM API for uncached titles (otherwise dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="Print cost estimate and sample candidates without API calls")
    ap.add_argument("--export-csv", default=None, help="Optional path to write dbt override CSV")
    ap.add_argument("--eval", action="store_true", help="Grade rules vs rules+LLM against truth/people.csv")
    args = ap.parse_args(argv)

    root = Path(args.data_dir)
    emp_path = root / "bronze" / "employees.csv"
    if not emp_path.exists():
        sys.exit(f"Missing {emp_path}")

    emp_rows = _read_csv(emp_path)
    candidates: list[FallbackCandidate] = collect_candidates(emp_rows)
    cache_path = Path(args.cache)
    cache = load_cache(cache_path)
    uncached = [c for c in candidates if c.cache_key not in cache]
    est = estimate_cost(uncached, args.provider, batch_size=args.batch_size)

    print(f"Total employee rows:         {len(emp_rows):,}")
    print(f"Eligible unparsed distinct:  {len(candidates):,} ({sum(c.row_count for c in candidates):,} rows)")
    print(f"Already cached:              {len(candidates) - len(uncached):,}")
    print(f"To query ({args.provider}):         {len(uncached):,} pairs in {est['batches']} batch(es)")
    print(f"Estimated cost:              ~${est['estimated_usd']:.5f} ({est['input_tokens']:,} in / {est['output_tokens']:,} out tokens)")

    if candidates:
        print("\nSample unparsed pairs:")
        for c in candidates[:8]:
            print(f"  [{c.row_count}x] title={c.job_title!r} dept={c.department!r} (rule rank={c.rule_parsed.rank})")

    if args.apply and not args.dry_run and uncached:
        allowed = load_allowed_functions()
        _, calls = run_fallback(
            candidates,
            cache,
            allowed,
            caller=lambda prompt: call_provider(args.provider, prompt, args.model),
            batch_size=args.batch_size,
        )
        save_cache(cache_path, cache)
        print(f"\nCompleted {calls} API call(s); saved cache to {cache_path}")
    elif not args.apply:
        print("\nDry run only (pass --apply with API key env var to query LLM).")

    if args.export_csv:
        n_written = write_overrides_csv(candidates, cache, Path(args.export_csv))
        print(f"Wrote {n_written} override row(s) to {args.export_csv}")

    if args.eval:
        truth_path = root / "truth" / "people.csv"
        if not truth_path.exists():
            sys.exit(f"Missing {truth_path}")
        _evaluate(emp_rows, truth_path, cache)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
