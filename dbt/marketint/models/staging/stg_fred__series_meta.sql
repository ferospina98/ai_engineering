with source as (
    select * from {{ source('raw', 'fred_series_meta') }}
),
renamed as (
    select
        series_id,
        title,
        units,
        frequency,
        seasonal_adjustment,
        notes,
        cast(last_updated as string) as last_updated_raw,
        _loaded_at
    from source
    qualify row_number() over (
        partition by series_id order by _loaded_at desc
    ) = 1
)
select * from renamed
