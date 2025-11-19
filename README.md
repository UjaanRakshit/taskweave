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
- **M1 Auth & tenancy:** tenants/users/api_keys/sessions tables, argon2id
  passwords, signup/login/logout/me over secure session cookies, API keys
  (secret shown once, stored as sha256 hash + prefix), one unified auth
  dependency resolving actor + tenant, repository-layer tenant scoping with
  cross-tenant denial, the validation -> error-envelope path, and a `/metrics`
  endpoint counting auth successes and failures.
- **M2 Workflows & graph:** workflows + immutable workflow_versions tables,
  workflow CRUD, version minting with monotonic version numbers, and a pure
  `libs/core` graph validator (cycles, dangling edges, self-loops, duplicate
  keys, unknown task types, per-type bad config, node/edge limits) that returns
  every error at once with a stable code and locator in the standard envelope.
  Versions are immutable; a new version is minted on each change.
- **M3 Execution core:** runs/tasks/task_dependencies/attempts tables (attempts
  are the queue), pure run/task/attempt state machines in `libs/core`, run
  materialization, atomic claim via `FOR UPDATE SKIP LOCKED`, single-transaction
  task completion with dependency release (tolerated vs intolerant failure,
  cascading skips, atomic diamond joins), retries with backoff, run trigger +
  read endpoints, and a worker claim-execute-complete loop. Concurrency tests
  prove no double-claim and exactly-once join release, looped to catch races.
- **M4 Durability & recovery:** leases + heartbeats, a reaper that re-queues
  dead-worker attempts (or terminal-fails when retries are exhausted), per-task
  retry/backoff with spacing, per-task timeouts, run-level idempotent triggers
  (`Idempotency-Key`), cooperative cancellation, restart recovery, and a stable
  per-attempt idempotency key for at-least-once + idempotent effects. `/metrics`
  adds retry, lease-expiry, timeout, and run-outcome counters. Crash recovery is
  proven by test: kill a worker mid-flight, the attempt is reaped and completed
  elsewhere with no manual step.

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
