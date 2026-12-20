# Backend image for the API, the Celery worker and Celery beat.
# Build from the repository root so scripts/ is included:
#   docker build -f packages/backend/Dockerfile -t upscale-backend .
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH=/opt/venv/bin:$PATH \
    UPSCALE_MODE=cpu \
    UPSCALE_SCRIPT_DIR=/app/scripts

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv ffmpeg ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/venv

WORKDIR /app/packages/backend

COPY packages/backend/requirements.txt .
# Optional build secret "ca_cert" for builds behind a TLS-inspecting proxy:
#   docker build --secret id=ca_cert,src=/path/to/ca.pem ...
RUN --mount=type=secret,id=ca_cert,required=false \
    if [ -f /run/secrets/ca_cert ]; then export PIP_CERT=/run/secrets/ca_cert; fi; \
    pip install --upgrade pip && pip install -r requirements.txt

# Upscaling scripts the worker shells out to (repo layout is kept: /app/scripts)
COPY scripts /app/scripts
COPY packages/backend /app/packages/backend

RUN useradd --create-home --uid 10001 app && mkdir -p /data/jobs && chown -R app /data /app
USER app

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD curl -fsS http://localhost:5000/health || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "5000"]
