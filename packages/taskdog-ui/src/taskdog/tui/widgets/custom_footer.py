"""Custom footer widget with keybindings, connection status, and search input."""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, ClassVar

from textual import events
from textual.app import ComposeResult
from textual.binding import ActiveBinding, Binding
from textual.containers import Container, Horizontal
from textual.content import Content
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Input, Static

from taskdog.tui.constants.ui_settings import SORT_KEY_LABELS
from taskdog.tui.events import SearchQueryChanged
from taskdog.tui.widgets.base_widget import TUIWidget

if TYPE_CHECKING:
    from textual.screen import Screen

    from taskdog.tui.state import ConnectionStatus, TUIState

# Constants
SEARCH_INPUT_ID = "footer-search-input"

# Remappable app bindings advertised in the footer hint line, in display order,
# as (binding id, label). Keys are looked up from the live bindings so custom
# cli.toml [keybindings] remaps are reflected.
KEY_HINT_BINDINGS: tuple[tuple[str, str], ...] = (
    ("add", "Add"),
    ("start", "Start"),
    ("done", "Done"),
    ("quit", "Quit"),
    ("show_help", "Help"),
)
# j/k are fixed (not remappable) table bindings.
NAV_HINT_KEYS: tuple[str, ...] = ("j", "k")
COMMAND_PALETTE_ACTIONS = frozenset({"command_palette", "app.command_palette"})


def _key_hint(key_displays: list[str], label: str) -> Content:
    """Render one hint with bold keys, e.g. "j/k Nav"."""
    parts: list[str | tuple[str, str]] = []
    for index, key in enumerate(key_displays):
        if index:
            parts.append("/")
        parts.append((key, "bold"))
    return Content.assemble(*parts, f" {label}")


def format_key_hints(
    active_bindings: Mapping[str, ActiveBinding],
    get_key_display: Callable[[Binding], str],
) -> Content:
    """Render the footer key-hint line from the currently active bindings.

    Keys are looked up per binding id, so remapped keys are shown instead of
    the defaults. A hint whose binding is not active (for example a letter key
    while the search input has focus) is left out rather than advertising a
    key that does nothing. The line is assembled as Content rather than markup
    so keys such as "[" or "\\" are displayed literally.

    Args:
        active_bindings: Screen's active bindings (key -> ActiveBinding).
        get_key_display: Formats a binding's key, normally App.get_key_display.

    Returns:
        The footer hint line.
    """
    keys_by_id: dict[str, list[str]] = {}
    palette_keys: list[str] = []
    for active in active_bindings.values():
        binding = active.binding
        if binding.id:
            keys_by_id.setdefault(binding.id, []).append(get_key_display(binding))
        if binding.action in COMMAND_PALETTE_ACTIONS:
            palette_keys.append(get_key_display(binding))

    hints: list[Content] = []
    if all(key in active_bindings for key in NAV_HINT_KEYS):
        hints.append(_key_hint(list(NAV_HINT_KEYS), "Nav"))
    hints.extend(
        _key_hint(keys_by_id[binding_id], label)
        for binding_id, label in KEY_HINT_BINDINGS
        if binding_id in keys_by_id
    )
    if palette_keys:
        hints.append(_key_hint(palette_keys, "Palette"))
    return Content.assemble(" ", Content("  ").join(hints))


def format_mode_badges(
    *,
    gantt_filter_enabled: bool,
    show_archived: bool,
    sort_by: str,
    sort_reverse: bool,
) -> str:
    """Render the persistent mode-state badges shown in the footer status row.

    Boolean toggles appear only while active to reduce noise; the sort state is
    always shown. Square brackets are avoided so the text never collides with
    Textual content markup. This footer is the single home for the Gantt filter
    state — the Gantt widget no longer renders its own filter indicator.

    Args:
        gantt_filter_enabled: Whether the search filter is applied to the Gantt.
        show_archived: Whether archived tasks are included in the list.
        sort_by: Current sort field key.
        sort_reverse: Sort direction (True=descending).

    Returns:
        A ` · `-joined badge string, e.g. "gantt-filter · archived · ↓ Deadline".
    """
    parts: list[str] = []
    if gantt_filter_enabled:
        parts.append("gantt-filter")
    if show_archived:
        parts.append("archived")
    arrow = "↓" if sort_reverse else "↑"
    sort_label = SORT_KEY_LABELS.get(sort_by, sort_by)
    parts.append(f"{arrow} {sort_label}")
    return " · ".join(parts)


class CustomFooter(Container, TUIWidget):
    """Custom footer with status bar and search input (Vim-style).

    Layout (2 rows):
    - Row 1 (Status bar): Keybindings (left) + Mode badges + Connection status (right)
    - Row 2 (Search bar): Filter chain + Search input + Result count

    Subscribes to ConnectionStatusManager for automatic updates via observer pattern.
    """

    class Submitted(Message):
        """Message sent when Enter is pressed in the search input."""

    class RefineFilter(Message):
        """Message sent when Ctrl+R is pressed to refine the filter."""

        bubble = True  # Enable message bubbling to parent widgets

    BINDINGS: ClassVar = [
        Binding(
            "ctrl+r",
            "refine_filter",
            "Refine Filter",
            show=False,
            tooltip="Refine the search filter",
        ),
    ]

    # Reactive properties that trigger update when changed
    is_api_connected: reactive[bool] = reactive(False)
    is_websocket_connected: reactive[bool] = reactive(False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the custom footer."""
        super().__init__(*args, **kwargs)
        self.add_class("custom-footer")

    def compose(self) -> ComposeResult:
        """Compose the footer layout.

        Returns:
            Iterable of widgets to display
        """
        # Row 1: Status bar (keybindings + mode badges + connection status)
        with Horizontal(id="footer-status-row"):
            # Filled from the live bindings on mount (see _refresh_key_hints)
            yield Static("", id="footer-keybindings")
            yield Static("", id="footer-mode-badges")
            yield Static("🔴 Offline", id="footer-connection-status")

        # Row 2: Search bar (container with filter chain, input, and result count)
        with Horizontal(id="footer-search-container"):
            yield Static("", id="footer-filter-chain")
            search_input = Input(
                placeholder="Press '/' to search, Ctrl-R to refine",
                id=SEARCH_INPUT_ID,
            )
            search_input.can_focus = True
            yield search_input
            yield Static("", id="footer-search-result")

    def on_mount(self) -> None:
        """Called when widget is mounted to the DOM."""
        # Subscribe to connection status changes via observer pattern
        self.tui_app.connection_manager.subscribe(self._on_connection_status_changed)

        # Initialize from current status
        status = self.tui_app.connection_manager.status
        self.is_api_connected = status.is_api_connected
        self.is_websocket_connected = status.is_websocket_connected
        self._update_connection_status()

        # Initialize mode badges from current app state
        self.update_mode_badges(self.tui_app.state)

        # Keep key hints in sync with focus changes and keymap updates
        self.screen.bindings_updated_signal.subscribe(self, self._on_bindings_updated)
        self._refresh_key_hints()

    def on_unmount(self) -> None:
        """Called when widget is unmounted from the DOM."""
        # Unsubscribe to prevent memory leaks
        self.tui_app.connection_manager.unsubscribe(self._on_connection_status_changed)
        self.screen.bindings_updated_signal.unsubscribe(self)

    def _on_bindings_updated(self, _screen: "Screen[Any]") -> None:
        """Handle the screen's bindings_updated signal."""
        self._refresh_key_hints()

    def _refresh_key_hints(self) -> None:
        """Re-render the key-hint line from the screen's active bindings."""
        hints = self.query_one("#footer-keybindings", Static)
        hints.update(
            format_key_hints(self.screen.active_bindings, self.app.get_key_display)
        )

    def _on_connection_status_changed(self, status: "ConnectionStatus") -> None:
        """Handle connection status change from ConnectionStatusManager.

        Args:
            status: New connection status
        """
        self.is_api_connected = status.is_api_connected
        self.is_websocket_connected = status.is_websocket_connected

    def watch_is_api_connected(self, _new_value: bool) -> None:
        """Watch for changes to API connection status."""
        self._update_connection_status()

    def watch_is_websocket_connected(self, _new_value: bool) -> None:
        """Watch for changes to WebSocket connection status."""
        self._update_connection_status()

    def _get_server_address(self) -> str:
        """Extract host:port from API client base URL.

        Returns:
            Server address in host:port format
        """
        base_url: str = self.tui_app.api_client.base_url
        # Remove protocol (http:// or https://)
        if "://" in base_url:
            base_url = base_url.split("://", 1)[1]
        # Remove trailing slash
        return base_url.rstrip("/")

    def _update_connection_status(self) -> None:
        """Update the connection status display."""
        server_addr = self._get_server_address()

        # Determine status text and CSS class
        if self.is_api_connected and self.is_websocket_connected:
            status_text = f"🟢 Online · {server_addr}"
            status_class = "status-online"
        elif self.is_api_connected or self.is_websocket_connected:
            status_text = f"🟡 Partial · {server_addr}"
            status_class = "status-partial"
        else:
            status_text = f"🔴 Offline · {server_addr}"
            status_class = "status-offline"

        # Update connection status widget
        status_widget = self.query_one("#footer-connection-status", Static)
        status_widget.update(status_text)

        # Remove all status classes and add the current one
        status_widget.remove_class("status-online", "status-partial", "status-offline")
        status_widget.add_class(status_class)

    def update_mode_badges(self, state: "TUIState") -> None:
        """Refresh the persistent mode-state badges from app state.

        Args:
            state: Current TUI application state.
        """
        badges = self.query_one("#footer-mode-badges", Static)
        badges.update(
            format_mode_badges(
                gantt_filter_enabled=state.gantt_filter_enabled,
                show_archived=state.show_archived,
                sort_by=state.sort_by,
                sort_reverse=state.sort_reverse,
            )
        )

    # Search input methods

    def on_input_changed(self, event: Input.Changed) -> None:
        """Handle search input value changes.

        Args:
            event: Input changed event
        """
        # Only handle events from our search input
        if event.input.id == SEARCH_INPUT_ID:
            # Post SearchQueryChanged event for other widgets to react
            self.post_message(SearchQueryChanged(event.value))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Handle Enter key press in the search input.

        Args:
            event: Input submitted event
        """
        # Only handle events from our search input
        if event.input.id == SEARCH_INPUT_ID:
            # Post a message to the parent screen
            self.post_message(self.Submitted())

    def on_key(self, event: events.Key) -> None:
        """Handle key events.

        Args:
            event: Key event
        """
        if event.key == "ctrl+r":
            event.prevent_default()
            event.stop()
            self.action_refine_filter()

    def action_refine_filter(self) -> None:
        """Handle Ctrl+R key press to refine the filter.

        Posts a RefineFilter message to parent widget for handling.
        """
        self.post_message(self.RefineFilter())

    def clear(self) -> None:
        """Clear the search input and filter chain display."""
        search_input = self.query_one(f"#{SEARCH_INPUT_ID}", Input)
        search_input.value = ""
        self.update_result(0, 0)
        self.update_filter_chain([])

    def clear_input_only(self) -> None:
        """Clear only the search input, preserving filter chain display."""
        search_input = self.query_one(f"#{SEARCH_INPUT_ID}", Input)
        search_input.value = ""

    @property
    def value(self) -> str:
        """Get the current search query."""
        search_input = self.query_one(f"#{SEARCH_INPUT_ID}", Input)
        result: str = search_input.value
        return result

    def focus_input(self) -> None:
        """Focus the search input field."""
        search_input = self.query_one(f"#{SEARCH_INPUT_ID}", Input)
        search_input.focus()

    def update_result(self, matched: int, total: int) -> None:
        """Update the search result count display.

        Args:
            matched: Number of matched tasks
            total: Total number of tasks
        """
        result_label = self.query_one("#footer-search-result", Static)
        if total == 0:
            # No tasks at all
            result_label.update("")
        else:
            # Always show match count for consistency
            result_label.update(f"({matched}/{total})")

    def update_filter_chain(self, filter_chain: list[str]) -> None:
        """Update the filter chain display.

        Args:
            filter_chain: List of filter queries applied in order
        """
        filter_chain_label = self.query_one("#footer-filter-chain", Static)
        if not filter_chain:
            # No filter chain
            filter_chain_label.update("")
        else:
            # Display filter chain: filter1 > filter2 > ...
            chain_display = " > ".join(f'"{f}"' for f in filter_chain)
            filter_chain_label.update(f"Filters: {chain_display} > ")
