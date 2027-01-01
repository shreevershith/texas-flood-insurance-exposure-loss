-- Restatement history for the state year mart, from the dbt snapshot.
-- Each row is one published version of one year. Deltas compare with the
-- previous version, so a later vintage that restates paid losses or earned
-- premium is visible instead of overwriting the earlier publication.
with versions as (

    select
        calendar_year,
        claims_vintage_batch_id,
        policies_vintage_batch_id,
        claims_max_as_of_date,
        policies_max_as_of_date,
        earned_premium_proxy_a_usd,
        claim_count,
        total_net_paid_incl_icc_usd,
        loss_ratio_proxy,
        dbt_valid_from,
        dbt_valid_to,
        row_number() over (
            partition by calendar_year
            order by dbt_valid_from
        ) as version_number
    from {{ ref('snap_agg_state_year') }}

)

select
    calendar_year,
    version_number,
    claims_vintage_batch_id,
    policies_vintage_batch_id,
    claims_max_as_of_date,
    policies_max_as_of_date,
    earned_premium_proxy_a_usd,
    claim_count,
    total_net_paid_incl_icc_usd,
    loss_ratio_proxy,
    dbt_valid_from,
    dbt_valid_to,
    dbt_valid_to is null as is_current_version,
    total_net_paid_incl_icc_usd
    - lag(total_net_paid_incl_icc_usd) over (
        partition by calendar_year order by version_number
    ) as total_net_paid_change_usd,
    earned_premium_proxy_a_usd
    - lag(earned_premium_proxy_a_usd) over (
        partition by calendar_year order by version_number
    ) as earned_premium_change_usd,
    loss_ratio_proxy
    - lag(loss_ratio_proxy) over (
        partition by calendar_year order by version_number
    ) as loss_ratio_change
from versions
