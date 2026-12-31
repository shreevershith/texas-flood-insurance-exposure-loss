-- Termination on or before the effective date. Expected in the raw data, so it warns; the rows stay flagged.
{{ config(severity='warn') }}

select
    policy_record_id,
    policy_effective_date,
    policy_termination_date
from {{ ref('stg_nfip__policies') }}
where is_invalid_term_dates
