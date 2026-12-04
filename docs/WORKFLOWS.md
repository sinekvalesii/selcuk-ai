# ComfyUI İş Akışı Şablonları

Selçuk AI iki yolla görsel ve video üretir:

1. **Yerleşik iş akışı (yalnızca görsel):** ComfyUI `models/checkpoints/` klasöründeki SD 1.5, SDXL veya SD 3.5 checkpoint'leriyle text-to-image ve image-to-image yapar. Ek ayar gerekmez.
2. **Şablonlar:** ComfyUI'de çalışan herhangi bir iş akışı (Qwen-Image, FLUX.2 klein, inpainting, upscaling, arka plan silme, Wan 2.2 video vb.).

## Şablon ekleme
1. ComfyUI arayüzünde iş akışını aç (ComfyUI'nin şablon tarayıcısında Wan 2.2, Qwen-Image vb. hazır iş akışları var). Gerekli modelleri indir ve bir kez elle çalıştırarak test et.
2. Değişecek alanlara yer tutucu yaz:

| Yer tutucu | Değer |
|---|---|
| `{{prompt}}` | Kullanıcı prompt'u |
| `{{negative}}` | Negatif prompt |
| `{{seed}}` | Seed (sayı) |
| `{{width}}` / `{{height}}` | Çözünürlük (sayı) |
| `{{steps}}` / `{{cfg}}` | Kalite ayarları (sayı) |
| `{{frames}}` / `{{fps}}` | Video uzunluğu (sayı) |
| `{{image}}` | Yüklenen referans görselin ComfyUI'deki adı (LoadImage düğümü) |
| `{{denoise}}` | Değişim gücü |

   Not: Sayısal alanlara yer tutucu yazmak için düğüm girişini "widget → input" yapman veya dışa aktardıktan sonra JSON'da değeri `"{{seed}}"` ile değiştirmen gerekir. Alan tamamen bir yer tutucuysa, gerçek tipiyle (sayı) yerleştirilir.
3. **Workflow → Export (API)** ile kaydet:
   - Görsel: `storage/workflows/image/<ad>.json`
   - Video: `storage/workflows/video/<ad>.json`
4. İsteğe bağlı olarak yanına `<ad>.meta.json` ekle:
   ```json
   { "name": "Wan 2.2 5B · Yazıdan Video", "description": "720p, 24fps", "min_vram_gb": 8, "needs_image": false }
   ```
   `needs_image: true` olduğunda (image-to-video, inpainting) arayüz referans görsel ister.

Şablonlar arayüzde hemen görünür, yeniden başlatma gerekmez. Video modülü yalnızca en az bir video şablonu varsa ve GPU belleği yeterliyse etkinleşir.
