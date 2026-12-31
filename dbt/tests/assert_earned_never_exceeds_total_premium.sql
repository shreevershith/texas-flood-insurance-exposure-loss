-- Summed over years, earned premium stays between zero and the row's total premium (negative for refunds).
select
    policy_record_id,
    max(total_premium_usd) as total_premium,
    sum(earned_premium_proxy) as earned
from {{ ref('int_policy_year_exposure') }}
group by policy_record_id
having
    sum(earned_premium_proxy) > greatest(max(total_premium_usd), 0) + 0.001
    or sum(earned_premium_proxy) < least(max(total_premium_usd), 0) - 0.001
