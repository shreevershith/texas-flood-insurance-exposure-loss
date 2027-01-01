# Gate 8 Airflow report

Date: 2026-12-31

## Result

Local Airflow monthly DAG built, test-run, and full monthly publish run completed on 2026-12-31 Chicago time for logical date 2027-01-02.

Airflow runs locally in a separate virtual environment. No managed Airflow and no paid service are used.

## DAG design

DAG `texas_flood_monthly` in `airflow/dags/texas_flood_monthly.py`:

- Schedule `0 6 2 * *` UTC, start 2027-01-02, `catchup=False`, `max_active_runs=1`, 12 hour dagrun timeout.
- Deterministic batch id from logical date, for example `20270202T000000Z`. Replay of the same logical date targets the same immutable batch folders.
- Modes: `monthly`, `replay`, `backfill`, `test`. Backfill publish is blocked unless `allow_publish_backfill=true` is set for a reviewed correction.
- Extract policies then claims with `scripts/extract_openfema.py --run-id <batch>`, resuming the same batch folder after a partial extract.
- Verify manifest rows, API counts before and after, dataset refresh stamp, file count, freshness age, journal SHA-256 checksums and stray files. Failure writes `data_quarantine/<logical_batch>/<dataset>.json` and stops the run before load or publish.
- Load candidate batches to Snowflake dev database, then dbt seed, build, source freshness and snapshot on `snowflake_dev` with candidate batch vars.
- A DuckDB reference build runs the same fresh batches before candidate load. Parity gate compares candidate Snowflake marts with that same-batch DuckDB reference.
- Publish branch only after verify, candidate build, freshness, snapshot and parity gate. It loads prod batches idempotently, runs dbt seed, build, freshness and snapshot on `snowflake_prod`, then writes an atomic publish marker under `data_profile/airflow_publish/`.
- Canonical pointer promotion in `docs/manifest.json` and dbt vars stays a reviewed commit after the publish marker, because Gate 1A checks are pinned to the current canonical batches.
- Retries: 3 retries, 5 minute delay, exponential backoff, 1 hour max retry delay. Task execution timeouts range from 5 minutes to 6 hours by task.
- Failure callback logs structured JSON and posts to `TF_AIRFLOW_ALERT_WEBHOOK_URL` only when that environment variable is set. No secret values are sent.
- Snowflake credentials stay in environment variables and the key file outside the repo, as in Gate 6 and Gate 7.

Pure rules live in `orchestration/texas_flood_pipeline.py` with no Airflow import, so CI tests them without installing Airflow.

## Measured local run

Airflow installed locally in `.venv-airflow`:

```bash
python3 -m venv .venv-airflow
.venv-airflow/bin/python -m pip install -r requirements-airflow.txt \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.11.0/constraints-3.12.txt
.venv-airflow/bin/airflow version
```

Result: Airflow `2.11.0` on Python 3.12.3.

Metadata database migrated to local SQLite under ignored `airflow_home/`. DAG import errors: none. `airflow dags list` shows `texas_flood_monthly`.

Gate 8 tests:

- Repo venv, no Airflow: 10 tests ran, 9 passed, 1 DAG structure test skipped.
- Airflow venv: 10 tests passed, including DAG structure, schedule, catchup, retries and publish upstream checks.

Local test mode DAG run:

```bash
airflow dags test texas_flood_monthly 2027-01-02 --conf '{"mode":"test"}'
```

Measured result: exit 0, DagRun state success. Test mode verified canonical manifest batches without extract, load or publish. Policies 8,512,447 rows, max asOfDate 2026-12-12, age 20 days. Claims 151,282 rows, max asOfDate 2026-11-16, age 46 days. dbt CI build PASS 165, WARN 6, ERROR 0, NO-OP 1, TOTAL 172. dbt unit tests PASS 9. Parity self-check 9 of 9 tables match.

Backfill dry run:

```bash
airflow dags backfill texas_flood_monthly -s 2027-02-02 -e 2027-02-02 \
  --dry-run --conf '{"mode":"backfill","publish":false}'
```

Measured result: exit 0, dry run rendered for 2027-02-02.

## Full monthly publish run

Logical date 2027-01-02, batch `20270102T000000Z` for policies and claims. Fresh OpenFEMA extract verified policies 8,512,447 rows in 926 files, max asOfDate 2026-12-12, and claims 151,282 rows in 153 files, max asOfDate 2026-11-16. Counts and refresh stamps matched the prior canonical batches, so headline values did not change.

DuckDB reference build PASS 164, WARN 8, ERROR 0, NO-OP 1, TOTAL 173. Snowflake dev load, seed PASS 3, build PASS 164, WARN 8, ERROR 0, freshness pass, snapshot PASS 2. Parity gate 9 of 9 tables match candidate Snowflake against same-batch DuckDB reference.

Prod load completed after one retry on policies. Prod seed PASS 3, build PASS 164, WARN 8, ERROR 0, freshness pass, snapshot PASS 2. Publish marker written at 2027-01-01T05:42:06Z. Canonical pointers in `docs/manifest.json` and dbt vars were promoted to `20270102T000000Z` in the reviewed commit that carries this report.

## Limits

- The January logical date run used the same OpenFEMA refresh stamps as the December canonical batches, so it proves the full path and a second loaded batch id, not changed source data.
- Local SQLite metadata and SequentialExecutor are for local operation. A team deployment would need a real metadata database and executor, which are out of scope for this local project.
