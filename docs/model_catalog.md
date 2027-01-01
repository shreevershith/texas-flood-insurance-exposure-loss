# Model catalog

Every source, seed and model. Grain and flow diagrams are in [architecture](architecture.md); measure definitions
are in the [metric dictionary](metric_dictionary.md).

## Shared measure columns

The four aggregate marts have the same measures:

- **Exposure:** `policy_transaction_count`, `insured_units_active`, `earned_unit_years`,
  `earned_premium_proxy_a_usd`, `earned_premium_proxy_b_usd`, `term_start_units`
- **Loss:** `claim_count`, `net_building_paid_usd`, `net_contents_paid_usd`, `net_icc_paid_usd`,
  `total_net_paid_incl_icc_usd`, `total_net_paid_excl_icc_usd`, `harvey_claim_count`, `harvey_net_paid_usd`
- **Ratios (seven):** `loss_ratio_proxy`, `loss_ratio_proxy_excl_icc`, `loss_ratio_proxy_excl_harvey`,
  `loss_ratio_proxy_formula_b`, `claim_frequency_per_100_unit_years`, `avg_net_paid_per_claim_usd`,
  `net_paid_per_unit_year_usd`
- **Labels:** `is_immature_paid_to_date`, `is_developing_paid_to_date`, `claims_max_as_of_date`,
  `policies_max_as_of_date`

## Sources

### `nfip_raw.policies`

| | |
|---|---|
| Purpose | canonical Texas policy batch, read in place |
| Grain | one raw policy row |
| Key columns | `id` |
| Main measures | `totalInsurancePremiumOfThePolicy`, `policyCount` |
| Upstream | OpenFEMA `NfipPolicies` v3; fixtures on `ci` |
| Downstream | `stg_nfip__policies` |
| Protected by | page SHA-256 checksums; freshness on `asOfDate` |

### `nfip_raw.claims`

| | |
|---|---|
| Purpose | canonical Texas claim batch, read in place |
| Grain | one raw claim row |
| Key columns | `id` |
| Main measures | three net payment amounts |
| Upstream | OpenFEMA `NfipClaims` v3; fixtures on `ci` |
| Downstream | `stg_nfip__claims` |
| Protected by | page SHA-256 checksums; freshness on `asOfDate` |

## Seeds

### `tx_county`

| | |
|---|---|
| Purpose | Texas county names |
| Grain | county, plus `Unknown` (255 rows) |
| Key columns | `county_fips`, `county_name` |
| Upstream | Census 2020 file, built by `scripts/build_seeds.py` with a checksum check |
| Downstream | both staging models, `dim_county` |
| Protected by | unique and not null; county relationship tests |

### `flood_zone_map`

| | |
|---|---|
| Purpose | zone group, risk band and FEMA meaning for each rated zone |
| Grain | raw rated zone, plus `Unknown` (61 rows) |
| Key columns | `rated_flood_zone`, `zone_group`, `risk_band` |
| Upstream | OpenFEMA data dictionary |
| Downstream | intermediate models, `dim_flood_zone`, `dim_zone_group` |
| Protected by | unique and not null; staging accepted values and relationship tests |

### `gate1a_earned_by_year`

| | |
|---|---|
| Purpose | reference totals from Gate 1A, used only by a test |
| Grain | exposure year |
| Key columns | `exposure_year` |
| Main measures | `earned_premium_proxy_a`, `earned_premium_proxy_b` |
| Upstream | `sql_gate1a`, [Gate 1A report](gate1a_report.md) |
| Downstream | `assert_earned_matches_gate1a` (dev only) |
| Protected by | unique and not null on the year |

## Staging

### `stg_nfip__policies`

| | |
|---|---|
| Purpose | type, flag and locate each policy row |
| Grain | one raw policy row |
| Key columns | `policy_record_id`, `county_fips`, `rated_flood_zone`, term dates, `row_hash` |
| Main measures | `total_premium_usd`, `policy_count` |
| Upstream | policy source, `tx_county` |
| Downstream | `int_policy_year_exposure`, `int_term_start_county_zone_year`, mart data dates |
| Protected by | unique id, ranges, zone and county tests, `assert_staging_keeps_every_raw_row`, `assert_term_dates_valid` and `assert_cancellation_dates_valid` (warn) |

### `stg_nfip__claims`

| | |
|---|---|
| Purpose | type, flag and locate each claim |
| Grain | one raw claim row |
| Key columns | `claim_record_id`, `county_fips`, `rated_flood_zone`, `loss_date`, `row_hash` |
| Main measures | three net payments, `total_net_paid_usd` |
| Upstream | claim source, `tx_county` |
| Downstream | `int_claim_loss_year`, mart data dates |
| Protected by | unique id, payment ranges, zone and county tests, `assert_staging_keeps_every_raw_row`, `assert_claim_county_mismatch_reconciles` |

## Intermediate

### `int_policy_year_exposure`

| | |
|---|---|
| Purpose | split each term into calendar years and earn its premium |
| Grain | policy row and year with in force days above zero |
| Key columns | `policy_record_id`, `exposure_year` |
| Main measures | `earned_premium_proxy`, `earned_premium_proxy_b`, `earned_unit_years` |
| Upstream | `stg_nfip__policies`, `flood_zone_map` |
| Downstream | `int_exposure_county_zone_year` |
| Protected by | grain test, 9 unit tests, `assert_earned_never_exceeds_total_premium`, `assert_negative_earned_only_from_negative_premium`, `assert_earned_matches_gate1a` |

### `int_claim_loss_year`

| | |
|---|---|
| Purpose | give each claim a loss year, zone group and Harvey period flag |
| Grain | claim |
| Key columns | `claim_record_id`, `loss_year`, `county_fips`, `rated_flood_zone` |
| Main measures | paid with and without ICC |
| Upstream | `stg_nfip__claims`, `flood_zone_map` |
| Downstream | `int_loss_county_zone_year` |
| Protected by | unique id, year range, `assert_paid_components_reconcile`, `assert_claim_paid_by_year_matches_staging` |

### `int_exposure_county_zone_year`

| | |
|---|---|
| Purpose | exposure summed for the marts |
| Grain | county, raw rated zone, exposure year |
| Key columns | the grain, plus `flood_zone_group`, `risk_band` |
| Main measures | earned premium, unit years, counts |
| Upstream | `int_policy_year_exposure` |
| Downstream | all four aggregate marts |
| Protected by | grain test, county relationship, range tests, `assert_marts_reconcile` |

### `int_loss_county_zone_year`

| | |
|---|---|
| Purpose | losses summed for the marts |
| Grain | county, raw rated zone, loss year |
| Key columns | the grain, plus `flood_zone_group`, `risk_band` |
| Main measures | claim counts, paid amounts, Harvey period amounts |
| Upstream | `int_claim_loss_year` |
| Downstream | all four aggregate marts |
| Protected by | grain test, county relationship, `assert_marts_reconcile` |

### `int_term_start_county_zone_year`

| | |
|---|---|
| Purpose | units on terms starting in a year (the Gate 1A count) |
| Grain | county, raw rated zone, term start year |
| Key columns | the grain |
| Main measures | `term_start_units` |
| Upstream | `stg_nfip__policies`, `flood_zone_map` |
| Downstream | all four aggregate marts |
| Protected by | grain test, not null, `assert_marts_reconcile` |

## Dimensions

Every dimension and mart has an enforced contract.

| dimension | purpose | grain | key columns | upstream | downstream | tests |
|---|---|---|---|---|---|---|
| `dim_county` | county names | county plus Unknown | `county_fips` | `tx_county` | county marts | unique, relationships, grid test |
| `dim_flood_zone` | raw zone detail | raw zone plus Unknown | `rated_flood_zone` | `flood_zone_map` | exposure declaration | unique, relationship to zone group |
| `dim_zone_group` | zone group, risk band, meaning, sort order | group plus Unknown | `flood_zone_group` | `flood_zone_map` | zone marts, `dim_flood_zone` | unique, not null, relationships |
| `dim_date` | months of 2014 to 2026 | month | `month_start_date` | generated | exposure declaration | unique, not null |
| `dim_year` | publish years with immaturity and Harvey flags | publish year | `calendar_year` | generated | all aggregate marts | unique, relationships |

## Aggregate marts

Downstream for all four is the `texas_flood_dashboard` exposure. PBIP and TMDL files are built and Desktop refresh is pending verification.

### `agg_county_year_exposure_loss`

| | |
|---|---|
| Purpose | county trend, with every county and year present |
| Grain | county and publish year |
| Key columns | `county_fips`, `calendar_year`, `data_status`, `is_suppressed` |
| Main measures | shared measures |
| Upstream | three county zone year models, `dim_county`, `dim_year` |
| Protected by | grain, relationships, `assert_county_year_grid_is_complete`, `assert_no_data_rows_are_zero_and_null`, `assert_suppressed_ratios_are_null`, `assert_unsuppressed_ratios_are_present`, `assert_marts_reconcile` |

### `agg_county_zone_year_exposure_loss`

| | |
|---|---|
| Purpose | county detail by zone group |
| Grain | county, zone group, publish year |
| Key columns | `county_fips`, `flood_zone_group`, `risk_band`, `calendar_year`, `is_suppressed` |
| Main measures | shared measures |
| Upstream | three county zone year models |
| Protected by | grain, relationships, suppression tests, `assert_marts_reconcile` |

### `agg_state_year_exposure_loss`

| | |
|---|---|
| Purpose | Texas totals by year; not suppressed |
| Grain | publish year |
| Key columns | `calendar_year` |
| Main measures | shared measures |
| Upstream | three county zone year models |
| Protected by | unique year, relationship, `assert_headline_ratio_matches_parts`, `assert_marts_reconcile` |

### `agg_zone_year_exposure_loss`

| | |
|---|---|
| Purpose | Texas by zone group and year |
| Grain | zone group and publish year |
| Key columns | `flood_zone_group`, `risk_band`, `calendar_year`, `is_suppressed` |
| Main measures | shared measures |
| Upstream | three county zone year models |
| Protected by | grain, relationships, suppression tests, `assert_marts_reconcile` |
