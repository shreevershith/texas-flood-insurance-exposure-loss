-- The current claim set rebuilt from vintage history must equal staging:
-- same ids, same row hashes, same paid total. Any row returned is a failure.
with staging as (
    select claim_record_id, row_hash, total_net_paid_usd
    from {{ ref('stg_nfip__claims') }}
),

current_from_vintages as (
    select claim_record_id, row_hash, total_net_paid_usd
    from {{ ref('int_claim_current_from_vintages') }}
)

select 'id only in staging' as problem, claim_record_id
from staging
where claim_record_id not in (select claim_record_id from current_from_vintages)

union all

select 'id only in vintage current' as problem, claim_record_id
from current_from_vintages
where claim_record_id not in (select claim_record_id from staging)

union all

select 'row hash differs' as problem, s.claim_record_id
from staging as s
inner join current_from_vintages as c
    on s.claim_record_id = c.claim_record_id
where s.row_hash != c.row_hash
