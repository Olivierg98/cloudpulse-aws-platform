#!/usr/bin/env bash
set -euo pipefail

base_url="${1:-http://localhost:8000}"
expected_version="${2:-}"

curl --fail --retry 60 --retry-delay 5 --retry-all-errors "${base_url}/health"

response=$(curl --fail --silent --show-error "${base_url}/api/instance")
echo "$response"

if [ -n "$expected_version" ]; then
  actual_version=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["version"])' <<< "$response")

  if [ "$actual_version" != "$expected_version" ]; then
    echo "Version mismatch: expected $expected_version, got $actual_version"
    exit 1
  fi

  echo "Application version verified: $actual_version"
fi

curl --fail "${base_url}/api/database"
