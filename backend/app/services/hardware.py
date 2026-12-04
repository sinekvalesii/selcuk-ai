"""Donanım tespiti ve donanıma göre model önerisi."""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import psutil

from ..core.config import settings

CATALOG_PATH = Path(__file__).with_name("model_catalog.json")


@lru_cache
def catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def nvidia_gpus() -> list[dict]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu,driver_version",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    gpus = []
    for line in out.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5:
            gpus.append({"name": parts[0], "vram_total_gb": round(float(parts[1]) / 1024, 1),
                         "vram_used_gb": round(float(parts[2]) / 1024, 1), "utilization": float(parts[3]),
                         "driver": parts[4], "cuda": True})
    return gpus


def detect() -> dict:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(settings.data_dir.resolve()))
    system, machine = platform.system(), platform.machine()
    gpus = nvidia_gpus()
    apple_silicon = system == "Darwin" and machine == "arm64"
    ram_gb = vm.total / 1024**3
    if gpus:
        accel_mem, accel = max(g["vram_total_gb"] for g in gpus), "cuda"
    elif apple_silicon:
        accel_mem, accel = round(ram_gb * 0.7, 1), "metal"  # birleşik bellek
    else:
        accel_mem, accel = 0.0, "cpu"
    return {
        "os": f"{system} {platform.release()}", "arch": machine, "cpu": platform.processor() or machine,
        "cpu_cores": psutil.cpu_count(logical=False), "cpu_threads": psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "ram_total_gb": round(ram_gb, 1), "ram_used_gb": round(vm.used / 1024**3, 1), "ram_percent": vm.percent,
        "disk_total_gb": round(disk.total / 1024**3, 1), "disk_free_gb": round(disk.free / 1024**3, 1),
        "gpus": gpus, "apple_silicon": apple_silicon, "accelerator": accel, "accelerator_memory_gb": accel_mem,
        "cuda": bool(gpus),
    }


def recommend(hw: dict) -> dict:
    """LLM: GPU/birleşik bellek varsa ona, yoksa RAM'in %60'ına sığan modeller önerilir."""
    budget = hw["accelerator_memory_gb"] or hw["ram_total_gb"] * 0.6
    llms = []
    for m in catalog()["llm"]:
        fits = m["size_gb"] * 1.2 <= budget
        llms.append({**m, "fits": fits, "reason": "Belleğe sığar" if fits else
                     f"~{m['size_gb'] * 1.2:.0f} GB gerekir, uygun bellek {budget:.0f} GB"})
    vram = hw["accelerator_memory_gb"] if hw["accelerator"] != "cpu" else 0
    media = []
    for kind in ("image", "video"):
        for m in catalog()[kind]:
            media.append({**m, "kind": kind, "fits": vram >= m["min_vram_gb"]})
    best = [m for m in llms if m["fits"] and not m.get("embedding")]
    default = max(best, key=lambda m: m["size_gb"])["tag"] if best else None
    alternatives = []
    if vram < 8:
        alternatives.append("Görsel/video üretimi için en az 8 GB VRAM'li bir NVIDIA GPU önerilir. "
                            "GPU yoksa sohbet, araştırma, dosya ve ses modülleri CPU'da çalışmaya devam eder.")
    if budget < 4:
        alternatives.append("Bellek çok düşük: phi4-mini veya gemma4:e2b gibi küçük quantize modelleri kullanın.")
    return {"budget_gb": round(budget, 1), "llm": llms, "media": media, "suggested_default": default,
            "alternatives": alternatives, "speech": catalog()["speech"]}
