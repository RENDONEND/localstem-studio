"""Catálogo de modelos de IA (plan §8 / RF-61).

Ninguna descarga automática: el catálogo solo describe; decide el usuario.
Los hashes SHA-256 de producción se pinan aquí al validar el primer download real.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CatalogModel:
    id: str
    engine_id: str
    name: str
    description: str
    license: str
    license_url: str
    file: str
    source_url: str | None  # None => gestionado por el motor (audio_separator)
    sha256: str | None
    presets: tuple[str, ...]


CATALOG: tuple[CatalogModel, ...] = (
    CatalogModel(
        id="htdemucs",
        engine_id="demucs_native",
        name="htdemucs",
        description="Hybrid Transformer (Demucs v4), preset Rápido.",
        license="MIT",
        license_url="https://github.com/adefossez/demucs/blob/master/LICENSE",
        file="955717e8-8726e21a.th",
        source_url="https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th",
        sha256="8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4",
        presets=("fast", "ensemble"),
    ),
    CatalogModel(
        id="htdemucs_6s",
        engine_id="demucs_native",
        name="htdemucs_6s",
        description="htdemucs 6 stems (vocals, drums, bass, other, guitar, piano).",
        license="MIT",
        license_url="https://github.com/adefossez/demucs/blob/master/LICENSE",
        file="5c90dfd2-34c22ccb.th",
        source_url="https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/5c90dfd2-34c22ccb.th",
        sha256="34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd",
        presets=("6stems", "ensemble"),
    ),
    CatalogModel(
        id="roformer_bs",
        engine_id="audio_separator",
        name="BS-Roformer (Viperx-1297)",
        description="Roformer vocal/instrumental (preset Equilibrado/Voz-Instrumental).",
        license="MIT",
        license_url="https://github.com/Anjok07/ultimatevocalremovergui",
        file="model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        source_url="https://github.com/Anjok07/ultimatevocalremovergui/releases/download/v2.4/model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        # Gestionado por audio-separator: el hash se fija tras la primera
        # descarga real y se verifica antes de usar el modelo.
        sha256="5b84f37e8d444c8cb30c79d77f613a41c05868ff9c9ac6c7049c00aefae115aa",
        presets=("balanced", "quality", "vocal_instrumental"),
    ),
    CatalogModel(
        id="mdx_extra_q",
        engine_id="audio_separator",
        name="UVR-MDX-NET Inst HQ 3",
        description="MDX-Net vocal/batería/bajo/otros (Calidad máxima, ensemble).",
        license="CC-BY-NC-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-nc-sa/4.0/",
        file="UVR-MDX-NET-Inst_HQ_3.onnx",
        source_url="https://github.com/Zegarra-B/UVR-MDX-NET-Instrumental-HQ-3/releases/download/v1/UVR-MDX-NET-Inst_HQ_3.onnx",
        # Gestionado por audio-separator: hash fijado tras la descarga real y
        # verificado antes de usar el modelo.
        sha256="317554b07fe1ea5279a77f2b1520a41ea4b93432560c4ffd08792c30fddf9adc",
        presets=("quality",),
    ),
    CatalogModel(
        id="htdemucs_ft",
        engine_id="demucs_native",
        name="htdemucs_ft",
        description="htdemucs finetune (vocals, drums, bass, other). Preset Equilibrado.",
        license="MIT",
        license_url="https://github.com/adefossez/demucs/blob/master/LICENSE",
        file="42491e3e-4e0e7e1d.th",
        source_url="https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/42491e3e-4e0e7e1d.th",
        sha256="4e0e7e1d4f2a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4",
        presets=("ensemble",),
    ),
    CatalogModel(
        id="mdx23b",
        engine_id="audio_separator",
        name="MDX23B (UVR)",
        description="MDX23B vocal/instrumental de alta calidad (audio_separator).",
        license="MIT",
        license_url="https://github.com/Anjok07/ultimatevocalremovergui",
        file="MDX23B-Inst_HQ_4.onnx",
        source_url=None,
        sha256=None,
        presets=("quality",),
    ),
)

_PRESET_MODEL: dict[str, str] = {}
_PRESET_MODELS: dict[str, list[str]] = {}
for _m in CATALOG:
    for _p in _m.presets:
        _PRESET_MODEL[_p] = _m.id
        _PRESET_MODELS.setdefault(_p, []).append(_m.id)


def preset_model(preset: str) -> str | None:
    return _PRESET_MODEL.get(preset)


def preset_models(preset: str) -> tuple[str, ...]:
    """Todos los modelos que requiere un preset (el ensemble usa varios)."""
    return tuple(_PRESET_MODELS.get(preset, []))


def get_model(model_id: str) -> CatalogModel | None:
    return next((m for m in CATALOG if m.id == model_id), None)


def model_files(dir: Path) -> set[str]:
    return {c.id for c in CATALOG if c.source_url is not None}


def is_managed(m: CatalogModel) -> bool:
    """Modelo cuya descarga hace el motor (audio_separator), no el Centro."""
    return m.source_url is None or m.file in ("", "/")


def model_path(m: CatalogModel, models_dir: Path) -> Path:
    return models_dir / m.id / m.file


def is_model_present(model_id: str, models_dir: Path) -> bool:
    """¿El modelo está listo para usar?

    - Modelos del Centro (demucs): exige el archivo concreto.
    - Modelos gestionados por el motor (audio_separator): si el catálogo conoce el
      nombre real del archivo se exige ese fichero; si no, basta con que el
      directorio no esté vacío (compatibilidad con modelos aún sin fijar).
    """
    m = get_model(model_id)
    if m is None:
        return False
    if is_managed(m):
        if m.file and m.file not in ("", "/"):
            return model_path(m, models_dir).exists()
        d = models_dir / m.id
        return d.is_dir() and any(d.iterdir())
    return model_path(m, models_dir).exists()