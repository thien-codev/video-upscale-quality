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

# Optional AI image upscaling on the CPU (small Real-ESRGAN model, ~200 MB of PyTorch CPU wheels
# and the 5 MB weights). Default false: images then use Lanczos.
#   docker build --build-arg INSTALL_CPU_AI=true ...
ARG INSTALL_CPU_AI=false
ARG CPU_AI_MODEL_URL=https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
ARG CPU_AI_MODEL_SHA256=8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292
ENV MODEL_DIR=/app/models
COPY packages/backend/requirements-cpu-ai.txt .
RUN --mount=type=secret,id=ca_cert,required=false \
    if [ "$INSTALL_CPU_AI" = "true" ]; then \
        CA=""; if [ -f /run/secrets/ca_cert ]; then export PIP_CERT=/run/secrets/ca_cert; CA="--cacert /run/secrets/ca_cert"; fi; \
        pip install -r requirements-cpu-ai.txt \
        && mkdir -p /app/models \
        && curl -fsSL $CA -o /app/models/realesr-general-x4v3.pth "$CPU_AI_MODEL_URL" \
        && echo "$CPU_AI_MODEL_SHA256  /app/models/realesr-general-x4v3.pth" | sha256sum -c -; \
    fi

# Upscaling scripts the worker shells out to (repo layout is kept: /app/scripts)
COPY scripts /app/scripts
COPY packages/backend /app/packages/backend

RUN useradd --create-home --uid 10001 app && mkdir -p /data/jobs && chown -R app /data /app
USER app

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD curl -fsS http://localhost:5000/health || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "5000"]
