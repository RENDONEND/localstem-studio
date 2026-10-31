"""Motor audio-separator (MDX-Net/Roformer). Import perezoso; modelos gestionados por sí mismo.

El archivo de modelo debe estar presente en `model_root/<model_id>/` (el motor lo busca
bajo `model_file_dir`); si falta, motivo claro. Orquestación: la descarga de estos
modelos la hace el propio motor en el arranque de Docker (no nuestro Centro).
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

from app.engines.runner import run_separation

# Nombre de archivo real de audio-separator por modelo del catálogo (0.27):
# para entradas multi-archivo (dict ckpt->yaml) hay que pasar el nombre del
# .ckpt; para single-file, el nombre del .onnx (que es el valor del registro).
MODEL_FILENAME = {
    "roformer_bs": "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
    "mdx_extra_q": "UVR-MDX-NET-Inst_HQ_3.onnx",
}


def verify_model_file(model_id: str, model_root: Path) -> tuple[bool, str]:
    """Comprueba el SHA-256 del modelo gestionado contra el pin del catálogo.

    Devuelve `(ok, motivo)`. Un modelo corrupto o manipulado no se usa nunca:
    se rechaza antes de cargarlo en audio-separator.
    """
    import app.models.catalog as cat

    m = cat.get_model(model_id)
    if m is None or not m.sha256:
        return True, ""  # sin pin: no hay nada que comprobar
    path = cat.model_path(m, Path(model_root))
    if not path.exists():
        return False, f"modelo '{model_id}' no presente en el Centro"
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    digest = h.hexdigest()
    if digest.lower() != m.sha256.lower():
        return False, (
            f"modelo '{model_id}' corrupto o distinto al esperado "
            f"(sha256 {digest[:12]}… ≠ {m.sha256[:12]}…): bórralo y descárgalo de nuevo"
        )
    return True, ""

_STEM_ALIASES = {"no_vocals": "instrumental", "vocals": "vocals"}


class AudioSeparatorEngine:
    id = "audio_separator"
    name = "audio-separator (UVR)"
    description = "MDX-Net / Roformer vía audio-separator. Requiere librería + modelo."
    requires_ai = True

    @staticmethod
    def _installed() -> bool:
        return importlib.util.find_spec("audio_separator") is not None

    def is_available(self, model_id: str | None = None) -> bool:
        return self._installed()

    def unavailable_reason(self, model_id: str | None = None, model_root: Path | None = None) -> str:
        if not self._installed():
            return "audio-separator no instalado (perfil de Docker de Fase 2)"
        if model_id and model_root:
            ok, reason = verify_model_file(model_id, model_root)
            if not ok:
                return reason
        return ""

    def supported_stems(self, model_id: str | None = None) -> list[str]:
        return ["vocals", "drums", "bass", "other", "instrumental"]

    def separate(
        self,
        audio_path: Path,
        out_dir: Path,
        *,
        model_id: str | None,
        stems: list[str] | None,
        options: Any,
        on_progress,
        cancel_flag: Any,
    ) -> dict[str, Path]:
        model_id = model_id or "roformer_bs"
        model_root = str((options or {}).get("model_root") or "")
        fmt = str((options or {}).get("fmt", "wav"))
        model_filename = MODEL_FILENAME.get(model_id, model_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        script = _separator_script(model_id, model_filename, model_root, fmt)
        cmd = [sys.executable, "-c", script, str(audio_path), str(out_dir)]
        run_separation(cmd, title="audio-separator", cancel_flag=cancel_flag, on_progress=on_progress)

        result: dict[str, Path] = {}
        wanted = {s.lower() for s in (stems or self.supported_stems())}
        if out_dir.exists():
            for found in sorted(out_dir.glob(f"*.{fmt}")):
                stem = _stem_from_filename(found.stem, audio_path.stem, model_filename)
                if stem in wanted:
                    result[stem] = found
        if not result:
            raise RuntimeError("audio-separator no produjo stems legibles")
        on_progress(1.0, "Completado")
        return result


def _stem_from_filename(real_stem: str, base: str, model_filename: str) -> str:
    """Extrae el stem de un nombre real de audio-separator 0.27.

    Patrones: `<base>_(Stem)_<model><ext>` (MDXC/Roformer) o
    `<base>_Stem_<model><ext>` (MDX). Aplica alias (`no_vocals` -> instrumental).
    """
    m = re.search(r"\(([^()]+)\)", real_stem)
    cand = m.group(1).strip().lower() if m else real_stem.lower()
    if not m:
        base_l = base.lower()
        if cand.startswith(base_l + "_"):
            cand = cand[len(base_l) + 1 :]
        suffix = Path(model_filename).stem.lower()
        for stop in (suffix, Path(suffix).stem.lower()):
            if cand.endswith("_" + stop):
                cand = cand[: -len(stop) - 1]
    return _STEM_ALIASES.get(cand, cand)


def _separator_script(model_id: str, model_filename: str, model_root: str, fmt: str) -> str:
    """Script aislado: un solo separador para el modelo pedido (orquestación MVP).

    API de audio-separator 0.27: `output_dir` y `output_format` en el constructor;
    `load_model(model_filename)` descarga el modelo a `model_file_dir` si falta;
    `separate(input)` produce los stems en `output_dir`.
    """
    model_file_dir = str(Path(model_root) / model_id) if model_root else None
    out_fmt = fmt.upper()
    if model_file_dir is None:
        return (
            "import sys\n"
            "from audio_separator.separator import Separator\n"
            f"sep = Separator(output_dir=sys.argv[2], output_format={out_fmt!r})\n"
            f"sep.load_model({model_filename!r})\n"
            "sep.separate(sys.argv[1])\n"
        )
    return (
        "import sys\n"
        "from audio_separator.separator import Separator\n"
        f"sep = Separator(model_file_dir={model_file_dir!r}, output_dir=sys.argv[2], output_format={out_fmt!r})\n"
        f"sep.load_model({model_filename!r})\n"
        "sep.separate(sys.argv[1])\n"
    )