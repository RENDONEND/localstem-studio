import librosa
import numpy as np

# Rueda Camelot: índice = semitonos de la tónica (C=0 · B=11)
CAMELOT_MAJOR = ["8B", "3B", "10B", "5B", "12B", "7B", "2B", "9B", "4B", "11B", "6B", "1B"]
CAMELOT_MINOR = ["5A", "12A", "7A", "2A", "9A", "4A", "11A", "6A", "1A", "8A", "3A", "10A"]

HOP = 256


def _tempo_from_onset(onset_env: np.ndarray, sr: int, hop: int) -> tuple[float, float]:
    """Tempo por autocorrelación del onset envelope sumando armónicos del lag
    (evita confusión de subarmónicos) + refinamiento parabólico sub-lag."""
    ac = np.correlate(onset_env - onset_env.mean(), onset_env - onset_env.mean(), mode="full")
    ac = ac[len(onset_env) - 1 :]
    min_lag = max(1, int(sr * 60 / (300 * hop)))
    max_lag = min(int(sr * 60 / (40 * hop)), len(ac) - 1)
    n = max_lag - min_lag
    if n <= 0:
        return 0.0, 0.0
    scores = np.zeros(n)
    lag = np.arange(min_lag, max_lag)
    for m in (1, 2, 3, 4):
        idx = lag * m
        valid = idx < max_lag
        scores[valid] += ac[idx[valid]] / m
    best_lag = min_lag + int(np.argmax(scores))
    # favorece el fundamental: si el mejor lag doblado también puntúa alto
    # y no hay estructura a la mitad, no hacer nada extra (la suma armónica ya lo cubre)
    best = float(best_lag)
    if 1 <= best_lag < len(ac) - 1:
        a, b, c = ac[best_lag - 1], ac[best_lag], ac[best_lag + 1]
        if a < b and c < b:
            denom = a - 2 * b + c
            if abs(denom) > 1e-12:
                best = best_lag + 0.5 * (a - c) / denom
    bpm = 60.0 / (best * hop / sr) if best > 0 else 0.0
    peak = float(scores[int(np.argmax(scores))]) if len(scores) else 0.0
    return float(bpm), peak


def analyze_tempo(mono: np.ndarray, sr: int) -> dict:
    onset_env = librosa.onset.onset_strength(y=mono, sr=sr, hop_length=HOP)
    bpm, clarity = _tempo_from_onset(onset_env, sr, HOP)
    _, beats = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, hop_length=HOP, trim=False)
    beats_s = librosa.frames_to_time(beats, sr=sr, hop_length=HOP).tolist()
    return {
        "bpm": round(bpm, 1),
        "confidence": round(max(0.0, min(1.0, clarity / 2.0)), 2),
        "variable": False,
        "alternatives": [
            {"bpm": round(bpm / 2.0, 1), "kind": "half"},
            {"bpm": round(bpm * 2.0, 1), "kind": "double"},
        ],
        "beats_s": beats_s,
        "downbeats_s": _estimate_downbeats(beats_s, bpm),
        "engine": "app.tempo.autocorr_harmonic",
    }


def _estimate_downbeats(beats_s: list[float], bpm: float) -> list[float]:
    if not beats_s or bpm <= 0:
        return []
    # downbeat ≈ primer beat fuerte agrupando de 4 (asume compás 4/4).
    return [beats_s[i] for i in range(0, len(beats_s), 4)]


KRUMMHANSL_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KRUMMHANSL_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _score_key(chroma_mean: np.ndarray) -> tuple[int, int, float]:
    best_score, best_tonic, best_mode = -np.inf, 0, 0
    for tonic in range(12):
        for mode, profile in ((0, KRUMMHANSL_MAJOR), (1, KRUMMHANSL_MINOR)):
            p = np.roll(profile, tonic)
            p_n = p / (np.linalg.norm(p) + 1e-12)
            score = float(np.dot(chroma_mean, p_n))
            if score > best_score:
                best_score, best_tonic, best_mode = score, tonic, mode
    return best_tonic, best_mode, best_score


def analyze_key(mono: np.ndarray, sr: int) -> dict:
    chroma = librosa.feature.chroma_stft(y=mono, sr=sr, hop_length=HOP)
    chroma_mean = chroma.mean(axis=1)
    chroma_mean = chroma_mean / (np.linalg.norm(chroma_mean) + 1e-12)

    tonic, mode, score = _score_key(chroma_mean)
    key = NOTES[tonic]
    mode_name = "major" if mode == 0 else "minor"
    camelot = (CAMELOT_MAJOR if mode == 0 else CAMELOT_MINOR)[tonic]
    return {
        "tonic": key,
        "mode": mode_name,
        "camelot": camelot,
        "confidence": round(min(1.0, max(0.0, score * 1.6)), 2),
        "engine": "librosa.krumhansl_schmuckler",
    }


def analyze_loudness(mono: np.ndarray, sr: int) -> dict:
    import pyloudnorm as pyln

    meter = pyln.Meter(sr)
    lufs = float(meter.integrated_loudness(mono))
    peak_db = float(20 * np.log10(np.max(np.abs(mono)) + 1e-12))
    return {
        "lufs": round(lufs, 1),
        "peak_db": round(peak_db, 1),
        "dynamic_range": None,
    }