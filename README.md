# Erebus

A durable, multi-tenant workflow engine. Users define workflows as DAGs of tasks, trigger runs over an API or a cron schedule, and watch every task animate through its state **live in the browser**. Erebus uses Postgres as both the source of truth *and* the work queue: claims are atomic `FOR UPDATE SKIP LOCKED`, every state change is a single transaction, and dependency release, retries, timeouts, and crash recovery are all proven by test. Redis carries only ephemeral real-time fan-out and rate-limit counters; lose it and the engine keeps running. The whole thing (API, worker, scheduler, and a React frontend) ships from one image to a live URL.

![Erebus: authoring a workflow and watching a run animate live](media/erebus-demo.gif)

> Authoring a DAG in the browser, triggering a run, and watching tasks animate `pending → running → succeeded` over a WebSocket: snapshot-on-connect then live deltas, straight from the deployed app at **[erebus-ujaan.fly.dev](https://erebus-ujaan.fly.dev)**.

[Quickstart](#quickstart) · [Highlights](#highlights) · [Architecture](#architecture) · [Execution model](#execution-model) · [Correctness](#correctness) · [Build & test](#build-test-deploy)

## Highlights

- **Postgres is the queue.** No Celery, no SQS, no separate broker. Workers claim attempts with `UPDATE … FOR UPDATE SKIP LOCKED`, so two workers never run the same task and the queue is exactly as durable and transactional as the rest of the state. Concurrency tests prove **no double-claim** and **exactly-once join release** under contention, looped to surface races.
- **Crash recovery with no manual step.** Tasks run under a lease with heartbeats; a reaper re-queues attempts abandoned by a dead worker (or terminal-fails them once retries are exhausted). A test kills a worker mid-flight and asserts the run still completes elsewhere.
- **Durable waits that hold no worker.** Delay/timer and webhook tasks park to a `WAITING` state in Postgres and free their worker; a scheduler sweep wakes timers on a `wake_at`, and a single-use, expiring callback token resumes webhook tasks. A run can sleep for a day without occupying a thread.
- **Live, reconnect-safe run canvas.** `GET /ws/runs/{id}` sends a full snapshot from Postgres on connect, then streams deltas published from an after-commit hook, so the API, worker, *and* scheduler all emit, any replica fans out to clients, and a refresh re-syncs from the snapshot with nothing lost.
- **Real multi-tenancy and auth.** argon2id sessions + API keys (secret shown once, stored as a hash + prefix), one unified auth dependency, and tenant scoping enforced in the repository layer with cross-tenant denial tested.
- **Production-shaped API.** One JSON error envelope everywhere, cursor pagination on every list endpoint, a Redis token-bucket rate limiter that **fails open** if Redis is down, idempotent run triggers via `Idempotency-Key`, a paginated audit log, and a `/metrics` endpoint covering queue depth, claim latency, task-duration histograms, retries, reaper re-queues, WS connections, and run outcomes.
- **Live and verified.** Deployed on Fly.io as three process groups off one image. Green across **155 backend tests** (78 unit + 77 integration against real Postgres), **12 frontend unit tests** (client/server graph-validation parity), and **5 Playwright e2e** flows driven against the live stack, plus a strict `ruff` + `mypy --strict` gate.

Stack: Python 3.12 · FastAPI · SQLAlchemy 2 (sync, psycopg3) · Alembic · Postgres · Redis · React 18 + Vite + TypeScript (strict) · React Flow + dagre · deployed on Fly.io.

<table>
  <tr>
    <td width="50%"><img src="media/canvas.png" alt="Authoring a DAG on the drag canvas" width="100%"></td>
    <td width="50%"><img src="media/run-complete.png" alt="A completed run on the live canvas" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><em>Authoring a DAG on the drag canvas: palette, drawn edges, dagre auto-layout.</em></td>
    <td align="center"><em>A run on the live canvas: every task succeeded, edges lit, streamed over the WebSocket.</em></td>
  </tr>
</table>

## Quickstart

Run the backend against a local Postgres + Redis (docker-compose), apply migrations, and serve the API:

```sh
uv sync --extra dev
docker compose -f docker/docker-compose.yml up -d   # postgres + redis
uv run alembic -c libs/db/alembic.ini upgrade head
uv run uvicorn api.main:app --reload                # http://localhost:8000
```

In another shell, run a worker and the scheduler so triggered runs actually execute and timers wake:

```sh
uv run python -m worker.main       # claims and runs attempts
uv run python -m scheduler.main    # reaper sweeps, timer wakes, cron enqueue
```

Bring up the frontend (proxies `/api` and `/ws` to the API above):

```sh
cd apps/web && npm install && npm run dev    # http://localhost:5173
```

Then sign up, author a workflow on the canvas, hit **Run**, and watch it animate. Or skip local setup entirely and use the live deployment: **[erebus-ujaan.fly.dev](https://erebus-ujaan.fly.dev)**.

## What's inside

| Layer | Implementation |
|---|---|
| Queue & claim | attempts table *is* the queue; atomic claim via `UPDATE … FOR UPDATE SKIP LOCKED`; one transaction per state change |
| Orchestration | pure run/task/attempt state machines in `libs/core`; dependency release with tolerated-vs-intolerant failure, cascading skips, and atomic diamond joins |
| Durability | per-attempt leases + heartbeats, a reaper for dead workers, per-task retries with backoff, per-task timeouts, run-level idempotent triggers, cooperative cancellation, restart recovery |
| Task catalog | `http` (with an SSRF guard blocking loopback/link-local/private/metadata IPs), `delay`/timer, conditional `branch` (safe no-`eval` grammar), `transform_map` (bounded fan-out), `webhook_wait` (parks for an external callback) |
| Scheduling | cron schedules with a Postgres advisory-lock leader election; enqueue is idempotent on `(schedule, fire_time)` so leadership churn never double-fires |
| Realtime | `GET /ws/runs/{id}`: Postgres snapshot on connect, then deltas over Redis pub/sub from a SQLAlchemy after-commit listener; reconnect re-syncs |
| API hardening | one error envelope, cursor pagination everywhere, Redis token-bucket rate limiting (fails open), `Idempotency-Key`, paginated audit log, full Prometheus metric set |
| Frontend | React + Vite + strict TS; form **and** drag-canvas authoring over one undo/redo graph draft; client-side validation mirroring `libs/core`; the live-run canvas; graphite design-token system with dark/light themes |
| Deploy | one Docker image, three Fly process groups (`app` / `worker` / `scheduler`); Alembic runs as a gated release step; same-origin frontend |

Built milestone by milestone (M0-M9), each landing behind a green gate: foundation, auth & tenancy, the graph validator, the execution core, durability & recovery, the task catalog & scheduler, realtime & API hardening, the frontend, the deploy topology, and the design system.

## Architecture

A monorepo of three deployable apps over three shared libraries. `libs/core` is pure domain logic (no FastAPI, no database), so the state machines and graph rules are unit-tested in isolation and reused identically by the API, the worker, and (mirrored in TypeScript) the browser.

```
apps/
  api/        FastAPI: auth, workflows, runs, schedules, api-keys, the
              /ws/runs/{id} WebSocket, /metrics, and same-origin serving of
              the built frontend.
  worker/     the claim → execute → apply loop; one attempt per transaction.
  scheduler/  reaper sweeps (lease expiry, timeouts), timer wakes, callback
              expiry, and cron enqueue under an advisory-lock leader election.
  web/        React + Vite + TypeScript frontend (drag canvas, live-run view).

libs/
  core/       pure domain: run/task/attempt state machines, edge resolution,
              the graph validator + task-type registry, retry/backoff, branch
              grammar, SSRF guard, cron + transform helpers. No I/O.
  db/         SQLAlchemy models, session, tenant-scoped repositories, the
              execution engine (materialize, claim, complete, release, reap,
              wake, callbacks), cursor pagination, Alembic migrations.
  common/     config, structured JSON logging, the error envelope, request-id
              middleware, Prometheus metrics, Redis client, event publishing.

tests/        unit (pure core) + integration (against real Postgres):
              concurrency, durability, idempotency, tenancy, realtime, rate
              limiting, pagination.
```

Postgres is the single source of truth and the work queue. Redis is strictly non-authoritative (pub/sub fan-out for the live canvas and rate-limit counters), so its loss degrades live updates and disables limiting but never corrupts or stalls execution (the rate limiter fails open and is logged). The frontend is served from the same origin as the API, so there is no CORS surface and the WebSocket shares the cookie session.

## Execution model

A run is **materialized** from an immutable workflow version: every node becomes a task row, every edge a dependency row, and source tasks (no incoming edges) get a queued attempt. The lifecycle of one attempt:

1. **Claim.** A worker runs `UPDATE attempts … FOR UPDATE SKIP LOCKED LIMIT 1`, leasing exactly one due attempt. `SKIP LOCKED` means N workers scale out with zero coordination and never collide.
2. **Execute.** The task body runs *outside* the DB transaction (it may do I/O). Attempts are scheduled against the **database clock**, not the worker's, so clock skew never makes a fresh attempt briefly unclaimable.
3. **Apply.** The outcome commits in one transaction: the attempt and task move to a terminal state, downstream edges resolve, and any now-eligible downstream task is enqueued, all atomically. Downstream rows are locked so two parents completing a diamond join enqueue it **exactly once**.

Failure is first-class: a task with retries left is re-queued with backoff; an exhausted or non-retryable failure is terminal and cascades skips down intolerant edges, while edges marked tolerant let the run continue. Durable waits (`delay`, `webhook_wait`) park to `WAITING` and release the worker; the scheduler resumes them. A late or duplicate completion of an already-finished attempt is a no-op, which is what makes at-least-once delivery safe.

## Correctness

The hard parts are concurrency, recovery, and idempotency, so those are tested against a **real Postgres**, not mocks, several with internal repeat-loops to shake out races.

| Property | How it's verified |
|---|---|
| No double-claim | two workers race the same queue; every attempt is claimed once (looped) |
| Exactly-once join release | a diamond DAG; the join task is enqueued exactly once when both parents finish |
| Crash recovery | a worker is killed mid-attempt; the reaper re-queues it and another completes the run |
| Retry then succeed / exhaust | forced failures retry with backoff, then succeed or terminal-fail as configured |
| Timeout | a task exceeding `timeout_ms` is failed by the reaper sweep |
| Idempotent trigger | a repeated `Idempotency-Key` returns the same run, including under a concurrent race |
| At-least-once, no double effect | a re-queued attempt carries a stable idempotency key; late completions are no-ops |
| Cooperative cancellation | a cancel stops in-flight work at the next heartbeat and skips un-started tasks |
| Tenant isolation | cross-tenant reads and writes are denied at the repository layer |
| Durable timer & callback | a delay parks `WAITING`, wakes on the sweep, and releases downstream; a webhook resumes from a single-use token (second use is rejected) |
| Realtime fan-out | a state change in one process surfaces as a WS delta to a connected client; reconnect re-syncs from the snapshot |
| Rate limiting & fail-open | the limiter returns `429 + Retry-After`; with Redis down it allows traffic instead of blocking |
| Graph validation parity | the browser validator and `libs/core` return the same codes/locators for the same graph (unit-tested both sides) |

Test suites: **155 backend** (`pytest`, 78 unit + 77 integration), **12 frontend unit** (`vitest`), and **5 Playwright e2e** against the live stack, behind a `ruff` + `ruff format` + `mypy --strict` gate.

## Build, test, deploy

Backend: requires [uv](https://docs.astral.sh/uv/) and a Postgres + Redis (the compose file provides both):

```sh
uv sync --extra dev
uv run ruff check . && uv run mypy libs apps
uv run pytest                      # 155 tests against a live Postgres
```

Frontend:

```sh
cd apps/web && npm install
npm run typecheck && npm run build
npm test                           # vitest unit tests
npm run test:e2e                   # Playwright (needs the full stack up)
```

Deploy is one image to Fly.io with three process groups (`app`, `worker`, `scheduler`); Alembic runs as a gated release step, so a failed migration blocks the rollout. The frontend is compiled in a Node build stage and served same-origin by the API. Postgres is attached and Redis is wired via a Fly secret.

```sh
fly deploy --remote-only           # builds the image, runs migrations, rolls the machines
```
