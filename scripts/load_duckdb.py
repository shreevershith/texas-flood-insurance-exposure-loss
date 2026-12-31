"""Load the raw extract named in docs/day0_manifest.json into DuckDB without changing values."""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data_raw" / "tx_flood.duckdb"


def parquet_glob(run, name):
    """SQL-quote-safe glob for one dataset of one raw batch."""
    return str(ROOT / "data_raw" / run / name / "*.parquet").replace("'", "''")


def main():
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
