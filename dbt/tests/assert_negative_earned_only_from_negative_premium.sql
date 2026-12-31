select
    policy_record_id,
    exposure_year,
    total_premium_usd,
    earned_premium_proxy
from {{ ref('int_policy_year_exposure') }}
where earned_premium_proxy < 0 and total_premium_usd >= 0
