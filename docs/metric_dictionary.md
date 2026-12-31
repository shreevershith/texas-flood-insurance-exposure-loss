# Metric dictionary (draft, Gate 4)

Nothing here is published. "Locked" means approved at the Day 0 review, the Gate 1A brief or the Gate 1A review.

## Data freshness

| source | max `asOfDate` | OpenFEMA dataset refresh | canonical batch |
|---|---|---|---|
| policies | 2026-12-12 | 2026-12-30T18:41:17Z | 20261231T014602Z |
| claims | 2026-11-16 | 2026-11-16T19:24:11Z | 20261231T023714Z |

## Headline metric: loss year paid to date loss ratio proxy

Net paid to date on claims with `dateOfLoss` in the year, divided by the earned premium proxy for the
same calendar year. A proxy, not an actuarial loss ratio: payments are as of the claims freshness date,
premium is modelled from policy terms, and recent years are immature.

## Locked

| item | rule |
|---|---|
| Numerator columns | `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount` (never mixed with `amountPaidOn*`) |
| Year of numerator | loss year (`dateOfLoss`) |
| Denominator name | earned premium proxy, from `totalInsurancePremiumOfThePolicy` |
| Exposure count | sum of `policyCount` |
| Exact duplicate rows | stay in the primary denominator; reported as a sensitivity |
| Policy county | first 5 characters of a 12-digit `censusGeoid` |
| Claim county | `countyCode` |
| County names | Census 2020 reference (`dbt/seeds/tx_county.csv`), 254 counties plus `Unknown` |
| Flood zone | `ratedFloodZone`; null is `Unknown` |
| Published years | 2015 to 2025 |
| Earned premium formula | **A**: premium x days in force in the year / scheduled term days |
| ICC | inside the headline numerator, and also shown on its own |
| Suppression | county, county x zone and zone-year marts: null every ratio when earned unit years < 50 or formula A earned premium proxy < $25,000 (changed at Gate 3 approval; was term-start `policyCount`) |
| Suppressed rows | stay inside state totals |
| Source freshness | max `asOfDate`; warn after 60 days, error after 90 |

## Date boundary convention (code: `dbt/macros/in_force_end.sql`)

| item | rule |
|---|---|
| Effective date | inclusive |
| Termination date | exclusive |
| Cancellation date | exclusive |
| Scheduled term days | termination date minus effective date |
| Actual in-force end | earlier of termination and cancellation (when present), never before effective |
| Invalid term | zero earned premium, quality flag, row stays countable |

## Intermediate grains

| model | one row per | notes |
|---|---|---|
| `int_policy_year_exposure` | policy row and calendar year with in-force days above zero | 2014 to 2026; publish flag 2015 to 2025 |
| `int_claim_loss_year` | claim row | totals with and without ICC; Harvey period flag |
| `int_exposure_county_zone_year` | county, raw rated zone, exposure year | rows without in-force days are absent |
| `int_loss_county_zone_year` | county, raw rated zone, loss year | |

| measure | definition |
|---|---|
| Earned unit years | `policyCount` x in-force days in year / days in that year |
| Policy transaction count | distinct policy record id in force in the year |
| Insured units active | sum of `policyCount` over rows in force at any time in the year. **Not** the suppression count |
| Term start units | sum of `policyCount` over rows whose term starts in the year. Companion measure |

## Mart grains

| model | one row per |
|---|---|
| `agg_county_year_exposure_loss` | county and publish year |
| `agg_county_zone_year_exposure_loss` | county, grouped flood zone and publish year |
| `agg_state_year_exposure_loss` | publish year |
| `agg_zone_year_exposure_loss` | grouped flood zone and publish year |
| `dim_county`, `dim_flood_zone`, `dim_date` | county; raw rated zone; month of 2014 to 2026 |
| `dim_zone_group`, `dim_year` | grouped zone plus Unknown; publish year |

A key with only exposure, only losses or only term starts is kept, with zeros for the rest. The county-year mart also
holds every Texas county and publish year without data as a zero row (`data_status` = `no data`, ratios null,
not suppressed).

## Mart ratios

All are null when the row is suppressed or the denominator is not above zero.

| column | numerator / denominator |
|---|---|
| `loss_ratio_proxy` (headline) | net paid incl ICC / earned premium A |
| `loss_ratio_proxy_excl_icc` | net paid excl ICC / earned premium A |
| `loss_ratio_proxy_excl_harvey` | net paid incl ICC less Harvey period claims / earned premium A |
| `loss_ratio_proxy_formula_b` | net paid incl ICC / earned premium B |
| `claim_frequency_per_100_unit_years` | 100 x claims / earned unit years |
| `avg_net_paid_per_claim_usd` | net paid incl ICC / claims (zero payment claims included) |
| `net_paid_per_unit_year_usd` | net paid incl ICC / earned unit years |

## Risk band

| band | grouped zones |
|---|---|
| Special flood hazard | A, AE, AH, AO, A99, AR, V, VE |
| Moderate and minimal | X |
| Undetermined | D |
| Unknown | Unknown |

## Immaturity

| flag | loss year |
|---|---|
| `is_immature_paid_to_date` | 2025 |
| `is_developing_paid_to_date` | 2024 |

Data dates are columns on every aggregate mart row: `claims_max_as_of_date`, `policies_max_as_of_date`.

## 2017 Harvey context

The 2017 state loss ratio proxy of 26.1 includes $9,052,743,323 net paid on claims dated August and September 2017 (Harvey period). Excluding those claims it is 0.046. Never show 26.1 without both figures.

## Materiality of unusual rows (locked)

Material when dropping the item moves any publish year's state loss ratio proxy by 1% or more, relatively.
Every row stays in the data with its quality flags or warning test. No capping, no removal.
Figures are publish years 2015 to 2025 (`gate4_report.md`, section 1).

| item | rows | largest ratio change | verdict |
|---|---|---|---|
| Premium above $100,000 | 26 | 0.208% (2021) | not material |
| `policyCount` above 500 | 7 | not in the ratio | not material |
| Negative building paid | 22 | 0.318% (2022) | not material |
| Negative contents paid | 12 | 0.009% (2019) | not material |
| ICC paid above $30,000 | 2 | 0.005% (2017) | not material |

## Required companion measures

Publish these beside every headline ratio.

| measure | definition |
|---|---|
| Formula B sensitivity | same numerator; denominator = premium x days in force in the year / actual days in force |
| Ex ICC sensitivity | numerator without `netIccPaymentAmount`; same formula A denominator |
| ICC net paid | `netIccPaymentAmount` on its own |
| Suppression disclosure | suppressed county-year count, suppressed earned premium share and suppressed net paid share, by year (`gate1a_report.md`, section 10) |

## Inferences (not FEMA definitions)

| inference | basis | if wrong |
|---|---|---|
| Premium on a cancelled row is **gross**, not net of refund (inferred) | matched cancelled and not cancelled rows, `gate1a_report.md` section 4 | the formula A denominator would be too low; compare the B sensitivity |
| `totalInsurancePremiumOfThePolicy` **includes ICC** premium (inferred) | the April 2021 manual refunds ICC premium as part of premium | ICC paid would be in the numerator without its premium; see the ex ICC sensitivity |

## Open

| item | status |
|---|---|
| none | |
