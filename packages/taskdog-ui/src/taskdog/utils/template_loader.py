"""Template loader for custom note templates."""

from datetime import datetime

from taskdog.infrastructure.cli_config_manager import CliConfig
from taskdog_core.application.dto.task_dto import TaskDetailDto
from taskdog_core.shared.note_template import (
    expand_note_template,
    read_note_template,
)


def load_note_template(config: CliConfig | None, task: TaskDetailDto) -> str | None:
    """Load custom note template from file and expand variables.

    Args:
        config: CLI configuration containing template path
        task: Task DTO for variable expansion

    Returns:
        Expanded template string, or None if no custom template configured/found
    """
    if config is None or config.notes.template is None:
        return None

    template = read_note_template(config.notes.template)
    if template is None:
        return None

    return _expand_template_variables(template, task)


def _expand_template_variables(template: str, task: TaskDetailDto) -> str:
    """Expand {{variable}} placeholders in template.

    Args:
        template: Template string with {{variable}} placeholders
        task: Task DTO for variable values

    Returns:
        Template with variables expanded, see expand_note_template
    """
    return expand_note_template(template, task, datetime.now())
