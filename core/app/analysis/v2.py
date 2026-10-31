"""Análisis v2 (heurístico, local, determinista): compás, acordes, estructura y
ánimo. Se ejecuta sobre las features ya calculadas (tempo/key/loudness) y la
señal mono de análisis. Todo es aproximado y se marca como tal en la salida
(campo `approximate`), por diseño (sin modelos ML externos).

Modo de uso desde `runner.analyze_file`: tras tempo/key, llamar a
`analyze_v2(mono, sr, tempo=..., key=..., loudness=...)`.

Semántica de salida (añadida al análisis schema 1 → 2):

- time_signature: "3/4" | "4/4" | None (si no procede).
- chords: [{t, dur, label, confidence, approximate}]
- sections: [{t, dur, label, confidence, approximate}]  label ∈ INTRO/VERSE/
  CHORUS/BRIDGE/OUTRO + variantes posicionales.
- mood: [{label, confidence}]
"""

from __future__ import annotations

import numpy as np

from app.analysis.music import HOP, NOTES

# --------------------------------------------------------------------------
# Compás (3/4 vs 4/4)
# --------------------------------------------------------------------------


def detect_time_signature(mono: np.ndarray, sr: int, beats_s: list[float], bpm: float) -> str | None:
    if not beats_s or bpm <= 0:
        return None
    import librosa

    onset_env = librosa.onset.onset_strength(y=mono, sr=sr, hop_length=HOP)
    frames = librosa.time_to_frames(beats_s, sr=sr, hop_length=HOP)
    frames = frames[frames < len(onset_env)]
    if len(frames) < 8:
        return None
    # el pico de onset_strength llega unos frames *después* del beat: tomar el
    # máximo de una ventana corta a partir del beat.
    win = 8
    energies = np.array(
        [float(onset_env[f : min(f + win, len(onset_env))].max()) for f in frames]
    )

    def _contrast(period: int) -> float:
        n = (len(energies) // period) * period
        if n < 2 * period:
            return -1.0
        e = energies[:n].reshape(-1, period)
        mean = float(e.ravel().mean())
        strong = float(e[:, 0].sum() / max(1, e.shape[0]))
        other = float(e[:, 1:].mean()) if e.shape[1] > 1 else 0.0
        if mean <= 1e-9:
            return 0.0
        return (strong - other) / (mean + 1e-9)

    c4, c3 = _contrast(4), _contrast(3)
    if c4 <= 0 and c3 <= 0:
        return None
    if c3 > c4 * 1.25 and c3 > 0:
        return "3/4"
    return "4/4" if c4 > c3 * 0.6 else None


# --------------------------------------------------------------------------
# Acordes (progresión por compás, triadas tónica-relativas)
# --------------------------------------------------------------------------

_MAJOR = np.array([1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0])
_MINOR = np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0])


def detect_chords(
    mono: np.ndarray, sr: int, beats_s: list[float], tonic_idx: int, mode: str
) -> list[dict] | None:
    """Progresión por compás (4 beats) mediante cromagrama CQT y triadas.
    La clase del acorde se da en términos absolutos (ej. "C", "Am", "G")."""
    if not beats_s or len(beats_s) < 8:
        return None
    import librosa

    # chroma_stft (no CQT): ~10x más rápido y suficiente para triadas; el coste
    # se acota además con `MAX_ANALYSIS_S` en `analyze_v2`.
    chroma = librosa.feature.chroma_stft(y=mono, sr=sr, n_fft=4096, hop_length=HOP)
    beat_frames = librosa.time_to_frames(beats_s, sr=sr, hop_length=HOP)
    beat_frames = beat_frames[beat_frames < chroma.shape[1]]

    out: list[dict] = []
    n_bars = min((len(beat_frames) - 1) // 4, 64)  # se necesita un beat de cierre
    for b in range(n_bars):
        i0 = beat_frames[b * 4]
        i1 = beat_frames[b * 4 + 4]
        seg = chroma[:, i0 : min(i1, chroma.shape[1])]
        if seg.shape[1] == 0:
            continue
        vec = seg.mean(axis=1)
        rel = np.roll(vec, -tonic_idx)  # tónica en 0
        rel = rel / (np.linalg.norm(rel) + 1e-12)
        best_rel, best_q, best_s = 0, "major", -1.0
        for r in range(12):
            for q, prof in (("major", _MAJOR), ("minor", _MINOR)):
                p = np.roll(prof, r)
                p = p / (np.linalg.norm(p) + 1e-12)
                s = float(np.dot(rel, p))
                if s > best_s:
                    best_rel, best_q, best_s = r, q, s
        label = NOTES[(tonic_idx + best_rel) % 12]
        if best_q == "minor":
            label += "m"
        t = round(float(b * 4 * 60.0 / max(1.0, beats_s_bpm(beats_s))), 3)
        dur = round(4 * 60.0 / max(1.0, beats_s_bpm(beats_s)), 3)
        out.append(
            {
                "t": t,
                "dur": dur,
                "label": label,
                "confidence": round(best_s, 3),
                "approximate": True,
            }
        )
    return out if out else None


def beats_s_bpm(beats_s: list[float]) -> float:
    if len(beats_s) < 3:
        return 120.0
    med = np.median(np.diff(beats_s))
    return 60.0 / float(med) if med > 0 else 120.0


# --------------------------------------------------------------------------
# Estructura (secciones)
# --------------------------------------------------------------------------


def detect_sections(mono: np.ndarray, sr: int) -> list[dict] | None:
    """Segmentación por novedad espectral + etiquetado heurístico posicional."""
    import librosa

    spec = librosa.stft(mono, n_fft=2048, hop_length=1024)
    flux = librosa.onset.onset_strength(S=np.abs(spec), sr=sr, hop_length=1024)
    if flux.size < 8:
        return None
    rms = librosa.feature.rms(y=mono, hop_length=1024)[0]
    rms = np.pad(rms, (0, max(0, flux.size - rms.size)))

    # picos de novedad sobre mediana suavizada por ventana amplia
    smooth = librosa.util.peak_pick(flux, pre_max=16, post_max=16, pre_avg=40, post_avg=40, delta=0.5, wait=32)
    edges = _merge_close(sorted(int(x) for x in smooth), min_gap_frames=20)
    # bordes estrictamente crecientes: 0 … fin (evita segmentos de duración 0)
    bounds = [0] + [e for e in edges if 0 < e < len(flux) - 1] + [len(flux) - 1]
    bounds = sorted(set(bounds))
    if len(bounds) < 2:
        return None
    times = librosa.frames_to_time(np.array(bounds), sr=sr, hop_length=1024)

    seg_energy = [float(rms[bounds[i] : bounds[i + 1]].mean()) if bounds[i + 1] > bounds[i] else 0.0 for i in range(len(bounds) - 1)]
    n = len(seg_energy)
    hi = max(seg_energy)
    lo = min(seg_energy)

    out: list[dict] = []
    for i in range(n):
        e = seg_energy[i]
        norm = (e - lo) / (hi - lo + 1e-9) if hi > lo else 0.5
        if n == 1:
            label = "verse"
        elif i == 0 and norm < 0.45:
            label = "intro"
        elif i == n - 1 and norm < 0.45:
            label = "outro"
        elif norm > 0.7:
            label = "chorus"
        elif e > (lo + hi) / 2:
            label = "verse"
        else:
            label = "bridge"
        dur = float(times[i + 1] - times[i])
        out.append(
            {
                "t": round(float(times[i]), 3),
                "dur": round(dur, 3),
                "label": label,
                "confidence": round(0.5 + 0.4 * abs(norm - 0.5), 3),
                "approximate": True,
            }
        )
    return out


def _merge_close(peaks: list[int], min_gap_frames: int) -> list[int]:
    if not peaks:
        return peaks
    keep = [peaks[0]]
    for p in peaks[1:]:
        if p - keep[-1] >= min_gap_frames:
            keep.append(p)
    return keep


# --------------------------------------------------------------------------
# Ánimo (mood)
# --------------------------------------------------------------------------


def analyze_mood(mono: np.ndarray, sr: int, *, bpm: float, lufs: float, mode: str, tempo_conf: float) -> list[dict]:
    import librosa

    rms = librosa.feature.rms(y=mono)[0]
    energy = float(np.sqrt(np.mean(rms**2)))
    centroid = librosa.feature.spectral_centroid(y=mono, sr=sr)[0]
    cent = float(np.mean(centroid))
    loud = lufs if lufs is not None else -20.0

    tags: list[tuple[str, float]] = []
    if bpm >= 128 and energy > 0.05:
        tags.append(("energetic", 0.7))
    if bpm >= 112 and tempo_conf > 0.5:
        tags.append(("danceable", 0.6))
    if bpm < 100 and energy < 0.04:
        tags.append(("calm", 0.6))
    if mode == "minor" and bpm < 112 and loud < -12.0:
        tags.append(("melancholic", 0.55))
    if loud < -16.0 and cent < 2500:
        tags.append(("dreamy", 0.5))
    if loud > -8.0 and energy > 0.08:
        tags.append(("aggressive", 0.55))
    if not tags:
        tags.append(("neutral", 0.4))
    return [{"label": label, "confidence": round(c, 2)} for label, c in tags[:3]]


MAX_ANALYSIS_S = 300.0


def analyze_v2(
    mono: np.ndarray,
    sr: int,
    *,
    bpm: float,
    tempo_conf: float,
    beats_s: list[float],
    tonic_idx: int,
    mode: str,
    lufs: float | None,
) -> dict:
    """Compás, acordes, secciones y ánimo.

    El análisis estructural (acordes/secciones) se limita a los primeros
    `MAX_ANALYSIS_S` segundos para acotar el coste en pistas largas; el compás y
    el ánimo se calculan sobre la señal completa. Se registra en
    `engine.analyzed_s` para que la UI/documentación sea honesta.
    """
    total_s = len(mono) / sr if sr else 0.0
    head = mono
    beats_head = beats_s
    truncated = False
    if total_s > MAX_ANALYSIS_S:
        head = mono[: int(MAX_ANALYSIS_S * sr)]
        beats_head = [b for b in beats_s if b <= MAX_ANALYSIS_S]
        truncated = True

    time_sig = detect_time_signature(mono, sr, beats_s, bpm)
    chords = detect_chords(head, sr, beats_head, tonic_idx, mode)
    sections = detect_sections(head, sr)
    mood = analyze_mood(mono, sr, bpm=bpm, lufs=lufs if lufs is not None else -20.0,
                        mode=mode, tempo_conf=tempo_conf)
    return {
        "time_signature": time_sig,
        "chords": chords,
        "sections": sections,
        "mood": mood,
        "engine": "app.analysis.v2",
        "analyzed_s": round(min(total_s, MAX_ANALYSIS_S), 1),
        "truncated": truncated,
    }