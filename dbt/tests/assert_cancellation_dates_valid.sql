-- Cancellation before the effective date or after termination. Warns; the rows stay flagged.
{{ config(severity='warn') }}

select
    policy_record_id,
    policy_effective_date,
    cancellation_date,
    policy_termination_date
from {{ ref('stg_nfip__policies') }}
where is_invalid_cancellation_date
