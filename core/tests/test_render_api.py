import shutil
import tempfile
import uuid
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.audio.utils import write_audio
from app.core.state import AppState
from app.jobs.manager import JobManager
from app.storage.store import Store


def _fake_done_job(store, tmp):
    """Job 'done' con 2 stems reales (wav) sin pipeline."""
    job_id = f"j_{uuid.uuid4().hex[:10]}"
    store.create_job(
        job_id=job_id,
        preset="dsp",
        options={"engine": "dsp_hpss"},
        title="click_120.wav",
    )
    store.update_job(job_id, state="done", stage="done", pct=100.0, error_code=None)
    job_dir = tmp / "jobs" / job_id
    stems_dir = job_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    sr = 44100
    t = np.linspace(0, 0.25, int(sr * 0.25), endpoint=False)
    for name, freq in (("melodic", 440.0), ("percussive", 880.0)):
        s = (np.sin(2 * np.pi * freq * t) * 0.1).astype(np.float32)
        path = stems_dir / f"{name}.wav"
        write_audio(path, np.stack([s, s]), sr)
        store.add_stem(
            stem_id=f"st_{uuid.uuid4().hex[:10]}",
            job_id=job_id,
            name=name,
            path=str(path),
            fmt="wav",
            size=path.stat().st_size,
            peak_path=None,
        )
    return job_id, job_dir


def test_render_mix_wav():
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_render_"))
    try:
        store = Store(tmp / "sqlite.db")
        mgr = JobManager(store, tmp)
        state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
        state.manager = mgr
        client = TestClient(create_app(state))
        with client:
            job_id, _ = _fake_done_job(store, tmp)
            body = {
                "stems": [
                    {"name": "melodic", "gain": 1.0, "pan": 0.0, "mute": False, "solo": False},
                    {"name": "percussive", "gain": 1.0, "pan": 0.0, "mute": False, "solo": False},
                ],
                "tempo": 1.0,
                "pitch": 0,
                "format": "wav",
            }
            r = client.post(f"/api/jobs/{job_id}/render", json=body)
            assert r.status_code == 200, r.text
            data = r.json()
            assert data["ok"] and data["format"] == "wav"
            assert data["filename"] == "mix.wav" and data["size"] > 0
            assert abs(data["duration_s"] - 0.25) <= 0.01
            g = client.get(data["url"])
            assert g.status_code == 200
            assert g.headers["content-type"].startswith("audio/wav")
            assert abs(len(g.content) - data["size"]) <= 4
            g = client.get(data["url"], headers={"Range": "bytes=0-99"})
            assert g.status_code == 206 and len(g.content) == 100
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_render_requires_done_and_known_stems():
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_render_"))
    try:
        store = Store(tmp / "sqlite.db")
        mgr = JobManager(store, tmp)
        state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
        state.manager = mgr
        client = TestClient(create_app(state))
        with client:
            job_id, _ = _fake_done_job(store, tmp)
            body = {"stems": [{"name": "nope"}], "tempo": 1.0, "pitch": 0}
            r = client.post(f"/api/jobs/{job_id}/render", json=body)
            assert r.status_code == 400
            # un id con formato válido pero inexistente -> 404;
            # un id con formato inválido (traversal) -> 400 (§10.3)
            r = client.get(f"/api/jobs/j_{'0' * 10}/render.wav")
            assert r.status_code == 404
            r = client.get("/api/jobs/..%2F..%2Fetc/render.wav")
            assert r.status_code in (400, 404)
            # job no terminado
            q = f"j_{uuid.uuid4().hex[:10]}"
            store.create_job(job_id=q, preset="dsp", options={}, title="x.wav")
            r = client.post(f"/api/jobs/{q}/render", json={"stems": [{"name": "a"}]})
            assert r.status_code == 409
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_render_rubberband_skipped_if_missing():
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_render_"))
    try:
        store = Store(tmp / "sqlite.db")
        mgr = JobManager(store, tmp)
        state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
        state.manager = mgr
        client = TestClient(create_app(state))
        with client:
            job_id, _ = _fake_done_job(store, tmp)
            body = {"stems": [{"name": "melodic", "gain": 1.0}], "tempo": 1.5, "pitch": 2}
            if shutil.which("rubberband"):
                r = client.post(f"/api/jobs/{job_id}/render", json=body)
                assert r.status_code == 200, r.text
            else:
                r = client.post(f"/api/jobs/{job_id}/render", json=body)
                assert r.status_code == 503
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def test_render_does_not_block_event_loop(monkeypatch):
    """El render es CPU puro: debe ejecutarse en el threadpool, no en el event
    loop (si no, la API/WS se congelan durante el render)."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    from app.api import jobs as jobs_api
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_block_"))
    try:
        store = Store(tmp / "sqlite.db")
        mgr = JobManager(store, tmp)
        state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
        state.manager = mgr
        client = TestClient(create_app(state))
        with client:
            job_id, _ = _fake_done_job(store, tmp)
            real = jobs_api.mix_stems

            def slow_mix(*a, **k):
                time.sleep(1.5)
                return real(*a, **k)

            monkeypatch.setattr(jobs_api, "mix_stems", slow_mix)
            body = {"stems": [{"name": "melodic", "gain": 1.0}], "tempo": 1.0, "pitch": 0}
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut = pool.submit(client.post, f"/api/jobs/{job_id}/render", json=body)
                time.sleep(0.4)  # el render sigue en curso
                t0 = time.perf_counter()
                r = client.get("/healthz")
                elapsed = time.perf_counter() - t0
                assert r.status_code == 200
                assert elapsed < 0.8, f"/healthz tardó {elapsed:.2f}s: el event loop está bloqueado"
                assert fut.result().status_code == 200
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
