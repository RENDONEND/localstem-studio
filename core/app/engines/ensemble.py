"""Motor *ensemble*: promedia las salidas de varios modelos que comparten stems.

Un ensemble reduce los artefactos propios de cada modelo (el promedio de
separaciones independientes es más estable que cualquiera por separado). Los
miembros por defecto son los dos modelos demucs del catálogo (htdemucs y
htdemucs_6s), que comparten vocals/drums/bass/other; solo se promedian los
stems presentes en **dos o más** miembros.

Se resuelve el registro de forma perezosa para evitar ciclo de imports.
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import utils
from app.engines.base import ProgressCb

# (engine_id, model_id)
DEFAULT_MEMBERS: tuple[tuple[str, str], ...] = (
    ("demucs_native", "htdemucs"),
    ("demucs_native", "htdemucs_6s"),
)
COMMON_STEMS = ["vocals", "drums", "bass", "other"]


def parse_members(raw: Any) -> list[tuple[str, str]]:
    """Normaliza miembros desde `options["members"]` (["engine:model", ...])."""
    if not raw:
        return list(DEFAULT_MEMBERS)
    out: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            out.append((str(item[0]), str(item[1])))
        elif isinstance(item, str) and ":" in item:
            eng, model = item.split(":", 1)
            out.append((eng, model))
    return out or list(DEFAULT_MEMBERS)


class EnsembleEngine:
    id = "ensemble"
    name = "Ensemble (promedio de modelos)"
    description = "Promedia la salida de varios modelos IA sobre los stems comunes."
    requires_ai = True

    def is_available(self, model_id: str | None = None) -> bool:
        from app.engines import registry

        return all(
            (e := registry.get_engine(eid)) is not None and e.is_available(mid)
            for eid, mid in DEFAULT_MEMBERS
        )

    def unavailable_reason(self, model_id: str | None = None, model_root: Path | None = None) -> str:
        from app.engines import registry

        for eid, mid in DEFAULT_MEMBERS:
            eng = registry.get_engine(eid)
            if eng is None:
                return f"motor '{eid}' no registrado"
            reason = getattr(eng, "unavailable_reason", lambda *a, **k: None)(mid, model_root)
            if reason:
                return f"[{mid}] {reason}"
        return ""

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return list(COMMON_STEMS)

    def separate(
        self,
        audio_path: Path,
        out_dir: Path,
        *,
        model_id: str | None = None,
        stems: list[str] | None = None,
        options: Mapping[str, Any] | None = None,
        on_progress: ProgressCb = lambda p, m: None,
        cancel_flag: Any = None,
    ) -> dict[str, Path]:
        from app.engines import registry

        options = options or {}
        members = parse_members(options.get("members"))
        if len(members) < 2:
            raise RuntimeError("un ensemble necesita al menos 2 modelos")
        sr = int(options.get("sample_rate", 44100))
        fmt = str(options.get("fmt", "wav"))
        bit_depth = int(options.get("bit_depth", 24))
        target = set(stems or self.supported_stems())
        out_dir.mkdir(parents=True, exist_ok=True)
        work = out_dir / ".ensemble"

        collected: dict[str, list[Path]] = {}
        for i, (eid, mid) in enumerate(members):
            if cancel_flag is not None and cancel_flag.is_set():
                raise InterruptedError("cancelado")
            on_progress(0.9 * i / len(members), f"Ensemble {i + 1}/{len(members)}: {mid}")
            eng = registry.get_engine(eid)
            if eng is None:
                raise RuntimeError(f"motor '{eid}' no registrado")
            sub = work / f"m{i}"
            res = eng.separate(
                audio_path,
                sub,
                model_id=mid,
                stems=sorted(target),
                options=options,
                on_progress=lambda p, m, i=i: on_progress(0.9 * (i + p) / len(members), m),
                cancel_flag=cancel_flag,
            )
            for name, path in res.items():
                if name in target:
                    collected.setdefault(name, []).append(Path(path))

        on_progress(0.92, "Ensemble: promediando stems")
        result: dict[str, Path] = {}
        for name, paths in sorted(collected.items()):
            if len(paths) < 2:
                continue  # un solo miembro: no hay nada que promediar
            xs = [utils.decode_stereo(p, sr=sr) for p in paths]
            length = max(x.shape[1] for x in xs)
            acc = np.zeros((2, length), dtype=np.float32)
            for x in xs:
                n = x.shape[1]
                acc[:, :n] += x
            acc /= float(len(xs))
            path = out_dir / f"{name}.{fmt}"
            utils.write_audio(path, np.clip(acc, -1.0, 1.0), sr, fmt=fmt, bit_depth=bit_depth)
            result[name] = path

        shutil.rmtree(work, ignore_errors=True)
        if not result:
            raise RuntimeError("ensemble: ningún stem común entre los modelos")
        on_progress(1.0, "Ensemble completado")
        return result