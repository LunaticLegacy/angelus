"""``?`` help overlay: keymap plus the nine command groups."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from ..commands import COMMANDS, REQUIRES_BADGE, group_commands
from .base import TuiAware

#: ``(keys, description)`` pairs shown in the help overlay.
KEYMAP: tuple[tuple[str, str], ...] = (
    ("i / a", "Enter Composer Insert mode (Chinese / IME text is welcome)"),
    ("Esc / Ctrl+[", "Return to Normal mode; cancel prefix, count or overlay"),
    ("Enter", "Send / steer in Insert · activate current item in Normal"),
    ("Ctrl+J / Shift+Enter", "Insert a newline in the Composer (Alt+Enter also works)"),
    ("j/k, Up/Down", "Move the item cursor / scroll the focused pane (counts work)"),
    ("gg / G", "Jump to top / bottom; G restores follow-latest in Chat/Activity"),
    ("Ctrl+D / Ctrl+U", "Half-page down / up"),
    ("Ctrl+F / Ctrl+B", "Page down / up"),
    ("v", "Enter Visual mode (select items); v or Esc exits"),
    ("y", "Yank current item; y in Visual copies the selection"),
    (": / F10", "Open the bottom ex command line"),
    ("/ ?", "Search / filter Chat or Activity in the bottom command line"),
    ("n / N", "Repeat search forward / backward"),
    ("Ctrl+w h/j/k/l", "Move focus to the visible pane left / down / up / right"),
    ("Ctrl+w w / o", "Cycle panes / zoom the focused pane"),
    ("[ / ]", "Previous / next tab (Center: Chat/Activity; Inspector: five tabs)"),
    ("Ctrl+C", "Gracefully stop a running session, otherwise quit"),
    ("F1", "This help overlay"),
    (":approvals", "Open the pending MCP approvals overlay"),
    ("Tab / Shift+Tab", "Cycle focus between visible workbench panes"),
)

#: Normal-mode ex commands that are not obvious from the keymap alone.
EXAMPLES: tuple[tuple[str, str], ...] = (
    (":approvals", "Open the pending MCP approval queue"),
    (":approve <id> [--remember]", "Approve one MCP sampling / elicitation request"),
    (":reject <id>", "Reject one pending MCP request"),
    (":new <name>", "Create and switch to a session"),
    (":b <name> / :bn / :bp / :ls", "Switch sessions / list sessions"),
    (":chat / :events", "Switch the center view: Chat ↔ Activity"),
    (":stop / :force-stop", "Stop gracefully / confirm force-stop"),
    (":help / :q", "Help overlay / quit (confirm while running)"),
)

HELP_FOOTER = "Press Esc, q or ? to close."


def build_help_text() -> Text:
    """Render the keymap and every command group as one Rich ``Text``."""
    text = Text()
    text.append("ANGELUS WORKBENCH — HELP\n", style="bold")
    text.append("\nKEYS\n", style="bold cyan")
    key_col = 20
    for keys, description in KEYMAP:
        text.append("  " + keys.ljust(key_col), style="bold")
        text.append(description + "\n")
    text.append("\nEXAMPLES\n", style="bold cyan")
    ex_col = 32
    for usage, description in EXAMPLES:
        text.append("  " + usage.ljust(ex_col), style="bold")
        text.append(description + "\n")
    text.append("\nCOMMANDS\n", style="bold cyan")
    grouped = group_commands([(spec, None) for spec in COMMANDS])
    usage_col = max(len(spec.usage) for spec in COMMANDS) + 2
    for group, items in grouped:
        text.append(f"\n{group.upper()}\n", style="bold underline cyan")
        for spec, _reason in items:
            text.append("  " + spec.usage.ljust(usage_col), style="bold")
            text.append(spec.summary)
            badge = REQUIRES_BADGE[spec.requires]
            if badge:
                text.append(f"  ({badge})", style="dim yellow")
            text.append("\n")
    text.append(f"\n{HELP_FOOTER}\n", style="dim")
    return text


class HelpScreen(TuiAware, ModalScreen[None]):
    """Modal overlay listing the keymap and the command registry."""

    AUTO_FOCUS = "#help-scroll"

    BINDINGS = [
        Binding("escape", "close", "Close", show=False),
        Binding("q", "close", show=False),
        Binding("?", "close", show=False),
        Binding("j", "scroll_down", show=False),
        Binding("k", "scroll_up", show=False),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="help-scroll"):
            yield Static(build_help_text(), id="help-body", markup=False)

    def on_mount(self) -> None:
        self.tui.store.set_help_open(True)
        self.tui.enter_overlay()
        try:
            self.query_one("#help-scroll", VerticalScroll).focus()
        except Exception:  # pragma: no cover - defensive
            pass

    def on_unmount(self) -> None:
        self.tui.store.set_help_open(False)

    def action_close(self) -> None:
        self.dismiss(None)

    def action_scroll_down(self) -> None:
        self.query_one("#help-scroll", VerticalScroll).scroll_relative(y=1, animate=False, immediate=True)

    def action_scroll_up(self) -> None:
        self.query_one("#help-scroll", VerticalScroll).scroll_relative(y=-1, animate=False, immediate=True)


__all__ = ["EXAMPLES", "HELP_FOOTER", "KEYMAP", "HelpScreen", "build_help_text"]
