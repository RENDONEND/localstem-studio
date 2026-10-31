"""Pre-proceso de entrada antes de separar (Fase 5).

Pipeline simple y determinista:
1. Quita el offset DC (media por canal).
2. Normaliza de pico a un objetivo en dBFS (por defecto -1 dBFS) con recorte duro
   para no exceder full scale.

Se usa antes de la separación cuando `options.preprocess` está activo, para que
los modelos trabajen con una señal con nivel consistente (afecta de forma real a
algunos modelos, sobre todo a los que dependen de la energía).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from app.audio import utils

DEFAULT_PEAK_DBFS = -1.0


def preprocess_audio(
    src: Path,
    dst: Path,
    *,
    sample_rate: int = 44100,
    peak_dbfs: float = DEFAULT_PEAK_DBFS,
    remove_dc: bool = True,
) -> dict:
    """Pre-procesa `src` → `dst` (wav 24-bit). Devuelve metadatos del proceso."""
    x = utils.decode_stereo(src, sr=sample_rate)  # (2, N)
    if remove_dc and x.size:
        x = x - x.mean(axis=1, keepdims=True)

    peak_before = float(np.max(np.abs(x))) if x.size else 0.0
    gain_db = 0.0
    if peak_before > 0:
        target = 10.0 ** (peak_dbfs / 20.0)
        gain_db = 20.0 * math.log10(target / peak_before)
        x = x * (10.0 ** (gain_db / 20.0))
    x = np.clip(x, -1.0, 1.0)

    dst.parent.mkdir(parents=True, exist_ok=True)
    utils.write_audio(dst, x, sample_rate, fmt="wav", bit_depth=24)
    peak_after = float(np.max(np.abs(x))) if x.size else 0.0
    return {
        "src": str(src),
        "dst": str(dst),
        "sample_rate": sample_rate,
        "peak_before": round(peak_before, 6),
        "peak_after": round(peak_after, 6),
        "gain_db": round(gain_db, 2),
        "size": dst.stat().st_size,
    }