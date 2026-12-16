"""Shared validators for Pydantic request models."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator

from taskdog_core.application.services.optimization.strategy_factory import (
    StrategyFactory,
)
from taskdog_core.application.sorters.task_sorter import SORT_KEYS
from taskdog_core.shared.constants import MAX_TAG_LENGTH, MAX_TAGS_PER_TASK

# Request size bounds against oversized payloads; far above real usage.
MAX_TASK_IDS_PER_REQUEST = 1000
MAX_NOTES_LENGTH = 1_000_000
MAX_TAG_FILTERS = 100


def to_local_naive(value: datetime) -> datetime:
    """Convert an offset-aware datetime to the server's naive local time.

    Naive values are already local and are returned unchanged.

    Raises:
        ValueError: If the converted datetime is out of the supported range
    """
    if value.utcoffset() is None:
        return value
    try:
        return value.astimezone().replace(tzinfo=None)
    except OverflowError as e:
        raise ValueError(f"Datetime out of range: {value.isoformat()}") from e


LocalDatetime = Annotated[datetime, AfterValidator(to_local_naive)]


def validate_tags(tags: list[str]) -> list[str]:
    """Validate tags are non-empty, unique, and within limits.

    Args:
        tags: List of tag strings

    Returns:
        Validated list of tags

    Raises:
        ValueError: If validation fails
    """
    if not tags:
        return tags
    if len(tags) > MAX_TAGS_PER_TASK:
        raise ValueError(f"Cannot have more than {MAX_TAGS_PER_TASK} tags per task")
    for tag in tags:
        if not tag.strip():
            raise ValueError("Tags must be non-empty")
        if len(tag) > MAX_TAG_LENGTH:
            raise ValueError(f"Tag cannot exceed {MAX_TAG_LENGTH} characters")
    if len(tags) != len(set(tags)):
        raise ValueError("Tags must be unique")
    return tags


def validate_sort_key(sort: str) -> str:
    """Validate a task sort key.

    Raises:
        ValueError: If the key is not one the task sorter supports
    """
    if sort not in SORT_KEYS:
        raise ValueError(
            f"Invalid sort key '{sort}'. Valid keys: {', '.join(SORT_KEYS)}"
        )
    return sort


def validate_algorithm(algorithm: str) -> str:
    """Validate an optimization algorithm name.

    Raises:
        ValueError: If no strategy is registered under that name
    """
    available = [name for name, _, _ in StrategyFactory.get_algorithm_metadata()]
    if algorithm not in available:
        raise ValueError(
            f"Unknown algorithm '{algorithm}'. Valid algorithms: {', '.join(available)}"
        )
    return algorithm
