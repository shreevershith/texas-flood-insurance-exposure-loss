# Power BI project

Texas flood insurance exposure and loss report over the Snowflake dbt marts. Three pages, State overview, County and flood zone, and Methods and caveats, with a custom TexasFloodTheme, KPI cards, a loss year slicer, the ex Harvey trend with the 2017 Harvey spike shown beside it, a county ranking by net paid excluding Harvey period claims, and a flood zone group comparison. Suppression, immaturity, source and asOf caveats are on every page.

The image in the Gate 9 report is a static preview drawn from committed parity aggregates. It is not a Power BI Desktop render. Desktop renders this project as native interactive visuals after refresh, with slicers, cross-filtering and tooltips. See [the Gate 9 report](../docs/gate9_report.md) for the measured values behind the preview.

## Open, refresh and screenshot on Windows

1. Install or update Power BI Desktop. On an older build that refuses the project, enable the Power BI Project (.pbip) and TMDL preview features under File, Options and settings, Options, Preview features, then restart Desktop.
2. Open `TexasFlood/TexasFlood.pbip`.
3. Home ribbon, Transform data, Manage parameters. Set `SnowflakeServer` to the server host only, in the form account-identifier.snowflakecomputing.com, with no https:// prefix and no path. Keep `SnowflakeWarehouse` as TF_BI_WH, `SnowflakeDatabase` as TEXAS_FLOOD and `SnowflakeRole` as TF_READER. OK, then Close and Apply. Never commit the real server host. The committed value stays a placeholder.
4. Sign in at the Snowflake credential prompt with a user granted TF_READER, usage on TF_BI_WH and select on TEXAS_FLOOD.MARTS. The dbt service user is not granted TF_READER, verified read-only on 2026-12-31, so it will fail this sign-in with the default parameters. Grant the reader role to the sign-in user, or temporarily point the role and warehouse parameters at a granted pair for a local check and restore them before committing.
5. Home ribbon, Refresh. Confirm all eight tables load from TEXAS_FLOOD.MARTS.
6. Verify values. State overview with 2017 selected in the slicer should show 26.108 including Harvey period claims, 0.046 excluding them, $9,052,743,323 Harvey period net paid and $9,068,619,017 net paid including ICC. County and flood zone with no year selected should rank Harris first at about $1,143M net paid excluding Harvey period, ratio 0.60. Full expected values are in `parity/expected_metrics.csv`, `parity/county_zone_metrics.csv` and the Gate 9 report.
7. If the county ranking lists every county, click the visual and set a Top N filter on county_name in the Filters pane, value 10, by CountyYear Net Paid Excl Harvey.
8. Save with Ctrl+S after checks pass, then run git diff and restore the placeholder in `TexasFlood.SemanticModel/definition/expressions.tmdl` if Desktop saved the real server host.
9. Screenshot with View, Page view, Fit to page, then Win+Shift+S rectangular snip over the report canvas. Save as `../docs/assets/powerbi_desktop_overview.png`. Only then should docs claim a Power BI dashboard screenshot.

Desktop refresh and screenshot are not verified yet. They need a Windows machine. Everything that can be checked on Linux is covered by `tests/test_gate9_powerbi.py`, including PBIR JSON structure, visual bindings against the TMDL model, theme registration and DAX parity.
