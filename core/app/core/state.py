from pathlib import Path

from fastapi import Request

from app.core.config import settings
from app.jobs.manager import JobManager
from app.storage.store import Store


class AppState:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        models_dir: Path | None = None,
        work_dir: Path | None = None,
        store: Store | None = None,
    ):
        self.data_dir = data_dir or Path(settings.data_dir)
        self.models_dir = models_dir or Path(settings.models_dir)
        self.work_dir = work_dir or Path(settings.work_dir)
        self.store = store or Store(self.data_dir / "localstem.sqlite")
        self.manager = JobManager(self.store, self.data_dir)


def get_state(request: Request) -> AppState:
    return request.app.state.localstem


def get_default_state() -> AppState:
    return AppState()