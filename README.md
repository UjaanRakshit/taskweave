# TaskWeave

Multi-tenant workflow orchestration service. Users define workflows as DAGs of
tasks, run them, and watch execution animate live in the browser. Backed by
durable Postgres state, idempotent execution, retries, and a full audit trail.

## Status

Work in progress, built milestone by milestone.

Live: https://taskweave-ujaan.fly.dev — the React frontend and the API are
served from one origin. Sign up, author a workflow, and trigger a run from the UI.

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
- **M5 Task catalog & scheduling:** five task types (http with an SSRF guard
  that blocks loopback/link-local/private/metadata addresses; delay/timer that
  parks the task WAITING holding no worker and wakes on a durable `wake_at`
  sweep; conditional branch with a safe no-eval grammar that selects one path
  and skips the rest; transform/map with bounded fan-out; webhook that parks for
  an external callback). A public single-use, expiring callback token endpoint
  resumes parked webhook tasks. Cron schedules get CRUD; a scheduler enqueues
  due runs under a Postgres advisory-lock leader election, idempotent on
  `(schedule, fire_time)` so leadership churn never double-fires. `/metrics`
  adds scheduler-enqueue, callback-consumed, and fan-out counters.
- **M6 Real-time & API hardening:** a `GET /ws/runs/{id}` WebSocket that
  authenticates, sends a full Postgres snapshot on connect, then streams live
  deltas; state changes publish to Redis pub/sub from an after-commit listener
  (so the API, worker, and scheduler all emit), and any replica fans them out to
  connected clients. Reconnecting re-syncs via snapshot so nothing is lost.
  Cursor pagination (`{data, next_cursor}`) on every list endpoint over the
  time-sortable UUIDv7 ids. A Redis token-bucket rate limiter per api key and per
  tenant returns `429 + Retry-After` in the envelope and fails open if Redis is
  down. A paginated `GET /runs/{id}/audit` exposes the attempt history. `/metrics`
  is completed to the full operational set: claim-latency and task-duration
  histograms, queue-depth and attempts-in-flight gauges, open-WS-connections, and
  rate-limit hits.
- **M7 Frontend:** a React + Vite + TypeScript (strict) app served same-origin
  with the API. Signup/login/logout with session-aware routing; a paginated
  workflow list; a workflow editor with two authoring modes over one undo/redo
  graph draft — a form-based fallback and a React Flow drag canvas (palette, drawn
  edges, dagre auto-layout, side-panel config) — with client-side validation that
  mirrors `libs/core` so invalid graphs are blocked before save. The centerpiece
  live-run canvas animates the DAG through task states over the WebSocket
  (per-state color, running pulse, waiting/retry badges, edges lighting as
  upstreams succeed) and re-syncs via snapshot on reconnect. Paginated run history
  with a state filter; run detail with the live canvas, task table, audit
  timeline, and cancel; cron schedule and API-key management (one-time secret
  reveal). Every surface has empty/loading/error states and the API error
  envelope renders as toasts. Vitest unit tests prove client/server validation
  parity; Playwright e2e covers the core flows against the live stack.
- **M8 Deploy & ops:** the full topology runs on Fly.io as three process groups
  off one image — `app` (API + same-origin frontend), `worker` (the execution
  loop), and `scheduler` (reaper sweeps, timer wakes, callback expiry, cron
  enqueue). Postgres is attached and Upstash Redis is wired via a Fly secret;
  Alembic runs as a gated release step before new code serves traffic. Health
  checks hit `/healthz`, readiness `/readyz`. Verified end-to-end against the live
  deployment: sign up, author a workflow, trigger a run, and the worker executes
  it to completion.
- **M9 Design system & restyle:** a graphite monochrome aesthetic driven by a
  single design-token file (`src/styles/tokens.css`) — the only place color is
  defined. Hierarchy comes from three surface depths and hairline borders; color
  appears in exactly two places: a single emerald accent reserved for primary
  actions and focus, and functional run-state colors on the live-run canvas and
  badges. Draft/validation advisories are calm amber; active tabs are a thin
  underline. Dark and light themes switch via a persisted `data-theme` toggle in
  the top nav. A unit test guards theme persistence; all prior tests stay green.

## Layout

```
apps/       api, worker, scheduler processes, web (React frontend)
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

Frontend (proxies `/api` and `/ws` to the API above):

```bash
cd apps/web
npm install
npm run dev          # http://localhost:5173
```

## Quality

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy libs apps
uv run pytest

cd apps/web
npm run typecheck
npm run build
npm test             # vitest unit tests
npm run test:e2e     # Playwright (needs the full stack running)
```
