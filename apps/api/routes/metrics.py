"""Prometheus metrics endpoint."""

from __future__ import annotations

from common.metrics import render_latest
from fastapi import APIRouter, Response

router = APIRouter(tags=["ops"])


@router.get("/metrics")
def metrics() -> Response:
    payload, content_type = render_latest()
    return Response(content=payload, media_type=content_type)
