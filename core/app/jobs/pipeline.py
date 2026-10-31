from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.analysis.runner import analyze_mono
from app.audio import utils
from app.engines import registry
from app.storage.store import Store

ProgressCb = Callable[[str, float, str], None]  # (job_id, pct, message)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class PipelineError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


ALLOWED_CODECS = {
    "mp3", "aac", "flac", "alac", "vorbis", "opus", "mp2",
    "pcm_s16le", "pcm_s24le", "pcm_f32le", "wavpack",
}


def _divide(a: float, b: float) -> float:
    return a / b if b else 0.0


def run_pipeline(
    *,
    store: Store,
    job_id: str,
    input_path: Path,
    job_dir: Path,
    preset: str,
    options: dict[str, Any],
    cancel_flag,
    emit: ProgressCb,
) -> dict[str, Any]:
    """Ejecuta el pipeline por etapas (plan §4.4). Devuelve el análisis."""
    emit(job_id, 0.0, "Encolado")
    store.update_job(job_id, state="running", stage="probe", pct=1)

    # probe
    try:
        info = utils.probe(input_path)
    except Exception as e:
        raise PipelineError("PROBE_FAILED", f"No se pudo leer el archivo: {e}") from e
    if info["duration_s"] <= 0 or info["duration_s"] > _max_duration(options):
        raise PipelineError("INVALID_DURATION", f"Duración no válida: {info['duration_s']:.1f}s")
    if info.get("codec") not in ALLOWED_CODECS:
        raise PipelineError("PROBE_UNSUPPORTED", f"Códec no soportado: {info.get('codec')}")
    if info["sample_rate"] <= 0 or info["channels"] <= 0:
        raise PipelineError("PROBE_FAILED", "Metadatos de audio inválidos")

    emit(job_id, 4, "Metadatos leídos")
    store.update_job(job_id, stage="decode", pct=6)
    # Una sola decodificación: el PCM mono de análisis se reutiliza para analizar
    # (antes se decodificaba dos veces: validación + análisis).
    mono_analysis = utils.decode_to_mono(input_path, sr=22050)
    emit(job_id, 9, "Audio decodificado")

    # analyze
    store.update_job(job_id, stage="analyze", pct=12)
    analysis = analyze_mono(mono_analysis, 22050, filename=input_path.name)
    store.save_analysis(job_id, analysis)
    emit(job_id, 25, f"Análisis: {analysis['tempo']['bpm']} BPM · {analysis['key']['tonic']} {analysis['key']['mode']} ({analysis['key']['camelot']})")

    analyze_only = bool(options.get("analyze_only"))
    if analyze_only:
        store.update_job(job_id, state="done", stage="done", pct=100)
        emit(job_id, 100, "Análisis completado (sin separar)")
        return analysis

    # separate
    engine_id = options.get("engine") or _engine_for(preset)
    model_id = options.get("model_id") or registry.preset_model_id(preset)
    engine = registry.get_engine(engine_id) if engine_id else None
    if engine is None:
        raise PipelineError("ENGINE_UNAVAILABLE", f"Motor '{engine_id}' no registrado")
    models_dir = options.get("models_dir")
    # `unavailable_reason` se consulta siempre: no solo cuando el motor no está
    # instalado, sino también para detectar modelos ausentes o corruptos (§10.3).
    reason = getattr(engine, "unavailable_reason", lambda *a, **k: "")(model_id, Path(models_dir) if models_dir else None)
    if not engine.is_available(model_id):
        raise PipelineError("ENGINE_UNAVAILABLE", reason or "motor no instalado")
    if reason:
        raise PipelineError("ENGINE_UNAVAILABLE", reason)
    if engine.requires_ai and model_id and models_dir:
        import app.models.catalog as cat

        for needed in cat.preset_models(preset) or (model_id,):
            if not cat.is_model_present(needed, Path(models_dir)):
                raise PipelineError("MODEL_MISSING", f"Modelo '{needed}' no descargado (Centro de modelos)")

    # pre-proceso opcional antes de separar (offset DC + normalización de pico)
    sep_input = input_path
    if options.get("preprocess"):
        from app.audio.preprocess import preprocess_audio

        store.update_job(job_id, stage="preprocess", pct=27)
        pre_dir = job_dir / "preproc"
        pre_dir.mkdir(parents=True, exist_ok=True)
        sep_input = pre_dir / "input.wav"
        pre_meta = preprocess_audio(input_path, sep_input, sample_rate=int(options.get("sample_rate", 44100)))
        (pre_dir / "info.json").write_text(json.dumps(pre_meta))
        emit(job_id, 29, f"Pre-proceso: pico {pre_meta['peak_before']:.3f} → {pre_meta['peak_after']:.3f} ({pre_meta['gain_db']:+.1f} dB)")

    store.update_job(job_id, stage="separate", pct=30)
    stems_dir = job_dir / "stems"
    stems_target = options.get("stems")

    def _sep_progress(p: float, m: str):
        pct = 30 + p * 55
        store.update_job(job_id, pct=pct)
        emit(job_id, pct, m)

    result = engine.separate(
        sep_input,
        stems_dir,
        model_id=model_id,
        stems=stems_target,
        options=_engine_options(options),
        on_progress=_sep_progress,
        cancel_flag=cancel_flag,
    )
    if cancel_flag.is_set():
        raise InterruptedError("cancelado")

    # post: peaks + stems DB
    store.update_job(job_id, stage="post", pct=88)
    stems_rows: list[dict[str, Any]] = []
    for name, path in result.items():
        peaks = utils.compute_peaks(utils.decode_to_mono(path, sr=22050), 22050)
        peak_path = job_dir / "peaks" / f"{name}.json"
        peak_path.parent.mkdir(parents=True, exist_ok=True)
        peak_path.write_text(json.dumps(peaks))
        stem_row = {
            "stem_id": f"st_{job_id}_{name}",
            "job_id": job_id,
            "name": name,
            "path": str(path),
            "fmt": path.suffix.lstrip(".") or "wav",
            "size": path.stat().st_size,
            "peak_path": str(peak_path),
        }
        store.add_stem(**stem_row)
        stems_rows.append(stem_row)
        emit(job_id, 88 + len(stems_rows), f"Stem {name} listo")

    store.update_job(job_id, stage="done", pct=100)
    emit(job_id, 100, "Completado")
    return analysis


def _engine_for(preset: str) -> str:
    for p in registry.presets():
        if p["id"] == preset:
            return p["engine"]
    return "dsp_hpss"


def _engine_options(options: dict[str, Any]) -> dict[str, Any]:
    """Opciones del motor: sample_rate + formato/bit depth de salida (RF-05) +
    model_root + dispositivo (`LS_DEVICE`, solo lo usa demucs)."""
    from app.core import config

    opts: dict[str, Any] = {
        "sample_rate": int(options.get("sample_rate", 44100)),
        "device": options.get("device") or config.settings.device,
    }
    if options.get("models_dir"):
        opts["model_root"] = options["models_dir"]
    output = options.get("output") or {}
    fmt = output.get("format", "wav")
    if fmt in ("wav", "flac", "mp3"):
        opts["fmt"] = fmt
        opts["bit_depth"] = int(output.get("bit_depth", 24))
    return opts


def _max_duration(options: dict[str, Any]) -> float:
    """Límite de duración: configurable por trabajo (options) o por entorno
    (LS_MAX_DURATION_S, plan §10.3)."""
    from app.core import config

    return float(options.get("max_duration_s") or config.settings.max_duration_s)