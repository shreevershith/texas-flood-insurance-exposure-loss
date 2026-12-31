select
    county_fips,
    county_name
from {{ ref('tx_county') }}
