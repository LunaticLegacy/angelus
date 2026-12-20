"""Chat pane: the conversation history (primary center view).

Chat cards come from ``GET /api/sessions/{id}/messages``.  Live lifecycle
events only surface here as slim system notices (run status, errors, MCP
approvals, steering); the detailed event stream lives in the separate
Activity view (:mod:`angelus.tui.widgets.timeline`).
"""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.content import Content
from textual.containers import Container, VerticalScroll
from textual.widgets import Input, Static

from ..contract import TimelineEvent
from ..state.events import (
    KIND_CONTEXT,
    KIND_MESSAGE,
    KIND_TOOL,
)
from .base import TuiAware
from .formatting import (
    agent_label,
    collapse_text,
    event_style,
    event_symbol,
    format_timestamp,
    tool_call_preview,
)
from .markdown import render_markdown_text

EMPTY_CHAT_TEXT = "No messages yet — give an agent a task below."
STARTING_CHAT_TEXT = "Starting local Angelus host — this can take a few seconds."
CHAT_FILTER_PLACEHOLDER = "filter chat…"
REASONING_PREVIEW_LIMIT = 160


class ChatFilterInput(TuiAware, Input):
    """One-line chat filter; ``Esc`` clears it and returns to the log."""

    BINDINGS = [
        Binding("escape", "clear_filter", "Clear filter", show=False),
    ]

    def on_focus(self) -> None:
        self.tui.store.set_focus("timeline")
        enter_search = getattr(self.tui, "enter_search", None)
        if callable(enter_search):
            enter_search()

    def action_clear_filter(self) -> None:
        if self.value:
            self.value = ""
        self.tui.store.set_text_filter("")
        enter_normal = getattr(self.tui, "enter_normal", None)
        if callable(enter_normal):
            enter_normal()
        self.tui.focus_panel("timeline")
        try:
            self.tui.query_one("#chat-pane").focus()
        except Exception:  # pragma: no cover - defensive
            pass

    async def _on_key(self, event: events.Key) -> None:
        """Filter input is Search mode: Esc cancels and returns to rows."""
        if event.key in {"escape", "esc", "ctrl+["}:
            event.stop()
            event.prevent_default()
            self.action_clear_filter()
            return
        await super()._on_key(event)


class ChatScroll(VerticalScroll):
    """Vertical scroll that reports user-originated offset changes to the pane."""

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        super().watch_scroll_y(old_value, new_value)
        pane = self.parent
        if not isinstance(pane, ChatPane):
            return
        if new_value < old_value:
            try:
                follow = bool(pane.tui.store.state.layout.follow)
            except Exception:
                follow = False
            if follow and round(new_value) == round(self.max_scroll_y):
                # A width change shrank the document and clamped the offset to
                # the new bottom.  Follow mode should stay at the latest row.
                return
        pane._on_scroll_offset_changed(old_value, new_value)


class ChatPane(TuiAware, Container):
    """Scrollable conversation log with text/agent filters and follow mode."""

    can_focus = True

    # Modal motions and yanking are dispatched centrally by the Workbench.

    def __init__(self) -> None:
        super().__init__(id="chat-pane")
        self._signature: tuple | None = None
        self._syncing_filter = False
        self._cursor = 0
        self._visual_anchor: int | None = None
        self._rows_cache: list[TimelineEvent] = []
        self._block_cache: dict[tuple, tuple[TimelineEvent, Text, int]] = {}
        self._prefix_key: tuple | None = None
        self._prefix_rows: list[TimelineEvent] = []
        self._prefix_text = Text()
        self._scroll_revision = 0
        self._pending_scroll: str | None = None
        self._programmatic_scroll = False
        self._layout_reflowing = False
        self._handling_user_scroll = False
        self._visual_height_cache: dict[
            tuple[tuple, int, int], tuple[TimelineEvent, int]
        ] = {}
        self._visual_height_width: int | None = None

    def compose(self) -> ComposeResult:
        yield ChatFilterInput(id="chat-filter", placeholder=CHAT_FILTER_PLACEHOLDER)
        with ChatScroll(id="chat-scroll"):
            yield Static("", id="chat-rows", markup=False)

    def on_mount(self) -> None:
        self.border_title = "Chat"
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    def on_resize(self, event: events.Resize) -> None:
        if not self._rows_cache:
            return
        try:
            follow = bool(self.tui.store.state.layout.follow)
        except Exception:  # pragma: no cover - not mounted yet
            return
        # A width change rewraps every row; keep following at the bottom,
        # otherwise re-anchor the cursor without leaving follow disabled by
        # the scroll-offset adjustments caused by the layout pass itself.
        self._layout_reflowing = True
        self._request_scroll("end" if follow else "cursor")

    def on_focus(self) -> None:
        self.tui.store.set_focus("timeline")

    # ------------------------------------------------------------------ store
    def refresh_from_store(self) -> None:
        store = self.tui.store
        state = store.state
        self._sync_filter_input(state.text_filter)
        rows = store.visible_chat()
        if rows:
            if state.layout.follow:
                self._cursor = len(rows) - 1
            else:
                self._cursor = max(0, min(len(rows) - 1, self._cursor))
        else:
            self._cursor = 0
        signature = (
            tuple(_chat_block_key(row) for row in rows),
            state.agent_filter,
            state.text_filter,
            state.active_session_id,
            state.startup_hint,
            state.layout.follow,
            self._cursor,
            self._visual_anchor,
            str(self.tui.mode.mode),
        )
        if signature == self._signature:
            return
        self._signature = signature
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=state.layout.follow)

    def _sync_filter_input(self, text_filter: str) -> None:
        try:
            filter_input = self.query_one("#chat-filter", ChatFilterInput)
        except Exception:  # pragma: no cover - not mounted yet
            return
        if not text_filter and filter_input.value:
            self._syncing_filter = True
            try:
                filter_input.value = ""
            finally:
                self._syncing_filter = False

    # ------------------------------------------------------------------ render
    def _reset_prefix_cache(self) -> None:
        self._prefix_key = None
        self._prefix_rows = []
        self._prefix_text = Text()

    def _render_rows(
        self,
        rows: list[TimelineEvent],
        *,
        follow: bool,
        request_scroll: bool = True,
    ) -> None:
        try:
            body = self.query_one("#chat-rows", Static)
        except Exception:  # pragma: no cover - not mounted yet
            return
        if not rows:
            self._reset_prefix_cache()
            self._block_cache.clear()
            self._visual_height_cache.clear()
            empty_text = (
                STARTING_CHAT_TEXT if self.tui.store.state.startup_hint else EMPTY_CHAT_TEXT
            )
            body.update(Text(empty_text, style="dim italic"))
            self._cancel_pending_scroll()
            return
        if request_scroll:
            self._layout_reflowing = True
        if (
            follow
            and self._visual_anchor is None
            and self._cursor == len(rows) - 1
        ):
            body.update(self._render_follow_rows(rows))
        else:
            body.update(
                render_chat_rows(
                    rows,
                    cursor=self._cursor,
                    visual_anchor=self._visual_anchor,
                    cache=self._block_cache,
                )
            )
        self._prune_visual_height_cache(rows)
        if request_scroll:
            self._request_scroll("end" if follow else "cursor")

    def _request_scroll(self, kind: str) -> None:
        """Schedule one coalesced scroll operation after the next refresh."""
        self._scroll_revision += 1
        revision = self._scroll_revision
        self._pending_scroll = kind
        self.call_after_refresh(self._apply_pending_scroll, revision)

    def _cancel_pending_scroll(self) -> None:
        self._scroll_revision += 1
        self._pending_scroll = None
        self._layout_reflowing = False

    def _apply_pending_scroll(self, revision: int) -> None:
        if revision != self._scroll_revision:
            return
        kind = self._pending_scroll
        self._pending_scroll = None
        try:
            if kind == "end":
                self._scroll_to_end()
            elif kind == "cursor":
                self._scroll_cursor_into_view()
        finally:
            self._layout_reflowing = False

    def _render_follow_rows(self, rows: list[TimelineEvent]) -> Text:
        """Render the follow-latest frame while reusing unchanged prefix rows."""
        prefix_rows = rows[:-1]
        prefix_key = tuple(_chat_block_key(row) for row in prefix_rows)
        if prefix_key != self._prefix_key:
            self._prefix_rows = list(prefix_rows)
            self._prefix_text = (
                render_chat_rows(prefix_rows, cache=self._block_cache)
                if prefix_rows
                else Text()
            )
            self._prefix_key = prefix_key
        _prune_block_cache(self._block_cache, rows)
        text = self._prefix_text.copy()
        if prefix_rows:
            text.append("\n\n")
        text.append("▸ ", style="bold cyan")
        block, _ = _cached_chat_block(rows[-1], self._block_cache)
        text.append_text(block)
        return text

    # ------------------------------------------------------------------ input
    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "chat-filter":
            return
        if self._syncing_filter:
            return
        self.tui.store.set_text_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "chat-filter":
            return
        event.stop()
        self.tui.store.set_text_filter(event.value)
        enter_normal = getattr(self.tui, "enter_normal", None)
        if callable(enter_normal):
            enter_normal()
        self.tui.focus_panel("timeline")
        try:
            self.tui.query_one("#chat-pane").focus()
        except Exception:  # pragma: no cover - defensive
            pass

    # ------------------------------------------------------------------ cursor
    @property
    def cursor(self) -> int:
        """Current item cursor index."""
        return self._cursor

    def set_cursor(self, index: int) -> None:
        """Move the item cursor to a clamped index and repaint."""
        rows = self.tui.store.visible_chat()
        if not rows:
            self._cursor = 0
            return
        self._cursor = max(0, min(len(rows) - 1, int(index)))
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=False)

    def move_by(self, delta: int) -> None:
        self.set_cursor(self._cursor + int(delta))

    def move_home(self) -> None:
        self.set_cursor(0)

    def move_end(self) -> None:
        rows = self.tui.store.visible_chat()
        self.set_cursor(max(0, len(rows) - 1))

    def scroll_to_latest(self) -> None:
        """Move to the newest row, render the follow frame and scroll to bottom."""
        rows = self.tui.store.visible_chat()
        self._cursor = max(0, len(rows) - 1)
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=True)

    def page(self, direction: int, *, half: bool = False) -> None:
        try:
            height = max(1, int(self._scroller().size.height))
        except Exception:  # pragma: no cover - not mounted yet
            height = 10
        step = max(1, height // 2 if half else max(1, height - 1))
        self.move_by(direction * step)

    def set_visual_anchor(self, index: int | None) -> None:
        """Set or clear the Visual selection anchor."""
        if index is None:
            self._visual_anchor = None
        else:
            self._visual_anchor = int(index)
        rows = self.tui.store.visible_chat()
        self._rows_cache = list(rows)
        self._render_rows(rows, follow=False)

    def yank_text(self, *, visual: bool = False) -> tuple[str, int]:
        """Return the current item or Visual selection for clipboard copy."""
        rows = self.tui.store.visible_chat()
        if not rows:
            return "", 0
        if visual and self._visual_anchor is not None:
            low = max(0, min(self._visual_anchor, self._cursor))
            high = min(len(rows) - 1, max(self._visual_anchor, self._cursor))
            chosen = rows[low : high + 1]
        else:
            chosen = [rows[max(0, min(len(rows) - 1, self._cursor))]]
        parts = [self._row_copy_text(row) for row in chosen]
        return "\n\n".join(part for part in parts if part), len(chosen)

    def _row_copy_text(self, row: TimelineEvent) -> str:
        if row.message:
            return row.message
        block, _ = _cached_chat_block(row, self._block_cache)
        return block.plain

    def activate_current(self) -> TimelineEvent | None:
        """Return the row under the item cursor, if any."""
        rows = self.tui.store.visible_chat()
        if not rows:
            return None
        return rows[max(0, min(len(rows) - 1, self._cursor))]

    # ------------------------------------------------------------------ scroll
    def _scroller(self) -> VerticalScroll:
        return self.query_one("#chat-scroll", VerticalScroll)

    def _marker_code(self, index: int) -> int:
        """Return 0=no marker, 1=current cursor, 2=visual selection."""
        selected = (
            self._visual_anchor is not None
            and min(self._visual_anchor, self._cursor)
            <= index
            <= max(self._visual_anchor, self._cursor)
        )
        if selected:
            return 2
        return 1 if self._cursor == index else 0

    def _prune_visual_height_cache(self, rows: list[TimelineEvent]) -> None:
        live = {_chat_block_key(row) for row in rows}
        for key in list(self._visual_height_cache):
            if key[0] not in live:
                self._visual_height_cache.pop(key, None)

    def _visual_row_height(
        self,
        body: Static,
        row: TimelineEvent,
        index: int,
        width: int,
    ) -> int:
        """Measure a row's rendered height including wrapping and its marker."""
        if self._visual_height_width != width:
            self._visual_height_cache.clear()
            self._visual_height_width = width
        marker = self._marker_code(index)
        key = (_chat_block_key(row), marker, width)
        cached = self._visual_height_cache.get(key)
        if cached is not None and cached[0] is row:
            return cached[1]
        block, _ = _cached_chat_block(row, self._block_cache)
        rendered = Text()
        if marker == 1:
            rendered.append("▸ ", style="bold cyan")
        elif marker == 2:
            rendered.append("● ", style="bold yellow")
        rendered.append_text(block)
        content = Content.from_rich_text(rendered, console=self.app.console)
        height = max(1, content.get_height(body.styles, width))
        self._visual_height_cache[key] = (row, height)
        return height

    def _layout_width(self, body: Static) -> int:
        """Return the current wrapping width of the rendered chat body."""
        width = int(body.content_size.width or body.size.width or 0)
        if width <= 0:
            width = int(self.app.size.width)
        return max(1, width)

    def _row_spans(
        self,
        body: Static,
        rows: list[TimelineEvent],
        width: int,
    ) -> list[tuple[int, int]]:
        """Return (top, bottom) visual line spans for every rendered row."""
        spans: list[tuple[int, int]] = []
        y = 0
        for index, row in enumerate(rows):
            height = self._visual_row_height(body, row, index, width)
            spans.append((y, y + height))
            y += height + 1
        return spans

    def _scroll_to_y(self, scroller: VerticalScroll, target: int) -> None:
        clamped = max(0, min(int(scroller.max_scroll_y), int(target)))
        if int(round(scroller.scroll_offset.y)) == clamped:
            return
        self._programmatic_scroll = True
        try:
            scroller.scroll_to(y=clamped, animate=False, immediate=True)
        finally:
            self._programmatic_scroll = False

    def _scroll_to_end(self) -> None:
        try:
            self._programmatic_scroll = True
            try:
                self._scroller().scroll_end(animate=False, immediate=True)
            finally:
                self._programmatic_scroll = False
        except Exception:  # pragma: no cover - not mounted yet
            pass

    def _scroll_cursor_into_view(self) -> None:
        try:
            scroller = self._scroller()
            if self.tui.store.state.layout.follow:
                return
            rows = self._rows_cache
            if not rows:
                return
            body = self.query_one("#chat-rows", Static)
            width = self._layout_width(body)
            viewport_height = max(1, int(scroller.size.height))
            top = int(scroller.scroll_offset.y)
            cursor = max(0, min(len(rows) - 1, self._cursor))
            y = 0
            for index in range(cursor):
                y += self._visual_row_height(body, rows[index], index, width) + 1
            cursor_top = y
            cursor_bottom = cursor_top + self._visual_row_height(
                body, rows[cursor], cursor, width
            )
            target: int | None = None
            if cursor_top < top:
                target = cursor_top
            elif cursor_bottom > top + viewport_height:
                target = cursor_bottom - viewport_height
            if target is not None:
                self._scroll_to_y(scroller, target)
        except Exception:  # pragma: no cover - not mounted yet
            pass

    def _on_scroll_offset_changed(self, old_value: float, new_value: float) -> None:
        """Disable follow and keep the cursor in view after a user scroll."""
        if (
            self._programmatic_scroll
            or self._layout_reflowing
            or self._handling_user_scroll
            or not self._rows_cache
            or abs(new_value - old_value) < 0.5
        ):
            return
        if new_value > old_value:
            direction = 1
        elif new_value < old_value:
            direction = -1
        else:
            return
        self._handling_user_scroll = True
        try:
            self._cancel_pending_scroll()
            self._sync_cursor_to_viewport(direction)
            if self.tui.store.state.layout.follow:
                self.tui.store.set_follow(False)
        finally:
            self._handling_user_scroll = False

    def _sync_cursor_to_viewport(self, direction: int) -> None:
        """Align the item cursor with the row visible after a user scroll."""
        try:
            scroller = self._scroller()
            body = self.query_one("#chat-rows", Static)
        except Exception:  # pragma: no cover - not mounted yet
            return
        rows = self._rows_cache
        if not rows:
            return
        width = self._layout_width(body)
        spans = self._row_spans(body, rows, width)
        top = int(scroller.scroll_offset.y)
        bottom = top + max(1, int(scroller.size.height))
        fully_visible = [
            index
            for index, (start, end) in enumerate(spans)
            if start >= top and end <= bottom
        ]
        if fully_visible:
            target = fully_visible[-1] if direction < 0 else fully_visible[0]
        else:
            intersecting = [
                index
                for index, (start, end) in enumerate(spans)
                if start < bottom and end > top
            ]
            if intersecting:
                target = intersecting[-1] if direction < 0 else intersecting[0]
            else:
                target = 0 if direction < 0 else len(rows) - 1
        if target != self._cursor:
            self._cursor = target
            self._render_rows(rows, follow=False, request_scroll=False)

    def action_line_down(self) -> None:
        self.move_by(1)

    def action_line_up(self) -> None:
        self.move_by(-1)

    def action_scroll_top(self) -> None:
        self.move_home()

    def action_scroll_bottom(self) -> None:
        self.move_end()

    def action_page_down(self) -> None:
        self.page(1)

    def action_page_up(self) -> None:
        self.page(-1)

    def action_focus_filter(self) -> None:
        enter_search = getattr(self.tui, "enter_search", None)
        if callable(enter_search):
            enter_search()
        self.query_one("#chat-filter", ChatFilterInput).focus()


# ---------------------------------------------------------------------------
# Pure render helpers (kept module-level so tests can assert without a TUI)
# ---------------------------------------------------------------------------
def _chat_block_key(row: TimelineEvent) -> tuple:
    """Cache key for one chat block.

    Store updates replace row objects, so identity is enough to distinguish
    content changes while the field tuple keeps manually mutated rows safe.
    ``data`` is keyed by identity because callers replace its dict rather than
    mutating it in place.
    """
    return (
        id(row),
        row.kind,
        row.source,
        row.type,
        row.agent,
        row.timestamp,
        row.message,
        id(row.data),
    )


def _cached_chat_block(
    row: TimelineEvent,
    cache: dict[tuple, tuple[TimelineEvent, Text, int]],
) -> tuple[Text, int]:
    key = _chat_block_key(row)
    cached = cache.get(key)
    if cached is not None and cached[0] is row:
        return cached[1], cached[2]
    block = chat_block(row)
    height = max(1, block.plain.count("\n") + 1)
    cache[key] = (row, block, height)
    return block, height


def _prune_block_cache(
    cache: dict[tuple, tuple[TimelineEvent, Text, int]],
    rows: list[TimelineEvent],
) -> None:
    live = {_chat_block_key(row) for row in rows}
    for key in list(cache):
        if key not in live:
            cache.pop(key, None)


def render_chat_rows(
    rows: list[TimelineEvent],
    *,
    cursor: int | None = None,
    visual_anchor: int | None = None,
    cache: dict[tuple, tuple[TimelineEvent, Text, int]] | None = None,
) -> Text:
    """Render chat rows as chat turns separated by blank lines.

    ``cursor``/``visual_anchor`` are optional so pure render tests can keep
    using the minimal signature while the live pane shows the item cursor and
    Visual selection.  Passing ``cache`` reuses rendered blocks across
    streaming refreshes.
    """
    if cache is not None:
        _prune_block_cache(cache, rows)
    text = Text()
    for index, row in enumerate(rows):
        if index:
            text.append("\n\n")
        selected = (
            visual_anchor is not None
            and min(visual_anchor, cursor if cursor is not None else visual_anchor)
            <= index
            <= max(visual_anchor, cursor if cursor is not None else visual_anchor)
        )
        current = cursor == index
        if current or selected:
            marker = "● " if selected else "▸ "
            text.append(marker, style="bold yellow" if selected else "bold cyan")
        if cache is None:
            block = chat_block(row)
        else:
            block, _ = _cached_chat_block(row, cache)
        if selected:
            block = block.copy()
            block.stylize("reverse")
        text.append_text(block)
    return text


def chat_block(row: TimelineEvent) -> Text:
    """Render one chat row: a message turn, tool line or system notice."""
    if row.kind == KIND_MESSAGE and row.source in {"message", "local", "stream"}:
        return _message_block(row)
    if row.kind == KIND_CONTEXT and row.source == "message":
        return _summary_block(row)
    if row.kind == KIND_TOOL and row.source == "message":
        return _tool_block(row)
    if row.source == "lifecycle":
        return _notice_block(row)
    return _notice_block(row)


def _header(label: str, label_style: str, row: TimelineEvent) -> Text:
    """Build the ``author  HH:MM`` header line of one chat turn."""
    header = Text()
    header.append(label, style=label_style)
    header.append("  ")
    header.append(format_timestamp(row.timestamp), style="dim")
    return header


def _message_block(row: TimelineEvent) -> Text:
    """Render one user / assistant message turn."""
    pending = row.type == "user_pending"
    streaming = row.type == "assistant_stream"
    is_user = row.type in {"user", "user_pending"}
    block = Text()
    if is_user:
        header = _header("you", "bold cyan", row)
        if pending:
            header.append("  sending…", style="dim italic")
    else:
        agent = row.agent or "coordinator"
        header = _header(f"@{agent}", "bold green", row)
        if streaming:
            header.append("  streaming…", style="dim italic")
    block.append_text(header)
    content = row.message or ""
    if content:
        block.append("\n")
        if pending:
            block.append(content, style="italic dim")
        elif is_user:
            block.append(content)
        else:
            block.append_text(render_markdown_text(content))
    if row.kind == KIND_MESSAGE and not is_user:
        reasoning = row.data.get("reasoning") if isinstance(row.data, dict) else ""
        if isinstance(reasoning, str) and reasoning.strip():
            block.append("\n")
            preview = collapse_text(reasoning)
            if len(preview) > REASONING_PREVIEW_LIMIT:
                preview = preview[: REASONING_PREVIEW_LIMIT - 1] + "…"
            block.append(f"› {preview}", style="dim italic")
    return block


def _summary_block(row: TimelineEvent) -> Text:
    """Render a context summary card."""
    header = _header("▤ summary", "dim", row)
    block = Text()
    block.append_text(header)
    if row.message:
        block.append("\n")
        block.append(row.message, style="dim italic")
    return block


def _tool_block(row: TimelineEvent) -> Text:
    """Render one tool call line nested under its assistant turn."""
    tool = {}
    if isinstance(row.data, dict) and isinstance(row.data.get("tool"), dict):
        tool = row.data["tool"]
    preview = tool_call_preview(tool) if tool else collapse_text(row.message)
    block = Text()
    block.append("  ")
    block.append(event_symbol(row), style=event_style(row))
    block.append(" ")
    block.append(preview, style=event_style(row))
    return block


def _notice_block(row: TimelineEvent) -> Text:
    """Render a slim system notice (status / error / approval / steer)."""
    style = event_style(row) or "dim"
    block = Text()
    block.append("── ", style="dim")
    block.append(f"{event_symbol(row)} ", style=style)
    message = collapse_text(row.message)
    if row.agent and row.kind not in {"error", "status"}:
        message = f"{agent_label(row.agent)}: {message}"
    block.append(message, style=style)
    block.append(" ──", style="dim")
    return block


__all__ = [
    "CHAT_FILTER_PLACEHOLDER",
    "EMPTY_CHAT_TEXT",
    "STARTING_CHAT_TEXT",
    "ChatFilterInput",
    "ChatPane",
    "chat_block",
    "render_chat_rows",
]
