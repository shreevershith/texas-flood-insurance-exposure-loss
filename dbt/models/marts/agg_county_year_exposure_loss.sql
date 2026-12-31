-- One row per county and publish year: the full 254 county grid, plus Unknown county rows with data.
{{ exposure_loss_mart(['county_fips', 'calendar_year'], suppress=true, county_grid=true) }}
