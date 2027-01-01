{% snapshot snap_agg_state_year %}

{{
    config(
        unique_key='calendar_year',
        strategy='check',
        check_cols=[
            'earned_premium_proxy_a_usd',
            'claim_count',
            'total_net_paid_incl_icc_usd',
            'loss_ratio_proxy',
            'claims_max_as_of_date',
            'policies_max_as_of_date'
        ],
        invalidate_hard_deletes=true
    )
}}

    select
        *,  -- noqa: AM04
        '{{ var("claims_batch") }}' as claims_vintage_batch_id,
        '{{ var("policies_batch") }}' as policies_vintage_batch_id
    from {{ ref('agg_state_year_exposure_loss') }}

{% endsnapshot %}
