# LocalStem Studio

Separador de stems (voz/batería/bajo/otros), analizador musical (BPM, key/Camelot,
género) y estudio de mezcla. **100 % local** en Docker. La IA es un motor opcional:
la app funciona sin modelos (modo DSP). Ver `plan-app-studio.md` (plan completo).

## Estado

**Fase 0 (cimientos): ✅** repo + Spec Kit + contenedor con FastAPI sirviendo el
build de React, `start.sh`/`clean.sh`, healthcheck. Ver `specs/001-fase-0/`.

**Fase 1 (núcleo sin IA): ✅** ingesta + ffprobe, cola SQLite + worker, API
`/jobs`, `/analyze`, WebSocket de progreso, análisis BPM/key/loudness, motores DSP
`dsp_hpss`/`dsp_midside`, peaks, ZIP nombrado `{Título} [{BPM}bpm {Key}]/`,
formatos wav/flac/mp3, multiarchivo y cancelación con limpieza. **29 tests en verde.
Ver `specs/002-fase-1/`.**

**Fase 2 (motores IA): ✅ orquestación + Centro de modelos.** Motores
`demucs_native` y `audio_separator` con import perezoso (sin PyTorch instalado →
indisponible con motivo claro); Centro de modelos (catálogo, descarga con
verificación SHA-256, `verify`, borrado; **ninguna descarga automática**);
disponibilidad dinámica de presets (DSP siempre; IA solo con motor+modelo);
error `ENGINE_UNAVAILABLE`/`MODEL_MISSING` en pipeline; tab "Modelos" en la UI;
`scripts/models.sh list|prefetch|remove|verify`. Imagen Docker construida con
PyTorch CPU + demucs + audio-separator (`localstem/app:local`, torch 2.4.1+cpu);
`htdemucs` y `htdemucs_6s` descargados y verificados con **SHA-256 pineado**
(`verified=true`); separación **real** probada: presets `fast` (4 stems) y
`6stems` (6 stems) con demucs, y `balanced`/`quality`/`vocal_instrumental` con
audio_separator (BS-Roformer Viperx-1297 y UVR-MDX-NET Inst HQ 3, gestionados por
el motor). Ver `specs/004-fase-2/` y `docs/LICENSES.md`.

**Fase 3 (Frontend MVP): ✅** UI en React (Vite, TS estricto, i18n es/en, tema oscuro).
Pantallas **Subir** (drag&drop + carpeta, presets, formato), **Cola** (progreso por
WebSocket, cancelar, ZIP, borrar) y **Estudio** (reproducción sincronizada con un único
`AudioContext`, faders/pan/mute/solo por pista, loop A-B, medidor maestro, formas de onda
desde peaks con seek, análisis editable BPM/key vía `PATCH`, descarga de stems). Stems con
soporte **HTTP Range** para seek. Sin Tailwind/WaveSurfer: CSS plano + canvas propio.
Ver `specs/003-fase-3/`.

**Fase 4 (Estilos, biblioteca, metrónomo): ✅** Detección **heurística de estilos**
con jerarquía (`Electronic → House → Deep House`, …) y probabilidades, siempre
marcada "aproximado"; tab **Biblioteca** (búsqueda + filtros BPM/key/género, abrir
en Estudio, borrar); padrón manual de BPM (input, ½×, 2×, Tap), estilos y
compás vía `PATCH`; **metrónomo** con la rejilla real de beats; modo
**solo-análisis**; limpieza automática por TTL (24 h). **48 tests** en verde,
E2E verificado en contenedor (imagen con torch): análisis `analyze_only` +
biblioteca con BPM/key/géneros. Ver `specs/005-fase-4/`.

**Fase 5 (funciones avanzadas): ✅ (iteraciones 1–3)**
Iteración 1: sliders de **tempo (%) y tono (semitonos)** en vivo vía Web Audio
(`playbackRate`/`detune`) con transporte/loop/metrónomo sincronizados;
**renderizar mezcla** (`POST /jobs/{id}/render`): niveles/pan/mute/solo + tempo/tono
offline con **Rubber Band** (`rubberband-cli` en la imagen), wav/flac/mp3 con
`Range`; **espectrograma** en vivo (canvas propio, sin librerías). E2E en contenedor
con render real (duración ~½ al doblar el tempo).
Iteración 2: **análisis v2** (schema 2) con **compás** (3/4 vs 4/4), **acordes**
por compás, **estructura/secciones** y **etiquetas de ánimo** (heurístico,
determinista, marcado «aproximado»); **DrumSep** (preset `drums`, sin modelos:
kick/snare/toms/hats por bandas); **vista previa** (sample mode: solo la pista
elegida en loop 0–8 s).
Iteración 3: **ensemble** (preset `ensemble`: promedia htdemucs + htdemucs_6s
sobre vocals/drums/bass/other; catálogo con presets multi-modelo y validación de
todos los modelos); **voz principal/coros** (preset `vocals_lead`: lead/backing
por HPSS + banda vocal, aproximado); **pre-proceso** de entrada opcional
(quita offset DC y normaliza el pico a −1 dBFS antes de separar; checkbox en
Subir y metadatos en `GET /api/jobs/{id}`). **71 tests** en verde. Con esto
**Fase 5 queda completa** (benchmarks en `specs/006-fase-5/`). Ver
`specs/006-fase-5/`.

**Fase 6 (endurecimiento y entrega): ✅** Seguridad local §10.3 verificada
(saneado de nombres sin *path traversal*, extensiones permitidas + validación real
con `ffprobe`, `LS_MAX_UPLOAD_MB`/`LS_MAX_DURATION_S`/`LS_ALLOW_MODEL_DOWNLOADS`,
guardas de `job_id`, cabeceras `nosniff`/`DENY`/CSP sin CDN, cero `shell=True`,
telémetría ninguna, puerto ligado a `127.0.0.1`); accesibilidad (foco visible,
`aria-*` en faders/pan/mute/solo/transporte, `role="alert"`, contraste y
`prefers-reduced-motion`); rendimiento (una sola decodificación por trabajo,
análisis v2 con `chroma_stft` acotado a 300 s, `/api/version`); imagen
**reproducible** con imágenes base fijadas por digest y etiquetas OCI;
documentación completa (`docs/INSTALL.md`, `docs/ARCHITECTURE.md`, `docs/API.md`,
`docs/LICENSES.md`); `clean.sh` corregido (su `--dry-run` **no** borra) y con
verificación de **cero residuos**. Además se corrigió un fallo de entrega
descubierto por el DoD: con `read_only: true` las cachés JIT de numba/librosa no
tenían dónde escribirse y **todo job fallaba**; ahora apuntan al tmpfs `/work`.
Ver `specs/007-fase-6/`.

**Cierre (4–5)**: los modelos que descarga audio-separator (`roformer_bs`,
`mdx_extra_q`) ya tienen **SHA-256 fijado en el catálogo y se verifican**: antes
de separar se comprueba el archivo, el Centro los marca "verificado", y si
cambia el contenido el preset queda **bloqueado** con el motivo visible. Además
hay **tests de frontend** (Vitest + jsdom, 26 tests) para el motor de audio
(reloj, tempo/pitch, loop, metrónomo), la API, los componentes y la paridad de
traducciones; el job web de CI los ejecuta.

**Cierre (1–3)**: los handlers `POST /render` y `POST /analyze` ya no bloquean
el event loop (se ejecutan en el threadpool, con test de regresión que lo
verifica), `LS_DEVICE` está cableado de verdad (fuerza `--device cpu` en demucs) y
hay **CI** (`.github/workflows/ci.yml`: backend con instalación
`--require-hashes` + ruff + pytest, frontend con tsc + build, e imagen con smoke
del contenedor) más `core/requirements.lock.txt` con hashes SHA-256 regenerable
(`scripts/requirements-lock.sh`).

Siguiente: mantenimiento de la app local (mejoras puntuales).

> Volúmenes de runtime usados en las pruebas de inferencia real
> (el `/tmp` del host se resetea entre sesiones; los modelos pesan ~800 MB):
> `~/.runtime/models` (Centro de modelos) y `~/.runtime/data` (SQLite + job stalls).

## Requisitos

- Docker Engine + plugin `docker compose`
- (Opcional) NVIDIA Container Toolkit para el perfil GPU (ver `docs/INSTALL.md`)

**Instalación completa (Ubuntu, Docker + perfil GPU): `docs/INSTALL.md`**
**Arquitectura: `docs/ARCHITECTURE.md`** · **API: `docs/API.md`** · **Licencias: `docs/LICENSES.md`**

## Uso

```bash
./start.sh              # desarrollo: API Docker + npm run dev en localhost:5173
./start.sh --prod       # producción: build + up + espera healthy + abre localhost:3000
./clean.sh              # limpieza TOTAL: contenedores, volúmenes (data y models),
                        # redes, imágenes propias y base, TODO el caché de build
                        # de Docker y node_modules/.venv
./clean.sh --keep-models # igual, pero conserva los modelos IA descargados
./clean.sh --keep-base  # igual, pero conserva las imágenes base node/python
./clean.sh --soft       # solo contenedores/redes/volúmenes (conserva imágenes y cachés)
./clean.sh --dry-run    # lista lo que borraría, sin borrar nada
```

## Estructura

```
.specify/   Spec Kit (constitución, plantillas)
specs/      Especificaciones por feature con DoD
core/       Backend Python (FastAPI)
web/        Frontend React (Vite + TS)
infra/      Dockerfile, entrypoint, healthcheck
docs/       Documentación (INSTALL, ARCHITECTURE, API, LICENSES)
scripts/    models.sh, bench.sh, gen_test_audio.py, requirements-lock.sh
```

## Fases

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Cimientos: contenedor hola mundo, Spec Kit, scripts | ✅ |
| 1 | Núcleo sin IA: ingesta, cola, análisis BPM/key, motores DSP | ✅ |
| 2 | Motores de IA: audio-separator/Demucs, Centro de modelos | ✅ imagen Docker torch CPU |
| 3 | Frontend MVP: subir, cola, Estudio | ✅ |
| 4 | Estilos, biblioteca, metrónomo | ✅ |
| 5 | Funciones avanzadas (tempo/tono, render, espectrograma, análisis v2, DrumSep, vista previa, ensemble, lead/coros, pre-proceso) | ✅ |
| 6 | Endurecimiento y entrega (seguridad, a11y, docs, imagen reproducible, integridad de modelos, tests web) | ✅ **89 backend + 26 web** |