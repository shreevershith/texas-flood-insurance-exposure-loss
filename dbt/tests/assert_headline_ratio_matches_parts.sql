-- Headline ratio = net paid including ICC / Formula A earned premium proxy.
{% set marts = ['agg_county_year_exposure_loss', 'agg_county_zone_year_exposure_loss',
    'agg_state_year_exposure_loss', 'agg_zone_year_exposure_loss'] %}

{% for mart in marts %}
    select '{{ mart }}' as mart
    from {{ ref(mart) }}
    where
        loss_ratio_proxy is not null
        and abs(
            loss_ratio_proxy
            - cast(total_net_paid_incl_icc_usd as double) / cast(earned_premium_proxy_a_usd as double)
        ) > 1e-9
    {% if not loop.last %}union all{% endif %}
{% endfor %}
