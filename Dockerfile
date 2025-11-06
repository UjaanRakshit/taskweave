# Root Dockerfile for the api service. Fly's remote builder uses the Dockerfile's
# directory as the build context, so this lives at the repo root to COPY libs/
# and apps/. The per-service Dockerfiles under docker/ are used by compose locally.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.4 /uv /bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY libs ./libs
COPY apps ./apps
RUN uv sync --frozen --no-dev

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
