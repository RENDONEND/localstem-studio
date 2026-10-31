"""Fase 4: estilos heurísticos, biblioteca, solo-análisis, TTL."""

import asyncio
import shutil
import tempfile
import time
from pathlib import Path

from conftest import FIXTURES

from app.storage.store import get_conn
from tests.test_api import _app_and_client


def _wait_done(mgr, job_id):
    async def wait():
        for _ in range(400):
            await asyncio.sleep(0.05)
            j = mgr.store.get_job(job_id)
            if j["state"] in ("done", "error", "cancelled"):
                return j
        return j

    return asyncio.run(wait())


def _upload(client, name="click_120.wav", options_json=None):
    data = (FIXTURES / name).read_bytes()
    r = client.post(
        "/api/jobs",
        files={"file": (name, data, "audio/wav")},
        data={"preset": "dsp", "options_json": options_json or '{"engine": "dsp_hpss"}'},
    )
    assert r.status_code == 200, r.text
    return r.json()["job_id"]


def test_styles_heuristica_determinista_y_aproximada():
    import numpy as np

    from app.analysis.styles import GENRE_ENGINE, analyze_styles

    sr = 22050
    t = np.arange(int(sr * 8)) / sr
    click = (np.sin(2 * np.pi * 1000 * t) * (np.cos(4 * np.pi * t) * 0.5 + 0.5)).astype(np.float32)

    g1 = analyze_styles(click, sr, bpm=120.0)
    g2 = analyze_styles(click, sr, bpm=120.0)
    assert g1 == g2  # determinista
    assert len(g1) == 3
    probs = [g["probability"] for g in g1]
    assert probs == sorted(probs, reverse=True)
    assert abs(sum(probs) - 1.0) <= 0.01
    for g in g1:
        assert g["approximate"] is True
        assert g["name"] and " → " in g["path"] and g["path"].startswith(g["name"])
    assert GENRE_ENGINE

    slow = analyze_styles(click * 0.6, sr, bpm=72.0)
    assert slow[0]["path"].split(" → ")[0] != g1[0]["path"].split(" → ")[0]  # cambia por tempo


def test_job_analisis_incluye_generos():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            job_id = _upload(client)
            job = _wait_done(mgr, job_id)
            assert job["state"] == "done", job.get("error_code")
            a = mgr.store.get_analysis(job_id)
            assert a["genres"] and a["genres"][0]["approximate"] is True
            assert a["genre_engine"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_analyze_only_sin_separar():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            job_id = _upload(client, options_json='{"engine": "dsp_hpss", "analyze_only": true}')
            job = _wait_done(mgr, job_id)
            assert job["state"] == "done", job.get("error_code")
            assert mgr.store.list_stems(job_id) == []
            a = mgr.store.get_analysis(job_id)
            assert a and a["tempo"]["bpm"] and a["genres"]
            r = client.get(f"/api/jobs/{job_id}/download.zip")
            assert r.status_code == 200
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _seed_library(client, mgr):
    ids = [_upload(client, n) for n in ("click_120.wav", "click_90.wav", "click_140.wav")]
    for _id in ids:
        assert _wait_done(mgr, _id)["state"] == "done"
    return ids


def test_library_listado_y_filtros():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            ids = _seed_library(client, mgr)
            r = client.get("/api/library")
            assert r.status_code == 200
            body = r.json()
            assert body["total"] == 3
            assert len(body["entries"]) == 3
            entry = body["entries"][0]
            assert entry["stems_count"] == 2
            assert entry["analysis"]["tempo"]["bpm"]
            assert entry["analysis"]["genres"]
            # filtro por título
            r = client.get("/api/library", params={"q": "click_90"})
            assert r.json()["total"] == 1 and r.json()["entries"][0]["id"] == ids[1]
            # filtro por rango de BPM
            r = client.get("/api/library", params={"bpm_min": 100, "bpm_max": 130})
            assert r.json()["total"] == 1
            # filtro por key (camelot del job 120)
            a120 = mgr.store.get_analysis(ids[0])
            camel = a120["key"]["camelot"]
            r = client.get("/api/library", params={"key": camel})
            assert r.json()["total"] >= 1
            # filtro por género (primer género detectado)
            genre = a120["genres"][0]["name"]
            r = client.get("/api/library", params={"genre": genre})
            assert r.json()["total"] >= 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_library_delete():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            job_id = _upload(client)
            assert _wait_done(mgr, job_id)["state"] == "done"
            r = client.delete(f"/api/library/{job_id}")
            assert r.status_code == 200
            assert client.get("/api/library").json()["total"] == 0
            r = client.get(f"/api/jobs/{job_id}")
            assert r.status_code == 404
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_patch_genres_y_time_signature():
    client, mgr, tmp = _app_and_client()
    try:
        with client:
            job_id = _upload(client)
            assert _wait_done(mgr, job_id)["state"] == "done"
            genres = [{"name": "House", "path": "Electronic → House", "probability": 1.0, "approximate": False}]
            r = client.patch(f"/api/jobs/{job_id}/analysis", json={"genres": genres, "time_signature": "4/4", "bpm": 124})
            assert r.status_code == 200
            a = r.json()
            assert a["genres"] == genres and a["genre_engine"] == "manual"
            assert a["time_signature"] == "4/4" and a["tempo"]["bpm"] == 124.0
            r = client.patch(f"/api/jobs/{job_id}/analysis", json={"bpm": 500})
            assert r.status_code == 400
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_ttl_janitor():

    from app.storage.store import Store

    store = Store(Path(tempfile.mkdtemp(prefix="lss_ttl_")) / "sqlite.db")
    try:
        store.create_job("j_expired", "dsp", {}, "viejo")
        store.update_job("j_expired", state="done", pct=100)
        store.create_job("j_fresh", "dsp", {}, "reciente")
        store.update_job("j_fresh", state="done", pct=100)
        with get_conn(store.db_path) as conn:
            conn.execute("UPDATE jobs SET ttl_at=? WHERE id=?", (time.time() - 1, "j_expired"))
        expired = store.purge_expired(time.time())
        assert "j_expired" in expired and "j_fresh" not in expired
        assert store.get_job("j_expired") is None
        assert store.get_job("j_fresh") is not None
    finally:
        shutil.rmtree(Path(store.db_path).parent, ignore_errors=True)