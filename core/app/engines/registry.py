from pathlib import Path
from typing import Any

from app.engines.audio_separator_engine import AudioSeparatorEngine
from app.engines.base import SeparationEngine
from app.engines.demucs_engine import DemucsNativeEngine
from app.engines.dsp_drumsep import DspDrumsepEngine
from app.engines.dsp_fullkit import DspFullKitEngine
from app.engines.dsp_hpss import DspHpssEngine
from app.engines.dsp_leadbacking import DspLeadBackingEngine
from app.engines.dsp_midside import DspMidSideEngine
from app.engines.ensemble import EnsembleEngine

_ENGINES: list[SeparationEngine] = [
    DspHpssEngine(),
    DspMidSideEngine(),
    DspFullKitEngine(),
    DspDrumsepEngine(),
    DspLeadBackingEngine(),
    DemucsNativeEngine(),
    AudioSeparatorEngine(),
    EnsembleEngine(),
]

PRESET_DEFS: list[dict[str, Any]] = [
    {
        "id": "dsp",
        "name": "Sin IA (DSP)",
        "description": "Separa melódico/percusivo con librerías clásicas. Sin modelos.",
        "engine": "dsp_hpss",
        "stems": ["melodic", "percussive"],
        "requires_ai": False,
    },
    {
        "id": "dsp_full",
        "name": "Todas las pistas (DSP)",
        "description": "Separa voces, batería, bajo y resto. Aproximado, sin modelos.",
        "engine": "dsp_fullkit",
        "stems": ["vocals", "drums", "bass", "other"],
        "requires_ai": False,
    },
    {
        "id": "drums",
        "name": "Batería (DrumSep)",
        "description": "Separa kick, snare, toms y hats por bandas (aproximado, sin modelos).",
        "engine": "dsp_drumsep",
        "stems": ["kick", "snare", "toms", "hats"],
        "requires_ai": False,
    },
    {
        "id": "vocals_lead",
        "name": "Voz principal / coros",
        "description": "Separa la voz en lead y backing (aproximado, HPSS + banda vocal).",
        "engine": "dsp_leadbacking",
        "stems": ["lead", "backing"],
        "requires_ai": False,
    },
    {
        "id": "ensemble",
        "name": "Ensemble (IA)",
        "description": "Promedia htdemucs + htdemucs_6s sobre vocals/drums/bass/other.",
        "engine": "ensemble",
        "stems": ["vocals", "drums", "bass", "other"],
        "requires_ai": True,
    },
    {
        "id": "fast",
        "name": "Rápido",
        "description": "htdemucs, shifts=1 (vocal/batería/bajo/otros).",
        "engine": "demucs_native",
        "stems": ["vocals", "drums", "bass", "other"],
        "requires_ai": True,
    },
    {
        "id": "balanced",
        "name": "Equilibrado",
        "description": "htdemucs_ft.",
        "engine": "audio_separator",
        "stems": ["vocals", "drums", "bass", "other"],
        "requires_ai": True,
    },
    {
        "id": "quality",
        "name": "Calidad máxima",
        "description": "Roformer/MDXC sobre el instrumental + htdemucs_ft.",
        "engine": "audio_separator",
        "stems": ["vocals", "drums", "bass", "other"],
        "requires_ai": True,
    },
    {
        "id": "6stems",
        "name": "6 stems",
        "description": "htdemucs_6s (+guitar, piano).",
        "engine": "demucs_native",
        "stems": ["vocals", "drums", "bass", "other", "guitar", "piano"],
        "requires_ai": True,
    },
    {
        "id": "vocal_instrumental",
        "name": "Voz / Instrumental",
        "description": "MDX-Net o Roformer (par vocal/instrumental).",
        "engine": "audio_separator",
        "stems": ["vocals", "instrumental"],
        "requires_ai": True,
    },
]


def get_engines() -> list[SeparationEngine]:
    return list(_ENGINES)


def get_engine(engine_id: str) -> SeparationEngine | None:
    return next((e for e in _ENGINES if e.id == engine_id), None)


def _model_present(model_id: str | None, model_root: Path | None) -> bool:
    if not model_id or not model_root:
        return False
    import app.models.catalog as cat

    return cat.is_model_present(model_id, model_root)


def _engine_reason(e: SeparationEngine, model_id: str | None, model_root: Path | None) -> str:
    reason = getattr(e, "unavailable_reason", None)
    if reason:
        return reason(model_id, model_root)
    return "motor no instalado"


def all_available(model_root: Path | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    import app.models.catalog as cat

    for e in _ENGINES:
        avail = e.is_available()
        reason: str | None = None
        missing: list[str] = [m.id for m in cat.CATALOG if m.engine_id == e.id and not _model_present(m.id, model_root)]
        if not avail:
            reason = _engine_reason(e, None, model_root)
        else:
            for m_id in missing:
                r = _engine_reason(e, m_id, model_root)
                if r:
                    reason = r
                    break
        if avail and reason is None and missing:
            avail = False
            reason = "descargar en el Centro de modelos: " + ", ".join(missing)
        out[e.id] = {
            "id": e.id,
            "name": getattr(e, "name", e.id),
            "description": getattr(e, "description", ""),
            "requires_ai": e.requires_ai,
            "available": avail,
            "stems": e.supported_stems() if avail else [],
            "reason_unavailable": reason,
        }
    return out


def presets(model_root: Path | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in PRESET_DEFS:
        entry = dict(p)
        available = not p["requires_ai"]
        reason: str | None = None
        if p["requires_ai"]:
            model_id = preset_model_id(p["id"])
            eng = get_engine(p["engine"])
            if eng is None or not eng.is_available(model_id) or _engine_reason(eng, model_id, model_root):
                reason = _engine_reason(eng, model_id, model_root)
            else:
                import app.models.catalog as cat

                missing = [m for m in cat.preset_models(p["id"]) if not _model_present(m, model_root)]
                if missing:
                    reason = "descargar en el Centro de modelos: " + ", ".join(missing)
                else:
                    available = True
        entry["available"] = available
        entry["reason_unavailable"] = None if available else reason
        out.append(entry)
    return out


def preset_model_id(preset_id: str) -> str | None:
    import app.models.catalog as cat

    return cat.preset_model(preset_id)