# Day 0 profile report: Texas Flood Insurance Exposure and Loss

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
- **`asOfDate` (both datasets):** "The effective date of the data in the file. In other words, the date when the record was created or last updated in the source system. When time is not specified in the field, it will default to T00:00:00.000Z" It is a record create/update date, not a policy or loss date.
- **Loss date field:** `dateOfLoss`: "Date on which water first entered the insured building. When time is not specified in the field, it will default to T00:00:00.000Z"
- **Policy grain per FEMA FAQ:** each policy row is "an individual policy period"; each claim row is an individual claim.
- The changelog shows `FimaNfipPolicies`/`FimaNfipClaims` V2 deprecated; V3 dropped "Fima" from the entity names.
- The FEMA website returned 403 to scripted requests for the bulk Parquet files, so the official API was used. The dataset and FAQ pages were read in a browser.

## Extract

| | policies | claims |
|---|---|---|
| filter | `propertyState eq 'TX' and policyEffectiveDate ge '2014-01-01T00:00:00.000Z'` | `state eq 'TX' and dateOfLoss ge '2015-01-01T00:00:00.000Z'` |
| rows | 8,512,447 | 151,282 |
| raw files | 926 | 153 |
| raw size | 277.7 MB | 9.1 MB |
| time writing pages | 12.1 min | 31 s |
| max asOfDate | 2026-12-12 00:00:00 | 2026-11-16 00:00:00 |
| dataset last refresh | 2026-12-30T18:41:17.010Z | 2026-11-16T19:24:11.425Z |

- Extract window (UTC): 2026-12-31T01:46:02+00:00 to 2026-12-31T02:09:22.011980+00:00, including one failure.
- Method: OpenFEMA API v3, format=parquet, month partitions, keyset on id, top=10000, workers=6. Parquet and JSON responses matched field for field on one 10,000-row page per dataset.
- Tools: Python 3.12.0, DuckDB 2.0.1.
- Manifest with per-file SHA-256: `docs/day0_manifest.json`. Raw files are read-only in `data_raw/20261231T014602Z/`.

## Claims reconciliation

**Result: PASS** (checked 2026-12-31T02:15:19+00:00).

| check | value |
|---|---|
| API count, same filter | 151,282 |
| extracted rows | 151,282 |
| distinct `id` | 151,282 |
| duplicate `id` | 0 |
| min `id` | 11296110 |
| max `id` | 11928047 |
| loss months compared with API | 157 |
| month mismatches | 0 |
| page integrity failures | 0 |

**503 and resume.** `urllib.error.HTTPError: HTTP Error 503: Service Unavailable` at 2026-12-31T02:01:21+00:00; resumed 2026-12-31T02:01:53+00:00. 152 claim pages reused; fetched after resume: 2024-09_0000.parquet. Resume point: 2024-09: month had no pages; fetched from the start.

**Reused page validation.** Each reused page was parsed and its rows and max id read; each month total had to equal the API count or the run failed. No checksum from the failed run exists. So reused pages passed row count validation, **not** checksum validation. The month total check runs when each month finishes. Checksums in the manifest were computed during the resumed run.

The resumed run also re-counted policies and reused all policy pages under the same validation.

<details><summary>Rows by loss month vs API</summary>

| loss_month | extracted_rows | api_count | match |
|---|---|---|---|
| 2015-01 | 36 | 36 | True |
| 2015-02 | 13 | 13 | True |
| 2015-03 | 86 | 86 | True |
| 2015-04 | 453 | 453 | True |
| 2015-05 | 8,578 | 8,578 | True |
| 2015-06 | 589 | 589 | True |
| 2015-07 | 114 | 114 | True |
| 2015-08 | 108 | 108 | True |
| 2015-09 | 39 | 39 | True |
| 2015-10 | 2,207 | 2,207 | True |
| 2015-11 | 247 | 247 | True |
| 2015-12 | 106 | 106 | True |
| 2016-01 | 35 | 35 | True |
| 2016-02 | 23 | 23 | True |
| 2016-03 | 536 | 536 | True |
| 2016-04 | 8,630 | 8,630 | True |
| 2016-05 | 3,067 | 3,067 | True |
| 2016-06 | 1,240 | 1,240 | True |
| 2016-07 | 50 | 50 | True |
| 2016-08 | 153 | 153 | True |
| 2016-09 | 71 | 71 | True |
| 2016-10 | 23 | 23 | True |
| 2016-11 | 16 | 16 | True |
| 2016-12 | 84 | 84 | True |
| 2017-01 | 195 | 195 | True |
| 2017-02 | 27 | 27 | True |
| 2017-03 | 77 | 77 | True |
| 2017-04 | 177 | 177 | True |
| 2017-05 | 70 | 70 | True |
| 2017-06 | 131 | 131 | True |
| 2017-07 | 89 | 89 | True |
| 2017-08 | 90,663 | 90,663 | True |
| 2017-09 | 2027 | 2027 | True |
| 2017-10 | 68 | 68 | True |
| 2017-11 | 31 | 31 | True |
| 2017-12 | 34 | 34 | True |
| 2018-01 | 54 | 54 | True |
| 2018-02 | 77 | 77 | True |
| 2018-03 | 64 | 64 | True |
| 2018-04 | 16 | 16 | True |
| 2018-05 | 32 | 32 | True |
| 2018-06 | 1,008 | 1,008 | True |
| 2018-07 | 108 | 108 | True |
| 2018-08 | 52 | 52 | True |
| 2018-09 | 617 | 617 | True |
| 2018-10 | 1,098 | 1,098 | True |
| 2018-11 | 41 | 41 | True |
| 2018-12 | 113 | 113 | True |
| 2019-01 | 41 | 41 | True |
| 2019-02 | 26 | 26 | True |
| 2019-03 | 16 | 16 | True |
| 2019-04 | 77 | 77 | True |
| 2019-05 | 1,405 | 1,405 | True |
| 2019-06 | 1,230 | 1,230 | True |
| 2019-07 | 40 | 40 | True |
| 2019-08 | 38 | 38 | True |
| 2019-09 | 11,015 | 11,015 | True |
| 2019-10 | 67 | 67 | True |
| 2019-11 | 15 | 15 | True |
| 2019-12 | 12 | 12 | True |
| 2020-01 | 27 | 27 | True |
| 2020-02 | 26 | 26 | True |
| 2020-03 | 58 | 58 | True |
| 2020-04 | 39 | 39 | True |
| 2020-05 | 133 | 133 | True |
| 2020-06 | 118 | 118 | True |
| 2020-07 | 1,145 | 1,145 | True |
| 2020-08 | 205 | 205 | True |
| 2020-09 | 392 | 392 | True |
| 2020-10 | 77 | 77 | True |
| 2020-11 | 11 | 11 | True |
| 2020-12 | 55 | 55 | True |
| 2021-01 | 18 | 18 | True |
| 2021-02 | 454 | 454 | True |
| 2021-03 | 12 | 12 | True |
| 2021-04 | 61 | 61 | True |
| 2021-05 | 675 | 675 | True |
| 2021-06 | 188 | 188 | True |
| 2021-07 | 436 | 436 | True |
| 2021-08 | 94 | 94 | True |
| 2021-09 | 382 | 382 | True |
| 2021-10 | 179 | 179 | True |
| 2021-11 | 12 | 12 | True |
| 2021-12 | 21 | 21 | True |
| 2022-01 | 107 | 107 | True |
| 2022-02 | 13 | 13 | True |
| 2022-03 | 13 | 13 | True |
| 2022-04 | 68 | 68 | True |
| 2022-05 | 33 | 33 | True |
| 2022-06 | 29 | 29 | True |
| 2022-07 | 38 | 38 | True |
| 2022-08 | 239 | 239 | True |
| 2022-09 | 41 | 41 | True |
| 2022-10 | 13 | 13 | True |
| 2022-11 | 56 | 56 | True |
| 2022-12 | 40 | 40 | True |
| 2023-01 | 129 | 129 | True |
| 2023-02 | 16 | 16 | True |
| 2023-03 | 26 | 26 | True |
| 2023-04 | 86 | 86 | True |
| 2023-05 | 109 | 109 | True |
| 2023-06 | 52 | 52 | True |
| 2023-07 | 13 | 13 | True |
| 2023-08 | 14 | 14 | True |
| 2023-09 | 27 | 27 | True |
| 2023-10 | 70 | 70 | True |
| 2023-11 | 16 | 16 | True |
| 2023-12 | 7 | 7 | True |
| 2024-01 | 107 | 107 | True |
| 2024-02 | 18 | 18 | True |
| 2024-03 | 40 | 40 | True |
| 2024-04 | 268 | 268 | True |
| 2024-05 | 1,154 | 1,154 | True |
| 2024-06 | 223 | 223 | True |
| 2024-07 | 2,758 | 2,758 | True |
| 2024-08 | 27 | 27 | True |
| 2024-09 | 64 | 64 | True |
| 2024-10 | 8 | 8 | True |
| 2024-11 | 34 | 34 | True |
| 2024-12 | 18 | 18 | True |
| 2025-01 | 24 | 24 | True |
| 2025-02 | 23 | 23 | True |
| 2025-03 | 1,628 | 1,628 | True |
| 2025-04 | 59 | 59 | True |
| 2025-05 | 105 | 105 | True |
| 2025-06 | 157 | 157 | True |
| 2025-07 | 387 | 387 | True |
| 2025-08 | 16 | 16 | True |
| 2025-09 | 8 | 8 | True |
| 2025-10 | 8 | 8 | True |
| 2025-11 | 5 | 5 | True |
| 2025-12 | 6 | 6 | True |
| 2026-01 | 4 | 4 | True |
| 2026-02 | 6 | 6 | True |
| 2026-03 | 32 | 32 | True |
| 2026-04 | 41 | 41 | True |
| 2026-05 | 59 | 59 | True |
| 2026-06 | 310 | 310 | True |
| 2026-07 | 199 | 199 | True |
| 2026-08 | 14 | 14 | True |
| 2026-09 | 24 | 24 | True |
| 2026-10 | 11 | 11 | True |
| 2026-11 | 9 | 9 | True |
| 2026-12 | 0 | 0 | True |
| 2027-01 | 0 | 0 | True |
| 2027-02 | 0 | 0 | True |
| 2027-03 | 0 | 0 | True |
| 2027-04 | 0 | 0 | True |
| 2027-05 | 0 | 0 | True |
| 2027-06 | 0 | 0 | True |
| 2027-07 | 0 | 0 | True |
| 2027-08 | 0 | 0 | True |
| 2027-09 | 0 | 0 | True |
| 2027-10 | 0 | 0 | True |
| 2027-11 | 0 | 0 | True |
| 2027-12 | 0 | 0 | True |
| 2028-01_onward | 0 | 0 | True |

</details>

## Rows by year

| effective_year | row_count | policyCount_sum |
|---|---|---|
| 2014 | 592,072 | 619,728 |
| 2015 | 578,084 | 605,402 |
| 2016 | 601,882 | 628,563 |
| 2017 | 652,514 | 678,546 |
| 2018 | 731,867 | 758,904 |
| 2019 | 746,997 | 774,133 |
| 2020 | 780,123 | 809,514 |
| 2021 | 769,677 | 797,906 |
| 2022 | 695,753 | 725,080 |
| 2023 | 646,333 | 676,238 |
| 2024 | 619,220 | 648,570 |
| 2025 | 574,284 | 603,293 |
| 2026 | 518,823 | 546,428 |
| 2027 | 4,818 | 5,100 |

| loss_year | row_count | year_of_loss_mismatch |
|---|---|---|
| 2015 | 12,576 | 0 |
| 2016 | 13,928 | 0 |
| 2017 | 93,589 | 0 |
| 2018 | 3,280 | 0 |
| 2019 | 13,982 | 0 |
| 2020 | 2,286 | 0 |
| 2021 | 2,532 | 0 |
| 2022 | 690 | 0 |
| 2023 | 565 | 0 |
| 2024 | 4,719 | 0 |
| 2025 | 2,426 | 0 |
| 2026 | 709 | 0 |

## Rows by county (top 15; full lists in CSV)

Policy county comes from `censusGeoid`. 237 Texas counties appear in policies and 191 in claims (Texas has 254).

| county_fips | row_count | policyCount_sum |
|---|---|---|
| 48,201 | 3,607,681 | 3,719,787 |
| 48,167 | 788,360 | 836,744 |
| 48,157 | 657,710 | 659,959 |
| 48,039 | 455,654 | 455,859 |
| 48,339 | 339,355 | 340,163 |
| 48,245 | 328,840 | 331,650 |
| 48,355 | 321,880 | 386,448 |
| 48,061 | 180,166 | 253,460 |
| 48,361 | 160,041 | 160,066 |
| 48,215 | 138,775 | 139,983 |
| 48,453 | 106,896 | 130,438 |
| 48,439 | 92,520 | 94,668 |
| 48,113 | 89,884 | 105,500 |
| 48,029 | 88,691 | 91,915 |
| 48,007 | 73,085 | 80,809 |

| countyCode | row_count |
|---|---|
| 48,201 | 73,171 |
| 48,245 | 10,822 |
| 48,167 | 10,653 |
| 48,361 | 6,963 |
| 48,039 | 6,661 |
| 48,339 | 6,231 |
| 48,157 | 5,499 |
| 48,355 | 4,573 |
| 48,007 | 2,848 |
| 48,215 | 2,702 |
| 48,061 | 2,473 |
| 48,291 | 1,384 |
| 48,071 | 1,140 |
| 48,199 | 1,122 |
| 48,453 | 1,037 |

## Rows by flood zone

| ratedFloodZone | policy_rows | claim_rows |
|---|---|---|
| [X] | 5,551,592 | 68,773 |
| [AE] | 1,911,703 | 57,439 |
| [C] | 255,876 | 5,485 |
| [B] | 219,424 | 6,761 |
| [A] | 180,032 | 4,056 |
| [VE] | 90,578 | 955 |
| [AH] | 70,732 | 1,507 |
| [A13] | 48,740 | 432 |
| [AO] | 44,931 | 794 |
| [AHB] | 20,306 | 640 |
| [A03] | 9,567 | 174 |
| [A08] | 8,987 | 453 |
| [A12] | 8,646 | 281 |
| [A01] | 8,554 | 156 |
| [AOB] | 8,463 | 214 |
| NULL | 7,747 | 1,561 |
| [A14] | 6,844 | 135 |
| [A18] | 6,156 | 69 |
| [A11] | 5,881 | 89 |
| [A15] | 5,371 | 204 |
| [V19] | 5,344 | 17 |
| [A06] | 4,911 | 265 |
| [A04] | 4,410 | 226 |
| [A02] | 4,213 | 119 |
| [A07] | 2,976 | 112 |
| [V20] | 2,557 | 15 |
| [V13] | 2,525 | 54 |
| [A16] | 2,207 | 34 |
| [A17] | 2034 | 22 |
| [A10] | 1,818 | 51 |
| [A05] | 1,491 | 39 |
| [V18] | 1,487 | 7 |
| [A09] | 1,279 | 13 |
| [V10] | 995 | 17 |
| [V22] | 765 | 33 |
| [V14] | 438 | 14 |
| [D] | 419 | 42 |
| [V21] | 394 |  |
| [A22] | 298 | 2 |
| [V16] | 280 | 1 |
| [V12] | 246 | 5 |
| [A20] | 238 | 1 |
| [A24] | 205 |  |
| [A30] | 146 | 4 |
| [V17] | 136 | 4 |
| [A21] | 111 |  |
| [A99] | 85 | 4 |
| [A23] | 81 |  |
| [V15] | 71 |  |
| [V] | 51 |  |
| [A25] | 27 | 1 |
| [V11] | 26 |  |
| [V06] | 14 |  |
| [A19] | 10 |  |
| [AR] | 6 | 1 |
| [A28] | 6 |  |
| [V09] | 5 |  |
| [V08] | 4 | 1 |
| [V02] | 3 |  |
| [V05] | 3 |  |
| [V07] | 2 |  |

- `ratedFloodZone` nulls: policies 7,747; claims 1,561. No blank strings. No literal "unknown" values.
- `floodZoneCurrent` nulls: policies 1,280,521; claims 14,318. Full values in `flood_zone_current_both_sources.csv`.

## Transaction type

No transaction type field exists. These classes are **inferred** from other fields, first match wins: negative amount; has cancellation date; `endorsementEffectiveDate` differs from effective date; none of these.

| txn_proxy | row_count | policyCount_sum |
|---|---|---|
| 1_negative_amount | 58 | 58 |
| 2_cancelled | 307,761 | 312,074 |
| 3_endorsed_after_effective | 405,891 | 435,067 |
| 4_no_change_flag | 7,798,737 | 8,130,206 |

By year: `policy_transaction_proxy_by_year.csv`. `cancellationVoidanceReasonCode` mixes `1` and `01` style codes; raw values are unchanged.

## Dates and nulls

| source | column_name | row_count | null_count | null_rate | min_value | max_value |
|---|---|---|---|---|---|---|
| claims | asOfDate | 151,282 | 0 | 0.00 | 2026-11-16 00:00:00 | 2026-11-16 00:00:00 |
| claims | dateOfLoss | 151,282 | 0 | 0.00 | 2015-01-03 00:00:00 | 2026-11-09 00:00:00 |
| policies | asOfDate | 8,512,447 | 0 | 0.00 | 2026-12-11 00:00:00 | 2026-12-12 00:00:00 |
| policies | policyEffectiveDate | 8,512,447 | 0 | 0.00 | 2014-01-01 00:00:00 | 2027-03-07 00:00:00 |
| policies | policyTerminationDate | 8,512,447 | 0 | 0.00 | 2015-01-01 00:00:00 | 2028-09-04 00:00:00 |

## Grain and candidate keys

| source | row_count | distinct_id | null_id |
|---|---|---|---|
| policies | 8,512,447 | 8,512,447 | 0 |
| claims | 151,282 | 151,282 | 0 |

Rows identical in every column except `id`:

| source | duplicate_groups | rows_in_groups | excess_rows |
|---|---|---|---|
| policies | 24,813 | 86,898 | 62,085 |
| claims | 192 | 681 | 489 |

| candidate | distinct_groups | duplicate_groups | rows_in_duplicate_groups | max_group |
|---|---|---|---|---|
| policies: 6-field property-term proxy | 8,248,921 | 106,787 | 370,313 | 161 |
| policies: 16-field wide composite | 8,395,236 | 45,478 | 162,689 | 92 |
| claims: 6-field property-loss proxy | 145,603 | 1,879 | 7,558 | 79 |

- **Proven:** `id` is unique and non-null in both extracts.
- **Not proven:** `id` identifies a record, not a contract, property or policy. No stable policy or property identifier exists.
- **Uncertain:** whether identical rows are repeated records or distinct units that redaction makes identical. Condo-style multi-unit buildings can produce the latter.

## policyCount

| effective_year | policyCount_sum | row_count | null_count | zero_count | negative_count | multi_unit_rows | max_policy_count |
|---|---|---|---|---|---|---|---|
| 2014 | 619,728 | 592,072 | 0 | 0 | 0 | 1,554 | 402 |
| 2015 | 605,402 | 578,084 | 0 | 0 | 0 | 1,540 | 402 |
| 2016 | 628,563 | 601,882 | 0 | 0 | 0 | 1,475 | 402 |
| 2017 | 678,546 | 652,514 | 0 | 0 | 0 | 1,481 | 402 |
| 2018 | 758,904 | 731,867 | 0 | 0 | 0 | 1,472 | 603 |
| 2019 | 774,133 | 746,997 | 0 | 0 | 0 | 1,458 | 603 |
| 2020 | 809,514 | 780,123 | 0 | 0 | 0 | 1,486 | 603 |
| 2021 | 797,906 | 769,677 | 0 | 0 | 0 | 1,524 | 603 |
| 2022 | 725,080 | 695,753 | 0 | 0 | 0 | 1986 | 603 |
| 2023 | 676,238 | 646,333 | 0 | 0 | 0 | 2094 | 603 |
| 2024 | 648,570 | 619,220 | 0 | 0 | 0 | 2073 | 603 |
| 2025 | 603,293 | 574,284 | 0 | 0 | 0 | 2069 | 402 |
| 2026 | 546,428 | 518,823 | 0 | 0 | 0 | 1955 | 402 |
| 2027 | 5,100 | 4,818 | 0 | 0 | 0 | 16 | 117 |

Distribution: 8,490,264 rows have `policyCount` 1. Full distribution in `policy_count_distribution.csv`. Official definition: "Insured units in an active status. A policy contract ceases to be in an active status as of the cancellation date or the expiration date. Residential Condominium Building Association Policy (RCBAP) contracts are stored as a single policy contract but insure multiple units and therefore represent multiple policies"

## Premium columns

| field | official definition |
|---|---|
| `totalInsurancePremiumOfThePolicy` | Total Insurance Premium of the Policy in whole dollars. Negative values indicate a refund. |
| `policyCost` | Calculated in dollars by adding together calculated premium, reserve fund assessment, federal policy fee, and HFIAA surcharge |
| `federalPolicyFee` | Dollar amount of the Federal Policy Fee of the policy |
| `hfiaaSurcharge` | Required for all new and renewal policies on or after April 1, 2015. Congressionally mandated annual surcharge in dollars required by the Homeowner Flood Insurance Affordability Act of 2014 (HFIAA) |
| `iccPremium` | The whole dollar amount of the Increased Cost of Compliance (ICC) premium selected before any discounts are applied by the company to rate the policy. |
| `reserveFundAssessment` | The dollar sum of the reserve fund as reported by the company |
| `communityProbationSurcharge` | The probation surcharge amount, in whole dollars, is calculated by the company to rate the policy. NOTE: A probation surcharge is a flat surcharge that the policyholder must pay on each new or renewed policy issued covering property in a community that the NFIP has placed on probation under the provisions of 44 CFR 59.24 |
| `fullRiskPremium` | The chargeable premium for a property based on its determined flood risk and the full cost to pay anticipated losses and expenses for that property. |

`premiumPaymentIndicator` and the `*Rate` fields are not premium amounts and are excluded.

| column_name | row_count | nulls | zeros | negatives | total |
|---|---|---|---|---|---|
| communityProbationSurcharge | 8,512,447 | 2,989,270 | 5,523,173 | 0 | 200 |
| federalPolicyFee | 8,512,447 | 0 | 12,444 | 18 | 327,780,207 |
| fullRiskPremium | 8,512,447 | 2,529,082 | 0 | 0 | 7,864,301,515 |
| hfiaaSurcharge | 8,512,447 | 0 | 692,173 | 199 | 530,140,231 |
| iccPremium | 8,512,447 | 95,414 | 199,487 | 0 | 124,236,733 |
| policyCost | 8,512,447 | 0 | 852 | 52 | 7,705,862,712 |
| reserveFundAssessment | 8,512,447 | 0 | 448,651 | 70 | 932,774,269 |
| totalInsurancePremiumOfThePolicy | 8,512,447 | 0 | 872 | 39 | 5,915,168,005 |

Totals by effective year (nulls, zeros and negatives by year and class are in `premium_columns_by_year_and_proxy.csv`):

| eff_year | totalInsurancePremiumOfThePolicy | policyCost | federalPolicyFee | hfiaaSurcharge | iccPremium | reserveFundAssessment | communityProbationSurcharge | fullRiskPremium |
|---|---|---|---|---|---|---|---|---|
| 2014 | 370,305,818 | 399,229,117 | 18,113,649 | -425 | 6,600,366 | 10,810,075 | 200 | 262,295,426 |
| 2015 | 345,991,056 | 441,871,142 | 18,351,757 | 38,360,111 | 6,072,976 | 39,168,218 | 0 | 292,781,163 |
| 2016 | 361,140,098 | 480,169,142 | 20,874,220 | 45,024,512 | 5,965,511 | 53,130,312 | 0 | 354,630,083 |
| 2017 | 382,175,975 | 506,877,721 | 22,290,961 | 45,409,402 | 5,855,392 | 57,001,383 | 0 | 433,442,278 |
| 2018 | 420,011,921 | 556,473,478 | 24,337,873 | 49,408,024 | 6,005,500 | 62,715,660 | 0 | 527,977,401 |
| 2019 | 446,281,332 | 586,636,358 | 24,763,233 | 48,858,288 | 6,612,609 | 66,733,505 | 0 | 603,963,848 |
| 2020 | 476,365,312 | 634,724,211 | 25,779,585 | 49,220,971 | 6,847,196 | 83,358,343 | 0 | 691,213,134 |
| 2021 | 511,890,752 | 678,376,910 | 25,813,481 | 48,351,766 | 6,786,908 | 92,320,911 | 0 | 780,888,407 |
| 2022 | 482,412,193 | 646,992,483 | 32,631,122 | 45,132,257 | 15,434,582 | 86,816,911 | 0 | 861,773,908 |
| 2023 | 497,491,757 | 661,291,088 | 31,346,880 | 42,893,725 | 15,467,559 | 89,558,726 |  | 826,740,531 |
| 2024 | 534,383,009 | 701,951,561 | 30,040,962 | 41,548,675 | 15,047,330 | 95,978,915 |  | 794,614,887 |
| 2025 | 545,450,414 | 710,482,271 | 27,902,719 | 39,367,050 | 14,198,620 | 97,762,088 |  | 745,779,135 |
| 2026 | 535,597,873 | 693,416,067 | 25,298,966 | 36,120,750 | 13,210,148 | 96,398,478 |  | 681,102,205 |
| 2027 | 5,670,495 | 7,371,163 | 234,799 | 445,125 | 132,036 | 1,020,744 |  | 7,099,109 |

Totals by inferred transaction class:

| txn_proxy | totalInsurancePremiumOfThePolicy | policyCost | federalPolicyFee | hfiaaSurcharge | iccPremium | reserveFundAssessment | communityProbationSurcharge | fullRiskPremium |
|---|---|---|---|---|---|---|---|---|
| 1_negative_amount | -19,234 | -22,493 | 355 | -2,078 | 693 | -1,536 | 0 | 33,673 |
| 2_cancelled | 250,653,631 | 328,248,712 | 11,852,502 | 26,837,680 | 4,611,183 | 38,904,899 | 0 | 99,982,875 |
| 3_endorsed_after_effective | 351,548,128 | 453,168,777 | 17,152,220 | 30,142,889 | 7,409,869 | 54,325,540 | 0 | 430,566,888 |
| 4_no_change_flag | 5,312,985,480 | 6,924,467,716 | 298,775,130 | 473,161,740 | 112,214,988 | 839,545,366 | 200 | 7,333,718,079 |

`policyCost` = premium + reserve fund assessment + federal policy fee + HFIAA surcharge on **every** row (`premium_policycost_identity.csv`).

## Premium overlap

No stable policy identifier exists, so overlap across endorsement, cancellation and refund rows **cannot be proven**. The test below groups rows by a property proxy (`censusGeoid`, `originalConstructionDate`, `originalNBDate`, `occupancyType`, `ratedFloodZone`) plus `policyEffectiveDate`.

| group_type | group_count | row_count | negative_rows | cancelled_rows | endorsed_rows | groups_with_differing_premium | premium_sum_all_rows | premium_sum_one_row_per_group |
|---|---|---|---|---|---|---|---|---|
| multi: has cancelled | 14,286 | 43,701 | 0 | 28,955 | 2,519 | 8,696 | 44,935,085 | 16,517,331 |
| multi: has endorsed | 9,525 | 41,654 | 0 | 0 | 30,286 | 5,954 | 51,690,778 | 14,018,401 |
| multi: has negative | 3 | 6 | 3 | 0 | 0 | 3 | 345 | 1,577 |
| multi: no change flag | 82,973 | 284,952 | 0 | 0 | 0 | 52,774 | 331,296,787 | 117,623,848 |
| single row | 8,142,134 | 8,142,134 | 55 | 278,806 | 373,086 | 0 | 5,487,245,010 | 5,487,245,010 |

Terms that start before the previous term in the same proxy ends:

| rows_tested | rows_overlapping_previous | overlap_same_start | overlap_different_start | premium_on_overlapping_rows | premium_on_all_tested_rows |
|---|---|---|---|---|---|
| 8,477,443 | 266,625 | 257,589 | 9,036 | 312,923,934 | 5,888,548,749 |

- Keeping one row (the largest premium) per proxy group instead of all rows would remove about 279.8 M of 5,915.2 M premium (4.7%). This is a sensitivity figure, not a proven double count: groups reach 161 rows, so the proxy merges distinct units.
- Refunds: only 39 rows have negative `totalInsurancePremiumOfThePolicy` and 52 negative `policyCost`. Of the 58 rows with a negative amount, 3 sit in multi-row same-term groups and 55 are single rows.

Cancellation timing:

| timing | row_count | median_term_days | median_days_to_cancel | median_premium | premium_total | policy_cost_total |
|---|---|---|---|---|---|---|
| 0 not cancelled | 8,204,675 | 365.00 |  | 442.00 | 5,664,517,182 | 7,377,616,281 |
| 1 cancel on or before effective | 100,480 | 365.00 | 0.00 | 534.50 | 99,921,873 | 129,099,897 |
| 2 cancel inside term | 206,692 | 365.00 | 173.00 | 407.00 | 149,989,515 | 198,189,441 |
| 3 cancel equals termination | 597 | 365.00 | 365.00 | 445.00 | 738,416 | 955,277 |
| 4 cancel after termination | 3 | 365.00 | 382.00 | 395.00 | 1,019 | 1,816 |

- The FAQ says the cancellation date is found in `policyTerminationDate`. **The data does not support that:** of 307,772 cancelled rows, only 597 have the two dates equal. Use `cancellationDateOfFloodPolicy` explicitly.
- Cancelled-inside-term rows carry a median premium close to non-cancelled rows, so the premium field does not look reduced for the unused term. That is an inference; the dictionary does not say.

Candidate denominators by calendar year (dollars):

| calendar_year | premium_ignore_cancel | premium_stop_at_cancel | policy_cost_stop_at_cancel |
|---|---|---|---|
| 2015 | 358,591,604.00 | 347,500,264.00 | 401,515,087.00 |
| 2016 | 352,339,636.00 | 337,225,593.00 | 444,526,833.00 |
| 2017 | 362,635,027.00 | 347,349,108.00 | 461,625,175.00 |
| 2018 | 404,618,923.00 | 391,688,009.00 | 519,517,712.00 |
| 2019 | 432,633,653.00 | 419,425,810.00 | 553,146,119.00 |
| 2020 | 463,072,389.00 | 449,212,601.00 | 593,231,151.00 |
| 2021 | 492,433,580.00 | 476,082,736.00 | 633,492,199.00 |
| 2022 | 504,928,669.00 | 477,692,116.00 | 636,330,761.00 |
| 2023 | 482,886,435.00 | 470,749,582.00 | 629,670,387.00 |
| 2024 | 517,059,352.00 | 505,766,993.00 | 668,286,396.00 |
| 2025 | 539,587,487.00 | 528,627,301.00 | 691,792,482.00 |
| 2026 | 546,508,540.00 | 536,015,370.00 | 695,899,033.00 |

2026 above assumes unexpired terms earn through December 31; data only runs to the as-of dates.

## Paid loss columns

| field | official definition |
|---|---|
| `amountPaidOnBuildingClaim` | Dollar amount paid on the building claim. In some instances, a negative amount may appear which occurs when a check issued to a policy holder is not cashed and has to be re-issued |
| `netBuildingPaymentAmount` | Net building payment amount made to insured in dollars |
| `amountPaidOnContentsClaim` | Dollar amount paid on the contents claim. In some instances, a negative amount may appear, which occurs when a check issued to a policy holder is not cashed and has to be re-issued |
| `netContentsPaymentAmount` | Net contents payment amount made to insured in dollars |
| `amountPaidOnIncreasedCostOfComplianceClaim` | ICC coverage is one of several flood insurance resources for policyholders who need additional help rebuilding after a flood. It provides up to $30,000 to help cover the cost of mitigation measures that will reduce the flood risk |
| `netIccPaymentAmount` | Net Increased Cost of Compliance (ICC) payment amount made to insured in dollars. |

| column_name | row_count | null_count | zero_count | negative_count | total |
|---|---|---|---|---|---|
| amountPaidOnBuildingClaim | 151,282 | 24,417 | 5,837 | 19 | 9,172,227,007.95 |
| amountPaidOnContentsClaim | 151,282 | 24,417 | 49,079 | 12 | 2,637,991,206.55 |
| amountPaidOnIncreasedCostOfComplianceClaim | 151,282 | 24,417 | 125,966 | 0 | 22,633,232.86 |
| netBuildingPaymentAmount | 151,282 | 0 | 30,449 | 22 | 9,163,315,305.94 |
| netContentsPaymentAmount | 151,282 | 0 | 73,758 | 12 | 2,633,984,543.67 |
| netIccPaymentAmount | 151,282 | 0 | 150,385 | 0 | 22,610,663.74 |

Row-level comparison (`paid` = `amountPaidOn*`, `net` = `net*PaymentAmount`):

| coverage | row_count | equal_rows | both_null | only_net | only_paid | paid_null_net_zero | net_null_paid_zero | paid_gt_net | paid_lt_net | sum_diff_where_both | min_diff | max_diff | paid_total | net_total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| building | 151,282 | 126,413 | 0 | 24,417 | 0 | 24,417 | 0 | 451 | 1 | 8,911,702.01 | -16,762.98 | 254,047.93 | 9,172,227,007.95 | 9,163,315,305.94 |
| contents | 151,282 | 126,305 | 0 | 24,417 | 0 | 24,417 | 0 | 560 | 0 | 4,006,662.88 | 0.00 | 180,200.00 | 2,637,991,206.55 | 2,633,984,543.67 |
| icc | 151,282 | 126,857 | 0 | 24,417 | 0 | 24,417 | 0 | 8 | 0 | 22,569.12 | 0.00 | 15,000.00 | 22,633,232.86 | 22,610,663.74 |

**Recommendation: net set.** Its official definitions say "Net". The `amountPaidOn*` definitions say neither gross nor net, so that set cannot be labelled gross from the dictionary. The net set has no nulls; the 24,417 `amountPaidOn*` nulls are all net zero. FEMA does not state what "net" is net of.

### 2017 (Harvey year), each set separately

| column_set | claim_rows_2017 | claims_with_positive_paid | building | contents | icc |
|---|---|---|---|---|---|
| amountPaidOn* set | 93,589 | 77,353 | 6,942,526,970.68 | 2,120,093,549.25 | 15,946,517.55 |
| net*PaymentAmount set | 93,589 | 77,188 | 6,935,642,867.72 | 2,117,045,531.84 | 15,930,617.55 |

| loss_year | claim_rows | amount_paid_set_total | net_set_total |
|---|---|---|---|
| 2015 | 12,576 | 582,304,932.00 | 581,380,416.38 |
| 2016 | 13,928 | 703,711,698.61 | 702,173,030.60 |
| 2017 | 93,589 | 9,078,567,037.48 | 9,068,619,017.11 |
| 2018 | 3,280 | 121,010,693.62 | 120,935,249.57 |
| 2019 | 13,982 | 871,849,965.65 | 871,425,281.83 |
| 2020 | 2,286 | 44,366,598.45 | 44,362,854.45 |
| 2021 | 2,532 | 46,022,617.20 | 46,017,617.20 |
| 2022 | 690 | 18,133,914.79 | 18,133,914.79 |
| 2023 | 565 | 14,748,184.58 | 14,748,184.58 |
| 2024 | 4,719 | 162,594,858.57 | 162,579,487.64 |
| 2025 | 2,426 | 158,724,689.26 | 158,719,202.05 |
| 2026 | 709 | 30,816,257.15 | 30,816,257.15 |

2017 holds all 2017 losses, not only Harvey.

## County code, county name, censusGeoid

No county **name** field exists in either source. `nfipCommunityName` is a community, not a county. Policies have no county **code** field. Pairs side by side: `county_values_both_sources.csv`.

| field | value_length | is_texas_5_digit | row_count | distinct_values |
|---|---|---|---|---|
| claims.censusGeoid | -1 |  | 332 | 0 |
| claims.censusGeoid | 12 | true | 150,950 | 9,511 |
| claims.countyCode | -1 |  | 152 | 0 |
| claims.countyCode | 5 | false | 1 | 1 |
| claims.countyCode | 5 | true | 151,129 | 191 |
| policies.censusGeoid | -1 |  | 29,854 | 0 |
| policies.censusGeoid | 11 | false | 12 | 1 |
| policies.censusGeoid | 12 | false | 106 | 14 |
| policies.censusGeoid | 12 | true | 8,482,475 | 21,512 |

- Claims: one `countyCode` is `22029` (not Texas); 152 are null.
- Policies: 29,854 null `censusGeoid`; 118 non-Texas prefixes; 12 values are 11 characters.

Claim `censusGeoid` county prefix against `countyCode`:

| result | row_count | share |
|---|---|---|
| prefix matches countyCode | 150,882 | 0.99736 |
| censusGeoid null | 332 | 0.00219 |
| prefix differs from countyCode | 62 | 0.00041 |
| countyCode null | 6 | 0.00004 |

Shares above are of all 151,282 claim rows, so rows that cannot be compared count against the match share: 332 have no `censusGeoid` and 6 more have no `countyCode`. Among the 150,944 comparable rows, 150,882 match (99.959%) and 62 differ (0.041%).

## Join readiness (aggregate keys only)

Policy years are every calendar year a term touches, restricted to claim years, so `side_rows_or_row_years` for policies is row-years. Cancellation is not applied in this test. Claims were never joined to policy rows.

| grain | side | distinct_keys | unmatched_keys | side_rows_or_row_years | unmatched_rows_or_row_years | of_which_null_key |
|---|---|---|---|---|---|---|
| county+flood_zone+year | claims | 3,102 | 157 | 151,282 | 1,711 | 1,709 |
| county+flood_zone+year | policies | 15,226 | 12,281 | 15,912,263 | 1,239,582 | 86,327 |
| county+year | claims | 1,175 | 11 | 151,282 | 153 | 152 |
| county+year | policies | 2,832 | 1,668 | 15,912,263 | 492,668 | 58,868 |
| flood_zone+year | claims | 281 | 9 | 151,282 | 1,561 | 1,561 |
| flood_zone+year | policies | 645 | 373 | 15,912,263 | 126,024 | 27,725 |

Flood zone values found on one side only:

| ratedFloodZone | policy_rows | claim_rows |
|---|---|---|
| A19 | 10 |  |
| A21 | 111 |  |
| A23 | 81 |  |
| A24 | 205 |  |
| A28 | 6 |  |
| V | 51 |  |
| V02 | 3 |  |
| V05 | 3 |  |
| V06 | 14 |  |
| V07 | 2 |  |
| V09 | 5 |  |
| V11 | 26 |  |
| V15 | 71 |  |
| V21 | 394 |  |

## County-year size (by effective year)

| policy_count_bucket | county_years | policies | premium |
|---|---|---|---|
| 01: <11 | 665 | 2,809 | 2,439,511 |
| 02: 11-49 | 719 | 18,095 | 16,800,657 |
| 03: 50-99 | 302 | 21,785 | 19,019,241 |
| 04: 100-499 | 733 | 177,347 | 145,362,974 |
| 05: 500-999 | 230 | 152,324 | 117,002,495 |
| 06: 1000-9999 | 374 | 1,180,898 | 846,951,072 |
| 07: 10000+ | 130 | 7,294,245 | 4,745,560,925 |

| measure | county_years | min | p10 | p25 | p50 | p75 | p90 | max |
|---|---|---|---|---|---|---|---|---|
| policy_count | 3,153 | 1.00 | 3.00 | 14.00 | 78.00 | 447.00 | 2,432.60 | 351,470.00 |
| premium | 3,153 | 66.00 | 2,216.80 | 11,834.00 | 67,911.00 | 340,596.00 | 1,646,517.40 | 224,860,605.00 |

Premium here is the raw sum of `totalInsurancePremiumOfThePolicy`, not earned premium. Full table: `county_year_policy_distribution.csv`.

## Unresolved questions and risks

- Is `totalInsurancePremiumOfThePolicy` on cancelled rows net of any refund?
- Are identical and same-proxy rows repeats or separate units?
- Terms effective before 2014 are not in the extract. 11,504 extracted rows have multi-year or other term codes, so some 2013-or-earlier multi-year terms in force in 2015 may be missing.
- Vintages differ: claims refreshed 2026-11-16, policies 2026-12-30. Recent loss months are immature.
- A later OpenFEMA refresh may change values or `id`s; compare against the manifest, do not overwrite raw files.
- Claims with no matching exposure key (null county or zone) need an Unknown bucket.
- OpenFEMA requires its citation and disclaimer on published work: https://www.fema.gov/about/openfema/terms-conditions
