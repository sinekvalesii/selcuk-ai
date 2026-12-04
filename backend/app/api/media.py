"""Görsel/video üretim işleri, galeri ve medya sunumu."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import Job, get_session
from ..core.security import safe_child
from ..providers import registry
from ..providers.comfyui import list_templates
from ..services import jobs
from .sse import sse_response

router = APIRouter(prefix="/api", tags=["media"])


class GenerateBody(BaseModel):
    kind: Literal["image", "video"] = "image"
    prompt: str = Field(min_length=1, max_length=4000)
    negative: str = ""
    width: int = Field(1024, ge=256, le=2048)
    height: int = Field(1024, ge=256, le=2048)
    steps: int = Field(25, ge=1, le=150)
    cfg: float = Field(6.0, ge=0, le=30)
    seed: int | None = None
    batch: int = Field(1, ge=1, le=4)
    checkpoint: str | None = None
    template: str | None = None
    image_file_id: str | None = None
    denoise: float = Field(0.6, ge=0.05, le=1.0)
    frames: int = Field(81, ge=8, le=257)
    fps: int = Field(24, ge=4, le=60)


@router.get("/media/templates")
async def templates():
    return {"image": list_templates("image"), "video": list_templates("video")}


@router.post("/media/generate")
async def generate(body: GenerateBody, session: AsyncSession = Depends(get_session)):
    pid = "comfyui-image" if body.kind == "image" else "comfyui-video"
    provider = registry.get(pid)
    if not await registry.is_enabled(session, pid):
        raise HTTPException(409, "Bu modül kapalı (Ayarlar → Modüller).")
    health = await provider.health()
    if not health.available:
        raise HTTPException(503, f"Üretim yapılamıyor: {health.detail}")
    job = await jobs.submit(body.kind, body.model_dump(exclude_none=True, exclude={"kind"}))
    return jobs.job_dict(job)


@router.get("/jobs")
async def list_jobs(kind: str | None = None, status: str | None = None, session: AsyncSession = Depends(get_session)):
    stmt = select(Job).order_by(Job.created_at.desc()).limit(200)
    if kind:
        stmt = stmt.where(Job.kind == kind)
    if status:
        stmt = stmt.where(Job.status == status)
    return [jobs.job_dict(j) for j in (await session.execute(stmt)).scalars()]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, session: AsyncSession = Depends(get_session)):
    job = await session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Görev bulunamadı.")
    return jobs.job_dict(job)


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, session: AsyncSession = Depends(get_session)):
    job = await session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Görev bulunamadı.")
    first = jobs.job_dict(job)

    async def gen():
        yield first
        if first["status"] in ("done", "failed", "cancelled"):
            return
        q = jobs.subscribe(job_id)
        try:
            while True:
                snap = await q.get()
                yield snap
                if snap["status"] in ("done", "failed", "cancelled"):
                    return
        finally:
            jobs.unsubscribe(job_id, q)
    return sse_response(gen())


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    if not await jobs.cancel(job_id):
        raise HTTPException(409, "Görev çalışmıyor.")
    return {"cancelled": job_id}


@router.get("/media/file/{name}")
async def media_file(name: str):
    path = safe_child(settings.media_dir, name)
    if not path.exists():
        raise HTTPException(404, "Dosya bulunamadı.")
    return FileResponse(path)
