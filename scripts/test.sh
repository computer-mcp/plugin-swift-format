#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
output=${1:-.build/plugin-test}
mkdir -p "$output"
swift package resolve
git diff --exit-code -- Package.resolved
swift format lint --strict --recursive --configuration .swift-format Package.swift Sources Tests
swift build -c release --disable-automatic-resolution
swift test --disable-automatic-resolution
python3 -B -m unittest discover -s Tests -p 'test_*.py'
python3 -B scripts/build_package.py "$output" | tee "$output/package-receipt.json"
