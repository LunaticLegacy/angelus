"""Composer: multi-line task input with slash commands and steer support."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Container
from textual.message import Message
from textual.widgets import Static, TextArea

from ..mode import MODE_INSERT, MODE_NORMAL
from .base import TuiAware

COMPOSER_PLACEHOLDER = "Give an agent a task…  (/ commands)"
COMPOSER_IDLE_HINT = "Enter send · Ctrl+J / Shift+Enter newline · Esc normal · / commands"
COMPOSER_RUNNING_HINT = (
    "running — instruction applies at next safe turn boundary · "
    "Enter steer · Ctrl+J / Shift+Enter newline · Esc normal"
)
COMPOSER_NORMAL_HINT = "NORMAL — press i or a to edit · : ex command · Tab focus"

#: Maximum visible rows of the composer input before it scrolls internally.
MAX_INPUT_ROWS = 8

#: Keys that insert a literal newline instead of submitting the turn.
NEWLINE_KEYS: frozenset[str] = frozenset(
    {"alt+enter", "ctrl+j", "shift+enter", "ctrl+enter"}
)


class ComposerInput(TuiAware, TextArea):
    """The task input; focusing it marks the composer as the active panel.

    Enter submits, while :data:`NEWLINE_KEYS` insert a newline.  The widget
    grows with its content up to :data:`MAX_INPUT_ROWS` rows and then scrolls
    internally so long prompts stay editable.
    """

    class Submitted(Message):
        """Posted when the operator presses Enter in the composer."""

        def __init__(self, input: "ComposerInput", value: str) -> None:
            super().__init__()
            self.input = input
            self.value = value

    def __init__(self) -> None:
        super().__init__(
            id="composer-input",
            placeholder=COMPOSER_PLACEHOLDER,
            soft_wrap=True,
            show_line_numbers=False,
            tab_behavior="focus",
        )
        self._rows = 1

    def on_mount(self) -> None:
        self._fit_height()

    def on_focus(self) -> None:
        self.tui.store.set_focus("composer")

    async def _on_key(self, event: events.Key) -> None:
        app = self.tui
        mode = app.mode.mode
        if event.key == "f1":
            event.stop()
            event.prevent_default()
            app.action_show_help()
            return
        if event.key == "f10":
            event.stop()
            event.prevent_default()
            app.open_command_line(":")
            return
        if mode != MODE_INSERT:
            event.stop()
            event.prevent_default()
            screen = self.screen
            handler = getattr(screen, "handle_key", None)
            if callable(handler):
                await handler(event)
            return
        if event.key in {"escape", "ctrl+["}:
            event.stop()
            event.prevent_default()
            app.mode.feed(event.key)
            app.enter_normal()
            return
        if event.key == "enter":
            event.stop()
            event.prevent_default()
            self.post_message(self.Submitted(self, self.text))
            return
        if event.key in NEWLINE_KEYS:
            event.stop()
            event.prevent_default()
            self.insert("\n")
            return
        if event.key in {"tab", "shift+tab"}:
            event.stop()
            event.prevent_default()
            app.enter_normal()
            screen = self.screen
            action = getattr(
                screen,
                "action_focus_prev_panel" if event.key == "shift+tab" else "action_focus_next_panel",
                None,
            )
            if callable(action):
                action()
            return
        await super()._on_key(event)

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        if event.text_area is self:
            self._fit_height()

    def on_resize(self, event: events.Resize) -> None:
        self._fit_height()

    def _fit_height(self) -> None:
        """Grow up to :data:`MAX_INPUT_ROWS`, then let the text area scroll."""
        try:
            rows = int(self.wrapped_document.height)
        except Exception:  # pragma: no cover - defensive against early access
            rows = len(self.document.lines) if hasattr(self, "document") else 1
        rows = max(1, min(MAX_INPUT_ROWS, rows))
        if rows != self._rows:
            self._rows = rows
            self.styles.height = rows


class Composer(TuiAware, Container):
    """Task composer sitting between the panes and the bottom bar."""

    def __init__(self) -> None:
        super().__init__(id="composer")
        self._hint_key: object = None

    def compose(self) -> ComposeResult:
        yield ComposerInput()
        yield Static("", id="composer-hint", markup=False)

    def on_mount(self) -> None:
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def refresh_from_store(self) -> None:
        state = self.tui.store.state
        running = bool(state.is_running)
        mode = str(self.tui.mode.mode)
        key = (running, bool(state.active_session_id), mode)
        if key == self._hint_key:
            return
        self._hint_key = key
        hint = self.query_one("#composer-hint", Static)
        if mode == MODE_INSERT:
            if running:
                hint.update(Text(COMPOSER_RUNNING_HINT, style="bold yellow"))
                hint.add_class("-running")
            else:
                hint.update(Text(COMPOSER_IDLE_HINT, style="dim"))
                hint.remove_class("-running")
        else:
            # Normal mode still advertises that the composer is ready to
            # receive a turn; only the key that enters Insert changes.
            if running:
                hint.update(
                    Text(
                        "NORMAL · i edit · running — instruction applies at next safe turn boundary · Esc normal",
                        style="dim",
                    )
                )
                hint.remove_class("-running")
            else:
                hint.update(Text(COMPOSER_NORMAL_HINT, style="dim"))
                hint.remove_class("-running")

    async def on_composer_input_submitted(self, event: ComposerInput.Submitted) -> None:
        """Handle Enter: literal text, slash command, steer or new run."""
        event.stop()
        text = (event.value or "").strip()
        if not text:
            return
        event.input.clear()
        app = self.tui
        lower = text.lower()
        if text.startswith("//"):
            # Literal escape: send the text with one leading slash stripped.
            app.spawn(app.send_message(text[1:]))
        elif text.startswith("/"):
            app.execute_command(text)
        elif lower in {":quit", ":exit", ":q"}:
            # `:` is the global command prefix; in the composer, accept the
            # quit spellings as local commands instead of sending them to the
            # model (a message is never a reliable way to exit the TUI).
            app.execute_command("quit")
        elif app.store.state.is_running:
            app.spawn(app.steer(text))
        else:
            app.spawn(app.send_message(text))


__all__ = [
    "COMPOSER_IDLE_HINT",
    "COMPOSER_NORMAL_HINT",
    "COMPOSER_PLACEHOLDER",
    "COMPOSER_RUNNING_HINT",
    "MAX_INPUT_ROWS",
    "NEWLINE_KEYS",
    "Composer",
    "ComposerInput",
]
