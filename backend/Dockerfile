# AgriForge backend image
# Build context: repository root (see docker-compose.yml)
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Non-root runtime user
RUN groupadd --system appuser \
    && useradd --system --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser

WORKDIR /app

# CPU-only PyTorch keeps the image far smaller than the default CUDA wheel.
# Both torch and torchvision must come from this index: otherwise installing
# `timm` from PyPI pulls the CUDA torchvision wheel, which drags in ~3.5 GB of
# nvidia/triton packages. Override the index for GPU builds:
#   --build-arg TORCH_INDEX_URL=https://download.pytorch.org/whl/cu128
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install torch torchvision --index-url "${TORCH_INDEX_URL}" \
    && pip install -r requirements.txt

# Application code only (see .dockerignore for what is excluded)
COPY --chown=appuser:appuser backend ./backend
COPY --chown=appuser:appuser ml ./ml
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser docker/backend-entrypoint.sh /usr/local/bin/backend-entrypoint.sh

RUN chmod +x /usr/local/bin/backend-entrypoint.sh \
    && mkdir -p /app/uploads \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Give the model time to load before the first health probe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=5 \
    CMD python -c "import json,urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4); assert r.status == 200" || exit 1

ENTRYPOINT ["backend-entrypoint.sh"]
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
