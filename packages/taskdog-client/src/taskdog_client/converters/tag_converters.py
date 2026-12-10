"""Tag statistics converters."""

from typing import Any

from taskdog_core.application.dto.tag_statistics_output import TagStatisticsOutput


def convert_to_tag_statistics_output(data: dict[str, Any]) -> TagStatisticsOutput:
    """Convert API response to TagStatisticsOutput.

    Args:
        data: API response data with format:
            {tags: [{tag: str, count: int, completion_rate: float}],
             total_tags: int, total_tagged_tasks: int}

    Returns:
        TagStatisticsOutput with tag statistics
    """
    tag_counts = {item["tag"]: item["count"] for item in data["tags"]}
    completion_rates = {item["tag"]: item["completion_rate"] for item in data["tags"]}

    return TagStatisticsOutput(
        tag_counts=tag_counts,
        total_tags=data["total_tags"],
        total_tagged_tasks=data["total_tagged_tasks"],
        completion_rates=completion_rates,
    )
