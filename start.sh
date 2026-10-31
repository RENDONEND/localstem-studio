#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

UPLOAD_URL="http://localhost:3000"
DEV_URL="http://localhost:5173"

log() { echo "[start.sh] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
Uso: ./start.sh [opciones]

Sin argumentos: menú interactivo para elegir el modo.

Opciones:
  --prod   Compila la web con 'npm run build' dentro de Docker y la sirve
           todo junto en http://localhost:3000 (modo por defecto).
  --dev    La API corre en Docker (puerto 8000) y la web se sirve con
           'npm run dev' (Vite) en http://localhost:5173, con proxy de
           /api hacia el contenedor. Recompilación en caliente.
  --gpu    Fuerza el perfil GPU (docker-compose.gpu.yml, torch cu118).
  --help   Muestra esta ayuda.
EOF
}

MODE=""
FORCE_GPU=0

while [ $# -gt 0 ]; do
  case "$1" in
    --prod|prod) MODE="prod" ;;
    --dev|dev)   MODE="dev" ;;
    --gpu)       FORCE_GPU=1 ;;
    --help|-h)   usage; exit 0 ;;
    *) log "ERROR: opción desconocida: $1"; usage; exit 1 ;;
  esac
  shift
done

if [ -z "$MODE" ]; then
  echo "¿Cómo quieres levantar la web?" >&2
  echo "  1) Producción  - npm run build en Docker  -> http://localhost:3000" >&2
  echo "  2) Desarrollo  - npm run dev (Vite)       -> http://localhost:5173" >&2
  read -r -p "Elige [1/2] (Enter = 1): " choice
  case "${choice:-1}" in
    1|"") MODE="prod" ;;
    2)    MODE="dev" ;;
    *) log "ERROR: opción inválida"; exit 1 ;;
  esac
fi

if ! command -v docker >/dev/null 2>&1; then
  log "ERROR: docker no está instalado. Instálalo desde https://docs.docker.com/engine/install/ubuntu/"
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  log "ERROR: 'docker compose' no disponible. Necesitas el plugin compose de Docker."
  exit 1
fi

if command -v nvidia-smi >/dev/null 2>&1; then
  log "GPU NVIDIA detectada."
  GPU_MODE=1
  export LS_DEVICE="${LS_DEVICE:-cuda}"
else
  GPU_MODE=0
  export LS_DEVICE="${LS_DEVICE:-auto}"
fi

COMPOSE_FILE="docker-compose.yml"
if [ "${GPU_MODE:-0}" -eq 1 ] || [ "$FORCE_GPU" -eq 1 ]; then
  COMPOSE_FILE="docker-compose.gpu.yml"
  log "Usando perfil GPU: $COMPOSE_FILE"
fi

case "$MODE" in
  prod)
    export BUILD_WEB="${BUILD_WEB:-1}"
    export LS_PORT="${LS_PORT:-3000}"
    log "Modo PRODUCCIÓN: compilando la web con npm run build dentro de Docker..."
    docker compose -f "$COMPOSE_FILE" up --build -d

    log "Esperando a que el servicio esté healthy..."
    for i in $(seq 1 60); do
      if [ "$(docker compose -f "$COMPOSE_FILE" ps --format '{{.Health}}' app 2>/dev/null || true)" = "healthy" ]; then
        log "Healthy tras ${i} intentos."
        break
      fi
      if [ "$i" = "60" ]; then
        log "ERROR: timeout esperando a healthy. Logs:"
        docker compose -f "$COMPOSE_FILE" logs app
        exit 1
      fi
      sleep 2
    done

    log "App lista: $UPLOAD_URL"
    if command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$UPLOAD_URL" >/dev/null 2>&1 || true
    fi
    ;;
  dev)
    export BUILD_WEB=0
    export LS_PORT=8000
    log "Modo DESARROLLO: API en Docker (127.0.0.1:8000), web con Vite en host."
    docker compose -f "$COMPOSE_FILE" up --build -d

    for i in $(seq 1 60); do
      if curl -sf "http://127.0.0.1:${LS_PORT}/healthz" >/dev/null 2>&1; then
        log "API respondiendo en http://127.0.0.1:${LS_PORT}"
        break
      fi
      if [ "$i" = "60" ]; then
        log "ERROR: la API no respondió. Logs:"
        docker compose -f "$COMPOSE_FILE" logs app
        exit 1
      fi
      sleep 2
    done

    if ! command -v npm >/dev/null 2>&1; then
      log "ERROR: npm no está instalado (necesario para --dev). Instala Node.js LTS."
      exit 1
    fi

    ( cd web && [ -d node_modules ] || npm ci )
    log "Iniciando Vite (Ctrl+C para detener la web; la API seguirá en Docker)..."
    log "App lista: $DEV_URL (proxy /api -> http://127.0.0.1:${LS_PORT})"
    if command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$DEV_URL" >/dev/null 2>&1 || true
    fi
    cd web && exec npm run dev
    ;;
esac
