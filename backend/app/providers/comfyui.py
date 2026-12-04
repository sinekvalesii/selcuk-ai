"""ComfyUI entegrasyonu — görsel ve video üretimi gerçek ComfyUI sunucusu üzerinden yapılır.

Yerleşik iş akışı: checkpoint tabanlı text-to-image / image-to-image (SD 1.5 / SDXL / SD3.5 checkpoint'leri).
Diğer modeller (Qwen-Image, FLUX.2 klein, Wan 2.2 vb.) için ComfyUI'den "Export (API)" ile alınmış
iş akışları storage/workflows/{image,video}/ klasörüne yer tutucularla konur (bkz. docs/WORKFLOWS.md).
"""
from __future__ import annotations

import copy
import json
import random
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import websockets

from ..core.config import settings
from .base import FREE_LOCAL, NEEDS_HARDWARE, Health, Provider

ProgressCb = Callable[[int, str], Awaitable[None]]

PLACEHOLDERS = ("prompt", "negative", "seed", "width", "height", "steps", "cfg", "frames", "fps", "image", "denoise")


class ComfyError(RuntimeError):
    pass


def fill_template(workflow: dict, values: dict) -> dict:
    """"{{x}}" tam eşleşmesinde tipli değer, metin içinde geçerse string olarak değiştirir."""
    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            for key in PLACEHOLDERS:
                tag = "{{" + key + "}}"
                if node == tag and key in values:
                    return values[key]
                if tag in node and key in values:
                    node = node.replace(tag, str(values[key]))
            return node
        return node
    return walk(copy.deepcopy(workflow))


def builtin_txt2img(ckpt: str, prompt: str, negative: str, width: int, height: int, steps: int,
                    cfg: float, seed: int, batch: int, init_image: str | None = None, denoise: float = 1.0) -> dict:
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": batch}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": steps, "cfg": cfg, "sampler_name": "euler", "scheduler": "normal",
            "denoise": 1.0, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "selcuk", "images": ["8", 0]}},
    }
    if init_image:
        wf["10"] = {"class_type": "LoadImage", "inputs": {"image": init_image}}
        wf["11"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["10", 0], "vae": ["4", 2]}}
        wf["3"]["inputs"]["latent_image"] = ["11", 0]
        wf["3"]["inputs"]["denoise"] = denoise
        del wf["5"]
    return wf


class ComfyClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.comfyui_url).rstrip("/")

    def _http(self, timeout: float = 15) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def system_stats(self) -> dict:
        async with self._http(4) as c:
            r = await c.get("/system_stats")
            r.raise_for_status()
            return r.json()

    async def checkpoints(self) -> list[str]:
        async with self._http() as c:
            r = await c.get("/object_info/CheckpointLoaderSimple")
            r.raise_for_status()
        try:
            return list(r.json()["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0])
        except (KeyError, IndexError, TypeError):
            return []

    async def vram_gb(self) -> float:
        try:
            devices = (await self.system_stats()).get("devices", [])
        except httpx.HTTPError:
            return 0.0
        return max((d.get("vram_total", 0) for d in devices), default=0) / 1024**3

    async def upload_image(self, path: Path) -> str:
        async with self._http(60) as c:
            with path.open("rb") as f:
                r = await c.post("/upload/image", files={"image": (path.name, f, "application/octet-stream")},
                                 data={"overwrite": "true"})
            r.raise_for_status()
        return r.json()["name"]

    async def interrupt(self, prompt_id: str | None) -> None:
        async with self._http() as c:
            if prompt_id:
                await c.post("/queue", json={"delete": [prompt_id]})
            await c.post("/interrupt")

    async def run(self, workflow: dict, on_progress: ProgressCb, on_prompt_id: Callable[[str], Awaitable[None]],
                  out_dir: Path) -> list[dict]:
        client_id = uuid.uuid4().hex
        ws_url = self.base_url.replace("http", "ws", 1) + f"/ws?clientId={client_id}"
        async with websockets.connect(ws_url, max_size=None, open_timeout=10) as ws:
            async with self._http() as c:
                r = await c.post("/prompt", json={"prompt": workflow, "client_id": client_id})
            if r.status_code != 200:
                raise ComfyError(f"ComfyUI iş akışını reddetti: {r.text[:500]}")
            prompt_id = r.json()["prompt_id"]
            await on_prompt_id(prompt_id)
            await on_progress(0, "Kuyrukta")
            async for raw in ws:
                if isinstance(raw, bytes):
                    continue  # önizleme kareleri
                msg = json.loads(raw)
                data = msg.get("data", {})
                if data.get("prompt_id") not in (None, prompt_id):
                    continue
                t = msg.get("type")
                if t == "progress" and data.get("max"):
                    await on_progress(int(100 * data["value"] / data["max"]), "Üretiliyor")
                elif t == "execution_error":
                    raise ComfyError(data.get("exception_message", "ComfyUI yürütme hatası"))
                elif t == "execution_interrupted":
                    raise ComfyError("İşlem iptal edildi.")
                elif t == "executing" and data.get("node") is None and data.get("prompt_id") == prompt_id:
                    break
        return await self._collect(prompt_id, out_dir)

    async def _collect(self, prompt_id: str, out_dir: Path) -> list[dict]:
        async with self._http(120) as c:
            hist = (await c.get(f"/history/{prompt_id}")).json().get(prompt_id, {})
            files = []
            for node_out in hist.get("outputs", {}).values():
                for key in ("images", "gifs", "videos", "video"):
                    for item in node_out.get(key, []) or []:
                        if not isinstance(item, dict) or item.get("type") == "temp":
                            continue
                        r = await c.get("/view", params={"filename": item["filename"],
                                                          "subfolder": item.get("subfolder", ""),
                                                          "type": item.get("type", "output")})
                        r.raise_for_status()
                        name = f"{uuid.uuid4().hex[:10]}_{Path(item['filename']).name}"
                        (out_dir / name).write_bytes(r.content)
                        files.append({"file": name, "kind": "video" if Path(name).suffix.lower() in
                                      (".mp4", ".webm", ".gif", ".webp", ".mov") and key != "images" else "image"})
        if not files:
            raise ComfyError("İş akışı tamamlandı ancak çıktı dosyası üretmedi.")
        return files


def list_templates(kind: str) -> list[dict]:
    folder = settings.workflows_dir / kind
    if not folder.exists():
        return []
    out = []
    for f in sorted(folder.glob("*.json")):
        if f.name.endswith(".meta.json"):
            continue
        meta_file = f.with_suffix(".meta.json")
        meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
        out.append({"id": f.stem, "name": meta.get("name", f.stem), "description": meta.get("description", ""),
                    "min_vram_gb": meta.get("min_vram_gb", 0), "needs_image": meta.get("needs_image", False)})
    return out


def load_template(kind: str, template_id: str) -> dict:
    path = (settings.workflows_dir / kind / f"{template_id}.json").resolve()
    if not str(path).startswith(str((settings.workflows_dir / kind).resolve())) or not path.exists():
        raise ComfyError("İş akışı şablonu bulunamadı.")
    return json.loads(path.read_text())


def new_seed() -> int:
    return random.randint(0, 2**32 - 1)


comfy = ComfyClient()


class ComfyImageProvider(Provider):
    id = "comfyui-image"
    kind = "image"
    name = "ComfyUI · Görsel üretimi"
    cost_label = FREE_LOCAL
    setup_hint = ("ComfyUI'yi kurun (github.com/comfyanonymous/ComfyUI), models/checkpoints klasörüne bir "
                  "checkpoint koyun veya storage/workflows/image/ içine API iş akışı ekleyin.")

    def __init__(self, client: ComfyClient) -> None:
        self.client = client

    async def health(self) -> Health:
        try:
            ckpts = await self.client.checkpoints()
            vram = await self.client.vram_gb()
        except httpx.HTTPError:
            return Health(False, f"ComfyUI'ye ulaşılamadı ({self.client.base_url}).")
        templates = list_templates("image")
        labels = [] if vram >= 6 else [NEEDS_HARDWARE]
        if not ckpts and not templates:
            return Health(False, "ComfyUI çalışıyor ama checkpoint veya iş akışı şablonu yok.", labels)
        return Health(True, f"{len(ckpts)} checkpoint · {len(templates)} şablon · VRAM {vram:.1f} GB", labels,
                      {"checkpoints": ckpts, "templates": templates, "vram_gb": round(vram, 1)})


class ComfyVideoProvider(Provider):
    id = "comfyui-video"
    kind = "video"
    name = "ComfyUI · Video üretimi"
    cost_label = FREE_LOCAL
    setup_hint = ("ComfyUI şablon tarayıcısından Wan 2.2 5B (Apache-2.0) iş akışını açın, modelleri indirin, "
                  "Export (API) ile storage/workflows/video/ klasörüne kaydedin. Min. ~8 GB VRAM (offload ile).")

    def __init__(self, client: ComfyClient) -> None:
        self.client = client

    async def health(self) -> Health:
        try:
            vram = await self.client.vram_gb()
        except httpx.HTTPError:
            return Health(False, f"ComfyUI'ye ulaşılamadı ({self.client.base_url}).")
        templates = list_templates("video")
        if not templates:
            return Health(False, "Video iş akışı şablonu yok (storage/workflows/video/).")
        if vram < 8:
            return Health(False, f"Video üretimi için GPU belleği yetersiz (tespit: {vram:.1f} GB, min ~8 GB).",
                          [NEEDS_HARDWARE], {"templates": templates, "vram_gb": round(vram, 1)})
        return Health(True, f"{len(templates)} video şablonu · VRAM {vram:.1f} GB", [NEEDS_HARDWARE],
                      {"templates": templates, "vram_gb": round(vram, 1)})
