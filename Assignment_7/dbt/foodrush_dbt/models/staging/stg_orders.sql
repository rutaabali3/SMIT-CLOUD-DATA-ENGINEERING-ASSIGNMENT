-- One row per order. The Kafka sink is "at least once", so remove duplicates here.
select
    order_id,
    customer_id,
    restaurant_id,
    city,
    amount_pkr,
    delivery_fee_pkr,
    placed_at
from {{ source('raw', 'food_orders') }}
qualify row_number() over (partition by order_id order by kafka_offset) = 1
