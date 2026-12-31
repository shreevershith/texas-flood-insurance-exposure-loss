-- One row per policy row per calendar year with in-force days above zero.
-- Boundary convention: effective inclusive, termination and cancellation exclusive (see the in_force_end macro).
-- Earned premium proxy is Formula A: total premium x in-force days in the year / scheduled term days.
with policies as (

    select
        *,
        {{ dbt.datediff('policy_effective_date', 'policy_termination_date', 'day') }} as term_days, -- noqa: LT05
        {{ in_force_end('policy_effective_date', 'policy_termination_date', 'cancellation_date') }} as end_date
    from {{ ref('stg_nfip__policies') }}

),

years as (

    select
        yr as exposure_year,
        {{ date_of('yr', 1, 1) }} as year_start,
        {{ date_of('yr + 1', 1, 1) }} as next_year_start
    from (
        select n as yr
        from ({{ int_range(var('exposure_first_year'), var('exposure_last_year')) }}) as r
    ) as calendar

),

overlap as (

    select
        p.*,
        y.exposure_year,
        {{ dbt.datediff('y.year_start', 'y.next_year_start', 'day') }} as days_in_year, -- noqa: LT05
        {{ dbt.datediff(
            'greatest(p.policy_effective_date, y.year_start)', 'least(p.end_date, y.next_year_start)', 'day'
        ) }} as in_force_days_in_year
    from policies as p
    inner join years as y
        on p.policy_effective_date < y.next_year_start and p.end_date > y.year_start
    -- Invalid terms have no in-force days; they stay countable and flagged in staging.
    where p.term_days > 0 and p.end_date > p.policy_effective_date

)

select
    o.policy_record_id,
    o.batch_id,
    o.exposure_year,
    o.county_fips,
    o.rated_flood_zone,
    z.zone_group as flood_zone_group,
    z.risk_band,
    o.policy_count,
    o.total_premium_usd,
    o.term_days as scheduled_term_days,
    o.end_date as in_force_end_date,
    o.in_force_days_in_year,
    o.is_invalid_term_dates,
    o.is_invalid_cancellation_date,
    o.is_invalid_county,
    o.is_unknown_flood_zone,
    cast(round(cast(o.total_premium_usd * o.in_force_days_in_year as double) / o.term_days, 6) as decimal(18, 6))
        as earned_premium_proxy,
    -- Sensitivity only. Formula B divides by the days actually in force instead of the scheduled term.
    cast(round(
        cast(o.total_premium_usd * o.in_force_days_in_year as double)
        / {{ dbt.datediff('o.policy_effective_date', 'o.end_date', 'day') }}, 6
    ) as decimal(18, 6)) as earned_premium_proxy_b,
    cast(round(cast(o.policy_count * o.in_force_days_in_year as double) / o.days_in_year, 8) as decimal(18, 8))
        as earned_unit_years,
    o.exposure_year between {{ var('publish_first_year') }} and {{ var('publish_last_year') }} as is_publish_year
from overlap as o
left join {{ ref('flood_zone_map') }} as z
    on o.rated_flood_zone = z.rated_flood_zone
