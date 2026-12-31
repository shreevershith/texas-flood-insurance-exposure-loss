-- One row per publish year.
with years as (

    select n as year_number
    from ({{ int_range(var('publish_first_year'), var('publish_last_year')) }}) as r

)

select
    cast(year_number as integer) as calendar_year,
    year_number = {{ var('immature_loss_year') }} as is_immature_paid_to_date,
    year_number = {{ var('developing_loss_year') }} as is_developing_paid_to_date,
    year_number = {{ var('harvey_year') }} as is_harvey_year
from years
