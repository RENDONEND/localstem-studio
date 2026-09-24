#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
cmd="${1:-list}"
shift || true

exec docker compose exec -T app python -m app.cli_models "$cmd" "$@"