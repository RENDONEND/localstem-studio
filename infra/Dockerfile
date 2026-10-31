# Imagen final reproducible (Fase 6): imágenes base fijadas por digest.
# Actualizar con:  docker buildx imagetools inspect <imagen>  (copiar "Digest:").
ARG TORCH_VARIANT=cpu
ARG NODE_IMAGE=node:22-alpine@sha256:0a7108bf6c7bf5de370ffb1a3ed6be93d405b43ff159f681a8d18c0e2bc2e402
ARG PYTHON_IMAGE=python:3.12-slim@sha256:2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9

# ---- web-build: Node LTS -> dist/ ----
FROM ${NODE_IMAGE} AS web-build
ARG BUILD_WEB=1
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN if [ "$BUILD_WEB" != "1" ]; then \
        rm -rf dist && mkdir -p dist && echo "dev" > dist/.devbuild; \
    else \
        npm run build; \
    fi

# ---- runtime: Python 3.12 + FFmpeg + rubberband ----
FROM ${PYTHON_IMAGE} AS runtime
LABEL com.localstemstudio="true" \
      org.opencontainers.image.title="LocalStem Studio" \
      org.opencontainers.image.description="Separador de stems, análisis musical y estudio de mezcla (100% local)" \
      org.opencontainers.image.licenses="MIT"
ARG TORCH_VARIANT=cpu

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_RETRIES=10 \
    PIP_TIMEOUT=120 \
    LS_WEB_DIST=/srv/dist \
    TMPDIR=/work \
    XDG_CACHE_HOME=/work/cache \
    NUMBA_CACHE_DIR=/work/numba \
    MPLCONFIGDIR=/work/matplotlib

WORKDIR /srv
COPY infra/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY infra/healthcheck.py /usr/local/bin/healthcheck.py
RUN chmod +x /usr/local/bin/entrypoint.sh

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 build-essential rubberband-cli \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -u 10001 -m appuser \
    && mkdir -p /data /models /work /srv/dist \
    && chown -R appuser:appuser /data /models /work /srv

COPY core/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# ---- IA (Fase 2): torch por variante; por defecto CPU ----
ARG TORCH_VARIANT=cpu
COPY core/requirements-ai.txt /tmp/requirements-ai.txt
RUN if [ "$TORCH_VARIANT" = "cpu" ]; then \
        pip install --no-cache-dir \
            --extra-index-url https://download.pytorch.org/whl/cpu \
            -r /tmp/requirements-ai.txt; \
    else \
        pip install --no-cache-dir -r /tmp/requirements-ai.txt; \
    fi

# onnxruntime en su propia capa para no invalidar el caché del pip de IA pesado
# (requerido por audio_separator, perfil CPU).
RUN pip install --no-cache-dir onnxruntime==1.20.1

COPY core/app /srv/app
COPY --from=web-build /web/dist /srv/dist

USER appuser
EXPOSE 8000
ENTRYPOINT ["entrypoint.sh"]