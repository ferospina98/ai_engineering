with source as (
    select * from {{ source('raw', 'fred_observations') }}
),
renamed as (
    select
        series_id,
        cast(obs_date as date) as obs_date,
        cast(value as float64) as value,
        _loaded_at
    from source
    qualify row_number() over (
        partition by series_id, obs_date order by _loaded_at desc
    ) = 1
)
select * from renamed
