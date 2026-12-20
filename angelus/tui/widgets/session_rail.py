"""Left session rail: list sessions, move with j/k, Enter switches."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.widgets import Static

from .base import TuiAware
from .formatting import session_symbol, truncate


class RailRows(Static):
    """The rendered session rows; forwards clicks to the owning rail."""

    def __init__(self, rail: "SessionRail") -> None:
        super().__init__("", id="rail-rows", markup=False)
        self._rail = rail

    def on_click(self, event: events.Click) -> None:
        event.stop()
        self._rail.click_row(int(event.y))


class SessionRail(TuiAware, Container):
    """Focusable session list (master pane of the workbench)."""

    can_focus = True

    # Modal motions and Enter are dispatched centrally by the Workbench.

    def __init__(self) -> None:
        super().__init__(id="session-rail")
        self._cursor = 0
        self._visual_anchor: int | None = None
        self._sessions: list = []
        self._list_signature: tuple | None = None
        self._render_signature: tuple | None = None

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="rail-scroll"):
            yield RailRows(self)

    def on_mount(self) -> None:
        self.border_title = "Sessions"
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def on_focus(self) -> None:
        self.tui.store.set_focus("rail")
        self._paint()

    def on_blur(self) -> None:
        self._paint()

    # ------------------------------------------------------------------ store
    def refresh_from_store(self) -> None:
        state = self.tui.store.state
        sessions = list(state.sessions)
        list_signature = (
            tuple((session.id, session.name) for session in sessions),
            state.active_session_id,
        )
        if list_signature != self._list_signature:
            self._list_signature = list_signature
            active_index = next(
                (
                    index
                    for index, session in enumerate(sessions)
                    if session.id == state.active_session_id
                ),
                0,
            )
            self._cursor = active_index if sessions else 0
        self._sessions = sessions
        render_signature = (
            tuple((session.id, session.name, session.status) for session in sessions),
            state.active_session_id,
            self._cursor,
            self._visual_anchor,
            self.has_focus,
        )
        if render_signature == self._render_signature:
            return
        self._render_signature = render_signature
        self._paint()

    # ------------------------------------------------------------------ render
    def _row_width(self) -> int:
        width = self.size.width or 30
        return max(10, width - 4)

    def _paint(self) -> None:
        try:
            rows = self.query_one("#rail-rows", RailRows)
        except Exception:  # pragma: no cover - not mounted yet
            return
        if not self._sessions:
            rows.update(Text("No sessions — run :new to create one", style="dim italic"))
            return
        state = self.tui.store.state
        width = self._row_width()
        focused = self.has_focus
        text = Text()
        for index, session in enumerate(self._sessions):
            if index:
                text.append("\n")
            current = session.id == state.active_session_id
            symbol = session_symbol(session.status)
            marker = "▸ " if current else "  "
            name_width = max(4, width - 4)
            name = truncate(session.name or session.id, name_width)
            row = Text()
            row.append(marker, style="bold" if current else "dim")
            row.append(f"{symbol} ", style="green" if session.is_active_run else "dim")
            row.append(name, style="bold" if current else "")
            visual = self._visual_anchor is not None
            selected = visual and min(self._visual_anchor, self._cursor) <= index <= max(self._visual_anchor, self._cursor)
            if selected:
                row.stylize("reverse bold")
            elif index == self._cursor:
                row.stylize("reverse" if focused else "underline")
            text.append_text(row)
        rows.update(text)
        self._scroll_cursor_into_view()

    def _scroll_cursor_into_view(self) -> None:
        try:
            scroller = self.query_one("#rail-scroll", VerticalScroll)
        except Exception:  # pragma: no cover - not mounted yet
            return
        height = max(1, scroller.size.height)
        top = int(scroller.scroll_offset.y)
        cursor = self._cursor
        if cursor < top:
            scroller.scroll_to(y=cursor, animate=False, immediate=True)
        elif cursor >= top + height:
            scroller.scroll_to(y=cursor - height + 1, animate=False, immediate=True)

    # ------------------------------------------------------------------ actions
    @property
    def cursor(self) -> int:
        """Current item cursor index."""
        return self._cursor

    def set_cursor(self, index: int) -> None:
        """Clamp and paint the item cursor."""
        if not self._sessions:
            self._cursor = 0
            return
        target = max(0, min(len(self._sessions) - 1, int(index)))
        if target != self._cursor:
            self._cursor = target
            self._paint()
            self._scroll_cursor_into_view()

    def set_visual_anchor(self, index: int | None) -> None:
        """Set or clear the Visual selection anchor."""
        if index is None:
            self._visual_anchor = None
        elif self._sessions:
            self._visual_anchor = max(0, min(len(self._sessions) - 1, int(index)))
        self._paint()

    def move_by(self, delta: int) -> None:
        self.set_cursor(self._cursor + int(delta))

    def move_home(self) -> None:
        if self._sessions:
            self._cursor = 0
            self._paint()
            self._scroll_cursor_into_view()

    def move_end(self) -> None:
        if self._sessions:
            self._cursor = len(self._sessions) - 1
            self._paint()
            self._scroll_cursor_into_view()

    def page(self, direction: int, *, half: bool = False) -> None:
        try:
            height = max(1, int(self.query_one("#rail-scroll", VerticalScroll).size.height))
        except Exception:  # pragma: no cover - not mounted yet
            height = 10
        step = max(1, height // 2 if half else max(1, height - 1))
        self.move_by(direction * step)

    def yank_text(self, *, visual: bool = False) -> tuple[str, int]:
        """Return the current session or Visual selection for clipboard copy."""
        if not self._sessions:
            return "", 0
        if visual and self._visual_anchor is not None:
            low = min(self._visual_anchor, self._cursor)
            high = max(self._visual_anchor, self._cursor)
            chosen = self._sessions[low : high + 1]
        else:
            chosen = [self._sessions[max(0, min(len(self._sessions) - 1, self._cursor))]]
        lines = [
            f"{session.name} ({session.id})" if session.name and session.name != session.id else session.id
            for session in chosen
        ]
        return "\n".join(lines), len(lines)

    def activate_current(self) -> None:
        """Activate the session under the cursor."""
        self.action_activate()

    def _move(self, delta: int) -> None:
        self.move_by(delta)

    def action_cursor_down(self) -> None:
        self.move_by(1)

    def action_cursor_up(self) -> None:
        self.move_by(-1)

    def action_cursor_home(self) -> None:
        self.move_home()

    def action_cursor_end(self) -> None:
        self.move_end()

    def click_row(self, row: int) -> None:
        if not self._sessions:
            return
        if 0 <= row < len(self._sessions):
            self._cursor = row
            self._paint()
            self.action_activate()

    async def action_activate(self) -> None:
        if not self._sessions:
            return
        index = max(0, min(len(self._sessions) - 1, self._cursor))
        session = self._sessions[index]
        if session.id != self.tui.store.state.active_session_id:
            self.tui.spawn(self.tui.switch_session(session.id))


__all__ = ["RailRows", "SessionRail"]
