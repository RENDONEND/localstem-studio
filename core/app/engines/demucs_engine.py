"""Motor demucs nativo (demucs_native). Import perezoso: sin PyTorch/demucs => indisponible.

Presets: `fast` (htdemucs, 4 stems), `6stems` (htdemucs_6s).
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from typing import Any

from app.engines.runner import run_separation

MODEL_NAME = {"htdemucs": "htdemucs", "htdemucs_6s": "htdemucs_6s"}
MODEL_SIG = {"htdemucs": "955717e8", "htdemucs_6s": "5c90dfd2"}
STEMS_FULL = {"vocals", "drums", "bass", "other", "guitar", "piano"}


def build_cmd(
    audio_path: Path,
    work: Path,
    *,
    model_id: str = "htdemucs",
    fmt: str = "wav",
    model_root: str | Path | None = None,
    two_stems: bool = False,
    device: str | None = None,
) -> list[str]:
    """Construye el comando `python -m demucs` (aislado para testearlo).

    - `model_root` (Centro de modelos) → usa la firma local con `--repo` en vez de
      dejar que demucs descargue.
    - `device="cpu"` fuerza CPU (`LS_DEVICE=cpu`); `auto`/`cuda` dejan que torch
      decida. Es el único sitio donde el dispositivo afecta a la app: el resto
      (análisis, mezcla, render) es CPU por diseño.
    """
    name_arg = MODEL_NAME.get(model_id, model_id)
    repo_arg: list[str] = []
    if MODEL_SIG.get(model_id) and model_root:
        name_arg = MODEL_SIG[model_id]
        repo_arg = ["--repo", str(Path(model_root) / model_id)]
    fmt_flag = ["--mp3"] if fmt == "mp3" else (["--flac"] if fmt == "flac" else [])
    device_flag = ["--device", "cpu"] if (device or "").strip().lower() == "cpu" else []
    cmd = [
        sys.executable, "-m", "demucs",
        "-n", name_arg,
        "--out", str(work),
        *fmt_flag,
        *device_flag,
    ]
    if repo_arg:
        cmd += repo_arg
    if two_stems:
        cmd += ["--two-stems", "vocals"]
    cmd.append(str(audio_path))
    return cmd


class DemucsNativeEngine:
    id = "demucs_native"
    name = "Demucs (nativo)"
    description = "Hybrid Transformer de Meta. Requiere PyTorch + modelo descargado."
    requires_ai = True

    @staticmethod
    def _installed() -> bool:
        return importlib.util.find_spec("demucs") is not None

    def is_available(self, model_id: str | None = None) -> bool:
        return self._installed()

    def unavailable_reason(self, model_id: str | None = None, model_root: Path | None = None) -> str:
        if model_id not in MODEL_NAME:
            return f"modelo demucs desconocido: {model_id}"
        if not self._installed():
            return "PyTorch/demucs no instalados (perfil de Docker de Fase 2)"
        if model_root:
            import app.models.catalog as cat

            if not cat.is_model_present(model_id, model_root):
                return f"modelo '{model_id}' no descargado (Centro de modelos)"
        return ""

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["vocals", "drums", "bass", "other", "guitar", "piano"]

    def separate(
        self,
        audio_path: Path,
        out_dir: Path,
        *,
        model_id: str | None,
        stems: list[str] | None,
        options: Any,
        on_progress,
        cancel_flag: Any,
    ) -> dict[str, Path]:
        model_id = model_id or "htdemucs"
        fmt = str((options or {}).get("fmt", "wav"))
        out_dir.mkdir(parents=True, exist_ok=True)

        work = out_dir / ".demucs"
        cmd = build_cmd(
            audio_path,
            work,
            model_id=model_id,
            fmt=fmt,
            model_root=(options or {}).get("model_root"),
            two_stems=bool((options or {}).get("two_stems")),
            device=(options or {}).get("device"),
        )
        run_separation(cmd, title="demucs", cancel_flag=cancel_flag, on_progress=on_progress)

        # demucs escribe en work/<model>/<track>/<stem>.<fmt> -> copia a out_dir
        result: dict[str, Path] = {}
        wanted = set(stems or self.supported_stems())
        for found in sorted(work.rglob(f"*.{fmt}")) if work.exists() else []:
            stem = found.stem
            target = "instrumental" if stem == "no_vocals" else stem
            if target in wanted:
                dest = out_dir / f"{target}.{fmt}"
                shutil.copy2(found, dest)
                result[target] = dest
        if not result:
            raise RuntimeError("demucs no produjo stems legibles")
        on_progress(1.0, "Completado")
        return result