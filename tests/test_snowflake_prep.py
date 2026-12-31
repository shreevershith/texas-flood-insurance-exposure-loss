"""Checks of the Snowflake preparation that need no account. Needs the CI fixture build (dbt/target/ci.duckdb).

    python tests/test_snowflake_prep.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from load_snowflake import load_action, statements, totals_sql  # noqa: E402
from parity_check import MART_KEYS, compare, compare_table, read_duckdb, report  # noqa: E402
from run_gate4 import MARTS  # noqa: E402

CI_DB = ROOT / "dbt" / "target" / "ci.duckdb"
STATE = "agg_state_year_exposure_loss"


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = staticmethod(read_duckdb(CI_DB))

    def changed(self, column, change):
        """Compare the state mart with a copy whose first non-null value of one column is changed."""
        columns, rows = self.read(STATE)
        i = columns.index(column)
        n = next(n for n, row in enumerate(rows) if row[i] is not None)
        copy = [list(row) for row in rows]
        copy[n][i] = change(copy[n][i])
        return compare_table(STATE, (columns, rows), (columns, copy))["problems"]

    def test_every_mart_is_compared(self):
        self.assertEqual(set(MART_KEYS), set(MARTS))

    def test_fixture_build_matches_itself(self):
        results = compare(self.read, self.read)
        self.assertEqual([r["table"] for r in results], list(MART_KEYS))
        self.assertEqual([p for r in results for p in r["problems"]], [])
        self.assertIn("PASS: 9 of 9", report(results, "a", "b"))

    def test_amount_within_tolerance_passes_and_beyond_fails(self):
        self.assertEqual(self.changed("earned_premium_proxy_a_usd", lambda v: float(v) + 0.005), [])
        self.assertTrue(self.changed("earned_premium_proxy_a_usd", lambda v: float(v) + 0.02))

    def test_ratio_and_count_differences_fail(self):
        self.assertTrue(self.changed("loss_ratio_proxy", lambda v: v + 0.00001))
        self.assertTrue(self.changed("claim_count", lambda v: v + 1))
        self.assertTrue(self.changed("loss_ratio_proxy", lambda v: None))

    def test_missing_row_fails(self):
        columns, rows = self.read(STATE)
        problems = compare_table(STATE, (columns, rows), (columns, rows[1:]))["problems"]
        self.assertTrue(any("keys only in reference" in p for p in problems))


class Load(unittest.TestCase):
    def test_batch_state(self):
        self.assertEqual(load_action(0, 10), "load")
        self.assertEqual(load_action(10, 10), "skip")
        with self.assertRaises(SystemExit):
            load_action(9, 10)

    def test_totals_check_as_of_range(self):
        self.assertIn("min(asOfDate), max(asOfDate)", totals_sql("claims"))

    def test_row_hash_excludes_id(self):
        info = {"dataset": "claims", "run": "r1", "extract_at": "2026-01-01T00:00:00+00:00"}
        sql = statements(info, [("id", "bigint"), ("dateOfLoss", "date")])
        self.assertIn("array_construct(dateOfLoss)", sql["stamp"])
        self.assertIn("load_batch_id = 'r1'", sql["stamp"])


if __name__ == "__main__":
    unittest.main()
