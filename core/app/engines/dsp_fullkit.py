"""Separación multitrack determinista (DSP): voces, batería, bajo y resto.

Máscaras suaves sobre STFT combinadas con HPSS. Las máscaras de salida son
complementarias (suman 1), con lo que la suma de stems aproxima la mezcla
de entrada. Heurística: sirve para practicar e inspeccionar; no sustituye
a un modelo de separación. Sin modelos ni IA.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import librosa
import numpy as np

from app.audio import utils
from app.engines.base import ProgressCb

N_FFT = 4096
HOP = 1024

BASS_HI = 160.0
VOCAL_LO = 160.0
VOCAL_HI = 3000.0
SNARE_HI = 900.0
HATS_LO = 4500.0


class DspFullKitEngine:
    """Todas las pistas: vocals, drums, bass, other. Aproximado, sin IA."""

    id = "dsp_fullkit"
    requires_ai = False
    name = "Todas las pistas (DSP)"
    description = "Separa voces, batería, bajo y resto con librerías clásicas. Sin modelos."

    def is_available(self, model_id: str | None = None) -> bool:
        return True

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["vocals", "drums", "bass", "other"]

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

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.15, "Analizando espectrograma")

        mono = (stereo[0] + stereo[1]) / 2
        Dm = librosa.stft(mono, n_fft=N_FFT, hop_length=HOP)
        freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)

        def band(lo: float, hi: float) -> np.ndarray:
            return (freqs >= lo) & (freqs < hi)

        bass_band = band(0.0, BASS_HI)
        vocal_band = band(VOCAL_LO, VOCAL_HI)
        perc_band = band(0.0, SNARE_HI) | band(HATS_LO, float("inf"))

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.45, "Calculando máscaras HPSS")

        h_mask, p_mask = librosa.decompose.hpss(Dm, mask=True)

        def col(mask_freq: np.ndarray) -> np.ndarray:
            return mask_freq[:, None]

        bass_mask = h_mask * col(bass_band)
        vocal_mask = h_mask * col(vocal_band)
        drums_mask = p_mask * col(perc_band)
        other_mask = np.clip(1.0 - (bass_mask + vocal_mask + drums_mask), 0.0, 1.0)

        masks = {
            "vocals": vocal_mask,
            "drums": drums_mask,
            "bass": bass_mask,
            "other": other_mask,
        }

        if cancel_flag is not None and cancel_flag.is_set():
            raise InterruptedError("cancelado")
        on_progress(0.7, "Reconstruyendo pistas")

        out_dir.mkdir(parents=True, exist_ok=True)
        target = set(stems or self.supported_stems())
        output: dict[str, Path] = {}
        for name, mask in masks.items():
            if name not in target:
                continue
            tracks = []
            for ch in range(stereo.shape[0]):
                Dch = librosa.stft(stereo[ch], n_fft=N_FFT, hop_length=HOP)
                track = librosa.istft(Dch * mask, hop_length=HOP, length=len(stereo[ch]))
                tracks.append(track)
            out = np.stack(tracks, axis=0)
            out = np.clip(out * 0.95, -1.0, 1.0)
            path = out_dir / f"{name}.{fmt}"
            utils.write_audio(path, out, sr, fmt=fmt, bit_depth=bit_depth)
            output[name] = path
        on_progress(1.0, "Todas las pistas listas")
        return output
