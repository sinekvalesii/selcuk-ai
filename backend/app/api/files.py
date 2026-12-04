import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import FileRecord, get_session
from ..providers.files import FileError, detect_kind, extract
from ..providers.speech import SpeechError, whisper

router = APIRouter(prefix="/api/files", tags=["files"])


def file_dict(f: FileRecord, with_text: bool = False) -> dict:
    d = {"id": f.id, "filename": f.filename, "kind": f.kind, "size": f.size, "analysis": f.analysis,
         "text_chars": len(f.extracted_text), "created_at": f.created_at}
    if with_text:
        d["text"] = f.extracted_text
    return d


async def save_upload(upload: UploadFile) -> tuple[Path, str, int]:
    limit = settings.max_upload_mb * 1024 * 1024
    head = await upload.read(64)
    try:
        kind = detect_kind(upload.filename or "dosya", head)
    except FileError as e:
        raise HTTPException(400, str(e)) from e
    suffix = Path(upload.filename or "").suffix.lower()
    dest = settings.uploads_dir / f"{uuid.uuid4().hex}{suffix}"
    size = len(head)
    with dest.open("wb") as out:
        out.write(head)
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"Dosya çok büyük (sınır {settings.max_upload_mb} MB).")
            out.write(chunk)
    return dest, kind, size


@router.post("")
async def upload(file: UploadFile = File(...), session: AsyncSession = Depends(get_session)):
    path, kind, size = await save_upload(file)
    try:
        text, info = await extract(path, kind)
    except Exception as e:
        text, info = "", {"error": f"İçerik okunamadı: {e.__class__.__name__}"}
    if kind in ("audio", "video"):
        try:
            tr = await whisper.transcribe(path)
            text, info["transcript"] = tr["text"], {"language": tr["language"], "segments": len(tr["segments"])}
        except SpeechError as e:
            info["transcript_note"] = f"Konuşma metne çevrilmedi: {e}"
        except Exception as e:
            info["transcript_note"] = f"Transkripsiyon hatası: {e.__class__.__name__}"
    rec = FileRecord(filename=(file.filename or "dosya")[:300], kind=kind, size=size, path=str(path),
                     extracted_text=text, analysis=info)
    session.add(rec)
    await session.commit()
    return file_dict(rec)


@router.get("")
async def list_files(session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(FileRecord).order_by(FileRecord.created_at.desc()))).scalars()
    return [file_dict(f) for f in rows]


@router.get("/{fid}")
async def get_file(fid: str, session: AsyncSession = Depends(get_session)):
    f = await session.get(FileRecord, fid)
    if not f:
        raise HTTPException(404, "Dosya bulunamadı.")
    return file_dict(f, with_text=True)


@router.get("/{fid}/raw")
async def raw(fid: str, session: AsyncSession = Depends(get_session)):
    f = await session.get(FileRecord, fid)
    if not f:
        raise HTTPException(404, "Dosya bulunamadı.")
    return FileResponse(f.path, filename=f.filename)


@router.delete("/{fid}")
async def delete_file(fid: str, session: AsyncSession = Depends(get_session)):
    f = await session.get(FileRecord, fid)
    if f:
        Path(f.path).unlink(missing_ok=True)
        await session.execute(delete(FileRecord).where(FileRecord.id == fid))
        await session.commit()
    return {"deleted": fid}
