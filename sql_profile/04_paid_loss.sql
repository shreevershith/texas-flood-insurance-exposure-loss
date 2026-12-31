-- name: paid_loss_columns
with src as (
    select amountPaidOnBuildingClaim::decimal(18,2) as amountPaidOnBuildingClaim,
        netBuildingPaymentAmount::decimal(18,2) as netBuildingPaymentAmount,
        amountPaidOnContentsClaim::decimal(18,2) as amountPaidOnContentsClaim,
        netContentsPaymentAmount::decimal(18,2) as netContentsPaymentAmount,
        amountPaidOnIncreasedCostOfComplianceClaim::decimal(18,2) as amountPaidOnIncreasedCostOfComplianceClaim,
        netIccPaymentAmount::decimal(18,2) as netIccPaymentAmount
    from v_claims
), long as (
    select * from src unpivot include nulls (amount for column_name in (
        amountPaidOnBuildingClaim, netBuildingPaymentAmount, amountPaidOnContentsClaim, netContentsPaymentAmount,
        amountPaidOnIncreasedCostOfComplianceClaim, netIccPaymentAmount))
)
select column_name, count(*) as row_count, count(*) - count(amount) as null_count,
    count(*) filter (where amount = 0) as zero_count, count(*) filter (where amount < 0) as negative_count,
    sum(amount) as total
from long group by 1 order by 1;

-- name: paid_loss_row_differences
with pairs as (
    select 'building' as coverage, amountPaidOnBuildingClaim::decimal(18,2) as paid, netBuildingPaymentAmount::decimal(18,2) as net from v_claims
    union all select 'contents', amountPaidOnContentsClaim, netContentsPaymentAmount from v_claims
    union all select 'icc', amountPaidOnIncreasedCostOfComplianceClaim, netIccPaymentAmount from v_claims
)
select coverage, count(*) as row_count,
    count(*) filter (where paid = net) as equal_rows,
    count(*) filter (where paid is null and net is null) as both_null,
    count(*) filter (where paid is null and net is not null) as only_net,
    count(*) filter (where paid is not null and net is null) as only_paid,
    count(*) filter (where paid is null and net = 0) as paid_null_net_zero,
    count(*) filter (where net is null and paid = 0) as net_null_paid_zero,
    count(*) filter (where paid > net) as paid_gt_net,
    count(*) filter (where paid < net) as paid_lt_net,
    sum(paid - net) as sum_diff_where_both, min(paid - net) as min_diff, max(paid - net) as max_diff,
    sum(paid) as paid_total, sum(net) as net_total
from pairs group by 1 order by 1;

-- name: claims_2017_by_column_set
select 'amountPaidOn* set' as column_set, count(*) as claim_rows_2017,
    count(*) filter (where coalesce(amountPaidOnBuildingClaim, 0) + coalesce(amountPaidOnContentsClaim, 0)
        + coalesce(amountPaidOnIncreasedCostOfComplianceClaim, 0) > 0) as claims_with_positive_paid,
    sum(amountPaidOnBuildingClaim) as building, sum(amountPaidOnContentsClaim) as contents,
    sum(amountPaidOnIncreasedCostOfComplianceClaim) as icc
from v_claims where loss_year = 2017
union all
select 'net*PaymentAmount set', count(*),
    count(*) filter (where coalesce(netBuildingPaymentAmount, 0) + coalesce(netContentsPaymentAmount, 0)
        + coalesce(netIccPaymentAmount, 0) > 0),
    sum(netBuildingPaymentAmount), sum(netContentsPaymentAmount), sum(netIccPaymentAmount)
from v_claims where loss_year = 2017;

-- name: paid_loss_by_year_by_set
select loss_year, count(*) as claim_rows,
    sum(coalesce(amountPaidOnBuildingClaim, 0) + coalesce(amountPaidOnContentsClaim, 0)
        + coalesce(amountPaidOnIncreasedCostOfComplianceClaim, 0)) as amount_paid_set_total,
    sum(coalesce(netBuildingPaymentAmount, 0) + coalesce(netContentsPaymentAmount, 0)
        + coalesce(netIccPaymentAmount, 0)) as net_set_total
from v_claims group by 1 order by 1;
