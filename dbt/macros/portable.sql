{# Null-ignoring least and greatest. DuckDB ignores nulls; Snowflake returns null if any argument is null. #}
{% macro least_non_null(a, b) -%}
    coalesce(least({{ a }}, {{ b }}), {{ a }}, {{ b }})
{%- endmacro %}

{% macro greatest_non_null(a, b) -%}
    coalesce(greatest({{ a }}, {{ b }}), {{ a }}, {{ b }})
{%- endmacro %}

{# Integers from first to last inclusive, one column n. first and last are whole numbers known at compile time. #}
{% macro int_range(first, last) -%}
    select cast(s.generated_number + {{ first - 1 }} as integer) as n
    from ({{ dbt.generate_series(last - first + 1) }}) as s
{%- endmacro %}

{% macro date_of(year, month, day) -%}
    {{ adapter.dispatch('date_of', 'tx_flood')(year, month, day) }}
{%- endmacro %}

{% macro default__date_of(year, month, day) -%}
    make_date({{ year }}, {{ month }}, {{ day }})
{%- endmacro %}

{% macro snowflake__date_of(year, month, day) -%}
    date_from_parts({{ year }}, {{ month }}, {{ day }})
{%- endmacro %}
