-- name: term_length_thresholds
select measure, rows, premium from (
    select 1 as o, 'all rows' as measure, count(*) as rows, sum(premium) as premium from v_pol
    union all select 2, 'invalid: termination on or before effective', count(*), sum(premium) from v_pol where term_days <= 0
    union all select 3, 'valid term over 366 days', count(*), sum(premium) from v_pol where term_days > 366
    union all select 4, 'valid term over 731 days', count(*), sum(premium) from v_pol where term_days > 731
    union all select 5, 'valid term over 1096 days', count(*), sum(premium) from v_pol where term_days > 1096
    union all select 6, 'effective before 2014 (supplement)', count(*), sum(premium) from v_pol where eff < date '2014-01-01'
) order by o;

-- name: term_length_distribution
select case when term_days <= 0 then '00 invalid (<= 0)' when term_days < 365 then '01 1-364'
            when term_days <= 366 then '02 365-366' when term_days <= 731 then '03 367-731'
            when term_days <= 1096 then '04 732-1096' else '05 over 1096' end as term_days_band,
    count(*) as rows, sum(premium) as premium, min(term_days) as min_days, max(term_days) as max_days
from v_pol group by 1 order by 1;

-- name: cancelled_by_year
select eff_year, count(*) as rows, sum(premium) as premium,
    median(term_days) as median_term_days, min(term_days) as min_term_days, max(term_days) as max_term_days,
    count(*) filter (where cancel <= eff) as cancel_on_or_before_effective,
    quantile_disc(date_diff('day', eff, cancel), 0.25) as p25_days_to_cancel,
    median(date_diff('day', eff, cancel)) as median_days_to_cancel,
    quantile_disc(date_diff('day', eff, cancel), 0.75) as p75_days_to_cancel
from v_pol where cancel is not null group by 1 order by 1;

-- name: premium_per_unit_day_by_year
-- sum(premium) / sum(policyCount * scheduled term days), valid terms only.
with r as (
    select eff_year, cancel is not null as cancelled, sum(premium) / sum(units * term_days) as rate
    from v_pol where term_days > 0 group by all
)
select eff_year,
    round(max(rate) filter (where not cancelled), 4) as not_cancelled,
    round(max(rate) filter (where cancelled), 4) as cancelled,
    round(max(rate) filter (where cancelled) / max(rate) filter (where not cancelled), 3) as ratio
from r group by 1 order by 1;

-- name: cancel_timing_premium_test
-- If premium were net of refund, the ratio would follow expected_ratio_if_pro_rata_net.
select case when share_in_force <= 0 then '0: none of term' when share_in_force <= 0.25 then '1: up to 25%'
            when share_in_force <= 0.50 then '2: 25-50%' when share_in_force <= 0.75 then '3: 50-75%'
            when share_in_force < 1 then '4: 75-99%' else '5: full term' end as term_in_force_before_cancel,
    count(*) as rows, round(avg(share_in_force), 3) as expected_ratio_if_pro_rata_net,
    round(quantile_cont(ratio, 0.25), 3) as p25_ratio, round(median(ratio), 3) as median_ratio,
    round(quantile_cont(ratio, 0.75), 3) as p75_ratio,
    round(count(*) filter (where premium = 0) / count(*), 4) as share_zero_premium
from v_cancel_matched group by 1 order by 1;

-- name: cancel_reason_premium_test
select lpad(reason, 2, '0') as reason_code, count(*) as rows, sum(premium) as premium,
    round(median(share_in_force), 3) as median_share_in_force,
    round(median(ratio), 3) as median_ratio_to_not_cancelled,
    round(count(*) filter (where premium <= 0) / count(*), 4) as share_zero_or_negative
from v_cancel_matched
group by 1 order by rows desc, reason_code;
