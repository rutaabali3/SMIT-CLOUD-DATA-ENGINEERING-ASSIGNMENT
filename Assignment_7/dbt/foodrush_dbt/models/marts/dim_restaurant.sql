-- One row per restaurant per commission period (SCD Type 2), built from the snapshot.
select
    dbt_scd_id as restaurant_key,
    restaurant_id,
    name as restaurant_name,
    city,
    cuisine,
    commission_rate,
    -- The first version counts from the beginning of time, so orders placed before the
    -- first snapshot still find their restaurant.
    case when row_number() over (partition by restaurant_id order by dbt_valid_from) = 1
         then '1900-01-01'::timestamp_ntz else dbt_valid_from end as valid_from,
    dbt_valid_to as valid_to,
    dbt_valid_to is null as is_current
from {{ ref('restaurants_snapshot') }}
