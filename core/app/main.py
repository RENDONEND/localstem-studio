from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import engines, health, jobs, ws
from app.core import config
from app.core.state import AppState, get_default_state


def create_app(state: AppState | None = None) -> FastAPI:
    state = state or get_default_state()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await state.manager.start()
        yield
        await state.manager.stop()

    app = FastAPI(title="LocalStem Studio", version="0.2.0", lifespan=lifespan)
    app.state.localstem = state

    app.include_router(health.router)
    app.include_router(engines.router)
    app.include_router(jobs.router)
    app.include_router(ws.router)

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