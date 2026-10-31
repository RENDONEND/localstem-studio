import asyncio
import shutil
import tempfile
from pathlib import Path

from conftest import FIXTURES

from app.jobs.manager import JobManager
from app.storage.store import Store


def _mk_state():
    d = Path(tempfile.mkdtemp(prefix="lss_"))
    store = Store(d / "sqlite.db")
    mgr = JobManager(store, d)
    return store, mgr, d


def _scenario(fn):
    """Ejecuta un escenario asíncrono completo en un loop de vida corta."""

    def run(*args, **kwargs):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(fn(*args, **kwargs))
        finally:
            pending = asyncio.all_tasks(loop)
            for t in pending:
                t.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

    return run


async def _wait(store, job_id, timeout_s=90):
    for _ in range(timeout_s * 4):
        await asyncio.sleep(0.25)
        j = store.get_job(job_id)
        if j["state"] in ("done", "error", "cancelled"):
            return j
    return store.get_job(job_id)


def _upload(mgr, name, preset="dsp", options=None):
    src = FIXTURES / name
    return mgr.create_job(filename=name, data=src.read_bytes(), preset=preset, options=options or {"engine": "dsp_hpss"})


@_scenario
async def _test_pipeline_done(store, mgr, d):
    await mgr.start()
    job_id = _upload(mgr, "click_120.wav")
    job = await _wait(store, job_id)
    assert job["state"] == "done", job.get("error_code")
    stems = store.list_stems(job_id)
    assert {s["name"] for s in stems} == {"melodic", "percussive"}
    a = store.get_analysis(job_id)
    assert a["tempo"]["bpm"] > 0
    assert (d / "jobs" / job_id / "download.zip").exists()


@_scenario
async def _test_cancel(store, mgr, d):
    await mgr.start()
    job_id = mgr.create_job(
        filename="click_140.wav",
        data=(FIXTURES / "click_140.wav").read_bytes(),
        preset="dsp",
        options={"engine": "dsp_hpss"},
    )
    # el cancel_event solo existe cuando el worker ya procesa el job
    for _ in range(200):
        if mgr.cancel_job(job_id):
            break
        await asyncio.sleep(0.01)
    job = await _wait(store, job_id)
    assert job["state"] == "cancelled", job.get("state")
    job_dir = d / "jobs" / job_id
    # intermedios borrados (DoD Fase 1, punto 3)
    assert not (job_dir / "input").exists()
    assert not (job_dir / "stems").exists()
    assert not (job_dir / "peaks").exists()


@_scenario
async def _test_delete(store, mgr, d):
    await mgr.start()
    job_id = _upload(mgr, "click_90.wav")
    job = await _wait(store, job_id)
    assert job["state"] == "done"
    mgr.delete_job(job_id)
    assert store.get_job(job_id) is None
    assert not (d / "jobs" / job_id).exists()


def test_pipeline_done():
    store, mgr, d = _mk_state()
    try:
        _test_pipeline_done(store, mgr, d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_cancel_job():
    store, mgr, d = _mk_state()
    try:
        _test_cancel(store, mgr, d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_delete_job():
    store, mgr, d = _mk_state()
    try:
        _test_delete(store, mgr, d)
    finally:
        shutil.rmtree(d, ignore_errors=True)