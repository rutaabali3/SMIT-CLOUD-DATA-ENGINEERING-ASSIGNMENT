"""One place that knows how to reach Snowflake and what the RAW tables look like.

Reads everything from environment variables (see .env.example). The key passphrase comes from
SNOWFLAKE_KEY_PASSPHRASE in your shell and is never written to a file.
"""

import os

RAW_SCHEMA = os.environ.get("SNOWFLAKE_RAW_SCHEMA", "FOODRUSH_RAW")

RAW_TABLES = {
    "food_orders": """order_id string, customer_id string, restaurant_id int, city string,
        amount_pkr number(10,2), delivery_fee_pkr number(10,2), placed_at timestamp_ntz,
        kafka_partition int, kafka_offset int""",
    "order_status": """order_id string, status string, city string, rider_id int,
        event_at timestamp_ntz, kafka_partition int, kafka_offset int""",
    "payments": """payment_id string, order_id string, amount_pkr number(10,2), method string,
        status string, paid_at timestamp_ntz, payment_date date""",
    "restaurants": """restaurant_id int, name string, city string, cuisine string,
        commission_rate number(5,3), file_date date""",
    "riders": "rider_id int, name string, city string, vehicle string, file_date date",
    "reviews": """review_id string, restaurant_id int, customer_id string,
        rating int, comment string, reviewed_at timestamp_ntz, review_date date""",
}


def private_key_der():
    """Read and decrypt the .p8 key ourselves, like dbt does. Passing private_key_file instead makes the
    connector refuse the key, because a file mounted from Windows always looks writable by everyone.
    """
    from cryptography.hazmat.primitives import serialization

    path = os.environ.get("SNOWFLAKE_PRIVATE_KEY_PATH", "/opt/keys/snowflake.p8")
    passphrase = os.environ.get("SNOWFLAKE_KEY_PASSPHRASE")
    with open(path, "rb") as f:
        key = serialization.load_pem_private_key(
            f.read(), passphrase.encode() if passphrase else None
        )
    return key.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def connect():
    import snowflake.connector  # imported here so the tests don't need it

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        role=os.environ["SNOWFLAKE_ROLE"],
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        database=os.environ["SNOWFLAKE_DATABASE"],
        private_key=private_key_der(),
    )


def ensure_tables(cur):
    """Create the RAW schema and tables if this is the first run. Safe to run every time."""
    cur.execute(f"create schema if not exists {RAW_SCHEMA}")
    cur.execute(f"use schema {RAW_SCHEMA}")
    for name, cols in RAW_TABLES.items():
        cur.execute(
            f"create table if not exists {name} ({cols}, "
            "loaded_at timestamp_ntz default current_timestamp())"
        )
