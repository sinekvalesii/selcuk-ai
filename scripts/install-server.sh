#!/usr/bin/env bash
# Selçuk AI — Ubuntu/Debian kurulumu (bulut sunucu veya ev sunucusu, x86_64/ARM64). selcukyus / M. Selçuk
# Kullanım: sudo bash scripts/install-server.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(id -u)" -eq 0 ] || { echo "root olarak çalıştırın: sudo bash $0"; exit 1; }

echo "==> Docker"
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
docker compose version >/dev/null

echo "==> Donanım"
RAM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
GPU=no
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then GPU=yes; fi
echo "    $(uname -m) · RAM ${RAM_GB} GB · NVIDIA GPU: $GPU"
if [ "$GPU" = yes ] && ! docker info 2>/dev/null | grep -qi nvidia; then
  echo "    UYARI: nvidia-container-toolkit kurulu görünmüyor. GPU'yu Docker'a vermek için:"
  echo "    https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html"
fi

setenv() { # setenv KEY VALUE → .env içinde ayarla/ekle
  if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}

if [ ! -f .env ]; then
  cp .env.example .env && chmod 600 .env
  echo
  echo "Erişim modu:"
  echo "  1) public     — alan adı + 80/443 açık (bulut sunucu)"
  echo "  2) tailscale  — yalnızca senin cihazların, port açılmaz (ev sunucusu için önerilen)"
  echo "  3) cloudflare — herkese açık link, port açılmaz (Cloudflare hesabı + alan adı gerekir)"
  read -rp "Seçim [1-3]: " M
  case "$M" in 2) MODE=tailscale ;; 3) MODE=cloudflare ;; *) MODE=public ;; esac
  setenv SELCUK_ACCESS_MODE "$MODE"
  if [ "$MODE" = public ] || [ "$MODE" = cloudflare ]; then
    read -rp "Alan adı (ör. ai.ornek.com): " DOMAIN; setenv SELCUK_DOMAIN "$DOMAIN"
  fi
  if [ "$MODE" = cloudflare ]; then
    read -rp "Cloudflare tunnel token: " CFT; setenv CLOUDFLARE_TUNNEL_TOKEN "$CFT"
  fi
  TOKEN=$(openssl rand -base64 30 | tr -d '/+=' | cut -c1-28)
  setenv SELCUK_API_TOKEN "$TOKEN"
  setenv SEARXNG_SECRET "$(openssl rand -hex 32)"
  [ "$RAM_GB" -lt 16 ] && [ "$GPU" = no ] && setenv SELCUK_NUM_CTX 8192
  echo; echo "    >>> GİRİŞ PAROLAN: ${TOKEN}   (.env içinde saklı, kimseyle paylaşma)"; echo
fi
MODE=$(grep '^SELCUK_ACCESS_MODE=' .env | cut -d= -f2)

# Compose dosyalarını .env'e yaz: sonraki tüm "docker compose" komutları aynı yapılandırmayı kullanır.
FILES="docker-compose.yml"
[ "$GPU" = yes ] && FILES="$FILES:docker-compose.gpu.yml"
[ "$MODE" != public ] && FILES="$FILES:docker-compose.home.yml"
setenv COMPOSE_FILE "$FILES"
[ "$MODE" = cloudflare ] && setenv COMPOSE_PROFILES cloudflare

echo "==> Güvenlik duvarı"
if command -v ufw >/dev/null; then
  ufw allow OpenSSH >/dev/null
  if [ "$MODE" = public ]; then ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; ufw allow 443/udp >/dev/null; fi
  ufw --force enable >/dev/null
fi
if [ "$MODE" = public ] && iptables -L INPUT 2>/dev/null | grep -q REJECT; then  # Oracle imajları
  iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT || true
  iptables -I INPUT 6 -p tcp --dport 443 -j ACCEPT || true
  command -v netfilter-persistent >/dev/null && netfilter-persistent save || true
fi

echo "==> Servisler derleniyor ve başlatılıyor (ilk kurulum 5-20 dk)"
docker compose up -d --build

URL="https://$(grep '^SELCUK_DOMAIN=' .env | cut -d= -f2)"
if [ "$MODE" = tailscale ]; then
  echo "==> Tailscale"
  command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
  tailscale status >/dev/null 2>&1 || tailscale up
  tailscale serve --bg 8080
  HOST=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
  URL="https://${HOST}"
  sed -i "s|^SELCUK_DOMAIN=.*|SELCUK_DOMAIN=${HOST}|" .env
  docker compose up -d backend  # CORS adresini güncelle
  echo "    Not: Tailscale yönetim panelinde DNS → 'HTTPS Certificates' açık olmalı."
fi
if [ "$MODE" = cloudflare ]; then
  echo "    Cloudflare panelinde tünelin Public Hostname hizmetini şu adrese yönlendir: http://caddy:80"
fi

echo "==> Donanıma uygun ilk model"
if [ "$GPU" = yes ]; then
  VRAM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | sort -n | tail -1)
  if   [ "$VRAM" -ge 22000 ]; then MODEL=gemma4:26b
  elif [ "$VRAM" -ge 11000 ]; then MODEL=gemma4:12b
  else MODEL=qwen3.5:4b; fi
else
  if   [ "$RAM_GB" -ge 24 ]; then MODEL=qwen3.5:9b
  elif [ "$RAM_GB" -ge 12 ]; then MODEL=gemma4:e4b
  else MODEL=qwen3.5:2b; fi
fi
echo "    $MODEL"
docker compose exec -T ollama ollama pull "$MODEL" || echo "    UYARI: $MODEL indirilemedi; Model Kütüphanesi'nden seçin."

grep -q '^WITH_SPEECH=true' .env && { bash scripts/setup-voices.sh || echo "    UYARI: Türkçe ses indirilemedi."; }

echo
echo "Kurulum tamam → ${URL}"
echo "Durum: docker compose ps · Günlük: docker compose logs -f backend · Güncelleme: bash scripts/update.sh"
