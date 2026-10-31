"""DrumSep (nivel 0, DSP, aproximado): separa una pista en kick, snare, toms y
hats mediante enmascarado por bandas sobre el STFT. Sin IA, determinista.

Cada banda se aísla con una máscara suave (potencia de la banda sobre la
potencia total) y se reconstruye con la fase original, por lo que la suma de
las cuatro salidas aproxima la entrada. La calidad es de muestra: sirve para
practicar y para inspeccionar, no como sustituto de un modelo de batería.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import librosa
import numpy as np

from app.audio import utils
from app.engines.base import ProgressCb

N_FFT = 2048
HOP = 512

# (nombre, rango Hz) — cortes aproximados de una mezcla de batería típica.
BANDS: tuple[tuple[str, float, float], ...] = (
    ("kick", 0.0, 130.0),
    ("snare", 130.0, 900.0),
    ("toms", 900.0, 6000.0),
    ("hats", 6000.0, float("inf")),
)


class DspDrumsepEngine:
    """Separación de batería por bandas (kick/snare/toms/hats). Aproximado, sin IA."""

    id = "dsp_drumsep"
    requires_ai = False
    name = "DrumSep (DSP)"
    description = "Separa la batería en kick, snare, toms y hats por bandas. Aproximado, sin modelos."

    def is_available(self, model_id: str | None = None) -> bool:
        return True

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return [name for name, _lo, _hi in BANDS]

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
        on_progress(0.2, "Espectrograma de la batería")

        D = librosa.stft(mono, n_fft=N_FFT, hop_length=HOP)
        freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
        mag, phase = np.abs(D), np.angle(D)
        total = mag**2 + 1e-12
        target = set(stems or self.supported_stems())

        out_dir.mkdir(parents=True, exist_ok=True)
        output: dict[str, Path] = {}
        for name, lo, hi in BANDS:
            if name not in target:
                continue
            if cancel_flag is not None and cancel_flag.is_set():
                raise InterruptedError("cancelado")
            on_progress(0.2 + 0.6 * (len(output) + 1) / len(BANDS), f"DrumSep: {name}")
            band = (freqs >= lo) & (freqs < hi)
            mask = np.zeros_like(mag)
            mask[band] = mag[band] ** 2 / total[band]
            track = librosa.istft(mag * mask * np.exp(1j * phase), hop_length=HOP, length=len(mono))
            out = np.stack([track, track]) if stereo.shape[0] == 2 else np.stack([track, np.zeros_like(track)])
            out = np.clip(out * 0.95, -1.0, 1.0)
            path = out_dir / f"{name}.{fmt}"
            utils.write_audio(path, out, sr, fmt=fmt, bit_depth=bit_depth)
            output[name] = path
        on_progress(1.0, "DrumSep completado")
        return output