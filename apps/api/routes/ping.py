"""Stub v1 endpoint. Real domain endpoints land in later milestones."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["v1"])


@router.get("/ping")
def ping() -> dict[str, str]:
    return {"message": "pong"}
