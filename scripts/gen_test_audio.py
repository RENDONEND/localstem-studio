#!/usr/bin/env python3
"""Genera audio sintético para pruebas: click tracks a BPM conocido y
tonalidades conocidas (acordes/arpegios). Música propia, sin copyright.

Uso:
  gen_test_audio.py --bpm 120 --key A --mode minor --out /tmp/click_120.wav
  gen_test_audio.py --all --dir /tmp/fixtures
"""

from __future__ import annotations

import argparse
import wave
from pathlib import Path

import numpy as np

SR = 44100
NOTE_FREQ = {
    "C": 261.63, "C#": 277.18, "D": 293.66, "D#": 311.13, "E": 329.63,
    "F": 349.23, "F#": 369.99, "G": 392.0, "G#": 415.3, "A": 440.0,
    "A#": 466.16, "B": 493.88,
}
MAJOR_INT = [0, 2, 4, 5, 7, 9, 11]
MINOR_INT = [0, 2, 3, 5, 7, 8, 10]


def click(bpm: float, dur_s: float) -> np.ndarray:
    beat = 60.0 / bpm
    nbeats = int(dur_s / beat)
    out = np.zeros(int(SR * dur_s))
    for i in range(nbeats):
        start = int(i * beat * SR)
        if start + SR // 10 > len(out):
            break
        out[start : start + SR // 10] += np.hanning(SR // 10) * 0.9
    return out


def arpeggio(tonic: str, mode: str, bpm: float, dur_s: float) -> np.ndarray:
    root = NOTE_FREQ[tonic]
    intervals = [0, 3, 7] if mode == "minor" else [0, 4, 7]
    notes = [root * 2 ** (iv / 12.0) for iv in intervals]
    beat = 60.0 / bpm
    n = int(dur_s / (beat / 2.0))
    out = np.zeros(int(SR * dur_s))
    for i in range(n):
        f = notes[i % len(notes)]
        start = int(i * (beat / 2.0) * SR)
        if start >= len(out):
            break
        seg = np.sin(2 * np.pi * f * np.arange(SR // 8) / SR) * np.hanning(SR // 8) * 0.5
        end = min(start + SR // 8, len(out))
        out[start:end] += seg[: end - start]
    pedal = np.sin(2 * np.pi * (root / 2) * np.arange(len(out)) / SR) * 0.35
    return out + pedal


def write(path: Path, data: np.ndarray) -> None:
    data = np.clip(data, -1, 1)
    pcm = (data * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"wrote {path} ({len(data)/SR:.1f}s, {SR}Hz)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bpm", type=float, default=120)
    ap.add_argument("--key", default="A")
    ap.add_argument("--mode", default="minor", choices=["major", "minor"])
    ap.add_argument("--dur", type=float, default=12.0)
    ap.add_argument("--out", required=False)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dir", default="/tmp/fixtures")
    args = ap.parse_args()

    if args.all:
        d = Path(args.dir)
        d.mkdir(parents=True, exist_ok=True)
        for bpm in (60, 90, 120, 128, 140, 174):
            write(d / f"click_{int(bpm)}.wav", click(bpm, 12))
        for key in ("A", "C", "E", "G"):
            write(d / f"{key}min.wav", arpeggio(key, "minor", 120, 12))
            write(d / f"{key}maj.wav", arpeggio(key, "major", 120, 12))
        return

    mix = click(args.bpm, args.dur) + arpeggio(args.key, args.mode, args.bpm, args.dur) * 0.5
    write(Path(args.out or f"/tmp/click_{int(args.bpm)}_{args.key}{args.mode[0]}.wav"), mix)


if __name__ == "__main__":
    main()