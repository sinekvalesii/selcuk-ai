"""LLM yönlendirici — yerel (Ollama) ve ücretsiz bulut modellerini tek arayüzde birleştirir.

Model adları: yerel → "gemma4:e4b" · bulut → "cloud:<sağlayıcı>:<model-id>".
Bulut kotası dolarsa kullanıcı bilgilendirilir ve aynı istek yerel modelle tamamlanır (ücretli servise geçilmez).
"""
from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from ..core.config import settings
from ..core.db import SessionLocal, kv_get
from ..providers import registry
from ..providers.cloud import CloudLLMProvider, QuotaExceeded
from ..providers.ollama import LLMError, ollama


def is_cloud(model: str | None) -> bool:
    return bool(model) and model.startswith("cloud:")


def _split(model: str) -> tuple[CloudLLMProvider, str]:
    _, pid, mid = model.split(":", 2)
    provider = registry.get(f"cloud-{pid}")
    if not isinstance(provider, CloudLLMProvider):
        raise LLMError("Bilinmeyen bulut sağlayıcısı.")
    return provider, mid


async def _cloud_enabled(pid: str) -> bool:
    async with SessionLocal() as s:
        return await registry.is_enabled(s, pid)


async def cloud_models() -> list[dict]:
    out = []
    for p in registry.by_kind("llm"):
        if isinstance(p, CloudLLMProvider) and await _cloud_enabled(p.id):
            try:
                out += await p.list_models()
            except httpx.HTTPError:
                continue
    return out


async def local_models() -> list[str]:
    try:
        return [m["name"] for m in await ollama.list_models()]
    except httpx.HTTPError:
        return []


async def resolve(preferred: str | None) -> str:
    """Tercih edilen model kullanılabilirse onu, değilse varsayılanı, o da yoksa ilk yerel modeli seçer."""
    async with SessionLocal() as s:
        default = await kv_get(s, "default_model")
    local = await local_models()
    for cand in (preferred, default, settings.default_model):
        if not cand:
            continue
        if is_cloud(cand):
            provider, mid = _split(cand)
            if await _cloud_enabled(provider.id) and await provider.key():
                return cand
        elif cand in local:
            return cand
    if local:
        return local[0]
    cloud = await cloud_models()
    if cloud:
        return cloud[0]["name"]
    raise LLMError("Kullanılabilir model yok. Model Kütüphanesi'nden yerel model indirin veya ücretsiz bulut anahtarı ekleyin.")


async def local_fallback() -> str | None:
    async with SessionLocal() as s:
        default = await kv_get(s, "default_model")
    local = await local_models()
    if default in local:
        return default
    return local[0] if local else None


async def stream(model: str, messages: list[dict], options: dict | None = None,
                 think: bool | None = None) -> AsyncIterator[dict]:
    """{"kind": thinking|content|notice, "text", ["model"]} olayları. Bulut kotası dolarsa yerel modele geçer."""
    if not is_cloud(model):
        async for ev in ollama.chat_stream(model, messages, options, think=think):
            yield ev
        return
    provider, mid = _split(model)
    if not await _cloud_enabled(provider.id):
        raise LLMError(f"{provider.preset.name} kapalı (Ayarlar → Ücretsiz bulut modelleri).")
    produced = False
    try:
        async for ev in provider.chat_stream(mid, messages, (options or {}).get("temperature"), think):
            produced = produced or ev["kind"] == "content"
            yield ev
    except QuotaExceeded as e:
        fallback = await local_fallback()
        if produced or not fallback:
            raise LLMError(f"{e} {'Yerel model de yok; işlem yapılamadı.' if not fallback else ''}".strip()) from e
        yield {"kind": "notice", "text": f"{e} Yanıt yerel modelle ({fallback}) tamamlanıyor.", "model": fallback}
        async for ev in ollama.chat_stream(fallback, messages, options, think=think):
            yield ev


async def complete(model: str, messages: list[dict], fmt: str | None = None) -> str:
    if not is_cloud(model):
        return await ollama.complete(model, messages, fmt)
    provider, mid = _split(model)
    try:
        return await provider.complete(mid, messages, fmt)
    except QuotaExceeded:
        fallback = await local_fallback()
        if not fallback:
            raise
        return await ollama.complete(fallback, messages, fmt)
