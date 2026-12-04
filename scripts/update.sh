#!/usr/bin/env bash
# GitHub'dan son sürümü çekip yeniden başlatır. Veriler (sohbet, model, medya) Docker hacimlerinde korunur.
# Compose dosyaları ve profiller .env içindeki COMPOSE_FILE / COMPOSE_PROFILES'tan okunur.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
docker compose up -d --build
docker image prune -f >/dev/null
echo "Güncellendi."
