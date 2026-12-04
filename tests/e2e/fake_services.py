"""Uçtan uca test için Ollama, SearXNG ve ComfyUI'nin protokol düzeyinde sahteleri.

Gerçek model ağırlığı indirilemeyen ortamlarda tüm akışı (HTTP akışı, SSE, ComfyUI WebSocket) sınar.
Çalıştırma: python -I tests/e2e/fake_services.py  →  Ollama :11434, SearXNG :8081, ComfyUI :8188
"""
import asyncio
import base64
import json
import threading

import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, Response, StreamingResponse

# 1x1 mor PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPo6O0FAAKYAU1j1FkGAAAAAElFTkSuQmCC")

# ---------------- Ollama ----------------
ollama = FastAPI()


@ollama.get("/api/version")
def version():
    return {"version": "0.13-fake"}


@ollama.get("/api/tags")
def tags():
    return {"models": [{"name": "gemma4:e4b", "size": 6_600_000_000,
                        "details": {"family": "gemma4", "parameter_size": "E4B", "quantization_level": "Q4_K_M"}}]}


@ollama.get("/api/ps")
def ps():
    return {"models": []}


@ollama.post("/api/show")
def show():
    return {"capabilities": ["completion", "vision", "thinking"], "details": {"family": "gemma4"}}


@ollama.post("/api/chat")
async def chat(req: Request):
    body = await req.json()
    last = body["messages"][-1]["content"]
    if not body.get("stream"):
        if body.get("format") == "json":
            return {"message": {"content": json.dumps({"queries": ["selçuk ai açık kaynak"]})}}
        return {"message": {"content": "Test sohbeti"}}
    if "KAYNAKLAR:" in last:
        answer = "Kaynaklara göre Selçuk AI açık kaynaklı bir platformdur [1]."
    elif "<dosya" in last:
        answer = "Dosyada toplam tutar 30,5 olarak görünüyor."
    else:
        answer = "Merhaba! Ben **Selçuk AI**. Size nasıl yardımcı olabilirim?"

    async def gen():
        if body.get("think") is not False:
            for w in ["Kullanıcı ", "selam ", "verdi."]:
                yield json.dumps({"message": {"content": "", "thinking": w}, "done": False}) + "\n"
                await asyncio.sleep(0.05)
        for w in answer.split(" "):
            yield json.dumps({"message": {"content": w + " "}, "done": False}) + "\n"
            await asyncio.sleep(0.03)
        yield json.dumps({"message": {"content": ""}, "done": True}) + "\n"
    return StreamingResponse(gen(), media_type="application/x-ndjson")


# ---------------- SearXNG ----------------
searx = FastAPI()


@searx.get("/search")
def search(q: str, format: str = "html"):
    if format != "json":
        return JSONResponse({}, 403)
    return {"results": [
        {"url": "https://example.com/selcuk-ai", "title": "Selçuk AI hakkında",
         "content": "Selçuk AI açık kaynaklı, kendi sunucunda çalışan bir yapay zekâ platformudur.",
         "engines": ["duckduckgo", "brave"], "publishedDate": "2026-12-01T10:00:00"},
        {"url": "http://10.0.0.5/admin", "title": "İç ağ (SSRF denemesi)", "content": "", "engines": ["bing"]},
    ]}


# ---------------- ComfyUI ----------------
comfy = FastAPI()
_clients: dict[str, WebSocket] = {}
_history: dict[str, dict] = {}


@comfy.get("/system_stats")
def stats():
    return {"devices": [{"name": "Fake RTX 3090", "vram_total": 24 * 1024**3}]}


@comfy.get("/object_info/CheckpointLoaderSimple")
def ckpts():
    return {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["sdxl_base_1.0.safetensors"]]}}}}


@comfy.post("/prompt")
async def prompt(req: Request):
    body = await req.json()
    assert body["prompt"]["4"]["class_type"] == "CheckpointLoaderSimple"
    pid = "p" + str(len(_history) + 1)
    ws = _clients.get(body["client_id"])

    async def run():
        steps = body["prompt"]["3"]["inputs"]["steps"]
        for i in range(1, steps + 1, max(1, steps // 5)):
            await ws.send_text(json.dumps({"type": "progress", "data": {"value": i, "max": steps, "prompt_id": pid}}))
            await asyncio.sleep(0.15)
        _history[pid] = {"outputs": {"9": {"images": [{"filename": "selcuk_0001.png", "subfolder": "", "type": "output"}]}}}
        await ws.send_text(json.dumps({"type": "executing", "data": {"node": None, "prompt_id": pid}}))
    asyncio.create_task(run())
    return {"prompt_id": pid}


@comfy.websocket("/ws")
async def ws(websocket: WebSocket, clientId: str):
    await websocket.accept()
    _clients[clientId] = websocket
    try:
        while True:
            await websocket.receive_text()
    except Exception:
        _clients.pop(clientId, None)


@comfy.get("/history/{pid}")
def history(pid: str):
    return {pid: _history.get(pid, {})}


@comfy.get("/view")
def view():
    return Response(PNG, media_type="image/png")


@comfy.post("/interrupt")
@comfy.post("/queue")
def noop():
    return {}


def serve(app, port):
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    for app, port in ((ollama, 11434), (searx, 8081)):
        threading.Thread(target=serve, args=(app, port), daemon=True).start()
    serve(comfy, 8188)
