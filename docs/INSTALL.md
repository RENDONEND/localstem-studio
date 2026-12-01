# Instalación (Ubuntu)

Guía de instalación desde cero de LocalStem Studio. Todo se ejecuta en Docker;
el host solo necesita Docker Engine + el plugin compose.

## Requisitos

- Ubuntu 20.04/22.04/24.04 (o cualquier distribución con Docker Engine ≥ 24).
- ~6 GB de disco libre (imagen con PyTorch CPU ≈ 4,5 GB) y ≥ 4 GB de RAM.
- GPU NVIDIA (opcional, perfil GPU): requiere [NVIDIA Container Toolkit](#perfil-gpu).

```bash
# 1) Docker Engine (repo oficial de Ubuntu)
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin \
                        docker-compose-plugin

sudo usermod -aG docker "$USER"   # para no usar sudo con docker
newgrp docker
```

## Puesta en marcha

```bash
git clone <repo> localstem-studio && cd localstem-studio
./start.sh        # desarrollo: API en Docker + npm run dev en http://localhost:5173
./start.sh --prod # producción: build + up + espera healthy + abre http://localhost:3000
```

Por defecto `start.sh` termina en `npm run dev` (Vite con HMR); la API queda en
`127.0.0.1:8000`. En producción todo se publica solo en `127.0.0.1:3000`
(plan §10.3). Verifica la API en modo desarrollo:

```bash
curl -s http://127.0.0.1:8000/healthz      # {"status":"ok","dirs":{...}}
curl -s http://127.0.0.1:8000/readyz       # ffmpeg/rubberband
curl -s http://127.0.0.1:8000/api/version  # versión de la app y del entorno
```

### Configuración por variables de entorno

| Variable | Por defecto | Significado |
|---|---|---|
| `LS_TTL_HOURS` | `24` | retención de trabajos (limpieza automática) |
| `LS_MAX_UPLOAD_MB` | `500` | tamaño máximo de archivo por subida |
| `LS_MAX_DURATION_S` | `3600` | duración máxima por trabajo |
| `LS_ALLOW_MODEL_DOWNLOADS` | `true` | `false` bloquea toda descarga de modelos |
| `LS_DATA_DIR` | `/data` | volumen de resultados (SQLite + stems) |
| `LS_MODELS_DIR` | `/models` | Centro de modelos |
| `LS_DEVICE` | `auto` | `cpu` fuerza CPU en demucs (el resto ya es CPU) |
| `TORCH_VARIANT` (build) | `cpu` | `cpu` o `cuda` |

## Modelos (Centro de modelos)

Nada se descarga sin pulsar el botón **Descargar** en la pestaña *Modelos*:

| Modelo | Tamaño | Presets |
|---|---|---|
| `htdemucs` (demucs, MIT) | ~80 MB | Rápido, Ensemble |
| `htdemucs_6s` (demucs, MIT) | ~55 MB | 6 stems, Ensemble |
| `roformer_bs` (BS-Roformer Viperx-1297, MIT) | ~610 MB | Equilibrado, Calidad, Voz/Instr. |
| `mdx_extra_q` (UVR-MDX-NET Inst HQ 3, **CC-BY-NC-SA**) | ~64 MB | Calidad máxima |

Los modelos se verifican con **SHA-256** contra el catálogo antes de activarse,
**incluidos los gestionados por audio-separator** (`roformer_bs`, `mdx_extra_q`):
su hash se fijó tras su descarga real y se comprueba cada vez que se lista el
Centro y antes de|Separar. Si el archivo no coincide, el modelo se marca no
verificado, **el preset queda bloqueado** con el motivo visible y hay que
borrarlo y descargarlo de nuevo (`DELETE /api/models/{id}` + Descargar).

En una máquina con GPU, `LS_DEVICE=cpu` fuerza a demucs a CPU (útil para no
ocupar la GPU o para evitarMemoryError); `auto`/`cuda` dejan que torch decida.

Prefetch por línea de comandos (opcional, requiere acción explícita):

```bash
./scripts/models.sh list
./scripts/models.sh prefetch htdemucs htdemucs_6s
./scripts/models.sh verify htdemucs
```

## Perfil GPU (NVIDIA)

```bash
# Driver (recomendado: vía apt de Ubuntu o el instalador de NVIDIA)
nvidia-smi                       # debe listar la GPU

# NVIDIA Container Toolkit
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi   # prueba

# Reconstruir la app con soporte CUDA
docker compose build --build-arg TORCH_VARIANT=cuda && docker compose up -d
```

El resto de la app es idéntica; la separación con GPU es mucho más rápida, pero
el resto de fases (análisis, mezcla, render) es CPU por diseño.

## Desarrollo y CI

```bash
core/.venv/bin/python -m pytest core/tests -q     # backend (89 tests)
core/.venv/bin/ruff check core/                    # lint
cd web && npm ci
npm run lint                                       # ESLint (hooks, promesas, tipos)
npm run lint:fix                                   # correcciones automáticas
npm run format:check                               # Prettier (sin escribir)
npm run format                                     # formatea el código
npm run typecheck                                  # tsc --noEmit
npm test                                           # Vitest (26 tests, jsdom)
npm run test:coverage                              # informe de cobertura
npm run audit                                      # npm audit (moderate+)
npm run audit:prod                                 # solo dependencias de producción
npm run audit:fix                                  # aplica fixes disponibles
npm run build
npm run check                                      # lint + format + tsc + test + build
```

No hay `postinstall` que modifique dependencias: las vulnerabilidades se
revisan con `npm run audit` y se corrigen explícitamente con `npm run audit:fix`.
`start.sh` ejecuta `npm run build` como verificación y después deja el proceso
en `npm run dev` (Vite con HMR). En modo `--prod` sirve el build desde Docker.

CI (`.github/workflows/ci.yml`): tres jobs — backend (instala con
`--require-hashes` desde `core/requirements.lock.txt`, ruff + pytest y verifica
que el lock esté al día), frontend (lint + format + typecheck + **tests de
Vitest** + audit + build) e imagen (build del Dockerfile y smoke del
contenedor: `healthz`, `readyz`, `/api/version` y cabeceras de seguridad).

Tests de web: `web/test/setup.ts` instala un doble de Web Audio (jsdom no lo
trae) para poder probar el motor de audio, la API y los componentes sin
navegador.

Para regenerar el lock tras tocar `requirements.txt`:

```bash
./scripts/requirements-lock.sh        # platforma: linux/amd64 + CPython 3.12
```

## Problemas frecuentes

- **El puerto 3000 está ocupado**: `LS_PORT=3001` no está soportado; edita
  `docker-compose.yml` (`ports: ["127.0.0.1:3001:8000"]`).
- **`clean.sh` borra modelos**: es intencionado (limpieza completa = cero residuos).
  Si quieres conservar los modelos IA descargados, usa `./clean.sh --keep-models`.
- **`clean.sh` vacía todo el caché de build de Docker** (no solo el del proyecto),
  borra las imágenes base (`node`/`python`) descargadas y las capas huérfanas.
  Usa `./clean.sh --keep-base` para conservar las bases y `--soft` para no tocar
  imágenes ni cachés.
- **Un trabajo falla con `MODEL_MISSING`**: descarga el modelo en el Centro de
  modelos; el mensaje indica exactamente cuál falta.
- **Sin GPU y lento**: usa los presets DSP (`dsp`, `drums`, `vocals_lead`) o
  `htdemucs` en lugar de `quality`/`ensemble`.
- **Cero residuos garantizados**: `./clean.sh` termina verificando que no
  quedan contenedores, volúmenes, redes ni imágenes del proyecto (sale con
  código 1 si aún hay algo).
