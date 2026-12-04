from .base import registry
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

__all__ = ["registry", "ollama", "searxng", "comfy", "whisper", "piper"]
