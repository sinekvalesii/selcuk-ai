#!/usr/bin/env bash
# Piper Türkçe sesini (tr_TR-dfki-medium) backend veri hacmine indirir.
set -euo pipefail
cd "$(dirname "$0")/.."
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium"
docker compose exec -T backend sh -c "
  mkdir -p /app/backend/data/voices && cd /app/backend/data/voices &&
  curl -fsSL -o tr_TR-dfki-medium.onnx '$BASE/tr_TR-dfki-medium.onnx' &&
  curl -fsSL -o tr_TR-dfki-medium.onnx.json '$BASE/tr_TR-dfki-medium.onnx.json'"
echo "Türkçe ses kuruldu (tr_TR-dfki-medium). Ayarlar → Modüller'de Piper 'hazır' görünmeli."
