#!/usr/bin/env bash
# Centro de modelos: atajos a la API (plan §11.3). No descarga nada sin permiso.
set -euo pipefail
BASE="${LS_API:-http://localhost:8000}"

usage() {
    cat <<'EOF'
Uso: scripts/models.sh <list|prefetch|remove|verify> [model_id]

  list                muestra catálogo + estado de cada modelo
  prefetch [preset]   descarga los modelos del preset (o todos los gestionados)
  remove <model_id>   borra el modelo
  verify <model_id>   verifica SHA-256 del modelo instalado
EOF
}

list() {
    curl -sf "$BASE/api/models" | python3 -c '
import json, sys
for m in json.load(sys.stdin)["models"]:
    st = m["status"]
    print(f"{st:10} {m[\"id\"]:14} {m[\"name\"]:28} lic={m[\"license\"]} verific={\"sí\" if m[\"verified\"] else \"no\"}")
'
}

prefetch() {
    local want="${1:-}"
    curl -sf "$BASE/api/models" | python3 -c "
import json, sys
rows = json.load(sys.stdin)['models']
ids = [r['id'] for r in rows if r.get('source_url') and (r['status'] == 'missing') and (not '$want' or '$want' in r['presets'])]
print('\n'.join(ids))
" | while read -r id; do
        [ -z "$id" ] && continue
        echo "> descargando $id"
        curl -sf -X POST "$BASE/api/models/$id/download" | python3 -m json.tool
    done
}

remove() {
    [ $# -eq 0 ] && { echo "falta model_id"; usage; exit 1; }
    curl -sf -X DELETE "$BASE/api/models/$1"
}

verify() {
    [ $# -eq 0 ] && { echo "falta model_id"; usage; exit 1; }
    curl -sf -X POST "$BASE/api/models/$1/verify"
}

cmd="${1:-help}"; shift || true
case "$cmd" in
    list) list ;;
    prefetch) prefetch "${1:-}" ;;
    remove) remove "$1" ;;
    verify) verify "$1" ;;
    help) usage ;;
    *) usage >&2; exit 2 ;;
esac