"""Ses: faster-whisper (STT, MIT) ve Piper (TTS). İkisi de opsiyonel; kurulu değilse dürüstçe raporlanır."""
from __future__ import annotations

import asyncio
import importlib.util
import io
import wave
from pathlib import Path

from ..core.config import settings
from .base import FREE_LOCAL, NOT_INSTALLED, Health, Provider


class SpeechError(RuntimeError):
    pass


class WhisperProvider(Provider):
    id = "whisper"
    kind = "speech"
    name = "faster-whisper (konuşma → metin)"
    cost_label = FREE_LOCAL
    setup_hint = "pip install -r backend/requirements-optional.txt — ilk kullanımda model Hugging Face'ten iner."

    def __init__(self, model_size: str = "small") -> None:
        self.model_size = model_size
        self._model = None

    async def health(self) -> Health:
        if importlib.util.find_spec("faster_whisper") is None:
            return Health(False, "faster-whisper kurulu değil.", [NOT_INSTALLED])
        return Health(True, f"Hazır (model: {self.model_size}, ilk çağrıda yüklenir)")

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model_size, device="auto", compute_type="int8")
        return self._model

    def _transcribe(self, path: str, language: str | None) -> dict:
        model = self._load()
        segments, info = model.transcribe(path, language=language, vad_filter=True)
        segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
        return {"language": info.language, "duration": round(info.duration, 2),
                "text": " ".join(s["text"] for s in segs), "segments": segs}

    async def transcribe(self, path: Path, language: str | None = None) -> dict:
        if importlib.util.find_spec("faster_whisper") is None:
            raise SpeechError("faster-whisper kurulu değil.")
        return await asyncio.to_thread(self._transcribe, str(path), language)


def to_srt(segments: list[dict]) -> str:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    return "\n".join(f"{i}\n{ts(s['start'])} --> {ts(s['end'])}\n{s['text']}\n" for i, s in enumerate(segments, 1))


class PiperTTSProvider(Provider):
    id = "piper"
    kind = "speech"
    name = "Piper (metin → ses)"
    cost_label = FREE_LOCAL
    setup_hint = ("pip install piper-tts, ardından ses dosyasını indirin: "
                  "python -m piper.download_voices tr_TR-dfki-medium --data-dir backend/data/voices")

    def __init__(self) -> None:
        self._voices: dict[str, object] = {}

    @property
    def voice_dir(self) -> Path:
        return settings.data_dir / "voices"

    def voices(self) -> list[str]:
        return sorted(p.stem for p in self.voice_dir.glob("*.onnx")) if self.voice_dir.exists() else []

    async def health(self) -> Health:
        if importlib.util.find_spec("piper") is None:
            return Health(False, "piper-tts kurulu değil.", [NOT_INSTALLED])
        v = self.voices()
        if not v:
            return Health(False, "Piper kurulu ama ses modeli yok (data/voices/*.onnx).", [NOT_INSTALLED])
        return Health(True, f"{len(v)} ses: {', '.join(v[:4])}", extra={"voices": v})

    def _synth(self, text: str, voice: str) -> bytes:
        from piper import PiperVoice
        if voice not in self._voices:
            self._voices[voice] = PiperVoice.load(str(self.voice_dir / f"{voice}.onnx"))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            self._voices[voice].synthesize_wav(text, wf)
        return buf.getvalue()

    async def synthesize(self, text: str, voice: str | None = None) -> bytes:
        voices = self.voices()
        if importlib.util.find_spec("piper") is None or not voices:
            raise SpeechError("Piper veya ses modeli kurulu değil.")
        voice = voice if voice in voices else voices[0]
        return await asyncio.to_thread(self._synth, text, voice)


whisper = WhisperProvider()
piper = PiperTTSProvider()
