#!/usr/bin/env bash
# Limpieza COMPLETA de LocalStem Studio: deja el sistema como si nunca se
# hubiera ejecutado start.sh.
#
#   ./clean.sh                 Borra TODO: contenedores, volúmenes (data y models),
#                              redes, imágenes (app y bases descargadas), caché de
#                              build y cachés del host (node_modules, .venv...).
#   ./clean.sh --keep-models   Conserva el volumen de modelos IA.
#   ./clean.sh --keep-base     Conserva las imágenes base (node/python) descargadas.
#   ./clean.sh --dry-run       Lista lo que se borraría, sin borrar nada.
#   ./clean.sh --soft          Solo contenedores/redes/volúmenes; conserva imágenes,
#                              caché de build y cachés del host.
#
# Al terminar verifica que no queda ningún residuo del proyecto (sale con
# código 1 si encuentra algo).
set -euo pipefail

cd "$(dirname "$0")"
LABEL="com.localstemstudio"
PROJECT="${COMPOSE_PROJECT_NAME:-localstem}"
COMPOSE_FILES=(docker-compose.yml docker-compose.gpu.yml)
DOCKERFILE="infra/Dockerfile"

DRY_RUN=0
KEEP_MODELS=0
KEEP_BASE=0
SOFT=0

log() { echo "[clean.sh] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
Uso: ./clean.sh [opciones]

Sin argumentos borra la app por completo: contenedores, volúmenes (data y
models), redes, imágenes (propias y bases descargadas), TODO el caché de build
de Docker y cachés locales (node_modules, .venv, dist, __pycache__...).

Opciones:
  --keep-models   Conserva el volumen de modelos IA (localstem_models).
  --keep-base     Conserva las imágenes base node/python descargadas.
  --soft          Solo contenedores, redes y volúmenes (conserva imágenes y cachés).
  --dry-run       Muestra lo que se borraría sin borrar nada.
  -h, --help      Muestra esta ayuda.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)      DRY_RUN=1 ;;
    --keep-models)  KEEP_MODELS=1 ;;
    --keep-base)    KEEP_BASE=1 ;;
    --soft)         SOFT=1 ;;
    --all|--prune|--host) ;; # compatibilidad: el comportamiento por defecto ya lo hace todo
    -h|--help)      usage; exit 0 ;;
    *) log "ERROR: opción desconocida: $1"; usage; exit 1 ;;
  esac
  shift
done

if ! command -v docker >/dev/null 2>&1; then
  log "ERROR: docker no está instalado."
  exit 1
fi

# compose config puede fallar si aún no hay .env; no es crítico.
compose() { docker compose -f "$1" "${@:2}"; }

project_containers() {
  {
    docker ps -aq --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null || true
    # por si perdieron las etiquetas
    docker ps -aq --filter "name=${PROJECT}" 2>/dev/null || true
  } | sort -u
}

project_volumes() {
  {
    docker volume ls -q --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null || true
    docker volume ls -q --filter "label=$LABEL" 2>/dev/null || true
    # nombres por defecto aunque hayan perdido las etiquetas
    docker volume ls -q --filter "name=${PROJECT}_" 2>/dev/null || true
  } | sort -u
}

project_networks() {
  {
    docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" 2>/dev/null || true
    docker network ls -q --filter "name=${PROJECT}" 2>/dev/null || true
  } | sort -u
}

project_images() {
  {
    # imágenes que define compose (localstem/app:local, localstem/app:gpu)
    for f in "${COMPOSE_FILES[@]}"; do
      compose "$f" config --images 2>/dev/null || true
    done
    docker images --format '{{.Repository}}:{{.Tag}}' \
      --filter "label=$LABEL" 2>/dev/null || true
    # cualquier imagen del namespace localstem
    docker images --format '{{.Repository}}:{{.Tag}}' 2>/dev/null \
      | grep -Ei '^(localstem/|.*/localstem)' || true
  } | grep -v '^<none>' | sort -u
}

# Imágenes base fijadas en el Dockerfile (descargadas por el build de start.sh).
base_images() {
  [ -f "$DOCKERFILE" ] || return 0
  grep -Eo '^(ARG (NODE|PYTHON)_IMAGE=)?[a-z0-9./_-]+:[^@[:space:]]+@sha256:[a-f0-9]+' "$DOCKERFILE" \
    | sed -E 's/^ARG (NODE|PYTHON)_IMAGE=//' | sort -u
}

host_residues() {
  for p in node_modules web/node_modules web/dist web/.vite web/coverage \
           core/.venv .pytest_cache .ruff_cache .mypy_cache \
           .coverage htmlcov .runtime; do
    [ -e "$p" ] && echo "$p"
  done
  find core -type d \( -name __pycache__ -o -name '*.egg-info' -o -name '.pytest_cache' \) \
    -prune -print 2>/dev/null || true
}

# Residuos reales del proyecto (lo que la verificación final exige que sea cero).
resource_residues() {
  for c in $(project_containers); do echo "container $c"; done
  for v in $(project_volumes); do
    if [ "$KEEP_MODELS" -eq 1 ] && [ "$v" = "${PROJECT}_models" ]; then
      continue
    fi
    echo "volume $v"
  done
  for n in $(project_networks); do echo "network $n"; done
  if [ "$SOFT" -eq 0 ]; then
    for i in $(project_images); do echo "image $i"; done
  fi
}

list_residues() {
  resource_residues
  if [ "$SOFT" -eq 0 ] && [ "$KEEP_BASE" -eq 0 ]; then
    for i in $(base_images); do echo "image-base $i"; done
  fi
  if [ "$KEEP_MODELS" -eq 1 ] && [ -n "$(docker volume ls -q --filter "name=${PROJECT}_models" 2>/dev/null)" ]; then
    echo "volume ${PROJECT}_models (se conserva)"
  fi
  if [ "$SOFT" -eq 0 ]; then
    echo "build-cache (TODO el caché de build de Docker)"
    host_residues | sed 's/^/host /'
  fi
}

if [ "$DRY_RUN" -eq 1 ]; then
  log "DRY-RUN: se borraría lo siguiente (no se borra nada):"
  list_residues | sed 's/^/  - /'
  exit 0
fi

log "Bajando y eliminando contenedores, volúmenes, redes e imágenes de '$PROJECT'..."
for f in "${COMPOSE_FILES[@]}"; do
  [ -f "$f" ] || continue
  if [ "$SOFT" -eq 1 ]; then
    compose "$f" down -v --remove-orphans >/dev/null 2>&1 || true
  else
    compose "$f" down -v --rmi all --remove-orphans >/dev/null 2>&1 || true
  fi
done

log "Eliminando contenedores restantes..."
LEFT_CONTAINERS="$(project_containers)"
if [ -n "$LEFT_CONTAINERS" ]; then
  # shellcheck disable=SC2086
  docker rm -f $LEFT_CONTAINERS >/dev/null 2>&1 || true
fi

log "Eliminando volúmenes del proyecto..."
for v in $(project_volumes); do
  if [ "$KEEP_MODELS" -eq 1 ] && [ "$v" = "${PROJECT}_models" ]; then
    log "  conservado: $v"
    continue
  fi
  docker volume rm -f "$v" >/dev/null 2>&1 || true
done

log "Eliminando redes del proyecto..."
for n in $(project_networks); do
  docker network rm "$n" >/dev/null 2>&1 || true
done

if [ "$SOFT" -eq 0 ]; then
  log "Eliminando imágenes del proyecto..."
  for i in $(project_images); do
    docker image rm -f "$i" >/dev/null 2>&1 || true
  done

  if [ "$KEEP_BASE" -eq 0 ]; then
    log "Eliminando imágenes base descargadas por el build..."
    for i in $(base_images); do
      docker image rm -f "$i" >/dev/null 2>&1 || true
    done
  fi

  log "Eliminando capas huérfanas..."
  docker image prune -f >/dev/null 2>&1 || true

  log "Vaciando por completo el caché de build de Docker..."
  docker builder prune -af >/dev/null 2>&1 || true
  docker buildx prune -af >/dev/null 2>&1 || true

  log "Eliminando cachés locales (node_modules, .venv, dist, __pycache__...)..."
  rm -rf node_modules web/node_modules web/dist web/.vite web/coverage \
         core/.venv core/.pytest_cache .pytest_cache .ruff_cache .mypy_cache \
         .coverage htmlcov .runtime
  find core -type d \( -name __pycache__ -o -name '*.egg-info' -o -name '.pytest_cache' \) \
    -prune -exec rm -rf {} + 2>/dev/null || true
fi

log "Verificando que no quedan residuos del proyecto..."
LEFT="$(resource_residues || true)"
if [ -n "$LEFT" ]; then
  log "AVISO: quedan residuos del proyecto:"
  echo "$LEFT" | sed 's/^/  - /' >&2
  exit 1
fi
log "Limpieza completa: cero residuos de la app."
