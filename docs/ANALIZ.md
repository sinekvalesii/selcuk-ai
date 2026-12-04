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
| 8 | Test ve dağıtım | ✅ 26 backend testi + 11 adımlı uçtan uca tarayıcı testi, CI, Docker, HTTPS |

## 7. "Opus 5.5 kadar güçlü" hedefi — gerçekçi değerlendirme (Aralık 2026)

| Ölçüt | Claude Opus 5.5 | En iyi açık model | Not |
|---|---|---|---|
| Artificial Analysis Intelligence Index | 58 | MiMo-V2.6-Pro: 46 | Özel test setleri eklenince açık modellerle fark büyüdü |
| Respan Index | 76.0 | Kimi K3.1 Pro: 71.5 | Kimi K3.1 Pro ~2.8T parametre, yüzlerce GB bellek ister |
| Tek GPU'da çalışan en iyi | — | Qwen3.8-27B: 42.1 (Respan) | 24 GB GPU, Apache-2.0 |

**Sonuç:** Ücretsiz donanımda ya da tek ev GPU'sunda Opus 5.5 seviyesine ulaşmak mümkün değil. Selçuk AI'ın "güç" stratejisi bu yüzden üç katmanlı:
1. **Model katmanı:** Donanıma uyan en iyi yerel model (CPU: Gemma 4 E4B · 24 GB GPU: Gemma 4 26B MoE / Qwen3.8 27B).
2. **Ücretsiz bulut katmanı (opsiyonel):** Groq (gpt-oss-120b, qwen3.8-27b: günde 1.000 istek), OpenRouter `:free` modelleri (Nemotron 3 Ultra 550B, Gemma 4 31B: günde 50 istek), Gemini ücretsiz katmanı. Varsayılan kapalı. Kota dolunca yerel modele geçilir, ücretli modele istek kodla engellenir.
3. **Sistem katmanı:** Model gücünü yanıt kalitesine çeviren mühendislik. Kaynaklı web araştırması, BM25 belge araması, düşünme modu, hafıza ve proje talimatları bu katmanda. Sıradaki adım araç kullanan ajan döngüsü.

## 8. Dosya araması neden BM25?
Türkçe belgeler üzerinde yerel modellerle yapılan bir değerlendirmede (arXiv:2609.28007, Eyl 2026) BM25 kanıt erişimi %65, E5-base embedding ise %59 çıktı. Fark istatistiksel olarak anlamlı değil (McNemar p>0.05). BM25 ek model, GPU ve bellek gerektirmediği için seçildi. Kök bulmada Türkçe için etkinliği gösterilmiş "ilk 5 karakter" (F5) yöntemi kullanılıyor (Can vd., 2008).

## 9. Doğrulanan teknik ayrıntılar (4 Ara 2026)
- Ollama'nın varsayılan bağlamı 24 GB'tan az VRAM'de **4k token**. Uzun belge ve araştırma bağlamı sessizce kesilmesin diye `num_ctx` 16384'e ayarlandı.
- Gemma 4, Qwen 3.5/3.8 ve gpt-oss düşünme (thinking) destekliyor. Düşünme `message.thinking` alanında ayrı akıyor; arayüz bunu katlanabilir panelde gösteriyor. Yardımcı çağrılarda (sorgu planı, başlık) düşünme kapatılıyor, böylece CPU'da gecikme düşüyor.
- Model etiketleri ollama.com'da doğrulandı: `gemma4:e2b/e4b/12b/26b/31b`, `qwen3.5:2b/4b/9b/27b`, `qwen3.8:27b`, `gpt-oss:20b`, `phi4-mini`.

## Kaynaklar
- Opus karşılaştırması: cybernews.com (AA Index güncellemesi), respan.ai (Ara 2026), emergent.sh
- Ücretsiz API limitleri: console.groq.com/docs/rate-limits, openrouter.ai/docs/api/reference/limits, ai.google.dev/gemini-api/docs/openai
- Türkçe RAG değerlendirmesi: arxiv.org/abs/2609.28007
- Ollama: docs.ollama.com/context-length, docs.ollama.com/capabilities/thinking, ollama.com/library
- Ollama modelleri: benchlm.ai/best/ollama-models (Ara 2026), ownyourmind.ai open-weight comparison
- Görsel: github.com/QwenLM/Qwen-Image, Wikipedia "Flux (text-to-image model)", simplismart.ai 2026 karşılaştırması
- Video: ltx.io/blog/open-video-model-vram-requirements, thundercompute.com, intelligibberish.com (lisans tablosu)
- Ses: bitdoze.com (Kasım 2026), cekura.ai TTS lisans incelemesi, Türkçe TTS araştırması (danielquillanroxas.github.io)
- Oracle Free Tier: docs.oracle.com, infoq.com (Temmuz 2026 limit değişikliği)
