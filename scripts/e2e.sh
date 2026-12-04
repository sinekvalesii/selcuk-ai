#!/usr/bin/env bash
# Uçtan uca test: sahte Ollama/SearXNG/ComfyUI + gerçek backend + gerçek frontend + headless Chrome.
# Gereksinim: backend/.venv (pip install -r requirements-dev.txt), frontend/node_modules, Google Chrome.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd); DATA=$(mktemp -d); OUT=${E2E_OUT:-$ROOT/e2e-shots}
export E2E_PASSWORD=e2e-parola-123456
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$DATA"' EXIT

backend/.venv/bin/python -I tests/e2e/fake_services.py &
(cd backend && SELCUK_DATA_DIR=$DATA SELCUK_API_TOKEN=$E2E_PASSWORD SELCUK_COOKIE_SECURE=false \
  SELCUK_SEARXNG_URL=http://127.0.0.1:8081 SELCUK_OLLAMA_URL=http://127.0.0.1:11434 SELCUK_COMFYUI_URL=http://127.0.0.1:8188 \
  .venv/bin/uvicorn app.main:app --port 8000 --log-level warning) &
(cd frontend && npx next dev -p 3000 >/dev/null 2>&1) &

for _ in $(seq 60); do curl -fs localhost:3000/login >/dev/null 2>&1 && curl -fs localhost:8000/api/health >/dev/null && break; sleep 2; done
[ -d tests/e2e/node_modules ] || (cd tests/e2e && npm install --silent --no-save playwright-core)
node tests/e2e/e2e.mjs http://localhost:3000 "$OUT"
