#!/bin/sh
set -e
mkdir -p "$LS_DATA_DIR" "$LS_MODELS_DIR" "$LS_WORK_DIR" 2>/dev/null || true
# Cachés de librerías (numba/librosa/matplotlib) en el tmpfs escribible:
# con el filesystem de solo lectura (compose: read_only) fallarían al importar.
mkdir -p "$XDG_CACHE_HOME" "$NUMBA_CACHE_DIR" "$MPLCONFIGDIR" 2>/dev/null || true
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
