# Root Dockerfile for the api service. Fly's remote builder uses the Dockerfile's
# directory as the build context, so this lives at the repo root to COPY libs/,
# apps/, and build the web frontend. The per-service Dockerfiles under docker/
# are used by compose locally.

# --- stage 1: build the React frontend into a static bundle ---
FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

# --- stage 2: the python api image, with the built frontend copied in ---
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV TASKWEAVE_WEB_DIST=/app/web-dist

COPY --from=ghcr.io/astral-sh/uv:0.4 /uv /bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY libs ./libs
COPY apps ./apps
RUN uv sync --frozen --no-dev

# the compiled SPA, served same-origin by the api (apps/api/static.py)
COPY --from=web /web/dist ./web-dist

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
