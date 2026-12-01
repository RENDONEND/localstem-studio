import os
import shutil
import platform
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from app.core.state import AppState, get_state
from app.engines import registry

router = APIRouter(tags=["system"])


def _read_meminfo() -> dict[str, float]:
    with open("/proc/meminfo", "r", encoding="utf-8") as f:
        data = {}
        for line in f:
            k, v = line.split(":", 1)
            data[k.strip()] = float(v.strip().split()[0]) * 1024
    total = data.get("MemTotal", 0.0)
    free = data.get("MemFree", 0.0)
    available = data.get("MemAvailable", free)
    used = total - available
    return {"total": total, "used": used, "free": free, "available": available, "percent": (used / total * 100) if total else 0.0}


def _disk(path: Path) -> dict[str, float]:
    try:
        st = shutil.disk_usage(str(path))
        total, used, free = st.total, st.used, st.free
        return {"total": total, "used": used, "free": free, "percent": (used / total * 100) if total else 0.0}
    except Exception:
        return {"total": 0, "used": 0, "free": 0, "percent": 0.0}


def _safe_meminfo() -> dict[str, float]:
    try:
        return _read_meminfo()
    except Exception:
        return {"total": 0, "used": 0, "free": 0, "available": 0, "percent": 0.0}


@router.get("/api/sys")
def sys_info(state: Annotated[AppState, Depends(get_state)]):
    try:
        cpu_cores = os.cpu_count() or 0
        loadavg = os.getloadavg()
    except Exception:
        cpu_cores = 0
        loadavg = (0.0, 0.0, 0.0)

    mem = _safe_meminfo()
    disk_data = _disk(state.data_dir or Path("."))

    # GPU detection (best effort)
    gpu = {"present": False, "vendor": None, "name": None, "vram_mb": None}
    if shutil.which("nvidia-smi"):
        try:
            out = shutil.getoutput("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader")
            first = out.strip().splitlines()[0]
            name, mem_str = [x.strip() for x in first.split(",")]
            vram_mb = int(mem_str.replace(" MiB", ""))
            gpu = {"present": True, "vendor": "NVIDIA", "name": name, "vram_mb": vram_mb}
        except Exception:
            pass

    engines_list: list[dict[str, Any]] = []
    try:
        raw = registry.all_available(state.models_dir)
        engines_list = list(raw.values())
    except Exception:
        engines_list = []

    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu": {"cores": cpu_cores, "load1": loadavg[0], "load5": loadavg[1], "load15": loadavg[2]},
        "memory": mem,
        "disk_data": disk_data,
        "gpu": gpu,
        "engines": engines_list,
        "settings": {
            "ttl_hours": getattr(state, "ttl_hours", 0),
            "max_upload_mb": os.environ.get("LS_MAX_UPLOAD_MB", "500"),
            "allow_model_downloads": os.environ.get("LS_ALLOW_MODEL_DOWNLOADS", "true"),
        },
    }
