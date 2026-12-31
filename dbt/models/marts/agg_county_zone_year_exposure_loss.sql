-- One row per county, grouped flood zone and publish year.
{{ exposure_loss_mart(['county_fips', 'flood_zone_group', 'risk_band', 'calendar_year'], suppress=true) }}
