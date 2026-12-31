{% macro batch_id(dataset) -%}
    '{{ "fixture" if target.name == "ci" else var(dataset ~ "_batch") }}'
{%- endmacro %}
