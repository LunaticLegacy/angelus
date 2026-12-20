"""``n`` new-session modal."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from .base import TuiAware

NEW_SESSION_PLACEHOLDER = "Session name…"
NEW_SESSION_HINT = "Enter create · Esc cancel"


class NewSessionScreen(TuiAware, ModalScreen[None]):
    """Ask for a session name, then create and switch to it."""

    AUTO_FOCUS = "#new-session-input"

    BINDINGS = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="new-session-container"):
            yield Static("New session", id="new-session-title")
            yield Input(id="new-session-input", placeholder=NEW_SESSION_PLACEHOLDER)
            yield Static(NEW_SESSION_HINT, id="new-session-hint", markup=False)

    def on_mount(self) -> None:
        self.tui.enter_overlay()
        try:
            self.query_one("#new-session-input", Input).focus()
        except Exception:  # pragma: no cover - defensive
            pass

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "new-session-input":
            return
        event.stop()
        name = (event.value or "").strip()
        if not name:
            self.tui.store.toast("session name is required", "error")
            return
        self.dismiss(None)
        self.tui.spawn(self.tui.create_session(name))

    def action_cancel(self) -> None:
        self.dismiss(None)


__all__ = ["NEW_SESSION_HINT", "NEW_SESSION_PLACEHOLDER", "NewSessionScreen"]
