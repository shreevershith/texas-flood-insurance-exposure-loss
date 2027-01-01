-- Gate 9 Snowflake Semantic View over published marts.
-- Run as a role with CREATE SEMANTIC VIEW on TEXAS_FLOOD.SEMANTIC and SELECT on MARTS.
create or replace semantic view texas_flood.semantic.texas_flood_exposure_loss
  tables (
    county_year as texas_flood.marts.agg_county_year_exposure_loss
      primary key (county_fips, calendar_year)
      comment = 'County year exposure and loss mart',
    county as texas_flood.marts.dim_county
      primary key (county_fips)
      comment = 'Texas counties plus Unknown',
    year_dim as texas_flood.marts.dim_year
      primary key (calendar_year)
      comment = 'Publish years with immaturity flags'
  )
  relationships (
    county_year_to_county as county_year (county_fips) references county,
    county_year_to_year as county_year (calendar_year) references year_dim
  )
  facts (
    county_year.earned_premium_proxy_a as earned_premium_proxy_a_usd comment = 'Earned premium proxy formula A',
    county_year.earned_premium_proxy_b as earned_premium_proxy_b_usd comment = 'Earned premium proxy formula B sensitivity',
    county_year.earned_unit_years_fact as earned_unit_years comment = 'Earned unit years',
    county_year.claim_count_fact as claim_count comment = 'Claim count',
    county_year.net_paid_incl_icc as total_net_paid_incl_icc_usd comment = 'Net paid including ICC',
    county_year.net_paid_excl_icc as total_net_paid_excl_icc_usd comment = 'Net paid excluding ICC',
    county_year.net_icc_paid as net_icc_paid_usd comment = 'Net ICC paid',
    county_year.harvey_net_paid as harvey_net_paid_usd comment = 'Net paid on August September 2017 Harvey period claims'
  )
  dimensions (
    county.county_name_dim as county.county_name comment = 'County name',
    county_year.calendar_year_dim as calendar_year comment = 'Loss and exposure calendar year',
    county_year.is_suppressed_dim as is_suppressed comment = 'Thin county year ratio suppression flag',
    county_year.suppression_reason_dim as suppression_reason comment = 'Suppression reason',
    year_dim.is_immature_dim as year_dim.is_immature_paid_to_date comment = '2025 immature paid to date',
    year_dim.is_developing_dim as year_dim.is_developing_paid_to_date comment = '2024 developing paid to date'
  )
  metrics (
    county_year.earned_premium_proxy_a_total as sum(county_year.earned_premium_proxy_a) comment = 'Earned premium proxy A total',
    county_year.net_paid_incl_icc_total as sum(county_year.net_paid_incl_icc) comment = 'Net paid including ICC total',
    county_year.loss_ratio_proxy as sum(county_year.net_paid_incl_icc) / nullif(sum(county_year.earned_premium_proxy_a), 0) comment = 'Loss year paid to date loss ratio proxy. 2017 includes Harvey period paid and must be shown with ex Harvey value.',
    county_year.loss_ratio_excl_harvey as (sum(county_year.net_paid_incl_icc) - sum(county_year.harvey_net_paid)) / nullif(sum(county_year.earned_premium_proxy_a), 0) comment = 'Loss ratio proxy excluding August September 2017 Harvey period claims',
    county_year.loss_ratio_excl_icc as sum(county_year.net_paid_excl_icc) / nullif(sum(county_year.earned_premium_proxy_a), 0) comment = 'Loss ratio proxy excluding ICC',
    county_year.claim_frequency_per_100_unit_years as 100 * sum(county_year.claim_count_fact) / nullif(sum(county_year.earned_unit_years_fact), 0) comment = 'Claims per 100 earned unit years'
  )
  comment = 'Texas flood exposure and loss semantic view. Suppressed county years remain in totals. 2024 developing and 2025 immature paid to date.';
