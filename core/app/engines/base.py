from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

ProgressCb = Callable[[float, str], None]


class SeparationEngine(Protocol):
    id: str
    requires_ai: bool

    def is_available(self) -> bool: ...

    def supported_stems(self, model_id: str | None = None) -> list[str]: ...

    def separate(
        self,
        audio_path: Path,
        out_dir: Path,
        *,
        model_id: str | None,
        stems: list[str] | None,
        options: Mapping[str, Any],
        on_progress: ProgressCb,
        cancel_flag: Any,
    ) -> dict[str, Path]: ...