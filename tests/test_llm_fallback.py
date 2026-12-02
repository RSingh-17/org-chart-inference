import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from orgchart.silver.llm_fallback import (  # noqa: E402
    collect_candidates,
    estimate_cost,
    load_allowed_functions,
    load_cache,
    merge_with_rules,
    run_fallback,
    save_cache,
    validate_record,
    write_overrides_csv,
)
from orgchart.silver.title_parser import TitleParser  # noqa: E402


class LlmFallbackTests(unittest.TestCase):
    def test_collect_candidates_filters_vague_missing_and_already_parsed(self):
        rows = [
            {"job_title": "Software Engineer", "department": "Engineering"},     # fully parsed
            {"job_title": "Consultant", "department": ""},                     # vague -> skip
            {"job_title": "Unknown", "department": ""},                        # missing -> skip
            {"job_title": "Platform Enging Manager", "department": ""},        # ok, missing function
            {"job_title": "Platform Enging Manager", "department": ""},        # duplicate
        ]
        cands = collect_candidates(rows)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].job_title, "Platform Enging Manager")
        self.assertEqual(cands[0].row_count, 2)
        self.assertIsNone(cands[0].rule_parsed.function)
        self.assertEqual(cands[0].rule_parsed.rank, 4)

    def test_validate_record_rejects_hallucinated_values(self):
        allowed = set(load_allowed_functions())
        bad = validate_record(
            {"function": "MagicDept", "rank_level": 99, "confidence": "HIGH", "reason": "test"},
            allowed,
        )
        self.assertIsNone(bad["function"])
        self.assertIsNone(bad["rank_level"])
        self.assertEqual(bad["confidence"], "high")

        good = validate_record(
            {"function": "Engineering", "rank_level": 4, "confidence": "medium", "reason": "Enging -> Engineering"},
            allowed,
        )
        self.assertEqual(good["function"], "Engineering")
        self.assertEqual(good["rank_level"], 4)
        self.assertEqual(good["confidence"], "medium")

    def test_run_fallback_caches_and_skips_repeat_calls(self):
        rows = [
            {"job_title": "Platform Enging Manager", "department": ""},
            {"job_title": "Systems Admn", "department": ""},
        ]
        cands = collect_candidates(rows)
        allowed = load_allowed_functions()
        calls = 0

        def fake_caller(prompt: str) -> str:
            nonlocal calls
            calls += 1
            return "```json\n" + json.dumps([
                {"idx": 0, "function": "Engineering", "rank_level": 4, "confidence": "high", "reason": "typo"},
                {"idx": 1, "function": "IT", "rank_level": 6, "confidence": "high", "reason": "admn"},
            ]) + "\n```"

        cache, count = run_fallback(cands, {}, allowed, fake_caller, batch_size=10)
        self.assertEqual(count, 1)
        self.assertEqual(calls, 1)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cache.json"
            save_cache(p, cache)
            reloaded = load_cache(p)
            _, count2 = run_fallback(cands, reloaded, allowed, fake_caller, batch_size=10)
            self.assertEqual(count2, 0)

            out_csv = Path(tmp) / "overrides.csv"
            written = write_overrides_csv(cands, reloaded, out_csv)
            self.assertEqual(written, 2)
            with out_csv.open(newline="", encoding="utf-8") as f:
                exported = list(csv.DictReader(f))
            self.assertEqual(len(exported), 2)
            self.assertEqual(exported[0]["function_name"], "Engineering")

    def test_merge_with_rules_never_overrides_rules_or_low_confidence(self):
        tp = TitleParser()
        rule_ok = tp.parse("Software Engineer", "Engineering")
        merged = merge_with_rules(rule_ok, {"function": "Sales", "rank_level": 2, "confidence": "high"})
        self.assertEqual(merged.function, "Engineering")
        self.assertEqual(merged.rank, 6)

        rule_gap = tp.parse("Platform Enging Manager", "")
        merged_low = merge_with_rules(rule_gap, {"function": "Engineering", "rank_level": 4, "confidence": "low"})
        self.assertIsNone(merged_low.function)

        merged_hi = merge_with_rules(rule_gap, {"function": "Engineering", "rank_level": 4, "confidence": "high"})
        self.assertEqual(merged_hi.function, "Engineering")
        self.assertEqual(merged_hi.function_source, "llm_fallback")

    def test_estimate_cost_returns_nonzero_for_uncached(self):
        cands = collect_candidates([{"job_title": "Platform Enging Manager", "department": ""}])
        est = estimate_cost(cands, "gemini")
        self.assertEqual(est["batches"], 1)
        self.assertGreater(est["estimated_usd"], 0.0)


if __name__ == "__main__":
    unittest.main()
