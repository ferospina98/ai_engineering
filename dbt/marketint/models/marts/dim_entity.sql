{{ config(materialized='table') }}

-- One row per analyzable entity. `description` is natural-language metadata
-- embedded in Phase 1 for semantic entity resolution ("inflation" -> CPIAUCSL).

with macro as (
    select
        'macro_series'             as entity_type,
        m.series_id                as entity_id,
        m.title                    as display_name,
        'FRED'                     as source,
        m.units,
        m.frequency,
        coalesce(m.notes, m.title) as description
    from {{ ref('stg_fred__series_meta') }} m
),

equity as (
    select
        'equity'         as entity_type,
        c.ticker         as entity_id,
        c.company_name   as display_name,
        'YahooFinance'   as source,
        'USD'            as units,
        'Daily'          as frequency,
        concat(c.company_name, ' (', c.sector, '). ', c.description) as description
    from {{ ref('ticker_catalog') }} c
)

select * from macro
union all
select * from equity
