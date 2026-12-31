-- name: policy_rows_by_year
select eff_year, count(*) as row_count, sum(policyCount) as policy_count_sum from v_policies group by 1 order by 1;

-- name: claim_rows_by_year
select loss_year, count(*) as row_count, count(*) filter (where yearOfLoss is distinct from loss_year) as year_of_loss_mismatch
from v_claims group by 1 order by 1;

-- name: policy_rows_by_county
select county_fips, count(*) as row_count, sum(policyCount) as policy_count_sum from v_policies group by 1 order by 2 desc, 1;

-- name: claim_rows_by_county
select countyCode, count(*) as row_count from v_claims group by 1 order by 2 desc, 1;

-- name: policy_rows_by_flood_zone
select coalesce('[' || ratedFloodZone || ']', 'NULL') as ratedFloodZone, count(*) as row_count from v_policies group by 1 order by 2 desc, 1;

-- name: claim_rows_by_flood_zone
select coalesce('[' || ratedFloodZone || ']', 'NULL') as ratedFloodZone, count(*) as row_count from v_claims group by 1 order by 2 desc, 1;

-- name: flood_zone_current_both_sources
select 'policies' as source, coalesce('[' || floodZoneCurrent || ']', 'NULL') as floodZoneCurrent, count(*) as row_count from v_policies group by all
union all
select 'claims', coalesce('[' || floodZoneCurrent || ']', 'NULL'), count(*) from v_claims group by all
order by 1, 3 desc, 2;

-- name: date_ranges_and_null_rates
select 'policies' as source, c as column_name, count(*) as row_count,
    count(*) - count(v) as null_count, (count(*) - count(v)) / count(*) as null_rate, min(v) as min_value, max(v) as max_value
from (
    select 'policyEffectiveDate' as c, policyEffectiveDate::timestamp as v from v_policies
    union all select 'policyTerminationDate', policyTerminationDate::timestamp from v_policies
    union all select 'asOfDate', asOfDate::timestamp from v_policies
) group by c
union all
select 'claims', c, count(*), count(*) - count(v), (count(*) - count(v)) / count(*), min(v), max(v)
from (
    select 'dateOfLoss' as c, dateOfLoss::timestamp as v from v_claims
    union all select 'asOfDate', asOfDate::timestamp from v_claims
) group by c
order by 1, 2;

-- name: policy_date_logic
select policyTermIndicator,
    count(*) as row_count,
    count(*) filter (where policyTerminationDate < policyEffectiveDate) as ends_before_start,
    count(*) filter (where policyTerminationDate = policyEffectiveDate) as zero_day_term,
    count(*) filter (where cancellationDateOfFloodPolicy is not null) as cancelled,
    count(*) filter (where cancellationDateOfFloodPolicy = policyTerminationDate) as cancel_equals_termination,
    median(date_diff('day', policyEffectiveDate, policyTerminationDate)) as median_term_days
from v_policies group by 1 order by 1;

-- name: policy_transaction_proxy_by_year
select eff_year, txn_proxy, count(*) as row_count, sum(policyCount) as policy_count_sum
from v_policies group by all order by all;

-- name: policy_cancellation_reason
select cancellationVoidanceReasonCode, count(*) as row_count,
    count(*) filter (where cancellationDateOfFloodPolicy is null) as without_cancel_date,
    sum(totalInsurancePremiumOfThePolicy) as premium_sum
from v_policies group by 1 order by 2 desc, 1;

-- name: policy_rollover_transfer_code
select rolloverTransferCode, count(*) as row_count from v_policies group by 1 order by 2 desc, 1;

-- name: policy_count_distribution
select policyCount, count(*) as row_count from v_policies group by 1 order by 1;

-- name: policy_count_by_year
select eff_year, sum(policyCount) as policy_count_sum, count(*) as row_count,
    count(*) filter (where policyCount is null) as null_count,
    count(*) filter (where policyCount = 0) as zero_count,
    count(*) filter (where policyCount < 0) as negative_count,
    count(*) filter (where policyCount > 1) as multi_unit_rows,
    max(policyCount) as max_policy_count
from v_policies group by 1 order by 1;
