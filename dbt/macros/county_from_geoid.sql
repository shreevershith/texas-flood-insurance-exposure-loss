{# First five characters of a 12-digit census block group GeoID; null for anything else. DuckDB syntax. #}
{% macro county_from_geoid(column) -%}
    case when regexp_full_match({{ column }}, '[0-9]{12}') then left({{ column }}, 5) end
{%- endmacro %}
