from pathlib import Path

from app.analysis.music import analyze_key, analyze_loudness, analyze_tempo
from app.audio import utils


def analyze_file(path: Path, *, sr: int = 22050) -> dict:
    """Ejecuta análisis clásico completo → dict analysis.json (schema 1)."""
    import librosa
    import numpy as np

    mono = utils.decode_to_mono(path, sr=sr)
    duration = len(mono) / sr

    tempo = analyze_tempo(mono, sr)
    key = analyze_key(mono, sr)
    loudness = analyze_loudness(mono, sr)

    return {
        "schema_version": 1,
        "source": {
            "filename": Path(path).name,
            "duration_s": round(duration, 2),
            "sample_rate": sr,
            "channels": 1,
        },
        "tempo": tempo,
        "key": key,
        "genres": None,
        "genre_engine": None,
        "loudness": loudness,
        "time_signature": None,
        "chords": None,
        "sections": None,
        "engine_versions": {
            "librosa": librosa.__version__,
            "numpy": np.__version__,
        },
    }