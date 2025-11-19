"""The result of executing one task attempt.

The worker runs a task body (which may do I/O) and returns one of these pure
outcome objects; the engine then applies it inside a transaction. Keeping the
decision (what happened) separate from the persistence (how state changes) keeps
the worker free of DB-transaction concerns and makes outcomes easy to test.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Succeed:
    output: dict[str, Any]


@dataclass
class Fail:
    error: dict[str, Any]
    retryable: bool = True


@dataclass
class WaitUntil:
    """Park the task WAITING until a wake time (Delay/Timer). Holds no worker."""

    wake_at: datetime.datetime
    output: dict[str, Any] = field(default_factory=dict)


@dataclass
class WaitForCallback:
    """Park the task WAITING for an external callback (Webhook). Holds no worker."""

    token: str
    expires_at: datetime.datetime
    output: dict[str, Any] = field(default_factory=dict)


@dataclass
class SelectBranch:
    """Succeed and select which downstream node keys proceed (Conditional Branch)."""

    selected: list[str]
    output: dict[str, Any] = field(default_factory=dict)


Outcome = Succeed | Fail | WaitUntil | WaitForCallback | SelectBranch
