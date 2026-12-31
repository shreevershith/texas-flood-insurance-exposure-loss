-- name: earned_formulas_by_year
with e as (
    select yr, sum(earned_a) as a, sum(earned_b) as b from earned group by 1
), l as (
    select loss_year as yr, sum(net_total) as net, sum(net_total - coalesce(net_icc, 0)) as net_ex_icc from v_clm group by 1
)
select yr as year, round(a) as earned_a, round(b) as earned_b, round((b - a) / a, 4) as b_over_a_minus_1,
    round(net) as net_paid, round(net / a, 4) as loss_ratio_a, round(net / b, 4) as loss_ratio_b,
    round(net_ex_icc / a, 4) as loss_ratio_a_ex_icc, round(net_ex_icc / b, 4) as loss_ratio_b_ex_icc
from e join l using (yr) order by 1;

-- name: formula_b_unallocated_premium
-- Rows with zero actual days in force: formula B divides by zero, so their premium is in neither total.
select eff_year, count(*) as rows, sum(premium) as premium
from v_pol where term_days > 0 and stop = eff group by 1 order by 1;

-- name: duplicate_share_by_effective_year
select eff_year, count(*) as rows, count(*) filter (where d.id is not null) as excess_rows,
    sum(premium) as premium, coalesce(sum(premium) filter (where d.id is not null), 0) as excess_premium,
    round(coalesce(sum(premium) filter (where d.id is not null), 0) / sum(premium), 5) as excess_premium_share,
    sum(units) as policy_count, coalesce(sum(units) filter (where d.id is not null), 0) as excess_policy_count,
    round(coalesce(sum(units) filter (where d.id is not null), 0) / sum(units), 5) as excess_policy_count_share
from v_pol p left join excess_copies d using (id) group by 1 order by 1;

-- name: duplicate_denominator_by_year
select yr as year,
    round(sum(earned_a)) as earned_a, round(sum(earned_a) filter (where d.id is null)) as earned_a_without_excess,
    round(sum(earned_b)) as earned_b, round(sum(earned_b) filter (where d.id is null)) as earned_b_without_excess,
    round(1 - sum(earned_a) filter (where d.id is null) / sum(earned_a), 5) as excess_share_a,
    round(1 - sum(earned_b) filter (where d.id is null) / sum(earned_b), 5) as excess_share_b
from earned e left join excess_copies d using (id) group by 1 order by 1;
