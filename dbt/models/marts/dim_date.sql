-- One row per month of the exposure years.
with years as (

    {{ int_range(var('exposure_first_year'), var('exposure_last_year')) }}

),

months as (

    {{ int_range(1, 12) }}

)

select
    {{ date_of('y.n', 'm.n', 1) }} as month_start_date,
    y.n as calendar_year,
    m.n as month_number,
    y.n between {{ var('publish_first_year') }} and {{ var('publish_last_year') }} as is_publish_year
from years as y
cross join months as m
