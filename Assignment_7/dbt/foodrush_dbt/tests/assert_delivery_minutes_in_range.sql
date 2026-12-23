{{ config(severity = 'warn') }}
-- Warns if any delivery took less than 0 or more than 180 minutes.
select order_id, delivery_minutes
from {{ ref('fct_orders') }}
where delivery_minutes < 0 or delivery_minutes > 180
