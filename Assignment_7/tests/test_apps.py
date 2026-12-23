"""Unit tests for the pure logic in apps/. No Kafka, Snowflake or network needed."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps"))

import dashboard
import payments_api
import simulator
import snowflake_conn

RESTAURANT = {"restaurant_id": "1", "name": "Burns Road Biryani", "city": "Karachi"}
HAPPY_PATH = ["ACCEPTED", "READY", "RIDER_ASSIGNED", "PICKED_UP", "DELIVERED"]


def test_every_order_is_delivered_or_rejected_in_order():
    for seed in range(500):
        steps = simulator.lifecycle(random.Random(seed))
        times = [t for t, _ in steps]
        statuses = [s for _, s in steps]
        assert times == sorted(times)
        assert statuses in (HAPPY_PATH, ["REJECTED"])


def test_delivery_never_breaks_the_dbt_range_test():
    # dbt's assert_delivery_minutes_in_range fails above 180
    for seed in range(500):
        assert simulator.lifecycle(random.Random(seed))[-1][0] <= 180


def test_order_has_positive_amount_and_known_fee():
    order = simulator.make_order(RESTAURANT, random.Random(1))
    assert order["restaurant_id"] == 1
    assert order["amount_pkr"] > 0
    assert order["delivery_fee_pkr"] in (99, 149, 199)


def test_payment_is_food_plus_delivery_fee():
    rng = random.Random(2)
    order = simulator.make_order(RESTAURANT, rng)
    payment = simulator.make_payment(order, "captured", rng)
    assert payment["amount_pkr"] == order["amount_pkr"] + order["delivery_fee_pkr"]
    assert payment["order_id"] == order["order_id"]


def test_encrypted_key_is_decrypted_for_the_connector(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.BestAvailableEncryption(b"secret"))
    (tmp_path / "k.p8").write_bytes(pem)
    monkeypatch.setenv("SNOWFLAKE_PRIVATE_KEY_PATH", str(tmp_path / "k.p8"))
    monkeypatch.setenv("SNOWFLAKE_KEY_PASSPHRASE", "secret")
    der = snowflake_conn.private_key_der()
    assert serialization.load_der_private_key(der, None).private_numbers() == key.private_numbers()


def test_payments_api_returns_only_the_asked_day():
    lines = [json.dumps({"paid_at": "2026-12-07T23:59:59.000"}),
             json.dumps({"paid_at": "2026-12-08T00:00:00.000"}),
             ""]
    assert len(payments_api.payments_on(lines, "2026-12-07")) == 1
    assert len(payments_api.payments_on(lines, "2026-12-09")) == 0


def test_lag_counts_unread_events_and_never_goes_negative():
    committed = {("food-orders", 0): 10, ("food-orders", 1): 5, ("order-status", 0): 7}
    ends = {("food-orders", 0): 15, ("food-orders", 1): 5, ("order-status", 0): 6}  # end < committed: stale read
    assert dashboard.group_lag(committed, ends) == 5


def test_dashboard_sees_duplicates_and_late_deliveries():
    live = dashboard.Live()
    order = {"order_id": "O-1"}
    live.add("food-orders", order, 100.0)
    live.add("food-orders", order, 100.1)  # the duplicates drill sends it twice
    status = {"order_id": "O-1", "city": "Lahore"}
    live.add("order-status", {**status, "status": "PLACED", "event_at": "2026-12-09T10:00:00"}, 100.0)
    live.add("order-status", {**status, "status": "DELIVERED", "event_at": "2026-12-09T10:00:50"}, 150.0)
    snap = live.snapshot(150.0)
    assert snap["last_60s"] == {"events": 2, "orders": 1}
    assert snap["cities"]["Lahore"] == {"PLACED": 1, "DELIVERED": 1, "LATE": 1}  # 50 s > 45
    assert live.snapshot(200.2)["last_60s"] == {"events": 0, "orders": 0}  # older than 60 s drops out
