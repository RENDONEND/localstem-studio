from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import utils
from app.engines.base import ProgressCb


class DspMidSideEngine:
    """Nivel 0. Cancelación de canal central (mid/side) → instrumental/vocal aprox.
    Solo funciona con mezclas estéreo con la voz centrada. Deja artefactos."""

    id = "dsp_midside"
    requires_ai = False
    name = "DSP Mid/Side (Sin IA)"
    description = "Instrumental y voz aproximados restando el centro estéreo."

    def is_available(self, model_id: str | None = None) -> bool:
        return True

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["instrumental", "vocals"]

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
        options = options or {}
        sr = int(options.get("sample_rate", 44100))
        fmt = str(options.get("fmt", "wav"))
        bit_depth = int(options.get("bit_depth", 24))
        stereo = utils.decode_stereo(audio_path, sr=sr)
        if stereo.shape[0] != 2:
            raise ValueError("dsp_midside requiere una mezcla estéreo")

        left, right = stereo[0], stereo[1]
        mid = (left + right) / 2.0
        side = (left - right) / 2.0

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.5, "Aplicando mid/side")

        # instrumental ≈ suma de lados (lo que no está centrado); vocals ≈ centro
        instrumental = np.stack([side, -side]) if side.any() else np.zeros_like(stereo)
        vocals = mid

        def _norm(track: np.ndarray) -> np.ndarray:
            peak = float(np.max(np.abs(track))) + 1e-9
            return track / peak * 0.97

        out_dir.mkdir(parents=True, exist_ok=True)
        target = stems or self.supported_stems()
        output: dict[str, Path] = {}
        for name, track in (
            ("instrumental", _norm(instrumental)),
            ("vocals", _norm(np.stack([vocals, vocals]))),
        ):
            if name in target:
                path = out_dir / f"{name}.{fmt}"
                utils.write_audio(path, track.astype(np.float32), sr, fmt=fmt, bit_depth=bit_depth)
                output[name] = path
        on_progress(1.0, "Completado")
        return output