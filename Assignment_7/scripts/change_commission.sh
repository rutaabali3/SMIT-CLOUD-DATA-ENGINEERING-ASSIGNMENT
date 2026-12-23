#!/usr/bin/env bash
# SCD Type 2 demo: change one restaurant's commission in the "restaurant system" export.
#   scripts/change_commission.sh 1 0.18     (restaurant 1 = Burns Road Biryani)
# Then run scripts/run_nightly.sh: the dbt snapshot keeps the old rate and adds the new one.
set -euo pipefail
cd "$(dirname "$0")/.."
id="${1:?restaurant_id}" rate="${2:?new rate, e.g. 0.18}"
awk -F, -v OFS=, -v id="$id" -v rate="$rate" 'NR > 1 && $1 == id {$5 = rate} 1' data/restaurants.csv > data/restaurants.tmp
mv data/restaurants.tmp data/restaurants.csv
grep "^$id," data/restaurants.csv
