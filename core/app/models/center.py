"""Centro de modelos: descarga, verificación SHA-256, borrado (RF-61).

Regla del plan §19.3: nunca descargar sin acción explícita del usuario.
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path
from typing import Any

from app.models.catalog import CATALOG, CatalogModel
from app.models.catalog import is_managed as cat_is_managed
from app.storage.store import Store


class ModelError(RuntimeError):
    def __init__(self, code: str, message: str = ""):
        self.code = code
        super().__init__(message)


class ModelCenter:
    def __init__(self, models_dir: Path, store: Store, catalog: tuple[CatalogModel, ...] = CATALOG):
        self.models_dir = models_dir
        self.store = store
        self.catalog = catalog

    def _find(self, model_id: str) -> CatalogModel | None:
        return next((m for m in self.catalog if m.id == model_id), None)

    # ---- estado ----
    def list(self) -> list[dict[str, Any]]:
        rows = {r["model_id"]: r for r in self.store.list_models()}
        out: list[dict[str, Any]] = []
        for m in self.catalog:
            rec = rows.get(m.id)
            path = self._path_for(m)
            managed = cat_is_managed(m)
            present = self._present(m) if managed else bool(path and path.exists())
            verified = bool(rec and rec.get("verified"))
            sha = (rec or {}).get("sha256")
            # Sin registro previo (p. ej. el motor lo bajó): si el catálogo tiene
            # hash fijado, se comprueba el archivo real para no marcar "sin verificar".
            if managed and present and not verified and m.sha256 and path and path.exists():
                digest = self._sha256(path)
                verified = digest.lower() == m.sha256.lower()
                sha = digest
            out.append({
                "id": m.id,
                "engine_id": m.engine_id,
                "name": m.name,
                "description": m.description,
                "license": m.license,
                "license_url": m.license_url,
                "source_url": m.source_url,
                "presets": list(m.presets),
                "downloadable": m.source_url is not None and m.file not in ("", "/"),
                "managed": cat_is_managed(m),
                "status": "installed" if present and rec else ("downloaded" if present else "missing"),
                "installed": present,
                "file": m.file if present else None,
                "path": str(path) if present and path else None,
                "sha256": sha or m.sha256,
                "verified": verified,
                "size": (rec or {}).get("size"),
            })
        return out

    def status(self, model_id: str) -> dict[str, Any]:
        for row in self.list():
            if row["id"] == model_id:
                return row
        raise ModelError("MODEL_UNKNOWN", f"Modelo desconocido: {model_id}")

    # ---- operaciones ----
    def download(self, model_id: str) -> dict[str, Any]:
        m = self._find(model_id)
        if m is None:
            raise ModelError("MODEL_UNKNOWN", f"Modelo desconocido: {model_id}")
        if m.source_url is None or m.file in ("", "/"):
            raise ModelError("MODEL_NOT_MANAGED", f"'{model_id}' se gestiona por el motor (audio_separator).")
        dest_dir = self.models_dir / m.id
        dest = dest_dir / m.file
        dest_dir.mkdir(parents=True, exist_ok=True)

        tmp = dest_dir / f".{m.file}.part"
        if tmp.exists():
            tmp.unlink()
        sha = hashlib.sha256()
        size = 0
        try:
            with urllib.request.urlopen(m.source_url) as resp, tmp.open("wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    sha.update(chunk)
                    f.write(chunk)
        except Exception as e:
            tmp.unlink(missing_ok=True)
            raise ModelError("DOWNLOAD_FAILED", f"No se pudo descargar '{m.id}': {e}") from e
        digest = sha.hexdigest()
        if m.sha256 and digest.lower() != m.sha256.lower():
            tmp.unlink(missing_ok=True)
            raise ModelError("SHA256_MISMATCH", f"SHA-256 de '{m.id}' no coincide con el catálogo.")
        tmp.replace(dest)

        verified = bool(m.sha256)
        self.store.register_model(
            model_id=m.id, file=m.file, path=str(dest),
            sha256=m.sha256 or digest, size=size, license_name=m.license, verified=verified,
        )
        return self.status(m.id)

    def verify(self, model_id: str) -> dict[str, Any]:
        """Verifica SHA-256 contra el catálogo, también en modelos gestionados por
        audio-separator (el hash se fijó tras su descarga real)."""
        m = self._find(model_id)
        if m is None:
            raise ModelError("MODEL_UNKNOWN", f"Modelo desconocido: {model_id}")
        if cat_is_managed(m):
            if not self._present(m):
                raise ModelError("MODEL_MISSING", f"Modelo '{m.id}' no está en el Centro de modelos.")
            if not m.file or m.file in ("", "/"):
                return self.status(m.id)  # sin archivo conocido: nada que comprobar
            path = self._path_for(m)
            if not path or not path.exists():
                raise ModelError("MODEL_MISSING", f"Archivo de '{m.id}' no encontrado.")
        else:
            path = self._path_for(m)
            if not path or not path.exists():
                raise ModelError("MODEL_MISSING", f"Archivo de '{m.id}' no encontrado.")
        digest = self._sha256(path)
        expected = m.sha256
        ok = expected is None or digest.lower() == expected.lower()
        self.store.register_model(
            model_id=m.id, file=m.file, path=str(path),
            sha256=digest, size=path.stat().st_size, license_name=m.license, verified=ok and expected is not None,
        )
        if not ok:
            raise ModelError("SHA256_MISMATCH", f"'{m.id}' no coincide con el catálogo (obtenido {digest[:12]}).")
        return self.status(m.id)

    def delete(self, model_id: str) -> None:
        m = self._find(model_id)
        if m is None:
            raise ModelError("MODEL_UNKNOWN", f"Modelo desconocido: {model_id}")
        path = self._path_for(m)
        if path and path.exists():
            path.unlink()
        self.store.delete_model(m.id)

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def _present(self, m: CatalogModel) -> bool:
        """¿Está el modelo gestionado en disco (archivo conocido o dir no vacío)?"""
        if p := self._path_for(m):
            return p.exists()
        d = self.models_dir / m.id
        return d.is_dir() and any(d.iterdir())

    def _path_for(self, m: CatalogModel) -> Path | None:
        """Ruta del archivo del modelo, o `None` si no se conoce (gestionado sin
        nombre real). Los gestionados con nombre conocido usan el del catálogo."""
        if m.file and m.file not in ("", "/"):
            return self.models_dir / m.id / m.file
        return None