select
    city,
    province,
    launch_date,
    population_millions
from {{ ref('cities') }}
