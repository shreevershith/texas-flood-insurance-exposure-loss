# Snowflake trial checklist

**Everything in this document is PLANNED. No Snowflake account or trial exists, no SQL here has been run, and
`dbt-snowflake` is not installed.** Starting the trial needs explicit approval, because the 30 day clock starts at sign up.

## 1. Trial facts (official pages, accessed 2026-12-30)

| item | what the page says | source |
|---|---|---|
| length | 30 days from sign up, or until the free balance is used up, whichever comes first | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| credit limit | $400 of free usage; compute, storage and serverless features all draw on it | [Sign up page](https://signup.snowflake.com/), [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| payment | an email address is enough; no payment information is required | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| edition | cloud, region and edition are chosen at sign up; the form showed Enterprise and US East (Ohio) by default | [Sign up page](https://signup.snowflake.com/) |
| editions that exist | Standard, Enterprise, Business Critical, Virtual Private Snowflake. Which of these the form offers was not checked | [Editions](https://docs.snowflake.com/en/user-guide/intro-editions) |
| Cortex and other AI features | disabled by default on self-service trial accounts until a credit card is added | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| Cortex regions | model availability differs by region | [Regional availability](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-regional-availability) |
| not available on trials | external network access, hybrid tables, outbound private connectivity, Openflow, Duo MFA | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| at the end | the account is suspended; unused balance expires | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| cancelling | only through Snowflake Support, not the web interface | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |

Recommendation (PLANNED): Standard Edition, because nothing in this design needs an Enterprise feature; an AWS US region;
no credit card, so no Cortex. The project has no AI step.

## 2. Objects (PLANNED)

| kind | name | purpose |
|---|---|---|
| database | `TX_FLOOD` | everything |
| schema | `RAW` | stage, file format, loaded policies and claims |
| schema | `ANALYTICS` | dbt models and seeds |
| schema | `AUDIT` | copy of the DuckDB marts and parity results |
| warehouse | `TX_FLOOD_WH` | XSMALL, auto suspend 60 seconds, auto resume, initially suspended |
| role | `TX_FLOOD_LOADER` | write to `RAW` and `AUDIT`, use the warehouse |
| role | `TX_FLOOD_TRANSFORMER` | read `RAW` and `AUDIT`, own `ANALYTICS`, use the warehouse |
| role | `TX_FLOOD_READER` | read `ANALYTICS` only, for a future dashboard |
| resource monitor | `TX_FLOOD_MONITOR` | quota 20 credits for the trial; notify at 50% and 75%, suspend at 90%, suspend immediately at 100% |

All three roles are granted to `SYSADMIN`. `ACCOUNTADMIN` is used only to create the resource monitor and assign it to
the warehouse. A resource monitor watches warehouses, not serverless features. The quota is a proposed guard, not a
cost estimate.

Query tags: `tx_flood:load` for the load session, `tx_flood:dbt` through `query_tag` in the dbt profile, and
`tx_flood:parity` for checks. They separate the cost of each step in query history.

## 3. Raw Parquet load path (PLANNED)

The canonical batches are about 278 MB of policies (926 files, 8,512,447 rows) and 9 MB of claims (153 files,
151,282 rows). Load only those two.

```sql
create file format raw.parquet_ff type = parquet use_logical_type = true;
create stage raw.nfip_stage file_format = raw.parquet_ff;

-- From SnowSQL or the Snowflake CLI on the computer that holds data_raw/.
put file://data_raw/<policies_batch>/policies/*.parquet @raw.nfip_stage/<policies_batch>/policies auto_compress = false;

create table raw.policies using template (
    select array_agg(object_construct(*))
    from table(infer_schema(location => '@raw.nfip_stage/<policies_batch>/policies', file_format => 'raw.parquet_ff'))
);

copy into raw.policies
from @raw.nfip_stage/<policies_batch>/policies
match_by_column_name = case_insensitive
include_metadata = (source_file = metadata$filename)
on_error = abort_statement;
```

The template needs a `source_file` column added before the copy. Claims load the same way. Before loading, confirm the
file checksums with `docs/manifest.json`. After loading, confirm row counts per batch against it. Policy pages can have
different inferred types, so compare the inferred column list with `docs/openfema_field_dictionary.csv`.

References: [PUT](https://docs.snowflake.com/en/sql-reference/sql/put),
[COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table),
[INFER_SCHEMA](https://docs.snowflake.com/en/sql-reference/functions/infer_schema),
[resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors).

## 4. dbt Snowflake target (PLANNED)

- Pin `dbt-snowflake==1.12.6`, the newest release listed on
  [PyPI](https://pypi.org/project/dbt-snowflake/) on 2026-12-30. Test that it resolves with `dbt-core==1.12.8` in a
  separate environment before changing `requirements.txt`.
- Authentication: the placeholder target uses `externalbrowser`, which needs single sign on through an identity
  provider. A new trial account has none. Key pair authentication is proposed instead: `private_key_path` points at a
  key file outside the repository, and there is still no password field.
- Port these DuckDB specific pieces with `adapter.dispatch` or a target condition:

| where | DuckDB form | Snowflake direction |
|---|---|---|
| `models/staging/_sources.yml` | `read_parquet`, `read_csv` | ordinary source tables in `RAW` |
| `macros/row_hash.sql` | `columns(* exclude (id))` | hash of the same columns listed explicitly; values will differ by engine |
| `macros/county_from_geoid.sql` | `regexp_full_match` | `regexp_like` |
| `int_policy_year_exposure`, `dim_date`, `dim_year` | `unnest(range())` | `table(generator(...))` or `flatten(array_generate_range())` |
| the same models | `make_date` | `date_from_parts` |
| `int_loss_county_zone_year` | `filter (where ...)` | `count_if` and `sum(case ...)` |

Unit tests and data tests also need a first run on Snowflake; date arithmetic and decimal rounding are the likely
differences.

## 5. Parity checks between DuckDB and Snowflake marts (PLANNED)

Build both from the same two batches. Export the nine DuckDB marts to Parquet, load them into `AUDIT`, and compare in
Snowflake.

| check | passes when |
|---|---|
| row count per mart | equal |
| grain keys, `full outer join` on the mart grain | no key on one side only |
| counts, flags, `suppression_reason`, `data_status` | equal |
| dollar and unit year measures | difference at most 0.01 |
| ratios | absolute difference at most 0.000001; both null or both not null |
| state totals | match `docs/gate4_reconciliation.csv` |

`row_hash` is excluded, because the two engines hash differently. A difference is explained or fixed, never absorbed by
widening a tolerance.

## 6. Order of work (PLANNED)

1. Get approval, then sign up.
2. Create the resource monitor, warehouse, database, schemas and roles.
3. Create a key pair and attach the public key to the user.
4. Port the SQL and run the fixtures build on Snowflake.
5. Load raw batches and check counts.
6. Build, test and run parity.
7. Save the results and query history costs to `docs/`, then suspend the warehouse.
