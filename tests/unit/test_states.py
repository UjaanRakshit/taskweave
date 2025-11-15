"""State-machine and eligibility unit tests (no DB)."""

from __future__ import annotations

import pytest
from core.states import (
    AttemptState,
    EdgeResolution,
    IllegalTransition,
    RunState,
    TaskState,
    assert_attempt_transition,
    assert_run_transition,
    assert_task_transition,
    compute_run_state,
    eligibility,
    resolve_edge,
)


def test_legal_task_transitions() -> None:
    assert_task_transition(TaskState.PENDING, TaskState.READY)
    assert_task_transition(TaskState.READY, TaskState.RUNNING)
    assert_task_transition(TaskState.RUNNING, TaskState.SUCCEEDED)
    assert_task_transition(TaskState.PENDING, TaskState.SKIPPED)
    assert_task_transition(TaskState.RUNNING, TaskState.RETRYING)
    assert_task_transition(TaskState.RETRYING, TaskState.READY)


def test_illegal_transition_raises() -> None:
    with pytest.raises(IllegalTransition):
        assert_task_transition(TaskState.SUCCEEDED, TaskState.RUNNING)
    with pytest.raises(IllegalTransition):
        assert_task_transition(TaskState.PENDING, TaskState.RUNNING)


def test_run_transitions() -> None:
    assert_run_transition(RunState.PENDING, RunState.RUNNING)
    assert_run_transition(RunState.RUNNING, RunState.SUCCEEDED)
    with pytest.raises(IllegalTransition):
        assert_run_transition(RunState.SUCCEEDED, RunState.RUNNING)


def test_attempt_transitions() -> None:
    assert_attempt_transition(AttemptState.QUEUED, AttemptState.LEASED)
    assert_attempt_transition(AttemptState.LEASED, AttemptState.SUCCEEDED)
    with pytest.raises(IllegalTransition):
        assert_attempt_transition(AttemptState.SUCCEEDED, AttemptState.LEASED)


def test_resolve_edge() -> None:
    assert resolve_edge(True, False) == EdgeResolution.SATISFIED
    assert resolve_edge(False, True) == EdgeResolution.TOLERATED
    assert resolve_edge(False, False) == EdgeResolution.UNSATISFIED


def test_eligibility() -> None:
    assert eligibility([EdgeResolution.SATISFIED, EdgeResolution.TOLERATED]) == "ready"
    assert eligibility([EdgeResolution.SATISFIED, EdgeResolution.UNRESOLVED]) == "wait"
    assert eligibility([EdgeResolution.UNSATISFIED, EdgeResolution.SATISFIED]) == "skip"


def test_compute_run_state() -> None:
    assert compute_run_state([TaskState.RUNNING, TaskState.SUCCEEDED], False) == RunState.RUNNING
    assert compute_run_state([TaskState.SUCCEEDED, TaskState.SKIPPED], False) == RunState.SUCCEEDED
    assert compute_run_state([TaskState.SUCCEEDED, TaskState.FAILED], True) == RunState.FAILED
    # a tolerated failure does not fail the run
    assert compute_run_state([TaskState.SUCCEEDED, TaskState.FAILED], False) == RunState.SUCCEEDED
    assert compute_run_state([], False) == RunState.SUCCEEDED
