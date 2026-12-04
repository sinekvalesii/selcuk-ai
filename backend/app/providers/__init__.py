from ..core.db import SessionLocal, kv_get
from .base import registry
from .cloud import PRESETS, CloudLLMProvider
from .comfyui import ComfyImageProvider, ComfyVideoProvider, comfy
from .files import FileAnalysisProvider
from .ollama import OllamaProvider, ollama
from .searxng import SearxngProvider, searxng
from .speech import PiperTTSProvider, WhisperProvider, piper, whisper

registry.register(ollama)
registry.register(searxng)
registry.register(ComfyImageProvider(comfy))
registry.register(ComfyVideoProvider(comfy))
registry.register(whisper)
registry.register(piper)
registry.register(FileAnalysisProvider())


async def _cloud_key(preset_id: str) -> str:
    async with SessionLocal() as s:
        return await kv_get(s, f"cloud_key:{preset_id}")

for _preset in PRESETS.values():
    registry.register(CloudLLMProvider(_preset, _cloud_key))

__all__ = ["registry", "ollama", "searxng", "comfy", "whisper", "piper"]
