"""Custom note template: reading the file and filling in its variables.

The server uses it when a task is created, the CLI/TUI note editor when a task
has no note yet.
"""

from datetime import datetime
from pathlib import Path
from typing import Protocol

from taskdog_core.domain.entities.task import TaskStatus


class NoteTemplateTask(Protocol):
    """The task fields a template can refer to."""

    id: int
    name: str
    priority: int | None
    status: TaskStatus
    deadline: datetime | None
    estimated_duration: float | None
    tags: list[str]


def read_note_template(path: str) -> str | None:
    """Read a template file.

    Args:
        path: Path to the template file, ``~`` is expanded

    Returns:
        The file's content, or None if it is missing or cannot be read
    """
    template_path = Path(path).expanduser()

    if not template_path.is_file():
        return None

    try:
        with template_path.open(encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def expand_note_template(template: str, task: NoteTemplateTask, now: datetime) -> str:
    """Expand {{variable}} placeholders in a note template.

    Supported variables:
        {{task_id}} - Task ID
        {{task_name}} - Task name
        {{priority}} - Priority value (empty if not set)
        {{status}} - Task status
        {{deadline}} - Deadline (empty string if not set)
        {{estimated_duration}} - Estimated duration in hours (empty if not set)
        {{tags}} - Comma-separated tags (empty if none)
        {{created_at}} - The given datetime

    Args:
        template: Template string with {{variable}} placeholders
        task: Task for variable values
        now: Datetime for {{created_at}}

    Returns:
        Template with variables expanded
    """
    variables = {
        "{{task_id}}": str(task.id),
        "{{task_name}}": task.name,
        "{{priority}}": "" if task.priority is None else str(task.priority),
        "{{status}}": task.status.value,
        "{{deadline}}": task.deadline.strftime("%Y-%m-%d") if task.deadline else "",
        "{{estimated_duration}}": ""
        if task.estimated_duration is None
        else str(task.estimated_duration),
        "{{tags}}": ", ".join(task.tags),
        "{{created_at}}": now.strftime("%Y-%m-%d %H:%M"),
    }

    result = template
    for placeholder, value in variables.items():
        result = result.replace(placeholder, value)

    return result
