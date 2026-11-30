"""Run with:  PYTHONPATH=src python -m unittest discover -s tests -v   (or pytest)"""
import csv
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from orgchart.generator.build import generate  # noqa: E402
from validate_dataset import validate  # noqa: E402


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "d"
        generate(8, seed=11, out=cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_deterministic_for_same_seed(self):
        with tempfile.TemporaryDirectory() as t:
            other = Path(t) / "d"
            generate(8, seed=11, out=other)
            for rel in ["bronze/employees.csv", "truth/edges.csv", "truth/people.csv"]:
                self.assertEqual(_hash(self.out / rel), _hash(other / rel), rel)

    def test_different_seed_differs(self):
        with tempfile.TemporaryDirectory() as t:
            other = Path(t) / "d"
            generate(8, seed=12, out=other)
            self.assertNotEqual(_hash(self.out / "bronze/employees.csv"), _hash(other / "bronze/employees.csv"))

    def test_structural_invariants(self):
        res = validate(self.out, min_companies=8)
        self.assertEqual(res["errors"], [])

    def test_every_company_has_at_least_100_employees(self):
        res = validate(self.out, min_companies=8)
        self.assertGreaterEqual(res["stats"]["employees_per_company"]["min"], 100)

    def test_bronze_does_not_leak_truth(self):
        with open(self.out / "bronze/employees.csv", newline="", encoding="utf-8") as f:
            cols = set(next(csv.reader(f)))
        for bad in ("true_manager_id", "true_rank", "true_function", "clean_title", "resolvable", "archetype"):
            self.assertNotIn(bad, cols)

    def test_row_order_does_not_reveal_ceo(self):
        with open(self.out / "bronze/employees.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        with open(self.out / "truth/people.csv", newline="", encoding="utf-8") as f:
            kind = {r["person_id"]: r["true_kind"] for r in csv.DictReader(f)}
        first = {}
        for r in rows:
            first.setdefault(r["company_id"], r["person_id"])
        ceo_first = sum(1 for p in first.values() if kind[p] == "ceo")
        self.assertLessEqual(ceo_first, 3)  # 8 companies; chance level is ~0

    def test_unresolvable_edges_are_flagged_with_a_reason(self):
        with open(self.out / "truth/edges.csv", newline="", encoding="utf-8") as f:
            for e in csv.DictReader(f):
                if e["resolvable"] == "0":
                    self.assertIn(e["unresolvable_reason"], {"manager_not_in_data", "no_function_signal"})
                    if e["unresolvable_reason"] == "manager_not_in_data":
                        self.assertEqual(e["true_manager_id"], "")


if __name__ == "__main__":
    unittest.main()
