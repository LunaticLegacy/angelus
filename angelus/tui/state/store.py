"""Observable app state and per-session timeline buffers.

The store is deliberately framework-free: the Textual app subscribes with a
plain callback and re-renders from :attr:`AppStore.state`.  Every mutation
goes through a method so tests can assert on the snapshot without a terminal.
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, replace, field
from typing import Any, Callable

from ..contract import (
    ACTIVE_RUN_STATES,
    MessageCard,
    RunStatus,
    SessionBrief,
    StreamFrame,
    TimelineEvent,
)
from .events import (
    CHAT_NOTICE_KINDS,
    KIND_APPROVAL,
    KIND_MESSAGE,
    FrameResult,
    StreamDelta,
    message_to_events,
    normalize_frame,
)

log = logging.getLogger(__name__)

Listener = Callable[[], None]


@dataclass
class LayoutState:
    """Transient layout choices owned by the UI."""

    focus: str = "timeline"  # rail | timeline | inspector | composer
    inspector_tab: str = "plan"  # plan | agents | trace | usage | notes
    rail_visible: bool = True
    zoom: bool = False
    follow: bool = True
    narrow_mode: bool = False
    center_mode: str = "chat"  # chat | activity
    mode: str = "normal"  # normal | insert | visual | command | search | overlay
    palette_open: bool = False  # retired modal flag; kept false for compatibility
    help_open: bool = False


@dataclass
class Toast:
    """One transient message shown in the bottom bar."""

    text: str = ""
    level: str = "info"  # info | success | error
    serial: int = 0


@dataclass
class AppState:
    """Read-only-by-convention snapshot consumed by the widgets."""

    sessions: list[SessionBrief] = field(default_factory=list)
    active_session_id: str | None = None
    run: RunStatus | None = None
    timeline: list[TimelineEvent] = field(default_factory=list)
    messages: list[MessageCard] = field(default_factory=list)
    agent_filter: str | None = None
    text_filter: str = ""
    approvals: list[dict[str, Any]] = field(default_factory=list)
    connection: str = "connecting"  # connecting | starting | live | reconnecting | offline
    stream_closed: bool = True
    startup_hint: str = ""
    toast: Toast = field(default_factory=Toast)
    layout: LayoutState = field(default_factory=LayoutState)

    @property
    def active_session(self) -> SessionBrief | None:
        """Return the currently selected session brief, if any."""
        for session in self.sessions:
            if session.id == self.active_session_id:
                return session
        return None

    @property
    def is_running(self) -> bool:
        """Whether the active session has an attempt in flight."""
        return bool(self.run and self.run.is_active)


@dataclass
class SessionBuffer:
    """Per-session timeline buffer kept across session switches."""

    session_id: str
    timeline: list[TimelineEvent] = field(default_factory=list)
    messages: list[MessageCard] = field(default_factory=list)
    approvals: list[dict[str, Any]] = field(default_factory=list)
    run: RunStatus | None = None
    execution_id: str | None = None
    cursor: int = 0
    ephemeral_cursor: int | None = None
    graph_cursor: int = 0
    closed: bool = True
    hydrated: bool = False
    stream_agent: str = ""
    stream_content: str = ""
    stream_reasoning: str = ""
    stream_round: int | None = None
    stream_started_at: float | None = None


class AppStore:
    """Mutable state container with a synchronous subscription hook."""

    def __init__(self, *, max_buffers: int = 3) -> None:
        self.state = AppState()
        self._buffers: OrderedDict[str, SessionBuffer] = OrderedDict()
        self._listeners: list[Listener] = []
        self._max_buffers = max(1, int(max_buffers))
        # Derived projections are recomputed by several widgets on every
        # store notification.  Cache them by the backing list identity and
        # length; all store mutations replace or append to these lists.
        self._usage_cache: tuple[tuple[int, int], tuple[float | None, float | None, float | None]] | None = None
        self._agent_names_cache: tuple[tuple[int, int], list[str]] | None = None

    # ------------------------------------------------------------------ pub/sub
    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Register a change listener and return an unsubscribe callable."""
        self._listeners.append(listener)

        def unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return unsubscribe

    def _emit(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:  # pragma: no cover - defensive isolation
                log.exception("TUI state listener failed")

    # ------------------------------------------------------------------ buffers
    def _buffer(self, session_id: str) -> SessionBuffer:
        buffer = self._buffers.get(session_id)
        if buffer is None:
            buffer = SessionBuffer(session_id=session_id)
            self._buffers[session_id] = buffer
        else:
            self._buffers.move_to_end(session_id)
        while len(self._buffers) > self._max_buffers:
            oldest_id = next(iter(self._buffers))
            if oldest_id == self.state.active_session_id:
                break
            self._buffers.pop(oldest_id, None)
        return buffer

    def buffer(self, session_id: str) -> SessionBuffer | None:
        """Return the existing buffer for a session without creating one."""
        return self._buffers.get(session_id)

    def resume_cursors(self, session_id: str) -> tuple[int, int | None]:
        """Return ``(event_cursor, ephemeral_cursor)`` for reconnect/resume."""
        buffer = self._buffers.get(session_id)
        if buffer is None:
            return 0, None
        return buffer.cursor, buffer.ephemeral_cursor

    def execution_id(self, session_id: str) -> str | None:
        """Return the execution whose cursors this session buffer tracks."""
        buffer = self._buffers.get(session_id)
        return buffer.execution_id if buffer is not None else None

    @staticmethod
    def _clear_stream(buffer: SessionBuffer) -> None:
        buffer.stream_agent = ""
        buffer.stream_content = ""
        buffer.stream_reasoning = ""
        buffer.stream_round = None
        buffer.stream_started_at = None

    def _reset_for_execution(self, buffer: SessionBuffer, execution_id: str, *, active: bool) -> None:
        """Forget execution-scoped cursors when a new attempt begins.

        The backend journal, graph and ephemeral sequences restart at 1 for
        every execution, so carrying the previous attempt's cursor into the
        next one silently skips the new run's lifecycle events and deltas.
        """
        buffer.execution_id = execution_id
        buffer.cursor = 0
        buffer.graph_cursor = 0
        buffer.ephemeral_cursor = 0 if active else None
        buffer.closed = False
        # Pending MCP approvals are scoped to the attempt that requested them;
        # a new execution can never resolve the previous attempt's approvals.
        buffer.approvals = []
        self._clear_stream(buffer)

    # ------------------------------------------------------------------ sessions
    def set_sessions(self, sessions: list[SessionBrief]) -> None:
        """Replace the session list and refresh the active brief."""
        self.state.sessions = list(sessions)
        self._emit()

    def upsert_session(self, session: SessionBrief) -> None:
        """Insert or replace one session brief."""
        sessions = [
            session if item.id == session.id else item
            for item in self.state.sessions
        ]
        if not any(item.id == session.id for item in sessions):
            sessions.append(session)
        self.state.sessions = sessions
        self._emit()

    def set_active_session(self, session_id: str | None) -> None:
        """Switch the active session, restoring its buffered timeline."""
        self.state.active_session_id = session_id
        self.state.agent_filter = None
        self.state.text_filter = ""
        if session_id is None:
            self.state.timeline = []
            self.state.messages = []
            self.state.approvals = []
            self.state.run = None
            self.state.stream_closed = True
        else:
            buffer = self._buffer(session_id)
            self.state.timeline = buffer.timeline
            self.state.messages = buffer.messages
            self.state.approvals = buffer.approvals
            self.state.run = buffer.run
            self.state.stream_closed = buffer.closed
        self._emit()

    def update_session_status(self, session_id: str, status: str) -> None:
        """Patch one session's last-known run status in the rail."""
        changed = False
        updated: list[SessionBrief] = []
        for item in self.state.sessions:
            if item.id == session_id and item.status != status:
                from dataclasses import replace

                item = replace(item, status=status)
                changed = True
            updated.append(item)
        if changed:
            self.state.sessions = updated
            self._emit()

    # ------------------------------------------------------------------ events
    def hydrate_messages(self, session_id: str, messages: list[MessageCard]) -> None:
        """Replace the durable chat rows with one fresh message page."""
        buffer = self._buffer(session_id)
        buffer.messages = list(messages)
        durable_rows: list[TimelineEvent] = []
        for card in messages:
            durable_rows.extend(message_to_events(card))
        live_rows = [
            row
            for row in buffer.timeline
            if row.source not in {"message", "local"}
        ]
        # Keep optimistic operator echoes that the durable history does not
        # contain yet.  A run that fails before its first context checkpoint
        # never records the user turn server-side; dropping the echo here
        # would make the operator's message vanish from the chat log.
        durable_user_texts = [card.content for card in messages if card.role == "user"]
        pending_rows: list[TimelineEvent] = []
        for row in buffer.timeline:
            if row.source != "local":
                continue
            if row.message in durable_user_texts:
                durable_user_texts.remove(row.message)
                continue
            pending_rows.append(row)
        buffer.timeline = durable_rows + pending_rows + live_rows
        buffer.hydrated = True
        self._clear_stream(buffer)
        if session_id == self.state.active_session_id:
            self.state.messages = buffer.messages
            self.state.timeline = buffer.timeline
        self._emit()

    def append_local_message(self, session_id: str, text: str) -> TimelineEvent:
        """Echo one operator message optimistically until history reloads."""
        buffer = self._buffer(session_id)
        row = TimelineEvent(
            kind=KIND_MESSAGE,
            source="local",
            type="user_pending",
            agent="you",
            timestamp=time.time(),
            message=text,
            data={"role": "user", "pending": True},
        )
        buffer.timeline.append(row)
        if session_id == self.state.active_session_id:
            self.state.timeline = buffer.timeline
        self._emit()
        return row

    def apply_frame(self, session_id: str, frame: StreamFrame) -> FrameResult:
        """Normalize and append one SSE frame to a session's buffer."""
        buffer = self._buffer(session_id)
        result = normalize_frame(frame)
        active = session_id == self.state.active_session_id
        visible_changed = False
        frame_execution = frame.event.get("execution_id") if isinstance(frame.event, dict) else None
        if isinstance(frame_execution, str) and frame_execution:
            if buffer.execution_id is None:
                buffer.execution_id = frame_execution
            elif frame_execution != buffer.execution_id:
                # The stream moved onto a new attempt before the status poll
                # reported its execution id.
                was_active = bool(buffer.run is not None and buffer.run.is_active)
                self._reset_for_execution(buffer, frame_execution, active=was_active)
                visible_changed = True
        if frame.channel == "lifecycle":
            if frame.event.get("ephemeral"):
                if result.ephemeral_cursor is not None:
                    buffer.ephemeral_cursor = result.ephemeral_cursor
                if result.delta is not None and (buffer.run is None or buffer.run.is_active):
                    if self._apply_delta(buffer, result.delta):
                        visible_changed = True
            elif result.cursor is not None:
                buffer.cursor = max(buffer.cursor, result.cursor)
        elif frame.channel == "graph":
            if result.cursor is not None:
                buffer.graph_cursor = max(buffer.graph_cursor, result.cursor)
        elif frame.channel == "control":
            if result.cursor is not None:
                buffer.cursor = max(buffer.cursor, result.cursor)
            if result.ephemeral_cursor is not None:
                buffer.ephemeral_cursor = result.ephemeral_cursor
            if result.closed and not buffer.closed:
                buffer.closed = True
                visible_changed = True
        if result.event is not None:
            approvals_before = list(buffer.approvals)
            if result.event.kind == KIND_APPROVAL:
                self._apply_approval_event(buffer, result.event)
            if not self._is_duplicate_approval_event(buffer, result.event):
                buffer.timeline.append(result.event)
                visible_changed = True
            if buffer.approvals != approvals_before:
                visible_changed = True
        if active:
            self.state.timeline = buffer.timeline
            self.state.stream_closed = buffer.closed
            self.state.approvals = buffer.approvals
            if visible_changed:
                self._emit()
        return result

    @staticmethod
    def _approval_id(data: dict[str, Any]) -> str:
        """Return the approval identifier from one approval event payload."""
        value = data.get("id")
        if value is None:
            value = data.get("approval_id")
        return str(value or "")

    def _apply_approval_event(self, buffer: SessionBuffer, event: TimelineEvent) -> None:
        """Maintain the session's pending approval queue for one event."""
        data = event.data if isinstance(event.data, dict) else {}
        approval_id = self._approval_id(data)
        if not approval_id:
            return
        if event.type == "mcp_approval_requested":
            if any(item.get("id") == approval_id for item in buffer.approvals):
                return
            details = data.get("details")
            created_at = data.get("created_at")
            if isinstance(created_at, (int, float)) and not isinstance(created_at, bool):
                created_at = float(created_at)
            else:
                created_at = event.timestamp
            buffer.approvals.append(
                {
                    "session_id": buffer.session_id,
                    "id": approval_id,
                    "server": str(data.get("server") or ""),
                    "agent": str(data.get("agent") or event.agent or ""),
                    "capability": str(data.get("capability") or ""),
                    "details": dict(details) if isinstance(details, dict) else {},
                    "created_at": created_at,
                }
            )
        elif event.type == "mcp_approval_resolved":
            buffer.approvals = [
                item for item in buffer.approvals if item.get("id") != approval_id
            ]

    def _is_duplicate_approval_event(
        self, buffer: SessionBuffer, event: TimelineEvent
    ) -> bool:
        """Whether an approval timeline row is a replay of an existing row."""
        if event.kind != KIND_APPROVAL:
            return False
        data = event.data if isinstance(event.data, dict) else {}
        approval_id = self._approval_id(data)
        if not approval_id:
            return False
        return any(
            row.kind == KIND_APPROVAL
            and row.type == event.type
            and self._approval_id(row.data if isinstance(row.data, dict) else {})
            == approval_id
            for row in buffer.timeline
        )

    def remove_approval(self, session_id: str, approval_id: str) -> bool:
        """Remove one pending approval from a session's queue."""
        buffer = self._buffers.get(session_id)
        if buffer is None:
            return False
        target = str(approval_id)
        remaining = [item for item in buffer.approvals if item.get("id") != target]
        if len(remaining) == len(buffer.approvals):
            return False
        buffer.approvals = remaining
        if session_id == self.state.active_session_id:
            self.state.approvals = buffer.approvals
        self._emit()
        return True

    @staticmethod
    def _apply_delta(buffer: SessionBuffer, delta: StreamDelta) -> bool:
        """Accumulate one live assistant delta into the session's stream row."""
        if delta.channel not in {"content", "reasoning"}:
            return False
        if delta.agent and buffer.stream_agent and delta.agent != buffer.stream_agent:
            AppStore._clear_stream(buffer)
        if delta.agent:
            buffer.stream_agent = delta.agent
        elif not buffer.stream_agent:
            buffer.stream_agent = "coordinator"
        if delta.round is not None and buffer.stream_round is not None and delta.round != buffer.stream_round:
            buffer.stream_content = ""
            buffer.stream_reasoning = ""
        if delta.round is not None:
            buffer.stream_round = delta.round
        if buffer.stream_started_at is None:
            buffer.stream_started_at = time.time()
        if delta.channel == "reasoning":
            buffer.stream_reasoning += delta.delta
        else:
            buffer.stream_content += delta.delta
        return True

    def _live_stream_row(self, buffer: SessionBuffer | None) -> TimelineEvent | None:
        """Build the synthetic assistant row for live streaming text."""
        if buffer is None:
            return None
        if buffer.run is not None and not buffer.run.is_active:
            return None
        if not buffer.stream_content and not buffer.stream_reasoning:
            return None
        return TimelineEvent(
            kind=KIND_MESSAGE,
            source="stream",
            type="assistant_stream",
            agent=buffer.stream_agent or "coordinator",
            timestamp=buffer.stream_started_at,
            message=buffer.stream_content,
            data={
                "role": "assistant",
                "reasoning": buffer.stream_reasoning,
                "streaming": True,
            },
        )

    def mark_stream_open(self, session_id: str) -> None:
        """Mark the session's stream as live before frames arrive."""
        buffer = self._buffer(session_id)
        changed = buffer.closed
        buffer.closed = False
        if session_id == self.state.active_session_id:
            self.state.stream_closed = False
            if changed:
                self._emit()

    def clear_timeline(self, session_id: str | None = None) -> None:
        """Clear the visible timeline for a session (history stays on disk)."""
        target = session_id or self.state.active_session_id
        if target is None:
            return
        buffer = self._buffer(target)
        buffer.timeline = []
        buffer.messages = []
        self._clear_stream(buffer)
        if target == self.state.active_session_id:
            self.state.timeline = buffer.timeline
            self.state.messages = buffer.messages
        self._emit()

    # ------------------------------------------------------------------ run
    def set_run(self, run: RunStatus) -> None:
        """Store the latest run status snapshot for its session."""
        buffer = self._buffer(run.session_id)
        previous_run = buffer.run
        stream_before = bool(
            buffer.stream_content or buffer.stream_reasoning or buffer.stream_agent
        )
        approvals_before = list(buffer.approvals)
        execution_changed = False
        execution = run.execution_id or run.run_id
        if execution and buffer.execution_id is None:
            buffer.execution_id = execution
            if run.is_active:
                buffer.ephemeral_cursor = 0
            execution_changed = True
        elif execution and execution != buffer.execution_id:
            self._reset_for_execution(buffer, execution, active=run.is_active)
            execution_changed = True
        buffer.run = run
        stream_cleared = False
        if not run.is_active and stream_before:
            self._clear_stream(buffer)
            stream_cleared = True
        # Once the backend accepted the turn the optimistic echo is no longer
        # "sending…" — the run may last minutes and history only reloads when
        # it settles.
        settled: list[TimelineEvent] = []
        settled_changed = False
        for row in buffer.timeline:
            if row.source == "local" and row.type == "user_pending":
                data = dict(row.data) if isinstance(row.data, dict) else {}
                data["pending"] = False
                settled.append(replace(row, type="user", data=data))
                settled_changed = True
            else:
                settled.append(row)
        if settled_changed:
            buffer.timeline = settled
        changed = (
            previous_run != run
            or execution_changed
            or stream_cleared
            or settled_changed
            or buffer.approvals != approvals_before
        )
        if run.session_id == self.state.active_session_id:
            self.state.run = run
            self.state.timeline = buffer.timeline
            self.state.approvals = buffer.approvals
            if changed:
                self._emit()

    # ------------------------------------------------------------------ filters
    def set_agent_filter(self, agent: str | None) -> None:
        """Restrict the timeline to one agent (``None`` shows all)."""
        self.state.agent_filter = agent or None
        self._emit()

    def set_text_filter(self, text: str) -> None:
        """Apply a case-insensitive substring filter to the timeline."""
        self.state.text_filter = text.strip()
        self._emit()

    def visible_timeline(self, *, include_hidden: bool = False) -> list[TimelineEvent]:
        """Return the timeline rows that pass the current filters."""
        return self._filter_rows(list(self.state.timeline), include_hidden=include_hidden)

    def visible_chat(self, *, include_hidden: bool = False) -> list[TimelineEvent]:
        """Return the chat log rows: durable messages plus live notices.

        Durable chat cards (user/assistant/summary plus their tool calls) are
        always part of the chat.  Live lifecycle events only surface as slim
        system notices for run status, errors, approvals and steering; the
        detailed event timeline lives in the separate Activity view.
        """
        rows: list[TimelineEvent] = []
        for row in self.state.timeline:
            if row.source in {"message", "local", "stream"}:
                rows.append(row)
            elif row.source == "lifecycle" and row.kind in CHAT_NOTICE_KINDS:
                rows.append(row)
        buffer = self._buffers.get(self.state.active_session_id or "")
        live_row = self._live_stream_row(buffer)
        if live_row is not None:
            rows.append(live_row)
        return self._filter_rows(
            rows,
            include_hidden=include_hidden,
            allow_hidden_notice=True,
        )

    def _filter_rows(
        self,
        rows: list[TimelineEvent],
        *,
        include_hidden: bool,
        allow_hidden_notice: bool = False,
    ) -> list[TimelineEvent]:
        """Apply the shared hidden/agent/text filters to display rows."""
        if not include_hidden:
            if allow_hidden_notice:
                rows = [
                    row
                    for row in rows
                    if not row.hidden or row.kind in CHAT_NOTICE_KINDS
                ]
            else:
                rows = [row for row in rows if not row.hidden]
        agent = self.state.agent_filter
        if agent:
            rows = [row for row in rows if row.agent == agent]
        needle = self.state.text_filter.lower()
        if needle:
            rows = [
                row
                for row in rows
                if needle in row.message.lower()
                or needle in row.agent.lower()
                or needle in row.kind.lower()
                or needle in row.type.lower()
            ]
        return rows

    def agent_names(self) -> list[str]:
        """Return distinct agent names present in the active timeline."""
        timeline = self.state.timeline
        key = (id(timeline), len(timeline))
        cached = self._agent_names_cache
        if cached is not None and cached[0] == key:
            return list(cached[1])
        names = sorted({row.agent for row in timeline if row.agent})
        self._agent_names_cache = (key, names)
        return list(names)

    def usage_totals(self) -> tuple[float | None, float | None, float | None]:
        """Return cached token totals for the active durable message list."""
        messages = self.state.messages
        key = (id(messages), len(messages))
        cached = self._usage_cache
        if cached is not None and cached[0] == key:
            return cached[1]
        from ..widgets.formatting import usage_totals as compute_usage_totals

        totals = compute_usage_totals(messages)
        self._usage_cache = (key, totals)
        return totals

    # ------------------------------------------------------------------ layout
    def set_focus(self, focus: str) -> None:
        """Set the focused panel name."""
        if self.state.layout.focus != focus:
            self.state.layout.focus = focus
            self._emit()

    def set_mode(self, mode: str) -> None:
        """Mirror the modal mode into the observable layout snapshot."""
        value = str(mode or "normal")
        if self.state.layout.mode != value:
            self.state.layout.mode = value
            self._emit()

    def set_follow(self, follow: bool) -> None:
        """Set auto-follow of the latest event explicitly."""
        value = bool(follow)
        if self.state.layout.follow != value:
            self.state.layout.follow = value
            self._emit()

    def set_center_mode(self, mode: str) -> None:
        """Switch the center pane between ``chat`` and ``activity``."""
        if mode not in {"chat", "activity"}:
            mode = "chat"
        if self.state.layout.center_mode != mode:
            self.state.layout.center_mode = mode
            self._emit()

    def toggle_center_mode(self) -> str:
        """Flip chat ↔ activity and return the new mode."""
        mode = "activity" if self.state.layout.center_mode == "chat" else "chat"
        self.set_center_mode(mode)
        return mode

    def set_inspector_tab(self, tab: str) -> None:
        """Select one inspector tab."""
        if self.state.layout.inspector_tab != tab:
            self.state.layout.inspector_tab = tab
            self._emit()

    def toggle_follow(self) -> None:
        """Flip the follow-latest toggle."""
        self.state.layout.follow = not self.state.layout.follow
        self._emit()

    def set_rail_visible(self, visible: bool) -> None:
        """Show or hide the session rail."""
        if self.state.layout.rail_visible != visible:
            self.state.layout.rail_visible = visible
            self._emit()

    def set_zoom(self, zoom: bool) -> None:
        """Toggle the focused-pane zoom flag."""
        if self.state.layout.zoom != zoom:
            self.state.layout.zoom = zoom
            self._emit()

    def set_narrow_mode(self, narrow: bool) -> None:
        """Record whether the terminal is in narrow mode."""
        if self.state.layout.narrow_mode != narrow:
            self.state.layout.narrow_mode = narrow
            self._emit()

    def set_palette_open(self, open_: bool) -> None:
        """Legacy palette flag (kept for compatibility; modal is retired)."""
        if self.state.layout.palette_open != open_:
            self.state.layout.palette_open = open_
            self._emit()

    def set_help_open(self, open_: bool) -> None:
        """Record whether the help overlay is open."""
        if self.state.layout.help_open != open_:
            self.state.layout.help_open = open_
            self._emit()

    # ------------------------------------------------------------------ misc
    def set_connection(self, status: str) -> None:
        """Set the connection indicator (connecting/live/reconnecting/offline)."""
        if self.state.connection != status:
            self.state.connection = status
            self._emit()

    def set_startup_hint(self, hint: str) -> None:
        """Show a startup hint (for example starting an embedded host)."""
        value = str(hint or "")
        if self.state.startup_hint != value:
            self.state.startup_hint = value
            self._emit()

    def toast(self, text: str, level: str = "info") -> None:
        """Publish a transient bottom-bar message."""
        self.state.toast = Toast(
            text=text,
            level=level,
            serial=self.state.toast.serial + 1,
        )
        self._emit()

    def clear_toast(self, serial: int | None = None) -> None:
        """Clear the toast when it is still the one identified by ``serial``."""
        if serial is not None and self.state.toast.serial != serial:
            return
        if self.state.toast.text:
            self.state.toast = Toast(serial=self.state.toast.serial)
            self._emit()


__all__ = ["AppState", "AppStore", "LayoutState", "SessionBuffer", "Toast"]
