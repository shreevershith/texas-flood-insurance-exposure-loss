{#
The body of every exposure and loss mart, so all four use the same measures, join and rules.
keys: the grain, from county_fips, flood_zone_group, risk_band, calendar_year.
suppress: null the ratios of small cells and record why.
county_grid: add every county and publish year without data as a zero row marked 'no data' (county x year only).
Exposure, losses and term starts are aggregated to the grain first, then full outer joined, so a key found
on only one side is kept with zeros on the other.
#}
{% macro exposure_loss_mart(keys, suppress=false, county_grid=false) %}
{%- set measures = mart_measures() -%}
{%- set types = {
    'policy_transaction_count': 'bigint', 'insured_units_active': 'bigint', 'term_start_units': 'bigint',
    'claim_count': 'bigint', 'harvey_claim_count': 'bigint', 'earned_unit_years': 'decimal(18, 8)',
    'earned_premium_proxy_a_usd': 'decimal(18, 6)', 'earned_premium_proxy_b_usd': 'decimal(18, 6)'
} -%}
{%- set source_names = mart_source_names() -%}
{%- set all_measures = measures['e'] + measures['t'] + measures['l'] -%}
{%- set inputs = [
    ('exposure', 'e', 'int_exposure_county_zone_year', 'exposure_year'),
    ('term_starts', 't', 'int_term_start_county_zone_year', 'term_start_year'),
    ('losses', 'l', 'int_loss_county_zone_year', 'loss_year')
] %}
with
{% for name, alias, model_name, year_column in inputs %}
    {{ name }} as (

        select
            {%- for key in keys %}
                {{ year_column ~ ' as calendar_year' if key == 'calendar_year' else key }},
            {%- endfor %}
            {%- for measure in measures[alias] %}
                sum({{ source_names.get(measure, measure) }}) as {{ measure }}{{ ',' if not loop.last }}
            {%- endfor %}
        from {{ ref(model_name) }}
        where is_publish_year
        group by {% for key in keys %}{{ loop.index }}{{ ', ' if not loop.last }}{% endfor %}

    ),
{% endfor %}
    exposure_loss as (

        select
            {%- for key in keys %}
                coalesce(e.{{ key }}, l.{{ key }}) as {{ key }},
            {%- endfor %}
            {%- for measure in measures['e'] %}
                e.{{ measure }},
            {%- endfor %}
            {%- for measure in measures['l'] %}
                l.{{ measure }}{{ ',' if not loop.last }}
            {%- endfor %}
        from exposure as e
        full outer join losses as l
            on {% for key in keys %}e.{{ key }} = l.{{ key }}{{ ' and ' if not loop.last }}{% endfor %}

    ),

    totals as (

        select
            {%- for key in keys %}
                {%- if key == 'calendar_year' %}
                cast(coalesce(x.{{ key }}, t.{{ key }}) as integer) as {{ key }},
                {%- else %}
                coalesce(x.{{ key }}, t.{{ key }}) as {{ key }},
                {%- endif %}
            {%- endfor %}
            {%- for alias in ['e', 't', 'l'] %}
                {%- set outer_loop = loop %}
                {%- for measure in measures[alias] %}
                    cast(
                        coalesce({{ 't' if alias == 't' else 'x' }}.{{ measure }}, 0)
                        as {{ types.get(measure, 'decimal(18, 2)') }}
                    ) as {{ measure }}{{ ',' if not (outer_loop.last and loop.last) }}
                {%- endfor %}
            {%- endfor %}
        from exposure_loss as x
        full outer join term_starts as t
            on {% for key in keys %}x.{{ key }} = t.{{ key }}{{ ' and ' if not loop.last }}{% endfor %}

    ),

    {%- if county_grid %}

    grid as (

        select
            c.county_fips,
            y.calendar_year
        from {{ ref('dim_county') }} as c
        cross join {{ ref('dim_year') }} as y
        where c.county_fips != 'Unknown'

    ),

    filled as (

        -- Full outer join: Unknown county rows with data are outside the grid and are kept.
        select
            coalesce(t.county_fips, g.county_fips) as county_fips,
            coalesce(t.calendar_year, g.calendar_year) as calendar_year,
            {%- for measure in all_measures %}
                cast(coalesce(t.{{ measure }}, 0) as {{ types.get(measure, 'decimal(18, 2)') }}) as {{ measure }},
            {%- endfor %}
            t.county_fips is not null as has_data
        from totals as t
        full outer join grid as g
            on t.county_fips = g.county_fips and t.calendar_year = g.calendar_year

    ),
    {%- endif %}

    flagged as (

        -- A row without data is never suppressed: there is nothing to hide.
        select
            *,
            {%- if suppress %}
                has_data and earned_unit_years < {{ var('suppress_min_unit_years') }} as is_under_unit_years,
                has_data and earned_premium_proxy_a_usd < {{ var('suppress_min_earned_premium') }} as is_under_premium
            {%- else %}
                false as is_under_unit_years,
                false as is_under_premium
            {%- endif %}
        from {% if county_grid %}filled{% else %}(select *, true as has_data from totals) as t{% endif %}

    ),

    suppression as (

        select
            *,
            is_under_unit_years or is_under_premium as is_suppressed
        from flagged

    ),

    vintages as (

        select
            (select cast(max(as_of_at) as date) from {{ ref('stg_nfip__claims') }}) as claims_max_as_of_date,
            (select cast(max(as_of_at) as date) from {{ ref('stg_nfip__policies') }}) as policies_max_as_of_date

    )

select
    {%- for key in keys %}
        f.{{ key }},
    {%- endfor %}
    {%- for measure in all_measures %}
        f.{{ measure }},
    {%- endfor %}
    {%- for name, numerator, denominator, scale in mart_ratios() %}
        case
            when not f.is_suppressed and {{ denominator }} > 0
                then cast({{ numerator }} as double) * {{ scale }} / cast({{ denominator }} as double)
        end as {{ name }},
    {%- endfor %}
    {%- if county_grid %}
        case when f.has_data then 'has data' else 'no data' end as data_status,
    {%- endif %}
    {%- if suppress %}
        f.is_suppressed,
        case
            when f.is_under_unit_years and f.is_under_premium then 'unit years and earned premium under threshold'
            when f.is_under_unit_years then 'earned unit years under threshold'
            when f.is_under_premium then 'earned premium under threshold'
        end as suppression_reason,
    {%- endif %}
    f.calendar_year = {{ var('immature_loss_year') }} as is_immature_paid_to_date,
    f.calendar_year = {{ var('developing_loss_year') }} as is_developing_paid_to_date,
    v.claims_max_as_of_date,
    v.policies_max_as_of_date
from suppression as f
cross join vintages as v
{% endmacro %}
