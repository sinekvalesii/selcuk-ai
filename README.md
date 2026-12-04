# Selçuk AI

**Kişisel yapay zekâ platformu.** Tek ekrandan sohbet, canlı web araştırması, görsel ve video üretimi, dosya analizi, sesli iletişim ve kalıcı hafıza sunar. Tamamen açık kaynak, kendi sunucunda çalışır ve ücretli API gerektirmez.

Geliştiren: **selcukyus · M. Selçuk**

---

## Özellikler (v0.1)

| Modül | Altyapı | Etiket |
|---|---|---|
| Sohbet (streaming, geçmiş, arama, otomatik başlık) | Ollama | Ücretsiz ve yerel |
| Canlı web araştırması (kaynaklı, tarihli) | SearXNG + httpx/BeautifulSoup | Ücretsiz ve internet bağlantılı |
| Görsel üretimi ve düzenleme | ComfyUI | Ücretsiz ve yerel · Donanım gerektiriyor |
| Video üretimi | ComfyUI (Wan 2.2 vb.) | Ücretsiz ve yerel · Donanım gerektiriyor |
| Konuşma → metin, altyazı | faster-whisper | Ücretsiz ve yerel |
| Metin → ses (Türkçe) | Piper | Ücretsiz ve yerel |
| Dosya analizi (PDF, DOCX, XLSX, CSV, JSON, görsel OCR, MP3/MP4) | pypdf, openpyxl, tesseract, ffprobe | Ücretsiz ve yerel |
| Hafıza, projeler, yönetim paneli | SQLite | Ücretsiz ve yerel |
| Büyük bulut modelleri (opsiyonel, varsayılan kapalı) | Groq · OpenRouter `:free` · Gemini | Ücretsiz kota sınırlı |

Bir modül çalışmıyorsa nedenini ve kurulum adımını gösterir, diğer modüller çalışmaya devam eder. Sahte sonuç üretilmez.

## Hızlı kurulum (sunucu)

```bash
git clone https://github.com/sinekvalesii/selcuk-ai.git
cd selcuk-ai
sudo bash scripts/install-server.sh
```

Ayrıntılar, sunucu seçenekleri ve maliyetler için: **[docs/SUNUCU.md](docs/SUNUCU.md)**

## Geliştirme ortamı

```bash
# Backend
cd backend && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
SELCUK_API_TOKEN=gelistirme-parolasi SELCUK_COOKIE_SECURE=false uvicorn app.main:app --reload
python -m pytest          # 26 test

# Frontend (/api isteklerini localhost:8000'e iletir)
cd frontend && npm install && npm run dev
```
Ollama (`ollama serve`) ve SearXNG yerelde ayrıca çalıştırılmalıdır.

Uçtan uca tarayıcı testi (model gerekmez, sahte servislerle): `bash scripts/e2e.sh`

## Dokümantasyon
- [docs/ANALIZ.md](docs/ANALIZ.md): teknik analiz, güncel modeller ve lisanslar, mimari, MVP, yol haritası
- [docs/SUNUCU.md](docs/SUNUCU.md): sunucu kurulumu, güncelleme, yedekleme
- [docs/WORKFLOWS.md](docs/WORKFLOWS.md): ComfyUI görsel ve video şablonları

## Klasör yapısı
```
backend/app/
  core/        ayarlar, veritabanı, güvenlik (auth, rate limit, SSRF)
  providers/   AI Provider Manager: ollama, searxng, comfyui, speech, files
  services/    araştırma motoru, sohbet bağlamı, görev kuyruğu, donanım tespiti
  api/         REST + SSE uç noktaları
backend/tests/ pytest
frontend/      Next.js 16 + TypeScript + Tailwind 4 (PWA)
docker/        Caddy, SearXNG, ComfyUI
storage/workflows/{image,video}/  ComfyUI şablonları
scripts/       kurulum, güncelleme, yedekleme, Türkçe ses
```

## Lisans notu
Uygulama kodu MIT lisanslıdır. Kullanılan modellerin ve araçların lisansları farklıdır (ör. ComfyUI ve Piper GPL-3.0, FLUX.2 [dev] ticari olmayan lisans). Ayrıntılar: docs/ANALIZ.md §2.

---
© 2026 M. Selçuk (selcukyus)
