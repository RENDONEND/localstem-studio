import numpy as np

from app.analysis import v2
from app.analysis.music import analyze_tempo
from app.audio.utils import write_audio

SR = 22050


def _clicks(beats_s: list[float], amp_by_beat: dict[int, float], dur: float) -> np.ndarray:
    out = np.zeros(int(SR * dur), dtype=np.float32)
    n = int(0.04 * SR)
    win = np.hanning(n)
    for i, t in enumerate(beats_s):
        a = amp_by_beat.get(i % 4, 0.2)
        start = int(t * SR)
        if start + n > len(out):
            break
        out[start : start + n] += (win * a * 0.8).astype(np.float32)
    return out


def _notes(freqs: list[list[float]], bpm: float, dur: float, with_clicks: bool = False) -> np.ndarray:
    """Cada elemento de freqs es un compás de 4 beats con sus notas (una por
    beat,slots vacíos = 0.0)."""
    out = np.zeros(int(SR * dur), dtype=np.float32)
    beat = 60.0 / bpm
    bar = 4 * beat
    if with_clicks:
        n = int(0.02 * SR)
        win = np.hanning(n)
        for b in range(int(dur / beat)):
            start = int(b * beat * SR)
            if start + n > len(out):
                break
            out[start : start + n] += (win * 0.12).astype(np.float32)
    for b, fset in enumerate(freqs):
        for i, f in enumerate(fset):
            if not f:
                continue
            start = int((b * bar + i * beat) * SR)
            if start >= len(out):
                continue
            n = int(0.9 * beat * SR)
            n = min(n, len(out) - start)
            t = np.arange(n) / SR
            env = np.exp(-t * 6)
            out[start : start + n] += (np.sin(2 * np.pi * f * t) * 0.4 * env).astype(np.float32)
    return out


def _grid(bpm: float, n: int) -> list[float]:
    return [i * 60.0 / bpm for i in range(n)]


def test_time_signature_4_4():
    bpm = 120.0
    beats = _grid(bpm, 48)
    mono = _clicks(beats, {0: 1.0}, dur=24)
    tempo = analyze_tempo(mono, SR)
    assert v2.detect_time_signature(mono, SR, _grid(tempo["bpm"], 48), tempo["bpm"]) == "4/4"


def test_time_signature_indecisive_ok():
    mono = np.random.default_rng(0).uniform(0, 0.3, int(4 * SR)).astype(np.float32)
    tempo = analyze_tempo(mono, SR)
    sig = v2.detect_time_signature(mono, SR, tempo["beats_s"], tempo["bpm"])
    assert sig in (None, "4/4", "3/4")


def _tone(freq: float, dur: float, amp: float = 1.0) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    return (np.sin(2 * np.pi * freq * t) * amp).astype(np.float32)


def test_chords_c_major_progression():
    bpm = 120.0
    beat = 60.0 / bpm
    c4, e4, g4, f4, a4 = 261.63, 329.63, 392.0, 349.23, 440.0
    freqs = [
        [c4, e4, g4, 0.0],  # C
        [c4, e4, g4, 0.0],  # C
        [f4, a4, c4, 0.0],  # F (F-A-C)
        [g4, 0.0, 0.0, 0.0],  # G
    ]
    dur = 4 * 4 * beat
    mono = _notes(freqs, bpm, dur=dur, with_clicks=True)
    tempo = analyze_tempo(mono, SR)
    grid = _grid(tempo["bpm"], 17)
    chords = v2.detect_chords(mono, SR, grid, 0, "major")
    assert chords is not None
    labels = [c["label"] for c in chords]
    assert labels[0] == "C"
    assert "F" in labels
    assert all(c["approximate"] for c in chords)
    assert chords[0]["dur"] > 0


def test_sections_shape():
    mono = np.concatenate(
        [
            _tone(523.0, 2, 0.2),  # intro suave
            _tone(392.0, 2, 0.45),  # estrofa
            _tone(392.0, 2, 1.0) + _tone(494.0, 2, 0.8) + _tone(587.0, 2, 0.8),  # coro fuerte
            _tone(523.0, 2, 0.15),  # outro
            np.zeros(int(SR), dtype=np.float32),
        ]
    ).astype(np.float32)
    sec = v2.detect_sections(mono, SR)
    assert sec is not None
    assert all(s["label"] in ("intro", "verse", "chorus", "bridge", "outro") for s in sec)
    assert len(sec) >= 2
    times = [s["t"] for s in sec]
    assert times == sorted(times)
    assert all(s["approximate"] for s in sec)
    assert "chorus" in {s["label"] for s in sec}


def test_mood_deterministic_and_tags():
    bpm = 140.0
    beats = [i * 60.0 / bpm for i in range(24)]
    loud = _clicks(beats, {k: 0.9 for k in range(4)}, dur=10) * 3.0 + _tone(220.0, 10, 0.6)
    m1 = v2.analyze_mood(loud, SR, bpm=140.0, lufs=-4.0, mode="major", tempo_conf=0.9)
    tags1 = {x["label"] for x in m1}
    assert "energetic" in tags1 or "aggressive" in tags1
    m2 = v2.analyze_mood(loud, SR, bpm=140.0, lufs=-4.0, mode="major", tempo_conf=0.9)
    assert m1 == m2  # determinista
    calm = _clicks([60.0 / 90.0 * i for i in range(20)], {k: 0.1 for k in range(4)}, dur=8) * 0.05
    tags3 = {x["label"] for x in v2.analyze_mood(calm, SR, bpm=90.0, lufs=-24.0, mode="minor", tempo_conf=0.4)}
    assert "calm" in tags3 or "melancholic" in tags3


def test_analyze_v2_no_nan_on_real_fixture():
    """Un NaN en el análisis rompería el JSON de la API (500)."""
    import json
    import math
    from pathlib import Path

    from conftest import FIXTURES

    from app.analysis.runner import analyze_file

    a = analyze_file(Path(FIXTURES) / "Cmaj.wav", sr=22050)
    json.dumps(a, allow_nan=False)  # lanza si queda algún NaN/Inf

    def walk(o):
        if isinstance(o, float):
            assert math.isfinite(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(a)
    for s in a["sections"] or []:
        assert s["dur"] > 0


def test_analyze_v2_aggregation(tmp_path):
    from app.analysis.runner import analyze_file

    bpm = 120.0
    beat = 60.0 / bpm
    freqs = [
        [261.63, 329.63, 392.0, 0.0],
        [261.63, 329.63, 392.0, 0.0],
        [349.23, 440.0, 523.25, 0.0],
        [261.63, 329.63, 392.0, 0.0],
    ]
    mono = _notes(freqs, bpm, dur=4 * 4 * beat, with_clicks=True)
    p = tmp_path / "v2.wav"
    write_audio(p, np.stack([mono, mono]), SR)
    a = analyze_file(p, sr=SR)
    assert a["schema_version"] == 2
    assert a["chords"] is not None
    assert isinstance(a["sections"], list)
    assert isinstance(a["mood"], list)
    assert a["engine_versions"]["analysis_v2"]