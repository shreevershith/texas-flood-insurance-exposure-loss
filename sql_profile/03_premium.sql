-- name: premium_columns_by_year_and_proxy
with src as (
    select eff_year, txn_proxy,
        totalInsurancePremiumOfThePolicy::bigint as totalInsurancePremiumOfThePolicy, policyCost::bigint as policyCost,
        federalPolicyFee::bigint as federalPolicyFee, hfiaaSurcharge::bigint as hfiaaSurcharge, iccPremium::bigint as iccPremium,
        reserveFundAssessment::bigint as reserveFundAssessment, communityProbationSurcharge::bigint as communityProbationSurcharge,
        fullRiskPremium::bigint as fullRiskPremium
    from v_policies
), long as (
    select * from src unpivot include nulls (amount for column_name in (
        totalInsurancePremiumOfThePolicy, policyCost, federalPolicyFee, hfiaaSurcharge, iccPremium,
        reserveFundAssessment, communityProbationSurcharge, fullRiskPremium))
)
select column_name, eff_year, txn_proxy, count(*) as row_count,
    count(*) - count(amount) as null_count,
    count(*) filter (where amount = 0) as zero_count,
    count(*) filter (where amount < 0) as negative_count,
    sum(amount) as total
from long group by all order by 1, 2, 3;

-- name: premium_policycost_identity
-- policyCost is defined as premium + reserve fund assessment + federal policy fee + HFIAA surcharge.
with d as (
    select eff_year,
        policyCost - (totalInsurancePremiumOfThePolicy + coalesce(reserveFundAssessment, 0)
                      + coalesce(federalPolicyFee, 0) + coalesce(hfiaaSurcharge, 0)) as diff,
        coalesce(communityProbationSurcharge, 0) as probation
    from v_policies
)
select eff_year, count(*) as row_count, count(*) - count(diff) as not_testable,
    count(*) filter (where diff = 0) as exact, count(*) filter (where diff <> 0) as differs,
    count(*) filter (where diff <> 0 and diff = probation) as differs_by_probation_surcharge,
    sum(diff) as total_diff
from d group by 1 order by 1;

-- name: premium_overlap_same_term
-- Groups = same property proxy and same policyEffectiveDate. A group is a PROXY, not a proven policy.
with g as (
    select count(*) as n,
        count(distinct id) as ids,
        count(*) filter (where txn_proxy = '1_negative_amount') as neg_rows,
        count(*) filter (where txn_proxy = '2_cancelled') as cancelled_rows,
        count(*) filter (where txn_proxy = '3_endorsed_after_effective') as endorsed_rows,
        count(distinct totalInsurancePremiumOfThePolicy) as distinct_premiums,
        sum(totalInsurancePremiumOfThePolicy) as premium_sum,
        max(totalInsurancePremiumOfThePolicy) as premium_max
    from v_policies
    group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate
)
select
    case when n = 1 then 'single row' when neg_rows > 0 then 'multi: has negative'
         when cancelled_rows > 0 then 'multi: has cancelled' when endorsed_rows > 0 then 'multi: has endorsed'
         else 'multi: no change flag' end as group_type,
    count(*) as group_count, sum(n) as row_count, sum(neg_rows) as negative_rows, sum(cancelled_rows) as cancelled_rows,
    sum(endorsed_rows) as endorsed_rows,
    count(*) filter (where distinct_premiums > 1) as groups_with_differing_premium,
    sum(premium_sum) as premium_sum_all_rows, sum(premium_max) as premium_sum_one_row_per_group
from g group by 1 order by 1;

-- name: premium_overlap_intervals
-- Same property proxy, a later term starting before the previous term's termination date.
with t as (
    select policyEffectiveDate as s, policyTerminationDate as e, totalInsurancePremiumOfThePolicy as prem,
        lag(policyTerminationDate) over w as prev_e, lag(policyEffectiveDate) over w as prev_s
    from v_policies
    where censusGeoid is not null and originalConstructionDate is not null and originalNBDate is not null
    window w as (partition by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone
                 order by policyEffectiveDate, policyTerminationDate, id)
)
select
    count(*) as rows_tested,
    count(*) filter (where prev_e > s) as rows_overlapping_previous,
    count(*) filter (where prev_e > s and prev_s = s) as overlap_same_start,
    count(*) filter (where prev_e > s and prev_s <> s) as overlap_different_start,
    sum(prem) filter (where prev_e > s) as premium_on_overlapping_rows,
    sum(prem) as premium_on_all_tested_rows
from t;

-- name: premium_cancellation_timing
-- How cancellation date relates to the term, and whether cancelled rows carry a reduced premium.
select
    case when cancellationDateOfFloodPolicy is null then '0 not cancelled'
         when cancellationDateOfFloodPolicy <= policyEffectiveDate then '1 cancel on or before effective'
         when cancellationDateOfFloodPolicy < policyTerminationDate then '2 cancel inside term'
         when cancellationDateOfFloodPolicy = policyTerminationDate then '3 cancel equals termination'
         else '4 cancel after termination' end as timing,
    count(*) as row_count,
    median(date_diff('day', policyEffectiveDate, policyTerminationDate)) as median_term_days,
    median(date_diff('day', policyEffectiveDate, cancellationDateOfFloodPolicy)) as median_days_to_cancel,
    median(totalInsurancePremiumOfThePolicy) as median_premium,
    sum(totalInsurancePremiumOfThePolicy) as premium_total,
    sum(policyCost) as policy_cost_total
from v_policies group by 1 order by 1;

-- name: premium_denominator_candidates
-- Calendar-year earned amounts under three rules, pro rata by day. Nothing is deduplicated.
with t as (
    select totalInsurancePremiumOfThePolicy as premium, policyCost as cost, policyEffectiveDate as s,
        policyTerminationDate as e,
        greatest(least(coalesce(cancellationDateOfFloodPolicy, policyTerminationDate), policyTerminationDate),
                 policyEffectiveDate) as c
    from v_policies where policyTerminationDate > policyEffectiveDate
), y as (select unnest(range(2015, 2027)) as yr),
d as (
    select yr, premium, cost, date_diff('day', s, e) as term,
        greatest(date_diff('day', greatest(s, make_date(yr, 1, 1)), least(e, make_date(yr + 1, 1, 1))), 0) as days_full,
        greatest(date_diff('day', greatest(s, make_date(yr, 1, 1)), least(c, make_date(yr + 1, 1, 1))), 0) as days_cut
    from t join y on s < make_date(yr + 1, 1, 1) and e > make_date(yr, 1, 1)
)
select yr as calendar_year,
    round(sum(premium * days_full / term)) as premium_ignore_cancel,
    round(sum(premium * days_cut / term)) as premium_stop_at_cancel,
    round(sum(cost * days_cut / term)) as policy_cost_stop_at_cancel
from d group by 1 order by 1;
