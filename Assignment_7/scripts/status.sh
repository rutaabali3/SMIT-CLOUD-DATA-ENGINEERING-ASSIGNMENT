#!/usr/bin/env bash
# Is everything up? Which topics exist? Is any consumer group falling behind (LAG)?
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: don't rewrite /opt/... paths
cd "$(dirname "$0")/.."
K="docker compose exec -T kafka /opt/kafka/bin"

echo "== containers"
docker compose --profile snowflake ps --format "table {{.Service}}\t{{.Status}}"
echo; echo "== topics"
$K/kafka-topics.sh --bootstrap-server localhost:9092 --list
echo; echo "== consumer groups (LAG = events waiting to be read)"
$K/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --all-groups 2>/dev/null \
  | awk 'NF && $1 != "GROUP" {lag[$1] += $6} END {for (g in lag) printf "%-16s lag %d\n", g, lag[g]}'
echo; echo "== payments API"
curl -s http://localhost:8000/health; echo
