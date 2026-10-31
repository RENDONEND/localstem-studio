"""Voz principal / coros (nivel 0, DSP, aproximado).

Separa un stem de voz en `lead` (melodía) y `backing` (coros, armonías y resto
residual) combinando:
1. Descomposición armónico-percursiva (HPSS) del stem: los transitorios
   (sílabas, ataques) van a `backing`, no a la melodía.
2. Enmascarado por banda del componente armónico dentro de la banda vocal
   (~200–2000 Hz, fundamental + primeros armónicos).

`lead + backing` reconstruye la entrada. Es heurístico y de calidadzos: sirve
como punto de partida (practicar, buscar la voz), no como separation profesional
de voz principal; marcado como aproximado en la descripción del preset.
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
BAND_LO = 200.0
BAND_HI = 2000.0


class DspLeadBackingEngine:
    """Separa la voz en voz principal (lead) y coros (backing). Aproximado, sin IA."""

    id = "dsp_leadbacking"
    requires_ai = False
    name = "Voz principal / coros (DSP)"
    description = "Separa la voz en lead y backing (aproximado, HPSS + banda vocal)."

    def is_available(self, model_id: str | None = None) -> bool:
        return True

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["lead", "backing"]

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
        on_progress(0.3, "HPSS del stem de voz")

        D = librosa.stft(mono, n_fft=N_FFT, hop_length=HOP)
        H, _P = librosa.decompose.hpss(D)
        mag = np.abs(H)
        freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
        band = (freqs >= BAND_LO) & (freqs < BAND_HI)
        mask = np.zeros_like(mag)
        total = mag**2 + 1e-12
        mask[band] = mag[band] ** 2 / total[band]
        lead = librosa.istft(H * mask, hop_length=HOP, length=len(mono))
        backing = mono - lead

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.8, "Reconstruyendo estéreo")

        out_dir.mkdir(parents=True, exist_ok=True)
        target = set(stems or self.supported_stems())
        output: dict[str, Path] = {}
        for name, track in (("lead", lead), ("backing", backing)):
            if name not in target:
                continue
            out = np.stack([track, track]) if stereo.shape[0] == 2 else np.stack([track, np.zeros_like(track)])
            path = out_dir / f"{name}.{fmt}"
            utils.write_audio(path, np.clip(out * 0.95, -1.0, 1.0), sr, fmt=fmt, bit_depth=bit_depth)
            output[name] = path
        on_progress(1.0, "Voz lead/backing completada")
        return output