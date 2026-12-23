-- Fails if a negative delivery fee would reach the finance report.
-- It tests staging, not fct_orders: dbt build creates a table before testing it, so a test on fct_orders would
-- fail only after the bad numbers are already in the marts. Here it fails first, and fct_orders is skipped.
select order_id, delivery_fee_pkr
from {{ ref('stg_orders') }}
where delivery_fee_pkr < 0
