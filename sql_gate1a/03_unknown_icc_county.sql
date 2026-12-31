-- name: unknown_county_by_year
select * from unknown_by_year('county') order by year;

-- name: unknown_flood_zone_by_year
select * from unknown_by_year('zone') order by year;

-- name: claim_county_mismatch_by_year
select loss_year, count(*) as mismatch_claims, sum(net_total) as mismatch_net_paid
from v_clm where geo_county <> countyCode group by 1 order by 1;

-- name: claim_county_mismatch_total
select count(*) filter (where geo_county <> countyCode) as mismatch_claims,
    sum(net_total) filter (where geo_county <> countyCode) as mismatch_net_paid,
    count(*) as claims, sum(net_total) as net_paid,
    round(sum(net_total) filter (where geo_county <> countyCode) / sum(net_total), 5) as mismatch_net_share
from v_clm;

-- name: net_paid_by_coverage_by_year
select loss_year, sum(net_building) as net_building, sum(net_contents) as net_contents, sum(net_icc) as net_icc,
    sum(net_total) as net_total, round(sum(net_icc) / sum(net_total), 5) as icc_share
from v_clm group by 1 order by 1;

-- name: county_validation
select 'reference counties' as check_name, count(*) as value from county_ref where county_fips <> 'Unknown'
union all select 'Unknown members', count(*) from county_ref where county_fips = 'Unknown'
union all select 'observed Texas codes (policies geoid prefix)', count(distinct geo_county) from v_pol where geo_county like '48%'
union all select 'observed Texas codes (claims countyCode)', count(distinct countyCode) from v_clm where countyCode like '48%'
union all select 'observed Texas codes without a reference row', count(*) from (
    (select geo_county as code from v_pol union select countyCode from v_clm union select geo_county from v_clm) o
    left join county_ref r on r.county_fips = o.code) where code like '48%' and county_fips is null
union all select 'policy rows mapped to Unknown', count(*) from v_pol where county = 'Unknown'
union all select 'claim rows mapped to Unknown', count(*) from v_clm where county = 'Unknown'
order by 1;
