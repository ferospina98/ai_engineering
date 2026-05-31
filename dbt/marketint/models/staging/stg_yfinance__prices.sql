with source as (
    select * from {{ source('raw', 'yf_prices') }}
),
renamed as (
    select
        ticker,
        cast(price_date as date)   as price_date,
        cast(open as float64)      as open,
        cast(high as float64)      as high,
        cast(low as float64)       as low,
        cast(close as float64)     as close,
        cast(adj_close as float64) as adj_close,
        cast(volume as int64)      as volume,
        _loaded_at
    from source
    qualify row_number() over (
        partition by ticker, price_date order by _loaded_at desc
    ) = 1
)
select * from renamed
