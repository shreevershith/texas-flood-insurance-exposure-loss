"""Load the raw extract named in docs/day0_manifest.json into DuckDB without changing values."""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data_raw" / "tx_flood.duckdb"


def require_raw():
    """Stop with a clear message unless every raw batch listed in docs/manifest.json is on disk."""
    manifest = json.loads((ROOT / "docs" / "manifest.json").read_text())
    missing = [f"data_raw/{b['run_id']}/{b['dataset']}/" for b in manifest["batches"]
               if not any((ROOT / "data_raw" / b["run_id"] / b["dataset"]).glob("*.parquet"))]
    if missing:
        raise SystemExit("Raw batches are missing:\n  " + "\n  ".join(missing) + "\nThey are not in the repository. "
                         "See 'Full data run' in README.md. The CI fixture run needs none of them.")


def require_built(*paths):
    """Stop with a clear message when a local database or profile file has not been built yet."""
    missing = [p for p in paths if not (ROOT / p).exists()]
    if missing:
        raise SystemExit("Local build outputs are missing:\n  " + "\n  ".join(missing)
                         + "\nscripts/verify_generation.py builds the Day 0 and Gate 1A files; scripts/run_gate4.py builds "
                         "data_raw/dbt_dev.duckdb. See 'Full data run' in README.md.")


def parquet_glob(run, name):
    """SQL-quote-safe glob for one dataset of one raw batch."""
    return str(ROOT / "data_raw" / run / name / "*.parquet").replace("'", "''")


def main():
    require_raw()
    manifest = json.loads((ROOT / "docs" / "day0_manifest.json").read_text())
    con = duckdb.connect(str(DB))
    for name in manifest["datasets"]:
        files = parquet_glob(manifest["run_id"], name)
        con.execute(f"create or replace table raw_{name} as select * from read_parquet('{files}', union_by_name=true)")
        rows = con.execute(f"select count(*) from raw_{name}").fetchone()[0]
        print(f"raw_{name}: {rows} rows")
    con.close()


if __name__ == "__main__":
    main()
