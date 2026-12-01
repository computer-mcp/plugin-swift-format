#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
plugin_revision=$(git rev-parse HEAD)
host_revision=$(cat .github/computer-mcp-host.sha)
[[ "$host_revision" =~ ^[0-9a-f]{40}$ && "$host_revision" != 0000000000000000000000000000000000000000 ]]

workspace=$(mktemp -d "${RUNNER_TEMP:?Run on a macOS Actions runner}/formatter-interop.XXXXXXXX")
trap 'rm -rf "$workspace"' EXIT
bash scripts/stage-formatter.sh "$workspace/formatter"
formatter="$workspace/formatter/swift-format"

host="$workspace/host"
git init "$host"
git -C "$host" fetch --no-tags --depth=1 https://github.com/computer-mcp/computer-mcp.git "$host_revision"
git -C "$host" checkout --detach FETCH_HEAD

evidence=.build/host-check/native
if ! python3 -B scripts/check_host.py \
  --host-source "$host" --host-sha "$host_revision" \
  --plugin-source "$PWD" --plugin-sha "$plugin_revision" \
  --formatter "$formatter" --timeout 1200; then
  for log in "$evidence/bootstrap-build.log" "$evidence/swift-test.log"; do
    if [[ -f "$log" ]]; then cat "$log"; fi
  done
  exit 1
fi
cat "$evidence/receipt.json"
