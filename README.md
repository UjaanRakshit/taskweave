# TaskWeave

Multi-tenant workflow orchestration service. Users define workflows as DAGs of
tasks, run them, and watch execution animate live in the browser. Backed by
durable Postgres state, idempotent execution, retries, and a full audit trail.

## Status

Work in progress, built milestone by milestone.

Live skeleton: https://taskweave-ujaan.fly.dev (`/healthz`, `/readyz`, `/api/v1/ping`).

### Done so far

- **M0 Foundation:** monorepo layout, uv tooling + lockfile, FastAPI skeleton
  (`/healthz`, `/readyz`, `/api/v1/ping`), shared config + structured JSON
  logging + request_id middleware + error envelope, SQLAlchemy engine/session,
  tenant-scoped repository base, Alembic baseline migration, worker/scheduler
  stubs, Dockerfiles + compose for local dev, CI, Fly.io deploy config.

## Layout

```
apps/       api, worker, scheduler processes
libs/       core (domain), db (engine/session/repo/migrations), common (config/log/errors)
tests/      unit, integration, e2e
docker/     Dockerfiles + compose for local dev
```

## Local dev

```bash
uv sync --extra dev
docker compose -f docker/docker-compose.yml up -d   # postgres + redis
cp .env.example .env
uv run alembic -c libs/db/alembic.ini upgrade head
uv run uvicorn api.main:app --reload
```

Then hit http://localhost:8000/healthz.

## Quality

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy libs
uv run pytest
```
