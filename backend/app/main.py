from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import auth, chats, cloud, files, media, memory, models, research, speech, system
from .core.config import ensure_dirs, settings
from .core.db import init_db
from .core.security import AuthAndRateLimitMiddleware
from .services.jobs import mark_orphans


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.require_auth and len(settings.api_token) < 12:
        raise RuntimeError("Sunucu modunda SELCUK_API_TOKEN zorunludur (en az 12, önerilen 24+ karakter). "
                           "Üretmek için: openssl rand -base64 24")
    ensure_dirs()
    await init_db()
    await mark_orphans()
    yield


app = FastAPI(title="Selçuk AI", version=__version__, lifespan=lifespan,
              description="Kişisel yapay zekâ platformu — selcukyus / M. Selçuk")

app.add_middleware(AuthAndRateLimitMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth, cloud, system, models, chats, research, memory, files, media, speech):
    app.include_router(r.router)
