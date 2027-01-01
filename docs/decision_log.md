# Decision log

Dates are UTC. Metric wording is canonical in the [metric dictionary](metric_dictionary.md); this file records why.

"Locked" means approved and not to change without a new decision. "Active" means in use.

## 1. Texas slice

- **Date:** 2026-12-31
- **Options:** one state; national.
- **Evidence:** set by the project brief. The Texas slice is 8,512,447 policy rows and 151,282 claim rows, which
  runs on a laptop.
- **Rule:** Texas only.
- **Status:** active

## 2. Baseline year and publish years

- **Date:** 2026-12-31
- **Options:** publish from 2014; publish 2015 to 2025; include 2026.
- **Evidence:** claims are extracted from 2015. 2014 policy terms run into 2015. 2026 is partial. No term started
  before 2014 and still ran into 2015 (API count 0).
- **Rule:** load exposure from 2014; publish 2015 to 2025.
- **Status:** locked

## 3. County source

- **Date:** 2026-12-31
- **Options:** community name; census block group prefix; county code; an added reference file.
- **Evidence:** neither source has county names; policies have no county code. Claim prefix and `countyCode` agree
  on 99.959% of comparable rows.
- **Rule:** policy county from `censusGeoid`, claim county from `countyCode`, names from the Census 2020 file.
- **Status:** locked

## 4. Flood zone grouping

- **Date:** 2026-12-31 (approved at Gate 3)
- **Options:** raw codes only; group legacy codes and keep the raw code.
- **Evidence:** the FEMA field description gives the successor meanings (section 2 of the
  [Gate 3 report](gate3_report.md)).
- **Rule:** A01 to A30 to AE, V01 to V30 to VE, B and C to X, AHB to AH, AOB to AO. Keep the raw code. Add a risk
  band.
- **Status:** locked

## 5. Earned premium Formula A

- **Date:** 2026-12-31
- **Options:** A, premium spread over the scheduled term; B, spread over the days actually in force.
- **Evidence:** cancelled rows have about the same premium per day of scheduled term as other rows (median ratio
  1.014 to 1.017) however early they were cancelled, so premium looks gross. This is an inference. B is 1.07% to
  1.95% above A.
- **Rule:** A is the headline. B is published as a sensitivity.
- **Status:** locked

## 6. Net paid set

- **Date:** 2026-12-31
- **Options:** `net*PaymentAmount`; `amountPaidOn*`.
- **Evidence:** the two sets differ and must not be mixed ([Day 0 report](day0_profile_report.md), paid loss
  columns).
- **Rule:** the three net payment columns.
- **Status:** locked

## 7. ICC inclusion

- **Date:** 2026-12-31
- **Options:** include ICC in the numerator; exclude it.
- **Evidence:** the April 2021 manual refunds ICC premium as part of premium, so premium appears to include ICC
  cover (inference). The ratio barely moves either way.
- **Rule:** include, also show alone and publish an ex ICC ratio.
- **Status:** locked

## 8. Suppression

- **Date:** 2026-12-31 (changed twice)
- **Options:** `policyCount` under 50 only; earned premium thresholds of $10,000 to $100,000; combinations; a count
  based on active units or earned unit years.
- **Evidence:** Gate 1A scenarios; Gate 3 showed the count of units active in a year counts renewals about twice.
- **Rule history:**
  1. Gate 1A: `policyCount` on terms starting in the year under 50, or earned premium under $25,000.
  2. Gate 3 approval: **earned unit years under 50, or earned premium under $25,000.**
  3. Gate 4 closeout: the same rule also applies to the zone x year mart.
- **Not suppressed:** the state x year mart, and `no data` rows.
- **Status:** locked

## 9. Freshness thresholds

- **Date:** 2026-12-31
- **Options:** thresholds based on load time; on the newest `asOfDate`.
- **Evidence:** OpenFEMA says updates are about monthly, every 30 to 60 days.
- **Rule:** newest `asOfDate`; warn after 60 days, error after 90.
- **Status:** locked

## 10. Duplicate handling

- **Date:** 2026-12-31
- **Options:** remove exact copies; keep them and report the effect.
- **Evidence:** 62,085 excess policy rows and 489 excess claim rows. Redaction can make separate units look
  identical, and there is no stable identifier.
- **Rule:** keep all rows; report earned premium with and without excess copies (0.70% to 1.11% by year).
- **Status:** locked

## 11. Unknown handling

- **Date:** 2026-12-31
- **Options:** drop rows without a county or zone; map them to an `Unknown` member.
- **Evidence:** 29,972 policy rows and 153 claim rows lack a usable county; 7,747 and 1,561 lack a zone.
- **Rule:** `Unknown` is a seed row. Nothing is dropped.
- **Status:** active

## 12. Materiality of unusual rows

- **Date:** 2026-12-31
- **Options:** cap or remove unusual rows; keep them and measure their effect.
- **Evidence:** the largest change from dropping any item is 0.318% of a year's state ratio.
- **Rule:** material at 1% or more relative change in any year. Keep every row; no capping.
- **Status:** locked

## 13. Local DuckDB before a Snowflake trial

- **Date:** 2026-12-31
- **Options:** start on Snowflake; build and check locally first.
- **Evidence:** a trial is time limited and costs credits; the logic can be built and tested locally.
- **Rule:** no Snowflake trial until the local gates are approved.
- **Status:** superseded by Gate 6 live build on 2026-12-31.

## 14. Claims vintage merge and aggregate snapshots

- **Date:** 2026-12-31
- **Options:** overwrite current claims each vintage; keep every raw batch and record claim level changes.
- **Evidence:** OpenFEMA restates paid amounts by vintage, and the headline ratio must show which publication
  a number came from.
- **Rule:** immutable raw batches, incremental claim vintage history by id and row hash with delete
  tombstones, current set rebuilt from history, aggregate dbt snapshots with restatement deltas.
- **Status:** active

## 15. Environment separation and slim CI

- **Date:** 2026-12-31
- **Options:** one Snowflake database for all work; separate dev and prod databases with fixture CI.
- **Evidence:** prod holds the verified Gate 6 publication. Routine development must not overwrite it, and
  pull request CI must stay secret free.
- **Rule:** `dev` and `ci` on DuckDB, `snowflake_dev` on `TEXAS_FLOOD_DEV`, `snowflake_prod` on
  `TEXAS_FLOOD`, slim CI by cached manifest state selection with full build fallback.
- **Status:** active

## 16. Local Airflow monthly orchestration

- **Date:** 2026-12-31
- **Options:** managed Airflow; local Airflow; manual monthly runs.
- **Evidence:** the project is local and portfolio scale, Snowflake credits are bounded, and publish must
  never happen before verification and candidate checks pass.
- **Rule:** local Airflow in a separate venv, monthly schedule with catchup off, deterministic batch ids,
  quarantine on verification failure, Snowflake dev candidate before prod publish, publish marker after prod
  checks, canonical pointer promotion by reviewed commit.
- **Status:** active
