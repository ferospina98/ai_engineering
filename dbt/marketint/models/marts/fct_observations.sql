{{
  config(
    materialized='table',
    partition_by={'field': 'obs_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['entity_type', 'entity_id']
  )
}}

select
    entity_type,
    entity_id,
    obs_date,
    value
from {{ ref('int_observations_unified') }}
where value is not null
