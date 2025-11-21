"""Resolve an Actor for a WebSocket connection.

A WebSocket handshake carries the same cookies and Authorization header as an
HTTP request, so we reuse the exact session/api-key resolution from api.deps.
Returns None instead of raising, since a WS rejection is a close, not an HTTP
error envelope.
"""

from __future__ import annotations

from common.config import get_settings
from common.errors import UnauthorizedError
from db.session import session_scope
from fastapi import WebSocket

from api.deps import Actor, _resolve_api_key, _resolve_session


def actor_from_ws(ws: WebSocket) -> Actor | None:
    auth = ws.headers.get("Authorization")
    with session_scope() as db:
        try:
            if auth and auth.startswith("Bearer "):
                return _resolve_api_key(db, auth[len("Bearer ") :])
            cookie = ws.cookies.get(get_settings().session_cookie_name)
            if cookie:
                return _resolve_session(db, cookie)
        except UnauthorizedError:
            return None
    return None
