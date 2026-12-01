#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
plugin_revision=$(git rev-parse HEAD)
host_revision=$(cat .github/computer-mcp-host.sha)
[[ "$host_revision" =~ ^[0-9a-f]{40}$ && "$host_revision" != 0000000000000000000000000000000000000000 ]]

workspace=$(mktemp -d "${RUNNER_TEMP:?Run on a macOS Actions runner}/formatter-interop.XXXXXXXX")
trap 'rm -rf "$workspace"' EXIT
version=$(python3 -c 'import json; print(json.load(open("cli-tree.json"))["executable_version"])')
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
toolchain="swift-$version-RELEASE"
url="https://download.swift.org/swift-$version-release/xcode/$toolchain/$toolchain-osx.pkg"
curl --fail --silent --show-error --location --retry 2 --output "$workspace/swift.pkg" "$url"
signature=$(pkgutil --check-signature "$workspace/swift.pkg")
echo "$signature"
grep -Fq 'Developer ID Installer: Swift Open Source (V9AUD2URP3)' <<< "$signature"
pkgutil --expand-full "$workspace/swift.pkg" "$workspace/swift"
formatter=$(find "$workspace/swift" -type f -path "*/usr/bin/swift-format")
test -x "$formatter"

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
