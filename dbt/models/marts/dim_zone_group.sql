-- One row per grouped flood zone, plus Unknown. The meaning is that of the raw zone with the group's name.
select
    zone_group as flood_zone_group,
    risk_band,
    official_description as official_meaning,
    cast(case zone_group
        when 'A' then 1
        when 'AE' then 2
        when 'AH' then 3
        when 'AO' then 4
        when 'A99' then 5
        when 'AR' then 6
        when 'V' then 7
        when 'VE' then 8
        when 'X' then 9
        when 'D' then 10
        when 'Unknown' then 11
    end as integer) as sort_order
from {{ ref('flood_zone_map') }}
where rated_flood_zone = zone_group
