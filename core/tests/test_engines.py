from pathlib import Path

import numpy as np
import soundfile as sf
from conftest import FIXTURES

from app.audio import utils
from app.engines import registry
from app.engines.dsp_hpss import DspHpssEngine
from app.engines.dsp_midside import DspMidSideEngine

SAMPLE = FIXTURES / "click_120.wav"


def _read(path: Path) -> np.ndarray:
    data, _sr = sf.read(path, dtype="float32")
    return np.asarray(data)


def test_engine_contract():
    out = registry.all_available()
    assert "dsp_hpss" in out and out["dsp_hpss"]["available"]
    assert "dsp_midside" in out
    presets = registry.presets()
    dsp = next(p for p in presets if p["id"] == "dsp")
    assert dsp["available"] and not dsp["requires_ai"]


def test_hpss_separates(tmp_path):
    eng = DspHpssEngine()
    result = eng.separate(SAMPLE, tmp_path, model_id=None, stems=["melodic", "percussive"], options={})
    assert set(result) == {"melodic", "percussive"}
    mel = _read(result["melodic"])
    per = _read(result["percussive"])
    assert mel.shape == per.shape
    assert len(mel) > 0


def test_midside_separates(tmp_path):
    eng = DspMidSideEngine()
    result = eng.separate(SAMPLE, tmp_path, model_id=None, stems=["instrumental", "vocals"], options={})
    assert set(result) == {"instrumental", "vocals"}


def test_sum_reconstruction(tmp_path):
    """La suma melódico+percusivo reconstruye la mezcla original (headroom fijo)."""
    from app.audio import utils as u

    mono = u.decode_to_mono(SAMPLE, 44100).astype(float)

    eng = DspHpssEngine()
    result = eng.separate(SAMPLE, tmp_path, model_id=None, stems=["melodic", "percussive"], options={})
    mel = _read(result["melodic"])
    per = _read(result["percussive"])
    mel = mel.mean(axis=1).astype(float) if mel.ndim == 2 else mel.astype(float)
    per = per.mean(axis=1).astype(float) if per.ndim == 2 else per.astype(float)
    recon = (mel + per).astype(float)
    n = min(len(recon), len(mono))
    m = max(float(np.max(np.abs(mono[:n]))), 1e-9)
    rms_err = float(np.sqrt(np.mean(((recon[:n] - mono[:n]) / m) ** 2)))
    assert rms_err < 0.15, f"rms={rms_err:.4f}"


def test_peaks_and_zip(tmp_path):
    mono = utils.decode_to_mono(SAMPLE, 22050)
    peaks = utils.compute_peaks(mono, 22050)
    assert peaks["peaks"]
    assert peaks["peak"] > 0

    job_dir = tmp_path
    (job_dir / "stems").mkdir()
    (job_dir / "stems" / "melodic.wav").write_bytes(b"fake")
    z = utils.export_zip(job_dir, job_dir / "out.zip", {"k": "v"})
    assert z.exists() and z.stat().st_size > 0


def test_export_zip_naming_rf30(tmp_path):
    import zipfile

    from app.audio.utils import export_zip, folder_name

    analysis = {
        "source": {"filename": "Mi Cancion.mp3"},
        "tempo": {"bpm": 128.0},
        "key": {"tonic": "A", "mode": "minor"},
    }
    assert folder_name(analysis) == "Mi Cancion [128bpm, A minor]"

    job_dir = tmp_path
    stems = job_dir / "stems"
    stems.mkdir()
    (stems / "drums.wav").write_bytes(b"x")
    z = export_zip(job_dir, job_dir / "out.zip", analysis)
    names = zipfile.ZipFile(z).namelist()
    assert "Mi Cancion [128bpm, A minor]/drums.wav" in names
    assert "analysis.json" in names