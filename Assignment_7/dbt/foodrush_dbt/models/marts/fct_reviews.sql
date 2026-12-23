select
    r.review_id,
    r.restaurant_id,
    r.customer_id,
    r.rating,
    r.comment,
    r.reviewed_at,
    r.review_date
from {{ ref('stg_reviews') }} as r
