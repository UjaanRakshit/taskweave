"""Prometheus metrics endpoint.

Counters/histograms/gauges live in common.metrics and are updated at the event.
Two gauges (queue depth, attempts in flight) are sampled here at scrape time with
cheap COUNT queries, which is simpler and more accurate than tracking them
incrementally across processes.
"""

from __future__ import annotations

from common.metrics import render_latest, set_attempts_in_flight, set_queue_depth
from db.models import Attempt
from db.session import session_scope
from fastapi import APIRouter, Response
from sqlalchemy import func, select

router = APIRouter(tags=["ops"])


def _sample_queue_gauges() -> None:
    try:
        with session_scope() as db:
            depth = db.execute(
                select(func.count())
                .select_from(Attempt)
                .where(Attempt.state == "queued", Attempt.scheduled_for <= func.now())
            ).scalar_one()
            in_flight = db.execute(
                select(func.count()).select_from(Attempt).where(Attempt.state == "leased")
            ).scalar_one()
        set_queue_depth(int(depth))
        set_attempts_in_flight(int(in_flight))
    except Exception:
        # metrics scraping must never error the endpoint; leave gauges as-is
        pass


@router.get("/metrics")
def metrics() -> Response:
    _sample_queue_gauges()
    payload, content_type = render_latest()
    return Response(content=payload, media_type=content_type)
