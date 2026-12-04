from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_session, kv_get
from ..providers import registry
from ..providers.ollama import LLMError
from ..services import llm
from ..services.research import run_research
from .sse import sse_response

router = APIRouter(prefix="/api/research", tags=["research"])


class ResearchBody(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    model: str | None = None
    think: bool | None = None


@router.post("")
async def research(body: ResearchBody, session: AsyncSession = Depends(get_session)):
    if not await registry.is_enabled(session, "searxng"):
        raise HTTPException(409, "Web araştırması modülü kapalı.")
    preferred = body.model or await kv_get(session, "default_model")

    async def gen():
        try:
            model = await llm.resolve(preferred)
            yield {"type": "meta", "model": model}
            async for ev in run_research(body.question, model, think=body.think):
                yield ev
        except LLMError as e:
            yield {"type": "error", "text": str(e)}
        yield {"type": "done"}
    return sse_response(gen())
