"""Güvenlik: kimlik doğrulama, rate limiting, SSRF koruması, güvenli dosya yolu."""
import asyncio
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


class AuthAndRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.hits: dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or not path.startswith("/api") or path == "/api/health":
            return await call_next(request)

        if settings.api_token:
            header = request.headers.get("authorization", "")
            token = header.removeprefix("Bearer ").strip() or request.query_params.get("token", "")
            if not secrets.compare_digest(token, settings.api_token):
                return JSONResponse({"detail": "Yetkisiz. Geçerli API token gerekli."}, status_code=401)

        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        q = self.hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= settings.rate_limit_per_minute:
            return JSONResponse({"detail": "Çok fazla istek. Bir dakika sonra tekrar deneyin."}, status_code=429)
        q.append(now)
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
