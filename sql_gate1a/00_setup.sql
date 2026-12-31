-- Derived views and tables. raw_policies, raw_claims and county_ref are never modified.
-- Money is cast to decimal before summing so reruns give identical output.

create or replace view v_pol as
with base as (
    select id, policyEffectiveDate as eff, policyTerminationDate as term, cancellationDateOfFloodPolicy as cancel,
        cancellationVoidanceReasonCode as reason, totalInsurancePremiumOfThePolicy::bigint as premium,
        policyCount::bigint as units, ratedFloodZone as zone, occupancyType, censusGeoid,
        case when regexp_full_match(censusGeoid, '[0-9]{12}') then left(censusGeoid, 5) end as geo_county
    from raw_policies
)
select b.*, year(eff) as eff_year, coalesce(c.county_fips, 'Unknown') as county,
    date_diff('day', eff, term) as term_days,
    -- first day no longer in force: earlier of termination and cancellation, never before the effective date
    greatest(least(coalesce(cancel, term), term), eff) as stop
from base b left join county_ref c on c.county_fips = b.geo_county;

create or replace view v_clm as
select r.id, r.dateOfLoss, year(r.dateOfLoss) as loss_year, r.countyCode, coalesce(c.county_fips, 'Unknown') as county,
    r.ratedFloodZone as zone,
    case when regexp_full_match(r.censusGeoid, '[0-9]{12}') then left(r.censusGeoid, 5) end as geo_county,
    r.netBuildingPaymentAmount::decimal(18,2) as net_building,
    r.netContentsPaymentAmount::decimal(18,2) as net_contents,
    r.netIccPaymentAmount::decimal(18,2) as net_icc,
    coalesce(r.netBuildingPaymentAmount::decimal(18,2), 0) + coalesce(r.netContentsPaymentAmount::decimal(18,2), 0)
        + coalesce(r.netIccPaymentAmount::decimal(18,2), 0) as net_total
from raw_claims r left join county_ref c on c.county_fips = r.countyCode;

-- One row per policy row and published calendar year in which it was in force.
-- Formula A: premium * days in force in year / scheduled term days.
-- Formula B: premium * days in force in year / actual days in force.
create or replace table earned as
with y as (select unnest(range(2015, 2026)) as yr),
d as (
    select p.id, y.yr, p.county, p.zone, p.premium, p.units, p.term_days, date_diff('day', p.eff, p.stop) as actual_days,
        date_diff('day', greatest(p.eff, make_date(y.yr, 1, 1)), least(p.stop, make_date(y.yr + 1, 1, 1))) as days
    from v_pol p join y on p.eff < make_date(y.yr + 1, 1, 1) and p.stop > make_date(y.yr, 1, 1)
    where p.term_days > 0 and p.stop > p.eff  -- rows never in force earn nothing under either formula
)
select id, yr, county, units,
    round(premium * days / term_days, 6)::decimal(18,6) as earned_a,
    round(premium * days / actual_days, 6)::decimal(18,6) as earned_b
from d;

-- Exact copies: rows equal in every column except id. The lowest id is the first copy; the rest are excess.
create or replace table excess_copies as
select unnest(ids[2:]) as id
from (select * exclude (id), list(id order by id) as ids from raw_policies group by all having count(*) > 1);

-- Each cancelled row against non-cancelled rows of the same effective year, flood zone and occupancy.
create or replace view v_cancel_matched as
with base as (
    select eff_year, zone, occupancyType, sum(premium) / sum(units * term_days) as rate
    from v_pol where cancel is null and term_days > 0 group by all having sum(premium) > 0
)
select p.*, (p.premium / (p.units * p.term_days)) / b.rate as ratio,
    date_diff('day', p.eff, p.stop) / p.term_days as share_in_force
from v_pol p join base b on p.eff_year = b.eff_year and p.zone is not distinct from b.zone
    and p.occupancyType is not distinct from b.occupancyType
where p.cancel is not null and p.term_days > 0 and p.units > 0;

-- Rows with no county (dim = 'county') or no rated flood zone (dim = 'zone'), by year.
create or replace macro unknown_by_year(dim) as table
with p as (
    select eff_year as year, count(*) as rows, sum(premium) as premium, sum(units) as units,
        count(*) filter (where unk) as unk_rows, coalesce(sum(premium) filter (where unk), 0) as unk_premium,
        coalesce(sum(units) filter (where unk), 0) as unk_units
    from (select *, case dim when 'county' then county = 'Unknown' else zone is null end as unk from v_pol) group by 1
), c as (
    select loss_year as year, count(*) as claims, sum(net_total) as net,
        count(*) filter (where unk) as unk_claims, coalesce(sum(net_total) filter (where unk), 0) as unk_net
    from (select *, case dim when 'county' then county = 'Unknown' else zone is null end as unk from v_clm) group by 1
)
select year, rows as policy_rows, unk_rows as unknown_policy_rows, premium, unk_premium as unknown_premium,
    units as policy_count, unk_units as unknown_policy_count, claims as claim_rows, unk_claims as unknown_claim_rows,
    net as net_paid, unk_net as unknown_net_paid, round(unk_premium / premium, 5) as unknown_premium_share,
    round(unk_net / net, 5) as unknown_net_share
from p full join c using (year);
