from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core import config
from app.core.state import AppState, get_state
from app.models.center import ModelError

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
def list_models(state: Annotated[AppState, Depends(get_state)]):
    return {"models": state.models.list()}


@router.post("/{model_id}/download")
def download_model(model_id: str, state: Annotated[AppState, Depends(get_state)]):
    # §10.3 / §19.3: nada se descarga sin acción explícita; este interruptor
    # permite bloquear las descargas por completo (política local).
    if not config.settings.allow_model_downloads:
        raise HTTPException(403, "descargas de modelos deshabilitadas (LS_ALLOW_MODEL_DOWNLOADS=false)")
    try:
        return state.models.download(model_id)
    except ModelError as e:
        raise HTTPException(400, f"{e.code}: {e}") from e


@router.post("/{model_id}/verify")
def verify_model(model_id: str, state: Annotated[AppState, Depends(get_state)]):
    try:
        return state.models.verify(model_id)
    except ModelError as e:
        raise HTTPException(400, f"{e.code}: {e}") from e


@router.delete("/{model_id}")
def delete_model(model_id: str, state: Annotated[AppState, Depends(get_state)]):
    try:
        state.models.delete(model_id)
    except ModelError as e:
        raise HTTPException(400, f"{e.code}: {e}") from e
    return {"status": "deleted", "id": model_id}