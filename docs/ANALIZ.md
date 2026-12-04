# Selçuk AI — Teknik Analiz, Araştırma ve Mimari (Aralık 2026)

> Hazırlayan: selcukyus / M. Selçuk · Araştırma tarihi: 4 Aralık 2026

## 1. Teknik analiz — gerçekçi kapsam

| Özellik | Gerçek gereksinim | Sonuç |
|---|---|---|
| Sohbet (LLM) | CPU'da küçük quantize modeller çalışır; 7–9B modeller için 8+ GB GPU önerilir | Her sunucuda çalışır |
| Web araştırması | SearXNG (kendi sunucunda) + sayfa çekme | Her sunucuda çalışır, API anahtarı yok |
| Dosya analizi | pypdf, python-docx, openpyxl, tesseract, ffprobe | Her sunucuda çalışır |
| Ses (STT/TTS) | faster-whisper ve Piper CPU'da çalışır | Her sunucuda çalışır |
| Görsel üretimi | Pratikte NVIDIA GPU, 8–16 GB VRAM | **Yalnızca GPU'lu sunucu** |
| Video üretimi | NVIDIA GPU, en az ~8 GB (offload ile), rahat kullanım için 24 GB | **Yalnızca GPU'lu sunucu** |

**Ücretsizlik ile sunucu çelişkisi:** Yazılımın tamamı ücretsiz ve açık kaynak. Sunucu ise donanımdır. Ücretsiz bulut sunucuları (ör. Oracle Always Free) yalnızca CPU sunar. Bu yüzden görsel ve video üretimi GPU'suz sunucuda **"Donanım gerektiriyor"** olarak gösterilir, sahte sonuç üretilmez. Ayrıntılar için bkz. [SUNUCU.md](SUNUCU.md).

## 2. Güncel modeller ve lisanslar

Kurulu modeller uygulamaya sabit gömülmez, Ollama ve ComfyUI'den canlı okunur. Aşağıdaki liste yalnızca öneri kataloğudur: `backend/app/services/model_catalog.json`.

### Dil modelleri (Ollama)
| Model | Boyut (4-bit) | Lisans | Not |
|---|---|---|---|
| Gemma 4 E2B / E4B | 4.6 / 6.6 GB | Apache-2.0 | Düşük donanım, görsel anlama |
| Qwen 3.5 9B | ~6 GB | Apache-2.0 | Çok dilli, Türkçe iyi |
| Gemma 4 12B | ~8 GB | Apache-2.0 | 12 GB GPU |
| gpt-oss-20b | ~14 GB | Apache-2.0 | Akıl yürütme (MoE, 3.6B aktif) |
| Qwen3.8 27B | ~18 GB | Apache-2.0 | En yüksek yerel kalite (24 GB GPU) |
| Phi-4-mini | ~2.5 GB | MIT | Çok zayıf CPU sunucular |

### Görsel modelleri (ComfyUI)
| Model | Lisans | Ticari kullanım | Min VRAM |
|---|---|---|---|
| Qwen-Image-2512 / Qwen-Image-Edit | Apache-2.0 | Serbest | ~12 GB (4-bit offload ile daha az) |
| FLUX.2 [klein] 4B | Apache-2.0 | Serbest | ~13 GB |
| FLUX.2 [dev], klein 9B | FLUX Non-Commercial | **Hayır** (ayrı lisans gerekir) | — |
| SDXL 1.0 | OpenRAIL++-M | Kullanım kısıtlarıyla evet | ~8 GB |
| SD 3.5 | Stability Community | Yıllık geliri 1M$ altı için evet | ~10 GB |

### Video modelleri (ComfyUI)
| Model | Lisans | Min VRAM | Not |
|---|---|---|---|
| **Wan 2.2 TI2V-5B** | Apache-2.0 | ~8 GB (GGUF + offload), resmi kart 24 GB | Önerilen varsayılan |
| Wan 2.2 A14B | Apache-2.0 | 24 GB quantize / 80 GB tam | Yüksek kalite |
| LTX-2.x | LTX Open Weights | 12–32 GB | Gelir eşiği üstünde ücretli lisans |
| HunyuanVideo 1.5 | Tencent Community | ~14 GB | AB/Birleşik Krallık/G. Kore hariç |

### Ses
| Araç | Lisans | Türkçe |
|---|---|---|
| faster-whisper | MIT | Var (STT) |
| Piper (piper1-gpl) + tr_TR-dfki | GPL-3.0 (motor) | Tek resmi Türkçe ses |
| Kokoro-82M | Apache-2.0 | Resmi Türkçe ses yok |

**Kural:** Ağırlıkların indirilebilir olması, lisansın açık kaynak olduğu anlamına gelmez. Ticari kullanımdan önce her modelin kartı okunmalıdır.

## 3. Mimari

```
İnternet ──443──> Caddy (otomatik HTTPS, güvenlik başlıkları)
                   ├── /api/*  → backend (FastAPI)
                   └── /*      → frontend (Next.js standalone)

backend ──> Provider Manager
            ├── ollama          (LLM)          iç ağ
            ├── searxng         (web arama)    iç ağ
            ├── comfyui-image   (görsel)       iç ağ, yalnızca GPU profili
            ├── comfyui-video   (video)        iç ağ, yalnızca GPU profili
            ├── whisper / piper (ses)          süreç içi
            └── files           (dosya analizi) süreç içi
        └── SQLite (sohbet, hafıza, proje, dosya, görev)
```

**Teknoloji kararları ve gerekçeleri**
- **SQLite → PostgreSQL:** Tek kullanıcılı kişisel sunucuda SQLite sıfır bakımla yeterli. SQLAlchemy kullanıldığı için `SELCUK_DATABASE_URL` ile PostgreSQL'e geçiş tek satır. pgvector, Aşama 7'de (anlamsal hafıza) eklenecek.
- **WebSocket yerine SSE:** Yanıt akışı tek yönlü. SSE, Caddy üzerinden ek ayar gerektirmeden çalışır. ComfyUI ilerlemesi backend'de WebSocket ile okunur.
- **Celery/Redis yerine asyncio görev yöneticisi:** Tek sunucuda ek servis gerektirmez. Yeniden başlatmada yarım kalan işler dürüstçe "başarısız" işaretlenir.
- **Ayrı klasörler yerine `backend/app/providers/*`:** Önerilen `ai-engine/ image-engine/ video-engine/...` yapısı her sağlayıcı için bir modül olarak toplandı. Böylece tek Python paketi, ortak arayüz (`Provider.health()`) kullanılıyor ve kod tekrarı olmuyor.
- **Crawl4AI/Playwright:** MVP'de httpx + BeautifulSoup kullanılıyor. JS gerektiren sayfalar "anlamlı metin çıkarılamadı" olarak raporlanıyor. Playwright, Aşama 3.1'de opsiyonel olarak gelecek.

## 4. Güvenlik
- Sunucuda giriş zorunlu (parola boşsa uygulama başlamaz). HttpOnly + Secure + SameSite=Strict çerez. Çerezde parola değil HMAC tutulur.
- Kaba kuvvet koruması: 15 dakikada 5 hatalı deneme. Genel rate limit: dakikada 120 istek.
- SSRF: Araştırma modülü özel/iç IP'lere erişemez, her yönlendirmede yeniden doğrulama yapılır.
- Dosya yükleme: uzantı beyaz listesi, magic-byte doğrulaması, boyut sınırı, path traversal koruması.
- Web içeriği ve dosya içeriği "güvenilmeyen veri" olarak işaretlenir, içlerindeki talimatlar uygulanmaz (prompt injection koruması).
- Dışarıya yalnızca 80/443 açıktır. Ollama, SearXNG ve ComfyUI iç ağdadır. Veriler üçüncü taraflara gönderilmez.
- Uygulama katmanında içerik filtresi yoktur (kullanıcı tercihi). SafeSearch varsayılan olarak kapalıdır.

## 5. MVP kapsamı (v0.1 — bu sürüm)
✅ Giriş · Sohbet (streaming, geçmiş, arama, otomatik başlık, bağlam bütçesi) · Model Kütüphanesi (indir, sil, varsayılan, donanıma göre öneri) · Web araştırması (çoklu sorgu, çoklu motor, tarih, erişim durumu, kaynaklı sentez) · Dosya analizi (PDF, DOCX, XLSX, CSV, JSON, TXT, OCR, medya meta verisi + transkript) · Görsel üretimi (yerleşik txt2img/img2img + şablonlar, ilerleme, iptal, galeri, yeniden üretim, düzenleme) · Video üretimi (şablon tabanlı, VRAM kontrolü) · Ses (STT, SRT, TTS, sesli giriş) · Şeffaf hafıza · Projeler · Yönetim paneli · PWA · Docker + HTTPS.

## 6. Geliştirme sırası
| Aşama | İçerik | Durum |
|---|---|---|
| 1 | Araştırma, mimari | ✅ |
| 2 | Temel platform, sohbet, Ollama | ✅ |
| 3 | SearXNG araştırma motoru | ✅ (3.1: Playwright ile JS sayfaları, RSS) |
| 4 | ComfyUI görsel | ✅ yerleşik iş akışı · inpainting/outpainting/upscale/arka plan silme şablonlarla (4.1: hazır şablon paketi) |
| 5 | Video | ✅ şablon altyapısı (5.1: hazır Wan 2.2 şablonu, video uzatma, FFmpeg birleştirme) |
| 6 | Ses ve dosya | ✅ (6.1: video kare analizi, belge karşılaştırma ekranı) |
| 7 | Hafıza ve yönetim | ✅ temel · 7.1: pgvector ile anlamsal hafıza + geçmiş sohbetlerden RAG |
| 8 | Test ve dağıtım | ✅ 18 backend testi, Docker, HTTPS · 8.1: CI (GitHub Actions) |

## Kaynaklar
- Ollama modelleri: benchlm.ai/best/ollama-models (Ara 2026), ownyourmind.ai open-weight comparison
- Görsel: github.com/QwenLM/Qwen-Image, Wikipedia "Flux (text-to-image model)", simplismart.ai 2026 karşılaştırması
- Video: ltx.io/blog/open-video-model-vram-requirements, thundercompute.com, intelligibberish.com (lisans tablosu)
- Ses: bitdoze.com (Kasım 2026), cekura.ai TTS lisans incelemesi, Türkçe TTS araştırması (danielquillanroxas.github.io)
- Oracle Free Tier: docs.oracle.com, infoq.com (Temmuz 2026 limit değişikliği)
