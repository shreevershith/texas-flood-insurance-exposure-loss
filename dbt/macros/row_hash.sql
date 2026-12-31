{# Hash of every raw column except id, so exact copies share a value. DuckDB syntax. #}
{% macro row_hash() -%}
    md5(cast(row(*columns(* exclude (id))) as varchar))
{%- endmacro %}
