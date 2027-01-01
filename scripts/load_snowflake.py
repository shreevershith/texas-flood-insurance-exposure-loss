"""Snowflake raw load of the canonical batches. Gate 6 live load passed on 2026-12-31.

PUT the batch to an internal stage, COPY INTO a typed raw table, stamp batch id, extract time, source file and row
hash, then check counts and totals against the local files. A batch already loaded with the manifest row count is
skipped; any other row count stops the script.

    python scripts/load_snowflake.py --dry-run   # local checks and the SQL, no connection
    python scripts/load_snowflake.py             # canonical batches; needs docs/snowflake_key_pair.md env
    python scripts/load_snowflake.py --dataset claims --batch-id <RUN_ID>  # replay or backfill one manifest batch

Replay is idempotent: a batch already present with the manifest row count is skipped. Schema drift is
append-only for added columns, removed columns stay and load as null, and a type change stops the load
as a quarantine decision instead of guessing a conversion.
"""
import argparse
import os

import duckdb

from canonical_batches import MANIFEST, load, pages
from load_duckdb import ROOT

DB = os.environ.get("TF_SNOWFLAKE_DATABASE", "TEXAS_FLOOD")
if not DB.replace("_", "").isalnum():
    raise SystemExit("TF_SNOWFLAKE_DATABASE must be a plain Snowflake database identifier")
STAGE = f"{DB}.raw.nfip_stage"
TYPES = {"BOOLEAN": "boolean", "INTEGER": "integer", "BIGINT": "bigint", "DOUBLE": "double",
         "VARCHAR": "varchar", "DATE": "date", "TIMESTAMP": "timestamp_ntz"}
# A column summed on both sides to show the values arrived, besides the row count and sum(id).
CHECK_COLUMN = {"policies": "totalInsurancePremiumOfThePolicy", "claims": "netBuildingPaymentAmount"}

SETUP = f"""create file format if not exists {DB}.raw.parquet_ff type = parquet use_logical_type = true;
create stage if not exists {STAGE} file_format = {DB}.raw.parquet_ff;
create table if not exists {DB}.admin.load_audit (
    loaded_at timestamp_ntz, dataset varchar, load_batch_id varchar, expected_rows bigint, loaded_rows bigint,
    id_sum bigint, check_sum decimal(38, 2), status varchar);
create table if not exists {DB}.admin.load_file_log (
    logged_at timestamp_ntz, dataset varchar, load_batch_id varchar, file_name varchar, sha256 varchar,
    expected_rows bigint, loaded_rows bigint, status varchar, last_load_time timestamp_ltz)"""


def batch_info(dataset, run=None):
    """One manifest batch of a dataset: canonical by default, or an explicit replay/backfill batch."""
    manifest = load(MANIFEST)
    run = run or manifest["canonical"][dataset]
    entry = next(b for b in manifest["batches"] if b["run_id"] == run and b["dataset"] == dataset)
    document = load(entry["manifest"])
    detail = document["datasets"][dataset] if "datasets" in document else document
    files = [f for p in detail["partitions"] for f in p["files"]]
    return {"dataset": dataset, "run": run, "rows": entry["rows"], "files": files, "detail": detail,
            "extract_at": document["extract_finished_utc"]}


def columns(glob):
    """Source column names and Snowflake types, from the local parquet files."""
    described = duckdb.sql(f"describe select * from read_parquet('{glob}', union_by_name=true)").fetchall()
    unknown = {name: kind for name, kind, *_ in described if kind not in TYPES}
    if unknown:
        raise SystemExit(f"No Snowflake type for: {unknown}")
    return [(name, TYPES[kind]) for name, kind, *_ in described]


def totals_sql(dataset):
    """Row count, sum of id, one amount total and asOfDate range: same select locally and on Snowflake."""
    return (f"select count(*), sum(id), sum({CHECK_COLUMN[dataset]}::decimal(38, 2)), "
            "min(asOfDate), max(asOfDate)")


def local_totals(glob, dataset):
    return duckdb.connect().execute(
        f"{totals_sql(dataset)} from read_parquet('{glob}', union_by_name=true)").fetchone()


def load_action(found, expected):
    """What to do with a batch that has `found` rows in Snowflake and `expected` rows in the manifest."""
    if found == 0:
        return "load"
    if found == expected:
        return "skip"
    raise SystemExit(f"Batch is already in Snowflake with {found} rows but the manifest has {expected}. "
                     "Nothing was changed. Find out why before deleting the batch and loading again.")


# Snowflake information_schema type names mapped to the loader type vocabulary.
SNOWFLAKE_TYPES = {"NUMBER": "bigint", "FLOAT": "double", "TEXT": "varchar", "BOOLEAN": "boolean",
                   "DATE": "date", "TIMESTAMP_NTZ": "timestamp_ntz", "TIMESTAMP_TZ": "timestamp_ntz",
                   "TIMESTAMP_LTZ": "timestamp_ntz"}


def schema_drift(existing, incoming):
    """Compare existing raw table columns with an incoming batch.

    existing is information_schema (name, data_type) pairs; incoming is the
    (name, loader type) pairs from columns(). Load stamp columns are ignored.
    Added columns append, removed columns stay, type changes quarantine.
    """
    # Snowflake reports integer and bigint columns both as NUMBER.
    norm = lambda kind: "bigint" if kind in ("integer", "bigint") else kind
    have = {name.lower(): norm(SNOWFLAKE_TYPES.get(kind.upper(), kind.lower()))
            for name, kind in existing if not name.lower().startswith("load_")}
    want = {name.lower(): norm(kind) for name, kind in incoming}
    added = [(name, kind) for name, kind in incoming if name.lower() not in have]
    removed = sorted(set(have) - set(want))
    type_changes = {name: (have[name], want[name]) for name in sorted(set(have) & set(want))
                    if have[name] != want[name]}
    return {"added": added, "removed": removed, "type_changes": type_changes}


def apply_schema_drift(cur, table, cols):
    """Append new source columns to a raw table; stop on a type change."""
    schema, name = table.split(".")[-2:]
    existing = cur.execute(
        "select column_name, data_type from information_schema.columns "
        "where table_schema = %s and table_name = %s", (schema.upper(), name.upper())).fetchall()
    drift = schema_drift(existing, cols)
    if drift["type_changes"]:
        raise SystemExit(f"Schema type change quarantined for {table}: {drift['type_changes']}. "
                         "Nothing was loaded. Decide the conversion before replaying this batch.")
    for column, kind in drift["added"]:
        cur.execute(f"alter table {table} add column if not exists {column} {kind}")
        print(f"{table}: appended new source column {column} {kind}")
    if drift["removed"]:
        print(f"{table}: source columns absent in this batch stay and load as null: {drift['removed']}")
    return drift


def statements(info, cols):
    """The SQL for one batch: table, upload, and the copy and stamp that run in one transaction."""
    table = f"{DB}.raw.{info['dataset']}"
    prefix = f"@{STAGE}/{info['run']}/{info['dataset']}"
    folder = (ROOT / "data_raw" / info["run"] / info["dataset"]).as_posix()
    ddl = ",\n    ".join(f"{name} {kind}" for name, kind in cols)
    hashed = ", ".join(name for name, _ in cols if name.lower() != "id")
    return {
        "create": f"""create table if not exists {table} (
    {ddl},
    load_batch_id varchar,
    load_extract_at timestamp_tz,
    load_source_file varchar,
    load_row_hash varchar)""",
        # One PUT per month partition. A single PUT of every page can exceed the
        # connector S3 upload deadline on a slow link; each month stays well under it.
        "puts": [f"put 'file://{folder}/{month}*.parquet' {prefix} "
                 "auto_compress = false overwrite = false parallel = 16"
                 for month in sorted({f["file"][:7] for f in info["files"]})],
        # force: a batch is loaded only when the table holds none of its rows, so load history must not skip files.
        "copy": f"""copy into {table}
from {prefix}/
match_by_column_name = case_insensitive
include_metadata = (load_source_file = metadata$filename)
on_error = abort_statement
force = true""",
        "stamp": f"""update {table} set
    load_batch_id = '{info['run']}',
    load_extract_at = '{info['extract_at']}',
    load_row_hash = md5(to_json(array_construct({hashed})))
where load_batch_id is null""",
    }


def load_batch(cur, info, glob, expected):
    dataset, run = info["dataset"], info["run"]
    table = f"{DB}.raw.{dataset}"
    sql = statements(info, columns(glob))
    cur.execute(sql["create"])
    apply_schema_drift(cur, table, columns(glob))
    count = f"select count(*) from {table} where load_batch_id = '{run}'"
    action = load_action(cur.execute(count).fetchone()[0], info["rows"])
    if action == "load":
        for put in sql["puts"]:
            cur.execute(put)
        cur.execute("begin")
        try:
            cur.execute(sql["copy"])
            cur.execute(sql["stamp"])
            copied = cur.execute(count).fetchone()[0]
            if copied != info["rows"]:
                raise SystemExit(f"{dataset} {run}: copied {copied} rows, expected {info['rows']}. Rolled back.")
            cur.execute("commit")
        except BaseException:
            cur.execute("rollback")
            raise
        log_files(cur, info)

    rows, id_sum, check_sum, min_as_of, max_as_of = cur.execute(
        f"{totals_sql(dataset)} from {table} where load_batch_id = '{run}'").fetchone()
    matches = (rows, id_sum, check_sum, min_as_of, max_as_of) == expected and rows == info["rows"]
    status = ("loaded" if action == "load" else "already loaded") if matches else "MISMATCH"
    cur.execute(f"insert into {DB}.admin.load_audit values (current_timestamp(), %s, %s, %s, %s, %s, %s, %s)",
                (dataset, run, info["rows"], rows, id_sum, check_sum, status))
    print(f"{dataset} {run}: {rows} rows, {status}")
    if not matches:
        raise SystemExit(f"{dataset} {run}: Snowflake totals differ from the local files.")


def log_files(cur, info):
    """Copy history per file, next to the checksum and row count recorded at extraction."""
    history = cur.execute(f"""select file_name, row_count, status, last_load_time
        from table({DB}.information_schema.copy_history(
            table_name => '{DB}.RAW.{info['dataset'].upper()}', start_time => dateadd(hour, -24, current_timestamp())))
        where contains(stage_location || file_name, '{info['run']}/')""").fetchall()
    loaded = {name.split("/")[-1]: (rows, status, at) for name, rows, status, at in history}
    records = []
    for f in info["files"]:
        rows, status, at = loaded.get(f["file"], (None, "not in copy history", None))
        records.append((info["dataset"], info["run"], f["file"], f["sha256"], f["rows"], rows, status, at))
    cur.executemany(f"insert into {DB}.admin.load_file_log values (current_timestamp(), %s, %s, %s, %s, %s, %s, %s, %s)",
                    records)
    wrong = [r[2] for r in records if r[4] != r[5]]
    if wrong:
        print(f"Files whose copy history row count differs from extraction: {wrong[:5]}")


def connect(role, warehouse, schema, query_tag):
    """Key pair login for the service user. Used here and by parity_check.py."""
    import snowflake.connector  # only real runs need it (requirements-snowflake.txt)

    missing = [v for v in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_PRIVATE_KEY_PATH") if not os.environ.get(v)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)}. See docs/snowflake_key_pair.md.")
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ.get("SNOWFLAKE_USER", "TF_DBT_SVC"),
        private_key_file=os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"],
        private_key_file_pwd=os.environ.get("DBT_ENV_SECRET_SNOWFLAKE_PASSPHRASE") or None,
        role=role, warehouse=warehouse, database=os.environ.get("TF_SNOWFLAKE_DATABASE", DB), schema=schema,
        # Parquet asOfDate is midnight UTC. A US session timezone shifts the NTZ copy to the prior day.
        session_parameters={"QUERY_TAG": query_tag, "TIMEZONE": "UTC"})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="check the local files and print the SQL")
    parser.add_argument("--dataset", choices=("policies", "claims"),
                        help="load one dataset only, for replay or backfill")
    parser.add_argument("--batch-id", help="manifest batch to replay or backfill; needs --dataset")
    args = parser.parse_args()
    if args.batch_id and not args.dataset:
        parser.error("--batch-id needs --dataset")
    # Only the requested batches must be on disk. A monthly run loads its fresh
    # batches without needing every historical batch in the manifest locally.
    batches = []
    for dataset in ((args.dataset,) if args.dataset else ("policies", "claims")):
        info = batch_info(dataset, args.batch_id)
        glob = pages(info["run"], dataset, info["detail"])  # SHA-256 of every file, before anything is uploaded
        expected = local_totals(glob, dataset)
        if expected[0] != info["rows"]:
            raise SystemExit(f"{dataset} {info['run']}: local rows differ from docs/manifest.json")
        batches.append((info, glob, expected))

    if args.dry_run:
        print(SETUP + ";")
        for info, glob, _ in batches:
            print(f"\n-- {info['dataset']} {info['run']}: {len(info['files'])} files, {info['rows']} rows expected")
            sql = statements(info, columns(glob))
            print(";\n".join([sql["create"], *sql["puts"], sql["copy"], sql["stamp"]]) + ";")
        return

    with connect("TF_LOADER", "TF_LOAD_WH", "RAW", "tx_flood:load") as con:
        cur = con.cursor()
        for statement in SETUP.split(";"):
            cur.execute(statement)
        for batch in batches:
            load_batch(cur, *batch)


if __name__ == "__main__":
    main()
