"""Extract one Texas NFIP batch from the OpenFEMA v3 API into immutable raw files.

    python scripts/extract_openfema.py claims
    python scripts/extract_openfema.py policies_pre2014
    python scripts/extract_openfema.py claims --resume RUN_ID

The data is partitioned by month of the filter date. Inside a month, pages are
keyset-paginated on `id` (id greater than the last id seen), so pagination is
deterministic. Each run writes to a new folder; nothing is ever overwritten.

Every page's SHA-256 is taken from the response bytes and appended to the run's
journal.jsonl as soon as the page lands. A resume verifies each page already on
disk against that journal before continuing from its last `id`.

The batch manifest goes to docs/batches/RUN_ID_<dataset>.json and is listed in
docs/manifest.json. The Day 0 batch is described by docs/day0_manifest.json.
"""
import argparse
import gzip
import hashlib
import json
import os
import platform
import stat
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
API = "https://www.fema.gov/api/open"
PAGE = 10000
WORKERS = 6
HEADERS = {"User-Agent": "openfema-profiler", "Accept-Encoding": "gzip"}
JOURNAL_LOCK = threading.Lock()

# start_year: first month window. end_year: stop there (no open tail).
# open_head: add one window for everything before start_year.
DATASETS = {
    "policies": {
        "entity": "NfipPolicies",
        "state": "propertyState eq 'TX'",
        "date": "policyEffectiveDate",
        "start_year": 2014,
    },
    "claims": {
        "entity": "NfipClaims",
        "state": "state eq 'TX'",
        "date": "dateOfLoss",
        "start_year": 2015,
    },
    # Terms that started before 2014 but were still running on or after 2015-01-01.
    "policies_pre2014": {
        "entity": "NfipPolicies",
        "state": "propertyState eq 'TX' and policyTerminationDate ge '2015-01-01T00:00:00.000Z'",
        "date": "policyEffectiveDate",
        "start_year": 2009,
        "end_year": 2014,
        "open_head": True,
    },
}


def get(path, **params):
    query = urllib.parse.urlencode(
        {"$" + k: v for k, v in params.items()}, quote_via=urllib.parse.quote, safe="'"
    )
    url = f"{API}/{path}?{query}"
    for attempt in range(10):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=600) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body
        except Exception:
            if attempt == 9:
                raise
            time.sleep(min(5 * 2**attempt, 120))


def count(entity, flt):
    return json.loads(get(f"v3/{entity}", filter=flt, top=1, count="true"))["metadata"]["count"]


def refresh_stamp(entity):
    rows = json.loads(get("v1/OpenFemaDataSets", filter=f"name eq '{entity}' and version eq 3"))
    return rows["OpenFemaDataSets"][0]["lastDataSetRefresh"]


def whole_filter(cfg):
    """One filter covering every window that partitions() yields."""
    parts = [cfg["state"]]
    if not cfg.get("open_head"):
        parts.append(f"{cfg['date']} ge '{cfg['start_year']}-01-01T00:00:00.000Z'")
    if "end_year" in cfg:
        parts.append(f"{cfg['date']} lt '{cfg['end_year']}-01-01T00:00:00.000Z'")
    return " and ".join(parts)


def partitions(cfg, run):
    """(label, filter) per month window. The end comes from the run id, so a later resume matches."""
    end_year = cfg.get("end_year", int(run[:4]) + 2)
    bounds = [f"{y}-{m:02d}-01" for y in range(cfg["start_year"], end_year) for m in range(1, 13)]
    bounds.append(f"{end_year}-01-01")
    windows = list(zip(bounds, bounds[1:]))
    if "end_year" not in cfg:
        windows.append((bounds[-1], None))
    if cfg.get("open_head"):
        windows.insert(0, (None, bounds[0]))
    col = cfg["date"]
    for lo, hi in windows:
        flt = cfg["state"]
        if lo:
            flt += f" and {col} ge '{lo}T00:00:00.000Z'"
        if hi:
            flt += f" and {col} lt '{hi}T00:00:00.000Z'"
        label = f"before_{hi[:7]}" if lo is None else lo[:7] if hi else lo[:7] + "_onward"
        yield label, flt


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def page_stats(path):
    with duckdb.connect() as con:
        return con.execute("select count(*), max(id) from read_parquet(?)", [str(path)]).fetchone()


def extract_partition(entity, outdir, journal, known, label, flt):
    expected = count(entity, flt)
    files, got, last = [], 0, None
    for path in sorted(outdir.glob(f"{label}_[0-9]*.parquet")):
        entry = known.get(path.name)
        if not entry or sha256(path) != entry["sha256"]:
            raise RuntimeError(f"{path.name}: no journaled checksum, or file does not match it")
        files.append(entry)
        got, last = got + entry["rows"], entry["max_id"]
    while got < expected:
        page_filter = flt if last is None else f"{flt} and id gt {last}"
        body = get(f"v3/{entity}", filter=page_filter, orderby="id", top=PAGE, format="parquet")
        path = outdir / f"{label}_{len(files):04d}.parquet"
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(body)
        rows, last = page_stats(tmp)
        if rows == 0:
            tmp.unlink()
            break
        entry = {
            "file": path.name, "rows": rows, "max_id": last, "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if sha256(tmp) != entry["sha256"]:
            raise RuntimeError(f"{path.name}: file on disk differs from the response bytes")
        # Journal before the rename: a stop between the two leaves only a .tmp, which a resume overwrites.
        with JOURNAL_LOCK, open(journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        tmp.rename(path)
        os.chmod(path, stat.S_IREAD)
        files.append(entry)
        got += rows
    if got != expected:
        raise RuntimeError(f"{entity} {label}: expected {expected} rows, got {got}")
    return {"partition": label, "api_count": expected, "rows": got, "files": files}


def register(name, run, batch_path, summary):
    """List the batch in docs/manifest.json. Which batch is canonical is decided elsewhere."""
    path = ROOT / "docs" / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else {"canonical": {}, "batches": []}
    manifest["batches"] = [b for b in manifest["batches"] if (b["run_id"], b["dataset"]) != (run, name)]
    manifest["batches"].append({"run_id": run, "dataset": name, "manifest": batch_path, **summary})
    path.write_text(json.dumps(manifest, indent=1) + "\n", newline="\n")


def main():
    args = argparse.ArgumentParser()
    args.add_argument("dataset", choices=DATASETS)
    args.add_argument("--resume", metavar="RUN_ID")
    args.add_argument("--run-id", metavar="RUN_ID", help="deterministic batch id for scheduled or backfill runs")
    args = args.parse_args()
    name, cfg = args.dataset, DATASETS[args.dataset]
    started = datetime.now(timezone.utc)
    if args.resume and args.run_id and args.resume != args.run_id:
        args.error("--resume and --run-id must match when both are set")
    run = args.resume or args.run_id or started.strftime("%Y%m%dT%H%M%SZ")
    if not __import__("re").match(r"^\d{8}T\d{6}Z$", run):
        args.error("run id must look like 20270101T000000Z")
    entity = cfg["entity"]
    outdir = ROOT / "data_raw" / run / name
    outdir.mkdir(parents=True, exist_ok=bool(args.resume or args.run_id))
    journal = outdir.parent / f"{name}.journal.jsonl"
    known = {}
    if journal.exists():
        known = {e["file"]: e for e in map(json.loads, journal.read_text().splitlines())}

    base = whole_filter(cfg)
    before, total_before = refresh_stamp(entity), count(entity, base)
    print(f"{name}: API count {total_before}", flush=True)
    done = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for result in pool.map(lambda p: extract_partition(entity, outdir, journal, known, *p), partitions(cfg, run)):
            done.append(result)
            if result["rows"]:
                print(name, result["partition"], result["rows"], flush=True)
    after, total_after = refresh_stamp(entity), count(entity, base)

    files = [f for p in done for f in p["files"]]
    rows = sum(p["rows"] for p in done)
    with duckdb.connect() as con:
        max_as_of = con.execute(
            "select max(asOfDate) from read_parquet(?, union_by_name=true)", [str(outdir / "*.parquet")]
        ).fetchone()[0]
    summary = {
        "rows": rows, "api_count_before": total_before, "api_count_after": total_after,
        "file_count": len(files), "max_asOfDate": str(max_as_of),
        "dataset_last_refresh_before": before, "dataset_last_refresh_after": after,
    }
    batch = {
        "run_id": run, "dataset": name, "source": f"{API}/v3/{entity}", "filter": base,
        "resumed": bool(args.resume), "extract_started_utc": started.isoformat(),
        "extract_finished_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": {"python": platform.python_version(), "duckdb": duckdb.__version__,
                          "platform": platform.platform()},
        "total_bytes": sum(f["bytes"] for f in files), **summary, "partitions": done,
    }
    (ROOT / "docs" / "batches").mkdir(exist_ok=True)
    relative = f"docs/batches/{run}_{name}.json"
    (ROOT / relative).write_text(json.dumps(batch, indent=1) + "\n", newline="\n")
    register(name, run, relative, summary)
    print(name, "TOTAL", rows, "api", total_before, total_after, "run", run, flush=True)
    if not (rows == total_before == total_after and before == after):
        raise SystemExit(f"{name}: counts or refresh stamp changed during extract")


if __name__ == "__main__":
    main()
