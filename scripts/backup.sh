#!/usr/bin/env bash
# Sohbet, hafıza, dosya ve üretimleri yedekler (modeller hariç; yeniden indirilebilir).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="backup-$(date +%Y%m%d-%H%M).tar.gz"
docker compose exec -T backend tar czf - --exclude=data/hf -C /app/backend data > "$OUT"
echo "Yedek: $OUT"
