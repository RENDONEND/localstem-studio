from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.analysis.runner import analyze_file
from app.core.state import AppState, get_state

router = APIRouter(prefix="/api", tags=["jobs"])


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
    job_ids: list[str] = []
    for up in uploads:
        data = await up.read()
        if not data:
            raise HTTPException(400, f"archivo vacío: {up.filename}")
        job_ids.append(
            state.manager.create_job(filename=up.filename or "audio", data=data, preset=preset, options=options)
        )
    return {"job_ids": job_ids, "job_id": job_ids[0], "status": "queued", "count": len(job_ids)}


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
    return {
        **job,
        "stems": stems,
        "analysis": analysis,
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
        a["tempo"]["bpm"] = float(payload["bpm"])
    if "tonic" in payload:
        a["key"]["tonic"] = payload["tonic"]
    if "mode" in payload:
        a["key"]["mode"] = payload["mode"]
    if "tonic" in payload or "mode" in payload:
        try:
            idx = NOTES.index(a["key"]["tonic"])
        except ValueError:
            raise HTTPException(400, "tonic no válido")
        camelot = (CAMELOT_MAJOR if a["key"]["mode"] == "major" else CAMELOT_MINOR)[idx]
        a["key"]["camelot"] = camelot
    if "camelot" in payload:
        a["key"]["camelot"] = payload["camelot"]
    state.store.update_analysis_edited(job_id, a)
    return a


@router.post("/analyze")
async def analyze_only(state: Annotated[AppState, Depends(get_state)], file: UploadFile = File(...)):
    import tempfile
    from pathlib import Path

    suffix = Path(file.filename or "audio").suffix or ".mp3"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    try:
        return analyze_file(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


@router.get("/jobs/{job_id}/stems/{stem_name}")
async def get_stem_file(job_id: str, stem_name: str, state: Annotated[AppState, Depends(get_state)]):
    from fastapi.responses import FileResponse

    stem_name = stem_name.split(".")[0]
    stem = state.store.get_stem(job_id, stem_name)
    if stem is None:
        raise HTTPException(404, "stem no encontrado")
    fmt = stem.get("format", "wav")
    media = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}.get(fmt, "application/octet-stream")
    return FileResponse(Path(stem["path"]), filename=f"{stem['name']}.{fmt}", media_type=media)


@router.get("/jobs/{job_id}/peaks/{stem_name}")
async def get_peaks(job_id: str, stem_name: str, state: Annotated[AppState, Depends(get_state)]):
    from fastapi.responses import FileResponse

    stem_name = stem_name.removesuffix(".wav")
    stem = state.store.get_stem(job_id, stem_name)
    if stem is None:
        raise HTTPException(404, "stem no encontrado")
    peak_path = stem.get("peak_path")
    if not peak_path or not Path(peak_path).exists():
        raise HTTPException(404, "peaks no disponibles")
    return FileResponse(Path(peak_path), media_type="application/json")


@router.get("/jobs/{job_id}/download.zip")
async def download_zip(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    from fastapi.responses import FileResponse

    p = state.data_dir / "jobs" / job_id / "download.zip"
    if not p.exists():
        raise HTTPException(404, "zip no disponible; el trabajo aún no terminó")
    return FileResponse(p, filename=f"{job_id}.zip", media_type="application/zip")