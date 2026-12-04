from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import Chat, Message, SessionLocal, get_session, kv_get
from ..providers import registry
from ..providers.ollama import LLMError
from ..services import llm
from ..services import jobs
from ..services.chat import build_messages, make_title
from ..services.research import needs_research, run_research
from .sse import sse_response

router = APIRouter(prefix="/api/chats", tags=["chats"])


def chat_dict(c: Chat) -> dict:
    return {"id": c.id, "title": c.title, "model": c.model, "project_id": c.project_id,
            "created_at": c.created_at, "updated_at": c.updated_at}


def msg_dict(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "meta": m.meta, "created_at": m.created_at}


@router.get("")
async def list_chats(q: str = "", project_id: str | None = None, session: AsyncSession = Depends(get_session)):
    stmt = select(Chat).order_by(Chat.updated_at.desc()).limit(200)
    if project_id:
        stmt = stmt.where(Chat.project_id == project_id)
    if q:
        like = f"%{q}%"
        sub = select(Message.chat_id).where(Message.content.ilike(like))
        stmt = stmt.where(or_(Chat.title.ilike(like), Chat.id.in_(sub)))
    return [chat_dict(c) for c in (await session.execute(stmt)).scalars().all()]


class NewChat(BaseModel):
    title: str = "Yeni sohbet"
    model: str = ""
    project_id: str | None = None


@router.post("")
async def create_chat(body: NewChat, session: AsyncSession = Depends(get_session)):
    chat = Chat(title=body.title, model=body.model, project_id=body.project_id)
    session.add(chat)
    await session.commit()
    return chat_dict(chat)


@router.get("/{chat_id}")
async def get_chat(chat_id: str, session: AsyncSession = Depends(get_session)):
    chat = await session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(404, "Sohbet bulunamadı.")
    msgs = (await session.execute(select(Message).where(Message.chat_id == chat_id)
                                  .order_by(Message.created_at))).scalars().all()
    return {**chat_dict(chat), "messages": [msg_dict(m) for m in msgs]}


class PatchChat(BaseModel):
    title: str | None = None
    project_id: str | None = None
    model: str | None = None


@router.patch("/{chat_id}")
async def patch_chat(chat_id: str, body: PatchChat, session: AsyncSession = Depends(get_session)):
    chat = await session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(404, "Sohbet bulunamadı.")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(chat, k, v)
    await session.commit()
    return chat_dict(chat)


@router.delete("/{chat_id}")
async def delete_chat(chat_id: str, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(Message).where(Message.chat_id == chat_id))
    await session.execute(delete(Chat).where(Chat.id == chat_id))
    await session.commit()
    return {"deleted": chat_id}


class SendMessage(BaseModel):
    content: str = Field(min_length=1, max_length=100_000)
    model: str | None = None
    mode: Literal["auto", "chat", "research", "image"] = "auto"
    file_ids: list[str] = []
    image: dict = {}
    think: bool | None = None  # None: modelin varsayılanı


IMAGE_PROMPT = ("Aşağıdaki isteği bir görsel üretim modeli için ayrıntılı, tek paragraf İngilizce prompt'a çevir. "
                "Yalnızca prompt'u döndür.\n\nİstek: ")


async def _save_assistant(chat_id: str, content: str, meta: dict) -> None:
    async with SessionLocal() as s:
        s.add(Message(chat_id=chat_id, role="assistant", content=content, meta=meta))
        chat = await s.get(Chat, chat_id)
        if chat:
            chat.updated_at = datetime.now(timezone.utc)
        await s.commit()


@router.post("/{chat_id}/messages")
async def send_message(chat_id: str, body: SendMessage, session: AsyncSession = Depends(get_session)):
    chat = await session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(404, "Sohbet bulunamadı.")
    first = not (await session.execute(select(Message.id).where(Message.chat_id == chat_id).limit(1))).first()
    messages, ctx_meta = await build_messages(session, chat, body.content, body.file_ids)
    session.add(Message(chat_id=chat_id, role="user", content=body.content,
                        meta={"mode": body.mode, "files": ctx_meta["files"]}))
    await session.commit()
    preferred = body.model or chat.model or await kv_get(session, "default_model")
    search_on = await registry.is_enabled(session, "searxng")

    async def gen():
        answer, thinking, meta = "", "", {"mode": body.mode}
        try:
            try:
                model = await llm.resolve(preferred)
            except Exception as e:
                model = None
                if body.mode != "image":
                    raise LLMError(str(e)) from e
            meta["model"] = model
            yield {"type": "meta", "model": model, "dropped_messages": ctx_meta["dropped_messages"]}

            if body.mode == "image":
                img_health = await registry.get("comfyui-image").health()
                if not img_health.available:
                    raise LLMError(f"Görsel üretimi şu an yapılamıyor: {img_health.detail}")
                prompt = body.content
                if model:
                    try:
                        prompt = (await llm.complete(model, [{"role": "user", "content": IMAGE_PROMPT + body.content}])).strip() or prompt
                    except LLMError:
                        pass
                job = await jobs.submit("image", {**body.image, "prompt": prompt})
                q = jobs.subscribe(job.id)  # görev başlamadan abone ol (yarış durumu yok)
                meta.update(job_id=job.id, prompt=prompt)
                yield {"type": "job", "job": jobs.job_dict(job)}
                snap = jobs.job_dict(job)
                try:
                    while True:
                        snap = await q.get()
                        yield {"type": "job", "job": snap}
                        if snap["status"] in ("done", "failed", "cancelled"):
                            break
                finally:
                    jobs.unsubscribe(job.id, q)
                meta["job"] = snap
                answer = "Görsel oluşturuldu." if snap["status"] == "done" else f"Görsel oluşturulamadı: {snap['error']}"
                yield {"type": "token", "text": answer}
            else:
                research = body.mode == "research" or (body.mode == "auto" and search_on and needs_research(body.content))
                if research and not search_on:
                    yield {"type": "error", "text": "Web araştırması modülü kapalı (Ayarlar → Modüller)."}
                    return
                if research:
                    meta["research"] = True
                    history = [m for m in messages[1:-1]]
                    async for ev in run_research(body.content, model, history, think=body.think):
                        if ev["type"] == "token":
                            answer += ev["text"]
                        elif ev["type"] == "thinking":
                            thinking += ev["text"]
                        elif ev["type"] == "sources":
                            meta["sources"] = ev["sources"]
                        elif ev["type"] == "queries":
                            meta["queries"] = ev["queries"]
                        elif ev["type"] == "error":
                            meta["error"] = ev["text"]
                        yield ev
                else:
                    async for ev in llm.stream(model, messages, think=body.think):
                        if ev["kind"] == "notice":
                            meta["model"] = ev["model"]
                            meta["notice"] = ev["text"]
                            yield {"type": "warning", "text": ev["text"]}
                        elif ev["kind"] == "thinking":
                            thinking += ev["text"]
                            yield {"type": "thinking", "text": ev["text"]}
                        else:
                            answer += ev["text"]
                            yield {"type": "token", "text": ev["text"]}
            if first:
                title = await make_title(model, body.content) if model else body.content[:60]
                async with SessionLocal() as s:
                    c = await s.get(Chat, chat_id)
                    c.title, c.model = title, c.model or (model or "")
                    await s.commit()
                yield {"type": "title", "title": title}
        except LLMError as e:
            meta["error"] = str(e)
            yield {"type": "error", "text": str(e)}
        finally:
            if thinking:
                meta["thinking"] = thinking[:20_000]
            if answer or meta.get("error"):
                await _save_assistant(chat_id, answer or f"⚠️ {meta['error']}", meta)
        yield {"type": "done"}

    return sse_response(gen())
