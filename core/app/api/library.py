"""Biblioteca: historial con búsqueda/filtros y eliminación (Fase 4, RF-…)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.state import AppState, get_state

router = APIRouter(prefix="/api/library", tags=["library"])


def _light_analysis(a: dict | None) -> dict | None:
    if a is None:
        return None
    return {
        "tempo": {"bpm": a.get("tempo", {}).get("bpm"), "confidence": a.get("tempo", {}).get("confidence")},
        "key": a.get("key"),
        "genres": a.get("genres") or [],
        "genre_engine": a.get("genre_engine"),
        "time_signature": a.get("time_signature"),
        "edited_by_user": a.get("meta", {}).get("edited_by_user", False),
    }


@router.get("")
async def list_library(
    state: Annotated[AppState, Depends(get_state)],
    q: str | None = Query(None),
    bpm_min: float | None = Query(None, ge=20, le=400),
    bpm_max: float | None = Query(None, ge=20, le=400),
    key: str | None = Query(None),
    genre: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    rows = state.store.list_library()
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["title"] or "").lower() or ql in str(r["id"]).lower()]
    if bpm_min is not None or bpm_max is not None:
        lo, hi = bpm_min if bpm_min is not None else -1e9, bpm_max if bpm_max is not None else 1e9

        def _in_bpm(r: dict) -> bool:
            a = r["analysis"]
            b = (a or {}).get("tempo", {}).get("bpm")
            return b is not None and lo <= float(b) <= hi

        rows = [r for r in rows if _in_bpm(r)]
    if key:
        kl = key.strip().lower()

        def _in_key(r: dict) -> bool:
            a = (r["analysis"] or {}).get("key") or {}
            camel = str(a.get("camelot") or "").lower()
            tonic_mode = f"{a.get('tonic')} {a.get('mode')}".lower()
            return kl in camel or kl in tonic_mode

        rows = [r for r in rows if _in_key(r)]
    if genre:
        gl = genre.strip().lower()

        def _in_genre(r: dict) -> bool:
            for g in (r["analysis"] or {}).get("genres") or []:
                if gl in str(g.get("name") or "").lower() or gl in str(g.get("path") or "").lower():
                    return True
            return False

        rows = [r for r in rows if _in_genre(r)]
    total = len(rows)
    page = rows[:limit]
    entries = [
        {
            "id": r["id"],
            "title": r["title"],
            "state": r["state"],
            "preset": r["preset"],
            "created_at": r["created_at"],
            "stems_count": r["stems_count"],
            "analysis": _light_analysis(r["analysis"]),
            "download_zip": f"/api/jobs/{r['id']}/download.zip",
        }
        for r in page
    ]
    return {"entries": entries, "total": total}


@router.delete("/{job_id}")
async def delete_library_entry(job_id: str, state: Annotated[AppState, Depends(get_state)]):
    job = state.store.get_job(job_id)
    if job is None:
        raise HTTPException(404, "trabajo no encontrado")
    state.manager.delete_job(job_id)
    return {"ok": True}