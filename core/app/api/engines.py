from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.state import AppState, get_state
from app.engines import registry

router = APIRouter(prefix="/api", tags=["engines"])


@router.get("/engines")
def get_engines(state: Annotated[AppState, Depends(get_state)]):
    return registry.all_available(state.models_dir)


@router.get("/presets")
def get_presets(state: Annotated[AppState, Depends(get_state)]):
    return registry.presets(state.models_dir)