# Gate 7 vintage, snapshot, environment and slim CI report

Date: 2026-12-31

## Result

Gate 7 built and verified locally and on Snowflake prod. Airflow and Power BI remain planned.

Headline marts did not change. State year paid totals and loss ratio proxy values match the Gate 6 publication, including 2017 at 26.108 with claims as of 2026-11-16 and policies as of 2026-12-12.

## Claims vintage design

Raw batches stay immutable. A new claims batch is loaded as its own batch id, then dbt staging points at the canonical batch and the incremental history model records the change.

- `int_claim_vintage_history` is an incremental merge on claim id and vintage batch id, with append new columns schema handling.
- Change type is insert, update, no_op or delete, decided by stable claim id and row hash against the latest prior vintage.
- Claims missing from the newest vintage become delete tombstones. An older backfill batch records history but emits no tombstones, so it cannot delete claims a newer vintage still holds.
- `int_claim_current_from_vintages` rebuilds the current claim set from history. A singular test proves ids and row hashes equal staging.
- `scripts/claims_vintage.py` is the pure merge planner with the same rules, tested on fixtures for insert, update, no-op, delete, duplicate id failure, replay no-op and out of order backfill.
- Loader replay and backfill use `scripts/load_snowflake.py --dataset claims --batch-id <RUN_ID>`. A batch already present with the manifest row count is skipped.
- Loader schema drift appends added source columns, keeps removed columns loading as null, and stops on a type change as a quarantine decision.

Snowflake prod first Gate 7 build created 151,282 vintage history rows, all insert for the first observed vintage, and 151,282 current claims. A second build left history at 151,282 rows, proving same batch replay does not duplicate history.

## Aggregate snapshots and restatements

- `snap_agg_state_year` snapshots the state year mart by calendar year.
- `snap_agg_county_year` snapshots the county year mart by county and year.
- Both use check strategy on earned premium, claim count, total net paid, loss ratio proxy and both asOf dates, with hard deletes invalidated.
- Snapshot rows carry claims and policies vintage batch ids.
- `int_state_year_restatement_history` lists published versions per year with paid, premium and ratio deltas against the previous version.

Snowflake prod snapshot counts after first build and rerun stayed 11 state year rows and 2,805 county year rows. No restatement version was created by rerunning the same publication.

## Environment separation

| target | database | data |
|---|---|---|
| `dev` | local DuckDB file | canonical raw batches |
| `ci` | local DuckDB file | synthetic fixtures, no secrets |
| `snowflake_dev` | `TEXAS_FLOOD_DEV` | dev Snowflake data, same schema names as prod |
| `snowflake_prod` | `TEXAS_FLOOD` | live Gate 6 and Gate 7 build |
| `snowflake` | `TEXAS_FLOOD` | alias of prod for existing commands |

Bootstrap SQL creates the dev database and schemas and mirrors loader, transformer and reader grants. Reader also gets snapshot history select in prod and dev. The dev bootstrap admin run completed in Snowsight on 2026-12-31 and verified seven dev schemas and reader grants.

## Slim CI

GitHub Actions still uses no secrets and downloads no FEMA data.

- Push to main runs the full fixture build and caches the manifest and fixture DuckDB file.
- Pull requests restore that cache and run `state:modified+` with defer when state exists.
- Cache miss falls back to the full build.
- Unit tests and Gate 7 vintage fixture tests always run.

Local slim selection against the current manifest selected no nodes and exited cleanly, which proves the no change path. The workflow itself will first prove cache restore on GitHub after push.

## Measured checks

- Local CI fixture build, run twice: PASS 156, WARN 6, ERROR 0, NO-OP 1, TOTAL 163 each run.
- Local unit tests: PASS 9, WARN 0, ERROR 0.
- Gate 7 vintage fixture tests: 8 tests passed.
- Snowflake prod build, run twice: PASS 155, WARN 8, ERROR 0, NO-OP 1, TOTAL 164 each run.
- Snowflake unit tests: PASS 9, WARN 0, ERROR 0.
- Snowflake source freshness: PASS 2.
- Credits for Gate 7 were not measured from the dbt service role because account usage is not granted to TF_TRANSFORMER. Gate 6 metering remains the last measured credit figure.

## Limits

- Only one real claims vintage has been observed in Snowflake, so update and delete paths are proven on fixtures and by SQL design, not yet by a second real OpenFEMA vintage.
- Adopting a newer canonical batch still needs manifest, dbt variable and source metadata updates. Airflow scheduling remains planned.
- Dev Snowflake database exists with schemas and grants. Dev raw data load remains separate from prod.
