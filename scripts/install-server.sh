#!/usr/bin/env bash
# Selçuk AI — Ubuntu/Debian sunucu kurulumu (x86_64 veya ARM64). selcukyus / M. Selçuk
# Kullanım: sudo bash scripts/install-server.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(id -u)" -eq 0 ] || { echo "root olarak çalıştırın: sudo bash $0"; exit 1; }

echo "==> Docker kontrolü"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
docker compose version >/dev/null

echo "==> Donanım"
RAM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
ARCH=$(uname -m)
GPU=no
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then GPU=yes; fi
echo "    Mimari: $ARCH · RAM: ${RAM_GB} GB · NVIDIA GPU: $GPU"

if [ ! -f .env ]; then
  read -rp "Alan adı (ör. selcuk.duckdns.org): " DOMAIN
  TOKEN=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-28)
  cp .env.example .env
  sed -i "s|^SELCUK_DOMAIN=.*|SELCUK_DOMAIN=${DOMAIN}|" .env
  sed -i "s|^SELCUK_API_TOKEN=.*|SELCUK_API_TOKEN=${TOKEN}|" .env
  sed -i "s|^SEARXNG_SECRET=.*|SEARXNG_SECRET=$(openssl rand -hex 32)|" .env
  chmod 600 .env
  echo
  echo "    >>> GİRİŞ PAROLAN: ${TOKEN}"
  echo "    >>> (.env dosyasında saklı; kimseyle paylaşma)"
  echo
fi

echo "==> Güvenlik duvarı (yalnızca SSH, 80, 443)"
if command -v ufw >/dev/null; then
  ufw allow OpenSSH >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; ufw allow 443/udp >/dev/null
  ufw --force enable >/dev/null
fi
# Oracle Cloud imajları iptables ile 80/443'ü kapatır:
if iptables -L INPUT 2>/dev/null | grep -q "REJECT"; then
  iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT || true
  iptables -I INPUT 6 -p tcp --dport 443 -j ACCEPT || true
  command -v netfilter-persistent >/dev/null && netfilter-persistent save || true
fi

COMPOSE="docker compose"
[ "$GPU" = yes ] && COMPOSE="docker compose -f docker-compose.yml -f docker-compose.gpu.yml"

echo "==> Servisler derleniyor ve başlatılıyor (ilk kurulum 5-15 dk)"
$COMPOSE up -d --build

echo "==> Donanıma uygun ilk model indiriliyor"
if [ "$GPU" = yes ]; then
  VRAM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | sort -n | tail -1)
  if   [ "$VRAM" -ge 22000 ]; then MODEL=qwen3.8:27b
  elif [ "$VRAM" -ge 11000 ]; then MODEL=gemma4:12b
  else MODEL=gemma4:e4b; fi
else
  if   [ "$RAM_GB" -ge 20 ]; then MODEL=qwen3.5:9b
  elif [ "$RAM_GB" -ge 10 ]; then MODEL=gemma4:e4b
  else MODEL=gemma4:e2b; fi
fi
echo "    Model: $MODEL (etiket bulunamazsa Model Kütüphanesi'nden başka bir model seçin)"
$COMPOSE exec -T ollama ollama pull "$MODEL" || echo "    UYARI: $MODEL indirilemedi."

if grep -q '^WITH_SPEECH=true' .env; then
  bash scripts/setup-voices.sh || echo "    UYARI: Türkçe ses indirilemedi."
fi

echo
echo "Kurulum tamam → https://$(grep '^SELCUK_DOMAIN=' .env | cut -d= -f2)"
echo "Durum: $COMPOSE ps · Günlük: $COMPOSE logs -f backend"
