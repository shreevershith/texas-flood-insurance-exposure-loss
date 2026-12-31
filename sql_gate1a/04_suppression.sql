-- County-year grid: 254 counties x 2015-2025. Unknown is excluded from county ratios.
-- policy_count = sum(policyCount) of rows whose term starts in the year (annual policies in the county).
create or replace table county_year as
with grid as (
    select county_fips as county, unnest(range(2015, 2026)) as yr from county_ref where county_fips <> 'Unknown'
), n as (
    select county, eff_year as yr, sum(units) as policy_count from v_pol group by all
), e as (
    select county, yr, sum(earned_a) as earned_a, sum(earned_b) as earned_b from earned group by all
), l as (
    select county, loss_year as yr, count(*) as claims, sum(net_total) as net_paid from v_clm group by all
)
select county, yr, coalesce(policy_count, 0) as policy_count, coalesce(earned_a, 0) as earned_a,
    coalesce(earned_b, 0) as earned_b, coalesce(claims, 0) as claims, coalesce(net_paid, 0) as net_paid
from grid left join n using (county, yr) left join e using (county, yr) left join l using (county, yr);

create or replace view county_year_long as
select 'A' as formula, county, yr, policy_count, claims, net_paid, earned_a as earned from county_year
union all
select 'B', county, yr, policy_count, claims, net_paid, earned_b from county_year;

create or replace view county_year_banded as
select *,
    case when policy_count = 0 then '0: 0' when policy_count < 11 then '1: 1-10' when policy_count < 50 then '2: 11-49'
         when policy_count < 100 then '3: 50-99' when policy_count < 500 then '4: 100-499'
         when policy_count < 1000 then '5: 500-999' else '6: 1000+' end as policy_band,
    case when earned <= 0 then 'a: 0' when earned < 10000 then 'b: <10k' when earned < 25000 then 'c: 10k-25k'
         when earned < 50000 then 'd: 25k-50k' when earned < 100000 then 'e: 50k-100k'
         when earned < 500000 then 'f: 100k-500k' when earned < 1000000 then 'g: 500k-1M'
         when earned < 10000000 then 'h: 1M-10M' else 'i: 10M+' end as earned_band
from county_year_long;

-- name: county_year_bands
select formula, policy_band, earned_band, count(*) as county_years, sum(claims) as claims
from county_year_banded group by all order by all;

-- name: county_year_policy_band
select policy_band, count(*) filter (where formula = 'A') as county_years,
    count(*) filter (where formula = 'A' and claims > 0) as with_claims
from county_year_banded group by 1 order by 1;

-- name: county_year_earned_band
select earned_band, count(*) filter (where formula = 'A') as county_years_a,
    count(*) filter (where formula = 'B') as county_years_b
from county_year_banded group by 1 order by 1;

-- name: loss_ratio_spread_by_earned_band
-- County-years with earned premium above zero. Shows how unstable ratios are at small premium.
select formula, earned_band, count(*) as county_years,
    round(median(net_paid / earned), 3) as median_ratio,
    round(quantile_cont(net_paid / earned, 0.90), 3) as p90_ratio,
    round(quantile_cont(net_paid / earned, 0.99), 3) as p99_ratio,
    round(max(net_paid / earned), 1) as max_ratio,
    round(count(*) filter (where net_paid > 5 * earned) / count(*), 4) as share_over_5
from county_year_banded where earned > 0 group by all order by all;

-- name: suppression_scenarios
with rules as (
    select * from (values ('policy_count < 50', 50, 0), ('earned < 10k', 0, 10000), ('earned < 25k', 0, 25000),
        ('earned < 50k', 0, 50000), ('earned < 100k', 0, 100000), ('policy_count < 50 or earned < 25k', 50, 25000),
        ('policy_count < 50 or earned < 50k', 50, 50000)) t(rule, min_count, min_earned)
), f as (
    select formula, rule, claims, net_paid, earned, policy_count < min_count or earned < min_earned or earned <= 0 as hidden
    from county_year_long cross join rules
)
select rule, formula, count(*) as county_year_ratios, count(*) filter (where hidden) as suppressed,
    count(*) filter (where hidden and claims > 0) as suppressed_with_claims,
    round(coalesce(sum(net_paid) filter (where hidden), 0) / sum(net_paid), 5) as net_paid_share_suppressed,
    round(coalesce(sum(earned) filter (where hidden), 0) / sum(earned), 5) as earned_share_suppressed
from f group by all order by all;

-- name: county_year
select county, yr as year, policy_count, round(earned_a, 2) as earned_a, round(earned_b, 2) as earned_b, claims, net_paid
from county_year order by 1, 2;

-- name: suppression_by_year
-- Locked rule: hide a county-year ratio when policyCount < 50 or formula A earned premium < 25,000.
-- Denominators are state totals, including rows with Unknown county: suppressed rows stay inside them.
with cy as (
    select yr, count(*) as county_years, count(*) filter (where hidden) as suppressed,
        coalesce(sum(earned_a) filter (where hidden), 0) as suppressed_earned,
        coalesce(sum(net_paid) filter (where hidden), 0) as suppressed_net
    from (select *, policy_count < 50 or earned_a < 25000 as hidden from county_year) group by 1
), e as (
    select yr, sum(earned_a) as state_earned from earned group by 1
), l as (
    select loss_year as yr, sum(net_total) as state_net from v_clm group by 1
)
select yr as year, county_years, suppressed as suppressed_county_years,
    round(suppressed_earned) as suppressed_earned, round(state_earned) as state_earned,
    round(suppressed_earned / state_earned, 5) as suppressed_earned_share,
    round(suppressed_net) as suppressed_net_paid, round(state_net) as state_net_paid,
    round(suppressed_net / state_net, 5) as suppressed_net_paid_share
from cy join e using (yr) join l using (yr) order by 1;
