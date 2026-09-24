#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

UPLOAD_URL="http://localhost:3000"

log() { echo "[start.sh] $*" >&2; }

if ! command -v docker >/dev/null 2>&1; then
  log "ERROR: docker no está instalado. Instálalo desde https://docs.docker.com/engine/install/ubuntu/"
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  log "ERROR: 'docker compose' no disponible. Necesitas el plugin compose de Docker."
  exit 1
fi

if command -v nvidia-smi >/dev/null 2>&1; then
  log "GPU NVIDIA detectada (perfil gpu llegará en Fase 2; por ahora se usa CPU)."
fi

export LS_DEVICE="${LS_DEVICE:-auto}"
docker compose up --build -d

log "Esperando a que el servicio esté healthy..."
for i in $(seq 1 60); do
  if [ "$(docker compose ps --format '{{.Health}}' app 2>/dev/null || true)" = "healthy" ]; then
    log "Healthy tras ${i} intentos."
    break
  fi
  if [ "$i" = "60" ]; then
    log "ERROR: timeout esperando a healthy. Logs:"
    docker compose logs app
    exit 1
  fi
  sleep 2
done

log "App lista: $UPLOAD_URL"
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$UPLOAD_URL" >/dev/null 2>&1 || true
fi