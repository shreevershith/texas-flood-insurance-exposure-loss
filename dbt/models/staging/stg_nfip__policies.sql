-- One row per raw policy row. Nothing is deduplicated or dropped; problems are flagged.
with source as (

    select
        *,
        {{ row_hash() }} as row_hash
    from {{ source('nfip_raw', 'policies') }}

),

renamed as (

    select
        cast(id as bigint) as policy_record_id,
        {{ batch_id('policies') }} as batch_id,
        row_hash,
        cast(asofdate as timestamp) as as_of_at,
        cast(censusgeoid as varchar) as census_geoid,
        {{ county_from_geoid('censusGeoid') }} as geoid_county_fips,
        coalesce(cast(ratedfloodzone as varchar), 'Unknown') as rated_flood_zone,
        cast(occupancytype as integer) as occupancy_type,
        cast(policyeffectivedate as date) as policy_effective_date,
        cast(policyterminationdate as date) as policy_termination_date,
        cast(cancellationdateoffloodpolicy as date) as cancellation_date,
        cast(cancellationvoidancereasoncode as varchar) as cancellation_reason_code,
        cast(totalinsurancepremiumofthepolicy as bigint) as total_premium_usd,
        cast(policycount as integer) as policy_count
    from source

)

select
    r.policy_record_id,
    r.batch_id,
    r.row_hash,
    r.as_of_at,
    r.census_geoid,
    coalesce(c.county_fips, 'Unknown') as county_fips,
    r.rated_flood_zone,
    r.occupancy_type,
    r.policy_effective_date,
    r.policy_termination_date,
    r.cancellation_date,
    r.cancellation_reason_code,
    {{ dbt.datediff('r.policy_effective_date', 'r.policy_termination_date', 'day') }} as scheduled_term_days, -- noqa: LT05
    -- First day no longer in force (exclusive). See the in_force_end macro for the boundary convention.
    {{ in_force_end('r.policy_effective_date', 'r.policy_termination_date', 'r.cancellation_date') }}
        as in_force_end_date,
    r.total_premium_usd,
    r.policy_count,
    r.policy_effective_date is null
    or r.policy_termination_date is null
    or r.policy_termination_date <= r.policy_effective_date as is_invalid_term_dates,
    coalesce(
        r.cancellation_date < r.policy_effective_date
        or r.cancellation_date > r.policy_termination_date,
        false
    ) as is_invalid_cancellation_date,
    c.county_fips is null as is_invalid_county,
    r.rated_flood_zone = 'Unknown' as is_unknown_flood_zone
from renamed as r
left join {{ ref('tx_county') }} as c
    on r.geoid_county_fips = c.county_fips
