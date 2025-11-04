"""Liveness and readiness endpoints."""

from __future__ import annotations

from common.redis_client import check_redis_connection
from db.session import check_db_connection
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(tags=["ops"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness: the process is up and serving."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz() -> JSONResponse:
    """Readiness: report whether Postgres and Redis are reachable."""
    db_ok = check_db_connection()
    redis_ok = check_redis_connection()
    ready = db_ok and redis_ok
    body = {
        "status": "ready" if ready else "not_ready",
        "checks": {"database": db_ok, "redis": redis_ok},
    }
    return JSONResponse(status_code=200 if ready else 503, content=body)
