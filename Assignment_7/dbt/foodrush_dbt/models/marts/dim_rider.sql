select rider_id, rider_name, city, vehicle
from {{ ref('stg_riders') }}
