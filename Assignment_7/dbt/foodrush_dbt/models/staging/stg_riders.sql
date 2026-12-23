select rider_id, name as rider_name, city, vehicle
from {{ source('raw', 'riders') }}
