from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..providers.speech import SpeechError, piper, to_srt, whisper
from .files import save_upload

router = APIRouter(prefix="/api/speech", tags=["speech"])


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), language: str = Form("")):
    path, kind, _ = await save_upload(file)
    if kind not in ("audio", "video"):
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Ses veya video dosyası gerekli.")
    try:
        result = await whisper.transcribe(path, language or None)
    except SpeechError as e:
        raise HTTPException(503, str(e)) from e
    finally:
        path.unlink(missing_ok=True)
    return {**result, "srt": to_srt(result["segments"])}


class TTSBody(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice: str | None = None


@router.get("/voices")
async def voices():
    return {"voices": piper.voices()}


@router.post("/tts")
async def tts(body: TTSBody):
    try:
        audio = await piper.synthesize(body.text, body.voice)
    except SpeechError as e:
        raise HTTPException(503, str(e)) from e
    return Response(audio, media_type="audio/wav")
