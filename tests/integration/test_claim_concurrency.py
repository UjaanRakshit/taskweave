"""Concurrency proofs: single-owner claim and exactly-once join release.

These run the race many times because a race that passes once proves nothing.
The thread targets bind the loop variables they use as default arguments so each
round's closure captures that round's values (ruff B023).
"""

from __future__ import annotations

import threading

from db.execution import claim_one
from db.models import Attempt, Run, Task
from db.session import session_scope
from sqlalchemy import select
from worker.runner import run_once

from tests.integration.helpers import make_run, node


def test_two_workers_no_double_claim(clean_db: None) -> None:
    for round_no in range(25):
        make_run({"nodes": [node("a")], "edges": []})

        results: dict[int, str | None] = {}
        barrier = threading.Barrier(2)

        def claim(
            idx: int, results: dict[int, str | None] = results, barrier: threading.Barrier = barrier
        ) -> None:
            barrier.wait()
            with session_scope() as s:
                attempt = claim_one(s, f"w{idx}")
                results[idx] = str(attempt.id) if attempt else None

        threads = [threading.Thread(target=claim, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        claimed = [v for v in results.values() if v is not None]
        assert len(claimed) == 1, f"round {round_no}: double claim {results}"


def test_concurrent_parent_completion_releases_join_once(clean_db: None) -> None:
    for _ in range(15):
        graph = {
            "nodes": [node("a"), node("b"), node("c"), node("d")],
            "edges": [
                {"from": "a", "to": "b"},
                {"from": "a", "to": "c"},
                {"from": "b", "to": "d"},
                {"from": "c", "to": "d"},
            ],
        }
        rid = make_run(graph)

        # finish A so B and C both become queued
        run_once("w0")

        # complete B and C concurrently; their releases race on D's row
        barrier = threading.Barrier(2)

        def process(barrier: threading.Barrier = barrier) -> None:
            barrier.wait()
            run_once("wX")

        threads = [threading.Thread(target=process) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # drain whatever remains (D)
        run_once("w0")
        run_once("w0")

        with session_scope() as s:
            d_task = s.execute(
                select(Task).where(Task.run_id == rid, Task.node_key == "d")
            ).scalar_one()
            d_attempts = list(
                s.execute(select(Attempt).where(Attempt.task_id == d_task.id)).scalars()
            )
            run = s.get(Run, rid)
            assert run is not None
            assert len(d_attempts) == 1, f"D scheduled {len(d_attempts)} times"
            assert run.state == "succeeded"
