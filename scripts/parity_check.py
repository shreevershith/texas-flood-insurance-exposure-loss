"""Compare the nine marts and dimensions of a DuckDB build with another build.

The other side is a second DuckDB file, or the Snowflake marts. Per table: row count, a hash of
the grain keys, totals of the additive measures, and every column row by row. Counts, text, dates and flags must be
equal; dollars and unit years may differ by 0.01 and ratios by 0.000001. Exit code 1 means a difference.

    python scripts/parity_check.py data_raw/dbt_dev.duckdb --against snowflake
    python scripts/parity_check.py dbt/target/ci.duckdb --against dbt/target/ci.duckdb
"""
import argparse
import datetime
import decimal
import hashlib
import json
import math
from pathlib import Path

import duckdb

from load_duckdb import ROOT, require_built
from load_snowflake import connect
from reconcile_gate4 import ADDITIVE

MART_KEYS = {
    "agg_county_year_exposure_loss": ["county_fips", "calendar_year"],
    "agg_county_zone_year_exposure_loss": ["county_fips", "flood_zone_group", "risk_band", "calendar_year"],
    "agg_state_year_exposure_loss": ["calendar_year"],
    "agg_zone_year_exposure_loss": ["flood_zone_group", "risk_band", "calendar_year"],
    "dim_county": ["county_fips"],
    "dim_date": ["month_start_date"],
    "dim_flood_zone": ["rated_flood_zone"],
    "dim_year": ["calendar_year"],
    "dim_zone_group": ["flood_zone_group"],
}
AMOUNT_TOLERANCE = 0.01
RATIO_TOLERANCE = 0.000001
RATIO_PREFIXES = ("loss_ratio", "claim_frequency", "avg_net_paid", "net_paid_per")


def read_duckdb(path):
    """A function that returns (column names, rows) of one table in a DuckDB file."""
    con = duckdb.connect(str(path), read_only=True)

    def read(table):
        cur = con.execute(f"select * from {table}")
        return [d[0].lower() for d in cur.description], cur.fetchall()

    return read


def read_snowflake(database="TEXAS_FLOOD"):
    import os
    os.environ["TF_SNOWFLAKE_DATABASE"] = database
    cur = connect("TF_TRANSFORMER", "TF_TRANSFORM_WH", "MARTS", "tx_flood:parity").cursor()

    def read(table):
        cur.execute(f"select * from {database}.MARTS.{table}")
        return [d[0].lower() for d in cur.description], cur.fetchall()

    return read


def key_text(value):
    """One spelling per key value, whatever number type the engine returns."""
    if isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool):
        return str(int(value)) if value == int(value) else str(value)
    return value.isoformat() if isinstance(value, datetime.date) else str(value)


def keyed(columns, rows, keys):
    out = {}
    for row in rows:
        record = dict(zip(columns, row))
        key = tuple(key_text(record[k]) for k in keys)
        if key in out:
            raise SystemExit(f"Duplicate grain key {key}")
        out[key] = record
    return out


def key_hash(records):
    return hashlib.sha256(json.dumps(sorted(records)).encode()).hexdigest()[:16]


def tolerance(column):
    """None means the two values must be equal."""
    if column.startswith(RATIO_PREFIXES):
        return RATIO_TOLERANCE
    if column.endswith("_usd") or column == "earned_unit_years":
        return AMOUNT_TOLERANCE
    return None


def same(column, a, b):
    if a is None or b is None:
        return a is None and b is None
    allowed = tolerance(column)
    if allowed is None:
        return a == b
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=allowed)


def total(records, column):
    return sum((decimal.Decimal(str(r[column])) for r in records.values() if r[column] is not None),
               decimal.Decimal(0))


def compare_table(table, left, right):
    """Result of one table: counts, key hashes, totals and the list of problems."""
    (left_columns, left_rows), (right_columns, right_rows) = left, right
    keys = MART_KEYS[table]
    a, b = keyed(left_columns, left_rows, keys), keyed(right_columns, right_rows, keys)
    result = {"table": table, "rows": (len(a), len(b)), "key_hash": (key_hash(a), key_hash(b)),
              "totals": [], "problems": []}
    problems = result["problems"]
    if len(a) != len(b):
        problems.append(f"row count {len(a)} against {len(b)}")
    only = (sorted(set(a) - set(b)), sorted(set(b) - set(a)))
    for side, missing in zip(("reference", "other"), only):
        if missing:
            problems.append(f"{len(missing)} keys only in {side}, first {missing[:3]}")
    if set(left_columns) != set(right_columns):
        problems.append(f"columns differ: {sorted(set(left_columns) ^ set(right_columns))}")
    shared_columns = [c for c in left_columns if c in right_columns]
    shared_keys = a.keys() & b.keys()
    for column in ADDITIVE:  # a table without the column is skipped
        if column in shared_columns:
            totals = (total(a, column), total(b, column))
            result["totals"].append((column, *totals))
            if abs(totals[0] - totals[1]) > decimal.Decimal(str(tolerance(column) or 0)):
                problems.append(f"total {column}: {totals[0]} against {totals[1]}")
    for column in shared_columns:
        differing = [k for k in shared_keys if not same(column, a[k][column], b[k][column])]
        if differing:
            key = min(differing)
            problems.append(f"{column}: {len(differing)} rows differ, first {key}: "
                            f"{a[key][column]!r} against {b[key][column]!r}")
    return result


def compare(read_left, read_right):
    return [compare_table(table, read_left(table), read_right(table)) for table in MART_KEYS]


def report(results, reference, other):
    failed = sum(bool(r["problems"]) for r in results)
    lines = ["# Parity report", "",
             f"Reference: `{reference}`. Compared with: `{other}`. "
             f"Generated {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC.", "",
             f"**{'PASS' if not failed else 'FAIL'}: {len(results) - failed} of {len(results)} tables match.**", "",
             "| table | rows | key hash | result |", "|---|---|---|---|"]
    for r in results:
        rows = " / ".join(map(str, r["rows"]))
        hashes = r["key_hash"][0] if r["key_hash"][0] == r["key_hash"][1] else " / ".join(r["key_hash"])
        lines.append(f"| `{r['table']}` | {rows} | {hashes} | {'match' if not r['problems'] else 'DIFFERENT'} |")
    lines += ["", "## Measure totals", "", "| table | measure | reference | other |", "|---|---|---|---|"]
    lines += [f"| `{r['table']}` | `{m}` | {x} | {y} |" for r in results for m, x, y in r["totals"]]
    lines += ["", "## Differences", ""]
    lines += [f"- `{r['table']}`: {p}" for r in results for p in r["problems"]] or ["None."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", help="DuckDB file of the reference build")
    parser.add_argument("--against", required=True, help="another DuckDB file, or the word snowflake")
    parser.add_argument("--report", default="data_profile/parity_report.md", help="report file, from the repo root")
    parser.add_argument("--snowflake-database", default="TEXAS_FLOOD", help="database for --against snowflake")
    args = parser.parse_args()
    reference = ROOT / args.reference
    other = None if args.against == "snowflake" else ROOT / args.against
    require_built(*[p for p in (reference, other) if p])
    results = compare(read_duckdb(reference), read_duckdb(other) if other else read_snowflake(args.snowflake_database))
    out = Path(ROOT / args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(results, args.reference, args.against), encoding="utf-8", newline="\n")
    failed = [r["table"] for r in results if r["problems"]]
    print(f"{len(results) - len(failed)} of {len(results)} tables match. Report: {args.report}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
