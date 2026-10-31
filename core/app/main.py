from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import engines, health, jobs, library, models, settings as settings_api, sys, ws
from app.api.security import LocalSecurityMiddleware
from app.core import config
from app.core.state import AppState, get_default_state


def create_app(state: AppState | None = None) -> FastAPI:
    state = state or get_default_state()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Cachés de librerías en directorio escribible: imprescindible con
        # `read_only: true` (numba/librosa no pueden escribir junto al código).
        import os

        for var in ("XDG_CACHE_HOME", "NUMBA_CACHE_DIR", "MPLCONFIGDIR", "TMPDIR"):
            target = os.environ.get(var)
            if target:
                try:
                    Path(target).mkdir(parents=True, exist_ok=True)
                except OSError:
                    pass
        await state.manager.start()
        yield
        await state.manager.stop()

    app = FastAPI(title="LocalStem Studio", version="0.3.0", lifespan=lifespan)
    app.state.localstem = state

    app.include_router(health.router)
    app.include_router(engines.router)
    app.include_router(jobs.router)
    app.include_router(models.router)
    app.include_router(library.router)
    app.include_router(sys.router)
    app.include_router(settings_api.router)
    app.include_router(ws.router)

    @app.get("/api/version", tags=["meta"])
    async def version():
        """Versión de la app y del entorno (sin telemetría: todo local)."""
        import shutil
        import subprocess

        from app.engines.registry import presets as _presets

        def _ver(cmd: list[str]) -> str | None:
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
                return (out.stdout or out.stderr).splitlines()[0].strip()
            except (OSError, subprocess.SubprocessError, IndexError):
                return None

        return {
            "app": app.version,
            "schema_analysis": 2,
            "python": _ver(["python", "-V"]),
            "ffmpeg": _ver(["ffmpeg", "-version"]),
            "rubberband": _ver(["rubberband", "--version"]) if shutil.which("rubberband") else None,
            "presets": [p["id"] for p in _presets()],
        }

    app.add_middleware(LocalSecurityMiddleware, max_upload_mb=config.settings.max_upload_mb)

    WEB_DIST = Path(config.settings.web_dist)
    if WEB_DIST.exists():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")

    return app


def __getattr__(attr: str) -> FastAPI:
    """Lazy `app` para uvicorn: evita mkdir de /data al importar el módulo."""
    if attr == "app":
        app = create_app()
        globals()["app"] = app
        return app
    raise AttributeError(f"module {__name__!r} has no attribute {attr!r}")