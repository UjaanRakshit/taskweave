"""Run, Task, and Attempt state machines plus dependency eligibility.

Pure domain logic, no DB. Illegal transitions raise IllegalTransition so a bug
surfaces loudly instead of silently corrupting a run. The execution engine in
libs/db calls assert_*_transition before writing any new state.
"""

from __future__ import annotations

from enum import StrEnum


class IllegalTransition(Exception):
    """Raised when code attempts a state change the machine does not allow."""


class TaskState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    WAITING = "waiting"
    RETRYING = "retrying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class RunState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class AttemptState(StrEnum):
    QUEUED = "queued"
    LEASED = "leased"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    ABANDONED = "abandoned"


class EdgeResolution(StrEnum):
    UNRESOLVED = "unresolved"
    SATISFIED = "satisfied"
    TOLERATED = "tolerated"
    UNSATISFIED = "unsatisfied"


TASK_TERMINAL = frozenset({TaskState.SUCCEEDED, TaskState.FAILED, TaskState.SKIPPED})
RUN_TERMINAL = frozenset({RunState.SUCCEEDED, RunState.FAILED, RunState.CANCELED})

_TASK_ALLOWED: dict[TaskState, frozenset[TaskState]] = {
    TaskState.PENDING: frozenset({TaskState.READY, TaskState.SKIPPED}),
    TaskState.READY: frozenset({TaskState.RUNNING, TaskState.SKIPPED}),
    TaskState.RUNNING: frozenset(
        {
            TaskState.SUCCEEDED,
            TaskState.FAILED,
            TaskState.WAITING,
            TaskState.RETRYING,
            TaskState.SKIPPED,
        }
    ),
    TaskState.WAITING: frozenset(
        {TaskState.RUNNING, TaskState.SUCCEEDED, TaskState.FAILED, TaskState.SKIPPED}
    ),
    # a retry's fresh queued attempt is claimed directly into RUNNING; READY is
    # the intermediate the spec diagram shows when backoff has yet to elapse
    TaskState.RETRYING: frozenset({TaskState.READY, TaskState.RUNNING, TaskState.SKIPPED}),
}

_RUN_ALLOWED: dict[RunState, frozenset[RunState]] = {
    RunState.PENDING: frozenset({RunState.RUNNING, RunState.CANCELED}),
    RunState.RUNNING: frozenset({RunState.SUCCEEDED, RunState.FAILED, RunState.CANCELED}),
}

_ATTEMPT_ALLOWED: dict[AttemptState, frozenset[AttemptState]] = {
    AttemptState.QUEUED: frozenset({AttemptState.LEASED, AttemptState.ABANDONED}),
    AttemptState.LEASED: frozenset(
        {AttemptState.SUCCEEDED, AttemptState.FAILED, AttemptState.ABANDONED}
    ),
}


def assert_task_transition(current: TaskState, new: TaskState) -> None:
    if new not in _TASK_ALLOWED.get(current, frozenset()):
        raise IllegalTransition(f"task cannot go {current} -> {new}")


def assert_run_transition(current: RunState, new: RunState) -> None:
    if new not in _RUN_ALLOWED.get(current, frozenset()):
        raise IllegalTransition(f"run cannot go {current} -> {new}")


def assert_attempt_transition(current: AttemptState, new: AttemptState) -> None:
    if new not in _ATTEMPT_ALLOWED.get(current, frozenset()):
        raise IllegalTransition(f"attempt cannot go {current} -> {new}")


def resolve_edge(task_succeeded: bool, continue_on_failure: bool) -> EdgeResolution:
    """Resolution an outgoing edge gets once its source task is terminal."""
    if task_succeeded:
        return EdgeResolution.SATISFIED
    return EdgeResolution.TOLERATED if continue_on_failure else EdgeResolution.UNSATISFIED


def eligibility(incoming: list[EdgeResolution]) -> str:
    """Decide what a downstream task should do given its incoming resolutions.

    Returns "ready" (all edges acceptable), "skip" (an intolerant failure
    upstream), or "wait" (some edge still unresolved).
    """
    if any(r == EdgeResolution.UNSATISFIED for r in incoming):
        return "skip"
    if all(r in (EdgeResolution.SATISFIED, EdgeResolution.TOLERATED) for r in incoming):
        return "ready"
    return "wait"


def compute_run_state(task_states: list[TaskState], has_fatal_failure: bool) -> RunState:
    """Compute the run state from its task states.

    The run is RUNNING until every task is terminal. Once terminal it is FAILED
    if any failure was fatal (not tolerated by a continue-on-failure edge),
    otherwise SUCCEEDED. has_fatal_failure is decided by the engine, which has
    the edge resolutions; a tolerated failure does not fail the run.
    """
    if not task_states:
        return RunState.SUCCEEDED
    if any(s not in TASK_TERMINAL for s in task_states):
        return RunState.RUNNING
    return RunState.FAILED if has_fatal_failure else RunState.SUCCEEDED
