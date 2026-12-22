"""Tests for tasks router (CRUD endpoints)."""

from datetime import date, datetime, timedelta

import pytest

from taskdog_core.domain.entities.audit_log import AuditQuery
from taskdog_core.domain.entities.task import TaskStatus


class TestTasksRouter:
    """Test cases for tasks router endpoints."""

    def test_create_task_success(self, client):
        """Test creating a new task successfully."""
        # Arrange
        request_data = {
            "name": "Test Task",
            "priority": 2,
            "tags": ["test", "api"],
        }

        # Act
        response = client.post("/api/v1/tasks", json=request_data)

        # Assert
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Task"
        assert data["priority"] == 2
        assert data["status"] == "PENDING"
        assert set(data["tags"]) == {"test", "api"}
        assert data["id"] is not None

    def test_create_task_with_minimal_data(self, client):
        """Test creating task with only required fields."""
        # Arrange
        request_data = {"name": "Minimal Task"}

        # Act
        response = client.post("/api/v1/tasks", json=request_data)

        # Assert
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Minimal Task"
        assert data["priority"] is None  # No default priority

    def test_create_task_validation_error_empty_name(self, client):
        """Test creating task with empty name returns 400 or 422."""
        # Arrange
        request_data = {"name": ""}

        # Act
        response = client.post("/api/v1/tasks", json=request_data)

        # Assert
        assert response.status_code in [
            400,
            422,
        ]  # 422 from Pydantic, 400 from business logic
        assert "detail" in response.json()

    def test_create_task_validation_error_invalid_priority(self, client):
        """Test creating task with invalid priority returns 400 or 422."""
        # Arrange
        request_data = {"name": "Test Task", "priority": 0}

        # Act
        response = client.post("/api/v1/tasks", json=request_data)

        # Assert
        assert response.status_code in [400, 422]

    def test_list_tasks_empty(self, client):
        """Test listing tasks when none exist."""
        # Act
        response = client.get("/api/v1/tasks")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["tasks"] == []
        assert data["total_count"] == 0
        assert data["filtered_count"] == 0

    def test_list_tasks_returns_all_non_archived(self, client, task_factory):
        """Test listing tasks returns all non-archived tasks."""
        # Arrange
        task_factory.create(name="Task 1", priority=1, status=TaskStatus.PENDING)
        task_factory.create(name="Task 2", priority=2, status=TaskStatus.IN_PROGRESS)
        task_factory.create(
            name="Archived Task",
            priority=3,
            status=TaskStatus.PENDING,
            is_archived=True,
        )

        # Act
        response = client.get("/api/v1/tasks")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 2
        assert data["total_count"] == 3
        assert data["filtered_count"] == 2

    def test_list_tasks_with_all_flag_includes_archived(self, client, task_factory):
        """Test listing tasks with all=true includes archived tasks."""
        # Arrange
        task_factory.create(name="Task 1", priority=1, status=TaskStatus.PENDING)
        task_factory.create(
            name="Archived Task",
            priority=2,
            status=TaskStatus.PENDING,
            is_archived=True,
        )

        # Act
        response = client.get("/api/v1/tasks?all=true")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 2

    def test_list_tasks_filter_by_status(self, client, task_factory):
        """Test filtering tasks by status."""
        # Arrange
        task_factory.create(name="Pending Task", priority=1, status=TaskStatus.PENDING)
        task_factory.create(
            name="Active Task", priority=2, status=TaskStatus.IN_PROGRESS
        )

        # Act
        response = client.get("/api/v1/tasks?status=PENDING")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 1
        assert data["tasks"][0]["name"] == "Pending Task"

    def test_list_tasks_filter_by_tags(self, client, task_factory):
        """Test filtering tasks by tags."""
        # Arrange
        task_factory.create(
            name="Task 1", priority=1, status=TaskStatus.PENDING, tags=["urgent", "bug"]
        )
        task_factory.create(
            name="Task 2", priority=2, status=TaskStatus.PENDING, tags=["feature"]
        )

        # Act
        response = client.get("/api/v1/tasks?tags=urgent")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 1
        assert data["tasks"][0]["name"] == "Task 1"

    def test_list_tasks_sort_by_priority(self, client, task_factory):
        """Test sorting tasks by priority."""
        # Arrange
        task_factory.create(name="Low Priority", priority=3, status=TaskStatus.PENDING)
        task_factory.create(name="High Priority", priority=1, status=TaskStatus.PENDING)

        # Act
        response = client.get("/api/v1/tasks?sort=priority")

        # Assert
        assert response.status_code == 200
        data = response.json()
        # Default sort is ascending (low to high priority numbers)
        assert len(data["tasks"]) == 2
        assert data["tasks"][0]["priority"] == 3
        assert data["tasks"][1]["priority"] == 1

    def test_get_tasks_by_ids_returns_requested_in_order(self, client, task_factory):
        """Test batch retrieval returns requested tasks in input id order."""
        # Arrange
        t1 = task_factory.create(name="Task 1", priority=1, status=TaskStatus.PENDING)
        t2 = task_factory.create(name="Task 2", priority=2, status=TaskStatus.PENDING)
        t3 = task_factory.create(name="Task 3", priority=3, status=TaskStatus.PENDING)

        # Act
        response = client.get(
            f"/api/v1/tasks/by-ids?ids={t3.id}&ids={t1.id}&ids={t2.id}"
        )

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert [t["id"] for t in data["tasks"]] == [t3.id, t1.id, t2.id]
        assert data["filtered_count"] == 3

    def test_get_tasks_by_ids_skips_missing(self, client, task_factory):
        """Test batch retrieval omits ids that do not exist."""
        # Arrange
        t1 = task_factory.create(name="Task 1", priority=1, status=TaskStatus.PENDING)

        # Act
        response = client.get(f"/api/v1/tasks/by-ids?ids={t1.id}&ids=99999")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert [t["id"] for t in data["tasks"]] == [t1.id]

    def test_get_task_success(self, client, task_factory):
        """Test getting a task by ID."""
        # Arrange
        task = task_factory.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        # Act
        response = client.get(f"/api/v1/tasks/{task.id}")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == task.id
        assert data["name"] == "Test Task"

    @pytest.mark.parametrize(
        "operation,method,endpoint,payload",
        [
            ("get_task", "GET", "/api/v1/tasks/999", None),
            ("update_task", "PATCH", "/api/v1/tasks/999", {"name": "New Name"}),
            ("archive_task", "POST", "/api/v1/tasks/999/archive", None),
            ("delete_task", "DELETE", "/api/v1/tasks/999", None),
        ],
    )
    def test_operation_not_found_returns_404(
        self, client, operation, method, endpoint, payload
    ):
        """Test operations on non-existent task return 404."""
        if method == "GET":
            response = client.get(endpoint)
        elif method == "POST":
            response = client.post(endpoint)
        elif method == "PATCH":
            response = client.patch(endpoint, json=payload)
        elif method == "DELETE":
            response = client.delete(endpoint)

        assert response.status_code == 404
        if method != "DELETE":  # DELETE returns 204 with no content
            assert "detail" in response.json()

    @pytest.mark.parametrize(
        "field", ["deadline", "planned_start", "planned_end", "estimated_duration"]
    )
    def test_update_task_explicit_null_clears_field(self, client, task_factory, field):
        """Test an explicit null clears a clearable field."""
        task = task_factory.create(
            name="Scheduled",
            priority=1,
            deadline=datetime(2030, 1, 10, 18, 0),
            planned_start=datetime(2030, 1, 7, 9, 0),
            planned_end=datetime(2030, 1, 8, 18, 0),
            estimated_duration=4.0,
        )

        response = client.patch(f"/api/v1/tasks/{task.id}", json={field: None})

        assert response.status_code == 200
        data = response.json()
        assert data[field] is None
        assert field in data["updated_fields"]

    def test_update_task_absent_field_is_unchanged(self, client, task_factory):
        """Test a field missing from the body keeps its value."""
        task = task_factory.create(
            name="Due",
            priority=1,
            deadline=datetime(2030, 1, 10, 18, 0),
            estimated_duration=2.0,
        )

        response = client.patch(f"/api/v1/tasks/{task.id}", json={"name": "Renamed"})

        assert response.status_code == 200
        data = response.json()
        assert data["deadline"] is not None
        assert data["estimated_duration"] == 2.0
        assert data["updated_fields"] == ["name"]

    @pytest.mark.parametrize(
        "field", ["name", "priority", "status", "is_fixed", "tags"]
    )
    def test_update_task_explicit_null_on_non_nullable_field_is_422(
        self, client, task_factory, field
    ):
        """Test an explicit null on a field that cannot be cleared is rejected."""
        task = task_factory.create(name="Task", priority=1)

        response = client.patch(f"/api/v1/tasks/{task.id}", json={field: None})

        assert response.status_code == 422

    def test_update_task_success(self, client, task_factory):
        """Test updating task fields."""
        # Arrange
        task = task_factory.create(
            name="Original Name", priority=1, status=TaskStatus.PENDING
        )

        # Act
        response = client.patch(
            f"/api/v1/tasks/{task.id}", json={"name": "Updated Name", "priority": 5}
        )

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Name"
        assert data["priority"] == 5
        assert "updated_fields" in data
        assert "name" in data["updated_fields"]
        assert "priority" in data["updated_fields"]

    def test_update_task_validation_error(self, client, task_factory):
        """Test updating task with invalid data returns 400 or 422."""
        # Arrange
        task = task_factory.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        # Act - Try to set invalid priority
        response = client.patch(f"/api/v1/tasks/{task.id}", json={"priority": 0})

        # Assert
        assert response.status_code in [400, 422]

    def test_archive_task_success(self, client, task_factory):
        """Test archiving a task."""
        # Arrange
        task = task_factory.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        # Act
        response = client.post(f"/api/v1/tasks/{task.id}/archive")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is True

    def test_restore_task_success(self, client, task_factory):
        """Test restoring an archived task."""
        # Arrange
        task = task_factory.create(
            name="Archived Task",
            priority=1,
            status=TaskStatus.PENDING,
            is_archived=True,
        )

        # Act
        response = client.post(f"/api/v1/tasks/{task.id}/restore")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is False

    def test_restore_task_not_archived_returns_error(self, client, task_factory):
        """Test restoring non-archived task returns 400."""
        # Arrange
        task = task_factory.create(
            name="Active Task", priority=1, status=TaskStatus.PENDING, is_archived=False
        )

        # Act
        response = client.post(f"/api/v1/tasks/{task.id}/restore")

        # Assert
        assert response.status_code == 400

    def test_delete_task_success(self, client, repository, task_factory):
        """Test permanently deleting a task."""
        # Arrange
        task = task_factory.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        # Act
        response = client.delete(f"/api/v1/tasks/{task.id}")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == task.id
        assert data["name"] == "Test Task"

        # Verify task is deleted
        deleted_task = repository.get_by_id(task.id)
        assert deleted_task is None

    def test_list_tasks_with_date_range_filter(self, client, task_factory):
        """Test filtering tasks by date range."""
        # Arrange
        task_factory.create(
            name="Early Task",
            priority=1,
            status=TaskStatus.PENDING,
            planned_start=date(2025, 1, 1),
            planned_end=date(2025, 1, 5),
        )
        task_factory.create(
            name="Late Task",
            priority=2,
            status=TaskStatus.PENDING,
            planned_start=date(2025, 2, 1),
            planned_end=date(2025, 2, 5),
        )

        # Act - Filter for January
        response = client.get("/api/v1/tasks?start_date=2025-01-01&end_date=2025-01-31")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 1
        assert data["tasks"][0]["name"] == "Early Task"

    def test_list_tasks_rejects_unknown_sort_key(self, client):
        """Test an unknown sort key is a 422 listing the valid keys, not a 500."""
        response = client.get("/api/v1/tasks?sort=bogus")

        assert response.status_code == 422
        assert "priority" in response.text

    def test_list_tasks_with_reverse_sort(self, client, task_factory):
        """Test reverse sorting."""
        # Arrange
        task_factory.create(name="Task A", priority=1, status=TaskStatus.PENDING)
        task_factory.create(name="Task B", priority=2, status=TaskStatus.PENDING)

        # Act
        response = client.get("/api/v1/tasks?sort=priority&reverse=true")

        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["tasks"]) == 2
        # Verify reverse order by checking priorities
        assert data["tasks"][0]["priority"] == 1
        assert data["tasks"][1]["priority"] == 2

    def test_update_task_datetime_serialized_in_audit_log(
        self, client, task_factory, audit_log_repository
    ):
        """Test that datetime values are properly serialized in audit logs.

        Regression test for: Object of type datetime is not JSON serializable.
        When updating tasks with datetime fields (planned_start, planned_end),
        the audit log should receive ISO-formatted strings, not datetime objects.
        """
        # Arrange - create a task and start it (to allow past dates)
        task = task_factory.create(
            name="DateTime Test Task",
            priority=1,
            status=TaskStatus.IN_PROGRESS,
            actual_start=datetime.now(),
        )

        # Use a future date to avoid validation errors
        future_date = datetime.now() + timedelta(days=7)
        planned_start = future_date.replace(hour=9, minute=0, second=0, microsecond=0)
        planned_end = future_date.replace(hour=18, minute=0, second=0, microsecond=0)

        # Act - update task with datetime fields
        response = client.patch(
            f"/api/v1/tasks/{task.id}",
            json={
                "planned_start": planned_start.isoformat(),
                "planned_end": planned_end.isoformat(),
            },
        )

        # Assert - request should succeed (no JSON serialization error)
        assert response.status_code == 200

        # Verify audit log contains properly serialized datetime values
        query = AuditQuery(operation="update_task", limit=10, offset=0)
        logs = audit_log_repository.get_logs(query)
        assert len(logs) >= 1

        # Check that new_values contains ISO-formatted strings, not datetime objects
        update_log = logs[0]
        if update_log.new_values:
            for key, value in update_log.new_values.items():
                if "planned" in key:
                    # Should be a string (ISO format), not a datetime object
                    assert isinstance(value, str), (
                        f"{key} should be serialized as string"
                    )
                    # Should be valid ISO format
                    datetime.fromisoformat(value)

    def test_update_task_daily_allocations_date_keys_serialized_in_audit_log(
        self, client, task_factory, audit_log_repository
    ):
        """Test that daily_allocations with date keys are serialized in audit logs.

        Regression test for #675: daily_allocations dict has date objects as keys,
        which causes json.dumps() to fail with TypeError in the audit log repository.
        The router must convert date keys to ISO strings before logging.
        """
        # Arrange - create a task with daily_allocations (simulating optimizer output)
        today = date.today()
        tomorrow = today + timedelta(days=1)
        task = task_factory.create(
            name="Allocation Test Task",
            priority=1,
            planned_start=datetime.combine(today, datetime.min.time()),
            planned_end=datetime.combine(tomorrow, datetime.min.time()),
            estimated_duration=8.0,
            daily_allocations={today: 4.0, tomorrow: 4.0},
        )

        # Act - update the task's name to trigger audit log with daily_allocations in old values
        response = client.patch(
            f"/api/v1/tasks/{task.id}",
            json={"name": "Updated Allocation Task"},
        )

        # Assert - request should succeed (no JSON serialization error)
        assert response.status_code == 200

        # Verify audit log was written successfully
        query = AuditQuery(operation="update_task", limit=10, offset=0)
        logs = audit_log_repository.get_logs(query)
        assert len(logs) >= 1

    def test_update_task_optimistic_locking_returns_409_on_stale_version(
        self, client, task_factory
    ):
        """Test PATCH with stale expected_version returns 409 Conflict."""
        task = task_factory.create(name="Contended", priority=1)
        assert task.version == 1

        # First update succeeds and bumps version to 2
        first = client.patch(
            f"/api/v1/tasks/{task.id}",
            json={"priority": 5, "expected_version": 1},
        )
        assert first.status_code == 200
        assert first.json()["version"] == 2

        # Second update with stale version 1 fails with 409 Conflict
        stale = client.patch(
            f"/api/v1/tasks/{task.id}",
            json={"priority": 10, "expected_version": 1},
        )
        assert stale.status_code == 409
        assert "detail" in stale.json()

        # Priority remains 5 at version 2
        fetched = client.get(f"/api/v1/tasks/{task.id}")
        assert fetched.status_code == 200
        assert fetched.json()["priority"] == 5
        assert fetched.json()["version"] == 2


class TestTagFilterLimit:
    """Test the tags query parameter is bounded."""

    @pytest.mark.parametrize(
        "path", ["/api/v1/tasks", "/api/v1/tasks/executable", "/api/v1/gantt"]
    )
    def test_tags_at_max_is_accepted(self, client, path):
        params = [("tags", f"t{i}") for i in range(100)]

        response = client.get(path, params=params)

        assert response.status_code == 200

    @pytest.mark.parametrize(
        "path", ["/api/v1/tasks", "/api/v1/tasks/executable", "/api/v1/gantt"]
    )
    def test_tags_over_max_is_rejected(self, client, path):
        params = [("tags", f"t{i}") for i in range(101)]

        response = client.get(path, params=params)

        assert response.status_code == 422
