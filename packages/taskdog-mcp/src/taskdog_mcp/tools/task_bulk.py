"""Task bulk MCP tools.

Tools that read or change many tasks in a single request. Each bulk change is
one HTTP round trip and one WebSocket broadcast, instead of one per task.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from taskdog_mcp.tools.serializers import task_summary

if TYPE_CHECKING:
    from mcp.server import MCPServer
    from taskdog_client import TaskdogApiClient

    from taskdog_core.application.dto.bulk_operation_output import (
        BulkOperationOutput,
    )


def _require_task_ids(task_ids: list[int]) -> None:
    """Reject an empty ID list before it reaches the server."""
    if not task_ids:
        raise ValueError("task_ids must contain at least one task ID")


def _bulk_result(output: BulkOperationOutput, verb: str) -> dict[str, Any]:
    """Summarize a bulk operation with one entry per requested task.

    Args:
        output: Per-task results returned by the server
        verb: Past-tense action used in the message (e.g. "Completed")

    Returns:
        Per-task results, success/failure counts and a summary message
    """
    failure_count = output.failure_count
    success_count = len(output.results) - failure_count
    return {
        "results": [
            {
                "task_id": r.task_id,
                "success": r.success,
                "name": r.task.name if r.task else None,
                "status": r.task.status.value if r.task else None,
                "error": r.error,
            }
            for r in output.results
        ],
        "success_count": success_count,
        "failure_count": failure_count,
        "message": f"{verb} {success_count} of {len(output.results)} task(s)",
    }


def register_tools(mcp: MCPServer, client: TaskdogApiClient) -> None:
    """Register bulk task tools with the MCP server.

    Args:
        mcp: MCPServer instance
        client: Taskdog API client
    """

    @mcp.tool()
    def get_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Get several tasks by ID in a single request.

        Prefer this over calling get_task once per ID when notes are not needed.

        Args:
            task_ids: IDs of the tasks to retrieve

        Returns:
            Found tasks in request order, plus the IDs that do not exist
        """
        _require_task_ids(task_ids)
        result = client.get_tasks_by_ids(task_ids)
        found_ids = {t.id for t in result.tasks}
        return {
            "tasks": [task_summary(t) for t in result.tasks],
            "total": len(result.tasks),
            "missing_ids": [
                task_id
                for task_id in dict.fromkeys(task_ids)
                if task_id not in found_ids
            ],
        }

    @mcp.tool()
    def bulk_start_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Start several tasks in a single request.

        Each task changes from PENDING to IN_PROGRESS independently; a task
        that cannot be started is reported in the results without stopping
        the others.

        Args:
            task_ids: IDs of the tasks to start

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_start(task_ids), "Started")

    @mcp.tool()
    def bulk_complete_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Mark several tasks as completed in a single request.

        Each task is completed independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to complete

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_complete(task_ids), "Completed")

    @mcp.tool()
    def bulk_pause_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Pause several tasks (reset to PENDING) in a single request.

        Each task is paused independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to pause

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_pause(task_ids), "Paused")

    @mcp.tool()
    def bulk_cancel_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Cancel several tasks in a single request.

        Each task is canceled independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to cancel

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_cancel(task_ids), "Canceled")

    @mcp.tool()
    def bulk_reopen_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Reopen several completed or canceled tasks in a single request.

        Each task is reopened independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to reopen

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_reopen(task_ids), "Reopened")

    @mcp.tool()
    def bulk_delete_tasks(task_ids: list[int], hard: bool = False) -> dict[str, Any]:
        """Delete several tasks in a single request.

        Each task is deleted independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to delete
            hard: If True, permanently delete. If False, archive (soft delete).

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        if hard:
            return _bulk_result(client.bulk_delete(task_ids), "Permanently deleted")
        return _bulk_result(client.bulk_archive(task_ids), "Archived")

    @mcp.tool()
    def bulk_restore_tasks(task_ids: list[int]) -> dict[str, Any]:
        """Restore several archived tasks in a single request.

        Each task is restored independently; failures are reported per task.

        Args:
            task_ids: IDs of the tasks to restore

        Returns:
            Per-task results with success/failure counts
        """
        _require_task_ids(task_ids)
        return _bulk_result(client.bulk_restore(task_ids), "Restored")
