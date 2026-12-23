-- SCD Type 2: when a restaurant's commission_rate changes, keep the old row and add a new one.
{% snapshot restaurants_snapshot %}
{{ config(
    target_schema='FOODRUSH_SNAPSHOTS',
    unique_key='restaurant_id',
    strategy='check',
    check_cols=['commission_rate']) }}
select restaurant_id, name, city, cuisine, commission_rate
from {{ source('raw', 'restaurants') }}
{% endsnapshot %}
