from pathlib import Path

import pytest

from app.engines.demucs_engine import DemucsNativeEngine
from app.engines.registry import all_available, get_engine, preset_model_id, presets
from app.models.catalog import CATALOG


def test_ai_engines_registered():
    ids = {e.id for e in [get_engine("demucs_native"), get_engine("audio_separator")]}
    assert ids == {"demucs_native", "audio_separator"}
    assert get_engine("demucs_native").requires_ai
    assert get_engine("demucs_native").is_available() is False  # torch no instalado aquí


def test_presets_dsp_siempre_y_ia_bloqueados(tmp_path):
    ps = {p["id"]: p for p in presets(tmp_path)}
    assert ps["dsp"]["available"] is True
    for pid in ("fast", "balanced", "quality", "6stems", "vocal_instrumental"):
        assert ps[pid]["available"] is False, pid
        assert ps[pid]["reason_unavailable"], pid


def test_preset_disponible_cuando_motor_y_modelo_presentes(tmp_path, monkeypatch):
    # motor instalado (falso) + archivo del modelo presente -> preset fast available
    monkeypatch.setattr(DemucsNativeEngine, "_installed", staticmethod(lambda: True))
    model = next(m for m in CATALOG if m.id == "htdemucs")
    (tmp_path / "htdemucs").mkdir(parents=True)
    (tmp_path / "htdemucs" / model.file).write_bytes(b"x")
    ps = {p["id"]: p for p in presets(tmp_path)}
    assert ps["fast"]["available"] is True
    assert ps["6stems"]["available"] is False  # htdemucs_6s sigue ausente
    assert "Centro de modelos" in ps["6stems"]["reason_unavailable"]


def test_all_available_refleja_motores_y_modelos(tmp_path, monkeypatch):
    out = all_available(tmp_path)
    assert out["demucs_native"]["available"] is False
    monkeypatch.setattr(DemucsNativeEngine, "_installed", staticmethod(lambda: True))
    for model in (m for m in CATALOG if m.engine_id == "demucs_native"):
        (tmp_path / model.id).mkdir(parents=True, exist_ok=True)
        (tmp_path / model.id / model.file).write_bytes(b"x")
    out = all_available(tmp_path)
    assert out["demucs_native"]["available"] is True
    assert "vocals" in out["demucs_native"]["stems"]


def _managed_entries_without_pin(monkeypatch):
    """Entradas del catálogo con el hash real desenmascarado (los ficheros de
    prueba no son los modelos de 640 MB)."""
    import dataclasses

    import app.models.catalog as cat

    def fake_get_model(model_id):
        m = cat.get_model.__wrapped__(model_id) if hasattr(cat.get_model, "__wrapped__") else _real_get(model_id)
        return dataclasses.replace(m, sha256=None) if m else m

    _real_get = cat.get_model
    monkeypatch.setattr(cat, "get_model", fake_get_model)


def test_audio_separator_presets_activos_con_modelo_en_directorio(tmp_path, monkeypatch):
    # modelos gestionados por el motor: presentes si el archivo real del catálogo existe
    monkeypatch.setattr(DemucsNativeEngine, "_installed", staticmethod(lambda: True))
    from app.engines.audio_separator_engine import AudioSeparatorEngine

    monkeypatch.setattr(AudioSeparatorEngine, "_installed", staticmethod(lambda: True))
    _managed_entries_without_pin(monkeypatch)
    import app.models.catalog as cat

    for m in cat.CATALOG:
        if m.engine_id == "audio_separator" and m.source_url is None:
            (tmp_path / m.id).mkdir(parents=True, exist_ok=True)
            (tmp_path / m.id / m.file).write_bytes(b"x")
    ps = {p["id"]: p for p in presets(tmp_path)}
    for pid in ("balanced", "quality", "vocal_instrumental"):
        assert ps[pid]["available"] is True, pid
    out = all_available(tmp_path)
    assert out["audio_separator"]["available"] is True


def test_managed_model_corrupto_bloquea_el_preset(tmp_path, monkeypatch):
    """Un archivo de modelo con el hash que no coincide con el catálogo bloquea el
    preset con un motivo claro (§10.3: no se usa un modelo manipulado)."""
    import dataclasses

    import app.models.catalog as cat
    from app.engines.audio_separator_engine import AudioSeparatorEngine

    monkeypatch.setattr(AudioSeparatorEngine, "_installed", staticmethod(lambda: True))
    m = cat.get_model("mdx_extra_q")
    (tmp_path / m.id).mkdir(parents=True, exist_ok=True)
    (tmp_path / m.id / m.file).write_bytes(b"contenido corrupto")
    monkeypatch.setattr(cat, "get_model", lambda mid: dataclasses.replace(m, sha256="0" * 64) if mid == m.id else m)
    from app.engines.audio_separator_engine import verify_model_file

    ok, reason = verify_model_file("mdx_extra_q", tmp_path)
    assert ok is False
    assert "corrupto" in reason
    ps = {p["id"]: p for p in presets(tmp_path)}
    assert ps["quality"]["available"] is False
    assert "corrupto" in (ps["quality"]["reason_unavailable"] or "")


def test_managed_model_verificable_por_hash(tmp_path, monkeypatch):
    """`verify` del Centro también comprueba los modelos gestionados."""
    import dataclasses
    import hashlib

    import app.models.catalog as cat
    from app.models.center import ModelCenter
    from app.storage.store import Store

    m = cat.get_model("mdx_extra_q")
    payload = b"onnx-falso-pero-estable"
    digest = hashlib.sha256(payload).hexdigest()
    (tmp_path / m.id).mkdir(parents=True, exist_ok=True)
    (tmp_path / m.id / m.file).write_bytes(payload)
    pinned = dataclasses.replace(m, sha256=digest)
    store = Store(tmp_path / "db.sqlite")
    center = ModelCenter(tmp_path, store, catalog=(pinned,))
    state = center.verify("mdx_extra_q")
    assert state["verified"] is True
    # y si el contenido cambia, ya no verifica
    (tmp_path / m.id / m.file).write_bytes(b"otro")
    from app.models.center import ModelError

    with pytest.raises(ModelError) as exc:
        center.verify("mdx_extra_q")
    assert exc.value.code == "SHA256_MISMATCH"


def test_catalog_managed_entries_have_pins():
    """Los modelos gestionados por audio-separator llevan hash fijado y nombre real."""
    import re

    for m in CATALOG:
        if m.source_url is None:
            assert re.fullmatch(r"[0-9a-f]{64}", m.sha256 or ""), m.id
            assert m.file.endswith((".ckpt", ".onnx")), (m.id, m.file)


def test_preset_model_mapping():
    assert preset_model_id("fast") == "htdemucs"
    assert preset_model_id("6stems") == "htdemucs_6s"
    assert preset_model_id("vocal_instrumental") == "roformer_bs"


def test_job_preset_ia_sin_motor_termina_ENGINE_UNAVAILABLE():
    from tests.test_api import _app_and_client

    client, mgr, tmp = _app_and_client()
    try:
        p = Path("/tmp/fixtures/click_120.wav")
        assert p.exists()
        import asyncio

        with client:  # lifespan: arranca el worker, enqueuea el job
            r = client.post(
                "/api/jobs",
                files={"files": ("x.wav", p.read_bytes(), "audio/wav")},
                data={"preset": "fast", "options_json": "{}"},
            )
            jid = r.json()["job_ids"][0]
            for _ in range(200):
                asyncio.run(asyncio.sleep(0.1))
                j = mgr.store.get_job(jid)
                if j["state"] in ("done", "error", "cancelled"):
                    break
        assert j["state"] == "error", j
        assert j["error_code"] == "ENGINE_UNAVAILABLE", j
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)

def test_demucs_cmd_device_and_repo():
    """LS_DEVICE se aplica al comando de demucs; el repo local evita descargas."""
    from pathlib import Path

    from app.engines.demucs_engine import build_cmd

    cmd = build_cmd(Path("in.wav"), Path("out"), model_id="htdemucs")
    assert "--device" not in cmd
    assert cmd[-1] == "in.wav"

    cmd = build_cmd(Path("in.wav"), Path("out"), model_id="htdemucs", device="cpu")
    assert cmd[cmd.index("--device") + 1] == "cpu"

    cmd = build_cmd(Path("in.wav"), Path("out"), model_id="htdemucs", device="cuda")
    assert "--device" not in cmd  # deja decidir a torch

    cmd = build_cmd(Path("in.wav"), Path("out"), model_id="htdemucs_6s", model_root="/models")
    assert "--repo" in cmd and cmd[cmd.index("--repo") + 1] == "/models/htdemucs_6s"
    assert cmd[cmd.index("-n") + 1] == "5c90dfd2"

    cmd = build_cmd(Path("in.wav"), Path("out"), model_id="htdemucs", fmt="mp3", two_stems=True)
    assert "--mp3" in cmd and cmd[cmd.index("--two-stems") + 1] == "vocals"
