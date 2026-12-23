#!/usr/bin/env bash
# Start FoodRush.  scripts/start.sh                    hot path + Airflow
#                  scripts/start.sh --with-snowflake   ...plus the Kafka -> Snowflake sink
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Put your Snowflake details in it, then run this again."
  exit 1
fi

if [ "${1:-}" = "--with-snowflake" ]; then
  : "${SNOWFLAKE_KEY_PASSPHRASE?export SNOWFLAKE_KEY_PASSPHRASE first (see .env.example)}"
  docker compose --profile snowflake up -d --build
else
  docker compose up -d --build
fi

cat <<MSG

FoodRush is starting (Airflow takes about a minute).
  Kafka UI      http://localhost:8085
  Airflow       http://localhost:8080   (no login)
  Payments API  http://localhost:8000/health

  Live orders:     docker compose logs -f simulator
  Ops dashboard:   docker compose logs -f ops-dashboard
  Health check:    scripts/status.sh
MSG
