-- Every county (Unknown aside) has exactly one row per publish year, and no such row lies outside that grid.
with grid as (

    select
        c.county_fips,
        y.calendar_year
    from {{ ref('dim_county') }} as c
    cross join {{ ref('dim_year') }} as y
    where c.county_fips != 'Unknown'

),

mart as (

    select
        county_fips,
        calendar_year,
        count(*) as row_total
    from {{ ref('agg_county_year_exposure_loss') }}
    where county_fips != 'Unknown'
    group by county_fips, calendar_year

)

select
    g.county_fips as grid_county,
    m.county_fips as mart_county,
    m.row_total
from grid as g
full outer join mart as m
    on g.county_fips = m.county_fips and g.calendar_year = m.calendar_year
where g.county_fips is null or m.county_fips is null or m.row_total != 1
