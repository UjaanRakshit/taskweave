"""Debug-only routes for exercising cross-cutting behavior.

Mounted only when not in prod, so it never ships live. Used to prove the error
envelope catches an unhandled exception.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/debug", tags=["debug"])


@router.get("/boom")
def boom() -> None:
    raise RuntimeError("intentional explosion")
