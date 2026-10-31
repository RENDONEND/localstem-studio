"""Mezcla offline de stems (gain/pan/mute/solo) y *timeshift* de tempo/tono.

La mezcla es determinista y pura (numpy + soundfile); el tempo/tono se delega en
el binario `rubberband` (CLI), que debe estar instalado (Docker apt). La
construcción del comando está aislada en `rubberband_cmd` para poder testearla
sin binario.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from app.audio.utils import decode_stereo, write_audio

DEFAULT_SAMPLE_RATE = 44100
DEFAULT_BIT_DEPTH = 24
GAIN_MAX = 4.0


def rubberband_cmd(in_path: Path, out_path: Path, tempo: float = 1.0, pitch: int = 0) -> list[str]:
    """Comando rubberband offline.

    El CLI distingue `-t X` ("stretch to X times the duration") de `-T X`
    ("change tempo by multiple X" = -t 1/X). Nuestro `tempo` es un ratio de
    reproducción (2.0 = el doble de rápido → duración mitad), así que usamos
    `-T`. `pitch` en semitonos (`-p`, positivo sube)."""
    cmd = ["rubberband"]
    if abs(tempo - 1.0) > 1e-6:
        cmd += ["-T", f"{tempo:.6f}"]
    if pitch:
        cmd += ["-p", str(int(pitch))]
    cmd += ["-q", str(in_path), str(out_path)]
    return cmd


def apply_tempo_pitch(in_path: Path, out_path: Path, tempo: float = 1.0, pitch: int = 0) -> Path:
    """Aplica tempo y/o tono con rubberband (offline; preserva tono al cambiar
    tempo y tempo al cambiar tono). Devuelve `out_path`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(rubberband_cmd(in_path, out_path, tempo, pitch), capture_output=True, check=True)
    return Path(out_path)


def equal_power_gains(pan: float) -> tuple[float, float]:
    """Ganancias L/R para 'pan' en [-1, 1] con ley de potencia constante."""
    if pan <= -1.0:
        return 1.0, 0.0
    if pan >= 1.0:
        return 0.0, 1.0
    angle = (pan + 1.0) * (np.pi / 4.0)
    return float(np.cos(angle)), float(np.sin(angle))


def _gain_for(conf: dict, any_solo: bool) -> float:
    if any_solo:
        audible = bool(conf.get("solo"))
    else:
        audible = not conf.get("mute", False)
    if not audible:
        return 0.0
    return float(np.clip(float(conf.get("gain", 1.0)), 0.0, GAIN_MAX))


def mix_stems(
    stem_specs: list[tuple[Path, dict]],
    out_path: Path,
    *,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    bit_depth: int = DEFAULT_BIT_DEPTH,
) -> dict:
    """Mezcla stems en estéreo a `out_path` (wav).

    `stem_specs`: [(archivo, conf)] con claves opcionales `gain` (0..4),
    `pan` (-1..1), `mute`, `solo`. Regla de solo (igual que el cliente): si
    algún canal está en solo, solo se oyen los solos; si no, los `mute` se
    silencian. Devuelve metadatos (duración, formato, tamaño).
    """
    if not stem_specs:
        raise ValueError("sin stems para mezclar")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    any_solo = any(bool(spec.get("solo")) for _, spec in stem_specs)
    specs = [(Path(path), _gain_for(conf, any_solo), float(np.clip(float(conf.get("pan", 0.0)), -1.0, 1.0))) for path, conf in stem_specs]

    length = 0
    decoded: list[tuple[np.ndarray, float, float]] = []
    for path, gain, pan in specs:
        x = decode_stereo(path, sr=sample_rate)
        length = max(length, x.shape[1])
        decoded.append((x, gain, pan))
        del x

    mix = np.zeros((2, length), dtype=np.float32)
    for x, gain, pan in decoded:
        n = x.shape[1]
        if n == 0:
            continue
        gl, gr = equal_power_gains(pan)
        x0 = x[0] * gl * gain
        x1 = x[1] * gr * gain
        mix[0, :n] += x0
        mix[1, :n] += x1
        del x0, x1

    del decoded
    mix = np.clip(mix, -1.0, 1.0)
    write_audio(out_path, mix, sample_rate, fmt="wav", bit_depth=bit_depth)
    return {
        "duration_s": round(length / sample_rate, 3),
        "sample_rate": sample_rate,
        "channels": 2,
        "bit_depth": bit_depth,
        "size": out_path.stat().st_size,
    }