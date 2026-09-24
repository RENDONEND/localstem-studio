#!/bin/sh
set -e
mkdir -p "$LS_DATA_DIR" "$LS_MODELS_DIR" "$LS_WORK_DIR" 2>/dev/null || true
exec uvicorn app.main:app --host 0.0.0.0 --port 8000