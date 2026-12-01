#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
host_revision=$(cat .github/computer-mcp-host.sha)
if [[ "${1:-}" == --host-revision ]]; then
  host_revision=${2:?Provide the full Host commit SHA after --host-revision}
  shift 2
fi
if [[ ! "$host_revision" =~ ^[0-9a-f]{40}$ || "$host_revision" == 0000000000000000000000000000000000000000 ]]; then
  echo "Provide a full Host commit SHA." >&2
  exit 1
fi
output=${1:-.build/plugin-test}
host=${COMPUTER_MCP_TEST_HOST:?Set COMPUTER_MCP_TEST_HOST to the provisioned Host smoke directory}
formatter=${FORMATTER_EXECUTABLE:?Set FORMATTER_EXECUTABLE to the supported swift-format executable}
if [[ "$host" != /* || ! -f "$host/verify-package.py" ]]; then
  echo "The provisioned Host smoke directory must be absolute and contain verify-package.py." >&2
  exit 1
fi
if [[ "$formatter" != /* || ! -f "$formatter" || ! -x "$formatter" ]]; then
  echo "The formatter binding must be an absolute path to an executable file." >&2
  exit 1
fi

swift package resolve
git diff --exit-code -- Package.resolved
swift format lint --strict --recursive --configuration .swift-format Package.swift Sources Tests
swift build -c release --disable-automatic-resolution
swift test --disable-automatic-resolution
bash scripts/test-package.sh "$output"
python3 "$host/verify-package.py" --host-revision "$host_revision" \
  --archive "$output/swift-format.zip" --case Tests/Fixtures/formatter-smoke.json \
  --bind formatter "$formatter"
