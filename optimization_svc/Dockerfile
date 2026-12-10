# Image: optimization API and migrate command (decision D-050).
# Build from the repository root:  docker build -f optimization_svc/Dockerfile -t <registry>/optimization:<tag> .
# Runs as a non-root user. Set DATABASE_URL and the other settings at run time (doc 06, doc 13); none are baked in.

FROM python:3.12-slim-bookworm AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY deployment/docker/requirements-runtime.txt /tmp/requirements-runtime.txt
RUN pip install -r /tmp/requirements-runtime.txt

FROM python:3.12-slim-bookworm AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PROJECT_ROOT=/app \
    PYTHONPATH=/app/platform_svc/src:/app/strategy_svc/src:/app/optimization_svc/src \
    APP_MODULE=optimization_svc.main:app \
    PORT=8000

RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
# The shared library lives in platform_svc and every service imports it, so all three backends are copied.
COPY platform_svc/ /app/platform_svc/
COPY strategy_svc/ /app/strategy_svc/
COPY optimization_svc/ /app/optimization_svc/
COPY deployment/docker/entrypoint-api.sh /app/deployment/docker/entrypoint-api.sh
RUN chmod 0755 /app/deployment/docker/entrypoint-api.sh \
 && mkdir -p /app/localOnly \
 && chown app:app /app/localOnly
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT', '8000'), timeout=4)"

ENTRYPOINT ["/app/deployment/docker/entrypoint-api.sh"]
CMD ["serve"]
