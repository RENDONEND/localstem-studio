from pathlib import Path

import numpy as np

from app.audio.mix import equal_power_gains, mix_stems, rubberband_cmd
from app.audio.utils import decode_stereo, write_audio


def _make_stem(path, amp=0.1, freq=440.0, sr=44100, dur=0.25):
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    tone = (np.sin(2 * np.pi * freq * t) * amp).astype(np.float32)
    stereo = np.stack([tone, tone])
    write_audio(path, stereo, sr)
    return path


def _tmp(tmp_path, name):
    return tmp_path / name


def test_equal_power_gains():
    assert equal_power_gains(0.0) == (np.cos(np.pi / 4), np.sin(np.pi / 4))
    gl, gr = equal_power_gains(0.0)
    assert abs(gl - gr) < 1e-9 and abs(gl - 0.7071) < 1e-3
    assert equal_power_gains(-1.0) == (1.0, 0.0)
    assert equal_power_gains(1.0) == (0.0, 1.0)
    assert equal_power_gains(-2.0) == (1.0, 0.0)  # clamp


def test_rubberband_cmd():
    cmd = rubberband_cmd(Path("in.wav"), Path("out.wav"), tempo=1.0, pitch=0)
    assert cmd == ["rubberband", "-q", "in.wav", "out.wav"]
    cmd = rubberband_cmd(Path("in.wav"), Path("out.wav"), tempo=1.5, pitch=2)
    # -T (tempo ratio) no -t (stretch): tempo 1.5 => 2/3 de duración
    assert "-T" in cmd and "1.500000" in cmd and "-p" in cmd and "2" in cmd


def test_mix_sums_gains(tmp_path):
    a = _make_stem(_tmp(tmp_path, "a.wav"), amp=0.1)
    b = _make_stem(_tmp(tmp_path, "b.wav"), amp=0.1, freq=440.0)
    out = _tmp(tmp_path, "mix.wav")
    mix_stems([(a, {"pan": 0.0}), (b, {"pan": 0.0})], out)
    x = decode_stereo(out)
    # coherentes misma fase: 2 x (amp * pan0(0.7071)) por canal
    peak = float(np.max(np.abs(x)))
    assert abs(peak - 0.1414) < 1e-3


def test_mix_gain_clamped_and_mute(tmp_path):
    a = _make_stem(_tmp(tmp_path, "a.wav"), amp=0.1)
    b = _make_stem(_tmp(tmp_path, "b.wav"), amp=0.1, freq=880.0)
    out = _tmp(tmp_path, "mix.wav")
    # gain fuera de rango se recorta a 4.0; b muteado queda a silencio
    mix_stems([(a, {"gain": 99.0}), (b, {"mute": True})], out)
    x = decode_stereo(out)
    peak = float(np.max(np.abs(x)))
    assert abs(peak - (0.1 * 0.7071 * 4.0)) < 1e-3


def test_mix_solo_overrides(tmp_path):
    a = _make_stem(_tmp(tmp_path, "a.wav"), amp=0.1)
    b = _make_stem(_tmp(tmp_path, "b.wav"), amp=0.1, freq=880.0)
    out = _tmp(tmp_path, "mix.wav")
    # b en solo: se oyen solo los solos, aunque 'a' tenga ganancia
    mix_stems([(a, {"gain": 2.0}), (b, {"solo": True, "gain": 1.0})], out)
    x = decode_stereo(out)
    peak = float(np.max(np.abs(x)))
    assert abs(peak - (0.1 * 0.7071)) < 1e-3


def test_mix_pan_left(tmp_path):
    a = _make_stem(_tmp(tmp_path, "a.wav"), amp=0.1)
    out = _tmp(tmp_path, "mix.wav")
    mix_stems([(a, {"pan": -1.0})], out)
    x = decode_stereo(out)
    assert abs(float(np.max(np.abs(x[0]))) - 0.1) < 1e-4
    assert float(np.max(np.abs(x[1]))) < 1e-4


def test_mix_empty_raises(tmp_path):
    try:
        mix_stems([], _tmp(tmp_path, "mix.wav"))
        assert False, "debería fallar"
    except ValueError as e:
        assert "sin stems" in str(e)