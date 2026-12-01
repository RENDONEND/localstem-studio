#!/usr/bin/env bash
# Launcher de LocalStem Studio.
#
# Punto único de entrada para desarrollo, producción y mantenimiento:
#   - elige un puerto libre de forma automática,
#   - instala/actualiza dependencias de la web,
#   - limpia caché y residuos sin perder datos ni modelos,
#   - levanta la API en Docker y la web con Vite (HMR) o compilada.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

# ---------------------------------------------------------------------------
# Salida
# ---------------------------------------------------------------------------

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  C_RESET=$'\033[0m'
  C_DIM=$'\033[2m'
  C_BOLD=$'\033[1m'
  C_RED=$'\033[31m'
  C_GREEN=$'\033[32m'
  C_YELLOW=$'\033[33m'
  C_BLUE=$'\033[34m'
else
  C_RESET=""
  C_DIM=""
  C_BOLD=""
  C_RED=""
  C_GREEN=""
  C_YELLOW=""
  C_BLUE=""
fi

log()  { printf '%s[start.sh]%s %s\n' "$C_BLUE" "$C_RESET" "$*" >&2; }
ok()   { printf '%s[start.sh]%s %s\n' "$C_GREEN" "$C_RESET" "$*" >&2; }
warn() { printf '%s[start.sh]%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
err()  { printf '%s[start.sh]%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; }
die()  { err "$*"; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------------------
# Puertos
# ---------------------------------------------------------------------------

port_in_use() {
  local port="$1"
  local suffix=":${port}"

  # Se usa awk en lugar de 'grep -q' para no disparar SIGPIPE con pipefail.
  if have ss; then
    ss -ltnH 2>/dev/null | awk -v p="$suffix" '
      substr($4, length($4) - length(p) + 1) == p { found = 1 }
      END { exit(found ? 0 : 1) }
    '
    return $?
  fi

  if have netstat; then
    netstat -ltn 2>/dev/null | awk -v p="$suffix" '
      NR > 2 && substr($4, length($4) - length(p) + 1) == p { found = 1 }
      END { exit(found ? 0 : 1) }
    '
    return $?
  fi

  local hex
  hex="$(printf ':%04X' "$port")"
  awk -v p="$hex" '
    { addr = toupper($2); if (substr(addr, length(addr) - length(p) + 1) == p) found = 1 }
    END { exit(found ? 0 : 1) }
  ' /proc/net/tcp /proc/net/tcp6 2>/dev/null
}

find_free_port() {
  local base="${1:-3000}"
  local max="${2:-}"
  local port

  case "$base" in
    ''|*[!0-9]*) die "Puerto base inválido: $base" ;;
  esac
  [ -n "$max" ] || max=$((base + 100))

  port="$base"
  while [ "$port" -le "$max" ]; do
    if ! port_in_use "$port"; then
      printf '%s\n' "$port"
      return 0
    fi
    port=$((port + 1))
  done

  return 1
}

validate_port() {
  local value="$1" name="$2"

  case "$value" in
    ''|*[!0-9]*) die "$name inválido: '$value' (debe ser un número)" ;;
  esac
  if [ "$value" -lt 1 ] || [ "$value" -gt 65535 ]; then
    die "$name fuera de rango: $value (1-65535)"
  fi
}

# Devuelve un puerto utilizable. Si se pidió uno concreto y está ocupado,
# avisa y continúa buscando el siguiente libre (comportamiento autónomo).
resolve_port() {
  local value="$1"
  local base="$2"
  local label="$3"

  if [ -z "$value" ]; then
    find_free_port "$base"
    return $?
  fi

  if port_in_use "$value"; then
    warn "El puerto $value para $label está ocupado; buscando el siguiente libre."
    find_free_port "$value"
    return $?
  fi

  printf '%s\n' "$value"
}

# ---------------------------------------------------------------------------
# Docker Compose
# ---------------------------------------------------------------------------

compose() {
  docker compose -f "$COMPOSE_FILE" "$@"
}

compose_down_all() {
  # Se ejecuta en ambos perfiles porque comparten el mismo nombre de proyecto.
  docker compose -f docker-compose.yml down --remove-orphans >/dev/null 2>&1 || true
  docker compose -f docker-compose.gpu.yml down --remove-orphans >/dev/null 2>&1 || true
}

gpu_usable() {
  have nvidia-smi || return 1
  docker info >/dev/null 2>&1 || return 1

  local runtimes
  runtimes="$(docker info --format '{{json .Runtimes}}' 2>/dev/null || true)"
  case "$runtimes" in
    *'"nvidia"'*) return 0 ;;
    *) return 1 ;;
  esac
}

# ---------------------------------------------------------------------------
# Mantenimiento
# ---------------------------------------------------------------------------

# Limpieza ligera: caché de build y artefactos. Conserva node_modules,
# package-lock.json, y los volúmenes data/models.
clean_app() {
  log "Limpieza ligera: contenedores, caché de build y artefactos..."
  compose_down_all
  docker builder prune -f --filter "until=24h" >/dev/null 2>&1 || true
  rm -rf web/dist web/.vite web/node_modules/.vite web/node_modules/.cache
  ok "Limpieza ligera completada (data/models intactos)."
}

# Limpieza profunda: además reinstala node_modules desde package-lock.json,
# que se conserva para que la reinstalación sea reproducible.
deep_clean() {
  log "Limpieza profunda: contenedores, caché de Docker, dist y node_modules..."
  compose_down_all
  docker builder prune -af >/dev/null 2>&1 || true
  rm -rf web/dist web/.vite web/node_modules
  ok "Limpieza profunda completada (se conservan package-lock.json, data y models)."
}

install_npm_deps() {
  [ -d web ] || die "No existe el directorio web/."
  have node || die "Node.js no está instalado (se necesita para la web)."
  have npm || die "npm no está instalado (se necesita para la web)."

  # Solo se reinstala si falta node_modules o si el lockfile es más nuevo que
  # la última instalación. Así el arranque normal es rápido y estable.
  if [ -d web/node_modules ] &&
    { [ ! -f web/package-lock.json ] || [ ! -f web/node_modules/.package-lock.json ] || [ web/node_modules/.package-lock.json -nt web/package-lock.json ]; }; then
    ok "Dependencias de la web al día."
    return 0
  fi

  log "Instalando/actualizando dependencias de la web..."
  (
    cd web
    if [ -f package-lock.json ]; then
      npm ci
    else
      npm install
    fi
  )
  ok "Dependencias de la web listas."
}

update_npm() {
  [ -d web ] || die "No existe el directorio web/."
  have npm || die "npm no está instalado (se necesita para la web)."

  log "Actualizando paquetes npm de la web..."
  (
    cd web
    npm install
    log "Paquetes desactualizados (solo informativo):"
    npm outdated || true
  )
  ok "Paquetes npm actualizados."
}

pull_images() {
  log "Intentando actualizar imágenes de servicios Docker..."
  compose pull --ignore-pull-failures
  ok "Imágenes de Docker actualizadas (las imágenes locales construidas no se descargan)."
}

# Instala las dependencias de shadcn/ui y Tailwind v4 que falten. Es
# idempotente: si ya están declaradas, no toca nada.
apply_ui_upgrade() {
  [ -d web ] || die "No existe el directorio web/."
  have node || die "Node.js no está instalado (se necesita para la web)."

  local missing
  missing="$(
    cd web && node -e '
      const fs = require("fs");
      const pkg = JSON.parse(fs.readFileSync("package.json", "utf8"));
      const deps = { ...pkg.dependencies, ...pkg.devDependencies };
      const required = [
        "tailwindcss", "@tailwindcss/postcss", "postcss", "autoprefixer",
        "class-variance-authority", "clsx", "tailwind-merge", "lucide-react",
        "@radix-ui/react-slot", "@radix-ui/react-dialog",
        "@radix-ui/react-dropdown-menu", "@radix-ui/react-select",
        "@radix-ui/react-tabs", "@radix-ui/react-tooltip",
        "@radix-ui/react-slider", "@radix-ui/react-switch",
        "@radix-ui/react-label", "@radix-ui/react-separator",
        "@radix-ui/react-scroll-area", "@radix-ui/react-avatar",
        "@radix-ui/react-progress", "@radix-ui/react-toast"
      ];
      process.stdout.write(required.filter((name) => !deps[name]).join(" "));
    '
  )"

  if [ -z "$missing" ]; then
    ok "Las dependencias de UI (shadcn/ui + Tailwind v4) ya están declaradas."
  else
    # shellcheck disable=SC2086
    ( cd web && npm install $missing )
    ok "Dependencias de UI instaladas: $missing"
  fi

  if [ ! -f web/postcss.config.js ]; then
    printf '%s\n' \
      'export default {' \
      '  plugins: {' \
      '    "@tailwindcss/postcss": {},' \
      '    autoprefixer: {},' \
      '  },' \
      '};' > web/postcss.config.js
    ok "Creado web/postcss.config.js."
  fi
}

build_web() {
  [ -d web ] || die "No existe el directorio web/."
  log "Compilando la web (npm run build)..."
  ( cd web && npm run build )
  [ -f web/dist/index.html ] || die "El build no generó web/dist/index.html."
  ok "Build de la web completado en web/dist/."
}

check_web_build() {
  [ -d web ] || die "No existe el directorio web/."
  have npm || die "npm no está instalado (se necesita para la web)."
  log "Verificando el build de la web antes de arrancar Vite..."
  ( cd web && npm run build )
  [ -f web/dist/index.html ] || die "El build de verificación no generó web/dist/index.html."
  ok "Build de verificación completado. Vite seguirá en modo desarrollo."
}

stop_stack() {
  log "Deteniendo contenedores y red del proyecto..."
  compose_down_all
  ok "Detenido. Los volúmenes data/models se conservan."
}

doctor() {
  local failures=0

  check() {
    local name="$1"
    shift
    if "$@" >/dev/null 2>&1; then
      ok "$name: OK"
    else
      err "$name: FALLO"
      failures=$((failures + 1))
    fi
  }

  log "Comprobando entorno..."
  check "Docker instalado" have docker
  check "Docker daemon activo" docker info
  check "Docker Compose" docker compose version
  check "Node.js" have node
  check "npm" have npm
  check "curl" have curl
  check "web/package.json" test -f web/package.json
  check "web/node_modules" test -d web/node_modules

  if gpu_usable; then
    ok "GPU NVIDIA: disponible para Docker."
  else
    warn "GPU NVIDIA: no disponible (se usará CPU)."
  fi

  local port
  for port in 3000 5173 8000; do
    if port_in_use "$port"; then
      warn "Puerto $port: ocupado."
    else
      ok "Puerto $port: libre."
    fi
  done

  if [ "$failures" -gt 0 ]; then
    err "$failures comprobación(es) fallida(s)."
    return 1
  fi
  ok "Entorno listo."
}

# ---------------------------------------------------------------------------
# Espera de servicios
# ---------------------------------------------------------------------------

wait_http() {
  local url="$1"
  local label="$2"
  local tries="${3:-150}"
  local i=0

  log "Esperando a que $label responda en $url ..."

  if ! have curl; then
    warn "curl no está instalado; se usará el healthcheck de Docker."
    while [ "$i" -lt "$tries" ]; do
      local state
      state="$(compose ps --format '{{.Health}}' app 2>/dev/null | head -n 1 || true)"
      if [ "$state" = "healthy" ]; then
        ok "$label lista tras $((i + 1))s."
        return 0
      fi
      i=$((i + 1))
      [ $((i % 10)) -eq 0 ] && printf '%s[start.sh]%s   ... %ss\n' "$C_DIM" "$C_RESET" "$i" >&2
      sleep 1
    done
    err "$label no quedó healthy en ${tries}s."
    return 1
  fi

  while [ "$i" -lt "$tries" ]; do
    if curl -fsS -o /dev/null --max-time 2 "$url" 2>/dev/null; then
      ok "$label lista tras $((i + 1))s."
      return 0
    fi

    i=$((i + 1))
    if [ $((i % 10)) -eq 0 ]; then
      printf '%s[start.sh]%s   ... %ss\n' "$C_DIM" "$C_RESET" "$i" >&2
    fi
    sleep 1
  done

  err "$label no respondió en ${tries}s."
  return 1
}

show_logs_on_failure() {
  err "Últimas líneas del contenedor:"
  compose logs --tail 80 app >&2 || true
}

open_browser() {
  local url="$1"
  [ "$DO_OPEN" -eq 1 ] || return 0
  [ -t 1 ] || return 0
  if have xdg-open; then
    xdg-open "$url" >/dev/null 2>&1 || true
  elif have open; then
    open "$url" >/dev/null 2>&1 || true
  fi
}

# ---------------------------------------------------------------------------
# Ayuda
# ---------------------------------------------------------------------------

usage() {
  cat <<'EOF'
LocalStem Studio - Launcher

Uso: ./start.sh [modo] [opciones]

Modos:
  --prod            Producción: compila la web en Docker y sirve todo junto.
  --dev             Desarrollo: verifica build, API en Docker + npm run dev.
  --doctor          Comprueba entorno, puertos y dependencias, y sale.
  --stop            Detiene contenedores y red (conserva data/models).
  Sin modo: desarrollo; con TTY se muestra menú (Enter = desarrollo).

Mantenimiento:
  --update          Actualiza paquetes npm e imágenes base de Docker.
  --ui-upgrade      Instala las dependencias de shadcn/ui + Tailwind v4 que falten.
  --clean           Limpieza ligera: caché de build, dist y .vite.
  --deep-clean      Limpieza profunda: además reinstala node_modules.
  --build-web       Compila web/ en el host (npm run build).
  --logs            Tras arrancar en producción, sigue los logs del contenedor.

Comportamiento:
  --port N          Puerto de la API/contenedor (si está ocupado, se busca otro).
  --web-port N      Puerto de Vite en modo desarrollo (por defecto 5173).
  --gpu             Fuerza el perfil GPU (falla si no está disponible).
  --no-build        No reconstruye la imagen Docker; usa la existente.
  --open            Abre el navegador al terminar.
  --no-open         No abre el navegador.
  --yes             No hace preguntas (solo ejecuta lo indicado por flags).
  --help, -h        Muestra esta ayuda.

Ejemplos:
  ./start.sh                                  Desarrollo (npm run dev) por defecto.
  ./start.sh --dev                            API + Vite con HMR.
  ./start.sh --dev --update --clean           Actualiza, limpia y arranca en dev.
  ./start.sh --dev --no-build                 Arranque rápido con imagen existente.
  ./start.sh --prod --clean                   Producción limpia.
  ./start.sh --prod --no-build --logs         Producción con imagen existente y logs.
  ./start.sh --ui-upgrade --build-web         Solo mantenimiento de UI y build.
  ./start.sh --doctor                         Diagnóstico del entorno.
  ./start.sh --stop                           Apaga todo.
EOF
}

# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------

MODE=""
FORCE_GPU=0
NO_BUILD=0
DO_CLEAN=0
DO_DEEP_CLEAN=0
DO_UPDATE=0
DO_UI_UPGRADE=0
DO_BUILD_WEB=0
DO_LOGS=0
ASSUME_YES=0
DO_OPEN=-1
LS_PORT="${LS_PORT:-}"
LS_WEB_PORT="${LS_WEB_PORT:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --prod|prod)          MODE="prod" ;;
    --dev|dev)            MODE="dev" ;;
    --doctor)             MODE="doctor" ;;
    --stop|--down)        MODE="stop" ;;
    --gpu)                FORCE_GPU=1 ;;
    --port)               [ $# -ge 2 ] || die "--port requiere un número"; LS_PORT="$2"; shift ;;
    --web-port)           [ $# -ge 2 ] || die "--web-port requiere un número"; LS_WEB_PORT="$2"; shift ;;
    --no-build)           NO_BUILD=1 ;;
    --clean)              DO_CLEAN=1 ;;
    --deep-clean)         DO_DEEP_CLEAN=1 ;;
    --update)             DO_UPDATE=1 ;;
    --ui-upgrade)         DO_UI_UPGRADE=1 ;;
    --build-web)          DO_BUILD_WEB=1 ;;
    --logs)               DO_LOGS=1 ;;
    --open)               DO_OPEN=1 ;;
    --no-open)            DO_OPEN=0 ;;
    --yes|-y)             ASSUME_YES=1 ;;
    --help|-h)            usage; exit 0 ;;
    *)                    err "Opción desconocida: $1"; usage >&2; exit 1 ;;
  esac
  shift
done

if [ -n "$LS_PORT" ]; then
  validate_port "$LS_PORT" "--port"
fi
if [ -n "$LS_WEB_PORT" ]; then
  validate_port "$LS_WEB_PORT" "--web-port"
fi

# ---------------------------------------------------------------------------
# Menú interactivo
# ---------------------------------------------------------------------------

ask_yes_no() {
  local prompt="$1" default="${2:-n}" reply
  if [ "$ASSUME_YES" -eq 1 ]; then
    return 1
  fi
  read -r -p "  $prompt [s/N]: " reply || true
  case "${reply,,}" in
    s|si|sí|y|yes) return 0 ;;
    *) [ "$default" = "y" ] && return 0; return 1 ;;
  esac
}

interactive_menu() {
  [ -t 0 ] || die "Sin terminal interactiva. Usa --prod, --dev, --doctor o --help."

  printf '%s\n' \
    "${C_BOLD}╔══════════════════════════════════════════════════════╗${C_RESET}" \
    "${C_BOLD}║            LocalStem Studio - Launcher              ║${C_RESET}" \
    "${C_BOLD}╠══════════════════════════════════════════════════════╣${C_RESET}" \
    "║  1) Producción   Docker build + serve               ║" \
    "║  2) Desarrollo   API Docker + npm run dev           ║" \
    "║  3) Mantenimiento  (no inicia la app)               ║" \
    "${C_BOLD}╚══════════════════════════════════════════════════════╝${C_RESET}"

  local choice
  read -r -p "  Elige modo [1/2/3] (Enter = 2): " choice || true
  case "${choice:-2}" in
    1) MODE="prod" ;;
    2) MODE="dev" ;;
    3) MODE="maint" ;;
    *) die "Opción inválida." ;;
  esac

  echo
  ask_yes_no "¿Actualizar dependencias npm e imágenes Docker?" && DO_UPDATE=1
  ask_yes_no "¿Instalar/actualizar dependencias de UI (shadcn/ui + Tailwind v4)?" && DO_UI_UPGRADE=1
  ask_yes_no "¿Limpieza ligera (caché de build, dist, .vite)?" && DO_CLEAN=1
  ask_yes_no "¿Limpieza profunda (borra y reinstala node_modules)?" && DO_DEEP_CLEAN=1
  ask_yes_no "¿Compilar la web en el host (npm run build)?" && DO_BUILD_WEB=1

  if [ "$MODE" != "maint" ]; then
    ask_yes_no "¿Saltarse el build de Docker (usar imagen existente)?" && NO_BUILD=1
  fi

  if [ "$MODE" = "maint" ] &&
    [ "$DO_UPDATE" -eq 0 ] && [ "$DO_UI_UPGRADE" -eq 0 ] &&
    [ "$DO_CLEAN" -eq 0 ] && [ "$DO_DEEP_CLEAN" -eq 0 ] && [ "$DO_BUILD_WEB" -eq 0 ]; then
    die "No seleccionaste ninguna tarea de mantenimiento."
  fi
}

if [ -z "$MODE" ]; then
  if [ "$DO_CLEAN" -eq 1 ] || [ "$DO_DEEP_CLEAN" -eq 1 ] ||
    [ "$DO_UPDATE" -eq 1 ] || [ "$DO_UI_UPGRADE" -eq 1 ] || [ "$DO_BUILD_WEB" -eq 1 ]; then
    MODE="maint"
  elif [ "$ASSUME_YES" -eq 1 ] || [ ! -t 0 ]; then
    MODE="dev"
  else
    interactive_menu
  fi
fi

# ---------------------------------------------------------------------------
# Plan y puertos
# ---------------------------------------------------------------------------

if [ "$MODE" = "doctor" ]; then
  doctor
  exit $?
fi

if [ "$MODE" = "stop" ]; then
  have docker || die "Docker no está instalado."
  docker info >/dev/null 2>&1 || die "El daemon de Docker no está activo."
  stop_stack
  exit 0
fi

if [ "$DO_OPEN" -eq -1 ]; then
  DO_OPEN=1
fi

requires_docker=0
case "$MODE" in
  prod|dev) requires_docker=1 ;;
esac
if [ "$DO_CLEAN" -eq 1 ] || [ "$DO_DEEP_CLEAN" -eq 1 ]; then
  requires_docker=1
fi

if [ "$requires_docker" -eq 1 ]; then
  have docker || die "Docker no está instalado. Ver https://docs.docker.com/engine/install/"
  docker compose version >/dev/null 2>&1 || die "Falta el plugin 'docker compose'."
  docker info >/dev/null 2>&1 || die "El daemon de Docker no está activo. Inícialo y reintenta."
fi

COMPOSE_FILE="docker-compose.yml"
USE_GPU=0
if [ "$FORCE_GPU" -eq 1 ]; then
  gpu_usable || die "--gpu solicitado, pero el runtime NVIDIA de Docker no está disponible."
  USE_GPU=1
elif [ "${LS_DEVICE:-}" = "cpu" ]; then
  USE_GPU=0
elif [ "${LS_DEVICE:-}" = "cuda" ]; then
  gpu_usable || die "LS_DEVICE=cuda, pero el runtime NVIDIA de Docker no está disponible."
  USE_GPU=1
elif gpu_usable; then
  USE_GPU=1
fi

if [ "$USE_GPU" -eq 1 ]; then
  COMPOSE_FILE="docker-compose.gpu.yml"
  export LS_DEVICE="${LS_DEVICE:-cuda}"
  export TORCH_VARIANT="${TORCH_VARIANT:-cu118}"
else
  export LS_DEVICE="${LS_DEVICE:-auto}"
fi

if [ "$MODE" = "dev" ]; then
  LS_PORT="$(resolve_port "$LS_PORT" 8000 "la API")" ||
    die "No hay puerto libre para la API entre 8000 y 8100."
  LS_WEB_PORT="$(resolve_port "$LS_WEB_PORT" 5173 "Vite")" ||
    die "No hay puerto libre para Vite entre 5173 y 5273."
elif [ "$MODE" = "prod" ]; then
  LS_PORT="$(resolve_port "$LS_PORT" 3000 "la app")" ||
    die "No hay puerto libre entre 3000 y 3100."
else
  LS_PORT="${LS_PORT:-0}"
  LS_WEB_PORT="${LS_WEB_PORT:-0}"
fi

if [ "$MODE" = "dev" ] && [ "$LS_PORT" = "$LS_WEB_PORT" ]; then
  die "La API y Vite no pueden usar el mismo puerto ($LS_PORT)."
fi

export LS_PORT
if [ "$LS_WEB_PORT" != "0" ]; then
  export LS_WEB_PORT
fi
export LS_API_URL="http://127.0.0.1:${LS_PORT}"
export BUILD_WEB=0
if [ "$MODE" = "prod" ]; then
  export BUILD_WEB=1
fi

plan() {
  echo
  log "Modo: $MODE"
  log "Compose: $COMPOSE_FILE"
  if [ "$MODE" = "dev" ]; then
    log "API: http://127.0.0.1:${LS_PORT}"
    log "Web (Vite HMR): http://127.0.0.1:${LS_WEB_PORT}"
  elif [ "$MODE" = "prod" ]; then
    log "App: http://localhost:${LS_PORT}"
  fi
  local tasks=()
  if [ "$DO_DEEP_CLEAN" -eq 1 ]; then tasks+=("limpieza profunda"); fi
  if [ "$DO_CLEAN" -eq 1 ]; then tasks+=("limpieza ligera"); fi
  if [ "$DO_UI_UPGRADE" -eq 1 ]; then tasks+=("UI shadcn"); fi
  if [ "$DO_UPDATE" -eq 1 ]; then tasks+=("actualización npm/imágenes"); fi
  if [ "$DO_BUILD_WEB" -eq 1 ]; then tasks+=("build web"); fi
  if [ "${#tasks[@]}" -gt 0 ]; then
    log "Mantenimiento: ${tasks[*]}"
  fi
  if [ "$NO_BUILD" -eq 1 ]; then
    warn "Build de Docker desactivado (se usará la imagen existente)."
  fi
  echo
}
plan

# ---------------------------------------------------------------------------
# Mantenimiento (antes de arrancar)
# ---------------------------------------------------------------------------

if [ "$DO_DEEP_CLEAN" -eq 1 ]; then
  deep_clean
  DO_CLEAN=0
fi

if [ "$DO_CLEAN" -eq 1 ]; then
  clean_app
fi

if [ "$DO_UI_UPGRADE" -eq 1 ]; then
  apply_ui_upgrade
fi

if [ "$DO_UPDATE" -eq 1 ]; then
  pull_images
  update_npm
fi

if [ "$DO_BUILD_WEB" -eq 1 ]; then
  build_web
fi

if [ "$MODE" = "maint" ]; then
  ok "Tareas de mantenimiento completadas."
  exit 0
fi

# ---------------------------------------------------------------------------
# Arranque
# ---------------------------------------------------------------------------

start_api() {
  local args=(up -d --remove-orphans)
  if [ "$NO_BUILD" -eq 0 ]; then
    args+=(--build)
  fi

  log "Levantando el contenedor de la API..."
  if ! compose "${args[@]}"; then
    if [ "$NO_BUILD" -eq 1 ]; then
      die "No se pudo usar la imagen existente. Ejecuta sin --no-build para reconstruirla."
    fi
    die "Docker Compose falló al levantar la API."
  fi

  if ! wait_http "${LS_API_URL}/healthz" "API"; then
    show_logs_on_failure
    exit 1
  fi
}

case "$MODE" in
  prod)
    export BUILD_WEB=1
    start_api
    ok "App lista: http://localhost:${LS_PORT}"
    open_browser "http://localhost:${LS_PORT}"
    if [ "$DO_LOGS" -eq 1 ]; then
      log "Siguiendo logs (Ctrl+C para salir; el contenedor sigue activo)..."
      compose logs -f app
    fi
    ;;

  dev)
    export BUILD_WEB=0
    start_api

    install_npm_deps

    if [ "$DO_BUILD_WEB" -eq 0 ]; then
      check_web_build
    fi

    ok "API lista: ${LS_API_URL}"
    log "npm run dev (Vite HMR): http://127.0.0.1:${LS_WEB_PORT}"
    log "Al detener npm run dev (Ctrl+C) la API seguirá activa. Apaga todo con: ./start.sh --stop"
    open_browser "http://127.0.0.1:${LS_WEB_PORT}"

    [ -x web/node_modules/.bin/vite ] ||
      die "Vite no está instalado en web/node_modules. Ejecuta ./start.sh --update."

    cd web
    exec npm run dev -- --port "$LS_WEB_PORT" --strictPort
    ;;
esac
