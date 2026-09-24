# syntax=docker/dockerfile:1
ARG TORCH_VARIANT=cpu

# ---- web-build: Node LTS -> dist/ ----
FROM node:22-alpine AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- runtime: Python 3.12 + FFmpeg ----
FROM python:3.12-slim AS runtime
LABEL com.localstemstudio="true"
ARG TORCH_VARIANT=cpu

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LS_WEB_DIST=/srv/dist \
    TMPDIR=/work

WORKDIR /srv
COPY infra/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY infra/healthcheck.py /usr/local/bin/healthcheck.py
RUN chmod +x /usr/local/bin/entrypoint.sh

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -u 10001 -m appuser \
    && mkdir -p /data /models /work /srv/dist \
    && chown -R appuser:appuser /data /models /work /srv

COPY core/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY core/app /srv/app
COPY --from=web-build /web/dist /srv/dist

USER appuser
EXPOSE 8000
ENTRYPOINT ["entrypoint.sh"]