from pathlib import Path

from app.analysis import styles as styles_mod
from app.analysis import v2 as v2_mod
from app.analysis.music import NOTES, analyze_key, analyze_loudness, analyze_tempo
from app.audio import utils


def _sanitize(obj):
    """NaN/Inf no son JSON válido (FastAPI responde 500 si llegan al cliente).
    Se convierten a None; la lista queda sin valores no finitos."""
    import math

    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def analyze_file(path: Path, *, sr: int = 22050) -> dict:
    """Ejecuta análisis clásico completo → dict analysis.json (schema 2)."""
    mono = utils.decode_to_mono(path, sr=sr)
    return _analyze_mono(mono, sr, filename=Path(path).name)


def analyze_mono(mono, sr: int, *, filename: str = "audio") -> dict:
    """Igual que `analyze_file` pero sobre PCM ya decodificado (evita el doble
    decode del pipeline: la señal se lee una sola vez)."""
    return _analyze_mono(mono, sr, filename=filename)


def _analyze_mono(mono, sr: int, *, filename: str) -> dict:
    import librosa
    import numpy as np

    duration = len(mono) / sr

    tempo = analyze_tempo(mono, sr)
    key = analyze_key(mono, sr)
    loudness = analyze_loudness(mono, sr)
    genres = styles_mod.analyze_styles(
        mono, sr, bpm=float(tempo["bpm"]), mode=str(key["mode"])
    )
    v2 = v2_mod.analyze_v2(
        mono,
        sr,
        bpm=float(tempo["bpm"]),
        tempo_conf=float(tempo["confidence"]),
        beats_s=tempo["beats_s"],
        tonic_idx=NOTES.index(str(key["tonic"])),
        mode=str(key["mode"]),
        lufs=loudness["lufs"],
    )

    return _sanitize(
        {
            "schema_version": 2,
            "source": {
                "filename": filename,
                "duration_s": round(duration, 2),
                "sample_rate": sr,
                "channels": 1,
            },
            "tempo": tempo,
            "key": key,
            "genres": genres,
            "genre_engine": styles_mod.GENRE_ENGINE,
            "loudness": loudness,
            "time_signature": v2["time_signature"],
            "chords": v2["chords"],
            "sections": v2["sections"],
            "mood": v2["mood"],
            "analysis_v2": {
                "engine": v2["engine"],
                "analyzed_s": v2["analyzed_s"],
                "truncated": v2["truncated"],
            },
            "engine_versions": {
                "librosa": librosa.__version__,
                "numpy": np.__version__,
                "analysis_v2": v2_mod.__name__,
            },
        }
    )