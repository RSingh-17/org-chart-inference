"""Grade the rule-based title parser against the hidden ground truth.

    PYTHONPATH=src python3 scripts/eval_title_parser.py data/full [--errors N]

The parser never sees truth/; this script is the only place the two are joined.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from orgchart.silver.title_parser import TitleParser


def read(p):
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pct(a, b):
    return f"{100 * a / b:5.1f}%" if b else "  n/a"


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "data/full")
    n_err = int(sys.argv[sys.argv.index("--errors") + 1]) if "--errors" in sys.argv else 0
    emp = read(root / "bronze" / "employees.csv")
    truth = {r["person_id"]: r for r in read(root / "truth" / "people.csv")}
    noise = {r["company_id"]: r["noise_level"] for r in read(root / "truth" / "companies.csv")}

    tp = TitleParser()
    rows = []
    for e in emp:
        p = tp.parse(e["job_title"], e["department"])
        t = truth[e["person_id"]]
        rows.append((e, p, t))

    def block(name, subset):
        n = len(subset)
        f_cov = [r for r in subset if r[1].function]
        f_ok = [r for r in f_cov if r[1].function == r[2]["true_function"]]
        r_cov = [r for r in subset if r[1].rank is not None]
        r_ok = [r for r in r_cov if r[1].rank == int(r[2]["true_rank"])]
        r_w1 = [r for r in r_cov if abs(r[1].rank - int(r[2]["true_rank"])) <= 1]
        print(f"{name:<22} n={n:>7} | function: coverage {pct(len(f_cov), n)} accuracy {pct(len(f_ok), len(f_cov))}"
              f" | rank: coverage {pct(len(r_cov), n)} exact {pct(len(r_ok), len(r_cov))} within-1 {pct(len(r_w1), len(r_cov))}")

    print("== Overall ==")
    block("all people", rows)
    print("\n== By company noise level ==")
    for lvl in ("low", "medium", "high"):
        block(lvl, [r for r in rows if noise[r[0]["company_id"]] == lvl])
    print("\n== By source system ==")
    for s in sorted({r[0]["source_system"] for r in rows}):
        block(s, [r for r in rows if r[0]["source_system"] == s])
    print("\n== By title status ==")
    for st in ("ok", "vague", "missing"):
        block(st, [r for r in rows if r[1].title_status == st])
    print("\n== By function evidence ==")
    for src in ("agree", "title_only", "dept_only", "title_over_dept", "exec_title", "none"):
        block(src, [r for r in rows if r[1].function_source == src])

    # confidently wrong = wrong function while both signals agree or title alone decides
    conf = [r for r in rows if r[1].function_source in ("agree", "title_only", "exec_title")]
    wrong = [r for r in conf if r[1].function != r[2]["true_function"]]
    print(f"\nConfidently-wrong functions (agree/title_only/exec): {len(wrong)} of {len(conf)} = {pct(len(wrong), len(conf))}")

    fn_conf = Counter((r[2]["true_function"], r[1].function) for r in rows if r[1].function and r[1].function != r[2]["true_function"])
    print("\nTop function confusions (true -> predicted):")
    for (a, b), c in fn_conf.most_common(8):
        print(f"  {a:<18} -> {b:<18} {c}")
    rk_conf = Counter((int(r[2]["true_rank"]), r[1].rank) for r in rows if r[1].rank is not None and r[1].rank != int(r[2]["true_rank"]))
    print("\nTop rank confusions (true -> predicted):")
    for (a, b), c in rk_conf.most_common(10):
        print(f"  {a} -> {b}   {c}")

    if n_err:
        print(f"\nSample of function errors:")
        bad = [r for r in rows if r[1].function and r[1].function != r[2]["true_function"]][:n_err]
        for e, p, t in bad:
            print(f"  title={e['job_title']!r:44} dept={e['department']!r:16} true={t['true_function']:<16} got={p.function} ({p.function_source})")
        print(f"\nSample of rank errors:")
        bad = [r for r in rows if r[1].rank is not None and r[1].rank != int(r[2]["true_rank"])][:n_err]
        for e, p, t in bad:
            print(f"  title={e['job_title']!r:44} true_rank={t['true_rank']} got={p.rank} ({p.rank_confidence})  clean={t['clean_title']!r}")


if __name__ == "__main__":
    main()
