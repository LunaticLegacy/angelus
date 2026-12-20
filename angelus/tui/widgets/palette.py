"""``:`` command palette modal: grouped, fuzzy-filtered command picker."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from ..commands import (
    GROUP_ORDER,
    REQUIRES_BADGE,
    CommandError,
    CommandSpec,
    blocked_reason,
    context_from_state,
    execute_command,
    filter_commands,
    group_commands,
    resolve_command,
)
from .base import TuiAware
from .formatting import truncate

PALETTE_PLACEHOLDER = "Type a command…  (Enter run · Tab complete · Ctrl+H group · Esc close)"


class PaletteInput(Input):
    """Palette query input.

    ``j``/``k`` move the selection while the query is empty; once the user has
    typed something every printable key (including ``j``/``k``) is text.
    """

    async def _on_key(self, event: events.Key) -> None:
        if not self.value and event.key in ("j", "k"):
            event.stop()
            event.prevent_default()
            screen = self.screen
            if isinstance(screen, CommandPalette):
                screen.action_move(1 if event.key == "j" else -1)
            return
        await super()._on_key(event)


class CommandPalette(TuiAware, ModalScreen[None]):
    """Modal command palette covering all nine command groups."""

    BINDINGS = [
        Binding("escape", "close", "Close", show=False),
        Binding("up", "move_up", show=False),
        Binding("down", "move_down", show=False),
        Binding("tab", "complete", show=False),
        Binding("ctrl+h", "cycle_group", show=False),
        Binding("enter", "run_selected", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._group_filter: str | None = None
        self._selected = 0
        self._items: list[tuple[CommandSpec, str | None]] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="palette-container"):
            yield PaletteInput(id="palette-input", placeholder=PALETTE_PLACEHOLDER)
            with VerticalScroll(id="palette-results"):
                yield Static("", id="palette-body", markup=False)

    def on_mount(self) -> None:
        self.tui.store.set_palette_open(True)
        self.tui.enter_command()
        self._input = self.query_one("#palette-input", PaletteInput)
        self._input.focus()
        self._build()

    def on_unmount(self) -> None:
        self.tui.store.set_palette_open(False)

    # ------------------------------------------------------------------ layout
    def _usable_width(self) -> int:
        try:
            screen_width = int(self.app.size.width)
        except Exception:  # pragma: no cover - defensive
            screen_width = 100
        if screen_width <= 0:
            screen_width = 100
        panel = min(124, max(56, int(screen_width * 0.92)))
        return max(40, panel - 6)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        body = self.query_one("#palette-body", Static)
        ctx = context_from_state(self.tui.store.state)
        query = self._input.value.strip()
        items = filter_commands(query, composer_only=False, ctx=ctx)
        if self._group_filter is not None:
            items = [(spec, reason) for spec, reason in items if spec.group == self._group_filter]
        self._items = items
        if not items:
            self._selected = 0
            body.update(Text("No matching commands.", style="dim italic"))
            return
        self._selected = max(0, min(self._selected, len(items) - 1))
        usable = self._usable_width()
        usage_col = min(34, max(len(spec.usage) for spec, _ in items) + 2)
        badge_col = max(
            (len(REQUIRES_BADGE[spec.requires]) for spec, reason in items if reason),
            default=0,
        ) + 2
        summary_max = max(10, usable - 2 - usage_col - 2 - badge_col)

        lines: list[Text] = []
        selected_line = 0
        flat_index = 0
        for group, group_items in group_commands(items):
            lines.append(Text(group.upper(), style="bold underline cyan"))
            for spec, reason in group_items:
                disabled = reason is not None
                row = Text("  ")
                row.append(spec.usage.ljust(usage_col), style="dim" if disabled else "bold cyan")
                row.append("  ")
                row.append(
                    truncate(spec.summary, summary_max).ljust(summary_max),
                    style="dim" if disabled else "",
                )
                if disabled:
                    row.append("  ")
                    row.append(REQUIRES_BADGE[spec.requires], style="dim yellow")
                if flat_index == self._selected:
                    selected_line = len(lines)
                    row.stylize("reverse")
                lines.append(row)
                flat_index += 1

        text = Text()
        for index, line in enumerate(lines):
            if index:
                text.append("\n")
            text.append_text(line)
        body.update(text)
        self._ensure_visible(selected_line)

    def _ensure_visible(self, line: int) -> None:
        try:
            scroller = self.query_one("#palette-results", VerticalScroll)
        except Exception:  # pragma: no cover - not mounted yet
            return
        height = max(1, scroller.size.height or 10)
        top = int(scroller.scroll_offset.y)
        if line < top:
            scroller.scroll_to(y=line, animate=False, immediate=True)
        elif line >= top + height:
            scroller.scroll_to(y=line - height + 1, animate=False, immediate=True)

    # ------------------------------------------------------------------ events
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "palette-input":
            return
        self._selected = 0
        self._build()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "palette-input":
            return
        event.stop()
        self._execute()

    # ------------------------------------------------------------------ actions
    def action_move(self, delta: int) -> None:
        if not self._items:
            return
        self._selected = max(0, min(len(self._items) - 1, self._selected + delta))
        self._build()

    def action_move_up(self) -> None:
        self.action_move(-1)

    def action_move_down(self) -> None:
        self.action_move(1)

    def action_complete(self) -> None:
        """Tab: copy the selected command name into the input."""
        if not self._items:
            return
        spec = self._items[self._selected][0]
        value = spec.name
        if spec.usage != spec.name:
            value += " "
        self._input.value = value
        self._input.cursor_position = len(value)
        self._selected = 0
        self._build()

    def action_cycle_group(self) -> None:
        """Ctrl+H: cycle the group filter through all groups."""
        cycle: list[str | None] = [None, *GROUP_ORDER]
        try:
            index = cycle.index(self._group_filter)
        except ValueError:
            index = 0
        self._group_filter = cycle[(index + 1) % len(cycle)]
        self._selected = 0
        if self._group_filter is None:
            self._input.placeholder = PALETTE_PLACEHOLDER
        else:
            self._input.placeholder = (
                f"Group: {self._group_filter} · type to filter · Ctrl+H next group"
            )
        self._build()

    def action_close(self) -> None:
        self.dismiss(None)

    def action_run_selected(self) -> None:
        self._execute()

    def _execute(self) -> None:
        value = self._input.value.strip()
        selected: CommandSpec | None = None
        if self._items and 0 <= self._selected < len(self._items):
            selected = self._items[self._selected][0]
        resolved_value = resolve_command(value) if value else None
        if resolved_value is not None and (selected is None or resolved_value.name == selected.name):
            line = value
            chosen: CommandSpec = resolved_value
        elif selected is not None:
            line = selected.name
            chosen = selected
        elif resolved_value is not None:
            line = value
            chosen = resolved_value
        else:
            first = (value.split() or ["?"])[0]
            self.tui.store.toast(f"unknown command: {first} — try :help", "error")
            return
        ctx = context_from_state(self.tui.store.state)
        reason = blocked_reason(chosen, ctx)
        if reason:
            self.tui.store.toast(reason, "error")
            return
        app = self.app
        self.dismiss(None)

        def _run_line() -> None:
            try:
                message = execute_command(app, line)
            except CommandError as exc:
                app.store.toast(str(exc), "error")
                return
            if message:
                app.store.toast(message, "info")

        # Run command handlers outside the palette's message-pump context.
        # Textual binds modal result callbacks to the active message pump;
        # if a command pushes a new modal synchronously while the palette is
        # still active, that callback would be queued on the unmounted palette.
        app.call_next(_run_line)


__all__ = ["PALETTE_PLACEHOLDER", "CommandPalette", "PaletteInput"]
