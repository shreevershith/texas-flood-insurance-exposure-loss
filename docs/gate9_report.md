# Gate 9 Power BI semantic layer report

Date: 2026-12-31

## Result

Power BI Project files are built in the repository. Power BI Desktop refresh and render are not verified because this build environment is Linux and Power BI Desktop is unavailable.

Do not claim a refreshed Power BI dashboard or a Power BI screenshot yet. The preview image is generated from real Snowflake mart aggregates and is labeled as a preview, not a Power BI render.

![Power BI preview from real mart data](assets/powerbi_preview.png)

## Built

- `powerbi/TexasFlood/TexasFlood.pbip` project pointer.
- Semantic model TMDL under `powerbi/TexasFlood/TexasFlood.SemanticModel/definition`.
- Tables for DimCounty, DimYear, DimZoneGroup, DimFloodZone, FactStateYear, FactCountyYear, FactCountyZoneYear and FactZoneYear.
- Relationships from facts to county, year and zone group dimensions.
- Snowflake parameters for server, warehouse, database and role. Server is a placeholder. No account identifier or secret is committed.
- DAX measures for earned premium A and B, earned unit years, claim count, net paid including and excluding ICC, ICC paid, Harvey paid, loss ratio proxy, ex ICC, ex Harvey, formula B, claim frequency, average paid per claim and paid per unit year.
- Report PBIR pages for state overview and county and flood zone cards.
- DAX equivalent parity expected values from Snowflake marts in `powerbi/parity/expected_metrics.csv`.
- Snowflake Semantic View SQL in `sql_snowflake/01_semantic_view.sql`.
- MetricFlow definitions in `semantic/metricflow.yml`, kept outside dbt model paths until a time spine is added and validated.

## Measured parity

Snowflake mart aggregates queried on 2026-12-31.

| scope | year | loss ratio proxy | ex Harvey |
|---|---:|---:|---:|
| State | 2017 | 26.108082 | 0.045705 |
| State | 2024 | 0.321451 | 0.321451 |
| State | 2025 | 0.300248 | 0.300248 |
| Harris County | 2017 | 40.842578 | 0.036932 |

2017 state net paid including ICC was $9,068,619,017.11. Harvey period net paid was $9,052,743,322.69. Never show 26.108 without the Harvey paid figure and ex Harvey ratio.

Python parity tests recompute DAX equivalent formulas from additive mart columns and match mart ratio columns for state years 2015 to 2025 and Harris County 2017.

## Caveats in the model

- Suppressed county and county zone rows stay in state totals. Ratio interpretation must check `is_suppressed` and `suppression_reason`.
- Suppression rule is earned unit years below 50 or earned premium proxy A below $25,000.
- 2024 is developing paid to date. 2025 is immature paid to date.
- Claims max asOfDate is 2026-11-16. Policies max asOfDate is 2026-12-12.
- Earned premium is a proxy. Cancelled premium gross treatment and ICC premium inclusion remain inferences in the metric dictionary.

## Power BI Desktop verification still needed

1. Open `powerbi/TexasFlood/TexasFlood.pbip` in Power BI Desktop on Windows.
2. Set SnowflakeServer parameter to the Snowflake server host for the trial account. Keep SnowflakeWarehouse as TF_BI_WH, SnowflakeDatabase as TEXAS_FLOOD and SnowflakeRole as TF_READER.
3. Sign in with a user that can use TF_READER. Do not commit credentials.
4. Refresh. Confirm all eight tables load from TEXAS_FLOOD.MARTS.
5. Check relationships and measure values against `powerbi/parity/expected_metrics.csv`.
6. Arrange visuals if PBIR layout differs in Desktop, save, and capture a real Power BI screenshot.
7. Only after refresh and screenshot pass should docs claim a built Power BI dashboard.

## Semantic View status

Semantic View live creation passed on 2026-12-31 after admin grant of CREATE SEMANTIC VIEW to TF_TRANSFORMER. Query parity returned state 2017 loss ratio proxy 26.10808204, ex Harvey 0.04570530, net paid including ICC 9068619017.11. Harris County 2017 returned 40.84257770 and ex Harvey 0.03693227.
