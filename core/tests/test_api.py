import json
import shutil
import tempfile
from pathlib import Path

from conftest import FIXTURES
from fastapi.testclient import TestClient

from app.core.state import AppState
from app.jobs.manager import JobManager
from app.storage.store import Store


def _app_and_client():
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_api_"))
    store = Store(tmp / "sqlite.db")
    mgr = JobManager(store, tmp)
    state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
    state.manager = mgr
    app = create_app(state)
    client = TestClient(app)
    return client, mgr, tmp


def test_health_and_engines():
    client, _mgr, tmp = _app_and_client()
    try:
        with client:
            r = client.get("/healthz")
            assert r.status_code == 200
            r = client.get("/api/presets")
            assert r.status_code == 200
            ids = [p["id"] for p in r.json()]
            assert "dsp" in ids
            r = client.get("/api/engines")
            assert "dsp_hpss" in r.json()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_upload_and_job_flow():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            data = (FIXTURES / "click_120.wav").read_bytes()
            r = client.post(
                "/api/jobs",
                files={"file": ("click_120.wav", data, "audio/wav")},
                data={"preset": "dsp", "options_json": '{"engine": "dsp_hpss"}'},
            )
            assert r.status_code == 200, r.text
            job_id = r.json()["job_id"]
            assert mgr._loop is not None
            # esperar a que termine
            import asyncio

            async def wait():
                for _ in range(300):
                    await asyncio.sleep(0.05)
                    j = mgr.store.get_job(job_id)
                    if j["state"] in ("done", "error", "cancelled"):
                        return j
                return j

            job = asyncio.run(wait())
            assert job["state"] == "done", (job["state"], job.get("error_code"))
            r = client.get(f"/api/jobs/{job_id}")
            assert r.json()["state"] == "done"
            r = client.get(f"/api/jobs/{job_id}/analysis")
            a = r.json()
            assert abs(a["tempo"]["bpm"] - 120.0) <= 1.0
            assert a["key"]["tonic"] and a["key"]["camelot"]
            r = client.get(f"/api/jobs/{job_id}/download.zip")
            assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
            r = client.get(f"/api/jobs/{job_id}/stems/melodic.wav")
            assert r.status_code == 200
            r = client.get(f"/api/jobs/{job_id}/stems/melodic.wav", headers={"Range": "bytes=0-199"})
            assert r.status_code == 206
            assert len(r.content) == 200
            assert r.headers["accept-ranges"] == "bytes"
            r = client.get(f"/api/jobs/{job_id}/peaks/melodic")
            assert r.status_code == 200 and r.json()["peaks"]
            r = client.delete(f"/api/jobs/{job_id}")
            assert r.status_code == 200
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_multi_upload_rf01():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            d = (FIXTURES / "click_90.wav").read_bytes()
            r = client.post(
                "/api/jobs",
                files=[
                    ("files", ("click_90.wav", d, "audio/wav")),
                    ("files", ("click_140.wav", (FIXTURES / "click_140.wav").read_bytes(), "audio/wav")),
                ],
                data={"preset": "dsp", "options_json": json.dumps({"engine": "dsp_hpss"})},
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["count"] == 2 and len(body["job_ids"]) == 2
            import asyncio

            async def wait_all(ids):
                for _ in range(600):
                    await asyncio.sleep(0.05)
                    states = [mgr.store.get_job(i)["state"] for i in ids]
                    if all(s in ("done", "error", "cancelled") for s in states):
                        return states
                return [mgr.store.get_job(i)["state"] for i in ids]

            states = asyncio.run(wait_all(body["job_ids"]))
            assert states == ["done", "done"], states
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_output_formats(tmp_path):
    import numpy as np

    from app.engines import registry
    from app.engines.base import SeparationEngine

    class FakeEngine(SeparationEngine):
        id = "fake_fmt"
        requires_ai = False

        def is_available(self, model_id=None) -> bool:
            return True

        def supported_stems(self, model_id=None) -> list[str]:
            return ["melodic", "percussive"]

        def separate(self, audio_path, out_dir, *, model_id=None, stems=None,
                     options=None, on_progress=lambda p, m: None, cancel_flag=None):
            options = options or {}
            sr = int(options.get("sample_rate", 44100))
            from app.audio import utils as u

            mono = u.decode_to_mono(audio_path, sr=44100).astype(np.float32)
            stereo = np.stack([mono, mono])
            fmt = str(options.get("fmt", "wav"))
            out_dir.mkdir(parents=True, exist_ok=True)
            target = stems or self.supported_stems()
            out = {}
            for name in target:
                p = out_dir / f"{name}.{fmt}"
                u.write_audio(p, stereo, sr, fmt=fmt, bit_depth=int(options.get("bit_depth", 24)))
                out[name] = p
            return out

    registry._ENGINES.insert(0, FakeEngine())
    try:
        for fmt, ext in (("flac", ".flac"), ("mp3", ".mp3")):
            client, mgr, tmp = _app_and_client()
            try:
                with client:
                    options = {"engine": "fake_fmt", "output": {"format": fmt}}
                    job_id, job = _create_and_wait_done(client, mgr, "click_120.wav",
                                                        options_json=json.dumps(options))
                    assert job["state"] == "done", job.get("error_code")
                    stems = mgr.store.list_stems(job_id)
                    assert {s["name"]: s["format"] for s in stems} == {"melodic": fmt, "percussive": fmt}
                    r = client.get(f"/api/jobs/{job_id}/stems/melodic.{ext}")
                    assert r.status_code == 200
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        registry._ENGINES.pop(0)


def _create_and_wait_done(client, mgr, name: str, options_json: str = '{"engine": "dsp_hpss"}'):
    """Sube un archivo y espera a que el job termine. Devuelve job_id."""
    import asyncio

    data = (FIXTURES / name).read_bytes()
    r = client.post(
        "/api/jobs",
        files={"file": (name, data, "audio/wav")},
        data={"preset": "dsp", "options_json": options_json},
    )
    assert r.status_code == 200, r.text
    job_id = r.json()["job_id"]

    async def wait():
        for _ in range(600):
            await asyncio.sleep(0.05)
            j = mgr.store.get_job(job_id)
            if j["state"] in ("done", "error", "cancelled"):
                return j
        return mgr.store.get_job(job_id)

    return job_id, asyncio.run(wait())


def test_patch_analysis_recomputes_camelot():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            job_id, job = _create_and_wait_done(client, mgr, "click_120.wav")
            assert job["state"] == "done", job.get("error_code")
            r = client.patch(f"/api/jobs/{job_id}/analysis", json={"bpm": 128, "tonic": "F", "mode": "major"})
            assert r.status_code == 200, r.text
            a = r.json()
            assert a["tempo"]["bpm"] == 128.0
            assert a["key"]["tonic"] == "F"
            assert a["key"]["camelot"] == "7B"
            r = client.patch(f"/api/jobs/{job_id}/analysis", json={"tonic": "H"})
            assert r.status_code == 400
            import sqlite3

            conn = sqlite3.connect(mgr.store.db_path)
            edited = conn.execute("SELECT edited_by_user FROM analysis WHERE job_id=?", (job_id,)).fetchone()[0]
            conn.close()
            assert edited == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)