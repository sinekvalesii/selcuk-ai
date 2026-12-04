import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import __version__
from ..core.config import settings
from ..core.db import Job, get_session
from ..providers import ollama, registry
from ..services import hardware

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "version": __version__, "auth_required": bool(settings.api_token)}


@router.get("/providers")
async def providers(session: AsyncSession = Depends(get_session)):
    return await registry.status(session)


class Toggle(BaseModel):
    enabled: bool


@router.post("/providers/{pid}")
async def toggle_provider(pid: str, body: Toggle, session: AsyncSession = Depends(get_session)):
    if not registry.get(pid):
        raise HTTPException(404, "Sağlayıcı bulunamadı.")
    await registry.set_enabled(session, pid, body.enabled)
    return {"id": pid, "enabled": body.enabled}


@router.get("/hardware")
async def get_hardware():
    hw = await asyncio.to_thread(hardware.detect)
    return {"hardware": hw, "recommendations": hardware.recommend(hw)}


def _dir_size(path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


@router.get("/system/stats")
async def stats(session: AsyncSession = Depends(get_session)):
    hw = await asyncio.to_thread(hardware.detect)
    try:
        running, installed = await asyncio.gather(ollama.running(), ollama.list_models())
    except Exception:
        running, installed = [], []
    counts = dict((await session.execute(select(Job.status, func.count()).group_by(Job.status))).all())
    recent_failed = (await session.execute(
        select(Job).where(Job.status == "failed").order_by(Job.created_at.desc()).limit(10))).scalars().all()
    return {
        "hardware": hw, "running_models": running, "installed_models": installed,
        "jobs": {"queued": counts.get("queued", 0), "running": counts.get("running", 0), "done": counts.get("done", 0),
                 "failed": counts.get("failed", 0), "cancelled": counts.get("cancelled", 0)},
        "failed_jobs": [{"id": j.id, "kind": j.kind, "error": j.error, "created_at": j.created_at} for j in recent_failed],
        "storage": {"data_bytes": await asyncio.to_thread(_dir_size, settings.data_dir)},
        "providers": await registry.status(session),
    }
