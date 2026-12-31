-- name: join_readiness
-- Aggregate keys only; claims are never joined to policy rows.
-- Policy year = every calendar year touched by [effective, termination), limited to claim years.
with pol as (
    select county_fips as county, ratedFloodZone as zone, unnest(range(
            eff_year,
            year(greatest(policyTerminationDate - 1, policyEffectiveDate)) + 1
        )) as yr
    from v_policies
    where policyTerminationDate is null or policyTerminationDate > policyEffectiveDate
), clm as (
    select county_fips as county, ratedFloodZone as zone, loss_year as yr from v_claims
), years as (select distinct yr from clm),
pk as (select county, zone, yr, count(*) as n from pol semi join years using (yr) group by all),
ck as (select county, zone, yr, count(*) as n from clm group by all),
grains as (
    select 'county+year' as grain, 'policies' as side, concat_ws('|', county, yr) as k,
        county is null as k_null, n from pk
    union all select 'county+year', 'claims', concat_ws('|', county, yr), county is null, n from ck
    union all select 'flood_zone+year', 'policies', concat_ws('|', zone, yr), zone is null, n from pk
    union all select 'flood_zone+year', 'claims', concat_ws('|', zone, yr), zone is null, n from ck
    union all select 'county+flood_zone+year', 'policies', concat_ws('|', county, zone, yr), county is null or zone is null, n from pk
    union all select 'county+flood_zone+year', 'claims', concat_ws('|', county, zone, yr), county is null or zone is null, n from ck
), agg as (
    select grain, side, k, bool_or(k_null) as k_null, sum(n) as n from grains group by grain, side, k
), flagged as (
    select a.*, not a.k_null and exists (
        select 1 from agg b where b.grain = a.grain and b.side <> a.side and b.k = a.k and not b.k_null
    ) as matched
    from agg a
)
select grain, side, count(*) as distinct_keys,
    count(*) filter (where not matched) as unmatched_keys,
    sum(n) as side_rows_or_row_years,
    coalesce(sum(n) filter (where not matched), 0) as unmatched_rows_or_row_years,
    coalesce(sum(n) filter (where k_null), 0) as of_which_null_key
from flagged group by all order by all;

-- name: join_unmatched_flood_zones
with p as (select ratedFloodZone as zone, count(*) as n from v_policies group by 1),
c as (select ratedFloodZone as zone, count(*) as n from v_claims group by 1)
select coalesce(p.zone, c.zone) as ratedFloodZone, p.n as policy_rows, c.n as claim_rows
from p full outer join c on p.zone is not distinct from c.zone
where p.n is null or c.n is null order by 1;

-- name: county_year_policy_distribution
select county_fips, eff_year, policies, premium from v_county_year order by 1, 2;

-- name: county_year_size_buckets
select case when policies < 11 then '01: <11' when policies < 50 then '02: 11-49' when policies < 100 then '03: 50-99'
            when policies < 500 then '04: 100-499' when policies < 1000 then '05: 500-999'
            when policies < 10000 then '06: 1000-9999' else '07: 10000+' end as policy_count_bucket,
    count(*) as county_years, sum(policies) as policies, sum(premium) as premium
from v_county_year group by 1 order by 1;

-- name: county_year_quantiles
select measure, count(*) as county_years, min(v) as min, quantile_cont(v, 0.10) as p10, quantile_cont(v, 0.25) as p25,
    median(v) as p50, quantile_cont(v, 0.75) as p75, quantile_cont(v, 0.90) as p90, max(v) as max
from (select 'policy_count' as measure, policies::double as v from v_county_year union all select 'premium', premium::double from v_county_year)
group by 1 order by 1;
