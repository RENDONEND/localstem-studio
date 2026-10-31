import os
import shutil

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.core.state import AppState, get_state

router = APIRouter()


def _dir_ok(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        return os.path.isdir(path) and os.access(path, os.W_OK)
    except OSError:
        return False


@router.get("/healthz")
async def healthz(state: AppState = Depends(get_state)) -> JSONResponse:
    mkdirs = {
        "data": _dir_ok(str(state.data_dir)),
        "models": _dir_ok(str(state.models_dir)),
        "work": _dir_ok(str(state.work_dir)),
    }
    ok = all(mkdirs.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ok" if ok else "degraded", "dirs": mkdirs},
    )


@router.get("/readyz")
async def readyz() -> JSONResponse:
    ffmpeg = shutil.which("ffmpeg") is not None
    rubberband = shutil.which("rubberband") is not None
    return JSONResponse(
        content={
            "status": "ready" if ffmpeg else "degraded",
            "ffmpeg": ffmpeg,
            "rubberband": rubberband,
        }
    )