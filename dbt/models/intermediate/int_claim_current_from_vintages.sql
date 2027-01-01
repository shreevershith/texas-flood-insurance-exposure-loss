-- Current claim set rebuilt from vintage history: latest vintage per claim,
-- tombstones removed. A singular test proves this equals staging.
with latest as (

    select *
    from (
        select
            *,
            row_number() over (
                partition by claim_record_id
                order by vintage_batch_id desc
            ) as rn
        from {{ ref('int_claim_vintage_history') }}
    )
    where rn = 1 and not is_tombstone

)

select
    claim_record_id,
    vintage_batch_id,
    row_hash,
    as_of_at,
    loss_date,
    county_fips,
    rated_flood_zone,
    net_building_paid_usd,
    net_contents_paid_usd,
    net_icc_paid_usd,
    total_net_paid_usd
from latest
