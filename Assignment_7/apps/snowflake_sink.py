"""CONSUMER (group "snowflake-sink"): saves every order and status event into Snowflake RAW.

At least once: offsets are committed only AFTER the rows are in Snowflake. If this crashes
between insert and commit, some events are inserted twice. dbt's staging models remove them.
"""
import json
import os
import time

from kafka import KafkaConsumer
from snowflake_conn import connect, ensure_tables

KAFKA = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
BATCH_SIZE = 500
FLUSH_SECONDS = 10

INSERT = {
    "food-orders": "insert into food_orders (order_id, customer_id, restaurant_id, city, amount_pkr,"
                   " delivery_fee_pkr, placed_at, kafka_partition, kafka_offset)"
                   " values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
    "order-status": "insert into order_status (order_id, status, city, rider_id, event_at,"
                    " kafka_partition, kafka_offset) values (%s, %s, %s, %s, %s, %s, %s)",
}


def to_row(topic, msg):
    e = msg.value
    if topic == "food-orders":
        return (e["order_id"], e["customer_id"], e["restaurant_id"], e["city"], e["amount_pkr"],
                e["delivery_fee_pkr"], e["placed_at"], msg.partition, msg.offset)
    return (e["order_id"], e["status"], e["city"], e["rider_id"], e["event_at"], msg.partition, msg.offset)


def main():
    conn = connect()
    cur = conn.cursor()
    ensure_tables(cur)
    consumer = KafkaConsumer(
        "food-orders", "order-status",
        bootstrap_servers=KAFKA, group_id="snowflake-sink", auto_offset_reset="earliest",
        enable_auto_commit=False, value_deserializer=lambda v: json.loads(v),
    )
    print("Snowflake sink: food-orders, order-status -> RAW")
    buffer = {t: [] for t in INSERT}
    last_flush = time.time()

    while True:
        for tp, records in consumer.poll(timeout_ms=1000).items():
            buffer[tp.topic].extend(to_row(tp.topic, m) for m in records)

        waiting = sum(len(rows) for rows in buffer.values())
        if waiting and (waiting >= BATCH_SIZE or time.time() - last_flush >= FLUSH_SECONDS):
            for topic, rows in buffer.items():
                if rows:
                    cur.executemany(INSERT[topic], rows)
            consumer.commit()  # only after Snowflake has the rows
            print(f"saved {len(buffer['food-orders'])} orders, {len(buffer['order-status'])} statuses", flush=True)
            buffer = {t: [] for t in INSERT}
            last_flush = time.time()


if __name__ == "__main__":
    main()
