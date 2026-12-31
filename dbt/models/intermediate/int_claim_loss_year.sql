-- One row per claim row.
with claims as (

    select
        *,
        cast(extract(year from loss_date) as integer) as loss_year
    from {{ ref('stg_nfip__claims') }}

)

select
    c.claim_record_id,
    c.batch_id,
    c.loss_date,
    c.loss_year,
    cast(extract(month from c.loss_date) as integer) as loss_month,
    c.county_fips,
    c.rated_flood_zone,
    z.zone_group as flood_zone_group,
    z.risk_band,
    c.net_building_paid_usd,
    c.net_contents_paid_usd,
    c.net_icc_paid_usd,
    c.total_net_paid_usd as total_net_paid_incl_icc_usd,
    coalesce(c.net_building_paid_usd, 0)
    + coalesce(c.net_contents_paid_usd, 0) as total_net_paid_excl_icc_usd,
    c.is_county_mismatch,
    c.is_invalid_loss_date,
    c.is_invalid_county,
    c.is_unknown_flood_zone,
    -- A date window, not a statement about the cause of each loss.
    coalesce(c.loss_date between cast('2017-08-01' as date) and cast('2017-09-30' as date), false) as is_harvey_period,
    coalesce(c.loss_year between {{ var('publish_first_year') }} and {{ var('publish_last_year') }}, false)
        as is_publish_year
from claims as c
left join {{ ref('flood_zone_map') }} as z
    on c.rated_flood_zone = z.rated_flood_zone
