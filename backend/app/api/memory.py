"""Şeffaf kullanıcı hafızası ve projeler — kullanıcı her kaydı görür, düzenler, siler."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import Memory, Project, get_session

router = APIRouter(prefix="/api", tags=["memory"])


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    category: str = "genel"


def mem_dict(m: Memory) -> dict:
    return {"id": m.id, "content": m.content, "category": m.category, "created_at": m.created_at}


@router.get("/memory")
async def list_memory(session: AsyncSession = Depends(get_session)):
    return [mem_dict(m) for m in (await session.execute(select(Memory).order_by(Memory.created_at.desc()))).scalars()]


@router.post("/memory")
async def add_memory(body: MemoryIn, session: AsyncSession = Depends(get_session)):
    m = Memory(content=body.content.strip(), category=body.category)
    session.add(m)
    await session.commit()
    return mem_dict(m)


@router.put("/memory/{mid}")
async def edit_memory(mid: str, body: MemoryIn, session: AsyncSession = Depends(get_session)):
    m = await session.get(Memory, mid)
    if not m:
        raise HTTPException(404, "Kayıt bulunamadı.")
    m.content, m.category = body.content.strip(), body.category
    await session.commit()
    return mem_dict(m)


@router.delete("/memory/{mid}")
async def delete_memory(mid: str, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(Memory).where(Memory.id == mid))
    await session.commit()
    return {"deleted": mid}


@router.delete("/memory")
async def clear_memory(session: AsyncSession = Depends(get_session)):
    await session.execute(delete(Memory))
    await session.commit()
    return {"cleared": True}


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    instructions: str = ""


def proj_dict(p: Project) -> dict:
    return {"id": p.id, "name": p.name, "description": p.description, "instructions": p.instructions,
            "created_at": p.created_at}


@router.get("/projects")
async def list_projects(session: AsyncSession = Depends(get_session)):
    return [proj_dict(p) for p in (await session.execute(select(Project).order_by(Project.created_at.desc()))).scalars()]


@router.post("/projects")
async def create_project(body: ProjectIn, session: AsyncSession = Depends(get_session)):
    p = Project(**body.model_dump())
    session.add(p)
    await session.commit()
    return proj_dict(p)


@router.put("/projects/{pid}")
async def edit_project(pid: str, body: ProjectIn, session: AsyncSession = Depends(get_session)):
    p = await session.get(Project, pid)
    if not p:
        raise HTTPException(404, "Proje bulunamadı.")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    await session.commit()
    return proj_dict(p)


@router.delete("/projects/{pid}")
async def delete_project(pid: str, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(Project).where(Project.id == pid))
    await session.commit()
    return {"deleted": pid}
