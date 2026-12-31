{% set pairs = [('policies', 'stg_nfip__policies'), ('claims', 'stg_nfip__claims')] %}

{% for source_name, model_name in pairs %}
    select
        '{{ model_name }}' as model_name,
        staged.row_total as staged_rows,
        raw.row_total as raw_rows
    from (select count(*) as row_total from {{ ref(model_name) }}) as staged
    cross join (select count(*) as row_total from {{ source('nfip_raw', source_name) }}) as raw
    where staged.row_total != raw.row_total
    {% if not loop.last %}union all{% endif %}
{% endfor %}
