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

if [ "${3:-local}" = "public" ]; then
  for forwarded_ip in "" "127.0.0.1"; do
    status=$(curl --silent --show-error --max-time 10 \
      --output /dev/null --write-out '%{http_code}' \
      -H "X-Forwarded-For: $forwarded_ip" \
      "${base_url}/api/database")

    if [ "$status" != "403" ]; then
      echo "Database access restriction failed: HTTP $status"
      exit 1
    fi
  done

  echo "Public database access correctly blocked"
fi
