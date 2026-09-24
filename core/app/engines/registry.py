from typing import Any

from app.engines.base import SeparationEngine
from app.engines.dsp_hpss import DspHpssEngine
from app.engines.dsp_midside import DspMidSideEngine

_ENGINES: list[SeparationEngine] = [
    DspHpssEngine(),
    DspMidSideEngine(),
]


def get_engines() -> list[SeparationEngine]:
    return list(_ENGINES)


def get_engine(engine_id: str) -> SeparationEngine | None:
    return next((e for e in _ENGINES if e.id == engine_id), None)


def all_available() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for e in _ENGINES:
        avail = e.is_available()
        out[e.id] = {
            "id": e.id,
            "name": getattr(e, "name", e.id),
            "description": getattr(e, "description", ""),
            "requires_ai": e.requires_ai,
            "available": avail,
            "stems": e.supported_stems() if avail else [],
            "reason_unavailable": None if avail else "requiere IA (Fase 2)",
        }
    return out


DEMO_AI_ENGINES: dict[str, dict[str, Any]] = {}


def presets() -> list[dict[str, Any]]:
    """Presets del plan (§5.3). En Fase 1 solo el DSP está operativo; el resto
    se activa en Fase 2 y aparece con available=False."""
    return [
        {
            "id": "dsp",
            "name": "Sin IA (DSP)",
            "description": "Separa melódico/percusivo con librerías clásicas. Sin modelos.",
            "engine": "dsp_hpss",
            "stems": ["melodic", "percussive"],
            "requires_ai": False,
            "available": True,
        },
        {
            "id": "fast",
            "name": "Rápido",
            "description": "htdemucs, shifts=1 (vocal/batería/bajo/otros).",
            "engine": "demucs_native",
            "stems": ["vocals", "drums", "bass", "other"],
            "requires_ai": True,
            "available": False,
            "reason_unavailable": "requiere modelos IA (Fase 2)",
        },
        {
            "id": "balanced",
            "name": "Equilibrado",
            "description": "htdemucs_ft.",
            "engine": "audio_separator",
            "stems": ["vocals", "drums", "bass", "other"],
            "requires_ai": True,
            "available": False,
            "reason_unavailable": "requiere modelos IA (Fase 2)",
        },
        {
            "id": "quality",
            "name": "Calidad máxima",
            "description": "Roformer/MDXC sobre el instrumental + htdemucs_ft.",
            "engine": "audio_separator",
            "stems": ["vocals", "drums", "bass", "other"],
            "requires_ai": True,
            "available": False,
            "reason_unavailable": "requiere modelos IA (Fase 2)",
        },
        {
            "id": "6stems",
            "name": "6 stems",
            "description": "htdemucs_6s (+guitar, piano).",
            "engine": "demucs_native",
            "stems": ["vocals", "drums", "bass", "other", "guitar", "piano"],
            "requires_ai": True,
            "available": False,
            "reason_unavailable": "requiere modelos IA (Fase 2)",
        },
        {
            "id": "vocal_instrumental",
            "name": "Voz / Instrumental",
            "description": "MDX-Net o Roformer (par vocal/instrumental).",
            "engine": "audio_separator",
            "stems": ["vocals", "instrumental"],
            "requires_ai": True,
            "available": False,
            "reason_unavailable": "requiere modelos IA (Fase 2)",
        },
    ]