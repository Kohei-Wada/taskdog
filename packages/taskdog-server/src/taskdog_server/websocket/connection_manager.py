"""WebSocket connection manager for real-time task updates.

This module manages active WebSocket connections and broadcasts
task change events to all connected clients.
"""

import asyncio
import contextlib
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 5.0


class ConnectionManager:
    """Manages WebSocket connections and broadcasts events to clients."""

    def __init__(self, send_timeout: float = SEND_TIMEOUT_SECONDS) -> None:
        """Initialize the connection manager.

        Args:
            send_timeout: Seconds a broadcast waits for one client before dropping it
        """
        self._send_timeout = send_timeout
        self.active_connections: dict[str, WebSocket] = {}  # client_id -> WebSocket
        self.client_user_names: dict[str, str] = {}  # client_id -> user_name

    async def connect(
        self, client_id: str, websocket: WebSocket, user_name: str | None = None
    ) -> None:
        """Accept a new WebSocket connection.

        Args:
            client_id: Unique client identifier
            websocket: The WebSocket connection to accept
            user_name: Optional user name from X-User-Name header
        """
        await websocket.accept()
        self.active_connections[client_id] = websocket
        if user_name:
            self.client_user_names[client_id] = user_name
        logger.info(
            f"WebSocket client connected: {client_id} (user: {user_name or 'anonymous'}, total: {len(self.active_connections)})"
        )

    def disconnect(self, client_id: str) -> None:
        """Remove a WebSocket connection.

        Args:
            client_id: Client identifier to disconnect
        """
        if client_id in self.active_connections:
            del self.active_connections[client_id]
            if client_id in self.client_user_names:
                del self.client_user_names[client_id]
            logger.info(
                f"WebSocket client disconnected: {client_id} (remaining: {
                    len(self.active_connections)
                })"
            )

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcast a message to all connected clients.

        Args:
            message: The message dictionary to broadcast
        """
        # Snapshot the connections: sends yield control, so a concurrent
        # disconnect must not mutate the dict we are iterating.
        await asyncio.gather(
            *(
                self._send_or_drop(client_id, connection, message)
                for client_id, connection in list(self.active_connections.items())
            )
        )

    async def _send_or_drop(
        self, client_id: str, connection: WebSocket, message: dict[str, Any]
    ) -> None:
        """Send a message, dropping and closing the client if that fails or stalls."""
        try:
            await asyncio.wait_for(connection.send_json(message), self._send_timeout)
        except Exception as e:
            if client_id not in self.active_connections:
                return  # already dropped by a concurrent broadcast
            logger.warning(
                f"Failed to send message to client {client_id}: {e!r}. Disconnecting."
            )
            self.disconnect(client_id)
            # A stalled peer can block the close frame as well.
            with contextlib.suppress(Exception):
                await asyncio.wait_for(connection.close(code=1011), self._send_timeout)

    async def send_personal_message(
        self, message: dict[str, Any], client_id: str
    ) -> None:
        """Send a message to a specific client.

        Args:
            message: The message dictionary to send
            client_id: The target client identifier
        """
        connection = self.active_connections.get(client_id)
        if connection is None:
            return

        try:
            await connection.send_json(message)
        except Exception as e:
            # Connection is broken, remove it
            logger.warning(
                f"Failed to send personal message to client {client_id}: {e}. Disconnecting."
            )
            self.disconnect(client_id)

    def get_connection_count(self) -> int:
        """Get the number of active connections.

        Returns:
            Number of active WebSocket connections
        """
        return len(self.active_connections)
