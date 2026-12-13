#!/usr/bin/env bash
# Starts the synthetic-data server, runs the browser tests, stops the server it started.
set -euo pipefail
cd "$(dirname "$0")/../../.."
PORT="${PORT:-8765}"
python v3/tests/e2e/server.py "$PORT" >/tmp/maawa-e2e-server.log 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
for _ in $(seq 1 50); do curl -sf "http://127.0.0.1:$PORT/api/v3/release" >/dev/null && break; sleep 0.2; done
BASE_URL="http://127.0.0.1:$PORT" node v3/tests/e2e/map.test.mjs
