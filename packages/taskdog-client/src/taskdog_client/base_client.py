"""Base HTTP client infrastructure for Taskdog API."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

    from taskdog_core.application.dto.task_operation_output import TaskOperationOutput

import httpx  # type: ignore[import-not-found]

from taskdog_core.domain.exceptions.task_exceptions import (
    AuthenticationError,
    ConflictError,
    ServerConnectionError,
    ServerError,
    TaskNotFoundException,
    TaskValidationError,
)


class BaseApiClient:
    """Base HTTP client with error handling and lifecycle management.

    Provides:
    - HTTP client initialization and lifecycle
    - Context manager support
    - Error mapping to domain exceptions
    - Safe request execution with connection handling
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        timeout: float = 30.0,
        api_key: str | None = None,
    ):
        """Initialize base API client.

        Args:
            base_url: Base URL of the API server
            timeout: Read/write timeout in seconds (connect and pool use 2s)
            api_key: API key for authentication (sent as X-Api-Key header)
        """
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout, connect=2.0, pool=2.0),
            # Retries cover only connect errors/timeouts (a request is never
            # sent twice); an unreachable host fails in ~6s instead of 30s.
            transport=httpx.HTTPTransport(retries=2),
        )
        self.client_id: str | None = None  # Set by WebSocket connection
        self.api_key = api_key

    def auth_headers(self) -> dict[str, str]:
        """Build the client/auth headers used on every request.

        Returns:
            Headers including X-Client-ID and X-Api-Key when set.
        """
        headers: dict[str, str] = {}
        if self.client_id:
            headers["X-Client-ID"] = self.client_id
        if self.api_key:
            headers["X-Api-Key"] = self.api_key
        return headers

    def close(self) -> None:
        """Close the HTTP client."""
        self.client.close()

    def __enter__(self) -> BaseApiClient:
        """Context manager entry."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        self.close()

    def _extract_validation_error_detail(self, response: httpx.Response) -> str:
        """Extract validation error detail from response.

        Handles both simple {"detail": "message"} and FastAPI's Pydantic format:
        {"detail": [{"loc": [...], "msg": "...", "type": "..."}]}

        Args:
            response: HTTP response with validation error

        Returns:
            Human-readable error message
        """
        try:
            data = response.json()
            detail = data.get("detail", "Validation error")

            # Handle FastAPI's Pydantic validation error format (list of errors)
            if isinstance(detail, list) and len(detail) > 0:
                messages = []
                for error in detail:
                    if isinstance(error, dict):
                        msg = error.get("msg", "")
                        loc = error.get("loc", [])
                        # Format: "field: message"
                        field = loc[-1] if loc else "field"
                        messages.append(f"{field}: {msg}")
                    else:
                        messages.append(str(error))
                return "; ".join(messages)

            return str(detail)
        except (KeyError, TypeError, ValueError):
            return "Validation error"

    def _error_detail(self, response: httpx.Response, default: str) -> str:
        """Return the string "detail" of an error body, or default.

        The body may not be JSON (e.g. an HTML page from a reverse proxy).
        """
        try:
            data = response.json()
        except Exception:
            return default
        detail = data.get("detail") if isinstance(data, dict) else None
        return detail if isinstance(detail, str) and detail else default

    def _handle_error(self, response: httpx.Response) -> None:
        """Handle HTTP error responses.

        Args:
            response: HTTP response

        Raises:
            TaskNotFoundException: If status is 404
            TaskValidationError: If status is 400 or 422
            AuthenticationError: If status is 401
            ConflictError: If status is 409
            ServerError: For any other error status
        """
        if response.status_code == 404:
            raise TaskNotFoundException(self._error_detail(response, "Task not found"))
        if response.status_code in (400, 422):
            detail = self._extract_validation_error_detail(response)
            raise TaskValidationError(detail)
        if response.status_code == 401:
            raise AuthenticationError(
                self._error_detail(
                    response, "Authentication failed. Check your API key."
                )
            )
        if response.status_code == 409:
            raise ConflictError(detail=self._error_detail(response, "Task conflict"))
        raise ServerError(
            response.status_code,
            self._error_detail(response, "Server error occurred"),
        )

    def lifecycle_operation(self, task_id: int, operation: str) -> TaskOperationOutput:
        """Execute a lifecycle operation on a task.

        Generic helper for lifecycle operations (start, complete, pause, etc.)
        that follow the same pattern: POST to /api/v1/tasks/{id}/{operation}.

        Args:
            task_id: Task ID
            operation: Operation name (e.g., "start", "complete", "archive")

        Returns:
            TaskOperationOutput with updated task data

        Raises:
            TaskNotFoundException: If task not found
            TaskValidationError: If validation fails
        """
        from taskdog_client.converters import convert_to_task_operation_output

        data = self._request_json("post", f"/api/v1/tasks/{task_id}/{operation}")
        return convert_to_task_operation_output(data)

    def _request_json(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Execute HTTP request and return JSON response, handling errors.

        Combines _safe_request + error check + JSON parsing into one call.

        Args:
            method: HTTP method name ('get', 'post', 'patch', 'delete', 'put')
            *args: Positional arguments for the request
            **kwargs: Keyword arguments for the request

        Returns:
            Parsed JSON response (dict, list, or primitive)

        Raises:
            ServerConnectionError: If connection to server fails
            TaskNotFoundException: If status is 404
            TaskValidationError: If status is 400 or 422
            AuthenticationError: If status is 401
            ServerError: If status >= 500
        """
        response = self._safe_request(method, *args, **kwargs)
        if not response.is_success:
            self._handle_error(response)
        return response.json()

    def _safe_request(self, method: str, *args: Any, **kwargs: Any) -> httpx.Response:
        """Execute HTTP request with connection error handling.

        Args:
            method: HTTP method name ('get', 'post', 'patch', 'delete', 'put')
            *args: Positional arguments for the request
            **kwargs: Keyword arguments for the request

        Returns:
            HTTP response

        Raises:
            ServerConnectionError: If connection to server fails
            TaskNotFoundException: If status is 404
            TaskValidationError: If status is 400
            Exception: For other errors
        """
        try:
            headers = {**self.auth_headers(), **kwargs.get("headers", {})}
            if headers:
                kwargs["headers"] = headers

            request_method: Callable[..., httpx.Response] = getattr(self.client, method)
            return request_method(*args, **kwargs)
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RequestError) as e:
            raise ServerConnectionError(self.base_url, e) from e
