{#
The canonical batch of a raw dataset. DuckDB reads one batch folder (or the fixtures) through the source.
A Snowflake raw table can hold several batches, so it is filtered to the canonical one.
#}
{% macro raw_batch(dataset) -%}
    {%- if target.type == 'snowflake' -%}
        (select * from {{ source('nfip_raw', dataset) }} where load_batch_id = {{ batch_id(dataset) }}) as raw_batch
    {%- else -%}
        {{ source('nfip_raw', dataset) }}
    {%- endif -%}
{%- endmacro %}
