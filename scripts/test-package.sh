#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
output=${1:-.build/plugin-test}
mkdir -p "$output"
python3 -B -m unittest discover -s Tests -p 'test_*.py'
python3 -B scripts/build_package.py "$output" | tee "$output/package-receipt.json"
