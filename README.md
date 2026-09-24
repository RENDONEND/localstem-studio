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

Siguiente: **Fase 2 (motores IA)** — requiere responder las preguntas de §18 del plan
(GPU NVIDIA, offline) y **Fase 3 (UI MVP)**.

## Requisitos

- Docker Engine + plugin `docker compose`
- (Opcional) NVIDIA Container Toolkit para el perfil GPU (Fase 2)

## Uso

```bash
./start.sh              # build + up + espera healthy + abre localhost:3000
./clean.sh              # down + borra resultados; conserva modelos
./clean.sh --all        # + borra volúmenes/modelos/etiquetas (cero residuos)
./clean.sh --dry-run    # lista lo que borraría
```

## Estructura

```
.specify/   Spec Kit (constitución, plantillas)
specs/      Especificaciones por feature con DoD
core/       Backend Python (FastAPI)
web/        Frontend React (Vite + TS)
infra/      Dockerfile, entrypoint, healthcheck
docs/       Documentación (licencias, arquitectura, API)
scripts/    models.sh, bench.sh, gen_test_audio.py
```

## Fases

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Cimientos: contenedor hola mundo, Spec Kit, scripts | ✅ |
| 1 | Núcleo sin IA: ingesta, cola, análisis BPM/key, motores DSP | ✅ |
| 2 | Motores de IA: audio-separator/Demucs, Centro de modelos | ⏳ |
| 3 | Frontend MVP: subir, cola, Estudio | ⏳ |
| 4 | Estilos, biblioteca, metrónomo | ⏳ |
| 5 | Funciones avanzadas | ⏳ |
| 6 | Endurecimiento y entrega | ⏳ |