#!/usr/bin/env bash
# GitHub'dan son sürümü çekip yeniden başlatır. Veriler (sohbet, model, medya) Docker hacimlerinde korunur.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
COMPOSE="docker compose"
docker compose ps --services 2>/dev/null | grep -q comfyui && COMPOSE="docker compose -f docker-compose.yml -f docker-compose.gpu.yml"
$COMPOSE up -d --build
echo "Güncellendi."
