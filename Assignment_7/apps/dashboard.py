"""The class dashboard: http://localhost:8090

CONSUMER (group "web-dashboard") for the hot path, plus Snowflake and Airflow for the cold path.

    GET /                the page
    GET /api/live        Kafka counters, consumer lag, payments API, latest Airflow run (free)
    GET /api/warehouse   RAW / STAGING / MARTS numbers from Snowflake (wakes the warehouse, so only on a button)
"""
import json
import os
import threading
import time
import urllib.request
from collections import Counter, defaultdict, deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

KAFKA = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
AIRFLOW_URL = os.environ.get("AIRFLOW_URL", "http://localhost:8080")
PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "http://localhost:8000")
TOPICS = ("food-orders", "order-status", "rider-locations")
GROUPS = ("ops-dashboard", "snowflake-sink", "web-dashboard")
TASKS = ("wait_for_files", "get_payments", "load_raw", "dbt_snapshot", "dbt_build", "notify")
LATE_AFTER = 45  # story minutes = real seconds
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")


class Live:
    """What the dashboard has seen on Kafka since it started."""

    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.time()
        self.cities = defaultdict(Counter)
        self.placed_at = {}
        self.riders_seen = {}
        self.recent_orders = deque()  # (seen at, order_id) for every food-orders event

    def add(self, topic, e, now):
        if topic == "rider-locations":
            self.riders_seen[e["rider_id"]] = now
        elif topic == "food-orders":
            self.recent_orders.append((now, e["order_id"]))
        else:
            self.cities[e["city"]][e["status"]] += 1
            at = datetime.fromisoformat(e["event_at"])
            if e["status"] == "PLACED":
                self.placed_at[e["order_id"]] = at
            elif e["status"] == "DELIVERED" and e["order_id"] in self.placed_at:
                minutes = (at - self.placed_at.pop(e["order_id"])).total_seconds()
                self.cities[e["city"]]["LATE"] += minutes > LATE_AFTER

    def snapshot(self, now):
        while self.recent_orders and now - self.recent_orders[0][0] > 60:
            self.recent_orders.popleft()
        return {
            "uptime_s": round(now - self.started),
            "cities": {c: dict(n) for c, n in sorted(self.cities.items())},
            "last_60s": {"events": len(self.recent_orders), "orders": len({o for _, o in self.recent_orders})},
            "riders_gps": sum(1 for seen in self.riders_seen.values() if now - seen < 5),
        }


LIVE = Live()


def consume():
    from kafka import KafkaConsumer

    while True:  # Kafka may not be ready yet, or may restart during class
        try:
            consumer = KafkaConsumer(*TOPICS, bootstrap_servers=KAFKA, group_id="web-dashboard",
                                     auto_offset_reset="latest", value_deserializer=lambda v: json.loads(v))
            for msg in consumer:
                with LIVE.lock:
                    LIVE.add(msg.topic, msg.value, time.time())
        except Exception as e:  # noqa: BLE001 - keep the dashboard up whatever Kafka does
            print(f"Kafka: {e}; retrying in 5 s", flush=True)
            time.sleep(5)


def group_lag(committed, ends):
    """Events waiting to be read: end offset minus committed offset, summed over partitions."""
    return sum(max(ends.get(tp, off) - off, 0) for tp, off in committed.items())


_kafka = {}


def consumer_lag():
    from kafka import KafkaAdminClient, KafkaConsumer, TopicPartition

    if not _kafka:
        _kafka["admin"] = KafkaAdminClient(bootstrap_servers=KAFKA)
        _kafka["ends"] = KafkaConsumer(bootstrap_servers=KAFKA)
    admin, reader = _kafka["admin"], _kafka["ends"]
    tps = [TopicPartition(t, p) for t in TOPICS for p in reader.partitions_for_topic(t) or ()]
    ends = reader.end_offsets(tps)
    lag = {}
    for g in GROUPS:
        committed = {tp: o.offset for tp, o in admin.list_consumer_group_offsets(g).items() if o.offset >= 0}
        lag[g] = group_lag(committed, ends) if committed else None  # None: group has never read
    return lag


def get_json(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def latest_run():
    base = f"{AIRFLOW_URL}/api/v2/dags/foodrush_nightly/dagRuns"
    runs = get_json(f"{base}?limit=1&order_by=-run_after")["dag_runs"]
    if not runs:
        return None
    r = runs[0]
    tis = get_json(f"{base}/{quote(r['dag_run_id'], safe='')}/taskInstances")["task_instances"]
    states = {t["task_id"]: t["state"] for t in tis}
    return {"run_id": r["dag_run_id"], "state": r["state"], "run_type": r["run_type"],
            "start": r.get("start_date"), "end": r.get("end_date"),
            "tasks": [{"id": t, "state": states.get(t)} for t in TASKS]}


def try_(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - one broken piece must not blank the page
        return {"error": f"{type(e).__name__}: {e}"[:300]}


def payments_up():
    try:
        return get_json(f"{PAYMENTS_URL}/health", timeout=2).get("ok", False)
    except OSError:
        return False


def live():
    now = time.time()
    with LIVE.lock:
        out = LIVE.snapshot(now)
    out.update(lag=try_(consumer_lag), payments_api=payments_up(), airflow=try_(latest_run),
               at=datetime.now().strftime("%H:%M:%S"))
    return out


WAREHOUSE_LOCK = threading.Lock()


def warehouse():
    if not os.environ.get("SNOWFLAKE_ACCOUNT"):
        return {"error": "Snowflake not connected: fill in .env and run scripts/start.sh --with-snowflake"}
    from snowflake_conn import RAW_SCHEMA, connect

    with WAREHOUSE_LOCK:  # one query batch at a time, however often the button is pressed
        conn = connect()
        try:
            cur = conn.cursor()
            one = lambda sql: cur.execute(sql).fetchone()
            raw = one(f"select count(*), count(distinct order_id), max(loaded_at),"
                      f" datediff('second', max(loaded_at), current_timestamp()::timestamp_ntz)"
                      f" from {RAW_SCHEMA}.food_orders")
            stg = one("select count(*) from FOODRUSH_STAGING.stg_orders")
            rebuilt = one("select last_altered from information_schema.tables"
                          " where table_schema = 'FOODRUSH_MARTS' and table_name = 'FCT_ORDERS'")
            cities = cur.execute(
                "select city, count(*), sum(amount_pkr), sum(commission_pkr), round(100 * avg(iff(is_late, 1, 0)), 1)"
                " from FOODRUSH_MARTS.fct_orders group by 1 order by 1").fetchall()
        finally:
            conn.close()
    return {
        "raw": {"rows": raw[0], "distinct_orders": raw[1], "last_loaded": raw[2], "seconds_ago": raw[3]},
        "staging_orders": stg[0],
        "marts_rebuilt": rebuilt[0] if rebuilt else None,
        "cities": [{"city": c, "delivered": n, "food_pkr": f, "commission_pkr": k, "late_pct": p}
                   for c, n, f, k, p in cities],
        "at": datetime.now().strftime("%H:%M:%S"),
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            with open(PAGE, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/api/live":
            return self._send(200, live())
        if self.path == "/api/warehouse":
            return self._send(200, try_(warehouse))
        self._send(404, {"error": "not found"})

    def log_message(self, *args):  # keep the container log quiet
        pass


if __name__ == "__main__":
    threading.Thread(target=consume, daemon=True).start()
    print("Dashboard on http://localhost:8090", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
