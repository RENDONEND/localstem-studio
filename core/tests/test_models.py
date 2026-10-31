import hashlib
from pathlib import Path

import pytest

from app.models.catalog import CatalogModel, is_model_present, preset_model
from app.models.center import ModelCenter, ModelError
from app.storage.store import Store


def _entry(url: str | None, sha256: str | None, file: str = "weights.bin") -> CatalogModel:
    return CatalogModel(
        id="test_model",
        engine_id="test_engine",
        name="Test",
        description="",
        license="MIT",
        license_url="http://example",
        file=file,
        source_url=url,
        sha256=sha256,
        presets=("test_preset",),
    )


@pytest.fixture()
def center(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    return ModelCenter(tmp_path / "models", store), tmp_path


def _payload(size: int = 4096, seed: int = 1) -> bytes:
    out = bytearray()
    n = 0
    while len(out) < size:
        out += f"{seed}{n}".rjust(64, "0").encode()
        n += 1
    return bytes(out[:size])


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_download_verifies_and_registers(center, tmp_path):
    c, tmp = center
    src = tmp / "src.wb"
    payload = _payload()
    src.write_bytes(payload)
    # catálogo con sha correcto + source file://
    c.catalog = (_entry(src.as_uri(), _sha(payload)),)
    rec = c.download("test_model")
    assert rec["status"] == "installed"
    assert rec["sha256"] == _sha(payload)
    assert rec["verified"] is True
    assert (tmp_path / "models" / "test_model" / "weights.bin").exists()


def test_download_sha_mismatch_rejected(center, tmp_path):
    c, tmp = center
    src = tmp / "src.wb"
    payload = _payload()
    src.write_bytes(payload)
    c.catalog = (_entry(src.as_uri(), "0" * 64),)
    with pytest.raises(ModelError) as ei:
        c.download("test_model")
    assert ei.value.code == "SHA256_MISMATCH"
    assert c.status("test_model")["status"] == "missing"  # sin restos ni registro
    assert not list((tmp_path / "models").rglob("*.part"))


def test_download_unknown_or_unmanaged(center):
    c, _ = center
    with pytest.raises(ModelError, match="Modelo desconocido"):
        c.download("nope")
    c.catalog = (_entry(None, None),)
    with pytest.raises(ModelError) as ei:
        c.download("test_model")
    assert ei.value.code == "MODEL_NOT_MANAGED"


def test_verify_and_delete(center, tmp_path):
    c, tmp = center
    src = tmp / "src.wb"
    payload = _payload()
    src.write_bytes(payload)
    c.catalog = (_entry(src.as_uri(), _sha(payload)),)
    c.download("test_model")
    rec = c.verify("test_model")
    assert rec["verified"] is True
    c.delete("test_model")
    assert c.status("test_model")["status"] == "missing"
    assert c.store.get_model("test_model") is None


def test_verify_missing_file(center):
    c, _ = center
    c.catalog = (_entry("file:///nonexistent.bin", "0" * 64),)
    with pytest.raises(ModelError) as ei:
        c.verify("test_model")
    assert ei.value.code in ("MODEL_MISSING", "SHA256_MISMATCH")


def test_catalog_mapping_and_presence():
    assert preset_model("fast") == "htdemucs"
    assert preset_model("6stems") == "htdemucs_6s"
    assert preset_model("balanced") == "roformer_bs"
    assert is_model_present("nope", Path("/tmp")) is False
    assert is_model_present("htdemucs", Path("/tmp")) is False  # no descargado