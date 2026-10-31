"""Seguridad local (plan §10.3).

- Nombres de archivo saneados (sin *path traversal*, sin caracteres de control).
- Extensiones de subida permitidas (el tipo real se valida después con `ffprobe`
  en el pipeline: `ALLOWED_CODECS`).
- Identificadores de trabajo validados antes de tocar el sistema de archivos.
- Cabeceras de endurecimiento y sin CDN/telemetría (todo servido desde el propio
  contenedor).
"""

from __future__ import annotations

import re
import unicodedata

from fastapi import HTTPException
from starlette.responses import JSONResponse

# Extensiones admitidas en la subida (el códec real lo comprueba ffprobe).
ALLOWED_UPLOAD_SUFFIXES: frozenset[str] = frozenset(
    {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".oga", ".aac", ".opus", ".aif", ".aiff", ".wma", ".webm", ".mp4", ".mka"}
)

JOB_ID_RE = re.compile(r"^j_[0-9a-f]{6,24}$")
MAX_FILENAME_LEN = 120

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def safe_filename(name: str | None, *, fallback: str = "audio") -> str:
    """Nombre de archivo seguro: solo el basename, sin controles ni traversal.

    Garantiza que `Path(safe).parent` sea "." y que no quede vacío ni oculto.
    """
    raw = (name or "").strip()
    raw = raw.replace("\\", "/")
    base = raw.split("/")[-1]
    base = _CONTROL_RE.sub("", base)
    base = unicodedata.normalize("NFC", base)
    base = base.strip().strip(".") or fallback
    if len(base) > MAX_FILENAME_LEN:
        stem, dot, ext = base.rpartition(".")
        keep = MAX_FILENAME_LEN - (len(ext) + 1 if dot else 0)
        base = (stem[:keep] + (dot + ext if dot else "")) or fallback
    return base


def check_upload_suffix(name: str) -> str:
    """Valida la extensión y devuelve el nombre saneado (400 si no está permitida)."""
    safe = safe_filename(name)
    suffix = ("." + safe.rsplit(".", 1)[1].lower()) if "." in safe else ""
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        allowed = ", ".join(sorted(ALLOWED_UPLOAD_SUFFIXES))
        raise HTTPException(400, f"extensión no permitida: '{suffix or '(sin extensión)'}' (permitidas: {allowed})")
    return safe


def check_job_id(job_id: str) -> str:
    if not JOB_ID_RE.match(job_id or ""):
        raise HTTPException(400, "identificador de trabajo inválido")
    return job_id


_JOB_PATH_RE = re.compile(r"^/api/(?:jobs|library)/([^/]+)(?:/.*)?$")


class LocalSecurityMiddleware:
    """Aplica §10.3 en cada petición: guarda de `job_id`, límite de cuerpo y
    cabeceras de endurecimiento (sin CDN: todo se sirve desde el contenedor)."""

    def __init__(self, app, *, max_upload_mb: int = 500):
        self.app = app
        self.max_body = int(max_upload_mb) * 1024 * 1024
        # margen para campos de formulario/multipart overhead
        self.max_content_length = self.max_body + 8 * 1024 * 1024

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 1) identificadores de trabajo: nunca usados como ruta arbitraria
        m = _JOB_PATH_RE.match(scope.get("path", ""))
        if m and not JOB_ID_RE.match(m.group(1)):
            response = JSONResponse({"detail": "identificador de trabajo inválido"}, status_code=400)
            await response(scope, receive, send)
            return

        # 2) rechazo temprano de cuerpos enormes (antes de leerlos en memoria)
        for k, v in scope.get("headers", []):
            if k == b"content-length":
                try:
                    if int(v) > self.max_content_length:
                        response = JSONResponse(
                            {"detail": f"archivo demasiado grande (máx. {self.max_body // 1048576} MB)"},
                            status_code=413,
                        )
                        await response(scope, receive, send)
                        return
                except ValueError:
                    pass
                break

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                for name, value in _SECURITY_HEADERS.items():
                    headers.append((name.encode(), value.encode()))
            await send(message)

        await self.app(scope, receive, send_wrapper)


_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}
