"""The cold-path jobs Airflow runs every night.

    python cold_path.py get_payments 2026-12-07   payments API -> data/landing/payments_2026-12-07.json
    python cold_path.py load_raw     2026-12-07   landing file + restaurant/rider CSVs -> Snowflake RAW

Both are safe to re-run: the same day always ends with the same rows (delete, then insert).
"""
import csv
import json
import os
import sys
import urllib.request

PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "http://localhost:8000")
DATA_DIR = os.environ.get("DATA_DIR", "data")
LANDING = os.path.join(DATA_DIR, "landing")


def landing_file(day):
    return os.path.join(LANDING, f"payments_{day}.json")


def get_payments(day):
    with urllib.request.urlopen(f"{PAYMENTS_URL}/payments?date={day}", timeout=30) as r:
        payments = json.load(r)
    os.makedirs(LANDING, exist_ok=True)
    with open(landing_file(day), "w", encoding="utf-8") as f:
        json.dump(payments, f)
    print(f"{len(payments)} payments for {day} -> {landing_file(day)}")


def read_csv(name):
    with open(os.path.join(DATA_DIR, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_raw(day):
    from snowflake_conn import connect, ensure_tables

    with open(landing_file(day), encoding="utf-8") as f:
        payments = json.load(f)
    restaurants = read_csv("restaurants.csv")
    riders = read_csv("riders.csv")

    conn = connect()
    cur = conn.cursor()
    ensure_tables(cur)

    cur.execute("delete from payments where payment_date = %s", (day,))
    if payments:
        cur.executemany(
            "insert into payments (payment_id, order_id, amount_pkr, method, status, paid_at, payment_date)"
            " values (%s, %s, %s, %s, %s, %s, %s)",
            [(p["payment_id"], p["order_id"], p["amount_pkr"], p["method"], p["status"], p["paid_at"], day)
             for p in payments])

    # The CSVs are a full copy of the source system every night: replace, don't append.
    cur.execute("delete from restaurants")
    cur.executemany(
        "insert into restaurants (restaurant_id, name, city, cuisine, commission_rate, file_date)"
        " values (%s, %s, %s, %s, %s, %s)",
        [(r["restaurant_id"], r["name"], r["city"], r["cuisine"], r["commission_rate"], day) for r in restaurants])
    cur.execute("delete from riders")
    cur.executemany(
        "insert into riders (rider_id, name, city, vehicle, file_date) values (%s, %s, %s, %s, %s)",
        [(r["rider_id"], r["name"], r["city"], r["vehicle"], day) for r in riders])

    print(f"RAW loaded for {day}: {len(payments)} payments, {len(restaurants)} restaurants, {len(riders)} riders")
    conn.close()

def load_reviews(day):
    from snowflake_conn import connect, ensure_tables

    path = os.path.join(DATA_DIR, "reviews", f"reviews_{day}.csv")
    if not os.path.exists(path):
        print(f"No reviews file for {day}: {path}")
        return

    with open(path, newline="", encoding="utf-8") as f:
        reviews = list(csv.DictReader(f))

    conn = connect()
    cur = conn.cursor()
    ensure_tables(cur)

    cur.execute("delete from reviews where review_date = %s", (day,))
    if reviews:
        cur.executemany(
            "insert into reviews (review_id, restaurant_id, customer_id, rating, comment, reviewed_at, review_date)"
            " values (%s, %s, %s, %s, %s, %s, %s)",
            [(r["review_id"], r["restaurant_id"], r["customer_id"], r["rating"],
              r["comment"], r["reviewed_at"], day) for r in reviews])

    print(f"RAW reviews loaded for {day}: {len(reviews)} rows")
    conn.close()


if __name__ == "__main__":
    job, day = sys.argv[1], sys.argv[2]
    {"get_payments": get_payments, "load_raw": load_raw, "load_reviews": load_reviews}[job](day)
