"""M6 realtime: WebSocket snapshot, live deltas, fan-out, reconnect re-sync.

These need both Postgres and Redis. The app publishes state-change events from the
db-layer after-commit listener; the WS endpoint subscribes and forwards them, so
driving the engine in a separate session must surface deltas on the socket.
"""

from __future__ import annotations

import uuid

from db.execution import claim_one, complete_attempt
from db.session import session_scope
from fastapi import FastAPI
from fastapi.testclient import TestClient

_GRAPH = {
    "nodes": [
        {"key": "a", "type": "delay", "config": {"delay_ms": 500}},
        {"key": "b", "type": "delay", "config": {"delay_ms": 500}},
    ],
    "edges": [{"from": "a", "to": "b"}],
}


def _client(app: FastAPI, email: str = "rt@example.com") -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/api/v1/auth/signup", json={"email": email, "password": "supersecret123"})
    c.post("/api/v1/auth/login", json={"email": email, "password": "supersecret123"})
    return c


def _make_run(c: TestClient) -> str:
    wid = c.post("/api/v1/workflows", json={"name": "wf"}).json()["id"]
    c.post(f"/api/v1/workflows/{wid}/versions", json={"graph": _GRAPH})
    return str(c.post(f"/api/v1/workflows/{wid}/runs", json={}).json()["id"])


def _drain_one(worker: str = "w") -> bool:
    with session_scope() as s:
        att = claim_one(s, worker)
        if att is None:
            return False
        aid = att.id
    with session_scope() as s:
        complete_attempt(s, attempt_id=aid, success=True, output={"ok": 1})
    return True


def test_ws_sends_snapshot_on_connect(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    rid = _make_run(c)
    with c.websocket_connect(f"/ws/runs/{rid}") as ws:
        snap = ws.receive_json()
    assert snap["type"] == "snapshot"
    assert snap["run"]["state"] == "running"
    assert {t["node_key"] for t in snap["tasks"]} == {"a", "b"}


def test_ws_rejects_unauthenticated(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    rid = _make_run(c)
    anon = TestClient(app, raise_server_exceptions=False)
    from starlette.websockets import WebSocketDisconnect

    try:
        with anon.websocket_connect(f"/ws/runs/{rid}") as ws:
            ws.receive_json()
        raise AssertionError("expected the unauthenticated socket to be closed")
    except WebSocketDisconnect:
        pass


def test_ws_streams_live_transitions(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    rid = _make_run(c)
    with c.websocket_connect(f"/ws/runs/{rid}") as ws:
        assert ws.receive_json()["type"] == "snapshot"
        _drain_one()  # completes task "a", releasing "b"
        seen = []
        for _ in range(8):
            seen.append(ws.receive_json())
            if any(e.get("task", {}).get("state") == "succeeded" for e in seen):
                break
    types = {e["type"] for e in seen}
    assert "task.updated" in types


def test_ws_fanout_across_two_clients(app: FastAPI, clean_db: None) -> None:
    # two subscribers on the same run both receive the same published deltas,
    # which is the same path that fans out across API replicas via Redis
    c = _client(app)
    rid = _make_run(c)
    with c.websocket_connect(f"/ws/runs/{rid}") as ws1, c.websocket_connect(
        f"/ws/runs/{rid}"
    ) as ws2:
        assert ws1.receive_json()["type"] == "snapshot"
        assert ws2.receive_json()["type"] == "snapshot"
        _drain_one()
        got1 = ws1.receive_json()
        got2 = ws2.receive_json()
    assert got1["type"] in {"task.updated", "run.updated"}
    assert got2["type"] in {"task.updated", "run.updated"}


def test_ws_reconnect_resyncs_via_snapshot(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    rid = _make_run(c)
    # connect, then disconnect having missed nothing; drive run forward while away
    with c.websocket_connect(f"/ws/runs/{rid}") as ws:
        assert ws.receive_json()["type"] == "snapshot"
    _drain_one()  # state advances with no socket attached

    # reconnecting re-syncs the current truth from the snapshot, nothing lost
    with c.websocket_connect(f"/ws/runs/{rid}") as ws:
        snap = ws.receive_json()
    assert snap["type"] == "snapshot"
    states = {t["node_key"]: t["state"] for t in snap["tasks"]}
    assert states["a"] == "succeeded"


def test_ws_unknown_run_is_closed(app: FastAPI, clean_db: None) -> None:
    c = _client(app)
    from starlette.websockets import WebSocketDisconnect

    try:
        with c.websocket_connect(f"/ws/runs/{uuid.uuid4()}") as ws:
            ws.receive_json()
        raise AssertionError("expected close for an unknown run")
    except WebSocketDisconnect:
        pass
