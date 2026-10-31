from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.state import AppState, get_state

router = APIRouter(prefix="/api/settings", tags=["settings"])

class SettingsPatch(BaseModel):
    allowDownloads: bool | None = None
    maxUploadMb: int | None = None
    defaultPreset: str | None = None
    device: str | None = None

@router.get("")
async def get_settings(state: Annotated[AppState, Depends(get_state)]):
    s = state.store.get_setting("app_settings", {})
    return {
        "allowDownloads": s.get("allowDownloads", True),
        "maxUploadMb": s.get("maxUploadMb", 2048),
        "defaultPreset": s.get("defaultPreset", "dsp"),
        "device": s.get("device", "cpu"),
    }

@router.put("")
async def put_settings(body: SettingsPatch, state: Annotated[AppState, Depends(get_state)]):
    cur = state.store.get_setting("app_settings", {})
    new = {**cur, **{k: v for k, v in body.model_dump().items() if v is not None}}
    state.store.set_setting("app_settings", new)
    return new

class PresetSpec(BaseModel):
    name: str
    spec: dict

@router.get("/presets")
async def list_presets(state: Annotated[AppState, Depends(get_state)]):
    return state.store.list_presets()

@router.post("/presets")
async def save_preset(body: PresetSpec, state: Annotated[AppState, Depends(get_state)]):
    if not body.name:
        raise HTTPException(400, "name requerido")
    state.store.save_preset(body.name, body.spec)
    return {"ok": True}

@router.delete("/presets/{name}")
async def delete_preset(name: str, state: Annotated[AppState, Depends(get_state)]):
    state.store.delete_preset(name)
    return {"ok": True}
