{# Additive measures of the exposure and loss marts by input: e exposure, t term starts, l losses. #}
{% macro mart_measures() %}
    {{ return({
        'e': ['policy_transaction_count', 'insured_units_active', 'earned_unit_years',
              'earned_premium_proxy_a_usd', 'earned_premium_proxy_b_usd'],
        't': ['term_start_units'],
        'l': ['claim_count', 'net_building_paid_usd', 'net_contents_paid_usd', 'net_icc_paid_usd',
              'total_net_paid_incl_icc_usd', 'total_net_paid_excl_icc_usd',
              'harvey_claim_count', 'harvey_net_paid_usd']
    }) }}
{% endmacro %}

{# Mart column names that differ from the intermediate column they sum. #}
{% macro mart_source_names() %}
    {{ return({
        'earned_premium_proxy_a_usd': 'earned_premium_proxy',
        'earned_premium_proxy_b_usd': 'earned_premium_proxy_b'
    }) }}
{% endmacro %}

{# Ratio name, numerator, denominator, scale. Columns are prefixed f. as in the mart macro. #}
{% macro mart_ratios() %}
    {{ return([
        ('loss_ratio_proxy', 'f.total_net_paid_incl_icc_usd', 'f.earned_premium_proxy_a_usd', 1),
        ('loss_ratio_proxy_excl_icc', 'f.total_net_paid_excl_icc_usd', 'f.earned_premium_proxy_a_usd', 1),
        ('loss_ratio_proxy_excl_harvey', '(f.total_net_paid_incl_icc_usd - f.harvey_net_paid_usd)',
            'f.earned_premium_proxy_a_usd', 1),
        ('loss_ratio_proxy_formula_b', 'f.total_net_paid_incl_icc_usd', 'f.earned_premium_proxy_b_usd', 1),
        ('claim_frequency_per_100_unit_years', 'f.claim_count', 'f.earned_unit_years', 100),
        ('avg_net_paid_per_claim_usd', 'f.total_net_paid_incl_icc_usd', 'f.claim_count', 1),
        ('net_paid_per_unit_year_usd', 'f.total_net_paid_incl_icc_usd', 'f.earned_unit_years', 1)
    ]) }}
{% endmacro %}
