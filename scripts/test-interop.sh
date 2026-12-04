#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
host=${1:?Host checkout}
revision=${2:?Host commit}
evidence=${3:?Evidence directory}
formatter=${FORMATTER_EXECUTABLE:-}
if [[ -z "$formatter" ]]; then
  tools=$(mktemp -d)
  trap 'rm -rf "$tools"' EXIT
  bash scripts/stage-formatter.sh "$tools"
  formatter="$tools/swift-format"
fi
mkdir -p "$evidence"
logs=.build/host-check/native
if ! python3 -B scripts/check_host.py \
    --host-source "$host" --host-sha "$revision" --plugin-source "$PWD" --plugin-sha "$(git rev-parse HEAD)" \
    --formatter "$formatter" --timeout 1200; then
  for log in "$logs/bootstrap-build.log" "$logs/swift-test.log"; do
    if [[ -f "$log" ]]; then cat "$log"; fi
  done
  exit 1
fi
if [[ ! "$logs/receipt.json" -ef "$evidence/receipt.json" ]]; then
  cp "$logs/receipt.json" "$evidence/receipt.json"
fi
cat "$evidence/receipt.json"
