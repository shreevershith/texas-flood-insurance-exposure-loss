-- Suppressed rows carry no ratio, keep their reason, and are exactly the rows with data under a threshold.
{% for mart in ['agg_county_year_exposure_loss', 'agg_county_zone_year_exposure_loss', 'agg_zone_year_exposure_loss'] %}
    select '{{ mart }}' as mart
    from {{ ref(mart) }}
    where
        (is_suppressed and coalesce({{ mart_ratios() | map(attribute=0) | join(', ') }}) is not null)
        or is_suppressed != (suppression_reason is not null)
        or is_suppressed != (
            {% if mart == 'agg_county_year_exposure_loss' %}data_status = 'has data' and {% endif %}(
                earned_unit_years < {{ var('suppress_min_unit_years') }}
                or earned_premium_proxy_a_usd < {{ var('suppress_min_earned_premium') }}
            )
        )
    {% if not loop.last %}union all{% endif %}
{% endfor %}
