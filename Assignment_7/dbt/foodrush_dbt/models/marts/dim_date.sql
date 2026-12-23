-- One row per day for 2026 and 2027.
with days as (
    select dateadd(day, row_number() over (order by seq4()) - 1, '2026-01-01'::date) as day
    from table(generator(rowcount => 730))
)
select
    to_number(to_char(day, 'YYYYMMDD')) as date_key,
    day as date,
    dayname(day) as day_of_week,
    dayofweekiso(day) in (6, 7) as is_weekend
from days
