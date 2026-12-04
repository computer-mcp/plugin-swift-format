#!/bin/bash
set -euo pipefail

output=${1:?Provide a staging directory}
mkdir -p "$output"
output=$(cd "$output" && pwd)
staging=$(mktemp -d "$output/download.XXXXXXXX")
trap 'rm -rf "$staging"' EXIT
cd "$(dirname "$0")/.."
version=$(python3 -c 'import json; print(json.load(open("cli-tree.json"))["executable_version"])')
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
toolchain="swift-$version-RELEASE"
url="https://download.swift.org/swift-$version-release/xcode/$toolchain/$toolchain-osx.pkg"
curl --fail --silent --show-error --location --retry 2 --output "$staging/swift.pkg" "$url"
signature=$(pkgutil --check-signature "$staging/swift.pkg")
echo "$signature" >&2
grep -Fq 'Developer ID Installer: Swift Open Source (V9AUD2URP3)' <<< "$signature"
pkgutil --expand-full "$staging/swift.pkg" "$staging/swift"
formatter=$(find "$staging/swift" -type f -path "*/usr/bin/swift-format")
test -x "$formatter"
ln "$formatter" "$output/swift-format"
