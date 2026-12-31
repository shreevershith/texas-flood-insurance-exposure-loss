{# Hash of every raw column except id, so exact copies share a value. Values differ between engines. #}
{% macro row_hash() -%}
    {{ adapter.dispatch('row_hash', 'tx_flood')() }}
{%- endmacro %}

{% macro default__row_hash() -%}
    md5(cast(row(*columns(* exclude (id))) as varchar))
{%- endmacro %}

{# scripts/load_snowflake.py computes the hash at load time, over the source columns only. #}
{% macro snowflake__row_hash() -%}
    load_row_hash
{%- endmacro %}
