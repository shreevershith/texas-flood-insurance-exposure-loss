"""Gate 1A checks. Run: python tests/test_gate1a.py (exits non-zero on failure)."""
import csv
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from canonical_batches import pages  # noqa: E402
from extract_openfema import sha256  # noqa: E402
from load_duckdb import require_built, require_raw  # noqa: E402
from load_gate1a import DB  # noqa: E402

FAILED = []


def check(name, ok):
    print("PASS" if ok else "FAIL", name)
    if not ok:
        FAILED.append(name)


def main():
    require_raw()
    require_built(DB, "data_profile/gate1a/county_validation.csv")
    manifest = json.loads((ROOT / "docs" / "manifest.json").read_text())
    canonical = manifest["canonical"]
    for batch in manifest["batches"]:
        detail = json.loads((ROOT / batch["manifest"]).read_text())
        detail = detail["datasets"][batch["dataset"]] if "datasets" in detail else detail
        try:
            pages(batch["run_id"], batch["dataset"], detail)
            ok = True
        except SystemExit as error:
            print(error)
            ok = False
        check(f"{batch['run_id']} {batch['dataset']}: pages match their checksums, none extra", ok)
    check("claims batches compared and equal", manifest["claims_batch_comparison"]["match"])
    check("pre-2014 query reconciled", manifest["pre2014_reconciliation"]["match"])
    with duckdb.connect(str(DB), read_only=True) as con:
        for table, dataset in (("raw_policies", "policies"), ("raw_claims", "claims")):
            expected = next(b["rows"] for b in manifest["batches"]
                            if (b["run_id"], b["dataset"]) == (canonical[dataset], dataset))
            got = con.execute(f"select count(*) from {table}").fetchone()[0]
            check(f"{table}: {got} rows = canonical {expected}", got == expected)
    with open(ROOT / "data_profile" / "gate1a" / "county_validation.csv", newline="") as f:
        values = {r["check_name"]: r["value"] for r in csv.DictReader(f)}
    check("254 reference counties, one Unknown, no unmapped Texas code",
          (values["reference counties"], values["Unknown members"],
           values["observed Texas codes without a reference row"]) == ("254", "1", "0"))
    hashes = (ROOT / "docs" / "generation_hashes.txt").read_text().splitlines()[1:]
    check(f"{len(hashes)} generated files identical across two runs and unchanged since",
          all(h.startswith("SAME") and sha256(ROOT / h.split()[-1]) == h.split()[2] for h in hashes))
    if FAILED:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
