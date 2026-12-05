"""Tests for custom TUI keybinding resolution from cli.toml [keybindings]."""

from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from textual.widgets import Static

from taskdog.infrastructure.cli_config_manager import CliConfig
from taskdog.tui.app import TaskdogTUI, resolve_keymap


def _make_app(keybindings: dict[str, str]) -> TaskdogTUI:
    api_client = MagicMock()
    api_client.client_id = "test"
    websocket_client = MagicMock()
    websocket_client.connect = AsyncMock()
    websocket_client.disconnect = AsyncMock()
    return TaskdogTUI(
        api_client=api_client,
        websocket_client=websocket_client,
        cli_config=CliConfig(keybindings=keybindings),
    )


class TestBindingIds:
    """Every remappable binding must expose a unique, stable id."""

    def test_core_action_bindings_have_ids(self):
        ids = [b.id for b in TaskdogTUI.BINDINGS if b.id]
        # A representative set of actions users expect to remap.
        for expected in ("quit", "add", "start", "done", "refresh", "show_help"):
            assert expected in ids

    def test_binding_ids_are_unique(self):
        ids = [b.id for b in TaskdogTUI.BINDINGS if b.id]
        assert len(ids) == len(set(ids))


class TestResolveKeymap:
    """resolve_keymap filters config against the set of valid binding ids."""

    def test_keeps_known_ids(self):
        keymap, unknown = resolve_keymap(
            {"start": "ctrl+s", "done": "ctrl+d"}, valid_ids={"start", "done"}
        )
        assert keymap == {"start": "ctrl+s", "done": "ctrl+d"}
        assert unknown == []

    def test_drops_and_reports_unknown_ids(self):
        keymap, unknown = resolve_keymap(
            {"start": "ctrl+s", "bogus": "x"}, valid_ids={"start"}
        )
        assert keymap == {"start": "ctrl+s"}
        assert unknown == ["bogus"]

    def test_empty_config(self):
        keymap, unknown = resolve_keymap({}, valid_ids={"start"})
        assert keymap == {}
        assert unknown == []

    def test_resolves_against_real_app_bindings(self):
        valid_ids = {b.id for b in TaskdogTUI.BINDINGS if b.id}
        keymap, unknown = resolve_keymap({"start": "ctrl+s"}, valid_ids=valid_ids)
        assert keymap == {"start": "ctrl+s"}
        assert unknown == []


class TestKeymapApplied:
    """The configured keymap is applied to the live app on mount."""

    @pytest.mark.asyncio
    async def test_custom_key_overrides_default(self):
        app = _make_app({"start": "ctrl+s"})
        async with app.run_test() as pilot:
            await pilot.pause()
            start_keys = [
                key
                for key, active in app.active_bindings.items()
                if active.binding.action == "start"
            ]
        assert start_keys == ["ctrl+s"]

    @pytest.mark.asyncio
    async def test_unknown_id_warns_and_keeps_defaults(self):
        app = _make_app({"bogus": "z"})
        app.notify = MagicMock()  # type: ignore[method-assign]
        async with app.run_test() as pilot:
            await pilot.pause()
            start_keys = [
                key
                for key, active in app.active_bindings.items()
                if active.binding.action == "start"
            ]
        assert start_keys == ["s"]
        assert any("bogus" in str(call.args[0]) for call in app.notify.call_args_list)


def _footer_hints(app: TaskdogTUI) -> str:
    return app.screen.query_one("#footer-keybindings", Static).content.plain


async def _wait_until(pilot: Any, predicate: Callable[[], bool]) -> None:
    for _ in range(30):
        await pilot.pause(0.02)
        if predicate():
            return
    assert predicate()


class TestFooterKeyHints:
    """The always-visible footer hint line follows the live keymap."""

    @pytest.mark.asyncio
    async def test_default_keys(self):
        app = _make_app({})
        async with app.run_test() as pilot:
            await _wait_until(pilot, lambda: _footer_hints(app).startswith(" j/k"))
            hints = _footer_hints(app)
        assert hints == " j/k Nav  a Add  s Start  d Done  q Quit  ? Help  ^p Palette"

    @pytest.mark.asyncio
    async def test_remapped_keys_replace_defaults(self):
        app = _make_app({"start": "ctrl+s", "show_help": "f1"})
        async with app.run_test() as pilot:
            await _wait_until(pilot, lambda: _footer_hints(app).startswith(" j/k"))
            hints = _footer_hints(app)
        assert hints == " j/k Nav  a Add  ^s Start  d Done  q Quit  f1 Help  ^p Palette"

    @pytest.mark.asyncio
    async def test_hints_track_focus_of_search_input(self):
        app = _make_app({})
        async with app.run_test() as pilot:
            # The task table only accepts focus once the initial load is done
            await _wait_until(pilot, lambda: not app.screen.task_table.loading)

            app.screen.custom_footer.focus_input()
            # Letter keys type into the search box, so their hints are hidden
            await _wait_until(pilot, lambda: _footer_hints(app) == " ^p Palette")

            await pilot.press("escape")
            await _wait_until(pilot, lambda: _footer_hints(app).startswith(" j/k"))
            hints = _footer_hints(app)
        assert hints == " j/k Nav  a Add  s Start  d Done  q Quit  ? Help  ^p Palette"
