#!/usr/bin/env bash
# Run the nightly Airflow DAG now instead of waiting for 02:00. Needs Snowflake set up (.env + passphrase).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T airflow airflow dags unpause foodrush_nightly
docker compose exec -T airflow airflow dags trigger foodrush_nightly
echo "Watch it run: http://localhost:8080/dags/foodrush_nightly"
