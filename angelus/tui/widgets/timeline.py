"""Merged timeline pane: chat rows plus live lifecycle events."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.widgets import Input, Static

from ..contract import TimelineEvent
from .base import TuiAware
from .formatting import (
    agent_label,
    collapse_text,
    event_style,
    event_symbol,
    format_timestamp,
)

EMPTY_TIMELINE_TEXT = "No events yet — give an agent a task below."
FILTER_PLACEHOLDER = "filter timeline…"


class TimelineFilterInput(TuiAware, Input):
    """One-line timeline filter; ``Esc`` clears it and returns to the rows."""

    BINDINGS = [
        Binding("escape", "clear_filter", "Clear filter", show=False),
    ]

    def on_focus(self) -> None:
        self.tui.store.set_focus("timeline")
        enter_search = getattr(self.tui, "enter_search", None)
        if callable(enter_search):
            enter_search()

    def action_clear_filter(self) -> None:
        if self.value:
            self.value = ""
        self.tui.store.set_text_filter("")
        enter_normal = getattr(self.tui, "enter_normal", None)
        if callable(enter_normal):
            enter_normal()
        self.tui.focus_panel("timeline")
        try:
            self.tui.query_one("#timeline-pane").focus()
        except Exception:  # pragma: no cover - defensive
            pass

    async def _on_key(self, event: events.Key) -> None:
        """Filter input is Search mode: Esc cancels and returns to rows."""
        if event.key in {"escape", "esc", "ctrl+["}:
            event.stop()
            event.prevent_default()
            self.action_clear_filter()
            return
        await super()._on_key(event)


class TimelinePane(TuiAware, Container):
    """Scrollable timeline with text/agent filters and follow mode."""

    can_focus = True

    # Modal motions and yanking are dispatched centrally by the Workbench.

    def __init__(self) -> None:
        super().__init__(id="timeline-pane")
        self._signature: tuple | None = None
        self._syncing_filter = False
        self._cursor = 0
        self._visual_anchor: int | None = None
        self._rows_cache: list[TimelineEvent] = []

    def compose(self) -> ComposeResult:
        yield TimelineFilterInput(id="timeline-filter", placeholder=FILTER_PLACEHOLDER)
        with VerticalScroll(id="timeline-scroll"):
            yield Static("", id="timeline-rows", markup=False)

    def on_mount(self) -> None:
        self.border_title = "Timeline"
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def on_focus(self) -> None:
        self.tui.store.set_focus("timeline")

    # ------------------------------------------------------------------ store
    def refresh_from_store(self) -> None:
        store = self.tui.store
        state = store.state
        self._sync_filter_input(state.text_filter)
        rows = store.visible_timeline()
        if rows:
            if state.layout.follow:
                self._cursor = len(rows) - 1
            else:
                self._cursor = max(0, min(len(rows) - 1, self._cursor))
        else:
            self._cursor = 0
        signature = (
            len(rows),
            rows[0] if rows else None,
            rows[-1] if rows else None,
            state.agent_filter,
            state.text_filter,
            state.active_session_id,
            state.layout.follow,
            self._cursor,
            self._visual_anchor,
            str(self.tui.mode.mode),
        )
        if signature == self._signature:
            return
        self._signature = signature
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=state.layout.follow)

    def _sync_filter_input(self, text_filter: str) -> None:
        try:
            filter_input = self.query_one("#timeline-filter", TimelineFilterInput)
        except Exception:  # pragma: no cover - not mounted yet
            return
        if not text_filter and filter_input.value:
            self._syncing_filter = True
            try:
                filter_input.value = ""
            finally:
                self._syncing_filter = False

    def _render_rows(self, rows: list[TimelineEvent], *, follow: bool) -> None:
        try:
            body = self.query_one("#timeline-rows", Static)
        except Exception:  # pragma: no cover - not mounted yet
            return
        if not rows:
            body.update(Text(EMPTY_TIMELINE_TEXT, style="dim italic"))
            return
        text = Text()
        for index, event in enumerate(rows):
            if index:
                text.append("\n")
            selected = (
                self._visual_anchor is not None
                and min(self._visual_anchor, self._cursor)
                <= index
                <= max(self._visual_anchor, self._cursor)
            )
            current = self._cursor == index
            if current or selected:
                text.append("● " if selected else "▸ ", style="bold yellow" if selected else "bold cyan")
            row = self.row_text(event)
            if selected:
                row.stylize("reverse")
            text.append_text(row)
        body.update(text)
        if follow:
            self.call_after_refresh(self._scroll_to_end)
        else:
            self.call_after_refresh(self._scroll_cursor_into_view)

    def row_text(self, event: TimelineEvent) -> Text:
        """Render one timeline event as ``HH:MM  @agent  <symbol> message``."""
        row = Text()
        row.append(format_timestamp(event.timestamp), style="dim")
        row.append("  ")
        label = agent_label(event.agent)
        row.append(label, style="bold" if event.agent else "dim")
        row.append("  ")
        row.append(event_symbol(event), style=event_style(event))
        row.append(" ")
        message = collapse_text(event.message)
        if event.source == "local":
            row.append(message, style="italic")
        elif event.kind in {"event", "context"}:
            row.append(message, style="dim")
        else:
            row.append(message)
        return row

    # ------------------------------------------------------------------ input
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "timeline-filter":
            return
        if self._syncing_filter:
            return
        self.tui.store.set_text_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "timeline-filter":
            return
        event.stop()
        self.tui.store.set_text_filter(event.value)
        enter_normal = getattr(self.tui, "enter_normal", None)
        if callable(enter_normal):
            enter_normal()
        self.tui.focus_panel("timeline")
        try:
            self.tui.query_one("#timeline-pane").focus()
        except Exception:  # pragma: no cover - defensive
            pass

    # ------------------------------------------------------------------ cursor
    @property
    def cursor(self) -> int:
        """Current item cursor index."""
        return self._cursor

    def set_cursor(self, index: int) -> None:
        """Move the item cursor to a clamped index and repaint."""
        rows = self.tui.store.visible_timeline()
        if not rows:
            self._cursor = 0
            return
        self._cursor = max(0, min(len(rows) - 1, int(index)))
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=False)
        self.call_after_refresh(self._scroll_cursor_into_view)

    def move_by(self, delta: int) -> None:
        self.set_cursor(self._cursor + int(delta))

    def move_home(self) -> None:
        self.set_cursor(0)

    def move_end(self) -> None:
        rows = self.tui.store.visible_timeline()
        self.set_cursor(max(0, len(rows) - 1))

    def scroll_to_latest(self) -> None:
        """Move to the newest event and scroll to bottom in follow mode."""
        rows = self.tui.store.visible_timeline()
        self._cursor = max(0, len(rows) - 1)
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=True)

    def page(self, direction: int, *, half: bool = False) -> None:
        try:
            height = max(1, int(self._scroller().size.height))
        except Exception:  # pragma: no cover - not mounted yet
            height = 10
        step = max(1, height // 2 if half else max(1, height - 1))
        self.move_by(direction * step)

    def set_visual_anchor(self, index: int | None) -> None:
        """Set or clear the Visual selection anchor."""
        if index is None:
            self._visual_anchor = None
        else:
            self._visual_anchor = int(index)
        rows = self.tui.store.visible_timeline()
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=False)

    def yank_text(self, *, visual: bool = False) -> tuple[str, int]:
        """Return the current event or Visual selection for clipboard copy."""
        rows = self.tui.store.visible_timeline()
        if not rows:
            return "", 0
        if visual and self._visual_anchor is not None:
            low = max(0, min(self._visual_anchor, self._cursor))
            high = min(len(rows) - 1, max(self._visual_anchor, self._cursor))
            chosen = rows[low : high + 1]
        else:
            chosen = [rows[max(0, min(len(rows) - 1, self._cursor))]]
        parts = [self._row_copy_text(row) for row in chosen]
        return "\n".join(part for part in parts if part), len(chosen)

    @staticmethod
    def _row_copy_text(row: TimelineEvent) -> str:
        if row.message:
            return row.message
        return row.type

    def activate_current(self) -> TimelineEvent | None:
        """Return the event under the item cursor, if any."""
        rows = self.tui.store.visible_timeline()
        if not rows:
            return None
        return rows[max(0, min(len(rows) - 1, self._cursor))]

    # ------------------------------------------------------------------ scroll
    def _scroller(self) -> VerticalScroll:
        return self.query_one("#timeline-scroll", VerticalScroll)

    def _scroll_to_end(self) -> None:
        try:
            self._scroller().scroll_end(animate=False, immediate=True)
        except Exception:  # pragma: no cover - not mounted yet
            pass

    def _scroll_cursor_into_view(self) -> None:
        try:
            scroller = self._scroller()
            if self.tui.store.state.layout.follow:
                return
            height = max(1, int(scroller.size.height))
            top = int(scroller.scroll_offset.y)
            if self._cursor < top:
                scroller.scroll_to(y=self._cursor, animate=False, immediate=True)
            elif self._cursor >= top + height:
                scroller.scroll_to(y=max(0, self._cursor - height + 1), animate=False, immediate=True)
        except Exception:  # pragma: no cover - not mounted yet
            pass

    def action_line_down(self) -> None:
        self.move_by(1)

    def action_line_up(self) -> None:
        self.move_by(-1)

    def action_scroll_top(self) -> None:
        self.move_home()

    def action_scroll_bottom(self) -> None:
        self.move_end()

    def action_page_down(self) -> None:
        self.page(1)

    def action_page_up(self) -> None:
        self.page(-1)

    def action_focus_filter(self) -> None:
        enter_search = getattr(self.tui, "enter_search", None)
        if callable(enter_search):
            enter_search()
        self.query_one("#timeline-filter", TimelineFilterInput).focus()


__all__ = ["EMPTY_TIMELINE_TEXT", "TimelineFilterInput", "TimelinePane"]
