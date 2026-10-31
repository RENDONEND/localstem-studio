from collections.abc import Mapping
from pathlib import Path
from typing import Any

import librosa
import numpy as np

from app.audio import utils
from app.engines.base import ProgressCb


class DspHpssEngine:
    """Nivel 0. Separación armónico/percusivo (librosa.decompose.hpss). Sin IA."""

    id = "dsp_hpss"
    requires_ai = False
    name = "DSP HPSS (Sin IA)"
    description = "Separa en melódico/percusivo mediante descomposición armónico-percusiva."

    def is_available(self, model_id: str | None = None) -> bool:
        return True

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["melodic", "percussive"]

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
        mono = utils.decode_to_mono(audio_path, sr=sr)

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.2, "Analizando espectrograma")

        D = librosa.stft(mono, n_fft=4096, hop_length=1024)
        H, P = librosa.decompose.hpss(D)
        melodic = librosa.istft(H, hop_length=1024, length=len(mono))
        percussive = librosa.istft(P, hop_length=1024, length=len(mono))

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.6, "Reconstruyendo estéreo")

        def _to_stereo(track: np.ndarray) -> np.ndarray:
            if stereo.shape[0] == 2:
                out = np.stack([track, track], axis=0)
            else:
                out = np.stack([track, np.zeros_like(track)], axis=0)
            # headroom fijo (no normalizar por pico) para conservar niveles
            return np.clip(out * 0.95, -1.0, 1.0)

        out_dir.mkdir(parents=True, exist_ok=True)
        target = stems or self.supported_stems()
        output: dict[str, Path] = {}
        for name, track in (("melodic", melodic), ("percussive", percussive)):
            if name in target:
                path = out_dir / f"{name}.{fmt}"
                utils.write_audio(path, _to_stereo(track), sr, fmt=fmt, bit_depth=bit_depth)
                output[name] = path
        on_progress(1.0, "Completado")
        return output