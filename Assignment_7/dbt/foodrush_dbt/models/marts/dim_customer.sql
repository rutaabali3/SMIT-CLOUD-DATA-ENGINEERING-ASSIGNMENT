-- FoodRush only knows customers from their orders.
select
    customer_id,
    min_by(city, placed_at) as first_city,
    min(placed_at) as first_order_at,
    count(*) as orders
from {{ ref('stg_orders') }}
group by customer_id
