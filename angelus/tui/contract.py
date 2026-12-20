"""Shared data contract between the TUI transport, state and widgets.

The terminal workbench is split into four layers:

* ``client.py`` (transport) turns HTTP/SSE frames into the frozen dataclasses
  defined here.  It is the only module that builds URLs or speaks JSON.
* ``state/events.py`` normalizes server frames and chat cards into
  :class:`TimelineEvent` rows that the checklist-style widgets render.
* ``state/store.py`` owns the observable :class:`AppState` snapshot and the
  per-session timeline buffers.
* Textual widgets read the store snapshot and call :class:`BackendClient`.

Keeping the protocol in one importable module lets the transport, state and
UI be developed and tested independently.  This module must not import
Textual, httpx or FastAPI so it stays trivially testable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol, runtime_checkable


# Run states that the backend reports while an attempt is still in flight.
# Mirrors ``is_active_state`` in ``angelus.modules.execution_module``.
ACTIVE_RUN_STATES: frozenset[str] = frozenset(
    {
        "queued",
        "preparing",
        "materializing_tools",
        "connecting_mcp",
        "materializing_swarm",
        "loading_context",
        "running",
        "stopping",
        "force_stopping",
    }
)

# Terminal states reported by ``GET /api/runs/{session_id}/status``.
TERMINAL_RUN_STATES: frozenset[str] = frozenset(
    {"idle", "completed", "done", "stopped", "interrupted", "failed", "error"}
)


def _number(value: object) -> float | None:
    """Return a float for JSON numbers, rejecting booleans and strings."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _integer(value: object) -> int | None:
    """Return an int for non-boolean integer JSON numbers."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


@dataclass(frozen=True)
class SessionBrief:
    """One durable session identity as shown in the left rail."""

    id: str
    name: str
    project_path: str | None = None
    project_id: str | None = None
    status: str = "idle"
    created_at: float | None = None
    updated_at: float | None = None
    last_activity_at: float | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "SessionBrief":
        """Build a brief from one ``GET /api/sessions`` item."""
        identifier = str(payload.get("id") or "")
        return cls(
            id=identifier,
            name=str(payload.get("name") or identifier),
            project_path=payload.get("project_path"),
            project_id=payload.get("project_id"),
            status=str(payload.get("status") or "idle"),
            created_at=_number(payload.get("created_at")),
            updated_at=_number(payload.get("updated_at")),
            last_activity_at=_number(payload.get("last_activity_at")),
        )

    @property
    def is_active_run(self) -> bool:
        """Whether this session currently has an attempt in flight."""
        return self.status in ACTIVE_RUN_STATES


@dataclass(frozen=True)
class RunStatus:
    """Snapshot of ``GET /api/runs/{session_id}/status``."""

    session_id: str
    status: str = "idle"
    active: bool = False
    run_id: str | None = None
    execution_id: str | None = None
    attempt: int | None = None
    started_at: float | None = None
    finished_at: float | None = None
    error: str | None = None

    @classmethod
    def from_api(cls, session_id: str, payload: dict[str, Any]) -> "RunStatus":
        """Build a status snapshot from one status response body."""
        status = str(payload.get("status") or payload.get("state") or "idle")
        active = payload.get("active")
        if not isinstance(active, bool):
            active = status in ACTIVE_RUN_STATES
        return cls(
            session_id=str(payload.get("session_id") or session_id),
            status=status,
            active=active,
            run_id=payload.get("run_id"),
            execution_id=payload.get("execution_id"),
            attempt=_integer(payload.get("attempt")),
            started_at=_number(payload.get("started_at")),
            finished_at=_number(payload.get("finished_at")),
            error=payload.get("error") or None,
        )

    @property
    def is_active(self) -> bool:
        """Whether the snapshot says an attempt is still running."""
        return self.active or self.status in ACTIVE_RUN_STATES


@dataclass(frozen=True)
class MessageCard:
    """One durable chat message card from ``GET /api/sessions/{id}/messages``."""

    role: str
    agent: str = ""
    content: str = ""
    reasoning: str = ""
    tools: tuple[dict[str, Any], ...] = ()
    images: tuple[dict[str, Any], ...] = ()
    timeline: int | None = None
    created_at: float | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    model_duration_ms: float | None = None
    round_duration_ms: float | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any], default_agent: str = "") -> "MessageCard":
        """Build a message card from one message entry."""
        tools = payload.get("tools")
        images = payload.get("images")
        usage = payload.get("usage")
        return cls(
            role=str(payload.get("role") or "assistant"),
            agent=str(payload.get("agent") or default_agent),
            content=str(payload.get("content") or ""),
            reasoning=str(payload.get("reasoning") or ""),
            tools=tuple(item for item in tools if isinstance(item, dict))
            if isinstance(tools, list)
            else (),
            images=tuple(item for item in images if isinstance(item, dict))
            if isinstance(images, list)
            else (),
            timeline=_integer(payload.get("timeline")),
            created_at=_number(payload.get("created_at")),
            usage=dict(usage) if isinstance(usage, dict) else {},
            model_duration_ms=_number(payload.get("model_duration_ms")),
            round_duration_ms=_number(payload.get("round_duration_ms")),
        )


@dataclass(frozen=True)
class TimelineEvent:
    """One display row of the merged timeline (chat + live lifecycle events)."""

    kind: str
    source: str
    type: str
    agent: str = ""
    timestamp: float | None = None
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    seq: int | None = None
    hidden: bool = False

    @property
    def is_message(self) -> bool:
        """Whether this row came from a durable chat card."""
        return self.source == "message"


@dataclass(frozen=True)
class StreamFrame:
    """One decoded ``events/combined`` SSE frame."""

    channel: str
    cursor: int | None = None
    event: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class BackendClient(Protocol):
    """Transport protocol the TUI talks to.

    ``client.HttpBackendClient`` is the production implementation.  Tests
    supply a fake object exposing the same coroutine methods and the
    ``stream_combined`` async iterator.
    """

    base_url: str

    async def list_sessions(self) -> list[SessionBrief]:
        """Return every durable session."""
        ...

    async def create_session(
        self,
        name: str,
        *,
        project_id: str | None = None,
        project_path: str | None = None,
    ) -> SessionBrief:
        """Create one empty session workspace."""
        ...

    async def get_messages(
        self,
        session_id: str,
        *,
        agent: str | None = None,
        limit: int = 200,
    ) -> list[MessageCard]:
        """Return the chronological chat cards for one session."""
        ...

    async def get_run_status(self, session_id: str) -> RunStatus:
        """Return the current run status snapshot for one session."""
        ...

    async def send_message(
        self,
        session_id: str,
        message: str,
        *,
        target_agent: str | None = None,
        connector_id: str | None = None,
    ) -> RunStatus:
        """Start one attempt with the supplied operator message."""
        ...

    async def stop_run(
        self,
        session_id: str,
        *,
        force: bool = False,
        reason: str = "user_requested",
    ) -> dict[str, Any]:
        """Request a graceful or forced stop of the live attempt."""
        ...

    async def control_run(
        self,
        session_id: str,
        *,
        action: str = "steer",
        message: str = "",
        agent_id: str = "all",
        reason: str = "user_requested",
    ) -> dict[str, Any]:
        """Apply one runtime control action (steer/invoke/stop/force_stop)."""
        ...

    async def resolve_mcp_approval(
        self,
        session_id: str,
        approval_id: str,
        *,
        decision: str,
        remember: bool = False,
        content: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve one pending MCP sampling/elicitation approval request."""
        ...

    def stream_combined(
        self,
        session_id: str,
        *,
        graph_cursor: int = 0,
        event_cursor: int = 0,
        ephemeral_cursor: int | None = None,
    ) -> AsyncIterator[StreamFrame]:
        """Iterate decoded frames from ``GET /api/sessions/{id}/events/combined``."""
        ...

    async def get_version(self) -> str:
        """Return the backend version string."""
        ...

    async def aclose(self) -> None:
        """Release the HTTP client resources."""
        ...


__all__ = [
    "ACTIVE_RUN_STATES",
    "TERMINAL_RUN_STATES",
    "BackendClient",
    "MessageCard",
    "RunStatus",
    "SessionBrief",
    "StreamFrame",
    "TimelineEvent",
]
