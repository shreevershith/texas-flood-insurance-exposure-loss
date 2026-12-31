-- Views only add derived columns. raw_policies and raw_claims are never modified.

-- County for policies: there is no countyCode field, so use censusGeoid positions 1-5
-- (state FIPS + county FIPS), only when censusGeoid is 12 digits.
-- txn_proxy: there is no transaction type field. These classes are inferred, not official.
create or replace view v_policies as
select *,
    year(policyEffectiveDate) as eff_year,
    case when regexp_full_match(censusGeoid, '[0-9]{12}') then left(censusGeoid, 5) end as county_fips,
    case
        when totalInsurancePremiumOfThePolicy < 0 or policyCost < 0 then '1_negative_amount'
        when cancellationDateOfFloodPolicy is not null then '2_cancelled'
        when endorsementEffectiveDate is not null
             and endorsementEffectiveDate <> policyEffectiveDate then '3_endorsed_after_effective'
        else '4_no_change_flag'
    end as txn_proxy
from raw_policies;

create or replace view v_claims as
select *,
    year(dateOfLoss) as loss_year,
    case when regexp_full_match(countyCode, '[0-9]{5}') then countyCode end as county_fips
from raw_claims;

create or replace view v_county_year as
select county_fips, eff_year, sum(policyCount) as policies, sum(totalInsurancePremiumOfThePolicy) as premium
from v_policies where county_fips is not null group by all;
