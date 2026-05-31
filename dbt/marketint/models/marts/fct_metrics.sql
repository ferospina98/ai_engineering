{{
  config(
    materialized='table',
    partition_by={'field': 'obs_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['entity_type', 'entity_id']
  )
}}

-- Derived KPIs per entity over its own time series. Each output column maps
-- 1:1 to a row in seeds/metric_definitions.csv so trends can be explained
-- with their definition and lineage in later phases.

with base as (
    select entity_type, entity_id, obs_date, value
    from {{ ref('fct_observations') }}
),

-- Row-offset windows: prev value, trailing mean/std (90 rows), running peak.
windowed as (
    select
        *,
        lag(value) over w as prev_value,
        avg(value) over (
            partition by entity_type, entity_id order by obs_date
            rows between 89 preceding and current row
        ) as mean_90,
        stddev_samp(value) over (
            partition by entity_type, entity_id order by obs_date
            rows between 89 preceding and current row
        ) as std_90,
        max(value) over (
            partition by entity_type, entity_id order by obs_date
            rows between unbounded preceding and current row
        ) as running_peak
    from base
    window w as (partition by entity_type, entity_id order by obs_date)
),

returns as (
    select
        *,
        safe_divide(value - prev_value, prev_value) as daily_return
    from windowed
),

vol as (
    select
        *,
        stddev_samp(daily_return) over (
            partition by entity_type, entity_id order by obs_date
            rows between 29 preceding and current row
        ) as rolling_vol_30d
    from returns
),

-- YoY needs a DATE-based comparison, not a row offset, because observation
-- frequency varies (daily/monthly/quarterly). We self-join each row to all of
-- the SAME entity's observations dated on/before one year prior, then keep the
-- most recent of those via QUALIFY. This is a plain equi-join on entity with an
-- inequality on date, which BigQuery supports (unlike a subquery in the join
-- predicate, which it does not).
yoy as (
    select
        v.*,
        prior.value as value_1y_ago
    from vol v
    left join base prior
        on  prior.entity_type = v.entity_type
        and prior.entity_id   = v.entity_id
        and prior.obs_date   <= date_sub(v.obs_date, interval 1 year)
    qualify row_number() over (
        partition by v.entity_type, v.entity_id, v.obs_date
        order by prior.obs_date desc
    ) = 1
)

select
    entity_type,
    entity_id,
    obs_date,
    value,
    safe_divide(value - prev_value, prev_value)     as mom_pct,
    safe_divide(value - value_1y_ago, value_1y_ago) as yoy_pct,
    daily_return,
    rolling_vol_30d,
    safe_divide(value - running_peak, running_peak) as drawdown,
    safe_divide(value - mean_90, nullif(std_90, 0)) as zscore_90d
from yoy