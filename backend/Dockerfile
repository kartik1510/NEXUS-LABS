# API image. Build context is the repository root:  docker build -f backend/Dockerfile .
# Layout inside the image mirrors the repo (/app/backend, /app/data) so the default data path works.
FROM python:3.11-slim

# SEMANTIC=true adds the embedding model (CPU-only PyTorch, about 1 GB more) for MATCHER_MODE=hybrid.
ARG SEMANTIC=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/backend/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /usr/local/bin/uv

WORKDIR /app/backend

# Dependencies first, so code changes do not reinstall them.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN if [ "$SEMANTIC" = "true" ]; then \
        uv sync --frozen --no-dev --no-install-project --extra semantic; \
    else \
        uv sync --frozen --no-dev --no-install-project; \
    fi

COPY backend/ ./
COPY data/ /app/data/

RUN useradd --create-home --uid 10001 skillbridge \
    && chown -R skillbridge:skillbridge /app
USER skillbridge

# Download the model now, as the runtime user, so the container never needs the network to start.
RUN if [ "$SEMANTIC" = "true" ]; then python -m scripts.download_model; fi

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/ready', timeout=4).status == 200 else 1)"

# Migrate and seed (both idempotent), then serve. 0.0.0.0 is the container side only:
# docker-compose.yml publishes the port on the host's 127.0.0.1.
CMD ["sh", "-c", "python -m scripts.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
