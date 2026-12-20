"""Bottom command line shared by ``:`` ex commands and ``/``/``?`` searches.

The widget is always mounted so the workbench reserves one footer row.  It
is inactive (blank, disabled input) in Normal/Insert mode and becomes active
when the workbench dispatches a command or search action.  Command handling
reuses the framework-free registry in :mod:`angelus.tui.commands`.
"""

from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.widgets import Input, Static

from ..commands import (
    INSPECTOR_TABS,
    CommandError,
    blocked_reason,
    context_from_state,
    filter_commands,
    get_spec,
    resolve_command,
)
from .base import TuiAware

#: Maximum number of completion rows shown above the command line.
MAX_COMPLETIONS = 6


@dataclass(frozen=True)
class CompletionItem:
    """One completion candidate displayed above the command line."""

    label: str
    value: str
    detail: str = ""
    disabled_reason: str | None = None


class CommandInput(Input):
    """Input owned by :class:`CommandLine` with Vim-ish line editing keys."""

    async def _on_key(self, event: events.Key) -> None:
        line = self._command_line()
        if line is not None:
            if event.key in {"escape", "esc", "ctrl+["}:
                event.stop()
                event.prevent_default()
                line.cancel()
                return
            if event.key == "tab":
                event.stop()
                event.prevent_default()
                line.complete()
                return
            if event.key in {"up", "down"}:
                event.stop()
                event.prevent_default()
                line.move_selection(-1 if event.key == "up" else 1)
                return
        await super()._on_key(event)

    def _command_line(self) -> "CommandLine | None":
        node = self.parent
        while node is not None:
            if isinstance(node, CommandLine):
                return node
            node = node.parent
        return None


class CommandLine(TuiAware, Container):
    """Always-present one-row command line with an anchored completion list."""

    can_focus = False

    def __init__(self) -> None:
        super().__init__(id="command-line")
        self.prompt: str = ""
        self._completions: list[CompletionItem] = []
        self._selected = 0
        self._history: list[str] = []
        self._history_index: int | None = None
        self._history_draft = ""
        self._history_value: str | None = None
        self._origin_focus: str | None = None
        self._search_original_filter = ""

    def compose(self) -> ComposeResult:
        yield Static("", id="command-completions", markup=False)
        with Horizontal(id="command-row"):
            yield Static("", id="command-prompt", markup=False)
            yield CommandInput(id="command-input", placeholder="")

    def on_mount(self) -> None:
        self._show_idle()

    # ------------------------------------------------------------------ state
    @property
    def active(self) -> bool:
        return bool(self.prompt)

    @property
    def completions(self) -> list[CompletionItem]:
        return list(self._completions)

    @property
    def selected_completion(self) -> int:
        return self._selected

    @property
    def history(self) -> list[str]:
        return list(self._history)

    @property
    def input(self) -> CommandInput:
        return self.query_one("#command-input", CommandInput)

    # ------------------------------------------------------------------ open/close
    def open(self, prompt: str, *, initial: str = "") -> None:
        """Activate the line for ``:``, ``/`` or ``?`` and focus its input."""
        if prompt not in {":", "/", "?"}:
            return
        if not self.active:
            self._origin_focus = self.tui.store.state.layout.focus
            if prompt in {"/", "?"}:
                self._search_original_filter = self.tui.store.state.text_filter
                # Search targets the current/recent center view.  Focusing
                # it here keeps the store's focus snapshot consistent; Esc
                # restores the saved origin below.
                screen = self.screen
                focus_panel = getattr(screen, "focus_panel", None)
                if self._origin_focus != "timeline" and callable(focus_panel):
                    focus_panel("timeline")
        self.prompt = prompt
        self._selected = 0
        self._history_index = None
        self._history_draft = ""
        self._history_value = None
        if prompt == ":":
            self.tui.enter_command()
        else:
            self.tui.enter_search()
        prompt_widget = self.query_one("#command-prompt", Static)
        prompt_widget.update(prompt)
        prompt_widget.display = True
        input_widget = self.input
        input_widget.display = True
        input_widget.disabled = False
        input_widget.value = initial
        input_widget.cursor_position = len(initial)
        input_widget.focus()
        self._recompute_completions()

    def close(
        self,
        *,
        restore_focus: bool = True,
        restore_filter: bool = False,
        focus_timeline: bool = False,
        force_restore_focus: bool = False,
    ) -> None:
        """Deactivate the line and return to Normal mode."""
        origin = self._origin_focus
        prompt = self.prompt
        self.prompt = ""
        self._origin_focus = None
        self._completions = []
        self._selected = 0
        self._history_index = None
        self._history_draft = ""
        self._history_value = None
        self._show_idle()
        if restore_filter and prompt in {"/", "?"}:
            self.tui.store.set_text_filter(self._search_original_filter)
        self.tui.enter_normal()
        screen = self.screen
        if focus_timeline:
            focus_panel = getattr(screen, "focus_panel", None)
            if callable(focus_panel):
                focus_panel("timeline")
        elif force_restore_focus and origin:
            # Search temporarily focuses the center pane for live preview;
            # Esc must return to the pane that opened the prompt.
            focus_panel = getattr(screen, "focus_panel", None)
            if callable(focus_panel):
                focus_panel(origin)
        elif restore_focus and origin:
            # If a command itself changed focus (for example :inspector),
            # keep that target.  Otherwise return to the pane that opened
            # the command line.
            if self.tui.store.state.layout.focus == origin:
                focus_panel = getattr(screen, "focus_panel", None)
                if callable(focus_panel):
                    focus_panel(origin)

    def cancel(self) -> None:
        """Esc/Ctrl+[: discard input and restore the previous view."""
        if not self.active:
            return
        if self.prompt in {"/", "?"}:
            self.close(restore_focus=True, restore_filter=True, force_restore_focus=True)
        else:
            self.close(restore_focus=True, force_restore_focus=True)

    def _show_idle(self) -> None:
        try:
            prompt_widget = self.query_one("#command-prompt", Static)
            completions = self.query_one("#command-completions", Static)
            input_widget = self.input
        except Exception:  # pragma: no cover - before mount
            return
        prompt_widget.update("")
        prompt_widget.display = False
        input_widget.display = False
        input_widget.disabled = True
        input_widget.value = ""
        completions.update("")
        completions.display = False

    # ------------------------------------------------------------------ input events
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "command-input" or not self.active:
            return
        if self.prompt in {"/", "?"}:
            # Live preview while typing; Enter commits and Esc restores.
            self.tui.store.set_text_filter(event.value)
        if self._history_value is not None and event.value == self._history_value:
            # Programmatic assignment from Up/Down history recall.  Keep the
            # history cursor and the suppressed completion list intact.
            return
        self._history_value = None
        self._history_index = None
        self._recompute_completions()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "command-input":
            return
        event.stop()
        self.submit()

    def submit(self) -> None:
        """Enter: execute an ex command or commit the current search filter."""
        if not self.active:
            return
        raw = self.input.value.strip()
        if self.prompt in {"/", "?"}:
            self.tui.store.set_text_filter(raw)
            self.close(restore_focus=False, focus_timeline=True)
            return
        if not raw:
            self.close(restore_focus=True)
            return

        # Validate before closing so unknown/blocked commands can stay in the
        # command line for editing and display their error in the status bar.
        line = ":" + raw
        try:
            spec = resolve_command(line)
        except CommandError as exc:
            self.tui.store.toast(str(exc), "error")
            return
        if spec is None:
            first = (raw.split() or ["?"])[0]
            self.tui.store.toast(f"unknown command: {first} — try :help", "error")
            return
        reason = blocked_reason(spec, context_from_state(self.tui.store.state))
        if reason:
            self.tui.store.toast(reason, "error")
            return
        if not self._history or self._history[-1] != raw:
            self._history.append(raw)
        self.close(restore_focus=True)
        self.tui.execute_command(line)

    # ------------------------------------------------------------------ completions
    def _recompute_completions(self) -> None:
        if not self.active or self.prompt != ":":
            self._completions = []
            self._selected = 0
            self._render_completions()
            return
        raw = self.input.value
        self._completions = self._build_completions(raw)
        if self._completions:
            self._selected = max(0, min(self._selected, len(self._completions) - 1))
        else:
            self._selected = 0
        self._render_completions()

    def _build_completions(self, raw: str) -> list[CompletionItem]:
        stripped = raw.strip()
        if not stripped:
            items = filter_commands("", ctx=context_from_state(self.tui.store.state))
            return [
                CompletionItem(
                    label=spec.usage,
                    value=spec.name + (" " if spec.usage != spec.name else ""),
                    detail=spec.summary,
                    disabled_reason=reason,
                )
                for spec, reason in items[:MAX_COMPLETIONS]
            ]

        tokens = stripped.split()
        first = tokens[0].lower()
        prefix = stripped[: len(stripped) - len(tokens[-1])] if tokens else ""
        arg_candidates = self._argument_candidates(first, tokens)
        if arg_candidates is not None:
            partial = "" if raw.endswith(" ") else tokens[-1]
            matches = [candidate for candidate in arg_candidates if candidate.lower().startswith(partial.lower())]
            return [
                CompletionItem(
                    label=candidate,
                    value=prefix + candidate,
                    detail="argument",
                )
                for candidate in matches[:MAX_COMPLETIONS]
            ]

        items = filter_commands(stripped, ctx=context_from_state(self.tui.store.state))
        return [
            CompletionItem(
                label=spec.usage,
                value=spec.name + (" " if spec.usage != spec.name else ""),
                detail=spec.summary,
                disabled_reason=reason,
            )
            for spec, reason in items[:MAX_COMPLETIONS]
        ]

    def _argument_candidates(self, first: str, tokens: list[str]) -> list[str] | None:
        """Return candidates when the cursor is completing a known argument."""
        if len(tokens) < 2 and not self.input.value.endswith(" "):
            return None
        spec = get_spec(first)
        if spec is None:
            return None
        if first == "tab":
            return list(INSPECTOR_TABS)
        if first in {"switch", "b", "delete"}:
            sessions = self.tui.store.state.sessions
            return [session.id for session in sessions] + [
                session.name for session in sessions if session.name
            ]
        if first == "agent":
            return list(self.tui.store.agent_names())
        if first in {"approve", "reject"}:
            return [
                str(approval.get("id"))
                for approval in self.tui.store.state.approvals
                if approval.get("id")
            ]
        return None

    def complete(self) -> None:
        """Tab: fill the selected completion candidate."""
        if not self._completions:
            return
        item = self._completions[self._selected]
        if item.disabled_reason:
            self.tui.store.toast(item.disabled_reason, "error")
            return
        self.input.value = item.value
        self.input.cursor_position = len(item.value)
        self._selected = 0
        self._recompute_completions()

    def move_selection(self, delta: int) -> None:
        """Up/Down: cycle completions, or browse command history when closed."""
        if self._completions:
            self._selected = (self._selected + delta) % len(self._completions)
            self._render_completions()
            return
        if self.prompt != ":" or not self._history:
            return
        if self._history_index is None:
            self._history_draft = self.input.value
            self._history_index = len(self._history)
        self._history_index = max(0, min(len(self._history), self._history_index + delta))
        if self._history_index == len(self._history):
            value = self._history_draft
            self._history_index = None
            self._history_value = None
        else:
            value = self._history[self._history_index]
            self._history_value = value
        # Suppress completions while walking history so the next Up/Down
        # stays in history even when the recalled command has candidates.
        self.input.value = value
        self.input.cursor_position = len(value)
        if self._history_index is None:
            self._recompute_completions()
        else:
            # Suppress completions while walking history so the next Up/Down
            # stays in history even when the recalled command has candidates.
            self._completions = []
            self._render_completions()

    def _render_completions(self) -> None:
        try:
            panel = self.query_one("#command-completions", Static)
        except Exception:  # pragma: no cover - before mount
            return
        if not self.active or self.prompt != ":" or not self._completions:
            panel.update("")
            panel.display = False
            return
        panel.display = True
        text = Text()
        for index, item in enumerate(self._completions):
            if index:
                text.append("\n")
            marker = "▸ " if index == self._selected else "  "
            label = item.label
            if item.disabled_reason:
                label = f"{label}  ({item.disabled_reason})"
            row = Text(marker + label, style="dim" if item.disabled_reason else "")
            if index == self._selected:
                row.stylize("reverse")
            text.append_text(row)
        panel.update(text)


__all__ = ["CommandInput", "CommandLine", "CompletionItem", "MAX_COMPLETIONS"]
