"""FoodRush apps in one process: the customer app, the restaurant app and the rider app.

Writes to three Kafka topics (same as the class exercise) and sends every payment to the
payments API. Time is sped up: 1 real second = 1 minute in the story.

    python simulator.py
"""
import csv
import heapq
import json
import os
import random
import time
import urllib.request
import uuid
from datetime import UTC, datetime

KAFKA = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "http://localhost:8000")
DATA_DIR = os.environ.get("DATA_DIR", "data")
ORDERS_PER_SECOND = float(os.environ.get("ORDERS_PER_SECOND", "0.5"))
DUPLICATE_ORDERS = os.environ.get("DUPLICATE_ORDERS", "0") == "1"  # class drill: an app bug sends every order twice
TICK = 0.1  # seconds between loop steps

CITY_CENTRE = {"Karachi": (24.86, 67.01), "Lahore": (31.52, 74.35), "Islamabad": (33.68, 73.05)}
MENU = {"Biryani": 650, "Chicken Karahi": 1800, "Nihari": 900, "Zinger Burger": 750, "Pizza": 1500,
        "Shawarma": 450, "Chai": 120, "Halwa Puri": 400, "Seekh Kebab": 800, "Sushi Roll": 2200}
RIDER_STATUSES = {"RIDER_ASSIGNED", "PICKED_UP", "DELIVERED"}


def now():
    return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="milliseconds")


def load_csv(name):
    with open(os.path.join(DATA_DIR, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def make_order(restaurant, rng):
    items = rng.sample(list(MENU), rng.randint(1, 3))
    return {
        "order_id": "O-" + uuid.uuid4().hex[:10],
        "customer_id": f"C-{rng.randint(1, 400):04d}",
        "restaurant_id": int(restaurant["restaurant_id"]),
        "restaurant": restaurant["name"],
        "city": restaurant["city"],
        "items": items,
        "amount_pkr": sum(MENU[i] for i in items),
        "delivery_fee_pkr": rng.choice([99, 149, 199]),
        "placed_at": now(),
    }


def lifecycle(rng):
    """The statuses an order goes through after PLACED, as (seconds after placing, status)."""
    if rng.random() < 0.1:
        return [(2, "REJECTED")]
    accepted = 2
    ready = accepted + rng.randint(6, 14)
    assigned = ready + rng.randint(1, 5)
    picked = assigned + rng.randint(3, 8)
    delivered = picked + rng.randint(8, 25)
    return [(accepted, "ACCEPTED"), (ready, "READY"), (assigned, "RIDER_ASSIGNED"),
            (picked, "PICKED_UP"), (delivered, "DELIVERED")]


def make_payment(order, status, rng):
    return {
        "payment_id": "P-" + uuid.uuid4().hex[:10],
        "order_id": order["order_id"],
        "amount_pkr": order["amount_pkr"] + order["delivery_fee_pkr"],
        "method": rng.choice(["card", "cash", "wallet"]),
        "status": status,  # captured, or refunded when the restaurant rejects
        "paid_at": now(),
    }


def post_payment(payment):
    req = urllib.request.Request(PAYMENTS_URL + "/payments", data=json.dumps(payment).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=5).read()
    except OSError as e:  # the API being down must not stop orders
        print(f"WARN payment {payment['payment_id']} not sent: {e}")


def main():
    from kafka import KafkaProducer  # imported here so the tests don't need Kafka

    rng = random.Random()
    restaurants = load_csv("restaurants.csv")
    riders = load_csv("riders.csv")
    riders_by_city = {c: [r for r in riders if r["city"] == c] for c in CITY_CENTRE}

    producer = KafkaProducer(
        bootstrap_servers=KAFKA, acks="all", retries=5,
        key_serializer=lambda k: str(k).encode(),
        value_serializer=lambda v: json.dumps(v).encode(),
    )

    def send_status(order, status, rider_id):
        event = {"order_id": order["order_id"], "status": status, "city": order["city"],
                 "restaurant_id": order["restaurant_id"], "rider_id": rider_id, "event_at": now()}
        producer.send("order-status", key=order["order_id"], value=event)

    print(f"FoodRush simulator: {ORDERS_PER_SECOND:g} orders/s -> food-orders, order-status, rider-locations"
          + ("  (DRILL: every order sent twice)" if DUPLICATE_ORDERS else ""))
    pending = []  # (due time, sequence, order, status, rider_id)
    seq, next_gps = 0, 0.0
    while True:
        t = time.time()

        if rng.random() < ORDERS_PER_SECOND * TICK:
            order = make_order(rng.choice(restaurants), rng)
            meta = producer.send("food-orders", key=order["restaurant_id"], value=order).get(timeout=10)
            if DUPLICATE_ORDERS:
                producer.send("food-orders", key=order["restaurant_id"], value=order)
            send_status(order, "PLACED", None)
            post_payment(make_payment(order, "captured", rng))
            print(f"PLACED {order['order_id']}  {order['city']:<9} {order['restaurant']:<20}"
                  f" PKR {order['amount_pkr']:>5}  -> partition {meta.partition} offset {meta.offset}")
            rider_id = int(rng.choice(riders_by_city[order["city"]])["rider_id"])
            for delay, status in lifecycle(rng):
                heapq.heappush(pending, (t + delay, seq, order, status, rider_id))
                seq += 1

        while pending and pending[0][0] <= t:
            _, _, order, status, rider_id = heapq.heappop(pending)
            send_status(order, status, rider_id if status in RIDER_STATUSES else None)
            if status == "REJECTED":
                post_payment(make_payment(order, "refunded", rng))

        if t >= next_gps:  # every rider pings GPS once a second
            for r in riders:
                lat, lon = CITY_CENTRE[r["city"]]
                producer.send("rider-locations", key=r["rider_id"], value={
                    "rider_id": int(r["rider_id"]), "city": r["city"], "at": now(),
                    "lat": round(lat + rng.uniform(-0.05, 0.05), 5),
                    "lon": round(lon + rng.uniform(-0.05, 0.05), 5)})
            next_gps = t + 1

        time.sleep(TICK)


if __name__ == "__main__":
    main()
