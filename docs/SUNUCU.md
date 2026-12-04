# Sunucu Kurulumu

## Hangi sunucu?

| Seçenek | Maliyet | Çalışan modüller |
|---|---|---|
| **Oracle Cloud Always Free (ARM)** | Ücretsiz (kart doğrulaması gerekir) | Sohbet (küçük modeller, CPU, yavaş), araştırma, dosya, ses |
| Herhangi bir VPS (8–16 GB RAM, CPU) | Aylık düşük ücret | Aynı (CPU) |
| GPU sunucusu (NVIDIA, 12–24 GB VRAM) | Saatlik/aylık ücret | **Tüm modüller** (görsel + video dahil) |

⚠️ **Oracle limiti:** Oracle, Always Free ARM kotasını 15 Haziran 2026'da 4 OCPU / 24 GB'tan 2 OCPU / 12 GB'a düşürdü (InfoQ, FreeTierWatch). Bazı Oracle sayfaları hâlâ eski rakamı gösteriyor. Hesabını açtığında konsoldaki "Always Free-eligible" sınırını kontrol et. 12 GB RAM ile `gemma4:e4b` veya `gemma4:e2b` önerilir. Yanıt hızı, GPU ile karşılaştırıldığında belirgin şekilde düşüktür.

Önerilen yol: Önce ücretsiz sunucuda sohbet, araştırma, dosya ve ses modüllerini kur. Görsel ve video gerektiğinde aynı repoyu GPU sunucusuna `docker-compose.gpu.yml` ile kur.

## Ev sunucusu
Kendi bilgisayarını sunucu yapabilirsin. Kurulum betiği üç erişim modu sunuyor:

| Mod | Kim erişir | Port açma | Alan adı |
|---|---|---|---|
| **tailscale** (önerilen) | Yalnızca senin cihazların (telefon, laptop) | Hayır | Gerekmez, `https://makine.tailnet.ts.net` otomatik |
| cloudflare | İnternetteki herkes (parola korumalı) | Hayır | Cloudflare'de alan adı |
| public | İnternetteki herkes (parola korumalı) | 80/443 açılır | Gerekir |

Tailscale için: tailscale.com'da ücretsiz hesap aç ve telefonuna Tailscale uygulamasını kur. Betik sunucu tarafını kendisi ayarlar. Yönetim panelinde **DNS → HTTPS Certificates** seçeneğini aç.

## Ücretsiz bulut modelleri (opsiyonel)
Yerel donanımın çalıştıramadığı büyük modeller için: **Ayarlar → Ücretsiz bulut modelleri** bölümünden anahtar ekle ve servisi aç.
- **Groq:** console.groq.com/keys. Kart gerekmez. Günde 1.000 istek (gpt-oss-120b, qwen3.8-27b).
- **OpenRouter:** openrouter.ai/keys. Yalnızca `:free` modeller kullanılır. Günde 50 istek.
- **Gemini:** aistudio.google.com/apikey. **Faturalandırması kapalı** bir projeden anahtar al.

Bu servislere mesajların gider ve servislerin kendi içerik politikaları uygulanır. Yerel modeller filtresizdir ve veri sunucunda kalır.

## Kurulum (Ubuntu 22.04 / 24.04)

1. **Alan adı:** Ücretsiz bir alt alan adı al (ör. duckdns.org), A kaydını sunucu IP'sine yönlendir. HTTPS ve mikrofon (sesli giriş) için alan adı gerekir.
2. **Sunucuda:**
   ```bash
   git clone https://github.com/sinekvalesii/selcuk-ai.git
   cd selcuk-ai
   sudo bash scripts/install-server.sh
   ```
   Betik şunları yapar: Docker'ı kurar, erişim modunu sorar, `.env` dosyasını rastgele parola ve gizli anahtarla oluşturur (**parolayı ekrana bir kez yazar**), güvenlik duvarını moda göre ayarlar, GPU varsa GPU katmanını seçer ve donanıma uygun ilk modeli indirir. Seçimler `.env` içindeki `COMPOSE_FILE` değişkenine yazılır; sonraki tüm `docker compose` komutları aynı yapılandırmayla çalışır.
3. **Oracle'a özel:** Konsolda VCN → Security List → Ingress kurallarına TCP 80 ve 443 portlarını ekle. Betik sunucu içindeki iptables kuralını da açar.
4. Tarayıcıda `https://alan-adin` adresine git ve parolayla giriş yap.

## Günlük kullanım
```bash
docker compose ps                    # durum
docker compose logs -f backend       # günlükler
bash scripts/update.sh               # GitHub'dan güncelle
bash scripts/backup.sh               # sohbet, hafıza ve dosya yedeği
docker compose exec ollama ollama pull qwen3.5:9b   # komut satırından model indirme
```

## GPU sunucusu (görsel + video)
Gereksinimler: NVIDIA sürücüsü ve `nvidia-container-toolkit`. Kurulum betiği GPU'yu otomatik algılar. Elle başlatmak için:
```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```
Ardından modelleri ComfyUI hacmine indir ve iş akışlarını ekle: bkz. [WORKFLOWS.md](WORKFLOWS.md).

## Test durumu
- **Test edilenler:** 26 backend testi ve `bash scripts/e2e.sh` ile 11 adımlı uçtan uca tarayıcı testi. Bu test sahte Ollama/SearXNG/ComfyUI ile gerçek HTTP, SSE ve WebSocket protokolleri üzerinden giriş, sohbet, düşünme, dosya, araştırma, SSRF, görsel üretimi, hafıza, yönetim ve mobil görünümü kapsıyor.
- **Henüz test edilmeyenler:** Geliştirme ortamında Docker daemon'ı ve model indirme erişimi yoktu. `docker compose up`, gerçek model ağırlıkları ve ComfyUI imajı ilk kez senin sunucunda çalışacak. Sorun çıkarsa `docker compose logs` çıktısını paylaş.
