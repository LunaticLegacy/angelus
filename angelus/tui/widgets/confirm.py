"""Small confirmation and detail overlays used by the modal workbench."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from .base import TuiAware


class ConfirmScreen(TuiAware, ModalScreen[bool]):
    """A focused yes/no confirmation overlay for destructive actions."""

    AUTO_FOCUS = "#confirm-container"

    BINDINGS = [
        Binding("y", "confirm", "Confirm", show=False),
        Binding("enter", "confirm", "Confirm", show=False),
        Binding("n", "cancel", "Cancel", show=False),
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        self._title = title
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-container"):
            yield Static(self._title, id="confirm-title", markup=False)
            yield Static(self._message, id="confirm-message", markup=False)
            yield Static("y / Enter confirm · n / Esc cancel", id="confirm-hint", markup=False)

    def on_mount(self) -> None:
        try:
            self.query_one("#confirm-container").focus()
        except Exception:  # pragma: no cover - defensive
            pass

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)


class ItemDetailScreen(TuiAware, ModalScreen[None]):
    """Read-only detail view for a chat row or activity event."""

    AUTO_FOCUS = "#detail-scroll"

    BINDINGS = [
        Binding("escape", "close", "Close", show=False),
        Binding("q", "close", "Close", show=False),
        Binding("j", "scroll_down", "Down", show=False),
        Binding("k", "scroll_up", "Up", show=False),
        Binding("down", "scroll_down", "Down", show=False),
        Binding("up", "scroll_up", "Up", show=False),
    ]

    def __init__(self, title: str, body: str) -> None:
        super().__init__()
        self._title = title
        self._body = body

    def compose(self) -> ComposeResult:
        with Vertical(id="detail-container"):
            yield Static(self._title, id="detail-title", markup=False)
            with VerticalScroll(id="detail-scroll"):
                yield Static(self._body, id="detail-body", markup=False)
            yield Static("j/k scroll · Esc / q close", id="detail-hint", markup=False)

    def on_mount(self) -> None:
        try:
            self.query_one("#detail-scroll", VerticalScroll).focus()
        except Exception:  # pragma: no cover - defensive
            pass

    def action_close(self) -> None:
        self.dismiss(None)

    def action_scroll_down(self) -> None:
        self.query_one("#detail-scroll", VerticalScroll).scroll_relative(
            y=1, animate=False, immediate=True
        )

    def action_scroll_up(self) -> None:
        self.query_one("#detail-scroll", VerticalScroll).scroll_relative(
            y=-1, animate=False, immediate=True
        )


__all__ = ["ConfirmScreen", "ItemDetailScreen"]
