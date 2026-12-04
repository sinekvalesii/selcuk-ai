import re

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_session, kv_get, kv_set
from ..providers.ollama import LLMError, ollama
from ..services import llm
from .sse import sse_response

router = APIRouter(prefix="/api/models", tags=["models"])
MODEL_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,120}$")


@router.get("")
async def list_models(session: AsyncSession = Depends(get_session)):
    try:
        installed = await ollama.list_models()
        running = {m["name"] for m in await ollama.running()}
    except httpx.HTTPError:
        return {"connected": False, "models": [], "cloud": await llm.cloud_models(),
                "default": await kv_get(session, "default_model")}
    for m in installed:
        m["loaded"] = m["name"] in running
    return {"connected": True, "models": installed, "cloud": await llm.cloud_models(),
            "default": await kv_get(session, "default_model")}


@router.get("/{name:path}/info")
async def info(name: str):
    try:
        return await ollama.show(name)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Model bilgisi alınamadı: {e.__class__.__name__}") from e


class PullBody(BaseModel):
    name: str


@router.post("/pull")
async def pull(body: PullBody):
    if not MODEL_NAME.match(body.name):
        raise HTTPException(400, "Geçersiz model adı.")

    async def gen():
        try:
            async for ev in ollama.pull(body.name):
                if ev.get("error"):
                    yield {"type": "error", "text": ev["error"]}
                    return
                total, done = ev.get("total"), ev.get("completed")
                yield {"type": "progress", "status": ev.get("status", ""),
                       "percent": int(100 * done / total) if total and done else None}
            yield {"type": "done"}
        except httpx.HTTPError as e:
            yield {"type": "error", "text": f"Ollama'ya ulaşılamadı: {e.__class__.__name__}"}
    return sse_response(gen())


@router.delete("/{name:path}")
async def delete(name: str, session: AsyncSession = Depends(get_session)):
    try:
        await ollama.delete(name)
    except (LLMError, httpx.HTTPError) as e:
        raise HTTPException(502, str(e)) from e
    if await kv_get(session, "default_model") == name:
        await kv_set(session, "default_model", "")
    return {"deleted": name}


class DefaultBody(BaseModel):
    name: str


@router.post("/default")
async def set_default(body: DefaultBody, session: AsyncSession = Depends(get_session)):
    names = await llm.local_models() + [m["name"] for m in await llm.cloud_models()]
    if body.name not in names:
        raise HTTPException(404, "Model kurulu değil.")
    await kv_set(session, "default_model", body.name)
    return {"default": body.name}
