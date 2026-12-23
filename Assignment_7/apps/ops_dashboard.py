"""CONSUMER (group "ops-dashboard"): the live ops screen. Prints totals per city every 5 seconds.

    docker compose logs -f ops-dashboard
"""
import json
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

from kafka import KafkaConsumer

KAFKA = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
LATE_AFTER = 45  # minutes in the story = seconds in the simulator


def main():
    consumer = KafkaConsumer(
        "order-status", "rider-locations",
        bootstrap_servers=KAFKA, group_id="ops-dashboard", auto_offset_reset="latest",
        value_deserializer=lambda v: json.loads(v),
    )
    counts = defaultdict(Counter)
    placed_at = {}
    riders_seen = {}
    next_print = time.time() + 5

    while True:
        for records in consumer.poll(timeout_ms=1000).values():
            for msg in records:
                e = msg.value
                if msg.topic == "rider-locations":
                    riders_seen[e["rider_id"]] = time.time()
                    continue
                counts[e["city"]][e["status"]] += 1
                at = datetime.fromisoformat(e["event_at"])
                if e["status"] == "PLACED":
                    placed_at[e["order_id"]] = at
                elif e["status"] == "DELIVERED" and e["order_id"] in placed_at:
                    minutes = (at - placed_at.pop(e["order_id"])).total_seconds()
                    counts[e["city"]]["LATE"] += minutes > LATE_AFTER

        if time.time() >= next_print:
            active = sum(1 for seen in riders_seen.values() if time.time() - seen < 5)
            print(f"\n---- FoodRush live  {datetime.now():%H:%M:%S} ----")
            print(f"{'city':<10}{'placed':>8}{'delivered':>11}{'rejected':>10}{'late':>6}")
            for city in sorted(counts):
                c = counts[city]
                print(f"{city:<10}{c['PLACED']:>8}{c['DELIVERED']:>11}{c['REJECTED']:>10}{c['LATE']:>6}")
            print(f"riders sending GPS: {active}", flush=True)
            next_print = time.time() + 5


if __name__ == "__main__":
    main()
