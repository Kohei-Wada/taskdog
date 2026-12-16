"""WebSocket message handler for TUI.

This module provides WebSocket message handling logic separated from
the main app class for better separation of concerns.
"""

from collections.abc import Callable
from typing import Any

from taskdog.tui.services.event_handler_registry import (
    EventHandlerRegistry,
    NotifyFn,
)


class WebSocketHandler:
    """Handles incoming WebSocket messages for the TUI.

    This class receives WebSocket messages and delegates processing
    to the EventHandlerRegistry for dispatch.
    """

    def __init__(
        self,
        *,
        notify: NotifyFn,
        reload_tasks: Callable[[], None],
    ) -> None:
        """Initialize the WebSocket handler.

        Args:
            notify: Show a notification to the user.
            reload_tasks: Trigger the app's debounced task-list reload.
        """
        self.registry = EventHandlerRegistry(
            notify=notify,
            reload_tasks=reload_tasks,
        )

    def handle_message(self, message: dict[str, Any]) -> None:
        """Handle incoming WebSocket messages.

        Args:
            message: WebSocket message dictionary with type and data fields
        """
        self.registry.dispatch(message)
