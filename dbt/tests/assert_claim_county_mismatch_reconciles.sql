-- The flagged mismatch count must equal the count recomputed from the raw source.
with staged as (

    select count(*) as mismatches
    from {{ ref('stg_nfip__claims') }}
    where is_county_mismatch

),

raw_count as (

    select count(*) as mismatches
    from {{ source('nfip_raw', 'claims') }}
    where {{ county_from_geoid('censusGeoid') }} != cast(countycode as varchar)

)

select
    staged.mismatches as staged_mismatches,
    raw_count.mismatches as raw_mismatches
from staged
cross join raw_count
where staged.mismatches != raw_count.mismatches
