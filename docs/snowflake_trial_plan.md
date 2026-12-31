# Snowflake trial run plan

**Snowflake is PLANNED in this project until a live build passes. No account or trial exists.** Creating the account
needs explicit approval, because the 30 day clock starts at sign up.

## Limits (official pages, accessed 2026-12-30)

| item | limit | source |
|---|---|---|
| trial length | 30 days from sign up, or until the free balance is used up | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| free balance | $400 of usage | [Sign up page](https://signup.snowflake.com/) |
| Cortex and other AI features | off on self-service trials until a credit card is added | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| this project's guard | 20 credits, one resource monitor on all three warehouses | `sql_snowflake/00_bootstrap.sql` |

No credit card is added, so there is no Cortex.

## Before day 1 (done, without an account)

Bootstrap SQL, key pair design, load script (dry run), SQL port (offline compile) and parity script (DuckDB against
DuckDB) are prepared. None of it has run on Snowflake.

## Day 1: account to parity

| step | action | done when |
|---|---|---|
| 1 | Create the account by hand. Standard edition, an AWS US region, no credit card. | sign in works |
| 2 | Run `sql_snowflake/00_bootstrap.sql` | no errors; a second run also has none |
| 3 | Create the key pair and register the public key ([steps](snowflake_key_pair.md)) | `dbt debug` passes |
| 4 | `python scripts/load_snowflake.py` | both batches `loaded`; a second run says `already loaded` |
| 5 | `dbt build --target snowflake` (add `--exclude-resource-type unit_test`, then run unit tests) | no errors |
| 6 | `python scripts/parity_check.py data_raw/dbt_dev.duckdb --against snowflake` | 9 of 9 tables match |
| 7 | Save the parity report and query history credits to `docs/`; suspend warehouses | committed after approval |

Stop on the first failure. Do not widen a parity tolerance to pass.

## Day 2: snapshots and claims vintage

- Add a dbt snapshot of claims in `SNAPSHOTS`, keyed on the claim `id`.
- Extract a new claims batch after the next OpenFEMA refresh, load it beside the first under its own batch id, and move
  `claims_batch` to it.
- Test that paid amounts which changed between vintages appear as new snapshot versions, and that loading the same
  batch twice changes nothing.
- If OpenFEMA has not refreshed, test with the two claims batches already on disk. They are identical, so the expected
  result is no new versions.

## Later days

| piece | scope | note |
|---|---|---|
| Airflow | monthly extract, checks, load, build | runs on the local computer; trials have no external network access |
| Power BI | dashboard on `MARTS`, using `TF_READER` and `TF_BI_WH` | |
| semantic layer | definitions in `SEMANTIC` for the metrics in `metric_dictionary.md` | without Cortex |

## Known risks

- The dbt contracts on the marts are checked only when a model builds; Snowflake type names may need changes.
- The nine unit tests have not been compiled or run for Snowflake.
- `row_hash` differs between engines, so it is not compared.
- The Snowflake connector does not load from a deep Windows folder ([note](snowflake_key_pair.md#4-python-environment)).
