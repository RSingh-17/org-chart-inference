"""Cheap-first LLM fallback for unparsed job titles.

Runs *after* the rule-based TitleParser (`src/orgchart/silver/title_parser.py`).
Only sends distinct (job_title, department) pairs where `title_status == 'ok'`
and either `function` or `rank` is missing, caches responses on disk, and
validates outputs against the exact enums from `dbt/seeds/*.csv`.
"""
from __future__ import annotations

import csv
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

from .title_parser import Parsed, TitleParser

SEEDS = Path(__file__).resolve().parents[3] / "dbt" / "seeds"
VALID_CONFIDENCES = {"high", "medium", "low"}
DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}
# Approximate USD per 1M tokens (input, output) for pre-flight cost estimates.
PRICING_PER_M = {
    "gemini": (0.15, 0.60),
    "openai": (0.15, 0.60),
    "anthropic": (0.80, 4.00),
}


def load_allowed_functions(seeds_dir: Path = SEEDS) -> list[str]:
    """Return sorted allowed function names from the dbt mapping seeds."""
    names = {"Executive"}
    for fname in ("function_keywords.csv", "department_map.csv"):
        with open(seeds_dir / fname, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                val = (row.get("function_name") or "").strip()
                if val:
                    names.add(val)
    return sorted(names)


@dataclass(frozen=True)
class FallbackCandidate:
    """A unique unparsed (job_title, department) pair eligible for LLM fallback."""

    job_title: str
    department: str
    row_count: int
    rule_parsed: Parsed

    @property
    def cache_key(self) -> str:
        return f"{self.job_title.strip().lower()}||{self.department.strip().lower()}"


def collect_candidates(
    rows: Iterable[dict], parser: Optional[TitleParser] = None
) -> list[FallbackCandidate]:
    """Deduplicate (job_title, department) pairs where rules left function or rank NULL."""
    tp = parser or TitleParser()
    counts: dict[tuple[str, str], int] = {}
    for row in rows:
        key = (row.get("job_title") or "", row.get("department") or "")
        counts[key] = counts.get(key, 0) + 1

    out: list[FallbackCandidate] = []
    for (jt, dept), count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        parsed = tp.parse(jt, dept)
        if parsed.title_status != "ok":
            continue
        if parsed.function is None or parsed.rank is None:
            out.append(FallbackCandidate(jt, dept, count, parsed))
    return out


def build_prompt(
    batch: list[FallbackCandidate], allowed_functions: list[str]
) -> str:
    """Build a strict JSON-only prompt for a batch of unparsed titles."""
    items = [
        {"idx": i, "job_title": c.job_title, "department": c.department}
        for i, c in enumerate(batch)
    ]
    return (
        "You normalise messy corporate job titles into a fixed schema.\n"
        f"Allowed function values: {json.dumps(allowed_functions)} or null.\n"
        "Allowed rank_level values: integer 0..7 "
        "(0=CEO/MD, 1=C-level, 2=VP/Head, 3=Director, 4=Manager, 5=Lead/Staff/Principal, 6=IC, 7=Junior/Associate/Intern) "
        "or null if uncertain.\n"
        "Allowed confidence values: 'high', 'medium', 'low'.\n"
        "Never guess when the title is vague or ambiguous; return null instead.\n"
        "Return ONLY a JSON array of objects with keys: "
        "idx, function, rank_level, confidence, reason.\n"
        f"Inputs:\n{json.dumps(items, ensure_ascii=False)}"
    )


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def validate_record(rec: dict, allowed_functions: set[str]) -> Optional[dict]:
    """Validate and normalise a single LLM output dict; return None if invalid."""
    if not isinstance(rec, dict):
        return None
    fn = rec.get("function")
    if fn is not None and fn not in allowed_functions:
        fn = None

    rk = rec.get("rank_level")
    if isinstance(rk, bool) or (rk is not None and not isinstance(rk, int)):
        rk = None
    if rk is not None and not (0 <= rk <= 7):
        rk = None

    conf = str(rec.get("confidence") or "low").lower()
    if conf not in VALID_CONFIDENCES:
        conf = "low"

    return {
        "function": fn,
        "rank_level": rk,
        "confidence": conf,
        "reason": str(rec.get("reason") or "")[:160],
    }


def _http_post_json(url: str, headers: dict[str, str], payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LLM API error {exc.code}: {body[:300]}") from exc


def call_provider(provider: str, prompt: str, model: Optional[str] = None) -> str:
    """Call Gemini, OpenAI, or Anthropic REST API using stdlib urllib."""
    mdl = model or DEFAULT_MODELS[provider]
    if provider == "gemini":
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
        data = _http_post_json(
            url,
            {},
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
            },
        )
        return data["candidates"][0]["content"]["parts"][0]["text"]

    if provider == "openai":
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        data = _http_post_json(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {key}"},
            {
                "model": mdl,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        return data["choices"][0]["message"]["content"]

    if provider == "anthropic":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set.")
        data = _http_post_json(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": mdl,
                "max_tokens": 2048,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        return data["content"][0]["text"]

    raise ValueError(f"Unsupported provider: {provider}")


def load_cache(cache_path: Path) -> dict[str, dict]:
    if not cache_path.exists():
        return {}
    return json.loads(cache_path.read_text(encoding="utf-8"))


def save_cache(cache_path: Path, cache: dict[str, dict]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")


def estimate_cost(
    uncached: list[FallbackCandidate],
    provider: str,
    batch_size: int = 25,
) -> dict:
    """Estimate token usage and USD cost before calling an LLM API."""
    if not uncached:
        return {"batches": 0, "input_tokens": 0, "output_tokens": 0, "estimated_usd": 0.0}
    batches = (len(uncached) + batch_size - 1) // batch_size
    input_tokens = batches * 240 + len(uncached) * 18
    output_tokens = len(uncached) * 36
    in_rate, out_rate = PRICING_PER_M.get(provider, (0.50, 1.50))
    usd = (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000
    return {
        "batches": batches,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_usd": round(usd, 5),
    }


def run_fallback(
    candidates: list[FallbackCandidate],
    cache: dict[str, dict],
    allowed_functions: list[str],
    caller: Callable[[str], str],
    batch_size: int = 25,
) -> tuple[dict[str, dict], int]:
    """Resolve uncached candidates via `caller` in batches and update `cache`."""
    allowed_set = set(allowed_functions)
    uncached = [c for c in candidates if c.cache_key not in cache]
    calls = 0
    for start in range(0, len(uncached), batch_size):
        batch = uncached[start : start + batch_size]
        raw = caller(build_prompt(batch, allowed_functions))
        calls += 1
        parsed_list = json.loads(_strip_json_fences(raw))
        if not isinstance(parsed_list, list):
            raise ValueError("LLM response must be a JSON array")
        by_idx = {item.get("idx"): item for item in parsed_list if isinstance(item, dict)}
        for idx, cand in enumerate(batch):
            valid = validate_record(by_idx.get(idx) or {}, allowed_set)
            if valid is not None:
                cache[cand.cache_key] = valid
    return cache, calls


def merge_with_rules(rule_parsed: Parsed, llm_entry: Optional[dict]) -> Parsed:
    """Combine rule-based Parsed output with a cached LLM fallback entry (rules win)."""
    if not llm_entry or rule_parsed.title_status != "ok":
        return rule_parsed
    fn = rule_parsed.function
    fn_src = rule_parsed.function_source
    if fn is None and llm_entry.get("function") and llm_entry.get("confidence") in ("high", "medium"):
        fn = llm_entry["function"]
        fn_src = "llm_fallback"

    rk = rule_parsed.rank
    rk_conf = rule_parsed.rank_confidence
    if rk is None and llm_entry.get("rank_level") is not None and llm_entry.get("confidence") in ("high", "medium"):
        rk = llm_entry["rank_level"]
        rk_conf = llm_entry["confidence"]

    return Parsed(
        title_status=rule_parsed.title_status,
        function=fn,
        function_source=fn_src,
        rank=rk,
        rank_confidence=rk_conf,
        exec_code=rule_parsed.exec_code,
        flags=list(rule_parsed.flags),
    )


def write_overrides_csv(
    candidates: list[FallbackCandidate],
    cache: dict[str, dict],
    out_csv: Path,
) -> int:
    """Export cached LLM predictions as a dbt-ready CSV seed / override table."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["job_title", "department", "function_name", "rank_level", "confidence", "reason"])
        for c in candidates:
            entry = cache.get(c.cache_key)
            if not entry or (entry.get("function") is None and entry.get("rank_level") is None):
                continue
            w.writerow([
                c.job_title,
                c.department,
                entry.get("function") or "",
                "" if entry.get("rank_level") is None else entry["rank_level"],
                entry.get("confidence") or "low",
                entry.get("reason") or "",
            ])
            written += 1
    return written
