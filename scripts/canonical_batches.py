"""Verify every batch, compare the two claims batches, and name the canonical ones in docs/manifest.json."""
import json
from concurrent.futures import ThreadPoolExecutor

import duckdb

from load_duckdb import parquet_glob, require_raw
from extract_openfema import DATASETS, ROOT, WORKERS, count, partitions, register, sha256, whole_filter

MANIFEST = ROOT / "docs" / "manifest.json"


def load(path):
    return json.loads((ROOT / path).read_text())


def pages(run, name, batch):
    folder = ROOT / "data_raw" / run / name
    files = [f for p in batch["partitions"] for f in p["files"]]
    bad = [f["file"] for f in files if sha256(folder / f["file"]) != f["sha256"]]
    if bad or sorted(p.name for p in folder.glob("*")) != sorted(f["file"] for f in files):
        raise SystemExit(f"{run}/{name}: files do not match the recorded checksums: {bad[:5]}")
    return parquet_glob(run, name)


def claim_stats(con, glob):
    src = f"read_parquet('{glob}', union_by_name=true)"
    total = con.execute(f"""select count(*), count(distinct id),
        sum(netBuildingPaymentAmount::decimal(18,2)), sum(netContentsPaymentAmount::decimal(18,2)),
        sum(netIccPaymentAmount::decimal(18,2)) from {src}""").fetchone()
    months = dict(con.execute(f"select strftime(dateOfLoss, '%Y-%m'), count(*) from {src} group by 1").fetchall())
    keys = ["rows", "distinct_id", "net_building", "net_contents", "net_icc"]
    return {k: (str(v) if i > 1 else v) for i, (k, v) in enumerate(zip(keys, total))}, months


def main():
    require_raw()
    manifest = json.loads(MANIFEST.read_text())
    day0 = load("docs/day0_manifest.json")
    run0 = day0["run_id"]
    for name in ("policies", "claims"):
        d = day0["datasets"][name]
        summary = {k: d[k] for k in ("rows", "api_count_before", "api_count_after", "file_count", "max_asOfDate",
                                     "dataset_last_refresh_before", "dataset_last_refresh_after")}
        register(name, run0, "docs/day0_manifest.json", summary)
    manifest = json.loads(MANIFEST.read_text())
    new = {b["dataset"]: b for b in manifest["batches"] if b["run_id"] != run0}

    con = duckdb.connect()
    old_glob = pages(run0, "claims", day0["datasets"]["claims"])
    batch = load(new["claims"]["manifest"])
    new_glob = pages(new["claims"]["run_id"], "claims", batch)
    old, old_months = claim_stats(con, old_glob)
    cur, cur_months = claim_stats(con, new_glob)
    a, b = (f"(select * from read_parquet('{g}', union_by_name=true))" for g in (old_glob, new_glob))
    only_old = con.execute(f"select count(*) from (select * from {a} except all select * from {b})").fetchone()[0]
    only_new = con.execute(f"select count(*) from (select * from {b} except all select * from {a})").fetchone()[0]
    month_diff = sorted(m for m in set(old_months) | set(cur_months) if old_months.get(m) != cur_months.get(m))
    comparison = {
        "old_run": run0, "new_run": new["claims"]["run_id"], "old": old, "new": cur,
        "months_old": len(old_months), "months_new": len(cur_months), "month_differences": month_diff,
        "full_rows_only_in_old": only_old, "full_rows_only_in_new": only_new,
    }
    comparison["match"] = old == cur and not month_diff

    canonical = {"policies": run0, "claims": new["claims"]["run_id"] if comparison["match"] else run0}
    cfg = DATASETS["policies_pre2014"]
    info = new.get("policies_pre2014")
    # Query the API again, independently of any counts taken during extraction.
    asked = list(partitions(cfg, info["run_id"] if info else run0))
    with ThreadPoolExecutor(WORKERS) as pool:
        windows = dict(zip([label for label, _ in asked], pool.map(lambda p: count(cfg["entity"], p[1]), asked)))
    api = sum(windows.values())
    recon = {"filter": whole_filter(cfg), "api_count": api, "windows": len(windows),
             "windows_with_rows": {k: v for k, v in windows.items() if v}}
    if info:
        batch = load(info["manifest"])
        glob = pages(info["run_id"], "policies_pre2014", batch)
        rows, ids = con.execute(f"select count(*), count(distinct id) from read_parquet('{glob}', union_by_name=true)").fetchone()
        got = {p["partition"]: p["rows"] for p in batch["partitions"]}
        recon.update(rows=rows, distinct_id=ids, match=api == rows == ids and windows == got)
        canonical["policies_pre2014"] = info["run_id"]
    else:
        recon.update(rows=0, match=api == 0)
    manifest["pre2014_reconciliation"] = recon
    if not recon["match"]:
        raise SystemExit(f"pre-2014 supplement missing or does not reconcile: {recon}")
    manifest["canonical"] = canonical
    manifest["claims_batch_comparison"] = comparison
    MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n", newline="\n")
    print(json.dumps({"canonical": canonical, "claims": comparison,
                      "pre2014": recon}, indent=1))
    if not comparison["match"]:
        raise SystemExit("claims batches differ: old batch stays canonical")


if __name__ == "__main__":
    main()
