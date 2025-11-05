"""Logging tests."""

from __future__ import annotations

import io
import json
import logging

import structlog
from common.logging import bind_request_id, clear_context


def _buffer() -> io.StringIO:
    buf = io.StringIO()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=buf),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=False,
    )
    return buf


def test_logs_are_json() -> None:
    buf = _buffer()
    structlog.get_logger("t").info("event_a", count=3)
    payload = json.loads(buf.getvalue().strip())
    assert payload["event"] == "event_a"
    assert payload["count"] == 3
    assert payload["level"] == "info"
    structlog.reset_defaults()


def test_bound_request_id_appears() -> None:
    buf = _buffer()
    bind_request_id("rid-9")
    structlog.get_logger("t").info("with_ctx")
    clear_context()
    payload = json.loads(buf.getvalue().strip())
    assert payload["request_id"] == "rid-9"
    structlog.reset_defaults()
