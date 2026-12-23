#!/usr/bin/env bash
# Stop FoodRush.  scripts/stop.sh        keep the data (Kafka topics are lost, Airflow history kept)
#                 scripts/stop.sh -v     also delete payments and Airflow history
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose --profile snowflake down "$@"
