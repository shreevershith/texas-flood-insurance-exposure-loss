"""Run every query in sql_profile/ and save each result as data_profile/<name>.csv.

A query starts with a line "-- name: <csv_name>" and runs until the next marker.
The part before the first marker in 00_views.sql is setup (views).
"""
import re
import time
from pathlib import Path

import duckdb

from load_duckdb import DB, require_built

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data_profile"


def run(db, sql_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    for sql_file in sorted(sql_dir.glob("*.sql")):
        parts = re.split(r"^-- name: (\w+)\s*$", sql_file.read_text(), flags=re.M)
        if parts[0].strip():
            con.execute(parts[0])
        for name, query in zip(parts[1::2], parts[2::2]):
            start = time.time()
            target = str(out / f"{name}.csv").replace("'", "''")
            con.execute(f"copy ({query.strip().rstrip(';')}) to '{target}' (header, delimiter ',')")
            print(f"{name}: {time.time() - start:.1f}s", flush=True)
    con.close()


def main():
    require_built(DB)
    run(DB, ROOT / "sql_profile", OUT)


if __name__ == "__main__":
    main()
