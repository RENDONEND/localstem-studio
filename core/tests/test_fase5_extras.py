import numpy as np

SR = 44100


def _band(x: np.ndarray, lo: float, hi: float) -> float:
    X = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = (f >= lo) & (f < hi)
    return float(np.sum(X[m] ** 2))


def _tone(freq: float, dur: float, amp: float = 1.0) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    return (np.sin(2 * np.pi * freq * t) * amp).astype(np.float32)


def _noise(dur: float, lo: float, hi: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    spec = np.zeros(n // 2 + 1, dtype=complex)
    f = np.fft.rfftfreq(n, 1 / SR)
    band = (f >= lo) & (f < hi)
    spec[band] = rng.normal(0, 1, int(band.sum())) + 1j * rng.normal(0, 1, int(band.sum()))
    return (np.fft.irfft(spec, n)).astype(np.float32) * 0.5


def test_lead_backing_split(tmp_path):
    from app.audio.utils import write_audio
    from app.engines.dsp_leadbacking import DspLeadBackingEngine

    dur = 2.0
    lead_tone = _tone(300.0, dur, 0.5)  # fundamental dentro de la banda vocal
    backing_pad = _tone(80.0, dur, 0.3)  # muy grave -> backing
    air = _noise(dur, 2500, 5000, seed=1)  # agudo/no armónico -> backing
    mix = np.clip(lead_tone + backing_pad + air * 0.2, -1, 1).astype(np.float32)
    src = tmp_path / "vocal.wav"
    write_audio(src, np.stack([mix, mix]), SR)

    out = DspLeadBackingEngine().separate(
        src, tmp_path / "stems", model_id=None, stems=None, options={"sample_rate": SR},
        on_progress=lambda p, m: None, cancel_flag=None,
    )
    assert set(out) == {"lead", "backing"}

    from app.audio.utils import decode_to_mono

    lead = decode_to_mono(out["lead"], sr=SR)
    backing = decode_to_mono(out["backing"], sr=SR)
    # la melodía (300 Hz) va a lead
    assert _band(lead, 250, 400) > 5 * _band(lead, 60, 120)
    # el pad grave se queda en backing
    assert _band(backing, 60, 120) > 5 * _band(lead, 60, 120)
    # lead + backing reconstruyen la entrada (correlación alta)
    tot = lead + backing
    num = float(np.dot(tot, mix))
    den = float(np.linalg.norm(tot) * np.linalg.norm(mix))
    assert num / den > 0.7


def test_preprocess_normalizes_and_removes_dc(tmp_path):
    from app.audio.preprocess import preprocess_audio
    from app.audio.utils import decode_to_mono, write_audio

    sr = SR
    t = np.arange(int(sr * 1.0)) / sr
    quiet = (0.05 * np.sin(2 * np.pi * 440 * t) + 0.1).astype(np.float32)  # DC offset 0.1, pico 0.15
    src = tmp_path / "in.wav"
    write_audio(src, np.stack([quiet, quiet]), sr)

    dst = tmp_path / "out" / "in.wav"
    meta = preprocess_audio(src, dst, sample_rate=sr, peak_dbfs=-1.0)
    assert dst.exists()
    assert abs(meta["peak_after"] - 10 ** (-1.0 / 20.0)) < 1e-2
    assert meta["gain_db"] > 0
    out = decode_to_mono(dst, sr=sr)
    assert abs(float(np.mean(out))) < 0.02  # DC eliminado


def test_ensemble_averages_shared_stems(tmp_path, monkeypatch):
    from app.audio.utils import decode_to_mono, write_audio
    from app.engines import registry
    from app.engines.ensemble import EnsembleEngine, parse_members

    assert parse_members(None) == [("demucs_native", "htdemucs"), ("demucs_native", "htdemucs_6s")]
    assert parse_members(["demucs_native:htdemucs"]) == [("demucs_native", "htdemucs")]

    class FakeEngine:
        def __init__(self, amp):
            self.amp = amp
            self.id = "fake"

        def is_available(self, model_id=None):
            return True

        def separate(self, audio_path, out_dir, *, model_id=None, stems=None, options=None, on_progress=lambda p, m: None, cancel_flag=None):
            n = int(SR * 0.2)
            t = np.arange(n) / SR
            tone = (self.amp * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
            out_dir.mkdir(parents=True, exist_ok=True)
            paths = {}
            for name in ("vocals", "drums", "guitar"):
                p = out_dir / f"{name}.wav"
                write_audio(p, np.stack([tone, tone]), SR)
                paths[name] = p
            on_progress(1.0, "ok")
            return paths

    amps = {"htdemucs": 1.0, "htdemucs_6s": 0.5}
    by_engine = {"a": "htdemucs", "b": "htdemucs_6s"}
    monkeypatch.setattr(registry, "get_engine", lambda eid: FakeEngine(amps[by_engine[eid]]))

    src = tmp_path / "in.wav"
    write_audio(src, np.zeros((2, 100), dtype=np.float32), SR)
    out = EnsembleEngine().separate(
        src, tmp_path / "stems", model_id=None, stems=None,
        options={"sample_rate": SR, "members": ["a:htdemucs", "b:htdemucs_6s"]},
        on_progress=lambda p, m: None, cancel_flag=None,
    )
    # solo los stems comunes a 2+ miembros (guitar solo aparece en un miembro)
    assert set(out) == {"vocals", "drums"}
    lead = decode_to_mono(out["vocals"], sr=SR)
    assert abs(float(np.max(np.abs(lead))) - 0.75) < 0.05  # (1.0 + 0.5) / 2  # (1.0 + 0.5) / 2
    assert not (tmp_path / "stems" / ".ensemble").exists()  # temporales limpiados
