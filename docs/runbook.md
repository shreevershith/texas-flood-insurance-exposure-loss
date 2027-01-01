# Runbook

How to operate the local pipeline. PowerShell, from the repository root. Steps marked **PLANNED** do not exist.

## Monthly extract

Scheduling is local Airflow. Manual extract remains available for replay and incident work.

1. Extract each dataset. Each run creates a new batch.

```powershell
.venv\Scripts\python scripts\extract_openfema.py claims
```

```powershell
.venv\Scripts\python scripts\extract_openfema.py policies
```

2. The run fails if the API count or dataset refresh time changed during the download. If so, run it again.
3. Adopting a newer batch is **manual and not yet supported end to end**:
   - `scripts/canonical_batches.py` only accepts a claims batch that is identical to the Day 0 batch. A batch with new
     data fails that comparison, and the old batch stays canonical.
   - To adopt one you would edit `docs/manifest.json`, the two batch variables in `dbt/dbt_project.yml` and the batch
     details in `dbt/models/staging/_sources.yml`.
   - `assert_earned_matches_gate1a` and the Gate 1A reconciliations compare against the current batches. They would
     fail on new data until their reference values are rebuilt.

## Resume after an API failure

The API can return 503. The script tries each request 10 times, then stops. Continue the same batch with its run id:

```powershell
.venv\Scripts\python scripts\extract_openfema.py claims --resume <RUN_ID>
```

Replace `<RUN_ID>` with the folder name under `data_raw/`. Resume verifies every page already on disk against the
journal, then continues from the last record `id`.

## Checksum validation

- During extraction each page's SHA-256 is journaled and checked against the file.
- `scripts/canonical_batches.py` re-checks every page of the batches it reads and fails on any mismatch or stray
  file.
- On a mismatch: do not edit or delete the file. Extract a new batch.

## Raw batch naming

`data_raw/<run_id>/<dataset>/`, where `run_id` is the UTC start time such as `20261231T023714Z`. Pages are named by
month and page number. A batch is never overwritten.

## dbt build order

`dbt build` runs seeds, then staging, intermediate and marts, testing each as it goes.

```powershell
.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --target ci
```

```powershell
.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --target dev
```

After a seed column change, add `--full-refresh` (see the [README](../README.md#full-refresh-after-seed-column-changes)).

## Freshness check

```powershell
.venv\Scripts\dbt source freshness --project-dir dbt --profiles-dir dbt --target dev
```

Warn after 60 days, error after 90, measured on the newest `asOfDate`. On error, check whether OpenFEMA has a newer
refresh. If it does, see [Monthly extract](#monthly-extract). If it does not, record that the source is stale.

## Test failure triage

| symptom | first check |
|---|---|
| Seed load fails on columns | rerun with `--full-refresh` |
| Contract error on a mart | a column was added, dropped or retyped; decide whether that was meant |
| Unit test fails | a date boundary or formula changed |
| Accepted values fails on flood zone | a new rated zone code; add it to `flood_zone_map.csv` with its FEMA meaning, and to the list in `_models.yml` |
| Range error | a value far outside anything seen; inspect the raw row before changing any bound |
| Range or date warning | expected for known unusual rows; compare the count with the [Gate 2 report](gate2_report.md) |
| `assert_marts_reconcile` fails | a join or filter is losing or repeating rows |
| Reconciliation script stops | read the listed year and measure; fix the model, not the totals |

Never remove rows or loosen a test to make a build pass.

## Quarantine handling

Problem rows stay in every layer with flags such as `is_invalid_term_dates`, `is_invalid_county` and
`is_county_mismatch`. To review them, filter the staging models on the flag.

A bad batch is quarantined as a whole by Airflow. Verification failure writes
`data_quarantine/<logical_batch>/<dataset>.json` with the reason and stops before load or publish. The
previous canonical publication stays in place. Fix the cause, then replay the same logical date or batch id.
Do not edit raw files or journal checksums.

## Replay

Rebuild from the same raw batches. The raw files are read-only, so the result should not change.

```powershell
.venv\Scripts\python scripts\verify_generation.py
```

```powershell
.venv\Scripts\python scripts\run_gate4.py
```

`verify_generation.py` runs the profile and report generators twice and compares file hashes. To replay an older
batch, point `docs/manifest.json`, the dbt variables and `_sources.yml` at it. The same limits as
[adopting a new batch](#monthly-extract) apply: tests pinned to the current batches will fail.

## Backfill

Claims vintage backfill is fixture tested and loader replay is idempotent. Adding earlier years is not tested. Adding earlier years would need:

1. A new `start_year` for the dataset in `scripts/extract_openfema.py`, and a new batch.
2. New `exposure_first_year` and `publish_first_year` in `dbt/dbt_project.yml`.
3. New Gate 1A reference values, and a review of the publish year decision in the [decision log](decision_log.md).

## Report regeneration

| report | command |
|---|---|
| Day 0 and Gate 1A, with profile files | `scripts\verify_generation.py` |
| Gate 4 and its reconciliation | `scripts\run_gate4.py` |
| Gate 2 and Gate 3 | `scripts\run_gate2.py`, `scripts\run_gate3.py`. These rewrite approved historical reports; run only on purpose |

`run_gate4.py` writes the report, then fails if the docs no longer show the Harvey and period headline ratios and
the Harvey paid amount. Other numbers in the docs are not checked automatically.

## Snowflake

Prod target `snowflake_prod` builds `TEXAS_FLOOD`. Dev target `snowflake_dev` builds `TEXAS_FLOOD_DEV`
after the bootstrap admin section has been run once in Snowsight. Replay or backfill one manifest batch
with `scripts/load_snowflake.py --dataset claims --batch-id <RUN_ID>`. A batch already loaded with the
manifest row count is skipped. Schema type changes stop the load for a quarantine decision. See the
[Gate 7 report](gate7_report.md) and [cost controls](architecture.md#cost-controls-for-snowflake).

## Airflow

Local only. Install in a separate venv:

```bash
python3 -m venv .venv-airflow
.venv-airflow/bin/python -m pip install -r requirements-airflow.txt \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.11.0/constraints-3.12.txt
export AIRFLOW_HOME="$PWD/airflow_home"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/airflow/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__EXECUTOR=SequentialExecutor
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="sqlite:///$PWD/airflow_home/airflow.db"
export TEXAS_FLOOD_REPO_ROOT="$PWD"
.venv-airflow/bin/airflow db migrate
```

Test mode never extracts, loads or publishes:

```bash
.venv-airflow/bin/airflow dags test texas_flood_monthly 2027-01-02 --conf '{"mode":"test"}'
```

Replay canonical batches without publish:

```bash
.venv-airflow/bin/airflow dags trigger texas_flood_monthly \
  --conf '{"mode":"replay","policies_batch_id":"20261231T014602Z","claims_batch_id":"20261231T023714Z","publish":false}'
```

Backfill one logical date without publish:

```bash
.venv-airflow/bin/airflow dags backfill texas_flood_monthly -s 2027-02-02 -e 2027-02-02 \
  --conf '{"mode":"backfill","publish":false}'
```

Incident order: read the failed task log, check `data_quarantine/` for the batch reason, confirm Snowflake
prod still shows the previous publish marker, fix the cause, then clear only the failed task or replay the
same logical date. Never force publish a quarantined batch. Set `TF_AIRFLOW_ALERT_WEBHOOK_URL` only in the
environment when a webhook alert is wanted. See the [Gate 8 report](gate8_report.md).
