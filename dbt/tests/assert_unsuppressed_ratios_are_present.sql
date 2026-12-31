-- With earned premium above zero, an unsuppressed row has every ratio whose denominator is above zero.
{% set marts = ['agg_county_year_exposure_loss', 'agg_county_zone_year_exposure_loss',
    'agg_state_year_exposure_loss', 'agg_zone_year_exposure_loss'] %}

{% set suppressed_marts = [
    'agg_county_year_exposure_loss', 'agg_county_zone_year_exposure_loss', 'agg_zone_year_exposure_loss'
] %}

{% for mart in marts %}
    select '{{ mart }}' as mart
    from {{ ref(mart) }}
    where
        earned_premium_proxy_a_usd > 0
        {% if mart in suppressed_marts %}and not is_suppressed{% endif %}
        and (
            loss_ratio_proxy is null
            or loss_ratio_proxy_excl_icc is null
            or loss_ratio_proxy_excl_harvey is null
            or (earned_premium_proxy_b_usd > 0 and loss_ratio_proxy_formula_b is null)
            or (earned_unit_years > 0 and claim_frequency_per_100_unit_years is null)
            or (earned_unit_years > 0 and net_paid_per_unit_year_usd is null)
            or (claim_count > 0 and avg_net_paid_per_claim_usd is null)
        )
    {% if not loop.last %}union all{% endif %}
{% endfor %}
