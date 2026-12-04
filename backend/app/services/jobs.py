"""Asenkron görev yöneticisi — görsel/video üretim işleri (ComfyUI)."""
from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import select

from ..core.config import settings
from ..core.db import FileRecord, Job, SessionLocal
from ..providers.comfyui import ComfyError, builtin_txt2img, comfy, fill_template, load_template, new_seed

_tasks: dict[str, asyncio.Task] = {}
_prompt_ids: dict[str, str] = {}
_listeners: dict[str, list[asyncio.Queue]] = {}


async def _update(job_id: str, **fields) -> None:
    async with SessionLocal() as s:
        job = await s.get(Job, job_id)
        if not job:
            return
        for k, v in fields.items():
            setattr(job, k, v)
        await s.commit()
        snapshot = job_dict(job)
    for q in _listeners.get(job_id, []):
        q.put_nowait(snapshot)


def job_dict(job: Job) -> dict:
    return {"id": job.id, "kind": job.kind, "status": job.status, "progress": job.progress, "params": job.params,
            "result": job.result, "error": job.error, "created_at": job.created_at.isoformat() if job.created_at else None}


async def _build_workflow(kind: str, p: dict) -> dict:
    init_name = None
    if p.get("image_file_id"):
        async with SessionLocal() as s:
            f = await s.get(FileRecord, p["image_file_id"])
        if not f or f.kind != "image":
            raise ComfyError("Referans görsel bulunamadı.")
        init_name = await comfy.upload_image(Path(f.path))
    values = {"prompt": p["prompt"], "negative": p.get("negative", ""), "seed": p["seed"], "width": p["width"],
              "height": p["height"], "steps": p["steps"], "cfg": p["cfg"], "frames": p.get("frames", 81),
              "fps": p.get("fps", 24), "denoise": p.get("denoise", 0.6)}
    if init_name:
        values["image"] = init_name
    if p.get("template"):
        return fill_template(load_template(kind, p["template"]), values)
    if kind != "image":
        raise ComfyError("Video üretimi için bir iş akışı şablonu seçilmelidir.")
    ckpts = await comfy.checkpoints()
    ckpt = p.get("checkpoint") or (ckpts[0] if ckpts else None)
    if not ckpt or ckpt not in ckpts:
        raise ComfyError("Kullanılabilir checkpoint yok. ComfyUI models/checkpoints klasörüne model ekleyin.")
    return builtin_txt2img(ckpt, p["prompt"], p.get("negative", ""), p["width"], p["height"], p["steps"], p["cfg"],
                           p["seed"], p.get("batch", 1), init_name, p.get("denoise", 0.6))


async def _run(job_id: str, kind: str, params: dict) -> None:
    try:
        await _update(job_id, status="running", progress=0)
        wf = await _build_workflow(kind, params)

        async def on_progress(pct: int, _text: str) -> None:
            await _update(job_id, progress=pct)

        async def on_pid(pid: str) -> None:
            _prompt_ids[job_id] = pid

        files = await comfy.run(wf, on_progress, on_pid, settings.media_dir)
        await _update(job_id, status="done", progress=100, result={"files": files})
    except asyncio.CancelledError:
        await comfy.interrupt(_prompt_ids.get(job_id))
        await _update(job_id, status="cancelled", error="Kullanıcı iptal etti.")
    except Exception as e:  # hata gizlenmez, göreve yazılır
        await _update(job_id, status="failed", error=f"{e.__class__.__name__}: {e}")
    finally:
        _tasks.pop(job_id, None)
        _prompt_ids.pop(job_id, None)


async def submit(kind: str, params: dict) -> Job:
    params = {"width": 1024, "height": 1024, "steps": 25, "cfg": 6.0, "negative": "", **params}
    if not params.get("seed"):
        params["seed"] = new_seed()
    async with SessionLocal() as s:
        job = Job(kind=kind, params=params)
        s.add(job)
        await s.commit()
    _tasks[job.id] = asyncio.create_task(_run(job.id, kind, params))
    return job


async def cancel(job_id: str) -> bool:
    task = _tasks.get(job_id)
    if task:
        task.cancel()
        return True
    return False


def subscribe(job_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _listeners.setdefault(job_id, []).append(q)
    return q


def unsubscribe(job_id: str, q: asyncio.Queue) -> None:
    lst = _listeners.get(job_id, [])
    if q in lst:
        lst.remove(q)
    if not lst:
        _listeners.pop(job_id, None)


async def mark_orphans() -> None:
    """Sunucu yeniden başladığında yarım kalan işleri başarısız say (sahte 'devam ediyor' gösterilmez)."""
    async with SessionLocal() as s:
        rows = (await s.execute(select(Job).where(Job.status.in_(["queued", "running"])))).scalars().all()
        for j in rows:
            j.status, j.error = "failed", "Sunucu yeniden başlatıldığı için iş yarıda kaldı."
        await s.commit()
