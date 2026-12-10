"""Tests for EventHandlerRegistry."""

from unittest.mock import MagicMock

import pytest


class TestEventHandlerRegistry:
    """Test cases for EventHandlerRegistry."""

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        """Set up test fixtures."""
        self.notify = MagicMock()
        self.reload_tasks = MagicMock()
        # Import here to avoid circular import issues
        from taskdog.tui.services.event_handler_registry import EventHandlerRegistry

        self.registry = EventHandlerRegistry(
            notify=self.notify,
            reload_tasks=self.reload_tasks,
        )

    def test_handlers_registered(self) -> None:
        """Test that all expected handlers are registered."""
        expected_handlers = [
            "task_created",
            "task_updated",
            "task_deleted",
            "task_status_changed",
            "schedule_optimized",
            "bulk_operation_completed",
        ]
        for event_type in expected_handlers:
            assert event_type in self.registry._handlers

    def test_dispatch_task_created_reloads_tasks(self) -> None:
        """Test that task_created event triggers task reload."""
        message = {
            "type": "task_created",
            "task_id": 1,
            "task_name": "New Task",
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()

    def test_dispatch_task_updated_shows_fields(self) -> None:
        """Test that task_updated event shows updated fields."""
        message = {
            "type": "task_updated",
            "task_id": 1,
            "task_name": "Updated Task",
            "updated_fields": ["priority", "deadline"],
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()

    def test_dispatch_task_deleted_shows_warning(self) -> None:
        """Test that task_deleted event shows warning notification."""
        message = {
            "type": "task_deleted",
            "task_id": 1,
            "task_name": "Deleted Task",
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()
        # Verify warning severity
        call_args = self.notify.call_args
        assert call_args.kwargs.get("severity") == "warning"

    def test_dispatch_task_status_changed_shows_transition(self) -> None:
        """Test that task_status_changed event shows status transition."""
        message = {
            "type": "task_status_changed",
            "task_id": 1,
            "task_name": "Task",
            "old_status": "PENDING",
            "new_status": "IN_PROGRESS",
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()

    def test_dispatch_schedule_optimized(self) -> None:
        """Test that schedule_optimized event shows optimization result."""
        message = {
            "type": "schedule_optimized",
            "scheduled_count": 5,
            "failed_count": 1,
            "algorithm": "greedy",
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()

    def test_dispatch_unknown_event_type_ignored(self) -> None:
        """Test that unknown event types are silently ignored."""
        message = {"type": "unknown_event_type"}
        # Should not raise
        self.registry.dispatch(message)
        self.notify.assert_not_called()

    def test_dispatch_without_type_ignored(self) -> None:
        """Test that messages without type are silently ignored."""
        message = {"data": "something"}
        # Should not raise
        self.registry.dispatch(message)
        self.notify.assert_not_called()

    def test_source_user_name_is_display_source(self) -> None:
        """Test that source_user_name is shown as the event source."""
        message = {"source_user_name": "John Doe"}
        result = self.registry._get_display_source(message)
        assert result == "John Doe"

    @pytest.mark.parametrize("user_name", [None, ""], ids=["none", "empty"])
    def test_source_client_id_is_never_display_source(self, user_name) -> None:
        """Test that a source_client_id field is ignored (the server never sends one)."""
        message = {
            "source_user_name": user_name,
            "source_client_id": "other-client-id",
        }
        result = self.registry._get_display_source(message)
        assert result is None

    def test_build_task_message_with_all_params(self) -> None:
        """Test _build_task_message with all parameters."""
        msg = self.registry._build_task_message(
            action="updated",
            task_name="Test Task",
            task_id=42,
            details="priority, deadline",
            source_client_id="other-client",
        )
        assert "updated" in msg.lower()
        assert "Test Task" in msg
        # Should contain task info
        assert isinstance(msg, str)

    def test_build_task_message_minimal_params(self) -> None:
        """Test _build_task_message with minimal parameters."""
        msg = self.registry._build_task_message(
            action="added",
            task_name="Simple Task",
        )
        assert "added" in msg.lower()
        assert "Simple Task" in msg

    def test_dispatch_type_must_be_string(self) -> None:
        """Test that dispatch ignores non-string type values."""
        message = {"type": 123}  # Integer type
        self.registry.dispatch(message)
        self.notify.assert_not_called()

    def test_schedule_optimized_uses_defaults(self) -> None:
        """Test schedule_optimized with missing fields uses defaults."""
        message = {"type": "schedule_optimized"}
        self.registry.dispatch(message)
        self.notify.assert_called_once()
        # Should not raise and should show notification

    def test_task_updated_without_fields(self) -> None:
        """Test task_updated event with no updated_fields."""
        message = {
            "type": "task_updated",
            "task_id": 1,
            "task_name": "Updated Task",
        }
        self.registry.dispatch(message)
        self.notify.assert_called_once()

    def test_task_status_changed_without_statuses(self) -> None:
        """Test task_status_changed with missing status fields."""
        message = {
            "type": "task_status_changed",
            "task_id": 1,
            "task_name": "Task",
        }
        self.registry.dispatch(message)
        self.notify.assert_called_once()

    def test_dispatch_bulk_operation_completed_all_success(self) -> None:
        """Test bulk_operation_completed with all tasks succeeding."""
        message = {
            "type": "bulk_operation_completed",
            "operation": "start",
            "success_count": 3,
            "failure_count": 0,
            "task_ids": [1, 2, 3],
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()
        call_args = self.notify.call_args
        assert "3/3" in call_args[0][0]
        assert call_args.kwargs.get("severity") == "information"

    def test_dispatch_bulk_operation_completed_with_failures(self) -> None:
        """Test bulk_operation_completed with some failures shows warning."""
        message = {
            "type": "bulk_operation_completed",
            "operation": "archive",
            "success_count": 2,
            "failure_count": 1,
            "task_ids": [1, 2, 3],
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once()
        self.notify.assert_called_once()
        call_args = self.notify.call_args
        assert "2/3" in call_args[0][0]
        assert call_args.kwargs.get("severity") == "warning"

    def test_dispatch_bulk_operation_completed_defaults(self) -> None:
        """Test bulk_operation_completed with missing fields uses defaults."""
        message = {"type": "bulk_operation_completed"}
        self.registry.dispatch(message)
        self.notify.assert_called_once()
        call_args = self.notify.call_args
        assert "0/0" in call_args[0][0]
        assert "unknown" in call_args[0][0]

    def test_reload_routes_through_request_reload_funnel(self) -> None:
        """Reloads are delegated to the app's single debounced reload funnel."""
        message = {
            "type": "task_created",
            "task_id": 1,
            "task_name": "Task",
        }
        self.registry.dispatch(message)
        self.reload_tasks.assert_called_once_with()


class TestWebSocketHandler:
    """Test cases for WebSocketHandler delegation."""

    @pytest.fixture(autouse=True)
    def setup(self) -> None:
        """Set up test fixtures."""
        self.notify = MagicMock()
        self.reload_tasks = MagicMock()

    def test_handle_message_delegates_to_registry(self) -> None:
        """Test that WebSocketHandler delegates to EventHandlerRegistry."""
        from taskdog.tui.services.websocket_handler import WebSocketHandler

        handler = WebSocketHandler(
            notify=self.notify,
            reload_tasks=self.reload_tasks,
        )
        message = {"type": "task_created", "task_id": 1, "task_name": "Task"}

        handler.handle_message(message)

        self.reload_tasks.assert_called_once_with()
