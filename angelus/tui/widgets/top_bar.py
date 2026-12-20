"""One-line context bar: project, session, run state, tokens, approvals."""

from __future__ import annotations

import time

from rich.text import Text
from textual.widgets import Static

from .base import TuiAware
from .formatting import (
    CONNECTION_STYLES,
    SYMBOL_APPROVAL,
    format_tokens,
    run_indicator,
)


class TopBar(TuiAware, Static):
    """Always-visible header showing the active session context."""

    def __init__(self) -> None:
        super().__init__("", id="top-bar", markup=False)
        self._last_plain: str | None = None
        self._last_spans: list | None = None

    def on_mount(self) -> None:
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def refresh_clock(self) -> None:
        """Re-render so the running timer advances (called by the app tick)."""
        self.refresh_from_store()

    def refresh_from_store(self) -> None:
        text = self.compose_text()
        if text.plain == self._last_plain and list(text.spans) == self._last_spans:
            return
        self._last_plain = text.plain
        self._last_spans = list(text.spans)
        self.update(text)

    def compose_text(self) -> Text:
        """Build the single-line header text from the store snapshot."""
        state = self.tui.store.state
        now = time.time()
        session = state.active_session
        project = "unassigned"
        if session is not None and session.project_path:
            project = session.project_path
        session_name = session.name if session is not None else "no session"
        run_text, run_style = run_indicator(state.run, now)
        total, _, _ = self.tui.store.usage_totals()
        approvals = len(state.approvals)
        connection = state.connection or "connecting"
        connection_style = CONNECTION_STYLES.get(connection, "dim")

        text = Text()
        text.append("▣ Project: ", style="dim")
        text.append(project, style="bold")
        text.append("  ")
        text.append("◧ Session: ", style="dim")
        text.append(session_name, style="bold")
        text.append("  ")
        text.append(run_text, style=run_style)
        text.append("  ")
        text.append(f"tok {format_tokens(total)}", style="dim")
        text.append("  ")
        text.append(
            f"{SYMBOL_APPROVAL} {approvals} approval",
            style="bold yellow" if approvals else "dim",
        )
        text.append("  ")
        text.append("· ", style="dim")
        if state.startup_hint:
            text.append(f"● {state.startup_hint}", style="bold yellow")
        else:
            text.append(connection, style=connection_style)
        return text


__all__ = ["TopBar"]
