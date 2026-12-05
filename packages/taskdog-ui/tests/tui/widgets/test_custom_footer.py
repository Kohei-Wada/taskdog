"""Tests for CustomFooter mode-badge and key-hint formatting."""

from unittest.mock import MagicMock

import pytest
from textual.binding import ActiveBinding, Binding
from textual.content import Content

from taskdog.tui.widgets.custom_footer import format_key_hints, format_mode_badges


class TestFormatModeBadges:
    """format_mode_badges renders the persistent toggle-state badges."""

    def test_sort_always_shown_ascending(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=False,
            show_archived=False,
            sort_by="deadline",
            sort_reverse=False,
        )
        assert result == "↑ Deadline"

    def test_sort_descending_arrow(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=False,
            show_archived=False,
            sort_by="deadline",
            sort_reverse=True,
        )
        assert result == "↓ Deadline"

    def test_unknown_sort_key_falls_back_to_key(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=False,
            show_archived=False,
            sort_by="custom",
            sort_reverse=False,
        )
        assert result == "↑ custom"

    def test_gantt_filter_badge_only_when_enabled(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=True,
            show_archived=False,
            sort_by="priority",
            sort_reverse=False,
        )
        assert result == "gantt-filter · ↑ Priority"

    def test_archive_badge_only_when_shown(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=False,
            show_archived=True,
            sort_by="priority",
            sort_reverse=False,
        )
        assert result == "archived · ↑ Priority"

    def test_both_toggles_ordered_filter_then_archive_then_sort(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=True,
            show_archived=True,
            sort_by="id",
            sort_reverse=True,
        )
        assert result == "gantt-filter · archived · ↓ ID"

    def test_no_square_brackets_to_avoid_markup_collision(self) -> None:
        result = format_mode_badges(
            gantt_filter_enabled=True,
            show_archived=True,
            sort_by="deadline",
            sort_reverse=False,
        )
        assert "[" not in result
        assert "]" not in result


def _active(*bindings: Binding) -> dict[str, ActiveBinding]:
    """Build an active-bindings map (key -> ActiveBinding) like Screen does."""
    return {b.key: ActiveBinding(MagicMock(), b, True) for b in bindings}


def _key(binding: Binding) -> str:
    return binding.key


def _bold(content: Content) -> list[str]:
    """Text of every bold span, i.e. the keys shown in the hint line."""
    return [
        content.plain[span.start : span.end]
        for span in content.spans
        if "bold" in str(span.style)
    ]


DEFAULT_BINDINGS = (
    Binding("j", "cursor_down"),
    Binding("k", "cursor_up"),
    Binding("a", "add", id="add"),
    Binding("s", "start", id="start"),
    Binding("d", "done", id="done"),
    Binding("q", "quit", id="quit"),
    Binding("?", "show_help", id="show_help"),
    Binding("ctrl+p", "command_palette"),
)


class TestFormatKeyHints:
    """format_key_hints renders the hint line from the live bindings."""

    def test_default_bindings(self) -> None:
        result = format_key_hints(_active(*DEFAULT_BINDINGS), _key)

        assert result.plain == (
            " j/k Nav  a Add  s Start  d Done  q Quit  ? Help  ctrl+p Palette"
        )
        assert _bold(result) == ["j", "k", "a", "s", "d", "q", "?", "ctrl+p"]

    def test_remapped_key_is_shown_instead_of_default(self) -> None:
        bindings = [
            Binding("ctrl+s", "start", id="start") if b.id == "start" else b
            for b in DEFAULT_BINDINGS
        ]

        result = format_key_hints(_active(*bindings), _key)

        assert "  ctrl+s Start  " in result.plain
        assert " s Start" not in result.plain

    def test_binding_with_several_keys_lists_them_all(self) -> None:
        result = format_key_hints(
            _active(Binding("D", "done", id="done"), Binding("f9", "done", id="done")),
            _key,
        )

        assert result.plain == " D/f9 Done"
        assert _bold(result) == ["D", "f9"]

    def test_hints_follow_fixed_order_regardless_of_binding_order(self) -> None:
        result = format_key_hints(_active(*reversed(DEFAULT_BINDINGS)), _key)

        assert result.plain == (
            " j/k Nav  a Add  s Start  d Done  q Quit  ? Help  ctrl+p Palette"
        )

    def test_inactive_bindings_are_left_out(self) -> None:
        # e.g. the search input has focus and swallows printable keys
        result = format_key_hints(_active(Binding("ctrl+p", "command_palette")), _key)

        assert result.plain == " ctrl+p Palette"

    def test_nav_hint_needs_both_keys(self) -> None:
        result = format_key_hints(_active(Binding("j", "cursor_down")), _key)

        assert "Nav" not in result.plain

    def test_uses_key_display_function(self) -> None:
        result = format_key_hints(
            _active(Binding("question_mark", "show_help", id="show_help")),
            lambda binding: "?",
        )

        assert result.plain == " ? Help"

    @pytest.mark.parametrize("display", ["[", "\\", "[b]"])
    def test_key_display_is_shown_literally(self, display: str) -> None:
        result = format_key_hints(
            _active(Binding("x", "add", id="add")), lambda binding: display
        )

        assert result.plain == f" {display} Add"
        assert _bold(result) == [display]

    def test_unrelated_bindings_are_ignored(self) -> None:
        result = format_key_hints(
            _active(Binding("x", "rm", id="rm"), Binding("ctrl+r", "show_search")),
            _key,
        )

        assert result.plain == " "
