#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
LABEL="com.localstemstudio"

log() { echo "[clean.sh] $*" >&2; }

dry_run() {
  log "DRY-RUN: lo que se borraría:"
  docker compose ps -aq | xargs -r docker rm -f
  docker volume ls -f "label=$LABEL" --format '{{.Name}}'
  docker images -f "label=$LABEL" --format '{{.Repository}}:{{.Tag}}'
  [ -d node_modules ] && echo "node_modules/"
  [ -d web/node_modules ] && echo "web/node_modules/"
  [ -d core/.venv ] && echo "core/.venv/"
  exit 0
}

[ "${1:-}" = "--dry-run" ] && dry_run

log "Deteniendo y eliminando contenedores..."
docker compose down --remove-orphans

log "Eliminando volumen 'localstem_data' (resultados) — se conserva 'models'..."
docker volume rm -f localstem_data

if [ "${1:-}" = "--all" ]; then
  log "--all: borrando también volúmenes con -v, modelo y etiqueta..."
  docker compose down -v --rmi local
  docker volume rm -f localstem_models
fi

if [ "${1:-}" = "--prune" ]; then
  log "--prune: purgando imágenes y caché de build con etiqueta $LABEL..."
  docker image prune -f --filter "label=$LABEL"
  docker builder prune -f
fi

if [ "${1:-}" = "--host" ]; then
  log "--host: eliminando cachés locales fuera del contenedor..."
  rm -rf node_modules web/node_modules core/.venv core/__pycache__ web/dist
fi

log "Listo."