-- Empty grid rows: zero measures, no ratio, not suppressed.
{% set measures = mart_measures() %}

select
    county_fips,
    calendar_year
from {{ ref('agg_county_year_exposure_loss') }}
where
    data_status = 'no data'
    and (
        {% for measure in measures['e'] + measures['t'] + measures['l'] %}
            {{ measure }} != 0 or
        {% endfor %}
        coalesce({{ mart_ratios() | map(attribute=0) | join(', ') }}) is not null
        or is_suppressed
    )
