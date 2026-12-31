select
    rated_flood_zone,
    zone_group as flood_zone_group,
    risk_band,
    is_special_flood_hazard_area,
    official_description as official_meaning,
    case
        when rated_flood_zone = 'Unknown' then 'Project rule: ratedFloodZone is null'
        else 'OpenFEMA NfipPolicies v3 field description of ratedFloodZone'
    end as meaning_source
from {{ ref('flood_zone_map') }}
