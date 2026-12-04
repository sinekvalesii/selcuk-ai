import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse


def sse_event(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def sse_response(gen: AsyncIterator[dict]) -> StreamingResponse:
    async def body():
        async for item in gen:
            yield sse_event(item)
    return StreamingResponse(body(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
