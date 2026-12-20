"""Right-hand inspector: Plan / Agents / Trace / Usage / Notes tabs."""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.widgets import Static

from ..commands import INSPECTOR_TABS
from .base import TuiAware
from .formatting import format_tokens, inspector_tab_label

PLAN_EMPTY_TEXT = "No plan loaded yet."
AGENTS_EMPTY_TEXT = "No agents in this view."
TRACE_PLACEHOLDER_TEXT = "Trace inspector arrives in M3."
NOTES_PLACEHOLDER_TEXT = "Session notes arrive in M2."
USAGE_EMPTY_TEXT = "No usage recorded yet.\nUsage arrives live in M2."
USAGE_LIVE_NOTE = "Usage arrives live in M2."
NO_SESSION_TEXT = "No session selected."


class TabButton(Static):
    """Clickable inspector tab label."""

    def __init__(self, tab_key: str) -> None:
        super().__init__(inspector_tab_label(tab_key), id=f"tab-{tab_key}", classes="tab-button")
        self.tab_key = tab_key

    def on_click(self, event: events.Click) -> None:
        event.stop()
        pane = self.parent
        while pane is not None and not isinstance(pane, InspectorPane):
            pane = pane.parent
        if isinstance(pane, InspectorPane):
            pane.select_tab(self.tab_key)


class InspectorPane(TuiAware, Container):
    """Inspector pane with five tabs driven by ``store.state.layout``."""

    can_focus = True

    def __init__(self) -> None:
        super().__init__(id="inspector-pane")
        self._signature: tuple | None = None
        self._tabs_signature: str | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="inspector-tabs"):
            for tab_key in INSPECTOR_TABS:
                yield TabButton(tab_key)
        with VerticalScroll(id="inspector-scroll"):
            yield Static("", id="inspector-body", markup=False)

    def on_mount(self) -> None:
        self.border_title = "Inspector"
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def on_focus(self) -> None:
        self.tui.store.set_focus("inspector")

    # ------------------------------------------------------------------ tabs
    def select_tab(self, tab_key: str) -> None:
        """Switch the inspector tab (clicked header or command)."""
        if tab_key in INSPECTOR_TABS:
            self.tui.store.set_inspector_tab(tab_key)

    def _update_tabs(self, active: str) -> None:
        if active == self._tabs_signature:
            return
        self._tabs_signature = active
        for tab_key in INSPECTOR_TABS:
            try:
                button = self.query_one(f"#tab-{tab_key}", TabButton)
            except Exception:  # pragma: no cover - not mounted yet
                continue
            button.set_class(tab_key == active, "-active")

    # ------------------------------------------------------------------ store
    def refresh_from_store(self) -> None:
        store = self.tui.store
        state = store.state
        active = state.layout.inspector_tab
        self._update_tabs(active)
        agents = tuple(store.agent_names())
        totals = store.usage_totals()
        signature = (
            state.active_session_id,
            active,
            agents,
            totals,
            id(state.messages),
            len(state.messages),
            id(state.timeline),
            len(state.timeline),
        )
        if signature == self._signature:
            return
        self._signature = signature
        body = self._body_text(active, agents, totals, has_session=bool(state.active_session_id))
        try:
            self.query_one("#inspector-body", Static).update(body)
        except Exception:  # pragma: no cover - not mounted yet
            pass

    def _body_text(
        self,
        tab: str,
        agents: tuple[str, ...],
        totals: tuple[float | None, float | None, float | None],
        *,
        has_session: bool,
    ) -> Text:
        if not has_session:
            return Text(NO_SESSION_TEXT, style="dim")
        if tab == "plan":
            return Text(PLAN_EMPTY_TEXT, style="dim")
        if tab == "agents":
            if not agents:
                return Text(AGENTS_EMPTY_TEXT, style="dim")
            text = Text()
            for index, name in enumerate(agents):
                if index:
                    text.append("\n")
                text.append("◆ ", style="bold")
                text.append(name)
            return text
        if tab == "usage":
            total, input_tokens, output_tokens = totals
            if total is None:
                return Text(USAGE_EMPTY_TEXT, style="dim")
            text = Text()
            text.append("tokens  ", style="dim")
            text.append(format_tokens(total), style="bold")
            if input_tokens is not None or output_tokens is not None:
                text.append("\n")
                text.append("input ", style="dim")
                text.append(format_tokens(input_tokens))
                text.append("  ·  output ", style="dim")
                text.append(format_tokens(output_tokens))
            text.append("\n")
            text.append(USAGE_LIVE_NOTE, style="dim")
            return text
        if tab == "trace":
            return Text(TRACE_PLACEHOLDER_TEXT, style="dim")
        if tab == "notes":
            return Text(NOTES_PLACEHOLDER_TEXT, style="dim")
        return Text("", style="dim")


__all__ = [
    "AGENTS_EMPTY_TEXT",
    "NO_SESSION_TEXT",
    "NOTES_PLACEHOLDER_TEXT",
    "PLAN_EMPTY_TEXT",
    "TRACE_PLACEHOLDER_TEXT",
    "USAGE_EMPTY_TEXT",
    "InspectorPane",
    "TabButton",
]
