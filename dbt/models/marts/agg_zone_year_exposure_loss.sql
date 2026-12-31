-- One row per grouped flood zone and publish year, Texas.
{{ exposure_loss_mart(['flood_zone_group', 'risk_band', 'calendar_year'], suppress=true) }}
