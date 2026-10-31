#!/usr/bin/env bash
# Limpieza de LocalStem Studio.
#   clean.sh            para contenedores y el volumen de resultados
#   clean.sh --all      además: volúmenes, imagen y caché de build  (cero residuos)
#   clean.sh --prune    además: purga de imágenes/caché con la etiqueta del proyecto
#   clean.sh --host     además: cachés locales fuera del contenedor (venv, node_modules)
#   clean.sh --dry-run  lista lo que se borraría, sin borrar nada
set -euo pipefail

cd "$(dirname "$0")"
LABEL="com.localstemstudio"
PROJECT="${COMPOSE_PROJECT_NAME:-localstem}"

log() { echo "[clean.sh] $*" >&2; }

# Lista de residuos del proyecto (contenedores/volúmenes/redes/imágenes).
# Imágenes definidas por el proyecto (respeta COMPOSE_FILE / COMPOSE_PROJECT_NAME).
project_images() {
  docker compose config --images 2>/dev/null || true
}

residues() {
  {
    docker ps -aq --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null | sed 's/^/container /'
    docker volume ls -q --filter "label=$LABEL" \
      --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null | sed 's/^/volume /'
    docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null | sed 's/^/network /'
    for img in $(project_images); do
      docker images -q "$img" 2>/dev/null | sed 's/^/image /'
    done
  } | sort -u
}

host_residues() {
  [ -d node_modules ] && echo "node_modules/"
  [ -d web/node_modules ] && echo "web/node_modules/"
  [ -d core/.venv ] && echo "core/.venv/"
  [ -d web/dist ] && echo "web/dist/"
  [ -d .runtime ] && echo ".runtime/ (volúmenes locales de pruebas)"
  return 0
}

if [ "${1:-}" = "--dry-run" ]; then
  log "DRY-RUN: se borraría lo siguiente (no se borra nada):"
  residues | sed 's/^/  - /' || true
  host_residues | sed 's/^/  - /'
  exit 0
fi

log "Deteniendo y eliminando contenedores del proyecto '$PROJECT'..."
docker compose down --remove-orphans

log "Eliminando volúmenes de resultados (se conserva 'models' por defecto)..."
docker volume rm -f "${PROJECT}_data" 2>/dev/null || true

if [ "${1:-}" = "--all" ]; then
  log "--all: volúmenes (incluido models), imagen y caché de build..."
  docker compose down -v --rmi all --remove-orphans 2>/dev/null || true
  docker volume rm -f "${PROJECT}_models" 2>/dev/null || true
  for img in $(project_images); do
    docker image rm -f "$img" 2>/dev/null || true
  done
  docker builder prune -f --filter "label=$LABEL" 2>/dev/null || true
  # redes huérfanas del proyecto
  for net in $(docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null); do
    docker network rm "$net" 2>/dev/null || true
  done
fi

if [ "${1:-}" = "--prune" ]; then
  log "--prune: purgando imágenes y caché de build con etiqueta $LABEL..."
  docker image prune -f --filter "label=$LABEL" 2>/dev/null || true
  docker builder prune -f 2>/dev/null || true
fi

if [ "${1:-}" = "--host" ]; then
  log "--host: eliminando cachés locales fuera del contenedor..."
  rm -rf node_modules web/node_modules core/.venv web/dist
  find core -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
fi

log "Listo."
LEFT="$(residues || true)"
if [ -n "$LEFT" ]; then
  log "AVISO: quedan residuos del proyecto:"
  echo "$LEFT" | sed 's/^/  - /' >&2
  exit 1
fi
log "Verificado: cero residuos de contenedores/volúmenes/redes/imágenes del proyecto."
