"""Gate 7 fixture tests: vintage merge, tombstones, replay, backfill, schema drift."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from claims_vintage import classify_batch, replay, schema_drift  # noqa: E402
from load_snowflake import schema_drift as loader_schema_drift  # noqa: E402


def row(claim_id, row_hash, paid=100):
    return {"claim_record_id": claim_id, "row_hash": row_hash, "total_net_paid_usd": paid}


class VintageMerge(unittest.TestCase):
    def test_insert_update_no_op_delete(self):
        previous = [row(1, "a"), row(2, "b"), row(3, "c")]
        incoming = [row(1, "a"), row(2, "b2", 250), row(4, "d")]
        events = classify_batch(previous, incoming, "20270101T000000Z")
        by_id = {e["claim_record_id"]: e["change_type"] for e in events}
        self.assertEqual(by_id, {1: "no_op", 2: "update", 4: "insert", 3: "delete"})
        tombstone = next(e for e in events if e["claim_record_id"] == 3)
        self.assertTrue(tombstone["is_tombstone"])

    def test_replay_same_batch_is_no_op(self):
        batch = ("20270101T000000Z", [row(1, "a"), row(2, "b")])
        history, current = replay([batch, batch])
        self.assertEqual(len(history), 2)
        self.assertEqual(sorted(current), [1, 2])

    def test_backfill_out_of_order_applies_in_vintage_order(self):
        newer = ("20270201T000000Z", [row(1, "a2", 200)])
        older = ("20270101T000000Z", [row(1, "a"), row(2, "b")])
        history, current = replay([newer, older])
        self.assertEqual([e["change_type"] for e in history], ["insert", "insert", "update", "delete"])
        self.assertEqual(sorted(current), [1])
        self.assertEqual(current[1]["total_net_paid_usd"], 200)

    def test_duplicate_id_in_batch_fails(self):
        with self.assertRaises(ValueError):
            classify_batch([], [row(1, "a"), row(1, "a")], "b1")


class SchemaDrift(unittest.TestCase):
    def test_added_column_appends(self):
        drift = schema_drift({"id": "bigint"}, {"id": "bigint", "new_field": "varchar"})
        self.assertEqual(drift["added"], ["new_field"])
        self.assertEqual(drift["action"], "append")

    def test_removed_column_is_kept_and_loads(self):
        drift = schema_drift({"id": "bigint", "old": "varchar"}, {"id": "bigint"})
        self.assertEqual(drift["removed"], ["old"])
        self.assertEqual(drift["action"], "load")

    def test_type_change_quarantines(self):
        drift = schema_drift({"amount": "double"}, {"amount": "varchar"})
        self.assertEqual(drift["action"], "quarantine")
        self.assertEqual(drift["type_changes"], {"amount": ("double", "varchar")})

    def test_loader_drift_ignores_load_columns_and_snowflake_type_names(self):
        existing = [("ID", "NUMBER"), ("POLICYCOUNT", "NUMBER"), ("ASOFDATE", "TIMESTAMP_NTZ"), ("LOAD_BATCH_ID", "TEXT")]
        incoming = [("id", "bigint"), ("policyCount", "integer"), ("asOfDate", "timestamp_ntz"), ("extra", "varchar")]
        drift = loader_schema_drift(existing, incoming)
        self.assertEqual(drift["added"], [("extra", "varchar")])
        self.assertEqual(drift["removed"], [])
        self.assertEqual(drift["type_changes"], {})


if __name__ == "__main__":
    unittest.main()
