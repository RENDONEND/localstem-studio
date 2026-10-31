import re
import shutil
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app.analysis.runner import analyze_file
from app.api.security import check_upload_suffix
from app.audio.mix import apply_tempo_pitch, mix_stems
from app.audio.utils import probe, write_audio
from app.core import config
from app.core.state import AppState, get_state

router = APIRouter(prefix="/api", tags=["jobs"])


class RenderStemSpec(BaseModel):
    name: str
    gain: float = 1.0
    pan: float = 0.0
    mute: bool = False
    solo: bool = False


class RenderRequest(BaseModel):
    stems: list[RenderStemSpec]
    tempo: float = Field(1.0, ge=0.25, le=4.0)
    pitch: int = Field(0, ge=-12, le=12)
    format: str = "wav"


def _range_response(request: Request, path: Path, filename: str, media_type: str) -> Response:
    """Sirve el archivo con soporte HTTP Range (requerido para playback en navegador)."""
    size = path.stat().st_size
    disposition = f'attachment; filename="{filename}"'
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if m:
            start_s, end_s = m.groups()
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            if start > end or start >= size:
                return Response(status_code=416)
            length = end - start + 1

            def _iter():
                with path.open("rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(1 << 16, remaining))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                        yield chunk

            return StreamingResponse(
                _iter(),
                status_code=206,
                media_type=media_type,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{size}",
                    "Accept-Ranges": "bytes",
                    "Content-Disposition": disposition,
                },
            )
    return FileResponse(path, filename=filename, media_type=media_type, headers={"Accept-Ranges": "bytes", "Content-Disposition": disposition})


@router.post("/jobs")
async def create_job(
    state: Annotated[AppState, Depends(get_state)],
    file: UploadFile | None = File(None),
    files: list[UploadFile] | None = File(None),
    preset: str = Form("dsp"),
    options_json: str = Form("{}"),
):
    import json

    try:
        options = json.loads(options_json) if options_json else {}
    except json.JSONDecodeError:
        raise HTTPException(400, "options_json no es JSON válido")
    uploads = list(files or [])
    if file is not None:
        uploads.insert(0, file)
    if not uploads:
        raise HTTPException(400, "ningún archivo enviado")
    max_bytes = int(config.settings.max_upload_mb) * 1024 * 1024
    job_ids: list[str] = []
    for up in uploads:
        # validación de subida (§10.3): extensión permitida + nombre saneado +
        # lectura acotada para no agotar la memoria con archivos enormes.
        safe = check_upload_suffix(up.filename or "audio")
        data = await _read_capped(up, max_bytes)
        if not data:
            raise HTTPException(400, f"archivo vacío: {safe}")
        job_ids.append(
            state.manager.create_job(filename=safe, data=data, preset=preset, options=options)
        )
    return {"job_ids": job_ids, "job_id": job_ids[0], "status": "queued", "count": len(job_ids)}


async def _read_capped(up: UploadFile, max_bytes: int) -> bytes:
    """Lee el upload por trozos y aborta (413) al superar el límite."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await up.read(1 << 20)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(413, f"archivo demasiado grande (máx. {max_bytes // 1048576} MB)")
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/jobs")
async def list_jobs(
    state: Annotated[AppState, Depends(get_state)],
    filter_state: str | None = Query(None, alias="state"),
    limit: int = Query(50, le=200),
):
    rows = state.store.list_jobs(state=filter_state, limit=limit)
    return [
        {
            "id": r["id"], "state": r["state"], "stage": r["stage"], "pct": r["pct"],
            "preset": r["preset"], "title": r["title"], "created_at": r["created_at"],
            "error_code": r["error_code"],
        }
        for r in rows
    ]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    job = state.store.get_job(job_id)
    if not job:
        raise HTTPException(404, "trabajo no encontrado")
    stems = state.store.list_stems(job_id)
    analysis = state.store.get_analysis(job_id)
    preproc_path = state.data_dir / "jobs" / job_id / "preproc" / "info.json"
    preproc = None
    if preproc_path.exists():
        import json as _json

        try:
            preproc = _json.loads(preproc_path.read_text())
        except ValueError:
            preproc = None
    return {
        **job,
        "stems": stems,
        "analysis": analysis,
        "preprocess": preproc,
        "download_zip": f"/api/jobs/{job_id}/download.zip",
    }


@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    state.manager.delete_job(job_id)
    return {"ok": True}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    ok = state.manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(409, "trabajo no está en ejecución")
    return {"ok": True}


@router.post("/jobs/{job_id}/retry")
async def retry_job(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    job = state.store.get_job(job_id)
    if not job:
        raise HTTPException(404, "trabajo no encontrado")
    if job["state"] in ("done",):
        raise HTTPException(409, "trabajo ya completado")
    state.store.update_job(job_id, state="queued", stage="queued", pct=0.0, error_code=None)
    state.manager._queue.put_nowait(job_id)
    return {"ok": True}


@router.get("/jobs/{job_id}/analysis")
async def get_analysis(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    a = state.store.get_analysis(job_id)
    if a is None:
        raise HTTPException(404, "análisis no disponible")
    return a


@router.patch("/jobs/{job_id}/analysis")
async def patch_analysis(job_id: str, payload: dict, state: Annotated[AppState, Depends(get_state)]):
    from app.analysis.music import CAMELOT_MAJOR, CAMELOT_MINOR, NOTES

    a = state.store.get_analysis(job_id)
    if a is None:
        raise HTTPException(404, "análisis no disponible")
    if "bpm" in payload:
        bpm = float(payload["bpm"])
        if not (20.0 <= bpm <= 400.0):
            raise HTTPException(400, "bpm fuera de rango (20–400)")
        a["tempo"]["bpm"] = bpm
    if "tonic" in payload:
        a["key"]["tonic"] = str(payload["tonic"])
    if "mode" in payload:
        a["key"]["mode"] = str(payload["mode"])
    if "tonic" in payload or "mode" in payload:
        try:
            idx = NOTES.index(a["key"]["tonic"])
        except ValueError:
            raise HTTPException(400, "tonic no válido")
        a["key"]["camelot"] = (CAMELOT_MAJOR if a["key"]["mode"] == "major" else CAMELOT_MINOR)[idx]
    if "camelot" in payload:
        a["key"]["camelot"] = str(payload["camelot"])
    if "genres" in payload:
        a["genres"] = payload["genres"]
        a["genre_engine"] = "manual"
    if "time_signature" in payload:
        a["time_signature"] = str(payload["time_signature"])
    state.store.update_analysis_edited(job_id, a)
    return a


@router.post("/analyze")
async def analyze_only(state: Annotated[AppState, Depends(get_state)], file: UploadFile = File(...)):
    import asyncio
    import tempfile
    from pathlib import Path

    safe = check_upload_suffix(file.filename or "audio")
    suffix = Path(safe).suffix or ".mp3"
    max_bytes = int(config.settings.max_upload_mb) * 1024 * 1024
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await _read_capped(file, max_bytes))
        tmp_path = Path(tmp.name)
    try:
        # el análisis es CPU puro: fuera del event loop (Fase 6, rendimiento)
        return await asyncio.to_thread(analyze_file, tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


@router.get("/jobs/{job_id}/stems/{stem_name}")
async def get_stem_file(
    job_id: str, stem_name: str, request: Request, state: Annotated[AppState, Depends(get_state)]
):
    stem_name = stem_name.split(".")[0]
    stem = state.store.get_stem(job_id, stem_name)
    if stem is None:
        raise HTTPException(404, "stem no encontrado")
    fmt = stem.get("format", "wav")
    media = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}.get(fmt, "application/octet-stream")
    return _range_response(request, Path(stem["path"]), f"{stem['name']}.{fmt}", media)


@router.get("/jobs/{job_id}/peaks/{stem_name}")
async def get_peaks(job_id: str, stem_name: str, state: Annotated[AppState, Depends(get_state)]):
    stem_name = stem_name.split(".")[0]
    stem = state.store.get_stem(job_id, stem_name)
    if stem is None:
        raise HTTPException(404, "stem no encontrado")
    peak_path = stem.get("peak_path")
    if not peak_path or not Path(peak_path).exists():
        raise HTTPException(404, "peaks no disponibles")
    return FileResponse(Path(peak_path), media_type="application/json")


@router.get("/jobs/{job_id}/download.zip")
async def download_zip(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    p = state.data_dir / "jobs" / job_id / "download.zip"
    if not p.exists():
        raise HTTPException(404, "zip no disponible; el trabajo aún no terminó")
    return FileResponse(p, filename=f"{job_id}.zip", media_type="application/zip")


@router.post("/jobs/{job_id}/render")
async def render_job(
    job_id: str, body: RenderRequest, state: Annotated[AppState, Depends(get_state)]
):
    """Renderiza la mezcla actual (niveles/pan/mute/solo) + tempo/tono con
    rubberband (offline) y deja el archivo listo en exports/mix.<fmt>."""
    job = state.store.get_job(job_id)
    if not job:
        raise HTTPException(404, "trabajo no encontrado")
    if job["state"] != "done":
        raise HTTPException(409, "trabajo no terminado (state != done)")
    stems = state.store.list_stems(job_id)
    if not stems:
        raise HTTPException(409, "el trabajo no tiene stems que mezclar")
    known = {s["name"]: s for s in stems}
    for spec in body.stems:
        if spec.name not in known:
            raise HTTPException(400, f"stem desconocido: {spec.name}")

    fmt = body.format.lower()
    if fmt not in ("wav", "flac", "mp3"):
        raise HTTPException(400, f"formato no soportado: {fmt}")
    wants_shift = abs(body.tempo - 1.0) > 1e-6 or body.pitch != 0
    if wants_shift and shutil.which("rubberband") is None:
        raise HTTPException(503, "rubberband no está instalado en este entorno")

    job_dir = state.data_dir / "jobs" / job_id
    exports = job_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)

    stem_specs = [
        (Path(known[spec.name]["path"]), spec.model_dump())
        for spec in body.stems
    ]
    # mezcla + rubberband son CPU puro: fuera del event loop (Fase 6, rendimiento)
    import asyncio

    final, meta = await asyncio.to_thread(
        _render_sync, stem_specs, exports, fmt, body.tempo, body.pitch, wants_shift
    )
    meta.pop("codec", None)
    meta.pop("tags", None)
    return {
        "ok": True,
        "format": fmt,
        "url": f"/api/jobs/{job_id}/render.{fmt}",
        "filename": final.name,
        "size": final.stat().st_size,
        "duration_s": meta.get("duration_s", 0.0),
        "sample_rate": meta.get("sample_rate", 0),
        "channels": meta.get("channels", 2),
        "tempo": body.tempo,
        "pitch": body.pitch,
    }


def _render_sync(stem_specs, exports: Path, fmt: str, tempo: float, pitch: int, wants_shift: bool):
    """Parte CPU del render (se ejecuta en un hilo del threadpool)."""
    final = exports / f"mix.{fmt}"
    raw = exports / "mix_raw.wav"
    meta = mix_stems(stem_specs, raw)
    if wants_shift:
        shifted = exports / "mix_shifted.wav"
        apply_tempo_pitch(raw, shifted, tempo=tempo, pitch=pitch)
        raw.unlink(missing_ok=True)
        meta = probe(shifted)
        if fmt != "wav":
            _reencode(shifted, final, fmt)
            shifted.unlink(missing_ok=True)
        else:
            shifted.replace(final)
    else:
        if fmt != "wav":
            _reencode(raw, final, fmt)
            raw.unlink(missing_ok=True)
            meta = probe(final)
        else:
            raw.replace(final)
    return final, meta


def _reencode(src: Path, dst: Path, fmt: str) -> None:
    import numpy as np

    data, sr = _load_wav(src)
    data = np.clip(data, -0.999, 0.999)
    write_audio(dst, data, sr, fmt=fmt)


def _load_wav(path: Path):
    import soundfile as sf

    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return x.T, sr


@router.get("/jobs/{job_id}/log")
async def get_job_log(job_id: str, state: Annotated[AppState, Depends(get_state)], download: bool = False):
    log_path = state.data_dir / "logs" / f"{job_id}.log"
    if not log_path.exists():
        raise HTTPException(404, "log no disponible")
    if download:
        return FileResponse(log_path, filename=f"{job_id}.log", media_type="text/plain")
    text = log_path.read_text(encoding="utf-8", errors="ignore")
    return Response(text, media_type="text/plain")


@router.get("/jobs/{job_id}/render.{fmt}")
async def get_render_file(
    job_id: str, fmt: str, request: Request, state: Annotated[AppState, Depends(get_state)]
):
    if fmt not in ("wav", "flac", "mp3"):
        raise HTTPException(400, f"formato no soportado: {fmt}")
    p = state.data_dir / "jobs" / job_id / "exports" / f"mix.{fmt}"
    if not p.exists():
        raise HTTPException(404, "render no disponible; ejecuta POST /render primero")
    media = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}[fmt]
    return _range_response(request, p, f"mix.{fmt}", media)