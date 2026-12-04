"""SearXNG meta arama sağlayıcısı (kendi sunucunuzda, API anahtarı yok)."""
import httpx

from ..core.config import settings
from .base import FREE_ONLINE, Health, Provider


class SearchError(RuntimeError):
    pass


class SearxngProvider(Provider):
    id = "searxng"
    kind = "search"
    name = "SearXNG (web araması)"
    cost_label = FREE_ONLINE
    setup_hint = "docker compose up -d searxng — JSON çıktısı docker/searxng/settings.yml içinde açıktır."

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.searxng_url).rstrip("/")

    async def health(self) -> Health:
        try:
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self.base_url}/search", params={"q": "test", "format": "json"})
        except httpx.HTTPError:
            return Health(False, f"SearXNG'ye ulaşılamadı ({self.base_url}).")
        if r.status_code == 403:
            return Health(False, "SearXNG çalışıyor ama JSON formatı kapalı (settings.yml → search.formats).")
        if r.status_code == 429:
            return Health(False, "SearXNG hız sınırına takıldı.")
        return Health(r.status_code == 200, "Hazır" if r.status_code == 200 else f"HTTP {r.status_code}")

    async def search(self, query: str, language: str = "tr", time_range: str | None = None) -> list[dict]:
        params = {"q": query, "format": "json", "language": language, "safesearch": settings.search_safesearch}
        if time_range:
            params["time_range"] = time_range
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.get(f"{self.base_url}/search", params=params)
        except httpx.HTTPError as e:
            raise SearchError(f"SearXNG bağlantı hatası: {e.__class__.__name__}") from e
        if r.status_code != 200:
            raise SearchError(f"SearXNG HTTP {r.status_code}")
        data = r.json()
        results = []
        for item in data.get("results", []):
            if not item.get("url"):
                continue
            results.append({
                "url": item["url"], "title": item.get("title", ""), "snippet": item.get("content", ""),
                "engines": item.get("engines", []), "published": item.get("publishedDate"),
                "score": item.get("score", 0),
            })
        return results


searxng = SearxngProvider()
