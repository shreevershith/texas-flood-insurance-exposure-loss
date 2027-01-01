# Owner guide

The project in plain language, from the ground up. Written by Shreevershith Kollabettu as a learning project and
reference. Terms are in the [glossary](glossary.md).
Exact rules are in the [metric dictionary](metric_dictionary.md).

## 1. What the project does

The National Flood Insurance Program (NFIP) sells flood insurance. FEMA publishes two anonymised files: one of
policies and one of claims. This project takes the Texas rows and answers: in each year, county and flood zone, how
much premium was earned, how much was paid, and how do they compare?

The pipeline downloads the data, keeps the downloaded files unchanged, cleans and flags them, summarises them into
tables, and tests those tables. It runs locally with DuckDB, dbt, Snowflake and Airflow. Power BI Project files are built and Desktop refresh is pending verification.

**Self check**

1. What are the two inputs? *A policy file and a claim file for Texas.*
2. Is there a dashboard? *No. It is planned.*

## 2. Grain

Grain means "what one row stands for". Getting it wrong counts things twice.

| table | one row is | example row means |
|---|---|---|
| `stg_nfip__policies` | one policy period | one term, say 1 March 2020 to 1 March 2021 |
| `int_policy_year_exposure` | one policy period in one calendar year | the 2020 part of that term |
| `stg_nfip__claims` | one claim | one loss with its paid amounts |
| `agg_county_year_exposure_loss` | one county in one year | all of one county in 2017 |
| `agg_county_zone_year_exposure_loss` | one county, zone group and year | zone AE in one county in 2017 |

A term that crosses New Year becomes two rows in `int_policy_year_exposure`. That is why that table has 16,204,321
rows from 8,512,447 policy rows. Counting rows there does not count policies.

**Self check**

1. Why more rows in the intermediate table? *One term can cover two or more calendar years.*
2. What is one row of the zone x year mart? *One flood zone group in one publish year.*

## 3. Earned premium

A customer pays for a year of cover up front. The insurer "earns" it day by day. If a term starts in March, only
part of the premium belongs to that calendar year.

Formula A: premium x days in force in the year / days in the scheduled term.

**Worked example using fixture numbers.** These are synthetic test rows from `dbt/fixtures/policies.csv`, not real
policies. Policy 2 has:

| field | fixture value |
|---|---|
| premium | 600 |
| effective date | 2020-03-01 |
| termination date | 2021-03-01 |
| cancellation date | 2020-09-01 |

- Scheduled term: 2020-03-01 up to, not including, 2021-03-01 = 365 days.
- Days in force: 2020-03-01 up to, not including, 2020-09-01 = 184 days.
- Formula A for 2020: 600 x 184 / 365 = **302.47**.
- Formula B (sensitivity): 600 x 184 / 184 = **600.00**.
- Earned unit years: 1 unit x 184 / 366 (2020 has 366 days) = **0.50**.

A assumes the 600 is the price before any refund, so half a term earns about half. B assumes the 600 is already what
the insurer kept. The data suggests A is right, but that is an inference: FEMA does not say.

**Self check**

1. Does the cancellation day count? *No. It is the first day not in force.*
2. Which formula is the headline? *A.*
3. What would a policy cancelled on its first day earn? *Nothing under both.*

## 4. Loss ratio proxy

Loss ratio proxy = net paid on claims with a loss date in the year / earned premium of that year.

Why "proxy" and not a true calendar year loss ratio:

- An insurer's calendar year loss ratio uses booked losses in that year, including changes to reserves for older
  losses and estimates for claims not yet paid. This data has payments only, no reserves.
- Payments are counted by loss year and "paid to date", so a recent year can still grow.
- Premium is modelled from policy terms, not taken from accounts.
- Expenses, reinsurance and fees are not handled.

Example from the data: the 2017 state ratio proxy of 26.1 includes $9,052,743,323 net paid on claims dated August
and September 2017. Excluding those claims it is 0.046. Across 2015 to 2025 the ratio is 2.481, or 0.576 without
that window.

**Self check**

1. Why can the 2025 figure change? *Claims from 2025 are still being paid.*
2. Is 26.1 a normal year? *No. Quote it only with 0.046 and the Harvey paid amount.*

## 5. Why claims and policies do not join row by row

The files are redacted. There is no policy number or property identifier shared between them, so a claim cannot be
matched to the policy that paid it. Matching on county, zone and dates would guess, and would attach one claim to
many policies.

So both sides are summed to the same level first (county, zone, year), then joined. A group with premium but no
claims is kept with zero losses. A group with claims but no premium is kept too.

**Self check**

1. What is joined, rows or sums? *Sums.*
2. What if a join dropped groups without claims? *Premium would vanish and ratios would look too high.*

## 6. County and mismatches

Claims have a county code. Policies do not, but they have a census block group code (`censusGeoid`) whose first five
digits are the state and county. Values that are missing or not a Texas county become `Unknown`, so nothing is lost
from totals.

62 claims have a county code that differs from their block group code. That is 0.036% of net paid. The county code is
used, and the row is flagged.

**Self check**

1. Why is `Unknown` a row? *So its premium and losses stay in the totals.*
2. Which field wins for a claim? *`countyCode`.*

## 7. Flood zone grouping

The data holds many zone codes, including old numbered ones. FEMA's field description says which belong together:
A01 to A30 mean the same as AE, V01 to V30 the same as VE, and B and C the same as X. The project groups them and
keeps the raw code beside the group.

A, AE, AH, AO, A99, AR, V and VE are special flood hazard areas. X is moderate or minimal risk. D is undetermined.

From 2015 to 2025, X held 53.6% of earned premium and 51.1% of net paid; AE held 36.7% and 44.1%.

**Self check**

1. Is the raw code lost? *No.*
2. Is zone X free of flood loss? *No. It holds about half of net paid here.*

## 8. Duplicates

62,085 policy rows and 489 claim rows are extra copies: identical in every field except the record `id`. They stay.

Redaction removes the details that would tell two real units apart, for example two identical flats in one building.
Deleting copies could delete real exposure. What can be done is to measure the effect: without the extra policy
copies, earned premium would be 0.70% to 1.11% lower by year.

**Self check**

1. Can we prove they are errors? *No.*
2. How big is the effect? *About 1% of premium.*

## 9. Suppression

A county with a handful of policies can show a huge ratio from one claim. That number says more about chance than
about risk. So ratios are hidden when a cell has under 50 earned unit years or under $25,000 earned premium. The
premium and paid amounts stay visible and stay in the totals.

In the county x year mart 1,072 rows are suppressed. They hold between 0.217% and 0.433% of state premium in any
year. A further 265 county-years have no data at all; they appear as zero rows and are not counted as suppressed.

Suppression does not remove all volatility. A catastrophe year gives very high ratios even in large counties.

**Self check**

1. Are suppressed rows deleted? *No. Only their ratios are null.*
2. Is a `no data` row suppressed? *No.*

## 10. Freshness and asOfDate

`asOfDate` is the date a record was created or last updated in FEMA's source system. The newest one in a batch says
how current the data is. Download time does not: old data can be downloaded today.

Policies are as of 2026-12-12 and claims as of 2026-11-16. The build warns when the newest date is more than 60 days
old and fails past 90.

**Self check**

1. Is `asOfDate` the loss date? *No.*
2. Why not use download time? *It would call stale data fresh.*

## 11. Contracts, unit tests and reconciliation

| tool | plain meaning | example |
|---|---|---|
| Contract | a promise about a table's columns and types | renaming a mart column fails the build |
| Unit test | made up input, expected output | a term over 29 February has 366 days |
| Data test | a rule checked on the real rows | suppressed rows have null ratios |
| Reconciliation | totals compared along the pipeline | mart net paid equals raw net paid |

The last run had no test errors and 0 reconciliation differences (102, 185 and 1,893 comparisons). The warnings that
remain are real unusual rows, kept on purpose.

**Self check**

1. Do unit tests prove the data is right? *No. They prove the logic handles chosen cases.*
2. What does reconciliation catch? *Rows or money lost or double counted between layers.*

## 12. Reading order

1. [README](../README.md)
2. This guide
3. [Metric dictionary](metric_dictionary.md)
4. [Architecture](architecture.md)
5. [Model catalog](model_catalog.md)
6. `dbt/macros/in_force_end.sql`
7. `dbt/models/staging/`
8. `dbt/models/intermediate/int_policy_year_exposure.sql`
9. `dbt/macros/exposure_loss_mart.sql`
10. `dbt/tests/` and the unit tests in `dbt/models/intermediate/_int_models.yml`
11. [Gate 4 report](gate4_report.md)
12. [Interview walkthrough](interview_walkthrough.md)

**Self check**

1. Where is the premium calculation? *`int_policy_year_exposure.sql`.*
2. Where are the rules shared by all four aggregate marts? *`exposure_loss_mart.sql`.*
