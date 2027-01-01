-- One row per claim per observed claims vintage, plus delete tombstones.
-- Raw batches stay immutable. This incremental merge records what each new
-- canonical batch changed, by stable claim id and row hash. Replaying the
-- same batch merges on the same key. A backfill batch older than the newest
-- vintage records history but emits no tombstones, so it cannot delete claims
-- that a newer vintage still holds.
{{
    config(
        materialized='incremental',
        unique_key=['claim_record_id', 'vintage_batch_id'],
        incremental_strategy='merge',
        on_schema_change='append_new_columns'
    )
}}
with incoming as (

    select
        claim_record_id,
        batch_id as vintage_batch_id,
        row_hash,
        as_of_at,
        loss_date,
        county_fips,
        rated_flood_zone,
        net_building_paid_usd,
        net_contents_paid_usd,
        net_icc_paid_usd,
        total_net_paid_usd
    from {{ ref('stg_nfip__claims') }}

)
{% if is_incremental() %}
    ,

    prior_latest as (

        select *
        from (
            select
                *,
                row_number() over (
                    partition by claim_record_id
                    order by vintage_batch_id desc
                ) as rn
            from {{ this }}
            where vintage_batch_id < (select max(i2.vintage_batch_id) from incoming as i2)
        )
        where rn = 1 and not is_tombstone

    ),

    classified as (

        select
            i.claim_record_id,
            i.vintage_batch_id,
            i.row_hash,
            i.as_of_at,
            i.loss_date,
            i.county_fips,
            i.rated_flood_zone,
            i.net_building_paid_usd,
            i.net_contents_paid_usd,
            i.net_icc_paid_usd,
            i.total_net_paid_usd,
            case
                when p.claim_record_id is null then 'insert'
                when p.row_hash != i.row_hash then 'update'
                else 'no_op'
            end as change_type,
            false as is_tombstone
        from incoming as i
        left join prior_latest as p
            on i.claim_record_id = p.claim_record_id

    ),

    tombstones as (

        select
            p.claim_record_id,
            (select max(i2.vintage_batch_id) from incoming as i2) as vintage_batch_id,
            p.row_hash,
            p.as_of_at,
            p.loss_date,
            p.county_fips,
            p.rated_flood_zone,
            p.net_building_paid_usd,
            p.net_contents_paid_usd,
            p.net_icc_paid_usd,
            p.total_net_paid_usd,
            'delete' as change_type,
            true as is_tombstone
        from prior_latest as p
        where not exists (
            select 1 from incoming as i
            where i.claim_record_id = p.claim_record_id
        )
        -- Only the newest vintage can delete. An older backfill must not
        -- tombstone claims that a newer vintage still holds.
        and not exists (
            select 1 from {{ this }} as h
            where h.vintage_batch_id > (select max(i2.vintage_batch_id) from incoming as i2)
        )

    )

    select * from classified
    union all
    select * from tombstones
{% else %}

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
        total_net_paid_usd,
        'insert' as change_type,
        false as is_tombstone
    from incoming
{% endif %}
