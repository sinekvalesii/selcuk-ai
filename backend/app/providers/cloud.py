"""Ücretsiz kota sınırlı bulut LLM sağlayıcıları (opsiyonel, varsayılan KAPALI).

Amaç: yerel donanımın çalıştıramadığı büyük modellere (gpt-oss-120b, Nemotron 3 Ultra, Gemma 4 31B …)
ücretsiz kotayla erişmek. Kurallar (ücretsizlik politikası):
- Varsayılan kapalı; kullanıcı anahtarını girip açıkça etkinleştirmeden hiçbir istek gönderilmez.
- OpenRouter'da yalnızca ":free" sonekli modeller listelenir ve çağrılabilir (ücretli modele istek kodla engellenir).
- 429 / kota dolumu algılanır, kullanıcı bilgilendirilir, yerel modele geçilir. Ücretli servise geçiş yapılmaz.
- Bu servislere giden veriler üçüncü tarafa gider ve kendi içerik politikaları uygulanır; arayüz bunu açıkça yazar.
"""
from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from .base import FREE_QUOTA, Health, Provider
from .ollama import LLMError, ThinkTagSplitter, strip_think


class QuotaExceeded(LLMError):
    def __init__(self, provider: str, retry_after: str | None = None) -> None:
        self.provider, self.retry_after = provider, retry_after
        wait = f" (yaklaşık {retry_after} sn sonra yenilenir)" if retry_after else ""
        super().__init__(f"{provider} ücretsiz kotası doldu{wait}.")


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    base_url: str
    key_url: str
    limits: str
    privacy: str
    free_only_suffix: str | None = None


PRESETS: dict[str, Preset] = {
    "groq": Preset("groq", "Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys",
                   "Model başına dakikada 30, günde 1.000 istek; günde 200 bin token (gpt-oss-120b, qwen3.8-27b).",
                   "İstekler Groq sunucularına gider. Ücretli plana geçmediğin sürece ücret alınmaz."),
    "openrouter": Preset("openrouter", "OpenRouter (yalnızca :free modeller)", "https://openrouter.ai/api/v1",
                         "https://openrouter.ai/keys",
                         "Dakikada 20; günde 50 istek (hesaba bir kez 10$ kredi yüklendiyse günde 1.000).",
                         "İstekler OpenRouter ve modelin sağlayıcısına gider; bazı ücretsiz sağlayıcılar verileri "
                         "eğitimde kullanabilir (OpenRouter gizlilik ayarlarından kısıtlanabilir).",
                         free_only_suffix=":free"),
    "gemini": Preset("gemini", "Google Gemini (ücretsiz katman)", "https://generativelanguage.googleapis.com/v1beta/openai",
                     "https://aistudio.google.com/apikey",
                     "Model başına dakikalık/günlük sınırlar AI Studio'da gösterilir.",
                     "Ücretsiz katmanda gönderilen içerik Google ürünlerini geliştirmek için kullanılabilir. "
                     "Ücret riski olmaması için FATURALANDIRMASI KAPALI bir projeden anahtar kullan."),
}


class CloudLLMProvider(Provider):
    kind = "llm"
    cost_label = FREE_QUOTA
    default_enabled = False

    def __init__(self, preset: Preset, key_getter) -> None:
        self.preset = preset
        self.id = f"cloud-{preset.id}"
        self.name = f"{preset.name} — ücretsiz bulut modeli"
        self.setup_hint = f"Ücretsiz anahtar al: {preset.key_url} · Ayarlar → Ücretsiz bulut modelleri"
        self._key_getter = key_getter
        self._models_cache: tuple[float, list[dict]] | None = None
        self.quota_until: float = 0.0

    async def key(self) -> str:
        return await self._key_getter(self.preset.id)

    def _client(self, key: str, timeout: float | None = 20) -> httpx.AsyncClient:
        headers = {"Authorization": f"Bearer {key}"}
        if self.preset.id == "openrouter":
            headers.update({"HTTP-Referer": "https://github.com/sinekvalesii/selcuk-ai", "X-Title": "Selcuk AI"})
        return httpx.AsyncClient(base_url=self.preset.base_url, headers=headers, timeout=timeout)

    def allowed(self, model_id: str) -> bool:
        suffix = self.preset.free_only_suffix
        return suffix is None or model_id.endswith(suffix)

    async def list_models(self) -> list[dict]:
        key = await self.key()
        if not key:
            return []
        if self._models_cache and time.time() - self._models_cache[0] < 600:
            return self._models_cache[1]
        async with self._client(key) as c:
            r = await c.get("/models")
            r.raise_for_status()
        items = r.json().get("data", [])
        models = []
        for m in items:
            mid = m.get("id", "").removeprefix("models/")
            if not mid or not self.allowed(mid):
                continue
            if self.preset.id == "gemini" and ("embedding" in mid or "image" in mid or "tts" in mid):
                continue
            models.append({"name": f"cloud:{self.preset.id}:{mid}", "id": mid, "provider": self.preset.id,
                           "location": "cloud", "context": m.get("context_length") or m.get("context_window")})
        self._models_cache = (time.time(), models)
        return models

    async def health(self) -> Health:
        if not await self.key():
            return Health(False, "API anahtarı girilmemiş.")
        if self.quota_until > time.time():
            return Health(False, f"Kota doldu; yaklaşık {int(self.quota_until - time.time())} sn sonra yenilenir.")
        try:
            models = await self.list_models()
        except httpx.HTTPStatusError as e:
            return Health(False, f"Anahtar reddedildi veya servis hatası (HTTP {e.response.status_code}).")
        except httpx.HTTPError:
            return Health(False, "Servise ulaşılamadı.")
        extra = {"models": len(models), "limits": self.preset.limits, "privacy": self.preset.privacy}
        if self.preset.id == "openrouter":
            try:
                async with self._client(await self.key()) as c:
                    k = (await c.get("/key")).json().get("data", {})
                fr = k.get("free_model_daily_requests") or {}
                if fr:
                    extra["daily_remaining"] = fr.get("remaining")
                    extra["daily_limit"] = fr.get("limit")
            except (httpx.HTTPError, ValueError):
                pass
        return Health(bool(models), f"{len(models)} ücretsiz model", extra=extra)

    def _check_status(self, r: httpx.Response, body: str = "") -> None:
        if r.status_code == 429 or (r.status_code == 402):
            ra = r.headers.get("retry-after")
            try:
                self.quota_until = time.time() + float(ra) if ra else time.time() + 60
            except ValueError:
                self.quota_until = time.time() + 60
            raise QuotaExceeded(self.preset.name, ra)
        if r.status_code >= 400:
            raise LLMError(f"{self.preset.name} hata {r.status_code}: {body[:300]}")

    @staticmethod
    def _convert(messages: list[dict]) -> list[dict]:
        """Ollama mesaj biçimini (images: [base64]) OpenAI biçimine çevirir."""
        out = []
        for m in messages:
            if m.get("images"):
                parts = [{"type": "text", "text": m["content"]}]
                parts += [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b}"}} for b in m["images"]]
                out.append({"role": m["role"], "content": parts})
            else:
                out.append({"role": m["role"], "content": m["content"]})
        return out

    def _body(self, model_id: str, messages: list[dict], stream: bool, temperature: float | None,
              think: bool | None) -> dict:
        if not self.allowed(model_id):
            raise LLMError("Bu model ücretsiz değil; ücretli modele istek gönderilmedi.")
        body: dict = {"model": model_id, "messages": self._convert(messages), "stream": stream}
        if temperature is not None:
            body["temperature"] = temperature
        if think is not None and self.preset.id in ("groq", "openrouter", "gemini"):
            if self.preset.id == "openrouter":
                body["reasoning"] = {"exclude": False} if think else {"effort": "low", "exclude": True}
            elif think is False and self.preset.id == "gemini":
                body["reasoning_effort"] = "low"
        return body

    async def chat_stream(self, model_id: str, messages: list[dict], temperature: float | None = None,
                          think: bool | None = None) -> AsyncIterator[dict]:
        key = await self.key()
        if not key:
            raise LLMError(f"{self.preset.name} anahtarı yok.")
        body = self._body(model_id, messages, True, temperature, think)
        splitter = ThinkTagSplitter()
        try:
            async with self._client(key, None) as c, c.stream("POST", "/chat/completions", json=body) as r:
                if r.status_code != 200:
                    self._check_status(r, (await r.aread()).decode(errors="ignore"))
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if chunk.get("error"):
                        err = chunk["error"]
                        if str(err.get("code")) in ("429", "402"):
                            raise QuotaExceeded(self.preset.name)
                        raise LLMError(f"{self.preset.name}: {err.get('message', err)}")
                    for ch in chunk.get("choices", []):
                        d = ch.get("delta") or {}
                        reasoning = d.get("reasoning") or d.get("reasoning_content")
                        if reasoning:
                            yield {"kind": "thinking", "text": reasoning}
                        if d.get("content"):
                            for ev in splitter.feed(d["content"]):
                                yield ev
                for ev in splitter.flush():
                    yield ev
        except httpx.HTTPError as e:
            raise LLMError(f"{self.preset.name} bağlantı hatası: {e.__class__.__name__}") from e

    async def complete(self, model_id: str, messages: list[dict], fmt: str | None = None) -> str:
        key = await self.key()
        body = self._body(model_id, messages, False, 0.2, False)
        if fmt == "json":
            body["response_format"] = {"type": "json_object"}
        try:
            async with self._client(key, 120) as c:
                r = await c.post("/chat/completions", json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"{self.preset.name} bağlantı hatası: {e.__class__.__name__}") from e
        self._check_status(r, r.text)
        msg = (r.json().get("choices") or [{}])[0].get("message") or {}
        return strip_think(msg.get("content") or "")
