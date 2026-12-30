# Command order

1. `001_create_or_replace_database_clothing_raw.txt`
2. `002_use_warehouse_transform_wh.txt`
3. `003_create_schema_if_not_exists.txt`
4. `004_create_schema_if_not_exists.txt`
5. `005_use_schema_clothing_raw_store.txt`
6. `006_create_or_replace_table_stores.txt`
7. `007_create_or_replace_table_customers.txt`
8. `008_create_or_replace_table_products.txt`
9. `009_create_or_replace_table_skus.txt`
10. `010_create_or_replace_table_orders.txt`
11. `011_create_or_replace_table_order_items.txt`
12. `012_alter_table_orders_drop_column.txt`
13. `013_create_or_replace_table_returns.txt`
14. `014_create_or_replace_table_clothing_raw_incoming_orders.txt`
15. `015_create_or_replace_table_clothing_raw_incoming_order_items.txt`
16. `016_delete_from_order_items_where_order_id.txt`
17. `017_delete_from_orders_where_ordered_at.txt`
18. `018_select_stores_as_t_count.txt`

## Notes

Run the SQL files in numbered order in the same Snowflake session. The lab rebuilds objects and generates large tables, which can incur charges.
