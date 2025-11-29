"""Serve the built frontend same-origin with the API.

In production the Docker build compiles apps/web into a static bundle and copies
it to /app/web-dist; we mount the hashed assets and serve index.html for any
non-API path so client-side routes (e.g. /workflows/:id) deep-link correctly.
API, WebSocket, and ops paths are never shadowed: those routers are registered
before this, and the SPA fallback explicitly declines their prefixes.

If the bundle is absent (local API-only dev), serving is skipped entirely.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

_DIST = os.environ.get("TASKWEAVE_WEB_DIST", "/app/web-dist")

# paths owned by the backend; the SPA fallback must not answer these
_API_PREFIXES = ("/api", "/ws", "/healthz", "/readyz", "/metrics")


def mount_frontend(app: FastAPI) -> None:
    """Mount the static bundle + SPA fallback if the build output exists."""
    index = os.path.join(_DIST, "index.html")
    if not os.path.isfile(index):
        return

    assets = os.path.join(_DIST, "assets")
    if os.path.isdir(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", response_model=None, include_in_schema=False)
    def spa(request: Request, full_path: str) -> FileResponse | JSONResponse:
        if any(("/" + full_path).startswith(p) for p in _API_PREFIXES):
            return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "not found", "details": [], "request_id": getattr(request.state, "request_id", None)}})
        return FileResponse(index)
