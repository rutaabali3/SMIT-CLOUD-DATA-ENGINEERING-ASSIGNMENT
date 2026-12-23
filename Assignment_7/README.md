# FoodRush: one business, every tool

The revision project from `../Revision-One-Project-Every-Tool-Simple.pptx`, running for real.
FoodRush is a made-up food delivery app in Karachi, Lahore and Islamabad. It uses the same topics,
restaurants and riders as the Kafka class exercise (`../../kafka/food-delivery`).

```
 HOT PATH (seconds)
 simulator.py ──► Kafka: food-orders, order-status, rider-locations ──► ops_dashboard.py (live)
 (customer,                                                     └─────► snowflake_sink.py ──► Snowflake RAW
  restaurant,
  rider apps) ──► payments_api.py
                       │
 COLD PATH (02:00)     ▼
 Airflow: wait_for_files ► get_payments ► load_raw ► dbt_snapshot ► dbt_build ► notify
                                              │            └──── Snowflake STAGING ► MARTS
                                   data/restaurants.csv, data/riders.csv

 RUNS ON: Docker · Shell scripts · GitHub Actions CI · AI agents (AGENTS.md)
```

| Piece | Where it is |
|---|---|
| Kafka | `docker-compose.yml` (kafka, kafka-init, kafka-ui) |
| Producers / consumers | `apps/simulator.py`, `apps/ops_dashboard.py`, `apps/snowflake_sink.py` |
| Payments API | `apps/payments_api.py` |
| Airflow | `airflow/dags/foodrush_nightly.py`, jobs in `apps/cold_path.py` |
| Snowflake | `apps/snowflake_conn.py` (RAW tables), `snowflake/setup.sql`, `snowflake/questions.sql` |
| dbt | `dbt/foodrush_dbt/` (staging, marts, snapshot, tests) |
| Docker | `docker-compose.yml`, `apps/Dockerfile`, `airflow/Dockerfile` |
| Shell | `scripts/*.sh` |
| CI | `.github/workflows/ci.yml`, `tests/test_apps.py`, `ruff.toml` |
| AI agents | `AGENTS.md` |

## 1. Start the hot path (no Snowflake needed)

Needs Docker Desktop. Run in Git Bash from this folder:

```bash
scripts/start.sh
docker compose logs -f simulator        # orders being placed, with partition and offset
docker compose logs -f ops-dashboard    # live totals per city every 5 seconds
scripts/status.sh                       # containers, topics, consumer lag
```

| URL | What |
|---|---|
| http://localhost:8085 | Kafka UI: topics, partitions, messages, consumer groups |
| http://localhost:8080 | Airflow (no login) |
| http://localhost:8000/payments?date=2026-12-07 | one day of payments, as JSON |

## 2. Connect Snowflake (the cold path)

1. Snowflake needs the `TRANSFORMER` role and `ANALYTICS` database from the dbt class. If not, run
   `snowflake/setup.sql` once as ACCOUNTADMIN.
2. Copy `.env.example` to `.env` and fill it in (same values as `~/.dbt/profiles.yml`).
   `SNOWFLAKE_KEY_FILE` is the path to your `.p8` private key.
3. Set the key passphrase **in your shell only**: `export SNOWFLAKE_KEY_PASSPHRASE='...'`
4. Start everything, including the Kafka → Snowflake sink, then run the nightly DAG now:

```bash
scripts/start.sh --with-snowflake
docker compose logs -f snowflake-sink   # "saved 12 orders, 60 statuses"
scripts/run_nightly.sh                  # then watch it in http://localhost:8080
```

FoodRush creates these schemas in `ANALYTICS`: `FOODRUSH_RAW`, `FOODRUSH_SNAPSHOTS`,
`FOODRUSH_STAGING`, `FOODRUSH_MARTS`. Answer the business questions with `snowflake/questions.sql`.

## 3. Class demos

| Demo | Do this | Watch |
|---|---|---|
| Consumer groups | Kafka UI → Consumers | ops-dashboard and snowflake-sink read the same topics at their own offsets |
| Consumer down, nothing lost | `docker compose stop snowflake-sink`, wait 1 min, `scripts/status.sh`, then `docker compose start snowflake-sink` | lag grows, then drains back to 0 |
| Eid night | `ORDERS_PER_SECOND=5 docker compose up -d simulator` | more orders per second on the dashboard |
| SCD Type 2 | `scripts/change_commission.sh 1 0.18`, then `scripts/run_nightly.sh` | `dim_restaurant` has two rows for Burns Road Biryani (15% and 18%) |
| A test blocks bad data | in `fct_orders.sql` change `o.delivery_fee_pkr,` to `-o.delivery_fee_pkr as delivery_fee_pkr,` and run the DAG | `dbt_build` fails, `notify` is skipped, the marts keep yesterday's data |
| CI | push to a branch and open a pull request | ruff, pytest, docker build, DAG import test and dbt parse run on GitHub |

## 4. Stop

```bash
scripts/stop.sh        # stop (Kafka events are gone, payments and Airflow history are kept)
scripts/stop.sh -v     # stop and delete everything
```

## Notes

- Time is sped up: **1 real second = 1 minute** in the story, so `delivery_minutes` in `fct_orders`
  is really seconds, and "late" means over 45.
- The sink is at-least-once: offsets are committed after the insert, so a crash can insert an event
  twice. `stg_orders` and `stg_order_status` remove duplicates.
- CI only runs when this folder is the root of its own GitHub repository (`.github/` must be at the top).
  It checks the code without connecting to Snowflake.
