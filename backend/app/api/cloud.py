"""Ücretsiz bulut sağlayıcı anahtarları — yalnızca sunucuda saklanır, istemciye asla geri gönderilmez."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import KV, get_session, kv_get, kv_set
from ..providers import registry
from ..providers.cloud import PRESETS

router = APIRouter(prefix="/api/cloud", tags=["cloud"])


@router.get("")
async def list_cloud(session: AsyncSession = Depends(get_session)):
    out = []
    for p in PRESETS.values():
        key = await kv_get(session, f"cloud_key:{p.id}")
        out.append({"id": p.id, "provider_id": f"cloud-{p.id}", "name": p.name, "key_url": p.key_url,
                    "limits": p.limits, "privacy": p.privacy, "has_key": bool(key),
                    "key_hint": f"…{key[-4:]}" if len(key) > 8 else "",
                    "enabled": await registry.is_enabled(session, f"cloud-{p.id}")})
    return out


class KeyBody(BaseModel):
    key: str = Field(min_length=8, max_length=300, pattern=r"^[A-Za-z0-9_\-\.:]+$")


@router.put("/{pid}")
async def set_key(pid: str, body: KeyBody, session: AsyncSession = Depends(get_session)):
    if pid not in PRESETS:
        raise HTTPException(404, "Sağlayıcı bulunamadı.")
    await kv_set(session, f"cloud_key:{pid}", body.key.strip())
    provider = registry.get(f"cloud-{pid}")
    provider._models_cache = None  # yeni anahtarla yeniden listele
    return {"id": pid, "has_key": True}


@router.delete("/{pid}")
async def delete_key(pid: str, session: AsyncSession = Depends(get_session)):
    row = await session.get(KV, f"cloud_key:{pid}")
    if row:
        await session.delete(row)
        await session.commit()
    await registry.set_enabled(session, f"cloud-{pid}", False)
    return {"id": pid, "has_key": False}
