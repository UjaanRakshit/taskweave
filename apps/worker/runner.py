"""The worker's claim-execute-apply loop, factored out so tests can drive it.

Each cycle claims one attempt in its own transaction, runs the task body outside
the DB lock (it may do I/O), then applies the outcome in a second transaction.
The outcome decides which engine call commits the state change.
"""

from __future__ import annotations

from core.outcomes import Fail, SelectBranch, Succeed, WaitForCallback, WaitUntil
from db.execution import (
    apply_branch,
    claim_one,
    complete_attempt,
    park_for_callback,
    park_until,
    upstream_outputs,
)
from db.models import Task
from db.session import session_scope

from worker.executors import execute


def run_once(worker_id: str) -> bool:
    """Claim and process a single attempt. Returns False if the queue is empty."""
    with session_scope() as session:
        attempt = claim_one(session, worker_id)
        if attempt is None:
            return False
        attempt_id = attempt.id
        attempt_no = attempt.attempt_no
        idem = attempt.idempotency_key
        task = session.get(Task, attempt.task_id)
        assert task is not None
        task_type = task.type
        config = dict(task.config or {})
        upstream = upstream_outputs(session, task)

    outcome = execute(task_type, config, upstream, attempt_no, idem)

    with session_scope() as session:
        if isinstance(outcome, Succeed):
            complete_attempt(session, attempt_id=attempt_id, success=True, output=outcome.output)
        elif isinstance(outcome, Fail):
            complete_attempt(
                session,
                attempt_id=attempt_id,
                success=False,
                output=outcome.error,
                retryable=outcome.retryable,
            )
        elif isinstance(outcome, WaitUntil):
            park_until(session, attempt_id=attempt_id, wake_at=outcome.wake_at)
        elif isinstance(outcome, WaitForCallback):
            park_for_callback(
                session, attempt_id=attempt_id, token=outcome.token, expires_at=outcome.expires_at
            )
        elif isinstance(outcome, SelectBranch):
            apply_branch(
                session, attempt_id=attempt_id, selected=outcome.selected, output=outcome.output
            )
    return True


def drain(worker_id: str, max_iters: int = 10000) -> int:
    """Process attempts until the queue empties. Returns how many were run."""
    processed = 0
    for _ in range(max_iters):
        if not run_once(worker_id):
            break
        processed += 1
    return processed
