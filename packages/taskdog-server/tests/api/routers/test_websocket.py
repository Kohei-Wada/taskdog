"""Tests for WebSocket router endpoint."""

import uuid
from unittest.mock import AsyncMock

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from taskdog_server.config.server_config_manager import (
    AuthConfig,
    ServerConfig,
)

# Re-use the test API key from conftest
TEST_API_KEY = "test-api-key-12345"
TEST_CLIENT_NAME = "test-client"


class TestWebSocketAuthentication:
    """Test WebSocket authentication via query parameter token."""

    def test_connect_with_valid_api_key(self, session_client):
        """Valid token should allow connection and receive welcome message."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            data = ws.receive_json()
            assert data["type"] == "connected"
            assert data["user_name"] == TEST_CLIENT_NAME

    def test_connect_with_invalid_api_key(self, session_client):
        """Invalid token should close connection with code 1008."""
        with (
            pytest.raises(WebSocketDisconnect),
            session_client.websocket_connect("/ws?token=invalid-key") as ws,
        ):
            ws.receive_json()

    def test_connect_without_api_key(self, session_client):
        """Missing token should close connection with code 1008."""
        with (
            pytest.raises(WebSocketDisconnect),
            session_client.websocket_connect("/ws") as ws,
        ):
            ws.receive_json()

    def test_connect_with_auth_disabled(self, app):
        """When auth is disabled, connection should succeed without token."""
        # Override server_config with auth disabled
        original_config = app.state.server_config
        app.state.server_config = ServerConfig(
            auth=AuthConfig(enabled=False, api_keys=())
        )
        try:
            no_auth_client = TestClient(app)
            with no_auth_client.websocket_connect("/ws") as ws:
                data = ws.receive_json()
                assert data["type"] == "connected"
                assert data["user_name"] == "anonymous"
        finally:
            app.state.server_config = original_config


class TestWebSocketWelcomeMessage:
    """Test the welcome message sent upon connection."""

    def test_welcome_message_contains_client_id(self, session_client):
        """Welcome message should include a valid UUID client_id."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            data = ws.receive_json()
            assert "client_id" in data
            # Validate it's a proper UUID
            uuid.UUID(data["client_id"])

    def test_welcome_message_contains_user_name(self, session_client):
        """Welcome message should include the authenticated user name."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            data = ws.receive_json()
            assert data["user_name"] == TEST_CLIENT_NAME

    def test_welcome_message_contains_connection_count(self, session_client):
        """Welcome message should include the current connection count."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            data = ws.receive_json()
            assert "connections" in data
            assert isinstance(data["connections"], int)
            assert data["connections"] >= 1


class TestWebSocketMessaging:
    """Test message exchange over WebSocket."""

    def test_ping_pong(self, session_client):
        """Sending a ping should receive a pong with the same timestamp."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            # Consume welcome message
            ws.receive_json()

            # Send ping
            ws.send_json({"type": "ping", "timestamp": 1234567890})
            pong = ws.receive_json()
            assert pong["type"] == "pong"
            assert pong["timestamp"] == 1234567890

    @pytest.mark.parametrize("frame", ["not json", "", "[1, 2]", '"ping"', "null"])
    def test_malformed_frame_is_ignored(self, session_client, frame):
        """A bad frame is skipped and the connection stays usable."""
        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            ws.receive_json()

            ws.send_text(frame)
            ws.send_json({"type": "ping", "timestamp": 1})

            assert ws.receive_json() == {"type": "pong", "timestamp": 1}

    def test_handler_error_closes_with_1011(self, app, session_client, monkeypatch):
        """An unexpected error sends a close frame instead of going silent."""
        manager = app.state.connection_manager
        count_before = manager.get_connection_count()

        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            ws.receive_json()
            monkeypatch.setattr(
                manager, "send_personal_message", AsyncMock(side_effect=RuntimeError)
            )

            ws.send_json({"type": "ping"})
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()

        assert exc_info.value.code == 1011
        assert manager.get_connection_count() == count_before


class TestWebSocketDisconnect:
    """Test WebSocket disconnection behavior."""

    def test_disconnect_removes_from_manager(self, app, session_client):
        """After disconnect, the client should be removed from ConnectionManager."""
        manager = app.state.connection_manager
        count_before = manager.get_connection_count()

        with session_client.websocket_connect(f"/ws?token={TEST_API_KEY}") as ws:
            ws.receive_json()
            # Connection is active
            assert manager.get_connection_count() == count_before + 1

        # After context manager exits (disconnect), count should return to previous
        assert manager.get_connection_count() == count_before


class TestWebSocketHeaderAuthentication:
    """Test WebSocket authentication via the X-Api-Key header."""

    def test_connect_with_valid_header(self, session_client):
        with session_client.websocket_connect(
            "/ws", headers={"X-Api-Key": TEST_API_KEY}
        ) as ws:
            data = ws.receive_json()
            assert data["type"] == "connected"
            assert data["user_name"] == TEST_CLIENT_NAME

    def test_connect_with_invalid_header(self, session_client):
        with (
            pytest.raises(WebSocketDisconnect),
            session_client.websocket_connect(
                "/ws", headers={"X-Api-Key": "invalid-key"}
            ) as ws,
        ):
            ws.receive_json()

    def test_header_takes_precedence_over_query_token(self, session_client):
        with (
            pytest.raises(WebSocketDisconnect),
            session_client.websocket_connect(
                f"/ws?token={TEST_API_KEY}", headers={"X-Api-Key": "invalid-key"}
            ) as ws,
        ):
            ws.receive_json()
