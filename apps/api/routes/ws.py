"""WebSocket endpoint streaming a run's live state.

On connect we authenticate, confirm the run belongs to the caller's tenant, and
send a full snapshot from Postgres (the durable truth). We then subscribe to the
run's Redis channel and forward every delta. A reconnecting client gets a fresh
snapshot, so no state is ever lost even if it missed deltas while away.

State changes are published by the db-layer after-commit listener (libs/db/
events.py), so any process (API, worker, scheduler) feeds this stream.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from common.events import channel_for
from common.logging import get_logger
from common.metrics import dec_ws_connection, inc_ws_connection
from common.redis_client import get_async_redis
from db.models import Run, Task
from db.session import session_scope
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from api.ws_auth import actor_from_ws

router = APIRouter(tags=["realtime"])
log = get_logger("ws")


def _snapshot(tenant_id: uuid.UUID, run_id: uuid.UUID) -> dict[str, Any] | None:
    with session_scope() as db:
        run = db.execute(
            select(Run).where(Run.tenant_id == tenant_id, Run.id == run_id)
        ).scalar_one_or_none()
        if run is None:
            return None
        tasks = list(
            db.execute(select(Task).where(Task.run_id == run.id).order_by(Task.created_at)).scalars()
        )
        return {
            "type": "snapshot",
            "run_id": str(run.id),
            "run": {
                "id": str(run.id),
                "state": run.state,
                "trigger": run.trigger,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            },
            "tasks": [
                {
                    "id": str(t.id),
                    "node_key": t.node_key,
                    "type": t.type,
                    "state": t.state,
                    "attempts_count": t.attempts_count,
                }
                for t in tasks
            ],
        }


@router.websocket("/ws/runs/{run_id}")
async def run_updates(websocket: WebSocket, run_id: uuid.UUID) -> None:
    await websocket.accept()
    actor = actor_from_ws(websocket)
    if actor is None:
        await websocket.close(code=4401)  # app-level "unauthorized"
        return

    snapshot = _snapshot(actor.tenant_id, run_id)
    if snapshot is None:
        await websocket.close(code=4404)  # app-level "not found / not yours"
        return
    await websocket.send_json(snapshot)

    # if Redis is unreachable the client still has the durable snapshot; we just
    # cannot stream live deltas, so close cleanly rather than erroring
    try:
        pubsub = get_async_redis().pubsub()
        await pubsub.subscribe(channel_for(run_id))
    except Exception as exc:
        log.warning("ws_subscribe_failed", run_id=str(run_id), error=str(exc))
        await websocket.close(code=1011)  # internal error; snapshot already sent
        return

    inc_ws_connection()
    try:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg is not None and msg.get("type") == "message":
                await websocket.send_text(_as_text(msg["data"]))
            else:
                # keep the loop responsive to client disconnects
                await asyncio.sleep(0)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # Redis hiccup: drop the live stream, state is durable
        log.warning("ws_stream_ended", run_id=str(run_id), error=str(exc))
    finally:
        dec_ws_connection()
        try:
            await pubsub.unsubscribe(channel_for(run_id))
            await pubsub.aclose()  # type: ignore[no-untyped-call]
        except Exception:
            pass


def _as_text(data: Any) -> str:
    if isinstance(data, bytes):
        return data.decode()
    if isinstance(data, str):
        return data
    return json.dumps(data)
