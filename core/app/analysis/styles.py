"""Clasificación heurística de género/estilos (RF-23).

Es una aproximación determinista basada en tempo + brillo espectral + energía/RMS,
marcada SIEMPRE como "approximate" (plan §6, degradación elegante). Reemplazable
por Discogs-EffNet (Essentia, Fase 5/v2) cuando exista el modelo.
"""

from __future__ import annotations

import math

import librosa
import numpy as np

GENRE_ENGINE = "app.styles.heuristic_v1"

# (top, bpm_center, bpm_width, bright_center, bright_width, energy_center, energy_width)
TEMPLATES: list[tuple[str, float, float, float, float, float, float]] = [
    ("Electronic",    122.0, 22.0, 0.38, 0.18, -14.0, 4.0),
    ("Hip-Hop / R&B",  88.0, 16.0, 0.20, 0.10, -16.0, 4.0),
    ("Pop / Mainstream", 112.0, 24.0, 0.44, 0.20, -12.0, 4.0),
    ("Rock / Alternative", 132.0, 26.0, 0.56, 0.18, -11.0, 4.0),
    ("Acústico / Folclórico", 92.0, 22.0, 0.30, 0.14, -17.0, 4.0),
    ("Clásica / Ambient", 72.0, 20.0, 0.28, 0.14, -20.0, 5.0),
]

# Subgéneros Electronic por BPM y brillo → jerarquía "Electronic → House → Deep House"
ELECTRONIC_SUBS = [
    (140.0, 180.0, 0.62, 1.00, "Trance"),
    (128.0, 141.0, 0.35, 0.70, "House → Progressive House"),
    (118.0, 128.0, 0.55, 0.80, "House → Deep House"),
    (105.0, 118.0, 0.35, 0.60, "Electro → Tech House"),
    (160.0, 220.0, 0.20, 0.55, "Drum & Bass"),
    (118.0, 132.0, 0.20, 0.40, "Techno"),
    (170.0, 220.0, 0.80, 1.00, "Edm"),
]

FEATURES = ("bpm", "brightness", "log_rms", "zcr", "rolloff")


def extract_features(mono: np.ndarray, sr: int, bpm: float) -> dict[str, float]:
    y = mono.astype(np.float32)
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
    rolloff = float(np.mean(librosa.feature.spectral_rolloff(y=y, sr=sr, roll_percent=0.85)))
    zcr = float(np.mean(librosa.feature.zero_crossing_rate(y=y)))
    rms = float(np.sqrt(np.mean(np.square(y))) + 1e-12)
    return {
        "bpm": bpm,
        "brightness": min(1.0, max(0.0, centroid / (sr / 2))),
        "log_rms": float(20 * math.log10(rms)),
        "zcr": zcr,
        "rolloff": rolloff / (sr / 2),
    }


def _bpm_aware_brightness(f: dict[str, float]) -> float:
    # compensa: en BPM altos el centroide tiende a subir; resta una pendiente suave
    return max(0.0, f["brightness"] - max(0.0, (f["bpm"] - 100.0)) * 0.0015)


def score_templates(f: dict[str, float]) -> list[tuple[float, str]]:
    b = _bpm_aware_brightness(f)
    out: list[tuple[float, str]] = []
    for name, bc, bw, brc, brw, ec, ew in TEMPLATES:
        sb = math.exp(-(((f["bpm"] - bc) / bw) ** 2))
        sb_r = math.exp(-(((b - brc) / brw) ** 2))
        se = math.exp(-(((f["log_rms"] - ec) / ew) ** 2))
        out.append((name, sb * sb_r * se))
    total = sum(s for _, s in out) or 1.0
    return sorted(((s / total, name) for name, s in out), reverse=True)


def _sub_path(top: str, bpm: float, b: float) -> str:
    if top == "Electronic":
        for lo, hi, br_lo, br_hi, sub in ELECTRONIC_SUBS:
            if lo <= bpm < hi and br_lo <= b < br_hi:
                return f"Electronic → {sub}"
        if 118 <= bpm < 132:
            return "Electronic → House → Deep House"
        if bpm >= 132:
            return "Electronic → Techno"
        return "Electronic"
    rules: dict[str, list[tuple[tuple[float, float], tuple[float, float], str]]] = {
        "Hip-Hop / R&B": [
            ((0, 80), (0, 0.18), "Trap"),
            ((80, 95), (0, 0.22), "Boom Bap"),
            ((95, 140), (0, 0.25), "Contemporary R&B"),
            ((0, 140), (0.25, 1.0), "Hip-Hop"),
        ],
        "Pop / Mainstream": [
            ((118, 160), (0, 1.0), "Dance Pop"),
            ((105, 140), (0.45, 1.0), "Synth-Pop"),
            ((0, 100), (0, 1.0), "Pop Balada"),
            ((0, 200), (0, 1.0), "Pop"),
        ],
        "Rock / Alternative": [
            ((150, 240), (0, 1.0), "Punk"),
            ((120, 150), (0.40, 1.0), "Hard Rock"),
            ((0, 130), (0, 0.45), "Indie Rock"),
            ((0, 240), (0, 1.0), "Rock"),
        ],
        "Acústico / Folclórico": [
            ((0, 80), (0, 1.0), "Singer-Songwriter"),
            ((80, 106), (0, 1.0), "Folk"),
            ((0, 200), (0, 1.0), "Acústico"),
        ],
        "Clásica / Ambient": [
            ((56, 64), (0, 1.0), "Ambient"),
            ((64, 90), (0, 1.0), "Neo-Classical"),
            ((0, 200), (0, 1.0), "Clásica"),
        ],
    }
    for br, bb, sub in rules.get(top, []):
        (blo, bhi), (llo, lhi) = br, bb
        if blo <= bpm < bhi and llo <= b < lhi:
            return f"{top} → {sub}"
    return top


def analyze_styles(mono: np.ndarray, sr: int, *, bpm: float, mode: str = "major") -> list[dict]:
    """Devuelve hasta 3 géneros probables con jerarquía y probabilidad normalizada."""
    f = extract_features(mono, sr, bpm)
    b = _bpm_aware_brightness(f)
    scored = score_templates(f)
    results: list[dict] = []
    total = sum(s for s, _ in scored)
    for s, name in scored[:3]:
        path = _sub_path(name, f["bpm"], b)
        results.append(
            {
                "name": path.split(" → ")[0],
                "path": path,
                "probability": round(s / total, 2),
                "approximate": True,
            }
        )
    return results