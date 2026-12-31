{# First five characters of a 12-digit census block group GeoID; null for anything else. #}
{% macro county_from_geoid(column) -%}
    case when {{ adapter.dispatch('is_block_group_geoid', 'tx_flood')(column) }} then left({{ column }}, 5) end
{%- endmacro %}

{% macro default__is_block_group_geoid(column) -%}
    regexp_full_match({{ column }}, '[0-9]{12}')
{%- endmacro %}

{# Snowflake regexp_like matches the whole string. #}
{% macro snowflake__is_block_group_geoid(column) -%}
    regexp_like({{ column }}, '[0-9]{12}')
{%- endmacro %}
