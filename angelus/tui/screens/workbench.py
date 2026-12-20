"""S1 Workbench screen: top bar, rail, timeline, inspector, composer, keybar."""

from __future__ import annotations

from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import TextArea

from ..commands import INSPECTOR_TABS
from ..mode import MODE_INSERT, MODE_NORMAL, MODE_SEARCH, MODE_VISUAL, KeyResult
from ..navigation import resolve_window_target
from ..widgets.base import TuiAware
from ..widgets.bottom_bar import BottomBar
from ..widgets.chat import ChatPane
from ..widgets.composer import Composer
from ..widgets.command_line import CommandInput, CommandLine
from ..widgets.inspector import InspectorPane
from ..widgets.session_rail import SessionRail
from ..widgets.timeline import TimelinePane
from ..widgets.top_bar import TopBar

#: Focus cycle order across the four workbench panels.
PANEL_ORDER: tuple[str, ...] = ("rail", "timeline", "inspector", "composer")

#: Selector of the widget that receives focus for each panel name.
PANEL_SELECTORS: dict[str, str] = {
    "rail": "#session-rail",
    # The center panel's concrete widget depends on layout.center_mode:
    # chat (default) or activity (event timeline).
    "timeline": "#chat-pane",
    "inspector": "#inspector-pane",
    "composer": "#composer-input",
}

#: Selector of the event-timeline pane shown in activity mode.
ACTIVITY_SELECTOR = "#timeline-pane"

#: Actions that stay active while a text input has focus (Tab navigation).
TYPING_SAFE_ACTIONS: frozenset[str] = frozenset(
    {"focus_next_panel", "focus_prev_panel", "command_palette"}
)

#: Breakpoints (terminal width in cells).
NARROW_WIDTH = 100
MINIMAL_WIDTH = 70


class WorkbenchScreen(TuiAware, Screen):
    """Daily main workbench screen."""

    AUTO_FOCUS = "#chat-pane"

    # All Normal/Visual keys go through ``on_key`` and ModeController.  The
    # Workbench is intentionally free of single-key bindings so Space stays
    # unbound in Normal and no app action leaks into a text input.
    BINDINGS: list[Binding] = []

    def __init__(self) -> None:
        super().__init__()
        self._narrow = False
        self._minimal = False
        self._unsub = None
        self._visual_origin: str | None = None
        self._layout_signature: tuple | None = None
        self._last_main_focus = "timeline"

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield TopBar()
        with Horizontal(id="main"):
            yield SessionRail()
            yield ChatPane()
            yield TimelinePane()
            yield InspectorPane()
        yield Composer()
        yield BottomBar()
        yield CommandLine()

    def on_mount(self) -> None:
        self._unsub = self.tui.store.subscribe(self.apply_layout)
        self._apply_width(self.app.size.width or self.size.width)
        self.apply_layout()
        self.focus_panel("timeline")
        self.tui.enter_normal()

    def on_unmount(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    def on_resize(self, event: events.Resize) -> None:
        self._apply_width(event.size.width)

    def _apply_width(self, width: int) -> None:
        if width <= 0:
            return
        narrow = width < NARROW_WIDTH
        minimal = width < MINIMAL_WIDTH
        self._narrow = narrow
        self._minimal = minimal
        self.set_class(narrow, "narrow")
        self.set_class(minimal, "minimal")
        self.tui.store.set_narrow_mode(narrow)
        self._ensure_focus_visible()

    def apply_layout(self) -> None:
        """Mirror store layout flags (zoom / rail / narrow) onto CSS classes."""
        layout = self.tui.store.state.layout
        mode = str(self.tui.mode.mode)
        signature = (
            bool(layout.zoom),
            bool(layout.rail_visible),
            layout.center_mode,
            layout.focus,
            self._narrow,
            self._minimal,
            mode,
        )
        if signature == self._layout_signature:
            return
        self._layout_signature = signature
        self.set_class(bool(layout.zoom), "zoomed")
        self.set_class(not layout.rail_visible, "rail-hidden")
        self.set_class(layout.center_mode == "activity", "activity-mode")
        self.set_class(self._narrow, "narrow")
        self.set_class(self._minimal, "minimal")
        self.set_class(mode == MODE_VISUAL, "visual-mode")
        self.set_class(mode == MODE_INSERT, "insert-mode")
        self.set_class(mode == MODE_SEARCH, "search-mode")
        self._ensure_focus_visible()
        focus = self.tui.store.state.layout.focus
        if focus in {"rail", "timeline", "inspector"} and self._panel_visible(focus):
            self._last_main_focus = focus

    # ------------------------------------------------------------------ focus
    def _panel_visible(self, name: str) -> bool:
        layout = self.tui.store.state.layout
        if name == "rail":
            return bool(layout.rail_visible) and not layout.zoom and not self._minimal
        if name == "inspector":
            return not layout.zoom and not self._narrow
        return True

    def _panel_widget(self, name: str):
        if name == "timeline":
            activity = self.tui.store.state.layout.center_mode == "activity"
            selector = ACTIVITY_SELECTOR if activity else PANEL_SELECTORS["timeline"]
        else:
            selector = PANEL_SELECTORS.get(name)
        if selector is None:
            return None
        try:
            return self.query_one(selector)
        except Exception:  # pragma: no cover - not mounted yet
            return None

    def focus_panel(self, name: str) -> bool:
        """Focus one of the four workbench panels by name.

        Programmatic panel focus (commands, Tab, Ctrl+w) lands in Normal
        mode.  Entering Composer Insert happens explicitly via ``i``/``a``
        or by focusing the composer widget directly.
        """
        if name in PANEL_ORDER and not self._panel_visible(name):
            return False
        widget = self._panel_widget(name)
        if widget is None:
            return False
        if self.tui.mode.mode == MODE_INSERT:
            self.tui.enter_normal()
        try:
            widget.focus()
        except Exception:  # pragma: no cover - defensive
            return False
        self.tui.store.set_focus(name)
        return True

    def _ensure_focus_visible(self) -> None:
        layout = self.tui.store.state.layout
        if layout.focus in PANEL_ORDER and not self._panel_visible(layout.focus):
            self.focus_panel("timeline")

    def _cycle_focus(self, delta: int) -> None:
        panels = [name for name in PANEL_ORDER if self._panel_visible(name)]
        if not panels:
            return
        current = self.tui.store.state.layout.focus
        if current in panels:
            index = panels.index(current)
            target = panels[(index + delta) % len(panels)]
        else:
            target = panels[0] if delta > 0 else panels[-1]
        self.focus_panel(target)

    def action_focus_next_panel(self) -> None:
        self._cycle_focus(1)

    def action_focus_prev_panel(self) -> None:
        self._cycle_focus(-1)

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Never let single-key bindings steal typing from a focused input."""
        if isinstance(self.app.focused, TextArea) and action not in TYPING_SAFE_ACTIONS:
            return False
        return True

    # ------------------------------------------------------------------ modal key dispatch
    @staticmethod
    def _normalize_key(key: str) -> str:
        """Map Textual's named punctuation keys to Vim characters."""
        aliases = {
            "colon": ":",
            "slash": "/",
            "question_mark": "?",
            "esc": "escape",
            "left_square_bracket": "[",
            "right_square_bracket": "]",
        }
        return aliases.get(key, key)

    async def handle_key(self, event: events.Key) -> None:
        """Feed one non-Insert key into the modal controller and dispatch it."""
        if isinstance(self.app.focused, CommandInput):
            return
        key = self._normalize_key(event.key)
        if key == "tab":
            event.stop()
            event.prevent_default()
            self.action_focus_next_panel()
            return
        if key == "shift+tab":
            event.stop()
            event.prevent_default()
            self.action_focus_prev_panel()
            return
        if key == "f10":
            event.stop()
            event.prevent_default()
            self.open_command_line(":")
            return
        result = self.tui.mode.feed(key)
        mode = self.tui.mode.mode
        if mode in {MODE_NORMAL, MODE_VISUAL} or result is not None:
            event.stop()
            event.prevent_default()
        if result is not None:
            await self.dispatch_key(result)

    async def on_key(self, event: events.Key) -> None:
        await self.handle_key(event)

    async def dispatch_key(self, result: KeyResult) -> None:
        """Dispatch one resolved modal action against the focused panel."""
        action = result.action
        mode = str(self.tui.mode.mode)
        if action == "insert":
            # ``mode.feed('i'/'a')`` has already switched to Insert.  Reset
            # briefly so focus_panel() does not bounce back to Normal, then
            # focus the composer and re-enter Insert explicitly.
            self.tui.enter_normal()
            self.focus_panel("composer")
            self.tui.enter_insert()
        elif action == "exit_insert":
            self.tui.enter_normal()
        elif action == "command":
            self.open_command_line(":")
        elif action in {"search_forward", "search_backward"}:
            self.open_command_line("/" if action == "search_forward" else "?")
        elif action == "search_next":
            await self._move("move_down", result.count)
        elif action == "search_prev":
            await self._move("move_up", result.count)
        elif action == "toggle_center":
            self.action_toggle_center_mode()
        elif action == "visual":
            self._enter_visual()
        elif action in {"exit_visual", "cancel"}:
            self._leave_visual()
            if mode == MODE_VISUAL:
                self.tui.enter_normal()
        elif action == "yank":
            self._yank(visual=(mode == MODE_VISUAL))
            if mode == MODE_VISUAL:
                self._leave_visual()
                self.tui.enter_normal()
        elif action in {
            "move_down", "move_up", "half_down", "half_up",
            "page_down", "page_up", "move_top", "move_bottom",
        }:
            await self._move(action, result.count)
        elif action == "activate":
            await self._activate()
        elif action == "window":
            self._handle_window(str(result.argument or ""))
        elif action in {"tab_next", "tab_prev", "tab_select"}:
            self._handle_tab(action, result.argument, result.count)
        elif action == "help":
            self.tui.action_show_help()
        elif action == "stop":
            self.tui.spawn(self.tui.action_help_quit())

    def open_command_line(self, prompt: str) -> None:
        """Open the shared bottom command line for ``:``, ``/`` or ``?``."""
        try:
            self.query_one(CommandLine).open(prompt)
        except Exception:  # pragma: no cover - not mounted yet
            self.tui.enter_normal()

    # ------------------------------------------------------------------ panel motions
    def _start_search(self, *, forward: bool = True) -> None:
        self.open_command_line("/" if forward else "?")

    def _center_pane(self):
        if self.tui.store.state.layout.center_mode == "activity":
            return self.query_one(TimelinePane)
        return self.query_one(ChatPane)

    def _enter_visual(self) -> None:
        focus = self.tui.store.state.layout.focus
        if focus not in {"rail", "timeline"}:
            self.tui.store.toast(
                "Visual selection is available in the rail, Chat and Activity.", "info"
            )
            return
        if focus == "rail":
            pane = self.query_one(SessionRail)
        else:
            pane = self._center_pane()
        self.tui.enter_visual()
        setter = getattr(pane, "set_visual_anchor", None)
        if callable(setter):
            setter(pane.cursor)
        self._visual_origin = focus

    def _leave_visual(self) -> None:
        for pane in (
            self.query_one(SessionRail),
            self.query_one(ChatPane),
            self.query_one(TimelinePane),
        ):
            setter = getattr(pane, "set_visual_anchor", None)
            if callable(setter):
                setter(None)
        self._visual_origin = None

    def _yank(self, *, visual: bool = False) -> None:
        focus = self.tui.store.state.layout.focus
        if focus == "rail":
            pane = self.query_one(SessionRail)
        elif focus == "timeline":
            pane = self._center_pane()
        else:
            self.tui.store.toast("Nothing to copy in this pane.", "info")
            return
        text, count = pane.yank_text(visual=visual)
        if not text or count <= 0:
            self.tui.store.toast("Nothing to copy.", "info")
            return
        try:
            self.tui.copy_to_clipboard(text)
        except Exception as exc:  # pragma: no cover - headless terminals may lack OSC52
            self.tui.store.toast(f"clipboard unavailable: {exc}", "error")
            return
        noun = "item" if count == 1 else "items"
        self.tui.store.toast(f"copied {count} {noun}", "success")

    async def _move(self, action: str, count: int) -> None:
        focus = self.tui.store.state.layout.focus
        follower = bool(self.tui.store.state.layout.follow)
        if focus == "composer":
            return
        if focus == "inspector":
            try:
                scroller = self.query_one("#inspector-scroll")
            except Exception:  # pragma: no cover
                return
            if action == "move_top":
                scroller.scroll_home(animate=False, immediate=True)
            elif action == "move_bottom":
                scroller.scroll_end(animate=False, immediate=True)
            elif action in {"page_down", "half_down"}:
                scroller.scroll_page_down(animate=False)
            elif action in {"page_up", "half_up"}:
                scroller.scroll_page_up(animate=False)
            elif action == "move_down":
                scroller.scroll_relative(y=count, animate=False, immediate=True)
            elif action == "move_up":
                scroller.scroll_relative(y=-count, animate=False, immediate=True)
            return

        pane = self.query_one(SessionRail) if focus == "rail" else self._center_pane()
        if action in {"move_up", "half_up", "page_up", "move_top"} and follower and focus == "timeline":
            self.tui.store.set_follow(False)
            follower = False
        if action == "move_down":
            pane.move_by(count)
        elif action == "move_up":
            pane.move_by(-count)
        elif action == "half_down":
            pane.page(1, half=True)
        elif action == "half_up":
            pane.page(-1, half=True)
        elif action == "page_down":
            pane.page(1, half=False)
        elif action == "page_up":
            pane.page(-1, half=False)
        elif action == "move_top":
            pane.move_home()
        elif action == "move_bottom":
            if focus == "timeline" and self.tui.store.state.layout.follow:
                latest = getattr(pane, "scroll_to_latest", None)
                if callable(latest):
                    latest()
                else:
                    pane.move_end()
            elif focus == "timeline":
                self.tui.store.set_follow(True)
            else:
                pane.move_end()

    async def _activate(self) -> None:
        focus = self.tui.store.state.layout.focus
        if focus == "rail":
            rail = self.query_one(SessionRail)
            await rail.action_activate()
        elif focus == "timeline":
            pane = self._center_pane()
            row = pane.activate_current()
            if row is not None:
                title = (
                    "Activity event"
                    if self.tui.store.state.layout.center_mode == "activity"
                    else "Chat item"
                )
                body = row.message or row.type
                if row.data:
                    import json

                    try:
                        detail = json.dumps(row.data, ensure_ascii=False, indent=2)
                    except (TypeError, ValueError):
                        detail = str(row.data)
                    body = f"{body}\n\n{detail}" if body else detail
                self.tui.open_item_detail(title, body)

    def _handle_window(self, target: str) -> None:
        if target == "w":
            self.action_focus_next_panel()
            return
        if target == "o":
            self.action_toggle_zoom()
            return
        visible = {name for name in PANEL_ORDER if self._panel_visible(name)}
        current = self.tui.store.state.layout.focus
        resolved = resolve_window_target(
            current,
            target,
            visible,
            last_main=self._last_main_focus,
        )
        if resolved is not None:
            self.focus_panel(resolved)

    def _handle_tab(self, action: str, argument: object, count: int | None = None) -> None:
        repeats = max(1, count or 1)
        if self.tui.store.state.layout.focus == "inspector":
            current = self.tui.store.state.layout.inspector_tab
            try:
                index = INSPECTOR_TABS.index(current)
            except ValueError:
                index = 0
            if action == "tab_select":
                try:
                    target = int(argument) - 1
                except (TypeError, ValueError):
                    return
                target = max(0, min(len(INSPECTOR_TABS) - 1, target))
            else:
                delta = 1 if action == "tab_next" else -1
                target = (index + delta * repeats) % len(INSPECTOR_TABS)
            self.tui.store.set_inspector_tab(INSPECTOR_TABS[target])
            return
        if action == "tab_select":
            try:
                number = int(argument)
            except (TypeError, ValueError):
                return
            if number == 1:
                self.action_select_center_mode("chat")
            elif number == 2:
                self.action_select_center_mode("activity")
            return
        if repeats % 2:
            self.action_toggle_center_mode()

    def action_inspector_tab(self, tab: str) -> None:
        self.tui.store.set_inspector_tab(tab)

    def action_select_center_mode(self, mode: str) -> None:
        store = self.tui.store
        store.set_center_mode(mode)
        store.toast(f"view: {mode}", "info")
        if store.state.layout.focus == "timeline":
            self.focus_panel("timeline")

    def action_toggle_center_mode(self) -> None:
        store = self.tui.store
        mode = store.toggle_center_mode()
        store.toast(f"view: {mode}", "info")
        if store.state.layout.focus == "timeline":
            self.focus_panel("timeline")

    def action_toggle_zoom(self) -> None:
        store = self.tui.store
        store.set_zoom(not store.state.layout.zoom)

    def action_toggle_rail(self) -> None:
        store = self.tui.store
        store.set_rail_visible(not store.state.layout.rail_visible)

    def action_toggle_follow(self) -> None:
        store = self.tui.store
        store.toggle_follow()
        state = "on" if store.state.layout.follow else "off"
        store.toast(f"follow {state}", "info")

    def action_cycle_agent(self) -> None:
        store = self.tui.store
        options: list[str | None] = [None, *store.agent_names()]
        current = store.state.agent_filter
        try:
            index = options.index(current)
        except ValueError:
            index = 0
        next_agent = options[(index + 1) % len(options)]
        store.set_agent_filter(next_agent)
        label = "all" if next_agent is None else f"@{next_agent}"
        store.toast(f"agent filter: {label}", "info")

    def action_new_session(self) -> None:
        self.tui.action_new_session()

    def action_command_palette(self) -> None:
        self.tui.action_open_palette()

    def action_show_help(self) -> None:
        self.tui.action_show_help()

    async def action_stop_run(self) -> None:
        self.tui.spawn(self.tui.stop_run(force=False))

    async def action_force_stop(self) -> None:
        self.tui.spawn(self.tui.stop_run(force=True))

    def action_approvals(self) -> None:
        self.tui.action_open_approvals()

    def action_quit_request(self) -> None:
        self.tui.request_quit()

    # ------------------------------------------------------------------ clock
    def refresh_clock(self) -> None:
        """Advance the top-bar timer (called once per app clock tick)."""
        try:
            self.query_one(TopBar).refresh_clock()
        except Exception:  # pragma: no cover - not mounted yet
            pass


__all__ = ["MINIMAL_WIDTH", "NARROW_WIDTH", "PANEL_ORDER", "WorkbenchScreen"]
