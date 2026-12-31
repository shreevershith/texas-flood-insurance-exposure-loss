-- One row per month of the exposure years.
with months as (

    select unnest(range(
        cast({{ var('exposure_first_year') }} * 12 as bigint),
        cast(({{ var('exposure_last_year') }} + 1) * 12 as bigint)
    )) as month_index

),

parts as (

    select
        cast(month_index // 12 as integer) as calendar_year,
        cast(month_index % 12 + 1 as integer) as month_number
    from months

)

select
    make_date(calendar_year, month_number, 1) as month_start_date,
    calendar_year,
    month_number,
    calendar_year between {{ var('publish_first_year') }} and {{ var('publish_last_year') }} as is_publish_year
from parts
