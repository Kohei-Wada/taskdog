"""Tests for TaskClient."""

from datetime import datetime
from unittest.mock import Mock, patch

import pytest
from taskdog_client import CLEAR
from taskdog_client.task_client import TaskClient


class TestTaskClient:
    """Test cases for TaskClient."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.mock_base = Mock()
        self.client = TaskClient(self.mock_base)

    @patch("taskdog_client.task_client.convert_to_task_operation_output")
    def test_create_task(self, mock_convert):
        """Test create_task makes correct API call."""
        self.mock_base._request_json.return_value = {"id": 1, "name": "Test"}

        mock_output = Mock()
        mock_convert.return_value = mock_output

        result = self.client.create_task(
            name="Test Task",
            priority=50,
            deadline=datetime(2025, 12, 31, 23, 59),
            estimated_duration=5.0,
            is_fixed=True,
            tags=["urgent"],
        )

        # Verify API call
        self.mock_base._request_json.assert_called_once()
        call_args = self.mock_base._request_json.call_args
        assert call_args[0][0] == "post"
        assert call_args[0][1] == "/api/v1/tasks"

        payload = call_args[1]["json"]
        assert payload["name"] == "Test Task"
        assert payload["priority"] == 50
        assert payload["estimated_duration"] == 5.0
        assert payload["is_fixed"] is True
        assert payload["tags"] == ["urgent"]

        # Verify result
        assert result == mock_output
        mock_convert.assert_called_once()

    def test_build_update_payload_all_fields(self):
        """Test _build_update_payload with all fields."""
        payload = self.client._build_update_payload(
            name="Updated",
            priority=75,
            status="IN_PROGRESS",
            planned_start=datetime(2025, 1, 1, 9, 0),
            planned_end=datetime(2025, 1, 5, 17, 0),
            deadline=datetime(2025, 12, 31, 23, 59),
            estimated_duration=10.0,
            is_fixed=True,
            tags=["updated"],
        )

        assert payload["name"] == "Updated"
        assert payload["priority"] == 75
        assert payload["status"] == "IN_PROGRESS"
        assert payload["estimated_duration"] == 10.0
        assert payload["is_fixed"] is True
        assert payload["tags"] == ["updated"]

    def test_build_update_payload_partial_fields(self):
        """Test _build_update_payload with only some fields."""
        payload = self.client._build_update_payload(
            name="Updated",
            priority=None,
            status=None,
            planned_start=None,
            planned_end=None,
            deadline=None,
            estimated_duration=None,
            is_fixed=None,
            tags=None,
        )

        assert payload == {"name": "Updated"}
        assert "priority" not in payload
        assert "status" not in payload

    def test_build_update_payload_clear_sends_null(self):
        """Test CLEAR is sent as an explicit null and None is left out."""
        payload = self.client._build_update_payload(
            name=None,
            priority=None,
            status=None,
            planned_start=CLEAR,
            planned_end=CLEAR,
            deadline=CLEAR,
            estimated_duration=CLEAR,
            is_fixed=None,
            tags=None,
        )

        assert payload == {
            "planned_start": None,
            "planned_end": None,
            "deadline": None,
            "estimated_duration": None,
        }

    @patch("taskdog_client.task_client.convert_to_update_task_output")
    def test_update_task(self, mock_convert):
        """Test update_task makes correct API call."""
        self.mock_base._request_json.return_value = {"id": 1}

        mock_output = Mock()
        mock_convert.return_value = mock_output

        result = self.client.update_task(
            task_id=1, name="Updated", priority=75, tags=["new"]
        )

        # Verify API call
        self.mock_base._request_json.assert_called_once()
        call_args = self.mock_base._request_json.call_args
        assert call_args[0][0] == "patch"
        assert call_args[0][1] == "/api/v1/tasks/1"

        payload = call_args[1]["json"]
        assert payload["name"] == "Updated"
        assert payload["priority"] == 75
        assert payload["tags"] == ["new"]

        # Verify result
        assert result == mock_output

    @pytest.mark.parametrize(
        "method_name,expected_operation",
        [
            ("archive_task", "archive"),
            ("restore_task", "restore"),
        ],
        ids=["archive_task", "restore_task"],
    )
    def test_archive_restore_operations(self, method_name, expected_operation):
        """Test archive/restore operations delegate to base client."""
        mock_output = Mock()
        self.mock_base.lifecycle_operation.return_value = mock_output

        method = getattr(self.client, method_name)
        result = method(task_id=1)

        self.mock_base.lifecycle_operation.assert_called_once_with(
            1, expected_operation
        )
        assert result == mock_output

    def test_remove_task(self):
        """Test remove_task makes correct API call and returns TaskOperationOutput."""
        mock_data = {"id": 1, "name": "Task 1", "status": "PENDING", "priority": 50}
        self.mock_base._request_json.return_value = mock_data

        result = self.client.remove_task(task_id=1)

        self.mock_base._request_json.assert_called_once_with(
            "delete", "/api/v1/tasks/1"
        )
        assert result.id == 1
        assert result.name == "Task 1"
