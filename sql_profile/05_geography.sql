-- name: county_code_format
select 'claims.countyCode' as field, coalesce(length(countyCode), -1) as value_length,
    regexp_full_match(countyCode, '48[0-9]{3}') as is_texas_5_digit, count(*) as row_count, count(distinct countyCode) as distinct_values
from v_claims group by all
union all
select 'policies.censusGeoid', coalesce(length(censusGeoid), -1),
    regexp_full_match(censusGeoid, '48[0-9]{10}'), count(*), count(distinct censusGeoid)
from v_policies group by all
union all
select 'claims.censusGeoid', coalesce(length(censusGeoid), -1),
    regexp_full_match(censusGeoid, '48[0-9]{10}'), count(*), count(distinct censusGeoid)
from v_claims group by all
order by 1, 2, 3;

-- name: county_values_both_sources
-- No county name field exists in either source. Community name is shown only as context.
with p as (
    select county_fips, count(*) as policy_rows, mode(nfipCommunityName order by nfipCommunityName) as policy_top_community from v_policies group by 1
), c as (
    select countyCode, count(*) as claim_rows, mode(nfipCommunityName order by nfipCommunityName) as claim_top_community from v_claims group by 1
)
select county_fips as policy_county_from_geoid, countyCode as claim_countyCode, policy_rows, claim_rows,
    policy_top_community, claim_top_community
from p full outer join c on county_fips = countyCode order by 1, 2;

-- name: claim_geoid_county_match
select
    case when censusGeoid is null then 'censusGeoid null'
         when countyCode is null then 'countyCode null'
         when not regexp_full_match(censusGeoid, '[0-9]{12}') then 'censusGeoid not 12 digits'
         when left(censusGeoid, 5) = countyCode then 'prefix matches countyCode'
         else 'prefix differs from countyCode' end as result,
    count(*) as row_count, count(*) / sum(count(*)) over () as share
from v_claims group by 1 order by 2 desc, 1;
