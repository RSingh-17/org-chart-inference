"""Rule-level tests for the title parser. Each case documents a rule from docs/mapping-notes.md."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from orgchart.silver.title_parser import TitleParser  # noqa: E402


class TitleParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = TitleParser()

    def check(self, title, dept, function, rank, source=None):
        r = self.p.parse(title, dept)
        self.assertEqual((r.function, r.rank), (function, rank), f"{title!r}/{dept!r} -> {r}")
        if source:
            self.assertEqual(r.function_source, source)

    def test_abbreviations_and_flags(self):
        self.check("Sr. Dir - Data Eng (Interim)", "Data", "Data", 3, "agree")
        self.assertIn("interim", self.p.parse("Sr. Dir - Data Eng (Interim)", "Data").flags)

    def test_vice_president_is_not_president(self):
        self.check("VP of Sales", "", "Sales", 2)

    def test_longest_phrase_wins(self):
        self.check("Product Designer, Product", "", "Design", 6)
        self.check("Product Marketing Specialist", "", "Marketing", 6)
        self.check("IT Support Specialist", "IT", "IT", 6)

    def test_most_senior_rank_wins(self):
        self.check("Senior Director, Legal", "Legal", "Legal", 3)
        self.check("Senior Manager, Finance", "", "Finance", 4)

    def test_typos_are_repaired_when_unique(self):
        self.check("Manger, Finance", "", "Finance", 4)
        self.check("Cief Technology Officer", "", "Executive", 1)

    def test_head_without_of(self):
        self.check("Head - Sales", "", "Sales", 2)

    def test_network_engineer_is_it(self):
        self.check("Network Eng.", "IT Ops", "IT", 6)

    def test_parentheses_do_not_change_function(self):
        self.check("Software Engineer (Product)", "", "Engineering", 6)

    def test_missing_and_vague_titles_return_null(self):
        r = self.p.parse("N/A", "")
        self.assertEqual((r.title_status, r.function, r.rank), ("missing", None, None))
        r = self.p.parse("Consultant", "")
        self.assertEqual((r.title_status, r.function, r.rank), ("vague", None, None))

    def test_department_is_second_opinion_only(self):
        r = self.p.parse("Consultant", "Sales")
        self.assertEqual((r.function, r.function_source, r.rank), ("Sales", "dept_only", None))
        r = self.p.parse("Team Lead, Support", "CS")
        self.assertEqual((r.function, r.function_source), ("Support", "title_over_dept"))

    def test_ambiguous_manager_roles_are_low_confidence(self):
        r = self.p.parse("Customer Success Manager", "")
        self.assertEqual((r.rank, r.rank_confidence), (6, "low"))


if __name__ == "__main__":
    unittest.main()
