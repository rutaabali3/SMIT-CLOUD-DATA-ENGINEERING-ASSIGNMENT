select
    payment_id,
    order_id,
    amount_pkr,
    method,
    status,
    paid_at
from {{ source('raw', 'payments') }}
qualify row_number() over (partition by payment_id order by loaded_at desc) = 1
