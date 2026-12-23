-- The business questions from the deck, answered from the marts.
use warehouse TRANSFORM_WH;
use schema ANALYTICS.FOODRUSH_MARTS;

-- CEO: revenue and orders by city, per day
select d.date, f.city, count(*) as orders, sum(f.amount_pkr) as food_revenue_pkr,
       sum(f.commission_pkr) as commission_pkr
from fct_orders f join dim_date d using (date_key)
group by 1, 2 order by 1 desc, 2;

-- Operations: share of late deliveries by city
select city, count(*) as delivered, avg(delivery_minutes) as avg_minutes,
       round(100 * avg(iff(is_late, 1, 0)), 1) as late_pct
from fct_orders group by city order by late_pct desc;

-- Finance (SCD Type 2): commission per restaurant, using the rate valid when the order was placed
select r.restaurant_name, r.commission_rate, r.valid_from, r.valid_to,
       count(*) as orders, sum(f.commission_pkr) as commission_pkr
from fct_orders f join dim_restaurant r using (restaurant_key)
group by 1, 2, 3, 4 order by 1, 3;

-- Marketing: customers who haven't ordered for 7 days
select customer_id, first_city, orders, first_order_at
from dim_customer c
where not exists (select 1 from fct_orders f
                  where f.customer_id = c.customer_id and f.date_key >= to_number(to_char(current_date - 7, 'YYYYMMDD')));
