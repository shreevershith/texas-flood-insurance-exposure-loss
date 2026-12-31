"""Generate docs/day0_profile_report.md from the Day 0 manifest, profile CSVs and Day 0 DuckDB file."""
import csv
import json
import os

import duckdb

from load_duckdb import DB, ROOT, require_built

os.chdir(ROOT)
require_built(DB, "data_profile/claim_geoid_county_match.csv")
db = duckdb.connect(str(DB), read_only=True)
def q(sql): return db.execute(sql).fetchone()
def n(sql): return f"{q(sql)[0]:,}"
counties = [
    n("select count(distinct left(censusGeoid, 5)) from raw_policies where regexp_full_match(censusGeoid, '48[0-9]{10}')"),
    n("select count(distinct countyCode) from raw_claims where countyCode like '48%'")]
zone_nulls = {(t, c): n(f"select count(*) from raw_{t} where {c} is null")
              for t in ("policies", "claims") for c in ("ratedFloodZone", "floodZoneCurrent")}
other_county = q("select any_value(countyCode), count(*) from raw_claims where countyCode not like '48%'")
claim_county_null = n("select count(*) from raw_claims where countyCode is null")
geo_null, geo_other, geo_11 = (n(f"select count(*) from raw_policies where {w}") for w in
                               ("censusGeoid is null", "censusGeoid not like '48%'", "length(censusGeoid) = 11"))
all_prem, max_group = q("""select sum(s), max(c) from (select count(*) c, sum(totalInsurancePremiumOfThePolicy) s
    from raw_policies group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate)""")
one_prem = q("""select sum(s - mx) from (select sum(totalInsurancePremiumOfThePolicy) s, max(totalInsurancePremiumOfThePolicy) mx
    from raw_policies group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate)""")[0]
neg_prem, neg_cost, neg_any = (q(f"select count(*) from raw_policies where {w}")[0] for w in
    ("totalInsurancePremiumOfThePolicy < 0", "policyCost < 0", "totalInsurancePremiumOfThePolicy < 0 or policyCost < 0"))
neg_multi = q("""select coalesce(sum(neg), 0) from (select count(*) c, count(*) filter (where totalInsurancePremiumOfThePolicy < 0 or policyCost < 0) neg
    from raw_policies group by censusGeoid, originalConstructionDate, originalNBDate, occupancyType, ratedFloodZone, policyEffectiveDate) where c > 1""")[0]
cancelled, cancel_eq = q("""select count(cancellationDateOfFloodPolicy),
    count(*) filter (where cancellationDateOfFloodPolicy = policyTerminationDate) from raw_policies""")
paid_null = n("select count(*) from raw_claims where amountPaidOnBuildingClaim is null")
other_terms = n("select count(*) from raw_policies where policyTermIndicator <> 1")
m=json.load(open('docs/day0_manifest.json')); P=m['datasets']['policies']; C=m['datasets']['claims']; R=C['reconciliation']; I=m['incidents'][0]
defs={(r['dataset'],r['field']):' '.join(r['description'].split()) for r in csv.DictReader(open('docs/openfema_field_dictionary.csv',encoding='utf-8'))}
def fmt(v):
    if v is None or v=='': return ''
    s=str(v)
    try:
        f=float(s)
        if s.lstrip('-').isdigit(): return s if 1900<=f<=2100 else f"{int(f):,}"
        return f"{f:,.2f}" if abs(f)>=1 or f==0 else f"{f:.5f}"
    except ValueError: return s.replace('|','\\|')
def table(sql):
    cur=duckdb.connect().execute(sql); cols=[d[0] for d in cur.description]
    out=['| '+' | '.join(cols)+' |','|'+'---|'*len(cols)]
    out+=['| '+' | '.join(fmt(v) for v in r)+' |' for r in cur.fetchall()]
    return '\n'.join(out)
def t(name,tail=''): return table(f"select * from read_csv('data_profile/{name}.csv', all_varchar=true) {tail}")
def num(name,sel,tail=''): return table(f"select {sel} from 'data_profile/{name}.csv' {tail}")
MB=lambda b:f"{b/1e6:,.1f} MB"
prem=['totalInsurancePremiumOfThePolicy','policyCost','federalPolicyFee','hfiaaSurcharge','iccPremium','reserveFundAssessment','communityProbationSurcharge','fullRiskPremium']
paid=['amountPaidOnBuildingClaim','netBuildingPaymentAmount','amountPaidOnContentsClaim','netContentsPaymentAmount','amountPaidOnIncreasedCostOfComplianceClaim','netIccPaymentAmount']
def deftable(ds,names): return '\n'.join(['| field | official definition |','|---|---|']+[f"| `{n}` | {defs[(ds,n)].replace('|','/')} |" for n in names])
pc="'data_profile/premium_columns_by_year_and_proxy.csv'"
piv=lambda key:table(f"pivot (select {key}, column_name, total from {pc}) on column_name in ({','.join(prem)}) using sum(total) group by {key} order by {key}")
match = {r['result']: int(r['row_count']) for r in csv.DictReader(open('data_profile/claim_geoid_county_match.csv', encoding='utf-8'))}
hit, miss = match['prefix matches countyCode'], match['prefix differs from countyCode']
match_note = (f"Shares above are of all {sum(match.values()):,} claim rows, so rows that cannot be compared count against the match share: "
              f"{match.get('censusGeoid null', 0):,} have no `censusGeoid` and {match.get('countyCode null', 0):,} more have no `countyCode`. "
              f"Among the {hit + miss:,} comparable rows, {hit:,} match ({hit / (hit + miss):.3%}) and {miss:,} differ ({miss / (hit + miss):.3%}).")
doc=f"""# Day 0 profile report: Texas Flood Insurance Exposure and Loss

Project is planned, not built. This report covers local extraction and DuckDB profiling only.
No Snowflake, dbt, Airflow, Power BI, commit, push or remote was created.

## Decisions needing approval

1. **Earned premium denominator.** Recommended: `totalInsurancePremiumOfThePolicy` x (days of the calendar year inside [`policyEffectiveDate`, earlier of `policyTerminationDate` and `cancellationDateOfFloodPolicy`)) / (days from effective to termination). Rows cancelled on or before the effective date earn zero. No deduplication. Negative rows kept as reported. Evidence and limits are in "Premium overlap".
2. **Paid loss set.** Recommended: **net** set `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount`. Do not mix with `amountPaidOn*`.
3. **County.** Policies have no county field. Recommended: policy county = first 5 characters of a 12-digit `censusGeoid`; claim county = `countyCode`; report null and non-Texas values as Unknown.
4. **Exposure unit.** Recommended: sum `policyCount`, not row count.
5. **Small denominators.** Recommended: suppress county-year ratios where `policyCount` sum is under 50.
6. **Published years.** Recommended: 2015 to 2025. 2026 is partial.
7. **Flood zone.** Recommended: join on `ratedFloodZone`, nulls as Unknown; decide zone grouping (A01-A30, V01-V30) at modeling.
8. **County names.** Neither source has them. Adding a Census county reference file needs approval.
9. **Profile CSVs.** They are git-ignored per the Day 0 spec. Decide whether any should be committed later.

## Sources (verified)

| item | value |
|---|---|
| Policies | NFIP Redacted Policies v3, entity `NfipPolicies`: https://www.fema.gov/openfema-data-page/nfip-redacted-policies-v3 (API https://www.fema.gov/api/open/v3/NfipPolicies) |
| Claims | NFIP Redacted Claims v3, entity `NfipClaims`: https://www.fema.gov/openfema-data-page/nfip-redacted-claims-v3 (API https://www.fema.gov/api/open/v3/NfipClaims) |
| Data dictionary | The two dataset pages above, and `https://www.fema.gov/api/open/v1/OpenFemaDataSetFields` (saved in `docs/openfema_field_dictionary.csv`) |
| FAQ | https://www.fema.gov/about/openfema/faq |
| Changelog | https://www.fema.gov/about/openfema/changelog |

- **Update cadence:** metadata says `R/P1M`; dataset pages say "approximately monthly" with a lag behind the system of record; the FAQ (last updated April 10, 2023) says every 30 to 60 days.
- **`asOfDate` (both datasets):** "{defs[('NfipPolicies','asOfDate')]}" It is a record create/update date, not a policy or loss date.
- **Loss date field:** `dateOfLoss`: "{defs[('NfipClaims','dateOfLoss')]}"
- **Policy grain per FEMA FAQ:** each policy row is "an individual policy period"; each claim row is an individual claim.
- The changelog shows `FimaNfipPolicies`/`FimaNfipClaims` V2 deprecated; V3 dropped "Fima" from the entity names.
- The FEMA website returned 403 to scripted requests for the bulk Parquet files, so the official API was used. The dataset and FAQ pages were read in a browser.

## Extract

| | policies | claims |
|---|---|---|
| filter | `{P['filter']}` | `{C['filter']}` |
| rows | {P['rows']:,} | {C['rows']:,} |
| raw files | {P['file_count']} | {C['file_count']} |
| raw size | {MB(P['total_bytes'])} | {MB(C['total_bytes'])} |
| time writing pages | {P['active_seconds']/60:.1f} min | {C['active_seconds']:.0f} s |
| max asOfDate | {P['max_asOfDate']} | {C['max_asOfDate']} |
| dataset last refresh | {P['dataset_last_refresh_after']} | {C['dataset_last_refresh_after']} |

- Extract window (UTC): {m['extract_started_utc']} to {m['extract_finished_utc']}, including one failure.
- Method: {m['method']}. Parquet and JSON responses matched field for field on one 10,000-row page per dataset.
- Tools: Python {m['tool_versions']['python']}, DuckDB {m['tool_versions']['duckdb']}.
- Manifest with per-file SHA-256: `docs/day0_manifest.json`. Raw files are read-only in `data_raw/{m['run_id']}/`.

## Claims reconciliation

**Result: {'PASS' if R['passed'] else 'FAIL'}** (checked {R['checked_at_utc']}).

| check | value |
|---|---|
| API count, same filter | {R['api_count']:,} |
| extracted rows | {R['extracted_rows']:,} |
| distinct `id` | {R['distinct_ids']:,} |
| duplicate `id` | {R['duplicate_ids']} |
| min `id` | {R['min_id']} |
| max `id` | {R['max_id']} |
| loss months compared with API | {R['months_checked']} |
| month mismatches | {len(R['month_mismatches'])} |
| page integrity failures | {len(R['page_integrity_failures'])} |

**503 and resume.** `{I['error']}` at {I['failed_at_utc']}; resumed {I['resumed_at_utc']}. {I['reused_pages']} claim pages reused; fetched after resume: {', '.join(I['pages_fetched_after_resume'])}. Resume point: {'; '.join(f'{k}: {v}' for k,v in I['resume_point'].items())}.

**Reused page validation.** {I['reused_page_validation']} So reused pages passed row count validation, **not** checksum validation. The month total check runs when each month finishes. Checksums in the manifest were computed during the resumed run.

The resumed run also re-counted policies and reused all policy pages under the same validation.

<details><summary>Rows by loss month vs API</summary>

{t('claims_reconciliation_by_month')}

</details>

## Rows by year

{num('policy_rows_by_year','eff_year::varchar as effective_year, row_count, policy_count_sum::bigint as policyCount_sum')}

{num('claim_rows_by_year','loss_year::varchar as loss_year, row_count, year_of_loss_mismatch')}

## Rows by county (top 15; full lists in CSV)

Policy county comes from `censusGeoid`. {counties[0]} Texas counties appear in policies and {counties[1]} in claims (Texas has 254).

{num('policy_rows_by_county','county_fips::varchar as county_fips, row_count, policy_count_sum::bigint as policyCount_sum','limit 15')}

{num('claim_rows_by_county','countyCode::varchar as countyCode, row_count','limit 15')}

## Rows by flood zone

{table("select coalesce(p.ratedFloodZone,c.ratedFloodZone) as ratedFloodZone, p.row_count as policy_rows, c.row_count as claim_rows from 'data_profile/policy_rows_by_flood_zone.csv' p full join 'data_profile/claim_rows_by_flood_zone.csv' c using (ratedFloodZone) order by policy_rows desc nulls last")}

- `ratedFloodZone` nulls: policies {zone_nulls['policies','ratedFloodZone']}; claims {zone_nulls['claims','ratedFloodZone']}. No blank strings. No literal "unknown" values.
- `floodZoneCurrent` nulls: policies {zone_nulls['policies','floodZoneCurrent']}; claims {zone_nulls['claims','floodZoneCurrent']}. Full values in `flood_zone_current_both_sources.csv`.

## Transaction type

No transaction type field exists. These classes are **inferred** from other fields, first match wins: negative amount; has cancellation date; `endorsementEffectiveDate` differs from effective date; none of these.

{table("select txn_proxy, sum(row_count)::bigint as row_count, sum(policy_count_sum)::bigint as policyCount_sum from 'data_profile/policy_transaction_proxy_by_year.csv' group by 1 order by 1")}

By year: `policy_transaction_proxy_by_year.csv`. `cancellationVoidanceReasonCode` mixes `1` and `01` style codes; raw values are unchanged.

## Dates and nulls

{t('date_ranges_and_null_rates')}

## Grain and candidate keys

{t('key_id_test')}

Rows identical in every column except `id`:

{t('key_full_row_duplicates')}

{t('key_candidate_composites')}

- **Proven:** `id` is unique and non-null in both extracts.
- **Not proven:** `id` identifies a record, not a contract, property or policy. No stable policy or property identifier exists.
- **Uncertain:** whether identical rows are repeated records or distinct units that redaction makes identical. Condo-style multi-unit buildings can produce the latter.

## policyCount

{num('policy_count_by_year','eff_year::varchar as effective_year, policy_count_sum::bigint as policyCount_sum, row_count, null_count, zero_count, negative_count, multi_unit_rows, max_policy_count')}

Distribution: {sum(int(r['row_count']) for r in csv.DictReader(open('data_profile/policy_count_distribution.csv')) if r['policyCount']=='1'):,} rows have `policyCount` 1. Full distribution in `policy_count_distribution.csv`. Official definition: "{defs[('NfipPolicies','policyCount')]}"

## Premium columns

{deftable('NfipPolicies',prem)}

`premiumPaymentIndicator` and the `*Rate` fields are not premium amounts and are excluded.

{table(f"select column_name, sum(row_count)::bigint as row_count, sum(null_count)::bigint as nulls, sum(zero_count)::bigint as zeros, sum(negative_count)::bigint as negatives, sum(total)::bigint as total from {pc} group by 1 order by 1")}

Totals by effective year (nulls, zeros and negatives by year and class are in `premium_columns_by_year_and_proxy.csv`):

{piv('eff_year')}

Totals by inferred transaction class:

{piv('txn_proxy')}

`policyCost` = premium + reserve fund assessment + federal policy fee + HFIAA surcharge on **every** row (`premium_policycost_identity.csv`).

## Premium overlap

No stable policy identifier exists, so overlap across endorsement, cancellation and refund rows **cannot be proven**. The test below groups rows by a property proxy (`censusGeoid`, `originalConstructionDate`, `originalNBDate`, `occupancyType`, `ratedFloodZone`) plus `policyEffectiveDate`.

{t('premium_overlap_same_term')}

Terms that start before the previous term in the same proxy ends:

{t('premium_overlap_intervals')}

- Keeping one row (the largest premium) per proxy group instead of all rows would remove about {one_prem/1e6:,.1f} M of {all_prem/1e6:,.1f} M premium ({one_prem/all_prem:.1%}). This is a sensitivity figure, not a proven double count: groups reach {max_group} rows, so the proxy merges distinct units.
- Refunds: only {neg_prem} rows have negative `totalInsurancePremiumOfThePolicy` and {neg_cost} negative `policyCost`. Of the {neg_any} rows with a negative amount, {neg_multi} sit in multi-row same-term groups and {neg_any - neg_multi} are single rows.

Cancellation timing:

{t('premium_cancellation_timing')}

- The FAQ says the cancellation date is found in `policyTerminationDate`. **The data does not support that:** of {cancelled:,} cancelled rows, only {cancel_eq} have the two dates equal. Use `cancellationDateOfFloodPolicy` explicitly.
- Cancelled-inside-term rows carry a median premium close to non-cancelled rows, so the premium field does not look reduced for the unused term. That is an inference; the dictionary does not say.

Candidate denominators by calendar year (dollars):

{t('premium_denominator_candidates')}

2026 above assumes unexpired terms earn through December 31; data only runs to the as-of dates.

## Paid loss columns

{deftable('NfipClaims',paid)}

{t('paid_loss_columns')}

Row-level comparison (`paid` = `amountPaidOn*`, `net` = `net*PaymentAmount`):

{t('paid_loss_row_differences')}

**Recommendation: net set.** Its official definitions say "Net". The `amountPaidOn*` definitions say neither gross nor net, so that set cannot be labelled gross from the dictionary. The net set has no nulls; the {paid_null} `amountPaidOn*` nulls are all net zero. FEMA does not state what "net" is net of.

### 2017 (Harvey year), each set separately

{t('claims_2017_by_column_set')}

{num('paid_loss_by_year_by_set','loss_year::varchar as loss_year, claim_rows, amount_paid_set_total, net_set_total')}

2017 holds all 2017 losses, not only Harvey.

## County code, county name, censusGeoid

No county **name** field exists in either source. `nfipCommunityName` is a community, not a county. Policies have no county **code** field. Pairs side by side: `county_values_both_sources.csv`.

{t('county_code_format')}

- Claims: {('one' if other_county[1] == 1 else other_county[1])} `countyCode` is `{other_county[0]}` (not Texas); {claim_county_null} are null.
- Policies: {geo_null} null `censusGeoid`; {geo_other} non-Texas prefixes; {geo_11} values are 11 characters.

Claim `censusGeoid` county prefix against `countyCode`:

{t('claim_geoid_county_match')}

{match_note}

## Join readiness (aggregate keys only)

Policy years are every calendar year a term touches, restricted to claim years, so `side_rows_or_row_years` for policies is row-years. Cancellation is not applied in this test. Claims were never joined to policy rows.

{t('join_readiness')}

Flood zone values found on one side only:

{t('join_unmatched_flood_zones')}

## County-year size (by effective year)

{t('county_year_size_buckets')}

{t('county_year_quantiles')}

Premium here is the raw sum of `totalInsurancePremiumOfThePolicy`, not earned premium. Full table: `county_year_policy_distribution.csv`.

## Unresolved questions and risks

- Is `totalInsurancePremiumOfThePolicy` on cancelled rows net of any refund?
- Are identical and same-proxy rows repeats or separate units?
- Terms effective before 2014 are not in the extract. {other_terms} extracted rows have multi-year or other term codes, so some 2013-or-earlier multi-year terms in force in 2015 may be missing.
- Vintages differ: claims refreshed 2026-11-16, policies 2026-12-30. Recent loss months are immature.
- A later OpenFEMA refresh may change values or `id`s; compare against the manifest, do not overwrite raw files.
- Claims with no matching exposure key (null county or zone) need an Unknown bucket.
- OpenFEMA requires its citation and disclaimer on published work: https://www.fema.gov/about/openfema/terms-conditions
"""
open('docs/day0_profile_report.md','w',encoding='utf-8',newline='\n').write(doc)
