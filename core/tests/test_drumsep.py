import numpy as np

from app.audio.utils import decode_to_mono
from app.engines.dsp_drumsep import DspDrumsepEngine

SR = 44100


def _drum_mix() -> np.ndarray:
    dur = 2.0
    out = np.zeros(int(SR * dur), dtype=np.float32)
    beat = 0.5
    rng = np.random.default_rng(1)
    n = int(SR * 0.3)
    for i in range(int(dur / beat)):
        s = int(i * beat * SR)
        env = np.exp(-np.arange(n) / SR * 30)
        # kick: seno 60 Hz
        out[s : s + n] += (np.sin(2 * np.pi * 60 * np.arange(n) / SR) * 0.9 * env).astype(np.float32)
        # snare: ruido con banda 200-400 Hz
        sn = rng.normal(0, 0.4, n).astype(np.float32)
        t = np.arange(n) / SR
        sn *= np.sin(2 * np.pi * 300 * t)
        out[s : s + n] += (sn * env).astype(np.float32)
        # hats: ruido 8-12 kHz
        h = rng.normal(0, 0.3, n).astype(np.float32) * np.sin(2 * np.pi * 10000 * t)
        out[s : s + n] += (h * env).astype(np.float32)
    return np.clip(out, -1, 1)


def _band_energy(x: np.ndarray, lo: float, hi: float) -> float:
    X = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    band = (freqs >= lo) & (freqs < hi)
    return float(np.sum(X[band] ** 2))


def test_drumsep_bands(tmp_path):
    from app.audio.utils import write_audio

    mix = _drum_mix()
    src = tmp_path / "drums.wav"
    write_audio(src, np.stack([mix, mix]), SR)

    engine = DspDrumsepEngine()
    out = engine.separate(src, tmp_path / "stems", model_id=None, stems=None, options={"sample_rate": SR}, on_progress=lambda p, m: None, cancel_flag=None)
    assert set(out) == {"kick", "snare", "toms", "hats"}

    kick = decode_to_mono(out["kick"], sr=SR)
    hats = decode_to_mono(out["hats"], sr=SR)
    snare = decode_to_mono(out["snare"], sr=SR)

    # kick domina energía baja; su parte alta es residual
    assert _band_energy(kick, 40, 130) > 3 * _band_energy(kick, 4000, 12000)
    # hats domina alta
    assert _band_energy(hats, 6000, 14000) > 3 * _band_energy(hats, 40, 130)
    # snare domina su banda media
    assert _band_energy(snare, 130, 900) > _band_energy(snare, 6000, 14000)


def test_drumsep_sums_close_to_input(tmp_path):
    from app.audio.utils import write_audio

    mix = _drum_mix()
    src = tmp_path / "drums.wav"
    write_audio(src, np.stack([mix, mix]), SR)
    engine = DspDrumsepEngine()
    out = engine.separate(src, tmp_path / "stems", model_id=None, stems=None, options={"sample_rate": SR}, on_progress=lambda p, m: None, cancel_flag=None)
    total = sum(decode_to_mono(p, sr=SR) for p in out.values())
    # correlación con la entrada (las máscaras son complementarias salvo solapes de banda)
    num = float(np.dot(total, mix))
    den = float(np.linalg.norm(total) * np.linalg.norm(mix))
    assert num / den > 0.5
