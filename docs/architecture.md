# Architecture

How the pipeline works. Metric definitions are canonical in the [metric dictionary](metric_dictionary.md); reasons
for choices are in the [decision log](decision_log.md). Anything marked **PLANNED** does not exist.

## Data flow

Solid boxes are built. Dashed boxes are planned.

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "wrappingWidth": 400}}}%%
flowchart TD
    API[OpenFEMA API v3] -->|extract_openfema.py| RAW[data_raw/run_id/<br/>read-only<br/>Parquet pages]
    RAW --> MAN[docs/batches<br/>and manifest.json<br/>rows, SHA-256,<br/>vintage]
    RAW --> STG[staging]
    SEED[seeds: tx_county,<br/>flood_zone_map] --> STG
    STG --> INT[intermediate]
    SEED --> INT
    INT --> MART[marts]
    SEED --> MART
    FIX[dbt/fixtures CSV] -->|ci target| STG
    MART --> REP[gate4_report.md<br/>and reconciliation]
    MART --> BI[Power BI<br/>PBIP model<br/>Desktop verify]
    RAW --> SNOW[Snowflake<br/>live build]

    classDef planned stroke-dasharray: 5 5;
    class BI planned;
```

## Source systems

| source | entity | filter | rows | raw files | raw size | max `asOfDate` |
|---|---|---|---|---|---|---|
| NFIP Redacted Policies v3 | `NfipPolicies` | Texas, effective date 2014 onward | 8,512,447 | 926 | 277.7 MB | 2026-12-12 |
| NFIP Redacted Claims v3 | `NfipClaims` | Texas, loss date 2015 onward | 151,282 | 153 | 9.1 MB | 2026-11-16 |

A third reference source is the Census 2020 Texas county code file (`seeds/st48_tx_cou2020.txt`).

## Extraction

`scripts/extract_openfema.py`:

- Asks the API for Parquet, one month of data at a time, 10,000 rows per page, 6 months in parallel.
- Pages inside a month by record `id` (next page is `id` greater than the last one seen), so paging is repeatable.
- Tries each request up to 10 times with a growing wait.
- Counts rows through the API before and after. The run fails if the counts or the dataset refresh time changed.

A separate check asked for policies that started before 2014 but still ran into 2015. The API count was 0 across 61
date windows.

## Raw batches, manifest, checksums, resume

| item | rule |
|---|---|
| Batch name | UTC start time, for example `20261231T014602Z`. Folder `data_raw/<run_id>/<dataset>/` |
| Immutability | a new run makes a new folder; landed pages are set read-only |
| Checksum | SHA-256 of the response bytes, written to `<dataset>.journal.jsonl` as each page lands |
| Manifest | `docs/batches/<run_id>_<dataset>.json`, listed in `docs/manifest.json` |
| Canonical batch | named in `docs/manifest.json`; policies `20261231T014602Z`, claims `20261231T023714Z` |
| Resume | `--resume RUN_ID` checks each page on disk against the journal, then continues from the last `id` |

**History:** the first extract (Day 0) hit an API failure and was resumed before the per page journal existed. Claims
were extracted again with the journal. Both claims batches matched on rows, totals and months with no differing rows,
and the second one is canonical. The policy batch is described by `docs/day0_manifest.json`.

## Targets

| target | database | data | state |
|---|---|---|---|
| `dev` | `data_raw/dbt_dev.duckdb` | canonical Parquet batches | built |
| `ci` | `dbt/target/ci.duckdb` | synthetic CSV files in `dbt/fixtures/` | built; slim state selection on pull requests |
| `snowflake_dev` | `TEXAS_FLOOD_DEV` | dev Snowflake data | configured; bootstrap admin run completed |
| `snowflake_prod` | `TEXAS_FLOOD` | live raw tables and marts | built; Gate 6 and Gate 7 verified |
| `snowflake` | `TEXAS_FLOOD` | raw tables loaded by `scripts/load_snowflake.py` | alias of prod; built and parity checked; see [Gate 6 report](gate6_report.md) |

dbt reads raw files in place as external sources. No copy step loads them first.

## Layers

### Staging

| model | input | output | grain |
|---|---|---|---|
| `stg_nfip__policies` | policy source, `tx_county` | typed columns, county, flags, in force end date, row hash | one raw policy row (8,512,447) |
| `stg_nfip__claims` | claims source, `tx_county` | typed columns, county, total net paid, flags, row hash | one raw claim row (151,282) |

Staging removes nothing and removes no duplicates.

### Intermediate

| model | input | output | grain | rows |
|---|---|---|---|---|
| `int_policy_year_exposure` | `stg_nfip__policies`, `flood_zone_map` | earned premium (A and B), earned unit years | policy row and calendar year with in force days | 16,204,321 |
| `int_claim_loss_year` | `stg_nfip__claims`, `flood_zone_map` | loss year, paid amounts, Harvey period flag | claim row | 151,282 |
| `int_exposure_county_zone_year` | `int_policy_year_exposure` | exposure sums | county, raw zone, exposure year | 16,439 |
| `int_loss_county_zone_year` | `int_claim_loss_year` | claim and paid sums | county, raw zone, loss year | 3,102 |
| `int_term_start_county_zone_year` | `stg_nfip__policies`, `flood_zone_map` | units on terms starting in the year | county, raw zone, term start year | not reported |

### Marts

| model | input | grain | rows |
|---|---|---|---|
| `dim_county` | `tx_county` | county, plus Unknown | 255 |
| `dim_flood_zone` | `flood_zone_map` | raw rated zone, plus Unknown | 61 |
| `dim_zone_group` | `flood_zone_map` | zone group, plus Unknown | 11 |
| `dim_date` | generated | month, 2014 to 2026 | 156 |
| `dim_year` | generated | publish year | 11 |
| `agg_county_year_exposure_loss` | three county zone year models, `dim_county`, `dim_year` | county and publish year | 2,805 |
| `agg_county_zone_year_exposure_loss` | three county zone year models | county, zone group, publish year | 8,021 |
| `agg_state_year_exposure_loss` | three county zone year models | publish year | 11 |
| `agg_zone_year_exposure_loss` | three county zone year models | zone group, publish year | 114 |

The four aggregates share one macro, `dbt/macros/exposure_loss_mart.sql`, so they use the same measures and rules.
The aggregates also read the newest `asOfDate` from staging.

## Mart relationships

Each arrow is a dbt relationship test. It points from a dimension (one row per key) to a table that
refers to that key (many rows per key). Each dimension box names its key column.

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "wrappingWidth": 400}}}%%
flowchart LR
    dim_county["dim_county<br/>key: county_fips"]
    dim_year["dim_year<br/>key: calendar_year"]
    dim_zone_group["dim_zone_group<br/>key: flood_zone_group"]
    dim_county --> agg_county_year
    dim_county --> agg_county_zone_year
    dim_year --> agg_county_year
    dim_year --> agg_state_year
    dim_year --> agg_county_zone_year
    dim_year --> agg_zone_year
    dim_zone_group --> agg_county_zone_year
    dim_zone_group --> agg_zone_year
    dim_zone_group --> dim_flood_zone
```

Table names drop the `_exposure_loss` ending here. `dim_date` has no relationship to the yearly marts.

## County

| side | rule |
|---|---|
| Policy | first 5 characters of a 12-digit `censusGeoid` (policies have no county code field) |
| Claim | `countyCode` |
| Both | a value that is null, malformed or not a Texas county becomes `Unknown` |

29,972 policy rows and 153 claim rows are `Unknown`. For 62 claim rows the two county fields disagree
($4,273,291 net paid, 0.036%); `countyCode` is used and the row is flagged `is_county_mismatch`.

## Flood zone grouping and risk band

The raw `ratedFloodZone` is kept. `flood_zone_map.csv` adds a group and a risk band. A null zone is `Unknown`
(7,747 policy rows, 1,561 claim rows).

| raw codes | group |
|---|---|
| A01 to A30 | AE |
| V01 to V30 | VE |
| B, C | X |
| AHB | AH |
| AOB | AO |
| others | unchanged |

| risk band | groups |
|---|---|
| Special flood hazard | A, AE, AH, AO, A99, AR, V, VE |
| Moderate and minimal | X |
| Undetermined | D |
| Unknown | Unknown |

## Earned premium and date boundaries

Formula A (headline): premium x days in force in the year / scheduled term days. Formula B (sensitivity) divides by
the days actually in force. B is 1.07% to 1.95% above A by year.

The effective date is the first day in force; the termination and cancellation dates are the first day not in force.
The full rule is the
[date boundary convention](metric_dictionary.md#date-boundary-convention-code-dbtmacrosin_force_endsql) in the metric
dictionary. In the data, 2 rows have an invalid term and 100,480 rows were cancelled on or before the effective date.
Both earn nothing.

## Claim paid logic and ICC

| item | rule |
|---|---|
| Columns | `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount` |
| Never mixed with | the `amountPaidOn*` set |
| Year | year of `dateOfLoss` |
| ICC | inside the headline numerator, also shown alone, with an ex ICC ratio |
| Negative amounts | kept as reported |
| Harvey period | claim with loss date from 2017-08-01 to 2017-09-30 |

## Full outer join design and Unknown members

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "wrappingWidth": 400}}}%%
flowchart LR
    E[exposure aggregated<br/>to mart grain] --> J1{full outer join}
    L[losses aggregated<br/>to mart grain] --> J1
    J1 --> J2{full outer join}
    T[term start units] --> J2
    J2 --> G{county year mart only:<br/>full outer join grid}
    Grid[254 counties x 11 years] --> G
```

- Claims are never joined to individual policies. Both sides are summed to the same grain first.
- A key present on one side only is kept, with zeros for the other side. In publish years, at county x raw zone x
  year, 2,963 keys have both, 10,961 have exposure only and 2 have losses only.
- The county x year mart adds every county and year without data as a zero row (`data_status` = `no data`). The
  265 such rows have null ratios and are not counted as suppressed.
- `Unknown` is a real member of the county seed and the zone map, so no join needs a special case. `Unknown` county
  is outside the 254 county grid and appears only where it has data.

## Suppression and immaturity

- County x year, county x zone x year and zone x year rows with under 50 earned unit years or under $25,000 earned
  premium have all seven ratios set to null, with `is_suppressed` and `suppression_reason`. Exposure and paid amounts
  stay, and stay inside state totals. The state x year mart is not suppressed.
- `is_immature_paid_to_date` marks 2025. `is_developing_paid_to_date` marks 2024.

## Tests, contracts and reconciliation

| kind | what it covers |
|---|---|
| Column tests | not null, unique, relationships, accepted values, value ranges |
| Grain tests | one row per declared key in intermediate models and marts |
| Singular tests | 15 SQL checks in `dbt/tests/`, for example earned never exceeds total premium |
| Unit tests | 9 tests of the date boundaries and both premium formulas |
| Contracts | all 9 marts: a column added, dropped or retyped fails the build |
| Lint | sqlfluff on `dbt/models` |

| target | tests pass | warn | error |
|---|---|---|---|
| dev | 119 | 8 | 0 |
| ci | 120 | 6 | 0 |

Warnings count real rows that stay in the data, such as negative payments.

| reconciliation | comparisons | differences |
|---|---|---|
| staging to raw | 102 | 0 |
| intermediate to raw and Gate 1A | 185 | 0 |
| marts to raw, Gate 1A and each other | 1,893 | 0 |

## Freshness

Freshness is the newest `asOfDate` in the data, not the load time. It warns after 60 days and errors after 90.
OpenFEMA describes updates as about monthly, and its FAQ says every 30 to 60 days. Both sources passed at the last
run.

## Security and secrets

| control | state |
|---|---|
| Credentials in the repository | none. `dbt/profiles.yml` is ignored; `dbt/profiles.example.yml` holds DuckDB paths and `env_var` placeholders, with no password field |
| Snowflake sign in | [key pair](snowflake_key_pair.md) for a service user; key outside the repository, values from environment variables |
| Ignored by git | raw data, databases, Parquet, `.env`, keys, virtual environments, profile files |
| Telemetry | dbt anonymous usage statistics are off |
| API requests | carry a generic client name and no personal data |

## Cost controls for Snowflake

Live on Snowflake since Gate 6. `sql_snowflake/00_bootstrap.sql` defines:

- XSMALL warehouses with auto suspend after 60 seconds.
- A resource monitor with a 20 credit quota.
- Load only the canonical batches, once per vintage.
- Keep development and CI on DuckDB so routine work uses no credits.

## Claims vintages, snapshots and restatements

Raw batches are immutable and named by extract time. Each claims vintage is compared with the latest prior
vintage by claim id and row hash in `int_claim_vintage_history`, an incremental merge that records insert,
update, no_op and delete tombstone rows. `int_claim_current_from_vintages` rebuilds the current claim set and
a singular test proves it equals staging. Loader replay of one manifest batch is idempotent. Added source
columns append, removed columns load as null, and type changes stop the load for a quarantine decision.

Aggregate history uses dbt snapshots `snap_agg_state_year` and `snap_agg_county_year` with check strategy on
premium, claim count, paid, ratio and asOf dates. `int_state_year_restatement_history` shows each published
version and its delta from the previous version. Measured Gate 7 results are in the
[Gate 7 report](gate7_report.md).

## Monthly vintage flow

Local Airflow DAG `texas_flood_monthly` runs monthly with catchup off and one active run. It extracts
deterministic batch ids, verifies counts, checksums and freshness, quarantines bad batches, builds a
Snowflake dev candidate, runs the parity gate, and only then loads and builds prod and writes a publish
marker. Canonical pointer promotion stays a reviewed commit. Measured Gate 8 results are in the
[Gate 8 report](gate8_report.md). Operating steps are in the [runbook](runbook.md#airflow).

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "wrappingWidth": 400}}}%%
flowchart TD
    S[monthly schedule] --> X[extract new batch]
    X --> V[verify counts<br/>and checksums]
    V --> F[check asOfDate<br/>freshness]
    F --> B[candidate build<br/>and test]
    B --> D{passes?}
    D -->|yes| P[prod build and<br/>publish marker]
    D -->|no| K[quarantine batch<br/>keep previous]
```
