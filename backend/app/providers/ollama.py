"""Ollama LLM sağlayıcısı — yerel modeller, streaming sohbet, model indirme/silme."""
import json
import re
from collections.abc import AsyncIterator

import httpx

from ..core.config import settings
from .base import FREE_LOCAL, Health, Provider


class LLMError(RuntimeError):
    pass


THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.S)


def strip_think(text: str) -> str:
    return THINK_RE.sub("", text).strip()


class ThinkTagSplitter:
    """Akış halinde gelen metinde <think>…</think> bölümlerini ayırır (etiketler parça sınırında bölünebilir)."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buf = ""
        self.inside = False

    def feed(self, text: str) -> list[dict]:
        self.buf += text
        out = []
        while True:
            tag = self.CLOSE if self.inside else self.OPEN
            idx = self.buf.find(tag)
            if idx >= 0:
                if idx:
                    out.append({"kind": "thinking" if self.inside else "content", "text": self.buf[:idx]})
                self.buf = self.buf[idx + len(tag):]
                self.inside = not self.inside
                continue
            # etiketin başlangıcı olabilecek son karakterleri beklet
            keep = max((k for k in range(1, len(tag)) if self.buf.endswith(tag[:k])), default=0)
            emit = self.buf[: len(self.buf) - keep]
            if emit:
                out.append({"kind": "thinking" if self.inside else "content", "text": emit})
            self.buf = self.buf[len(self.buf) - keep:]
            return out

    def flush(self) -> list[dict]:
        out = [{"kind": "thinking" if self.inside else "content", "text": self.buf}] if self.buf else []
        self.buf = ""
        return out


class OllamaProvider(Provider):
    id = "ollama"
    kind = "llm"
    name = "Ollama (yerel LLM)"
    cost_label = FREE_LOCAL
    setup_hint = "https://ollama.com adresinden Ollama'yı kurun, ardından Model Kütüphanesi'nden bir model indirin."

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self._caps: dict[str, list[str]] = {}

    def _client(self, timeout: float | None = 10) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def health(self) -> Health:
        try:
            async with self._client(4) as c:
                v = (await c.get("/api/version")).json().get("version", "?")
                models = await self.list_models()
        except httpx.HTTPError:
            return Health(False, f"Ollama'ya ulaşılamadı ({self.base_url}).")
        if not models:
            return Health(False, f"Ollama {v} çalışıyor ama kurulu model yok.", extra={"version": v})
        return Health(True, f"Ollama {v} · {len(models)} model kurulu", extra={"version": v, "models": len(models)})

    async def list_models(self) -> list[dict]:
        async with self._client() as c:
            r = await c.get("/api/tags")
            r.raise_for_status()
        out = []
        for m in r.json().get("models", []):
            d = m.get("details", {}) or {}
            out.append({
                "name": m["name"], "size_bytes": m.get("size", 0), "family": d.get("family", ""),
                "parameter_size": d.get("parameter_size", ""), "quantization": d.get("quantization_level", ""),
                "modified_at": m.get("modified_at"), "location": "local",
            })
        return out

    async def running(self) -> list[dict]:
        async with self._client() as c:
            r = await c.get("/api/ps")
            r.raise_for_status()
        return [{"name": m["name"], "size": m.get("size", 0), "size_vram": m.get("size_vram", 0)}
                for m in r.json().get("models", [])]

    async def show(self, model: str) -> dict:
        async with self._client() as c:
            r = await c.post("/api/show", json={"model": model})
            r.raise_for_status()
        data = r.json()
        return {"capabilities": data.get("capabilities", []), "details": data.get("details", {}),
                "license": (data.get("license") or "")[:2000]}

    async def resolve_model(self, preferred: str | None = None) -> str:
        models = [m["name"] for m in await self.list_models()]
        if not models:
            raise LLMError("Kurulu yerel model yok. Model Kütüphanesi'nden bir model indirin.")
        for cand in (preferred, settings.default_model):
            if cand and cand in models:
                return cand
        return models[0]

    async def capabilities(self, model: str) -> list[str]:
        if model not in self._caps:
            try:
                self._caps[model] = (await self.show(model))["capabilities"]
            except httpx.HTTPError:
                return []
        return self._caps[model]

    async def _payload(self, model: str, messages: list[dict], stream: bool, options: dict | None,
                       think: bool | None) -> dict:
        payload = {"model": model, "messages": messages, "stream": stream,
                   "options": {"num_ctx": settings.num_ctx, **(options or {})}}
        # think yalnızca modeli destekliyorsa gönderilir (desteklemeyen modelde hata riskini önler).
        if think is not None and "thinking" in await self.capabilities(model):
            payload["think"] = think
        return payload

    async def chat_stream(self, model: str, messages: list[dict], options: dict | None = None,
                          think: bool | None = None) -> AsyncIterator[dict]:
        """{"kind": "thinking"|"content", "text": ...} olayları üretir.

        Ollama düşünmeyi message.thinking alanında ayrı gönderir; eski/GGUF modellerin içeriğe gömdüğü
        <think>...</think> blokları da ayrıştırılır.
        """
        payload = await self._payload(model, messages, True, options, think)
        splitter = ThinkTagSplitter()
        try:
            async with self._client(None) as c, c.stream("POST", "/api/chat", json=payload) as r:
                if r.status_code != 200:
                    body = (await r.aread()).decode(errors="ignore")
                    raise LLMError(f"Ollama hata {r.status_code}: {body[:300]}")
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise LLMError(data["error"])
                    msg = data.get("message") or {}
                    if msg.get("thinking"):
                        yield {"kind": "thinking", "text": msg["thinking"]}
                    if msg.get("content"):
                        for ev in splitter.feed(msg["content"]):
                            yield ev
                    if data.get("done"):
                        break
                for ev in splitter.flush():
                    yield ev
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama bağlantı hatası: {e.__class__.__name__}") from e

    async def complete(self, model: str, messages: list[dict], fmt: str | None = None) -> str:
        """Kısa yardımcı çağrılar (sorgu planı, başlık): düşünme kapalı, düşük sıcaklık."""
        payload = await self._payload(model, messages, False, {"temperature": 0.2}, think=False)
        if fmt:
            payload["format"] = fmt
        try:
            async with self._client(300) as c:
                r = await c.post("/api/chat", json=payload)
                r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama bağlantı hatası: {e.__class__.__name__}") from e
        return strip_think((r.json().get("message") or {}).get("content", ""))

    async def pull(self, model: str) -> AsyncIterator[dict]:
        async with self._client(None) as c, c.stream("POST", "/api/pull", json={"model": model, "stream": True}) as r:
            async for line in r.aiter_lines():
                if line.strip():
                    yield json.loads(line)

    async def delete(self, model: str) -> None:
        async with self._client() as c:
            r = await c.request("DELETE", "/api/delete", json={"model": model})
            if r.status_code not in (200, 404):
                raise LLMError(f"Silinemedi: {r.text[:200]}")


ollama = OllamaProvider()
