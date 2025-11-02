"""Structured JSON logging built on structlog.

One request_id is bound into a contextvar per request and shows up on every log
line emitted while handling that request. Workers bind attempt_id the same way
in later milestones.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, cast

import structlog

from common.config import Settings, get_settings

_configured = False


def configure_logging(settings: Settings | None = None) -> None:
    """Set up structlog to emit JSON lines to stdout. Safe to call repeatedly."""
    global _configured

    if settings is None:
        settings = get_settings()

    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a bound logger, configuring logging on first use."""
    if not _configured:
        configure_logging()
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))


def bind_request_id(request_id: str) -> None:
    """Bind a request_id into the logging context for the current task."""
    structlog.contextvars.bind_contextvars(request_id=request_id)


def clear_context() -> None:
    """Drop all bound contextvars, called at the end of a request."""
    structlog.contextvars.clear_contextvars()
