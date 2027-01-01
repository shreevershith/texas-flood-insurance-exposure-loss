# Interview walkthrough

Every number here comes from the gate reports. Read [claims not to make](#claims-not-to-make-yet) before any
interview.

## 30 seconds

"I built a local data pipeline on FEMA's public flood insurance data for Texas: about 8.5 million policy rows and
151 thousand claims. It models earned premium by day, compares it with paid losses by county and flood zone, and
tests and reconciles every layer with dbt. The main lesson is that one storm window dominates: the 2015 to 2025
loss ratio proxy is 2.481, but 0.576 without claims from August and September 2017."

## 2 minutes

1. **Question.** How do paid flood losses compare with earned premium by year, county and zone?
2. **Data.** OpenFEMA redacted policies and claims, Texas, publish years 2015 to 2025.
3. **Pipeline.** Month partitioned API extract with checksums and resume; raw files kept unchanged; dbt staging,
   intermediate and mart models on DuckDB.
4. **Hard parts.** No key links claims to policies, so both are summed to a common grain and full outer joined.
   Premium is spread over term days. Thin cells are suppressed.
5. **Trust.** Contracts on all 9 marts, 9 unit tests, no test errors, and 0 differences in reconciliation.
6. **Finding.** The 2017 state ratio proxy of 26.1 includes $9,052,743,323 paid on claims dated August and September
   2017. Excluding those claims it is 0.046.
7. **Snowflake and BI.** Live load and dbt build passed with 9 of 9 parity. Airflow DAG is built locally. Power BI PBIP files are built and Desktop refresh is pending verification.

## 10 minutes

| minutes | topic | show |
|---|---|---|
| 0 to 1 | question and headline | [README](../README.md) |
| 1 to 3 | extraction, batches, checksums, resume | [architecture](architecture.md#extraction) |
| 3 to 5 | grain and earned premium, with the fixture example | [owner guide](owner_guide.md#3-earned-premium) |
| 5 to 6 | full outer join and Unknown members | [architecture](architecture.md#full-outer-join-design-and-unknown-members) |
| 6 to 8 | findings: Harvey, zones, suppression | [Gate 4 report](gate4_report.md) |
| 8 to 9 | contracts, tests, reconciliation | [architecture](architecture.md#tests-contracts-and-reconciliation) |
| 9 to 10 | limits and what comes next | [README](../README.md#limits) |

## Likely questions

### What is the grain of your marts?

County and year; county, zone group and year; year; zone group and year. The county x year mart has 2,805 rows: 254
counties x 11 years, plus 11 Unknown county rows.

### How did you handle duplicates?

There are 62,085 excess policy copies and 489 excess claim copies, identical except for `id`. I keep them, because
redaction can make separate units look identical. I measured the effect: earned premium is 0.70% to 1.11% lower by
year without them.

### How do you calculate earned premium?

Premium x days in force in the year / scheduled term days. Cancellation and termination dates are exclusive. I chose
this over dividing by actual days in force because premium on cancelled rows looks gross. That is an inference from
the data, so I publish the other formula as a sensitivity; it is 1.07% to 1.95% higher.

### Is this a real loss ratio?

No. It is loss year, paid to date, on modelled premium. There are no reserves or expenses, and recent years are
immature.

### Does Harvey distort your results?

Yes, heavily. 2017 goes from 26.1 to 0.046 without claims dated August and September. The whole period goes from
2.481 to 0.576. The flag is a date window, not a cause of loss, and premium is unchanged in the ex Harvey figure.

### How does suppression work, and what does it cost?

Under 50 earned unit years or $25,000 earned premium, ratios are null. 1,072 county-year rows are suppressed,
holding 0.217% to 0.433% of premium by year. At county by zone it is 4,806 of 8,021 cells, holding 0.848% to 1.641%.

### Why a full outer join?

Claims cannot be matched to policies, so I join sums. An inner join would drop groups with premium and no claims. In
publish years, at county, raw zone and year, 10,961 keys have exposure only and 2 have losses only.

### What do contracts add?

They fail the build when a mart column is added, dropped or retyped. A downstream report cannot break silently.

### Why test on fixtures?

The fixtures are tiny synthetic rows, so anyone can run every model and test without the data. They show the SQL
runs. Correctness on real data comes from the data tests and reconciliation on the dev target. A GitHub Actions
workflow is written for this; it has not run on GitHub yet.

### How would you control cost?

Today there is no cost: everything runs locally. For Snowflake I plan a small warehouse with auto suspend, a
resource monitor, one load per data vintage and development on DuckDB. None of that is built.

### What changes at larger scale?

These are proposals, not tested. A national extract is many times bigger, so: load raw files into a warehouse
instead of reading them in place; make the policy year model incremental by vintage; partition or cluster by state
and year; run batches from an orchestrator; and replace the manual canonical batch switch with a tested one.

### What would you do differently?

Journal page checksums from the first extract, and avoid pinning tests and scripts to one batch.

## Claims not to make yet

- Snowflake live build and local Airflow DAG are built. Power BI PBIP and TMDL files are built, but Desktop refresh and screenshot are not verified, so do not say it has a refreshed Power BI dashboard yet.
- GitHub CI passes on the pushed Gate 7 commits. Gate 8 CI proves after push.
- Do not say it is in production or published, or that anyone uses it.
- Do not call the ratio an actuarial or calendar year loss ratio.
- Do not say premium is gross or includes ICC as a fact. Both are inferences.
- Do not say Harvey caused a specific amount. The figure is claims in a date window.
- Do not say duplicates were removed or proven to be real.
- Do not say a full monthly refresh has run end to end. Airflow test mode is measured; first scheduled monthly run is still ahead.
- Do not quote county by zone ratios as precise. The county and zone fields differ between the two files.
