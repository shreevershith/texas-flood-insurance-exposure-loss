-- Both formulas by publish year against the Gate 1A totals, which are rounded to whole dollars.
-- The reference applies to the canonical batches only, so the ci target skips it.
{{ config(enabled=target.name != 'ci') }}

with built as (

    select
        exposure_year,
        sum(earned_premium_proxy) as earned_a,
        sum(earned_premium_proxy_b) as earned_b
    from {{ ref('int_policy_year_exposure') }}
    where is_publish_year
    group by exposure_year

)

select
    r.exposure_year,
    r.earned_premium_proxy_a,
    b.earned_a,
    r.earned_premium_proxy_b,
    b.earned_b
from {{ ref('gate1a_earned_by_year') }} as r
full outer join built as b
    on r.exposure_year = b.exposure_year
where
    coalesce(abs(r.earned_premium_proxy_a - b.earned_a) > 1, true)
    or coalesce(abs(r.earned_premium_proxy_b - b.earned_b) > 1, true)
