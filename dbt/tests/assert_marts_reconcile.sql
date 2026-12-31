-- Each mart against its source totals by year (and zone). Any differing sum is returned.
{% set measures = mart_measures() %}
{% set source_names = mart_source_names() %}
{% set exposure = measures['e'] %}
{% set losses = measures['l'] %}
{% set columns = exposure + measures['t'] + losses %}
{% set checks = [] %}
{% for column in columns %}
    {% set model_name, year_column = ('int_exposure_county_zone_year', 'exposure_year') if column in exposure
        else ('int_loss_county_zone_year', 'loss_year') if column in losses
        else ('int_term_start_county_zone_year', 'term_start_year') %}
    {% do checks.append(('agg_county_year_exposure_loss', 'calendar_year', model_name, year_column,
        source_names.get(column, column), column, 'is_publish_year')) %}
    {% do checks.append(('agg_county_zone_year_exposure_loss', 'calendar_year', model_name, year_column,
        source_names.get(column, column), column, 'is_publish_year')) %}
    {% do checks.append(('agg_state_year_exposure_loss', 'calendar_year', 'agg_county_year_exposure_loss',
        'calendar_year', column, column, 'true')) %}
    {% do checks.append(('agg_zone_year_exposure_loss', "flood_zone_group || '|' || calendar_year",
        'agg_county_zone_year_exposure_loss', "flood_zone_group || '|' || calendar_year", column, column, 'true')) %}
{% endfor %}

{% for mart, mart_key, model_name, source_key, source_column, column, filter in checks %}
    select
        '{{ mart }}' as mart,
        '{{ column }}' as measure,
        cast(coalesce(m.key_value, s.key_value) as varchar) as key_value
    from (
        select
            {{ mart_key }} as key_value,
            sum({{ column }}) as total
        from {{ ref(mart) }}
        group by 1
    ) as m
    full outer join (
        select
            {{ source_key }} as key_value,
            sum({{ source_column }}) as total
        from {{ ref(model_name) }}
        where {{ filter }}
        group by 1
    ) as s
        on m.key_value = s.key_value
    where coalesce(m.total, 0) != coalesce(s.total, 0)
    {% if not loop.last %}union all{% endif %}
{% endfor %}
