#!/usr/bin/env bash
# Class drills: break one thing on purpose, watch http://localhost:8090, then turn it off.
#
#   scripts/drill.sh surge on|off           Eid night: 10x orders
#   scripts/drill.sh sink-down on|off       Snowflake sink stops; lag grows, nothing is lost
#   scripts/drill.sh duplicates on|off      app bug sends every order twice; dbt staging removes them
#   scripts/drill.sh payments-down on|off   payments API can't be read at night; Airflow retries, then fails
#   scripts/drill.sh bad-data on|off        negative delivery fees; a dbt test stops them before the marts
#   scripts/drill.sh reset                  turn everything off
#
# Tip for class: FOODRUSH_RETRY_MINUTES=1 in .env, so failing runs end in about 3 minutes instead of 30.
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: don't rewrite /store/... paths
cd "$(dirname "$0")/.."

STG=dbt/foodrush_dbt/models/staging/stg_orders.sql
GOOD='    delivery_fee_pkr,'
BAD='    -delivery_fee_pkr as delivery_fee_pkr,'

# The simulator's current setting, so surge and duplicates don't cancel each other.
current() { docker compose exec -T simulator printenv "$1" 2>/dev/null || echo "$2"; }

simulator() {  # simulator <orders per second> <duplicate 0|1>
  ORDERS_PER_SECOND="$1" DUPLICATE_ORDERS="$2" docker compose up -d --no-deps simulator
}

nightly() { scripts/run_nightly.sh; }

say() { printf '\n%s\n' "$*"; }

case "${1:-}:${2:-}" in
  surge:on)
    simulator 5 "$(current DUPLICATE_ORDERS 0)"
    say "Eid night: 5 orders a second. Dashboard: order events in the last 60 s climb about 10x."
    say "Ask: why does Kafka cope? (3 partitions; add consumers to a group to share the work)" ;;
  surge:off)
    simulator "$(grep -E '^ORDERS_PER_SECOND=' .env | cut -d= -f2 || echo 0.5)" "$(current DUPLICATE_ORDERS 0)"
    say "Back to normal speed." ;;

  sink-down:on)
    docker compose --profile snowflake stop snowflake-sink
    say "Snowflake sink stopped. Dashboard: snowflake-sink lag climbs; Refresh warehouse shows RAW going stale."
    say "Ask: is any order lost? (no: the events wait in Kafka at the sink's last committed offset)" ;;
  sink-down:off)
    docker compose --profile snowflake start snowflake-sink
    say "Sink started. Dashboard: lag drains back to 0 within seconds." ;;

  duplicates:on)
    simulator "$(current ORDERS_PER_SECOND 0.5)" 1
    say "Every order is now sent twice. Dashboard: order events = 2 x distinct orders."
    say "Wait about 20 s, then Refresh warehouse: duplicates in RAW grow, STAGING still has one row per order."
    say "Run scripts/run_nightly.sh: the unique test on stg_orders.order_id passes, because staging removes them." ;;
  duplicates:off)
    simulator "$(current ORDERS_PER_SECOND 0.5)" 0
    say "Orders are sent once again." ;;

  payments-down:on)
    docker compose exec -T payments-api touch /store/OUTAGE
    nightly
    say "Payments API outage: reads fail, payments are still saved. Dashboard: Payments API Down;"
    say "get_payments goes to 'up for retry', then 'failed', and everything after it is skipped."
    say "Ask: why is it good that dbt never ran? (the marts keep yesterday's correct numbers)" ;;
  payments-down:off)
    docker compose exec -T payments-api rm -f /store/OUTAGE
    say "Payments API back. If the run is still retrying, its next try succeeds. If it already failed:"
    say "  scripts/run_nightly.sh" ;;

  bad-data:on)
    grep -qxF "$GOOD" "$STG" || { echo "stg_orders.sql doesn't have the expected line; is the drill already on?"; exit 1; }
    sed -i "s/^    delivery_fee_pkr,$/$BAD/" "$STG"
    nightly
    say "stg_orders now flips every delivery fee negative. Dashboard: dbt_build fails, notify is skipped."
    say "Refresh warehouse: 'last rebuilt' on MARTS doesn't move. The test on stg_orders stopped the bad data first."
    say "Turn it off with: scripts/drill.sh bad-data off" ;;
  bad-data:off)
    if grep -qxF "$BAD" "$STG"; then sed -i "s/^    -delivery_fee_pkr as delivery_fee_pkr,$/$GOOD/" "$STG"; fi
    nightly
    say "stg_orders.sql restored, and a clean nightly run is rebuilding staging and the marts." ;;

  reset:*)
    unset ORDERS_PER_SECOND
    DUPLICATE_ORDERS=0 docker compose up -d --no-deps simulator
    docker compose exec -T payments-api rm -f /store/OUTAGE
    docker compose --profile snowflake start snowflake-sink 2>/dev/null || true
    if grep -qxF "$BAD" "$STG"; then
      sed -i "s/^    -delivery_fee_pkr as delivery_fee_pkr,$/$GOOD/" "$STG"
      say "stg_orders.sql restored: run scripts/run_nightly.sh to rebuild staging and the marts."
    fi
    say "All drills off." ;;

  *)
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
    exit 1 ;;
esac
