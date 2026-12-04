"""Güvenlik: kimlik doğrulama, rate limiting, SSRF koruması, güvenli dosya yolu."""
import asyncio
import hashlib
import hmac
import ipaddress
import secrets
import socket
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import settings


COOKIE_NAME = "selcuk_session"
PUBLIC_PATHS = {"/api/health", "/api/auth/login", "/api/auth/logout", "/api/auth/status"}


def session_value() -> str:
    """Çerezde parolanın kendisi değil, HMAC'i tutulur."""
    return hmac.new(settings.api_token.encode(), b"selcuk-ai-session-v1", hashlib.sha256).hexdigest()


def is_authenticated(request: Request) -> bool:
    if not settings.api_token:
        return not settings.require_auth
    bearer = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if bearer and secrets.compare_digest(bearer, settings.api_token):
        return True
    cookie = request.cookies.get(COOKIE_NAME, "")
    return bool(cookie) and secrets.compare_digest(cookie, session_value())


def client_ip(request: Request) -> str:
    # Caddy arkasında gerçek IP X-Forwarded-For'un ilk elemanıdır (Caddy güvenilir tek proxy).
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


HEAVY_PREFIXES = ("/api/research", "/api/media/generate", "/api/models/pull", "/api/files", "/api/speech")


def is_heavy(request: Request) -> bool:
    if request.method != "POST":
        return False
    path = request.url.path
    return path.startswith(HEAVY_PREFIXES) or (path.startswith("/api/chats/") and path.endswith("/messages"))


class AuthAndRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.hits: dict[str, deque] = defaultdict(deque)

    def _limited(self, key: str, limit: int) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or not path.startswith("/api"):
            return await call_next(request)

        if path not in PUBLIC_PATHS and not is_authenticated(request):
            return JSONResponse({"detail": "Giriş gerekli."}, status_code=401)

        ip = client_ip(request)
        if self._limited(ip, settings.rate_limit_per_minute) or (
                is_heavy(request) and self._limited(f"heavy:{ip}", settings.rate_limit_heavy_per_minute)):
            return JSONResponse({"detail": "Çok fazla istek. Bir dakika sonra tekrar deneyin."}, status_code=429,
                                headers={"Retry-After": "60"})
        return await call_next(request)


class UnsafeURLError(ValueError):
    pass


def _is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
        or addr.is_reserved or addr.is_unspecified
    )


async def assert_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeURLError("Yalnızca http/https adreslerine izin verilir.")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parsed.hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURLError(f"Alan adı çözümlenemedi: {parsed.hostname}") from e
    for info in infos:
        if not _is_public_ip(info[4][0]):
            raise UnsafeURLError("İç ağ / özel IP adreslerine erişim engellendi (SSRF koruması).")


async def safe_fetch(url: str, client: httpx.AsyncClient, max_redirects: int = 4) -> httpx.Response:
    """Her yönlendirmede hedefi yeniden doğrulayan, boyut sınırlı GET."""
    current = url
    for _ in range(max_redirects + 1):
        await assert_public_url(current)
        async with client.stream("GET", current, follow_redirects=False) as resp:
            if resp.is_redirect and resp.headers.get("location"):
                current = urljoin(current, resp.headers["location"])
                continue
            body = bytearray()
            async for chunk in resp.aiter_bytes():
                body.extend(chunk)
                if len(body) > settings.fetch_max_bytes:
                    break
            return httpx.Response(resp.status_code, headers=resp.headers, content=bytes(body), request=resp.request)
    raise UnsafeURLError("Çok fazla yönlendirme.")


def safe_child(base: Path, relative: str) -> Path:
    """Path traversal koruması."""
    target = (base / relative).resolve()
    if not str(target).startswith(str(base.resolve())):
        raise HTTPException(400, "Geçersiz dosya yolu.")
    return target
