-- One row per raw claim row. Nothing is deduplicated or dropped; problems are flagged.
with source as (

    select
        *,
        {{ row_hash() }} as row_hash
    from {{ source('nfip_raw', 'claims') }}

),

renamed as (

    select
        cast(id as bigint) as claim_record_id,
        {{ batch_id('claims') }} as batch_id,
        row_hash,
        cast(asofdate as timestamp) as as_of_at,
        cast(dateofloss as date) as loss_date,
        cast(countycode as varchar) as reported_county_code,
        cast(censusgeoid as varchar) as census_geoid,
        {{ county_from_geoid('censusGeoid') }} as geoid_county_fips,
        coalesce(cast(ratedfloodzone as varchar), 'Unknown') as rated_flood_zone,
        cast(netbuildingpaymentamount as decimal(18, 2)) as net_building_paid_usd,
        cast(netcontentspaymentamount as decimal(18, 2)) as net_contents_paid_usd,
        cast(neticcpaymentamount as decimal(18, 2)) as net_icc_paid_usd
    from source

)

select
    r.claim_record_id,
    r.batch_id,
    r.row_hash,
    r.as_of_at,
    r.loss_date,
    r.reported_county_code,
    r.census_geoid,
    r.geoid_county_fips,
    r.rated_flood_zone,
    r.net_building_paid_usd,
    r.net_contents_paid_usd,
    r.net_icc_paid_usd,
    coalesce(c.county_fips, 'Unknown') as county_fips,
    coalesce(r.net_building_paid_usd, 0)
    + coalesce(r.net_contents_paid_usd, 0)
    + coalesce(r.net_icc_paid_usd, 0) as total_net_paid_usd,
    -- False when either side is missing: the two cannot be compared.
    coalesce(r.geoid_county_fips != r.reported_county_code, false) as is_county_mismatch,
    coalesce(r.loss_date is null or r.loss_date > cast(r.as_of_at as date), true) as is_invalid_loss_date,
    c.county_fips is null as is_invalid_county,
    r.rated_flood_zone = 'Unknown' as is_unknown_flood_zone
from renamed as r
left join {{ ref('tx_county') }} as c
    on r.reported_county_code = c.county_fips
