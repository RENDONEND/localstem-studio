#!/usr/bin/env bash
# Regenera core/requirements.lock.txt con hashes SHA-256.
#   scripts/requirements-lock.sh
# Alcance: linux/amd64 + CPython 3.12 (plataforma de la imagen Docker).
# El Dockerfile sigue usando requirements.txt (pines por versión, multiplataforma);
# el lock lo usa CI con --require-hashes para detectar deriva de dependencias.
set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PY:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "[lock] descargando ruedas resueltas..."
"$PY" -m pip download -q -r core/requirements.txt -d "$TMP" --only-binary :all:

"$PY" - "$TMP" core/requirements.lock.txt <<'PY'
import hashlib, pathlib, sys

dl, out_path = pathlib.Path(sys.argv[1]), sys.argv[2]
entries: dict[tuple[str, str], list[str]] = {}
for f in sorted(dl.glob("*")):
    parts = f.name[:-4].split("-")
    dist, ver = parts[0].replace("_", "-"), parts[1]
    entries.setdefault((dist.lower(), ver), []).append(hashlib.sha256(f.read_bytes()).hexdigest())

header = [
    "# LocalStem Studio — lock de dependencias con hashes (Fase 6)",
    "# Generado con: scripts/requirements-lock.sh",
    "# Alcance: linux/amd64 + CPython 3.12 (plataforma de la imagen). El",
    "# Dockerfile usa requirements.txt (pines por versión, multiplataforma); este",
    "# lock es el artefacto de verificación que CI instala con --require-hashes",
    "# para detectar deriva de dependencias.",
    "",
]
lines = list(header)
for (dist, ver), hs in sorted(entries.items()):
    hs = sorted(hs)
    lines.append(f"{dist}=={ver} \\")
    for i, h in enumerate(hs):
        lines.append(f"    --hash=sha256:{h}" + (" \\" if i < len(hs) - 1 else ""))
pathlib.Path(out_path).write_text("\n".join(lines) + "\n")
print(f"[lock] {len(entries)} paquetes -> {out_path}")
PY
