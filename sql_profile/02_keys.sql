-- name: key_id_test
select 'policies' as source, count(*) as row_count, count(distinct id) as distinct_id, count(*) - count(id) as null_id from raw_policies
union all
select 'claims', count(*), count(distinct id), count(*) - count(id) from raw_claims;

-- name: key_full_row_duplicates
-- Rows identical in every column except id.
select 'policies' as source, count(*) as duplicate_groups, coalesce(sum(n), 0) as rows_in_groups, coalesce(sum(n - 1), 0) as excess_rows
from (select *, count(*) as n from (select * exclude (id) from raw_policies) group by all having count(*) > 1)
union all
select 'claims', count(*), coalesce(sum(n), 0), coalesce(sum(n - 1), 0)
from (select *, count(*) as n from (select * exclude (id) from raw_claims) group by all having count(*) > 1);

-- name: key_candidate_composites
with p as (
    select count(*) as n from raw_policies
    group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate
), p2 as (
    select count(*) as n from raw_policies
    group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate,
        policyTerminationDate, latitude, longitude, reportedZipCode, nfipRatedCommunityNumber,
        totalBuildingInsuranceCoverage, totalContentsInsuranceCoverage, buildingReplacementCost,
        numberOfFloorsInInsuredBuilding, policyCost
), c as (
    select count(*) as n from raw_claims
    group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, dateOfLoss
)
select 'policies: 6-field property-term proxy' as candidate, count(*) as distinct_groups,
    count(*) filter (where n > 1) as duplicate_groups, sum(n) filter (where n > 1) as rows_in_duplicate_groups, max(n) as max_group from p
union all
select 'policies: 16-field wide composite', count(*), count(*) filter (where n > 1), sum(n) filter (where n > 1), max(n) from p2
union all
select 'claims: 6-field property-loss proxy', count(*), count(*) filter (where n > 1), sum(n) filter (where n > 1), max(n) from c;
