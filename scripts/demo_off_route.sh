#!/usr/bin/env bash
# Call local API after: uvicorn app.main:app --reload --app-dir .
set -euo pipefail
BASE="${BASE_URL:-http://127.0.0.1:8000}"
curl -sS -X POST "${BASE}/demo/swipe-30mi-off-route" | python3 -m json.tool
