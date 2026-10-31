"""Seguridad local (plan §10.3): nombres, extensiones, límites, guardas de ruta,
cabeceras y ausencia de ejecución con shell.
"""

import shutil
import tempfile
from pathlib import Path

import pytest
from conftest import FIXTURES
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.security import (
    ALLOWED_UPLOAD_SUFFIXES,
    check_job_id,
    check_upload_suffix,
    safe_filename,
)
from app.core.state import AppState
from app.jobs.manager import JobManager
from app.storage.store import Store

ROOT = Path(__file__).resolve().parents[2]


def _client():
    from app.main import create_app

    tmp = Path(tempfile.mkdtemp(prefix="lss_sec_"))
    store = Store(tmp / "sqlite.db")
    mgr = JobManager(store, tmp)
    state = AppState(data_dir=tmp, models_dir=tmp, work_dir=tmp, store=store)
    state.manager = mgr
    return TestClient(create_app(state)), tmp


def test_safe_filename_no_traversal():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("..\\..\\windows\\system32\\evil.wav") == "evil.wav"
    assert "/" not in safe_filename("a/b/c.mp3")
    assert safe_filename("") == "audio"
    assert safe_filename(None) == "audio"
    assert safe_filename("....") == "audio"
    # sin caracteres de control ni NUL
    assert safe_filename("ev\x00il\n.wav") == "evil.wav"
    # longitud acotada
    assert len(safe_filename("x" * 500 + ".wav")) <= 120


def test_check_upload_suffix():
    assert check_upload_suffix("cancion.MP3") == "cancion.MP3"
    with pytest.raises(HTTPException) as e:
        check_upload_suffix("malicioso.py")
    assert "extensión no permitida" in str(e.value)
    with pytest.raises(HTTPException):
        check_upload_suffix("sin_extension")


def test_check_job_id():
    assert check_job_id("j_0123456789") == "j_0123456789"
    for bad in ("../etc", "j_x", "j_", "abc", "j_0123456789/../x"):
        with pytest.raises(HTTPException):
            check_job_id(bad)


def test_upload_rejects_bad_extension_and_traversal(tmp_path):
    client, tmp = _client()
    try:
        with client:
            data = (FIXTURES / "click_120.wav").read_bytes()
            r = client.post(
                "/api/jobs",
                files={"file": ("../../evil.py", data, "application/octet-stream")},
                data={"preset": "dsp"},
            )
            assert r.status_code == 400 and "extensión" in r.text
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_job_route_rejects_bad_job_id():
    client, tmp = _client()
    try:
        with client:
            for path in ("/api/jobs/..", "/api/jobs/evil", "/api/library/xyz"):
                r = client.get(path)
                assert r.status_code in (400, 404), (path, r.status_code)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_security_headers_present():
    client, tmp = _client()
    try:
        with client:
            r = client.get("/healthz")
            assert r.headers["x-content-type-options"] == "nosniff"
            assert r.headers["x-frame-options"] == "DENY"
            assert "default-src 'self'" in r.headers["content-security-policy"]
            assert r.headers["referrer-policy"] == "no-referrer"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_content_length_guard_rejects_big_upload():
    client, tmp = _client()
    try:
        with client:
            r = client.post(
                "/api/jobs",
                files={"file": ("grande.wav", b"x" * 4096, "audio/wav")},
                data={"preset": "dsp"},
                headers={"Content-Length": str(2 * 1024 * 1024 * 1024)},
            )
            assert r.status_code == 413
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_model_downloads_can_be_blocked(monkeypatch):
    from app.core import config

    client, tmp = _client()
    try:
        with client:
            monkeypatch.setattr(config.settings, "allow_model_downloads", False, raising=False)
            r = client.post("/api/models/htdemucs/download")
            assert r.status_code == 403
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_no_shell_execution_in_backend():
    """§10.3: nunca `shell=True` / os.system; siempre listas de argumentos."""
    offenders: list[str] = []
    for path in (ROOT / "core" / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "shell=True" in text or "os.system(" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, f"ejecución con shell en: {offenders}"


def test_uploaded_file_uses_internal_ids_only():
    """El archivo se guarda por id interno; el nombre solo se usa como título."""
    client, tmp = _client()
    try:
        with client:
            data = (FIXTURES / "click_120.wav").read_bytes()
            r = client.post(
                "/api/jobs",
                files={"file": ("../../mala/canción (1).wav", data, "audio/wav")},
                data={"preset": "dsp", "options_json": '{"engine":"dsp_hpss"}'},
            )
            assert r.status_code == 200, r.text
            job_id = r.json()["job_id"]
            job_dir = tmp / "jobs" / job_id / "input"
            files = list(job_dir.iterdir())
            assert len(files) == 1
            assert files[0].name == "canción (1).wav"
            assert job_dir.resolve().is_relative_to((tmp / "jobs" / job_id).resolve())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_caches_point_to_writable_dir_for_readonly_fs():
    """Con `read_only: true` (compose) numba/librosa no pueden escribir caché junto
    al código: XDG/NUMBA/MPL deben apuntar a /work (tmpfs)."""
    dockerfile = (ROOT / "infra" / "Dockerfile").read_text(encoding="utf-8")
    entrypoint = (ROOT / "infra" / "entrypoint.sh").read_text(encoding="utf-8")
    for var in ("NUMBA_CACHE_DIR", "XDG_CACHE_HOME", "MPLCONFIGDIR"):
        assert f"{var}=/work" in dockerfile, f"{var} no apunta a /work en el Dockerfile"
    assert "NUMBA_CACHE_DIR" in entrypoint
    main_py = (ROOT / "core" / "app" / "main.py").read_text(encoding="utf-8")
    assert "NUMBA_CACHE_DIR" in main_py


def test_compose_is_local_only():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    # §10.3: puerto solo en loopback + FS de solo lectura + sin privilegios nuevos
    assert "127.0.0.1:" in compose
    assert "read_only: true" in compose
    assert "no-new-privileges" in compose
    assert "0.0.0.0:" not in compose


def test_allowed_suffixes_cover_documented_formats():
    for ext in (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".opus"):
        assert ext in ALLOWED_UPLOAD_SUFFIXES
