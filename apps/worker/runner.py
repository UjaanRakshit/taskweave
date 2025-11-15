"""The worker's claim-execute-complete loop, factored out so tests can drive it.

Each cycle claims one attempt in its own transaction, runs the (trivial) task
body, then completes and releases downstream work in a second transaction. The
two-transaction shape mirrors a real worker that does I/O outside the DB lock.
"""

from __future__ import annotations

from db.execution import claim_one, complete_attempt, execute_task_body
from db.models import Task
from db.session import session_scope


def run_once(worker_id: str) -> bool:
    """Claim and process a single attempt. Returns False if the queue is empty."""
    with session_scope() as session:
        attempt = claim_one(session, worker_id)
        if attempt is None:
            return False
        attempt_id = attempt.id
        attempt_no = attempt.attempt_no
        task = session.get(Task, attempt.task_id)
        assert task is not None
        success, output = execute_task_body(task, attempt_no)

    with session_scope() as session:
        complete_attempt(session, attempt_id=attempt_id, success=success, output=output)
    return True


def drain(worker_id: str, max_iters: int = 10000) -> int:
    """Process attempts until the queue empties. Returns how many were run."""
    processed = 0
    for _ in range(max_iters):
        if not run_once(worker_id):
            break
        processed += 1
    return processed
