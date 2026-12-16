"""Offset-aware datetimes are converted to the server's local time."""

import time
from datetime import datetime

import pytest

from taskdog_server.api.utils import parse_iso_datetime

AWARE = "2027-03-10T09:00:00Z"
LOCAL = "2027-03-10T04:00:00"


@pytest.fixture(autouse=True)
def toronto_timezone(monkeypatch):
    with monkeypatch.context() as m:
        m.setenv("TZ", "America/Toronto")
        time.tzset()
        yield
    time.tzset()


@pytest.fixture
def task_id(client):
    response = client.post(
        "/api/v1/tasks", json={"name": "Task", "priority": 1, "estimated_duration": 1}
    )
    return response.json()["id"]


@pytest.mark.parametrize("field", ["deadline", "planned_start", "planned_end"])
class TestTaskDatetimes:
    def test_create(self, client, field):
        response = client.post(
            "/api/v1/tasks", json={"name": "Task", "priority": 1, field: AWARE}
        )

        assert response.status_code == 201
        assert response.json()[field] == LOCAL

    def test_update(self, client, task_id, field):
        response = client.patch(f"/api/v1/tasks/{task_id}", json={field: AWARE})

        assert response.status_code == 200
        assert client.get(f"/api/v1/tasks/{task_id}").json()[field] == LOCAL

    def test_clear_after_offset_value(self, client, task_id, field):
        client.patch(f"/api/v1/tasks/{task_id}", json={field: AWARE})

        response = client.patch(f"/api/v1/tasks/{task_id}", json={field: None})

        assert response.status_code == 200
        assert client.get(f"/api/v1/tasks/{task_id}").json()[field] is None

    def test_naive_value_is_unchanged(self, client, field):
        response = client.post(
            "/api/v1/tasks", json={"name": "Task", "priority": 1, field: LOCAL}
        )

        assert response.json()[field] == LOCAL


def test_create_with_deadline_in_the_server_offset(client):
    response = client.post(
        "/api/v1/tasks",
        json={"name": "Task", "priority": 1, "deadline": "2027-12-16T23:59:59-05:00"},
    )

    assert response.status_code == 201
    assert response.json()["deadline"] == "2027-12-16T23:59:59"


def test_unrepresentable_local_time_is_a_validation_error(client):
    response = client.post(
        "/api/v1/tasks",
        json={"name": "Task", "priority": 1, "deadline": "0001-01-01T00:00:00Z"},
    )

    assert response.status_code == 422


def test_fix_actual_accepts_mixed_offset_and_naive(client, task_id):
    response = client.post(
        f"/api/v1/tasks/{task_id}/fix-actual",
        json={
            "actual_start": "2026-12-01T14:00:00Z",
            "actual_end": "2026-12-01T11:00:00",
        },
    )

    assert response.status_code == 200
    assert response.json()["actual_start"] == "2026-12-01T09:00:00"
    assert response.json()["actual_end"] == "2026-12-01T11:00:00"
    assert response.json()["actual_duration_hours"] == 2.0


def test_optimize_accepts_offset_start_date(client, task_id):
    client.patch(f"/api/v1/tasks/{task_id}", json={"deadline": "2027-04-10T12:00:00"})

    response = client.post(
        "/api/v1/optimize",
        json={"algorithm": "greedy", "max_hours_per_day": 6, "start_date": AWARE},
    )

    assert response.status_code == 200
    planned_start = client.get(f"/api/v1/tasks/{task_id}").json()["planned_start"]
    assert planned_start.startswith("2027-03-10")


def test_audit_log_filter_converts_offset():
    assert parse_iso_datetime(AWARE) == datetime(2027, 3, 10, 4, 0)
