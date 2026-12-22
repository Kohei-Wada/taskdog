"""Tests for tag converter functions."""

from taskdog_client.converters.tag_converters import (
    convert_to_tag_statistics_output,
)


class TestConvertToTagStatisticsOutput:
    """Test cases for convert_to_tag_statistics_output."""

    def test_basic_conversion(self):
        """Test basic tag statistics conversion."""
        data = {
            "tags": [
                {"tag": "urgent", "count": 5, "completion_rate": 0.6},
                {"tag": "backend", "count": 8, "completion_rate": 0.75},
                {"tag": "frontend", "count": 3, "completion_rate": 0.33},
            ],
            "total_tags": 3,
            "total_tagged_tasks": 12,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.total_tags == 3
        assert len(result.tag_counts) == 3
        assert result.tag_counts["urgent"] == 5
        assert result.tag_counts["backend"] == 8
        assert result.tag_counts["frontend"] == 3
        assert result.total_tagged_tasks == 12
        assert result.completion_rates == {
            "urgent": 0.6,
            "backend": 0.75,
            "frontend": 0.33,
        }

    def test_single_tag(self):
        """Test with single tag."""
        data = {
            "tags": [
                {"tag": "important", "count": 10, "completion_rate": 0.5},
            ],
            "total_tags": 1,
            "total_tagged_tasks": 10,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.total_tags == 1
        assert len(result.tag_counts) == 1
        assert result.tag_counts["important"] == 10

    def test_empty_tags(self):
        """Test with no tags."""
        data = {
            "tags": [],
            "total_tags": 0,
            "total_tagged_tasks": 0,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.total_tags == 0
        assert result.tag_counts == {}

    def test_many_tags(self):
        """Test with many tags."""
        tags = [
            {"tag": f"tag-{i}", "count": i + 1, "completion_rate": 0.5}
            for i in range(10)
        ]
        data = {
            "tags": tags,
            "total_tags": 10,
            "total_tagged_tasks": 10,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.total_tags == 10
        assert len(result.tag_counts) == 10
        assert result.tag_counts["tag-0"] == 1
        assert result.tag_counts["tag-9"] == 10

    def test_special_characters_in_tag(self):
        """Test tags with special characters."""
        data = {
            "tags": [
                {"tag": "high-priority", "count": 5, "completion_rate": 0.8},
                {"tag": "feature_request", "count": 3, "completion_rate": 0.67},
                {"tag": "v1.0", "count": 2, "completion_rate": 1.0},
            ],
            "total_tags": 3,
            "total_tagged_tasks": 5,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.tag_counts["high-priority"] == 5
        assert result.tag_counts["feature_request"] == 3
        assert result.tag_counts["v1.0"] == 2

    def test_high_counts(self):
        """Test with high task counts."""
        data = {
            "tags": [
                {"tag": "all-tasks", "count": 10000, "completion_rate": 0.5},
                {"tag": "priority", "count": 5000, "completion_rate": 0.6},
            ],
            "total_tags": 2,
            "total_tagged_tasks": 10000,
        }

        result = convert_to_tag_statistics_output(data)

        assert result.tag_counts["all-tasks"] == 10000
        assert result.tag_counts["priority"] == 5000
