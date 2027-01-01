# Gate 9 Power BI semantic layer report

Date: 2026-12-31

## Will the Power BI visualization be better than the preview?

Yes, and the preview is now much closer to the report design than the first crude version. They are still two different things.

The preview image below is a static approximation drawn with Pillow from committed mart aggregates. It has no slicers, no cross-filtering, no tooltips and no drill behaviour. It exists so the repository shows the design and the real numbers on Linux, where Power BI Desktop cannot run.

Power BI Desktop on Windows renders the PBIR report in `powerbi/TexasFlood` as native interactive visuals. The loss year slicer drives the KPI cards, clicking a county or a flood zone cross-filters the other visuals, and every value is computed live from the refreshed Snowflake marts through the DAX measures. That is the portfolio artifact. The preview is only its stand-in until the Desktop refresh and screenshot steps at the end of this report are done.

Do not claim a refreshed Power BI dashboard or a Power BI screenshot yet. Desktop refresh and render are not verified because this build environment is Linux and Power BI Desktop is unavailable here.

![Static preview from real mart data, not a Power BI Desktop render](assets/powerbi_preview.png)

## What the redesign changed

- Three PBIR report pages at 1280x720 instead of two pages of bare cards.
  - State overview. Title and reading note, loss year slicer, four KPI cards for loss ratio proxy, ex Harvey ratio, Harvey period net paid and net paid including ICC, a column chart of the ex Harvey ratio by loss year, a line chart including Harvey period claims so the 2017 spike of 26.108 is visible rather than hidden, and a caveat and source footer.
  - County and flood zone. County ranking bar chart by net paid excluding Harvey period claims, flood zone group column chart of the ex Harvey ratio, a county detail table, county x zone ratio and claim frequency cards, and the suppression footer.
  - Methods and caveats. Plain definitions of the loss ratio proxy, earned premium proxy A, Harvey period, suppression and immaturity, plus the state year detail table behind the charts.
- A custom report theme, `TexasFloodTheme`, registered in `StaticResources/RegisteredResources` and referenced from `definition/report.json`. Navy and teal data colors with amber reserved for Harvey and special flood hazard emphasis, Segoe UI text classes, rounded bordered white visuals on a light page background.
- Proper visual types throughout. Cards, slicers, clustered column chart, bar chart sorted descending, line chart, tables and textboxes, each with a human title and every field binding checked against the semantic model by test.
- Four new DAX measures for net paid excluding Harvey period claims, one per fact table, so the county ranking and the ex Harvey ratio share one definition.
- A new parity extract, `powerbi/parity/county_zone_metrics.csv`, with 2015-2025 totals for the eight counties with the most net paid excluding Harvey period claims and for each main flood zone group. The preview draws its county and zone panels from this file, and tests recompute every ratio from the additive columns.
- The preview image rebuilt at 1920x1336 with KPI cards, the ex Harvey trend with break-even line and a Harvey annotation callout, hatched developing and immature bars for 2024 and 2025, the county ranking, the flood zone comparison, and suppression, immaturity, source and asOf footer text. It is labeled as a static preview in the image itself.

## Built earlier and kept

- `powerbi/TexasFlood/TexasFlood.pbip` project pointer.
- Semantic model TMDL under `powerbi/TexasFlood/TexasFlood.SemanticModel/definition`.
- Tables for DimCounty, DimYear, DimZoneGroup, DimFloodZone, FactStateYear, FactCountyYear, FactCountyZoneYear and FactZoneYear.
- Relationships from facts to county, year and zone group dimensions.
- Snowflake parameters for server, warehouse, database and role. Server is a placeholder. No account identifier or secret is committed.
- DAX measures for earned premium A and B, earned unit years, claim count, net paid including and excluding ICC, ICC paid, Harvey paid, net paid excluding Harvey period, loss ratio proxy, ex ICC, ex Harvey, formula B, claim frequency, average paid per claim and paid per unit year.
- DAX equivalent parity expected values from Snowflake marts in `powerbi/parity/expected_metrics.csv`.
- Snowflake Semantic View SQL in `sql_snowflake/01_semantic_view.sql`.
- MetricFlow definitions in `semantic/metricflow.yml`, kept outside dbt model paths until a time spine is added and validated.

## Measured parity

Snowflake mart aggregates queried read-only on 2026-12-31. The reader role was not granted to the service user used for the check, so the aggregates were read with the transformer role and warehouse instead. That changes nothing in the model. The report parameters still default to the reader role and BI warehouse for Desktop use.

| scope | year | loss ratio proxy | ex Harvey |
|---|---:|---:|---:|
| State | 2017 | 26.108082 | 0.045705 |
| State | 2024 | 0.321451 | 0.321451 |
| State | 2025 | 0.300248 | 0.300248 |
| Harris County | 2017 | 40.842578 | 0.036932 |

2017 state net paid including ICC was $9,068,619,017.11. Harvey period net paid was $9,052,743,322.69. Never show 26.108 without the Harvey paid figure and ex Harvey ratio.

County totals for 2015-2025, ranked by net paid excluding Harvey period claims. These are the preview ranking values.

| county | net paid excl Harvey | ex Harvey ratio | claims |
|---|---:|---:|---:|
| Harris | $1,142,807,980 | 0.598 | 73,084 |
| Jefferson | $238,914,787 | 1.494 | 10,739 |
| Montgomery | $224,022,745 | 1.473 | 6,204 |
| Orange | $199,252,037 | 2.161 | 6,937 |
| Cameron | $137,147,999 | 1.305 | 2,463 |
| Hidalgo | $102,394,219 | 1.858 | 2,676 |
| Fort Bend | $69,291,351 | 0.256 | 5,495 |
| Hays | $61,708,326 | 4.121 | 824 |

Flood zone group totals for 2015-2025.

| zone group | risk band | earned premium proxy A | ex Harvey ratio | claims per 100 unit years |
|---|---|---:|---:|---:|
| X | Moderate and minimal | $2,546,259,800 | 0.564 | 1.522 |
| AE | Special flood hazard | $1,743,833,425 | 0.634 | 3.266 |
| A | Special flood hazard | $150,851,253 | 0.833 | 2.617 |
| AH | Special flood hazard | $45,988,224 | 0.647 | 2.766 |
| AO | Special flood hazard | $33,082,376 | 0.427 | 2.150 |
| VE | Special flood hazard | $22,649,426 | 0.040 | 1.028 |
| Unknown | Unknown | $4,240,536 | 3.643 | 8.165 |

Unknown zone is left off the preview bars because its 3.643 ratio on only $4.2M of premium would flatten the comparison. It stays in the model and in state totals. Small zone groups D, A99, V and AR are in the marts but below the size worth charting.

Python parity tests recompute DAX equivalent formulas from additive mart columns and match mart ratio columns for state years 2015 to 2025, Harris County 2017, the eight ranked counties and the zone groups. Structural tests parse every PBIR JSON file, check visual positions stay on the 1280x720 page, check every measure and column binding exists in the TMDL model, check the custom theme is registered, and check the report text carries the Harvey, suppression, immaturity and asOf caveats.

## Caveats in the model

- Suppressed county and county zone rows stay in state totals. Ratio interpretation must check `is_suppressed` and `suppression_reason`.
- Suppression rule is earned unit years below 50 or earned premium proxy A below $25,000.
- 2024 is developing paid to date. 2025 is immature paid to date.
- Claims max asOfDate is 2026-11-16. Policies max asOfDate is 2026-12-12.
- Earned premium is a proxy. Cancelled premium gross treatment and ICC premium inclusion remain inferences in the metric dictionary.

## Power BI Desktop verification still needed on Windows

Exact steps. Nothing here needs the account identifier committed, and step 9 is the guard against committing it by accident.

1. Install or update Power BI Desktop on Windows from the Microsoft Store or the Power BI download page. If opening the project fails on an older build, go to File, then Options and settings, then Options, then Preview features, turn on the Power BI Project (.pbip) save option and the TMDL semantic model format if they are listed, restart Desktop, and try again.
2. Clone or pull this repository on the Windows machine and open `powerbi\TexasFlood\TexasFlood.pbip` by double-clicking it, or from Desktop through File, Open report, Browse reports.
3. Before refreshing, set the parameters. On the Home ribbon choose Transform data, then Manage parameters. Set `SnowflakeServer` to the Snowflake server host only, in the form account-identifier.snowflakecomputing.com, copied from the Snowsight address bar without https:// and without any path after the host. Leave `SnowflakeWarehouse` as TF_BI_WH, `SnowflakeDatabase` as TEXAS_FLOOD and `SnowflakeRole` as TF_READER. Choose OK, then Close and Apply.
4. When Desktop asks for Snowflake credentials, sign in with a Snowflake user that has been granted TF_READER, usage on TF_BI_WH, and select on the TEXAS_FLOOD.MARTS tables. Do not use the dbt service user for this and expect the reader role to work. A read-only check on 2026-12-31 found that user is not granted TF_READER. Either have an admin grant the reader role to the sign-in user, which is the right long-term setup, or temporarily set the role and warehouse parameters to a granted pair for a local check and put them back before committing.
5. On the Home ribbon choose Refresh and let all eight tables load from TEXAS_FLOOD.MARTS. Fix any credential or role error before judging the visuals, because an unrefreshed report shows empty visuals that look like a layout problem.
6. Check the model. In Model view confirm the fact to dimension relationships are present. On the State overview page select 2017 in the loss year slicer and confirm the cards read 26.108, 0.046, $9,052,743,323 Harvey period net paid and $9,068,619,017 net paid including ICC. Clear the slicer and confirm the ex Harvey column chart shows 1.67, 2.08, 0.05, 0.31, 2.08 for 2015 to 2019 and the line chart spikes in 2017.
7. Check the County and flood zone page with no year selected. Harris should rank first by net paid excluding Harvey period at about $1,143M with ratio 0.60, and zone group A should show the highest ex Harvey ratio of the main groups at 0.83. If the county bar chart lists all 254 counties, click the visual, open the Filters pane, set the county_name filter to Top N, value 10, by CountyYear Net Paid Excl Harvey, and apply. If a chart sorted differently than its title says, use the visual Sort axis menu to sort by the measure descending.
8. Check the Methods and caveats page table against `powerbi/parity/expected_metrics.csv` and `powerbi/parity/county_zone_metrics.csv`. The state year rows and the county and zone totals in this report are the expected values.
9. Save with Ctrl+S only after the checks pass. Desktop writes the PBIR and TMDL files back to the repository folders. Before committing, run git diff and confirm `expressions.tmdl` still holds the placeholder server value rather than the real host. Restore the placeholder if Desktop saved the real one. The account identifier and any credential must never be committed.
10. Capture the real screenshot. Set View, Page view, Fit to page. For the overview shot select 2017 in the slicer so the KPI cards carry the Harvey context, or clear it for the full trend, and note which one the caption claims. Press Win+Shift+S, choose rectangular snip, and capture the report canvas only. Save it as `docs/assets/powerbi_desktop_overview.png`, and repeat for the other two pages if wanted. Only after this screenshot exists should the docs replace the static preview or claim a built Power BI dashboard.

## Semantic View status

Semantic View live creation passed on 2026-12-31 after admin grant of CREATE SEMANTIC VIEW to TF_TRANSFORMER. Query parity returned state 2017 loss ratio proxy 26.10808204, ex Harvey 0.04570530, net paid including ICC 9068619017.11. Harris County 2017 returned 40.84257770 and ex Harvey 0.03693227.
