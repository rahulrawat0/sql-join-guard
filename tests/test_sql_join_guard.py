import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sql_join_guard import analyze  # noqa: E402
from sql_join_guard.cli import main  # noqa: E402


def rules(sql):
    return [f.rule for f in analyze(sql)]


class TestAnalyzer(unittest.TestCase):
    def test_left_join_cancelled_by_where(self):
        sql = ("SELECT u.name, o.total FROM users u "
               "LEFT JOIN orders o ON o.user_id = u.id "
               "WHERE o.status = 'paid'")
        self.assertIn("SJ001", rules(sql))

    def test_left_join_condition_in_on_is_clean(self):
        sql = ("SELECT u.name, o.total FROM users u "
               "LEFT JOIN orders o ON o.user_id = u.id AND o.status = 'paid'")
        self.assertEqual([], rules(sql))

    def test_left_join_anti_join_is_clean(self):
        sql = ("SELECT u.name FROM users u "
               "LEFT JOIN orders o ON o.user_id = u.id WHERE o.id IS NULL")
        self.assertNotIn("SJ001", rules(sql))

    def test_left_join_or_is_null_guard_is_clean(self):
        sql = ("SELECT u.name FROM users u LEFT JOIN orders o "
               "ON o.user_id = u.id WHERE o.status = 'paid' OR o.id IS NULL")
        self.assertNotIn("SJ001", rules(sql))

    def test_join_without_on_is_error(self):
        self.assertIn("SJ002", rules("SELECT a.id FROM a JOIN b WHERE a.id = 1"))

    def test_cross_and_natural_join_warn(self):
        self.assertIn("SJ004", rules("SELECT a.id FROM a CROSS JOIN b"))
        self.assertIn("SJ003", rules("SELECT a.id FROM a NATURAL JOIN b"))

    def test_comma_join_warns_but_function_commas_do_not(self):
        self.assertIn("SJ005", rules(
            "SELECT a.id FROM a, b WHERE a.id = b.a_id"))
        self.assertNotIn("SJ005", rules(
            "SELECT COALESCE(a.x, 0) FROM a JOIN b ON b.a_id = a.id"))

    def test_select_star_and_distinct_with_join(self):
        found = rules("SELECT DISTINCT * FROM a JOIN b ON b.a_id = a.id")
        self.assertIn("SJ006", found)
        self.assertIn("SJ007", found)

    def test_or_and_non_equality_and_self_compare_in_on(self):
        self.assertIn("SJ008", rules(
            "SELECT a.id FROM a JOIN b ON b.a_id = a.id OR b.x = a.x"))
        self.assertIn("SJ009", rules(
            "SELECT a.id FROM a JOIN b ON b.a_id <> a.id"))
        self.assertIn("SJ011", rules(
            "SELECT a.id FROM a JOIN b ON a.id = a.id"))

    def test_on_1_equals_1(self):
        self.assertIn("SJ010", rules("SELECT a.id FROM a JOIN b ON 1 = 1"))

    def test_strings_and_comments_are_ignored(self):
        sql = ("SELECT a.note FROM a JOIN b ON b.a_id = a.id "
               "WHERE a.note = 'LEFT JOIN x WHERE x.y = 1' -- JOIN c\n")
        self.assertEqual([], rules(sql))

    def test_clean_inner_join(self):
        sql = ("SELECT u.name, COUNT(o.id) FROM users u "
               "JOIN orders o ON o.user_id = u.id GROUP BY u.name")
        self.assertEqual([], rules(sql))

    def test_line_numbers(self):
        sql = "SELECT u.name\nFROM users u\nLEFT JOIN orders o ON o.user_id = u.id\nWHERE o.status = 'paid'"
        finding = [f for f in analyze(sql) if f.rule == "SJ001"][0]
        self.assertEqual(4, finding.line)


class TestCli(unittest.TestCase):
    def test_exit_codes(self):
        bad = "SELECT u.id FROM users u LEFT JOIN orders o ON o.user_id = u.id WHERE o.status = 'x'"
        warn = "SELECT a.id FROM a CROSS JOIN b"
        clean = "SELECT a.id FROM a JOIN b ON b.a_id = a.id"
        self.assertEqual(1, main([bad]))
        self.assertEqual(0, main([warn]))
        self.assertEqual(1, main(["--strict", warn]))
        self.assertEqual(0, main([clean]))

    def test_json_output_via_module(self):
        root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            [sys.executable, "-m", "sql_join_guard.cli", "--json",
             "SELECT a.id FROM a JOIN b"],
            capture_output=True, text=True,
            env={"PYTHONPATH": str(root / "src"), "PATH": "/usr/bin:/bin"},
        )
        data = json.loads(proc.stdout)
        self.assertEqual("SJ002", data[0]["rule"])


if __name__ == "__main__":
    unittest.main()
