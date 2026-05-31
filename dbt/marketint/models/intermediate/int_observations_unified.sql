{{ config(materialized='view') }}

-- Conforms two sources into ONE grain: (entity_type, entity_id, obs_date, value).
-- This seam lets a single downstream tool reason over macro and equity identically.

with macro as (
    select
        'macro_series' as entity_type,
        series_id      as entity_id,
        obs_date,
        value
    from {{ ref('stg_fred__observations') }}
),

equity as (
    select
        'equity'   as entity_type,
        ticker     as entity_id,
        price_date as obs_date,
        adj_close  as value
    from {{ ref('stg_yfinance__prices') }}
)

select * from macro
union all
select * from equity
