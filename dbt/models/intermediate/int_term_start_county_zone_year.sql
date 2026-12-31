-- One row per county, raw rated flood zone and term start year. Gate 1A counted units this way, so rows
-- that were cancelled before taking effect or have invalid terms are included.
with policies as (

    select
        *,
        cast(extract(year from policy_effective_date) as integer) as term_start_year
    from {{ ref('stg_nfip__policies') }}
    where policy_effective_date is not null

)

select
    p.county_fips,
    p.rated_flood_zone,
    z.zone_group as flood_zone_group,
    z.risk_band,
    p.term_start_year,
    p.term_start_year between {{ var('publish_first_year') }} and {{ var('publish_last_year') }} as is_publish_year,
    sum(p.policy_count) as term_start_units
from policies as p
left join {{ ref('flood_zone_map') }} as z
    on p.rated_flood_zone = z.rated_flood_zone
group by p.county_fips, p.rated_flood_zone, z.zone_group, z.risk_band, p.term_start_year
