"""Pure planning and verification logic for the Texas Flood Airflow DAG.

Airflow imports live in airflow/dags/texas_flood_monthly.py. This module has no
Airflow dependency so CI can test the rules without installing Airflow.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH_ID_RE = re.compile(r"^\d{8}T\d{6}Z$")
MODES = {"monthly", "replay", "backfill", "test"}


def batch_id_for_logical_date(value):
    """Deterministic immutable batch id for a monthly logical date."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if isinstance(value, datetime):
        value = value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return value.strftime("%Y%m%dT%H%M%SZ")
    if isinstance(value, date):
        return value.strftime("%Y%m%dT000000Z")
    raise TypeError("logical date must be a date, datetime, or ISO string")


def validate_batch_id(value, field):
    if not value or not BATCH_ID_RE.match(str(value)):
        raise ValueError(f"{field} must look like 20270101T000000Z, got {value!r}")
    return str(value)


def make_plan(logical_date, params=None, manifest=None):
    """Resolve one DAG run into explicit, idempotent batch and publish choices."""
    params = dict(params or {})
    mode = str(params.get("mode", "monthly")).lower()
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}, got {mode!r}")
    logical_batch = batch_id_for_logical_date(logical_date)
    canonical = (manifest or {}).get("canonical", {})
    if mode == "test":
        policies = params.get("policies_batch_id") or canonical.get("policies")
        claims = params.get("claims_batch_id") or canonical.get("claims")
        publish = False
        extract = False
        load = False
    elif mode in {"replay", "backfill"}:
        policies = params.get("policies_batch_id") or logical_batch
        claims = params.get("claims_batch_id") or logical_batch
        publish = bool(params.get("publish", False))
        extract = bool(params.get("extract", mode == "backfill"))
        load = bool(params.get("load", True))
    else:
        policies = params.get("policies_batch_id") or logical_batch
        claims = params.get("claims_batch_id") or logical_batch
        publish = bool(params.get("publish", True))
        extract = bool(params.get("extract", True))
        load = bool(params.get("load", True))
    if mode == "backfill" and publish and not params.get("allow_publish_backfill"):
        raise ValueError("backfill publish is blocked; set allow_publish_backfill=true only for a reviewed correction")
    return {
        "mode": mode,
        "logical_date": str(logical_date),
        "logical_batch_id": logical_batch,
        "policies_batch_id": validate_batch_id(policies, "policies_batch_id"),
        "claims_batch_id": validate_batch_id(claims, "claims_batch_id"),
        "extract": extract,
        "load": load,
        "publish": publish,
        "candidate_target": params.get("candidate_target", "snowflake_dev"),
        "prod_target": params.get("prod_target", "snowflake_prod"),
        "candidate_database": params.get("candidate_database", "TEXAS_FLOOD_DEV"),
        "prod_database": params.get("prod_database", "TEXAS_FLOOD"),
    }


def freshness_status(max_as_of, today=None, warn_days=60, error_days=90):
    if isinstance(max_as_of, str):
        max_as_of = datetime.fromisoformat(max_as_of.replace("Z", "+00:00")).date()
    elif isinstance(max_as_of, datetime):
        max_as_of = max_as_of.date()
    today = today or datetime.now(timezone.utc).date()
    age = (today - max_as_of).days
    status = "error" if age > error_days else "warn" if age > warn_days else "pass"
    return {"max_as_of_date": max_as_of.isoformat(), "age_days": age, "status": status,
            "warn_after_days": warn_days, "error_after_days": error_days}


def verify_manifest_entry(entry, today=None):
    """Verify one manifest batch summary. Raises ValueError with quarantine reason."""
    problems = []
    if not entry:
        raise ValueError("batch is missing from docs/manifest.json")
    rows = entry.get("rows")
    if not isinstance(rows, int) or rows <= 0:
        problems.append(f"rows must be a positive integer, got {rows!r}")
    for field in ("api_count_before", "api_count_after"):
        if entry.get(field) != rows:
            problems.append(f"{field} {entry.get(field)!r} does not equal rows {rows!r}")
    if entry.get("dataset_last_refresh_before") != entry.get("dataset_last_refresh_after"):
        problems.append("dataset refresh changed during extract")
    if not isinstance(entry.get("file_count"), int) or entry["file_count"] <= 0:
        problems.append(f"file_count must be positive, got {entry.get('file_count')!r}")
    fresh = None
    if entry.get("max_asOfDate"):
        fresh = freshness_status(entry["max_asOfDate"], today=today)
        if fresh["status"] == "error":
            problems.append(f"freshness error: max_asOfDate {fresh['max_as_of_date']} is {fresh['age_days']} days old")
    else:
        problems.append("max_asOfDate is missing")
    if problems:
        raise ValueError("; ".join(problems))
    return {"dataset": entry.get("dataset"), "run_id": entry.get("run_id"), "rows": rows,
            "file_count": entry["file_count"], "freshness": fresh, "status": "pass"}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_local_batch(root, dataset, batch_id):
    """Verify journal checksums when raw files are present. Missing raw is a quarantine reason."""
    folder = Path(root) / "data_raw" / batch_id / dataset
    journal = Path(root) / "data_raw" / batch_id / f"{dataset}.journal.jsonl"
    if not folder.exists() or not journal.exists():
        raise ValueError(f"raw batch files or journal missing for {dataset} {batch_id}")
    entries = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
    if not entries:
        raise ValueError(f"journal is empty for {dataset} {batch_id}")
    rows = 0
    for entry in entries:
        path = folder / entry["file"]
        if not path.exists():
            raise ValueError(f"missing raw page {path}")
        if sha256_file(path) != entry["sha256"]:
            raise ValueError(f"checksum mismatch for {path}")
        rows += int(entry["rows"])
    stray = sorted(p.name for p in folder.glob("*.parquet")) != sorted(e["file"] for e in entries)
    if stray:
        raise ValueError(f"raw folder has stray or missing parquet files for {dataset} {batch_id}")
    return {"dataset": dataset, "batch_id": batch_id, "files": len(entries), "rows": rows, "status": "pass"}


def quarantine_record(plan, dataset, reason, root=ROOT):
    record = {
        "quarantined_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": dataset,
        "batch_id": plan[f"{dataset}_batch_id"],
        "mode": plan["mode"],
        "logical_date": plan["logical_date"],
        "reason": str(reason),
        "action": "batch not loaded or published; previous canonical publication stays in place",
    }
    folder = Path(root) / "data_quarantine" / plan["logical_batch_id"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{dataset}.json"
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"path": str(path), **record}


def dbt_vars(plan):
    return json.dumps({"policies_batch": plan["policies_batch_id"],
                       "claims_batch": plan["claims_batch_id"]}, separators=(",", ":"))


def publish_marker(plan, checks, root=ROOT):
    record = {
        "published_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": plan["mode"],
        "logical_date": plan["logical_date"],
        "policies_batch_id": plan["policies_batch_id"],
        "claims_batch_id": plan["claims_batch_id"],
        "prod_target": plan["prod_target"],
        "checks": checks,
        "canonical_pointer": "promote docs/manifest.json and dbt vars in a reviewed commit after this marker",
    }
    folder = Path(root) / "data_profile" / "airflow_publish"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{plan['logical_batch_id']}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return {"path": str(path), **record}
