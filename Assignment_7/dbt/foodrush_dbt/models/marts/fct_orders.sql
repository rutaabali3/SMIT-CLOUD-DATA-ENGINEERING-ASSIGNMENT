-- Grain: one row per delivered order.
with orders as (
    select * from {{ ref('stg_orders') }}
),

status as (
    select
        order_id,
        max(case when status = 'DELIVERED' then event_at end) as delivered_at,
        max(case when status = 'RIDER_ASSIGNED' then rider_id end) as rider_id
    from {{ ref('stg_order_status') }}
    group by order_id
),

paid as (
    select
        order_id,
        sum(case when status = 'captured' then amount_pkr else -amount_pkr end) as paid_pkr
    from {{ ref('stg_payments') }}
    group by order_id
)

select
    o.order_id,
    o.customer_id,
    r.restaurant_key,
    s.rider_id,
    to_number(to_char(o.placed_at::date, 'YYYYMMDD')) as date_key,
    o.city,
    o.amount_pkr,
    o.delivery_fee_pkr,
    round(o.amount_pkr * r.commission_rate, 2) as commission_pkr,
    p.paid_pkr,
    -- The simulator speeds time up: 1 real second = 1 minute in the story.
    datediff('second', o.placed_at, s.delivered_at) as delivery_minutes,
    delivery_minutes > 45 as is_late
from orders o
join status s
    on s.order_id = o.order_id and s.delivered_at is not null
join {{ ref('dim_restaurant') }} r
    on r.restaurant_id = o.restaurant_id
    and o.placed_at >= r.valid_from
    and o.placed_at < coalesce(r.valid_to, '9999-12-31'::timestamp_ntz)
left join paid p
    on p.order_id = o.order_id
