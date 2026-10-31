# API

Base: `http://localhost:3000`. Respuestas JSON salvo las descargas.
Errores: `400` (validación), `404` (no existe), `409` (estado incompatible),
`413` (archivo demasiado grande), `415/400` (extensión no permitida), `500`
(interno). Los errores de trabajo viajan en el estado (`state: "error"`,
`error_code`).

## Salud y metadatos

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/healthz` | Estado de directorios (200/503) |
| GET | `/readyz` | `ffmpeg` y `rubberband` disponibles |
| GET | `/api/version` | Versión de app, Python, ffmpeg, rubberband y presets |

## Trabajos

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/jobs` | Crea uno o varios trabajos. Campos: `file` o `files` (multipart), `preset`, `options_json` |
| GET | `/api/jobs?state=&limit=` | Lista (filtro por estado) |
| GET | `/api/jobs/{id}` | Trabajo + `stems` + `analysis` + `preprocess` + `download_zip` |
| DELETE | `/api/jobs/{id}` | Borra trabajo y archivos |
| POST | `/api/jobs/{id}/cancel` | Cancela (solo en ejecución) |
| POST | `/api/jobs/{id}/retry` | Reencola un trabajo fallido |
| GET | `/api/jobs/{id}/analysis` | `analysis.json` |
| PATCH | `/api/jobs/{id}/analysis` | Corrección manual (`bpm`, `tonic`, `mode`, `camelot`, `genres`, `time_signature`) |
| POST | `/api/analyze` | Solo análisis de un archivo (sin separar) |

`options_json` admite: `engine`, `model_id`, `stems[]`, `analyze_only`,
`preprocess`, `sample_rate`, `output{format,bit_depth}`, `max_duration_s`.

Formato de `analysis` (**schema 2**):

```jsonc
{
  "schema_version": 2,
  "source":  { "filename": "x.wav", "duration_s": 12.0, "sample_rate": 22050, "channels": 1 },
  "tempo":   { "bpm": 120.0, "confidence": 0.9, "alternatives": [...],
               "beats_s": [...], "downbeats_s": [...] },
  "key":     { "tonic": "C", "mode": "major", "camelot": "8B", "confidence": 0.7 },
  "genres":  [ { "name": "...", "path": "...", "probability": 0.4, "approximate": true } ],
  "genre_engine": "app.styles.heuristic_v1",
  "loudness": { "lufs": -11.9, "peak_db": -1.4, "dynamic_range": null },
  "time_signature": "4/4",                       // v2: "3/4" | "4/4" | null
  "chords":  [ { "t": 0.0, "dur": 2.0, "label": "C", "confidence": 0.68, "approximate": true } ],
  "sections":[ { "t": 0.0, "dur": 12.0, "label": "verse", "confidence": 0.5, "approximate": true } ],
  "mood":    [ { "label": "danceable", "confidence": 0.6 } ],
  "analysis_v2": { "engine": "app.analysis.v2", "analyzed_s": 12.0, "truncated": false },
  "engine_versions": { "librosa": "...", "numpy": "...", "analysis_v2": "app.analysis.v2" }
}
```

## Stems, picos y exportaciones

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/jobs/{id}/stems/{name}.{fmt}` | Descarga/streaming con `Range` (`wav`, `flac`, `mp3`) |
| GET | `/api/jobs/{id}/peaks/{name}` | Picos para dibujar la onda |
| GET | `/api/jobs/{id}/download.zip` | ZIP con stems + `analysis.json` |
| POST | `/api/jobs/{id}/render` | Renderiza la mezcla (ver abajo) |
| GET | `/api/jobs/{id}/render.{fmt}` | Descarga del render con `Range` |

`POST /api/jobs/{id}/render` (Fase 5):

```jsonc
{
  "stems": [ { "name": "vocals", "gain": 1.0, "pan": 0.0, "mute": false, "solo": false } ],
  "tempo": 1.25,      // ratio de reproducción (0.25–4; 2.0 = doble de rápido)
  "pitch": 0,         // semitonos (-12–12)
  "format": "wav"     // wav | flac | mp3
}
```

Respuesta: `{ ok, format, url, filename, size, duration_s, sample_rate, channels, tempo, pitch }`.
Requiere `state == "done"` y al menos un stem conocido; sin `rubberband`
devuelve `503` si se pide tempo/tono.

## Motores, modelos y biblioteca

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/engines` | Motores, disponibilidad y motivos |
| GET | `/api/presets` | Presets (disponibles según modelos descargados) |
| GET | `/api/models` | Catálogo + estado (installed/verified/size/license) |
| POST | `/api/models/{id}/download` | Descarga (acción explícita; `403` si `LS_ALLOW_MODEL_DOWNLOADS=false`) |
| POST | `/api/models/{id}/verify` | Verifica SHA-256 |
| DELETE | `/api/models/{id}` | Elimina el modelo |
| GET | `/api/library?q=&bpm_min=&bpm_max=&key=&genre=&limit=` | Biblioteca con filtros |
| DELETE | `/api/library/{id}` | Borra un trabajo desde la biblioteca |
| WS | `/api/ws` | Eventos `progress`, `stage`, `done`, `error`, `cancelled` |

## Presets

| Preset | Motor | Stems | IA |
|---|---|---|---|
| `dsp` | `dsp_hpss` | melodic, percussive | no |
| `drums` | `dsp_drumsep` | kick, snare, toms, hats | no |
| `vocals_lead` | `dsp_leadbacking` | lead, backing | no |
| `fast` | `demucs_native` | vocals, drums, bass, other | `htdemucs` |
| `6stems` | `demucs_native` | + guitar, piano | `htdemucs_6s` |
| `ensemble` | `ensemble` | vocals, drums, bass, other | `htdemucs` + `htdemucs_6s` |
| `balanced` / `quality` | `audio_separator` | vocals, drums, bass, other | roformer / MDX |
| `vocal_instrumental` | `audio_separator` | vocals, instrumental | roformer |
