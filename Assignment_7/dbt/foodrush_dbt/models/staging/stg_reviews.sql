select
    review_id,
    restaurant_id,
    customer_id,
    rating,
    comment,
    reviewed_at,
    review_date
from {{ source('raw', 'reviews') }}
where rating between 1 and 5
qualify row_number() over (partition by review_id order by loaded_at desc) = 1
