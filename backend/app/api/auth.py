"""Tek kullanıcılı giriş: parola doğrulanır, HttpOnly + Secure + SameSite=Strict çerez verilir."""
import asyncio
import secrets
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ..core.config import settings
from ..core.security import COOKIE_NAME, client_ip, is_authenticated, session_value

router = APIRouter(prefix="/api/auth", tags=["auth"])
_failures: dict[str, deque] = defaultdict(deque)
MAX_FAILS_PER_15_MIN = 5


class LoginBody(BaseModel):
    password: str


@router.get("/status")
async def status(request: Request):
    return {"authenticated": is_authenticated(request), "auth_required": bool(settings.api_token)}


@router.post("/login")
async def login(body: LoginBody, request: Request, response: Response):
    ip, now = client_ip(request), time.monotonic()
    fails = _failures[ip]
    while fails and now - fails[0] > 900:
        fails.popleft()
    if len(fails) >= MAX_FAILS_PER_15_MIN:
        raise HTTPException(429, "Çok fazla hatalı deneme. 15 dakika sonra tekrar deneyin.")
    if not settings.api_token or not secrets.compare_digest(body.password, settings.api_token):
        fails.append(now)
        await asyncio.sleep(1)  # kaba kuvveti yavaşlat
        raise HTTPException(401, "Parola hatalı.")
    fails.clear()
    response.set_cookie(COOKIE_NAME, session_value(), httponly=True, secure=settings.cookie_secure,
                        samesite="strict", max_age=60 * 60 * 24 * 30, path="/")
    return {"authenticated": True}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"authenticated": False}
