"""E2E: concurrent writes stay consistent through the real server + SQLite.

Taskdog is used de-facto multi-writer (one person driving several AI agents at
once), so these lock in the contract that concurrent HTTP writes neither error
nor lose/corrupt data. It holds today because the engine runs SQLite in WAL mode
with a 30s busy_timeout (see engine_factory.py); these tests would fail if that
serialization guarantee regressed.

Each thread uses its own TaskdogApiClient because a client wraps a single
httpx.Client that must not be shared across threads.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from taskdog_client.taskdog_api_client import TaskdogApiClient

from taskdog_core.domain.entities.task import TaskStatus
from taskdog_core.domain.exceptions.task_exceptions import ConflictError

_WRITERS = 20


def test_concurrent_updates_to_same_task_stay_consistent(
    client: TaskdogApiClient, live_server: str
) -> None:
    task = client.create_task(name="contended", priority=1)
    priorities = list(range(2, 2 + _WRITERS))

    def update_priority(priority: int) -> None:
        api = TaskdogApiClient(base_url=live_server)
        try:
            api.update_task(task.id, priority=priority)
        finally:
            api.close()

    with ThreadPoolExecutor(max_workers=_WRITERS) as pool:
        list(pool.map(update_priority, priorities))

    fetched = client.get_task_by_id(task.id)
    # Last-writer-wins: the final value is exactly one of the submitted ones,
    # never a torn/garbage value, and unrelated fields are untouched.
    assert fetched.task.priority in priorities
    assert fetched.task.status == task.status


def test_concurrent_creates_all_persist(
    client: TaskdogApiClient, live_server: str
) -> None:
    def create(index: int) -> int:
        api = TaskdogApiClient(base_url=live_server)
        try:
            return api.create_task(name=f"concurrent-{index}").id
        finally:
            api.close()

    with ThreadPoolExecutor(max_workers=_WRITERS) as pool:
        ids = list(pool.map(create, range(_WRITERS)))

    # No lost writes and no id collisions under concurrent inserts. Checked as a
    # subset of the listing so the assertion verifies "every one of my creates
    # persisted" without assuming the DB is globally empty.
    assert len(set(ids)) == _WRITERS
    persisted = {task.id for task in client.list_tasks().tasks}
    assert set(ids) <= persisted


def test_concurrent_disjoint_updates_merge_without_lost_updates(
    client: TaskdogApiClient, live_server: str
) -> None:
    """Concurrent disjoint operations (priority, tags, start) all succeed and merge."""
    task = client.create_task(name="disjoint-target", priority=1)

    def update_priority(priority: int) -> None:
        api = TaskdogApiClient(base_url=live_server)
        try:
            api.update_task(task.id, priority=priority)
        finally:
            api.close()

    def set_tags() -> None:
        api = TaskdogApiClient(base_url=live_server)
        try:
            api.set_task_tags(task.id, ["alpha", "beta"])
        finally:
            api.close()

    def start() -> None:
        api = TaskdogApiClient(base_url=live_server)
        try:
            api.start_task(task.id)
        finally:
            api.close()

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(update_priority, 50 + i) for i in range(10)]
        futures.append(pool.submit(set_tags))
        futures.append(pool.submit(start))
        for fut in futures:
            fut.result()

    fetched = client.get_task_by_id(task.id).task
    assert fetched.status == TaskStatus.IN_PROGRESS
    assert fetched.tags == ["alpha", "beta"]
    assert fetched.priority in range(50, 60)


def test_optimistic_locking_rejects_stale_expected_version_over_http(
    client: TaskdogApiClient, live_server: str
) -> None:
    """Explicit expected_version rejects stale cross-request writes with ConflictError."""
    created = client.create_task(name="baseline", priority=1)
    assert created.version == 1

    # Client A reads the task at version 1
    snapshot = client.get_task_by_id(created.id).task
    assert snapshot.version == 1

    # Client B updates the task via a separate HTTP client (bumps version to 2)
    other = TaskdogApiClient(base_url=live_server)
    try:
        updated = other.update_task(created.id, priority=99)
        assert updated.task.version == 2
    finally:
        other.close()

    # Client A attempts to save with stale expected_version=1 -> rejected with 409
    with pytest.raises(ConflictError):
        client.update_task(
            created.id,
            name="stale-overwrite",
            expected_version=snapshot.version,
        )

    # Client B's change remains intact at version 2
    final = client.get_task_by_id(created.id).task
    assert final.name == "baseline"
    assert final.priority == 99
    assert final.version == 2
