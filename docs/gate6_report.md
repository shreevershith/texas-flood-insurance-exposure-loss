# Gate 6 Snowflake live build report

Date: 2026-12-31

## Result

Snowflake live build passed. DuckDB to Snowflake parity passed 9 of 9 relations after the asOfDate timezone correction.

Airflow and Power BI remain planned.

## Load

- Policy rows loaded: 8,512,447
- Claim rows loaded: 151,282
- Policy files in copy history: 926 of 926, 0 bad
- Claim files in copy history: 153 of 153, 0 bad
- Load time reported by the local run: 136 seconds

## dbt on Snowflake

- dbt seed: PASS 3, WARN 0, ERROR 0
- First dbt build: PASS 138, WARN 8, ERROR 0, NO-OP 1
- Rebuild after asOfDate correction: PASS 147, WARN 8, ERROR 0, NO-OP 1, TOTAL 156
- Unit tests: PASS 9, WARN 0, ERROR 0
- Source freshness: PASS 2

The rebuild total differs because the second run included seeds and tests in one dbt build command.

## Parity

First parity run matched 5 of 9 relations. All five dimensions matched. The four aggregate marts had equal row counts, equal key hashes, and equal totals for all 14 additive measures. They differed only in claims_max_as_of_date and policies_max_as_of_date.

Snowflake stored claims asOfDate as 2026-11-15 16:00 and policies asOfDate as 2026-12-10 16:00 and 2026-12-11 16:00. Those values are midnight UTC converted to America/Los_Angeles and stored as timestamp_ntz. The stored values were corrected by eight hours in one transaction after count and distinct value checks. No raw batch was deleted or reloaded for the correction.

The loader now sets session TIMEZONE to UTC. Loader totals also compare min and max asOfDate between local files and Snowflake, so a future timezone shift fails the load check.

After correction and rebuild, Snowflake mart verification showed the same row counts and key hashes as the DuckDB reference from the first parity run. Aggregate marts carry claims_max_as_of_date 2026-11-16 and policies_max_as_of_date 2026-12-12 on every row.

| Relation | Rows | Key hash | Result |
|---|---:|---|---|
| agg_county_year_exposure_loss | 2805 | d6a560d439de7c7f | match |
| agg_county_zone_year_exposure_loss | 8021 | 11fbb90517230311 | match |
| agg_state_year_exposure_loss | 11 | 3bdfd65f305ffe36 | match |
| agg_zone_year_exposure_loss | 114 | 771af368857c1294 | match |
| dim_county | 255 | 4cb654f2c69a65ee | match |
| dim_date | 156 | bf7b8fc4eecb25e2 | match |
| dim_flood_zone | 61 | 1e6e3007c1030868 | match |
| dim_year | 11 | 3bdfd65f305ffe36 | match |
| dim_zone_group | 11 | 53ed8766bb2d6717 | match |

## Credits and cost controls

Metering visible at 2026-12-31 23:08 UTC was partial for the current hour.

- TF_LOAD_WH: 0.103785 credits
- TF_TRANSFORM_WH: 0.194588 credits
- TF_BI_WH: 0.000670 credits
- Project warehouses total: 0.299043 credits
- All warehouses including COMPUTE_WH and cloud services only: 0.596016 credits
- Resource monitor TF_TRIAL_MONITOR: quota 20 credits, used 0.30 credits, remaining 19.70 credits
- Monitor actions: notify at 50 percent and 75 percent, suspend at 90 percent, suspend immediately at 100 percent

Query attribution history had no rows yet, so compute credits by query tag were not available. Query history showed cloud services credits by tag for load, dbt, and parity.

Warehouse check found TF_LOAD_WH, TF_TRANSFORM_WH, and TF_BI_WH created as ADAPTIVE, so size and auto suspend did not apply. All three were altered to STANDARD, XSMALL, auto suspend 60 seconds, auto resume true, and resource monitor TF_TRIAL_MONITOR. Bootstrap SQL now sets warehouse type standard on create and alter.

## Method note

The first parity run compared DuckDB and Snowflake row by row and found only the two asOfDate columns different. The correction changed only raw asOfDate values, then dbt rebuilt the marts. Final verification compared Snowflake row counts, key hashes, and mart asOfDate values with the DuckDB reference values from the first parity run. Measure totals were already equal in the first run and the rebuild used the same raw rows apart from asOfDate correction.
