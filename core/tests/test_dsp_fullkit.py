import numpy as np

from app.audio.utils import decode_to_mono, write_audio
from app.engines.dsp_fullkit import DspFullKitEngine

SR = 44100


def _mix() -> np.ndarray:
    dur = 2.0
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    # bajo: 110 Hz
    bass = 0.7 * np.sin(2 * np.pi * 110 * t)
    # voz aproximada: barrido en banda vocal con envolvente lenta
    env = 0.5 * (1 + np.sin(2 * np.pi * 0.4 * t))
    voice = 0.5 * env * np.sin(2 * np.pi * (220 + 700 * t / dur) * t)
    # batería aproximada: golpes de ruido broadband
    drums = np.zeros(n)
    for s in range(0, n, int(SR * 0.5)):
        e = min(int(SR * 0.15), n - s)
        drums[s : s + e] = rng.normal(0, 0.5, e) * np.exp(-np.arange(e) / SR * 40)
    mix = bass + voice + drums + 0.05 * rng.normal(0, 0.1, n)
    return np.clip(mix, -1, 1)


def _band_energy(x: np.ndarray, lo: float, hi: float) -> float:
    X = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    band = (freqs >= lo) & (freqs < hi)
    return float(np.sum(X[band] ** 2))


def test_dsp_fullkit_stems(tmp_path):
    from app.audio.utils import write_audio

    mix = _mix()
    src = tmp_path / "mix.wav"
    write_audio(src, np.stack([mix, mix]), SR)

    engine = DspFullKitEngine()
    out = engine.separate(
        src,
        tmp_path / "stems",
        model_id=None,
        stems=None,
        options={"sample_rate": SR},
        on_progress=lambda p, m: None,
        cancel_flag=None,
    )
    assert set(out) == {"vocals", "drums", "bass", "other"}


def test_dsp_fullkit_sums_close_to_input(tmp_path):
    mix = _mix()
    src = tmp_path / "mix.wav"
    write_audio(src, np.stack([mix, mix]), SR)

    engine = DspFullKitEngine()
    out = engine.separate(
        src,
        tmp_path / "stems",
        model_id=None,
        stems=None,
        options={"sample_rate": SR},
        on_progress=lambda p, m: None,
        cancel_flag=None,
    )
    total = sum(decode_to_mono(p, sr=SR) for p in out.values())
    num = float(np.dot(total, mix))
    den = float(np.linalg.norm(total) * np.linalg.norm(mix))
    assert num / den > 0.7


def test_dsp_fullkit_bass_band(tmp_path):
    mix = _mix()
    src = tmp_path / "mix.wav"
    write_audio(src, np.stack([mix, mix]), SR)

    engine = DspFullKitEngine()
    out = engine.separate(
        src,
        tmp_path / "stems",
        model_id=None,
        stems=None,
        options={"sample_rate": SR},
        on_progress=lambda p, m: None,
        cancel_flag=None,
    )
    bass = decode_to_mono(out["bass"], sr=SR)
    assert _band_energy(bass, 60, 160) > _band_energy(bass, 1000, 4000)
