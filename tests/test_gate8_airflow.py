"""Gate 8 tests: pipeline rules without Airflow, DAG structure when Airflow exists."""
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from orchestration.texas_flood_pipeline import (  # noqa: E402
    batch_id_for_logical_date,
    freshness_status,
    make_plan,
    publish_marker,
    quarantine_record,
    verify_local_batch,
    verify_manifest_entry,
)

MANIFEST = {"canonical": {"policies": "20261231T014602Z", "claims": "20261231T023714Z"}}


class PlanRules(unittest.TestCase):
    def test_monthly_batch_id_is_deterministic(self):
        self.assertEqual(batch_id_for_logical_date("2027-02-01T00:00:00+00:00"), "20270201T000000Z")
        plan = make_plan("2027-02-01T00:00:00+00:00", {}, MANIFEST)
        self.assertEqual(plan["policies_batch_id"], "20270201T000000Z")
        self.assertTrue(plan["publish"])

    def test_test_mode_never_extracts_loads_or_publishes(self):
        plan = make_plan("2026-12-01T00:00:00+00:00", {"mode": "test", "publish": True}, MANIFEST)
        self.assertFalse(plan["extract"])
        self.assertFalse(plan["load"])
        self.assertFalse(plan["publish"])
        self.assertEqual(plan["claims_batch_id"], "20261231T023714Z")

    def test_replay_uses_explicit_batches_and_no_publish_by_default(self):
        plan = make_plan("2027-01-01T00:00:00+00:00",
                         {"mode": "replay", "policies_batch_id": "20261231T014602Z",
                          "claims_batch_id": "20261231T023714Z"}, MANIFEST)
        self.assertFalse(plan["publish"])
        self.assertTrue(plan["load"])

    def test_backfill_publish_needs_review_flag(self):
        with self.assertRaises(ValueError):
            make_plan("2026-11-01T00:00:00+00:00", {"mode": "backfill", "publish": True}, MANIFEST)
        plan = make_plan("2026-11-01T00:00:00+00:00",
                         {"mode": "backfill", "publish": True, "allow_publish_backfill": True}, MANIFEST)
        self.assertTrue(plan["publish"])


class VerificationRules(unittest.TestCase):
    def entry(self, **overrides):
        base = {"dataset": "claims", "run_id": "20261231T023714Z", "rows": 10,
                "api_count_before": 10, "api_count_after": 10, "file_count": 1,
                "max_asOfDate": "2026-11-16 00:00:00",
                "dataset_last_refresh_before": "x", "dataset_last_refresh_after": "x"}
        base.update(overrides)
        return base

    def test_manifest_entry_passes_and_freshness_warns(self):
        result = verify_manifest_entry(self.entry(), today=date(2026, 12, 31))
        self.assertEqual(result["status"], "pass")
        self.assertEqual(freshness_status("2026-11-16", today=date(2027, 1, 20))["status"], "warn")

    def test_count_mismatch_quarantines(self):
        with self.assertRaises(ValueError):
            verify_manifest_entry(self.entry(api_count_after=11), today=date(2026, 12, 31))

    def test_stale_batch_quarantines(self):
        with self.assertRaises(ValueError):
            verify_manifest_entry(self.entry(), today=date(2027, 3, 1))

    def test_local_checksum_verification_and_quarantine_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "data_raw" / "20270101T000000Z" / "claims"
            folder.mkdir(parents=True)
            page = folder / "2026-01_0000.parquet"
            page.write_bytes(b"fixture")
            journal = root / "data_raw" / "20270101T000000Z" / "claims.journal.jsonl"
            journal.write_text(json.dumps({
                "file": page.name, "rows": 3,
                "sha256": hashlib.sha256(b"fixture").hexdigest()}) + "\n")
            self.assertEqual(verify_local_batch(root, "claims", "20270101T000000Z")["rows"], 3)
            page.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_local_batch(root, "claims", "20270101T000000Z")
            plan = make_plan("2027-01-01T00:00:00+00:00", {}, MANIFEST)
            record = quarantine_record(plan, "claims", "checksum mismatch", root=root)
            self.assertTrue(Path(record["path"]).exists())

    def test_publish_marker_is_atomic_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = make_plan("2027-01-01T00:00:00+00:00", {}, MANIFEST)
            marker = publish_marker(plan, {"parity": "pass"}, root=Path(tmp))
            self.assertTrue(Path(marker["path"]).exists())
            self.assertEqual(marker["checks"]["parity"], "pass")


class DagStructure(unittest.TestCase):
    def test_dag_structure_when_airflow_installed(self):
        try:
            from airflow.models import DagBag
        except ImportError:
            self.skipTest("Airflow not installed in this venv")
        bag = DagBag(dag_folder=str(ROOT / "airflow" / "dags"), include_examples=False)
        self.assertEqual(bag.import_errors, {})
        dag = bag.dags["texas_flood_monthly"]
        self.assertFalse(dag.catchup)
        self.assertEqual(dag.max_active_runs, 1)
        self.assertEqual(str(dag.schedule_interval), "0 6 2 * *")
        task_ids = {t.task_id for t in dag.tasks}
        for expected in ("resolve_plan", "extract_policies", "extract_claims", "verify_batches",
                         "dbt_reference_build", "load_dev_policies", "dbt_dev_build", "dbt_dev_freshness",
                         "dbt_dev_snapshot", "parity_gate", "load_prod_policies",
                         "dbt_prod_build", "publish_marker", "final_report"):
            self.assertIn(expected, task_ids)
        self.assertEqual(dag.get_task("extract_policies").retries, 3)
        self.assertTrue(dag.get_task("extract_policies").retry_exponential_backoff)
        self.assertIn("parity_gate", dag.get_task("branch_publish").upstream_task_ids)
        self.assertIn("dbt_prod_snapshot", dag.get_task("publish_marker").upstream_task_ids)


if __name__ == "__main__":
    unittest.main()
