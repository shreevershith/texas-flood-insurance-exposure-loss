{% for model_name in ['int_claim_loss_year', 'int_loss_county_zone_year'] %}
    select '{{ model_name }}' as model_name
    from {{ ref(model_name) }}
    where
        total_net_paid_incl_icc_usd
        != coalesce(net_building_paid_usd, 0) + coalesce(net_contents_paid_usd, 0) + coalesce(net_icc_paid_usd, 0)
        or total_net_paid_excl_icc_usd
        != coalesce(net_building_paid_usd, 0) + coalesce(net_contents_paid_usd, 0)
    {% if not loop.last %}union all{% endif %}
{% endfor %}
