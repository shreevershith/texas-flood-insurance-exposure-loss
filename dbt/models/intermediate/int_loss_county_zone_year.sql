-- One row per county, raw rated flood zone and loss year.
select
    county_fips,
    rated_flood_zone,
    flood_zone_group,
    risk_band,
    loss_year,
    is_publish_year,
    count(*) as claim_count,
    sum(net_building_paid_usd) as net_building_paid_usd,
    sum(net_contents_paid_usd) as net_contents_paid_usd,
    sum(net_icc_paid_usd) as net_icc_paid_usd,
    sum(total_net_paid_incl_icc_usd) as total_net_paid_incl_icc_usd,
    sum(total_net_paid_excl_icc_usd) as total_net_paid_excl_icc_usd,
    count(case when is_harvey_period then 1 end) as harvey_claim_count,
    coalesce(sum(case when is_harvey_period then total_net_paid_incl_icc_usd end), 0) as harvey_net_paid_usd
from {{ ref('int_claim_loss_year') }}
group by county_fips, rated_flood_zone, flood_zone_group, risk_band, loss_year, is_publish_year
