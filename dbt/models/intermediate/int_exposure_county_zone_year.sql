-- One row per county, raw rated flood zone and exposure year.
-- insured_units_active counts every row in force at any time in the year, so a renewal within the year counts
-- twice. It is not the Gate 1A suppression count (units on terms starting in the year).
select
    county_fips,
    rated_flood_zone,
    flood_zone_group,
    risk_band,
    exposure_year,
    is_publish_year,
    count(distinct policy_record_id) as policy_transaction_count,
    sum(policy_count) as insured_units_active,
    sum(earned_unit_years) as earned_unit_years,
    sum(earned_premium_proxy) as earned_premium_proxy,
    sum(earned_premium_proxy_b) as earned_premium_proxy_b
from {{ ref('int_policy_year_exposure') }}
group by county_fips, rated_flood_zone, flood_zone_group, risk_band, exposure_year, is_publish_year
