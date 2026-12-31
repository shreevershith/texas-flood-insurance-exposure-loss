"""Reconcile the raw claims extract with the API, and record the 503 and resume in the manifest.

Exits non-zero on any mismatch. Run after the extract, before reading profile results.
"""
import csv
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import duckdb

from extract_openfema import DATASETS, PAGE, ROOT, WORKERS, count, partitions
from load_duckdb import require_raw


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def resume_incident(raw, files):
    """Describe the failure and resume from the run logs. None if this run never resumed."""
    failed_log, resume_log = raw / "extract.log", raw / "extract_resume.log"
    if not (failed_log.exists() and resume_log.exists()):
        return None
    # The failed run wrote no manifest, so reused pages have file times but no earlier checksum.
    resume_start = os.stat(resume_log).st_ctime
    reused = [p for p in files if p.stat().st_mtime < resume_start]
    fetched = [p for p in files if p.stat().st_mtime >= resume_start]
    month_of = lambda p: p.name.rsplit("_", 1)[0]
    error = [line for line in failed_log.read_text(errors="ignore").splitlines() if "HTTPError" in line][-1]
    return {
        "dataset": "claims",
        "error": error.strip(),
        "failed_at_utc": utc(failed_log.stat().st_mtime),
        "resumed_at_utc": utc(resume_start),
        "reused_pages": len(reused),
        "pages_fetched_after_resume": [p.name for p in fetched],
        "resume_point": {m: "continued after page " + max(p.name for p in reused if month_of(p) == m)
                         if any(month_of(p) == m for p in reused) else "month had no pages; fetched from the start"
                         for m in sorted({month_of(p) for p in fetched})},
        "reused_page_validation": "Each reused page was parsed and its rows and max id read; each month total "
                                  "had to equal the API count or the run failed. No checksum from the failed run exists.",
    }


def main():
    require_raw()
    path = ROOT / "docs" / "day0_manifest.json"
    manifest = json.loads(path.read_text())
    claims = manifest["datasets"]["claims"]
    cfg = DATASETS["claims"]
    raw = ROOT / "data_raw"
    folder = raw / manifest["run_id"] / "claims"
    files = sorted(folder.glob("*.parquet"))
    glob = str(folder / "*.parquet").replace("'", "''")

    con = duckdb.connect()
    con.execute(f"create view c as select * from read_parquet('{glob}', union_by_name=true, filename=true)")
    rows, distinct_ids, null_ids, min_id, max_id = con.execute(
        "select count(*), count(distinct id), count(*) - count(id), min(id), max(id) from c"
    ).fetchone()
    duplicate_ids = con.execute("select count(*) from (select id from c group by id having count(*) > 1)").fetchone()[0]

    api_total = count(cfg["entity"], claims["filter"])
    parts = list(partitions(cfg, manifest["run_id"]))
    with ThreadPoolExecutor(WORKERS) as pool:
        api_by_month = dict(zip([p[0] for p in parts], pool.map(lambda p: count(cfg["entity"], p[1]), parts)))
    tail = parts[-1][0]
    loaded = dict(con.execute(
        f"select case when dateOfLoss >= date '{tail[:7]}-01' then '{tail}' else strftime(dateOfLoss, '%Y-%m') end, count(*) "
        "from c group by 1"
    ).fetchall())
    months = [(m, loaded.get(m, 0), api_by_month.get(m, 0)) for m in sorted(set(loaded) | set(api_by_month))]
    bad_months = [m for m in months if m[1] != m[2]]
    with open(ROOT / "data_profile" / "claims_reconciliation_by_month.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["loss_month", "extracted_rows", "api_count", "match"])
        out.writerows((m, a, b, a == b) for m, a, b in months)

    # Page integrity: within a month, every page but the last is full and id ranges do not overlap.
    pages = con.execute("select parse_filename(filename), count(*), min(id), max(id) from c group by 1 order by 1").fetchall()
    bad_pages = []
    for prev, cur in zip(pages, pages[1:]):
        if prev[0].rsplit("_", 1)[0] == cur[0].rsplit("_", 1)[0] and (prev[1] != PAGE or cur[2] <= prev[3]):
            bad_pages.append(cur[0])

    incident = resume_incident(raw, files) if manifest["resumed"] else None
    manifest["incidents"] = [incident] if incident else []
    result = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "api_count": api_total, "extracted_rows": rows, "distinct_ids": distinct_ids,
        "duplicate_ids": duplicate_ids, "null_ids": null_ids, "min_id": min_id, "max_id": max_id,
        "months_checked": len(months), "month_mismatches": bad_months, "page_integrity_failures": bad_pages,
    }
    result["passed"] = (api_total == rows == distinct_ids == claims["rows"] == sum(m[2] for m in months)
                        and not (duplicate_ids or null_ids or bad_months or bad_pages))
    claims["reconciliation"] = result
    path.write_text(json.dumps(manifest, indent=1))
    print(json.dumps({"reconciliation": result, "incident": incident}, indent=1))
    if not result["passed"]:
        raise SystemExit("MISMATCH: do not draw profiling conclusions")


if __name__ == "__main__":
    main()
