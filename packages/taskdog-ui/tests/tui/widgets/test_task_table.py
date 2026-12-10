"""Tests for TaskTable keyboard navigation, selection and cursor handling."""

from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest
from textual.app import App, ComposeResult
from textual.binding import Binding

from taskdog.constants.task_table import (
    HORIZONTAL_FAST_SCROLL_SIZE,
    HORIZONTAL_SCROLL_SIZE,
)
from taskdog.tui.widgets.task_table import TaskTable
from taskdog.view_models.status import TaskStatus
from taskdog.view_models.task_view_model import TaskRowViewModel


def _bindings_by_key() -> dict[str, Binding]:
    return {b.key: b for b in TaskTable.BINDINGS if isinstance(b, Binding)}


class TestTaskTableFastScrollBindings:
    """w/b provide fast horizontal scrolling, mirroring the gantt week-jump."""

    def test_w_bound_to_fast_right_scroll(self) -> None:
        assert _bindings_by_key()["w"].action == "vi_scroll_right_fast"

    def test_b_bound_to_fast_left_scroll(self) -> None:
        assert _bindings_by_key()["b"].action == "vi_scroll_left_fast"

    def test_fast_scroll_actions_exist(self) -> None:
        assert callable(TaskTable.action_vi_scroll_right_fast)
        assert callable(TaskTable.action_vi_scroll_left_fast)

    def test_fast_step_is_larger_than_normal_step(self) -> None:
        assert HORIZONTAL_FAST_SCROLL_SIZE > HORIZONTAL_SCROLL_SIZE


def _vm(task_id: int) -> TaskRowViewModel:
    now = datetime.now()
    return TaskRowViewModel(
        id=task_id,
        name=f"task {task_id}",
        status=TaskStatus.PENDING,
        priority=None,
        is_fixed=False,
        estimated_duration=None,
        actual_duration_hours=None,
        deadline=None,
        planned_start=None,
        planned_end=None,
        actual_start=None,
        actual_end=None,
        depends_on=[],
        tags=[],
        is_finished=False,
        has_notes=False,
        created_at=now,
        updated_at=now,
    )


class _TableApp(App[None]):
    def __init__(self, vms: list[TaskRowViewModel]) -> None:
        super().__init__()
        self.state = SimpleNamespace(
            viewmodels_cache=vms, filtered_viewmodels=list(vms)
        )

    def compose(self) -> ComposeResult:
        yield TaskTable()

    def set_tasks(self, vms: list[TaskRowViewModel]) -> None:
        self.state.viewmodels_cache = vms
        self.state.filtered_viewmodels = list(vms)


async def _mounted(pilot: Any) -> TaskTable:
    table = pilot.app.query_one(TaskTable)
    table.setup_columns()
    table.refresh_tasks()
    await pilot.pause()
    return table


class TestSelectionAndCursor:
    @pytest.mark.asyncio
    async def test_selection_hidden_by_filter_is_not_returned(self) -> None:
        app = _TableApp([_vm(1), _vm(2)])
        async with app.run_test() as pilot:
            table = await _mounted(pilot)
            table.move_cursor(row=0)
            table.action_toggle_selection()
            app.state.filtered_viewmodels = [_vm(2)]
            table.render_filtered_tasks()
            await pilot.pause()

            assert table.get_selected_task_ids() == [2]
            assert table.get_explicitly_selected_task_ids() == []

    @pytest.mark.asyncio
    async def test_refresh_keeps_cursor_on_same_task(self) -> None:
        app = _TableApp([_vm(3), _vm(2), _vm(1)])
        async with app.run_test() as pilot:
            table = await _mounted(pilot)
            table.move_cursor(row=1)
            app.set_tasks([_vm(2), _vm(1)])
            table.refresh_tasks()
            await pilot.pause()

            assert table.get_selected_task_id() == 2

    @pytest.mark.asyncio
    async def test_refresh_clamps_cursor_when_task_is_gone(self) -> None:
        app = _TableApp([_vm(1), _vm(2), _vm(3)])
        async with app.run_test() as pilot:
            table = await _mounted(pilot)
            table.move_cursor(row=2)
            app.set_tasks([_vm(1), _vm(2)])
            table.refresh_tasks()
            await pilot.pause()

            assert table.get_selected_task_id() == 2

    @pytest.mark.asyncio
    async def test_refresh_prunes_selection_of_deleted_tasks(self) -> None:
        app = _TableApp([_vm(1), _vm(2)])
        async with app.run_test() as pilot:
            table = await _mounted(pilot)
            table.move_cursor(row=0)
            table.action_toggle_selection()
            app.set_tasks([_vm(2)])
            table.refresh_tasks()
            await pilot.pause()

            assert table.get_explicitly_selected_task_ids() == []
            assert table.get_selected_task_ids() == [2]

    @pytest.mark.asyncio
    async def test_refresh_keeps_selection_hidden_by_filter(self) -> None:
        app = _TableApp([_vm(1), _vm(2)])
        async with app.run_test() as pilot:
            table = await _mounted(pilot)
            table.move_cursor(row=0)
            table.action_toggle_selection()
            app.state.filtered_viewmodels = [_vm(2)]
            table.refresh_tasks()
            app.state.filtered_viewmodels = [_vm(1), _vm(2)]
            table.render_filtered_tasks()
            await pilot.pause()

            assert table.get_explicitly_selected_task_ids() == [1]
