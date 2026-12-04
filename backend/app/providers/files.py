"""Dosya analizi sağlayıcısı — yalnızca gerçekten okunabilen içerik çıkarılır."""
from __future__ import annotations

import asyncio
import csv
import importlib.util
import io
import json
import shutil
import statistics
import subprocess
from pathlib import Path

from .base import FREE_LOCAL, Health, Provider

ALLOWED = {
    ".pdf": "pdf", ".docx": "docx", ".xlsx": "xlsx", ".csv": "csv", ".txt": "text", ".md": "text",
    ".json": "json", ".jpg": "image", ".jpeg": "image", ".png": "image", ".webp": "image",
    ".mp4": "video", ".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".webm": "audio", ".ogg": "audio",
}

MAGIC = {
    "pdf": [b"%PDF"], "docx": [b"PK\x03\x04"], "xlsx": [b"PK\x03\x04"],
    "image": [b"\xff\xd8\xff", b"\x89PNG", b"RIFF"],
    "audio": [b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"RIFF", b"\x00\x00\x00", b"\x1aE\xdf\xa3", b"OggS"],
    "video": [b"\x00\x00\x00"],
}

MAX_TEXT = 200_000


class FileError(ValueError):
    pass


def detect_kind(filename: str, head: bytes) -> str:
    kind = ALLOWED.get(Path(filename).suffix.lower())
    if not kind:
        raise FileError(f"Desteklenmeyen dosya türü. İzin verilenler: {', '.join(sorted(ALLOWED))}")
    sigs = MAGIC.get(kind)
    if sigs and not any(head.startswith(s) for s in sigs) and not (kind in ("audio", "video") and b"ftyp" in head[:16]):
        raise FileError("Dosya içeriği uzantısıyla uyuşmuyor (olası zararlı/bozuk dosya).")
    if kind in ("text", "csv", "json"):
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            try:
                head[:-3].decode("utf-8")
            except UnicodeDecodeError as e:
                raise FileError("Metin dosyası UTF-8 değil.") from e
    return kind


def _pdf(path: Path) -> tuple[str, dict]:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    pages = [(p.extract_text() or "") for p in reader.pages]
    text = "\n\n".join(f"[Sayfa {i}]\n{t}" for i, t in enumerate(pages, 1))
    empty = sum(1 for t in pages if not t.strip())
    note = "Bazı sayfalarda metin yok (taranmış görüntü olabilir; OCR gerekir)." if empty else ""
    return text, {"pages": len(pages), "empty_pages": empty, "note": note}


def _docx(path: Path) -> tuple[str, dict]:
    import docx
    d = docx.Document(str(path))
    paras = [p.text for p in d.paragraphs if p.text.strip()]
    tables = []
    for t in d.tables:
        tables.append("\n".join(" | ".join(c.text.strip() for c in row.cells) for row in t.rows))
    return "\n".join(paras) + ("\n\n[Tablolar]\n" + "\n\n".join(tables) if tables else ""), \
        {"paragraphs": len(paras), "tables": len(d.tables)}


def _column_stats(header: list[str], rows: list[list]) -> list[dict]:
    stats = []
    for i, name in enumerate(header):
        col = [r[i] for r in rows if i < len(r) and r[i] not in (None, "")]
        nums = []
        for v in col:
            try:
                nums.append(float(str(v).replace(",", ".")) if not isinstance(v, (int, float)) else float(v))
            except ValueError:
                pass
        s = {"column": str(name), "non_empty": len(col)}
        if nums and len(nums) >= 0.8 * max(len(col), 1):
            s.update(type="sayısal", min=min(nums), max=max(nums), mean=round(statistics.fmean(nums), 4),
                     sum=round(sum(nums), 4))
        else:
            s.update(type="metin", unique=len(set(map(str, col))))
        stats.append(s)
    return stats


def _table_to_text(header: list, rows: list[list], limit: int = 200) -> str:
    lines = [" | ".join(map(str, header))] + [" | ".join("" if v is None else str(v) for v in r) for r in rows[:limit]]
    if len(rows) > limit:
        lines.append(f"... ({len(rows) - limit} satır daha)")
    return "\n".join(lines)


def _xlsx(path: Path) -> tuple[str, dict]:
    from openpyxl import load_workbook
    wb = load_workbook(str(path), read_only=True, data_only=True)
    sheets, texts = [], []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True) if any(v is not None for v in r)]
        if not rows:
            sheets.append({"name": ws.title, "rows": 0})
            continue
        header, body = [str(h) if h is not None else f"Sütun{i+1}" for i, h in enumerate(rows[0])], rows[1:]
        sheets.append({"name": ws.title, "rows": len(body), "columns": header, "stats": _column_stats(header, body)})
        texts.append(f"[Sayfa: {ws.title}]\n" + _table_to_text(header, body))
    return "\n\n".join(texts), {"sheets": sheets}


def _csv(path: Path) -> tuple[str, dict]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(raw[:5000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(raw), dialect))
    if not rows:
        return "", {"rows": 0}
    header, body = rows[0], rows[1:]
    return _table_to_text(header, body), {"rows": len(body), "columns": header, "stats": _column_stats(header, body)}


def _json(path: Path) -> tuple[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    info = {"type": type(data).__name__}
    if isinstance(data, list):
        info["items"] = len(data)
    elif isinstance(data, dict):
        info["keys"] = list(data)[:50]
    return json.dumps(data, ensure_ascii=False, indent=1)[:MAX_TEXT], info


def _media_probe(path: Path) -> dict:
    if not shutil.which("ffprobe"):
        return {"note": "ffprobe kurulu değil; medya meta verisi okunamadı."}
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        return {"note": "ffprobe dosyayı okuyamadı."}
    d = json.loads(out.stdout)
    fmt = d.get("format", {})
    streams = [{k: s.get(k) for k in ("codec_type", "codec_name", "width", "height", "r_frame_rate", "sample_rate")}
               for s in d.get("streams", [])]
    return {"duration_s": float(fmt.get("duration", 0) or 0), "size": int(fmt.get("size", 0) or 0), "streams": streams}


def _image(path: Path) -> tuple[str, dict]:
    info: dict = {"note": "Görsel içeriği, görsel destekli bir modelle sohbette analiz edilir."}
    if shutil.which("tesseract"):
        out = subprocess.run(["tesseract", str(path), "-", "-l", "tur+eng"], capture_output=True, text=True, timeout=60)
        if out.returncode == 0 and out.stdout.strip():
            info["ocr"] = True
            return out.stdout, info
    else:
        info["ocr"] = False
        info["note"] += " OCR için tesseract kurulmamış."
    return "", info


EXTRACTORS = {"pdf": _pdf, "docx": _docx, "xlsx": _xlsx, "csv": _csv, "json": _json,
              "text": lambda p: (p.read_text(encoding="utf-8", errors="replace"), {}), "image": _image}


async def extract(path: Path, kind: str) -> tuple[str, dict]:
    if kind in ("audio", "video"):
        info = await asyncio.to_thread(_media_probe, path)
        return "", info
    text, info = await asyncio.to_thread(EXTRACTORS[kind], path)
    if len(text) > MAX_TEXT:
        info["truncated"] = True
        text = text[:MAX_TEXT]
    return text, info


class FileAnalysisProvider(Provider):
    id = "files"
    kind = "files"
    name = "Dosya analizi (PDF/DOCX/XLSX/CSV/JSON/medya)"
    cost_label = FREE_LOCAL

    async def health(self) -> Health:
        extras = {"ffprobe": bool(shutil.which("ffprobe")), "tesseract_ocr": bool(shutil.which("tesseract")),
                  "pdf": importlib.util.find_spec("pypdf") is not None}
        missing = [k for k, v in extras.items() if not v]
        detail = "Hazır" + (f" · eksik opsiyonel araçlar: {', '.join(missing)}" if missing else "")
        return Health(True, detail, extra=extras)
