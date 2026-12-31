{#
Snowflake uses the bootstrap schemas by their exact names (STAGING, INTERMEDIATE, MARTS).
DuckDB keeps everything in one schema, which the scripts and reconciliations read.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if target.type == 'snowflake' and custom_schema_name is not none -%}
        {{ custom_schema_name | trim }}
    {%- else -%}
        {{ target.schema }}
    {%- endif -%}
{%- endmacro %}
