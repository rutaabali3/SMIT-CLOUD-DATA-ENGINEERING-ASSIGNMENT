-- One row per order per status, earliest event wins.
select
    order_id,
    status,
    city,
    rider_id,
    event_at
from {{ source('raw', 'order_status') }}
qualify row_number() over (partition by order_id, status order by event_at) = 1
