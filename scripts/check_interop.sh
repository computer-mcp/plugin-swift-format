#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
host_revision=$(cat .github/computer-mcp-host.sha)
[[ "$host_revision" =~ ^[0-9a-f]{40}$ && "$host_revision" != 0000000000000000000000000000000000000000 ]]

workspace=$(mktemp -d "${RUNNER_TEMP:?Run on a macOS Actions runner}/formatter-interop.XXXXXXXX")
trap 'rm -rf "$workspace"' EXIT
host="$workspace/host"
git init "$host"
git -C "$host" fetch --no-tags --depth=1 https://github.com/computer-mcp/computer-mcp.git "$host_revision"
git -C "$host" checkout --detach FETCH_HEAD

bash scripts/test-interop.sh "$host" "$host_revision" "$PWD/.build/host-check/native"
