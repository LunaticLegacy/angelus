"""Bottom bar: focus-aware key hints on the left, transient toast on the right."""

from __future__ import annotations

from functools import partial

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.timer import Timer
from textual.widgets import Static

from .base import TuiAware

TOAST_SECONDS = 5.0

TOAST_STYLES: dict[str, str] = {
    "error": "bold red",
    "success": "green",
    "info": "cyan",
}


class BottomBar(TuiAware, Horizontal):
    """Dynamic key hints plus a self-expiring toast message."""

    def __init__(self) -> None:
        super().__init__(id="bottom-bar")
        self._timer: Timer | None = None
        self._toast_serial: int = -1
        self._hints_signature: tuple | None = None
        self._toast_signature: tuple[int, str, str] | None = None

    def compose(self) -> ComposeResult:
        yield Static("", id="key-hints", markup=False)
        yield Static("", id="toast", markup=False)

    def on_mount(self) -> None:
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    # ------------------------------------------------------------------ render
    def refresh_from_store(self) -> None:
        state = self.tui.store.state
        hints = self.query_one("#key-hints", Static)
        toast = self.query_one("#toast", Static)
        hint_signature = (
            str(getattr(self.tui.mode, "mode", "normal")),
            state.layout.focus,
            state.layout.center_mode,
            state.is_running,
            state.agent_filter,
            state.text_filter,
            state.layout.follow,
        )
        if hint_signature != self._hints_signature:
            self._hints_signature = hint_signature
            hints.update(self.render_hints())

        toast_state = state.toast
        if toast_state.serial != self._toast_serial:
            self._toast_serial = toast_state.serial
            if self._timer is not None:
                self._timer.stop()
                self._timer = None
            if toast_state.text:
                serial = toast_state.serial
                self._timer = self.set_timer(TOAST_SECONDS, partial(self._expire_toast, serial))
        toast_signature = (toast_state.serial, toast_state.text, toast_state.level)
        if toast_signature != self._toast_signature:
            self._toast_signature = toast_signature
            if toast_state.text:
                style = TOAST_STYLES.get(toast_state.level, "")
                toast.update(Text(toast_state.text, style=style))
            else:
                toast.update(Text(""))

    def _expire_toast(self, serial: int) -> None:
        self._timer = None
        self.tui.store.clear_toast(serial)

    def _mode_label(self) -> str:
        mode = str(getattr(self.tui.mode, "mode", "normal")).upper()
        return f"{mode} │"

    def _base_hints(self) -> str:
        state = self.tui.store.state
        focus = state.layout.focus
        running = state.is_running
        mode = str(getattr(self.tui.mode, "mode", "normal"))
        if mode == "insert":
            if focus == "composer":
                if running:
                    return "Enter steer  Ctrl+J / Shift+Enter newline  Esc normal  Tab focus"
                return "Enter send  Ctrl+J / Shift+Enter newline  Esc normal  Tab focus"
            return "Esc normal"
        if mode == "visual":
            if focus == "rail":
                return "j/k Move  y Copy  v / Esc Exit visual"
            return "j/k Move  y Copy  v / Esc Exit visual  g/G top/bottom"
        if mode == "search":
            return "Type to filter  Enter apply  Esc normal"
        if mode == "command":
            return "Type a command  Enter run  Esc normal"
        if mode == "overlay":
            return "Esc normal"
        if focus == "rail":
            return "j/k Move  Enter Switch  v Visual  y Copy  :new / :b / :bn / :bp"
        if focus == "inspector":
            return "j/k Scroll  [ / ] Tab  Ctrl+w o Zoom"
        if focus == "composer":
            return "i / a Edit  : ex command  Tab focus"
        toggle = "[ / ] Chat" if state.layout.center_mode == "activity" else "[ / ] Activity"
        return (
            f"j/k Move  Enter Detail  v Visual  y Copy  / Search  {toggle}  "
            "G Bottom  Ctrl+C Stop"
        )

    def render_hints(self) -> Text:
        """Styled mode, pane label and mode-specific hints."""
        state = self.tui.store.state
        focus = state.layout.focus
        pane_names = {
            "rail": "Sessions",
            "timeline": (
                "Activity"
                if state.layout.center_mode == "activity"
                else "Chat"
            ),
            "inspector": "Inspector",
            "composer": "Composer",
        }
        pane = pane_names.get(focus, focus.capitalize())
        text = Text()
        text.append(self._mode_label(), style="bold cyan")
        text.append(f" {pane}", style="bold")
        text.append("  ")
        text.append(self._base_hints(), style="dim")

        extras: list[str] = []
        if state.agent_filter:
            extras.append(f"agent @{state.agent_filter}")
        if state.text_filter:
            extras.append(f'filter "{state.text_filter}"')
        if not state.layout.follow:
            extras.append("follow off")
        if state.is_running:
            extras.append("running")
        if state.startup_hint:
            extras.append(f"● {state.startup_hint}")
        if extras:
            text.append("  ")
            text.append("  ".join(extras), style="dim italic")
        if str(getattr(self.tui.mode, "mode", "normal")) == "normal":
            text.append("  : Commands", style="dim")
        return text

    def key_hints(self) -> str:
        """Plain-text form of :meth:`render_hints` (used by tests)."""
        return self.render_hints().plain


__all__ = ["TOAST_SECONDS", "BottomBar"]
