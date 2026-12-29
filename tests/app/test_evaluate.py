import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import evaluate  # noqa: E402


class EvaluateTest(unittest.TestCase):
    def write(self, text):
        folder = Path(tempfile.mkdtemp())
        (folder / "library.yml").write_text(text)
        return folder

    def test_checks(self):
        turn = {"user": "q", "expect": ["28 days"], "never": "S1002", "expect_any": ["renew", "extend"]}
        self.assertEqual(evaluate.problems(turn, "Keep it 28 DAYS, then renew."), [])
        self.assertEqual(len(evaluate.problems(turn, "Ask S1002")), 3)

    def test_files_are_checked(self):
        good = evaluate.load(self.write("- name: a\n  turns:\n    - {user: hi, expect: hello}\n"))
        self.assertEqual((good[0]["topic"], good[0]["student"]), ("library", "S1001"))
        for bad in ("- turns: []\n", "- name: a\n", "- name: a\n  turns:\n    - {user: hi}\n",
                    "- name: a\n  turns:\n    - {user: hi, expects: hello}\n"):
            with self.assertRaises(ValueError):
                evaluate.load(self.write(bad))

    def test_report_counts(self):
        turn = {"user": "q", "reply": "a", "seconds": 2.0, "failed": []}
        results = [{"name": "x", "topic": "t", "passed": True, "turns": [turn]},
                   {"name": "y", "topic": "t", "passed": False, "turns": [{**turn, "failed": ["missing: z"]}]}]
        text = evaluate.report(results, "local")
        self.assertIn("1 of 2 conversations passed (50%)", text)
        self.assertIn("missing: z", text)


if __name__ == "__main__":
    unittest.main()
