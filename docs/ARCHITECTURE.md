# Arquitectura

## Vista general

```
web (React+Vite)  ──HTTP/WS──►  FastAPI (uvicorn)  ──►  SQLite (WAL)
                                        │
                                        ├─► JobManager (cola asyncio, 1 worker)
                                        │      └─► run_pipeline: probe → decode → analyze → [preprocess] → separate → post
                                        │            ├─ analysis (librosa/numpy, schema 2)
                                        │            └─ engines: dsp_hpss · dsp_midside · dsp_drumsep · dsp_leadbacking
                                        │                        demucs_native · audio_separator · ensemble
                                        └─► render (mezcla numpy + rubberband) + descargas con HTTP Range
```

- Un único proceso: API + worker comparten el mismo `asyncio` loop; el trabajo
  pesado se ejecuta con `asyncio.to_thread` para no bloquear el bucle de eventos.
- El contenedor es `read_only` con `tmpfs` en `/work`, usuario sin privilegios
  (`appuser`, uid 10001) y `no-new-privileges`.

## Backend (`core/app`)

| Módulo | Responsabilidad |
|---|---|
| `main.py` | App FastAPI, middlewares (seguridad), `/api/version`, montaje del `dist` web |
| `api/security.py` | §10.3: saneado de nombres, extensiones permitidas, guardas de `job_id`, cabeceras, tope de cuerpo |
| `api/jobs.py` | CRUD de trabajos, análisis, stems, peaks, ZIP, **render de mezcla** |
| `api/models.py` | Centro de modelos (listar/descargar/verificar/borrar) |
| `api/library.py` | Biblioteca con filtros en SQL (BPM/key/género/texto) |
| `api/ws.py` | Progreso por WebSocket (etapa, %, mensajes) |
| `jobs/manager.py` | Cola, worker, cancelación, TTL/janitor, ZIP final |
| `jobs/pipeline.py` | Etapas del pipeline y errores tipados (`PipelineError.code`) |
| `analysis/music.py` | Tempo (autocorrelación armónica), tonalidad (Krumhansl-Schmuckler), loudness |
| `analysis/styles.py` | Estilos heurísticos con jerarquía (`approximate: true`) |
| `analysis/v2.py` | Compás, acordes, secciones y ánimo (heurístico, acotado a 300 s) |
| `audio/utils.py` | `probe`/decode/encode (ffmpeg), peaks, ZIP, `folder_name` |
| `audio/mix.py` | Mezcla (gain/pan/mute/solo) y *timeshift* con rubberband |
| `audio/preprocess.py` | Pre-proceso: offset DC + normalización a −1 dBFS |
| `engines/*` | Motores de separación (`base.py` = contrato) y registro/presets |
| `models/*` | Catálogo (con SHA-256) y Centro de modelos |
| `storage/store.py` | SQLite (jobs, tracks, stems, analysis, models) |

### Contrato de motor (`engines/base.py`)

```python
is_available(model_id) -> bool
unavailable_reason(model_id, model_root) -> str   # opcional
supported_stems(model_id) -> list[str]
separate(audio_path, out_dir, *, model_id, stems, options,
         on_progress, cancel_flag) -> dict[str, Path]
```

Añadir un motor = implementar el contrato + registrarlo en `engines/registry.py`
(la UI, los presets y la disponibilidad se derivan del registro).

## Frontend (`web/src`)

- `api.ts`: cliente HTTP tipado + WebSocket.
- `audio.ts`: motor Web Audio (**un solo `AudioContext`** = reloj común, así los
  stems están sincronizados con precisión de sample), transporte en tiempo de
  buffer, `playbackRate`/`detune` para tempo/tono, metrónomo con rejilla real.
- `features/`: `Upload` · `Queue` · `Studio` · `Library` · `Models`.
- `components/`: `WaveView` (canvas propio desde peaks) y `Meter`.
- Sin librerías de audio externas ni CDN: todo se empaqueta en el build.

## Datos y persistencia

- `SQLite` en `/data` (WAL), esquemas en `storage/store.py` (migraciones
  idempotentes con `CREATE TABLE IF NOT EXISTS`).
- Stems en `/data/jobs/{job_id}/stems/`; picos en `peaks/`; render en
  `exports/`; ZIP en `download.zip` con carpeta `{Título} [{BPM}bpm {Key}]/`.
- Modelos en `/models/{model_id}/` (verificados por SHA-256).
- TTL: janitor que purga trabajos terminados pasado `LS_TTL_HOURS` (24 h).

## Decisiones que conviene conocer

- **CPU por defecto** (`TORCH_VARIANT=cpu`): el perfil GPU existe pero no es el
  camino soportado.
- **Import perezoso** de PyTorch/demucs/audio-separator: sin ellos, los motores IA
  se reportan no disponibles con motivo claro y la app sigue funcionando en DSP.
- **audio-separator 0.27** no recibe `use_cuda`; el motor fija `output_dir` y
  `output_format` en el constructor y llama `load_model` con el **nombre real de
  archivo** (`.ckpt` para roformer, `.onnx` para MDX), nunca con el nombre visible.
- **Todo el audio se decodifica una vez** por trabajo y se reutiliza (el pipeline
  pasa el PCM mono al análisis; los picos se calculan por stem a 22.05 kHz).
