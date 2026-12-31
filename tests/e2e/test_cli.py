"""E2E: every CLI command against a real server and SQLite database.

Each test runs ``python -m taskdog.cli_main`` as a subprocess, so the command
goes CLI -> taskdog-client -> HTTP -> taskdog-server -> SQLite exactly as it
does for users. Setup and state checks use the API client, which keeps every
test focused on the command it exercises.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import socket
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

import pytest

from taskdog_core.domain.entities.task import TaskStatus
from taskdog_core.domain.exceptions.task_exceptions import TaskNotFoundException
from tests.e2e.harness import spawn_server, terminate_server

if TYPE_CHECKING:
    from pathlib import Path

    from taskdog_client.taskdog_api_client import TaskdogApiClient

# Each run starts a fresh interpreter and imports the CLI, so allow headroom.
_CLI_TIMEOUT_S = 60.0
# High enough that no test ever creates a task with this ID.
_MISSING_ID = 999_999
# Work the fix-times test records and reads back through timeline.
_WORK_START = datetime(2026, 1, 5, 9)
_WORK_END = datetime(2026, 1, 5, 12)


class TaskdogCli:
    """Runs the taskdog CLI in a subprocess against one server."""

    def __init__(self, base_url: str, workdir: Path) -> None:
        self.base_url = base_url
        self.workdir = workdir
        # Drop TASKDOG_* overrides and point every XDG directory at the test's
        # temp dir so the developer's config and data never leak in or out.
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("TASKDOG_")
        }
        env.update(
            {
                "XDG_CONFIG_HOME": str(workdir / "config"),
                "XDG_DATA_HOME": str(workdir / "data"),
                "XDG_STATE_HOME": str(workdir / "state"),
                "EDITOR": "true",
                # Plain text for the assertions, even if CI sets FORCE_COLOR.
                "TTY_COMPATIBLE": "0",
                "NO_COLOR": "1",
                # Wide enough that Rich does not truncate or wrap table cells.
                "COLUMNS": "200",
                "PYTHONIOENCODING": "utf-8",
            }
        )
        self.env = env

    def __call__(
        self, *args: str, exit_code: int = 0, env: dict[str, str] | None = None
    ) -> str:
        """Run ``taskdog <args>`` and return its stdout.

        Args:
            *args: Command line after the global options.
            exit_code: Exit status the command must finish with.
            env: Extra environment variables for this run.

        Returns:
            Everything the command printed to stdout.
        """
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "taskdog.cli_main",
                "--base-url",
                self.base_url,
                *args,
            ],
            env={**self.env, **(env or {})},
            cwd=self.workdir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_CLI_TIMEOUT_S,
            check=False,
        )
        details = (
            f"taskdog {shlex.join(args)} exited {result.returncode}\n"
            f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
        )
        assert result.returncode == exit_code, details
        # Failures must be reported, never surface as a crash.
        assert "Traceback" not in result.stderr, details
        return result.stdout


@pytest.fixture
def cli(live_server: str, tmp_path: Path) -> TaskdogCli:
    """CLI bound to the session server, isolated in the test's temp dir."""
    return TaskdogCli(live_server, tmp_path)


@pytest.fixture
def unreachable_url() -> str:
    """URL of a free local port, so connections to it are refused."""
    # Release the port again: a socket that stays bound without listening
    # makes some platforms drop the connect and time out instead of refusing.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def _added_task_id(output: str, name: str) -> int:
    match = re.search(rf"Added task: {re.escape(name)} \(ID: (\d+)\)", output)
    assert match, output
    return int(match.group(1))


def _future_deadline(days: int, hour: int) -> datetime:
    """``hour`` o'clock ``days`` from today; the server rejects past deadlines."""
    return datetime.combine(date.today() + timedelta(days=days), time(hour))


def _next_monday() -> date:
    """First Monday after today, so the optimizer has a full week ahead."""
    today = date.today()
    return today + timedelta(days=7 - today.weekday())


def _cli_datetime(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def test_add_creates_tasks_shown_by_list_and_ls(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    deadline = _future_deadline(days=30, hour=18)

    out = cli(
        "add",
        "Write report",
        "--priority",
        "3",
        "--deadline",
        _cli_datetime(deadline),
        "--estimate",
        "4",
        "--tag",
        "e2e-report",
    )
    report_id = _added_task_id(out, "Write report")
    out = cli("add", "Review report", "--depends-on", str(report_id))
    review_id = _added_task_id(out, "Review report")
    assert f"Dependencies: [{report_id}]" in out

    report = client.get_task_by_id(report_id).task
    assert report.priority == 3
    assert report.deadline == deadline
    assert report.estimated_duration == 4.0
    assert report.tags == ["e2e-report"]
    assert client.get_task_by_id(review_id).task.depends_on == [report_id]
    for command in ("list", "ls"):
        out = cli(command)
        assert "Write report" in out
        assert "Review report" in out


def test_lifecycle_commands_move_task_through_statuses(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Lifecycle task").id
    tid = str(task_id)

    def status() -> TaskStatus:
        return client.get_task_by_id(task_id).task.status

    assert f"Started task: Lifecycle task (ID: {tid})" in cli("start", tid)
    assert status() is TaskStatus.IN_PROGRESS
    assert "Paused task: Lifecycle task" in cli("pause", tid)
    assert status() is TaskStatus.PENDING
    cli("start", tid)
    assert "Completed task: Lifecycle task" in cli("done", tid)
    assert status() is TaskStatus.COMPLETED
    assert "already COMPLETED" in cli("done", tid, exit_code=1)
    assert "Reopened task: Lifecycle task" in cli("reopen", tid)
    assert status() is TaskStatus.PENDING
    assert "Canceled task: Lifecycle task" in cli("cancel", tid)
    assert status() is TaskStatus.CANCELED


def test_dep_add_and_rm_manage_dependencies(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    design = str(client.create_task(name="Design").id)
    build = str(client.create_task(name="Build").id)

    out = cli("dep", "add", build, design)
    assert f"Task {build} now depends on task {design}" in out
    assert client.get_task_by_id(int(build)).task.depends_on == [int(design)]
    assert "dependencies not met" in cli("start", build, exit_code=1)
    assert "Circular dependency" in cli("dep", "add", design, build, exit_code=1)

    out = cli("dep", "rm", build, design)
    assert f"Task {build} no longer depends on task {design}" in out
    assert client.get_task_by_id(int(build)).task.depends_on == []


def test_tag_set_list_and_rm_manage_tags(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    # Tags outlive the per-test cleanup, so use names no other test touches.
    task_id = str(client.create_task(name="Tagged task").id)

    assert "Tags: e2e-alpha, e2e-beta" in cli(
        "tag", "set", task_id, "e2e-alpha", "e2e-beta"
    )
    out = cli("tag", "list", task_id)
    assert "e2e-alpha" in out
    assert "e2e-beta" in out
    assert "e2e-beta (1 task)" in cli("tag", "list")

    out = cli("tag", "rm", "e2e-beta")
    assert "Deleted tag: e2e-beta (removed from 1 task)" in out
    assert client.get_task_by_id(int(task_id)).task.tags == ["e2e-alpha"]
    assert "Tag 'e2e-beta' not found" in cli("tag", "rm", "e2e-beta", exit_code=1)


def test_update_changes_fields_shown_by_show(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Draft").id
    deadline = _future_deadline(days=14, hour=17)

    out = cli(
        "update",
        str(task_id),
        "--name",
        "Final draft",
        "--priority",
        "7",
        "--deadline",
        _cli_datetime(deadline),
    )
    assert f"Updated task Final draft (ID: {task_id})" in out

    task = client.get_task_by_id(task_id).task
    assert (task.name, task.priority, task.deadline) == ("Final draft", 7, deadline)
    out = cli("show", str(task_id))
    assert "Final draft" in out
    assert _cli_datetime(deadline) in out
    assert "not found" in cli("show", str(_MISSING_ID), exit_code=1)


def test_update_rejects_stale_version(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task = client.create_task(name="Draft")
    task_id = str(task.id)
    assert re.search(rf"Version\s+{task.version}\b", cli("show", task_id))

    client.update_task(task.id, name="Other edit")
    out = cli(
        "update",
        task_id,
        "--name",
        "Stale edit",
        "--expected-version",
        str(task.version),
        exit_code=1,
    )

    assert "Conflict" in out
    assert client.get_task_by_id(task.id).task.name == "Other edit"


def test_note_saves_what_the_editor_writes(
    cli: TaskdogCli, client: TaskdogApiClient, tmp_path: Path
) -> None:
    task_id = client.create_task(name="Noted task").id

    # EDITOR=true leaves the file untouched, so nothing is saved.
    cli("note", str(task_id))
    assert client.get_task_notes(task_id) == ("", False)

    editor = tmp_path / "append-line.sh"
    editor.write_text('#!/bin/sh\necho "Written by the e2e editor" >> "$1"\n')
    editor.chmod(0o755)
    out = cli("note", str(task_id), env={"EDITOR": str(editor)})
    assert f"Notes saved for task #{task_id}" in out

    content, has_notes = client.get_task_notes(task_id)
    assert has_notes
    assert "Written by the e2e editor" in content
    assert "Written by the e2e editor" in cli("show", str(task_id))


def test_fix_times_records_work_shown_by_timeline(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Logged work").id

    out = cli(
        "fix-times",
        str(task_id),
        "--start",
        _cli_datetime(_WORK_START),
        "--end",
        _cli_datetime(_WORK_END),
    )
    assert f"Fixed actual times for task {task_id}" in out

    task = client.get_task_by_id(task_id).task
    assert (task.actual_start, task.actual_end) == (_WORK_START, _WORK_END)
    out = cli("timeline", "--date", _WORK_START.date().isoformat())
    assert "Logged work" in out
    assert "3.0h" in out


def test_optimize_schedules_task_shown_by_gantt(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Plan sprint", estimated_duration=4).id
    monday = _next_monday()
    friday = monday + timedelta(days=4)

    out = cli(
        "optimize",
        str(task_id),
        "--max-hours-per-day",
        "6",
        "--algorithm",
        "greedy",
        "--start-date",
        monday.isoformat(),
    )
    assert "Optimized 1 task(s) using 'greedy'" in out

    task = client.get_task_by_id(task_id).task
    assert task.planned_start is not None
    assert task.planned_start.date() == monday
    out = cli(
        "gantt", "--start-date", monday.isoformat(), "--end-date", friday.isoformat()
    )
    assert f"Gantt Chart ({monday} to {friday})" in out
    assert "Plan sprint" in out


def test_stats_reports_completion_rate(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    finished = client.create_task(name="Finished").id
    client.start_task(finished)
    client.complete_task(finished)
    client.cancel_task(client.create_task(name="Dropped").id)
    client.create_task(name="Still open")

    out = cli("stats")

    assert "Task Statistics" in out
    assert re.search(r"Total Tasks\W+3\b", out), out
    # Completed out of finished (completed + canceled); open tasks don't count.
    assert re.search(r"Completion Rate\W+50\.0%", out), out


def test_audit_list_shows_operations_on_a_task(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Audited").id
    client.start_task(task_id)

    out = cli("audit", "list", "--task", str(task_id))

    assert f"#{task_id} Audited" in out
    assert "create_task" in out
    assert "start_task" in out


def test_export_writes_json_and_csv(cli: TaskdogCli, client: TaskdogApiClient) -> None:
    first = client.create_task(name="Export one", priority=2).id
    second = client.create_task(name="Export two").id

    exported = json.loads(cli("export"))
    assert [(t["id"], t["name"], t["priority"]) for t in exported] == [
        (first, "Export one", 2),
        (second, "Export two", None),
    ]

    out = cli("export", "--format", "csv", "--fields", "id,name,status")
    assert out.strip().splitlines() == [
        "id,name,status",
        f"{first},Export one,PENDING",
        f"{second},Export two,PENDING",
    ]


def test_rm_archives_restore_returns_and_hard_rm_deletes(
    cli: TaskdogCli, client: TaskdogApiClient
) -> None:
    task_id = client.create_task(name="Archive me").id
    tid = str(task_id)

    assert "Archived (status preserved) task: Archive me" in cli("rm", tid)
    assert client.get_task_by_id(task_id).task.is_archived
    assert "Archive me" not in cli("list")
    assert "Archive me" in cli("list", "--all")

    assert "Restored task: Archive me" in cli("restore", tid)
    assert not client.get_task_by_id(task_id).task.is_archived

    assert f"Permanently deleted task with ID: {tid}" in cli("rm", tid, "--hard")
    with pytest.raises(TaskNotFoundException):
        client.get_task_by_id(task_id)
    assert "not found" in cli("restore", tid, exit_code=1)


def test_db_backup_then_restore_rolls_back_after_restart(tmp_path: Path) -> None:
    """A staged restore only applies on restart, so use a dedicated server."""
    db_path = tmp_path / "tasks.db"
    cfg_dir = tmp_path / "server-config"
    cfg_dir.mkdir()
    backup = tmp_path / "snapshot.db"
    pending = db_path.with_name(f"{db_path.name}.pending-restore")

    process, base_url = spawn_server(db_path, cfg_dir, auth=False)
    try:
        cli = TaskdogCli(base_url, tmp_path)
        cli("add", "Kept by the backup")
        assert "Backup saved to" in cli("db", "backup", "--output", str(backup))
        assert backup.stat().st_size > 0
        cli("add", "Lost on restore")

        # Without --yes the prompt reads the closed stdin and aborts.
        cli("db", "restore", str(backup), exit_code=1)
        assert not pending.exists()
        assert "Restore staged" in cli("db", "restore", str(backup), "--yes")
        assert pending.exists()
    finally:
        terminate_server(process)

    process, base_url = spawn_server(db_path, cfg_dir, auth=False)
    try:
        out = TaskdogCli(base_url, tmp_path)("list")
    finally:
        terminate_server(process)
    assert "Kept by the backup" in out
    assert "Lost on restore" not in out


@pytest.mark.parametrize(
    "args",
    [
        ("list",),
        ("start", "1"),
        ("pause", "1"),
        ("done", "1"),
        ("cancel", "1"),
        ("reopen", "1"),
        ("rm", "1"),
        ("rm", "--hard", "1"),
        ("restore", "1"),
    ],
    ids=" ".join,
)
def test_unreachable_server_is_reported(
    unreachable_url: str, tmp_path: Path, args: tuple[str, ...]
) -> None:
    out = TaskdogCli(unreachable_url, tmp_path)(*args, exit_code=1)

    assert f"Cannot connect to server at {unreachable_url}" in out
