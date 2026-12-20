"""Normalize server frames and chat cards into timeline events.

The backend emits several heterogeneous shapes:

* durable journal records (``{"seq": 1, "type": "agent:tool_started", ...}``)
* terminal transport events (``{"event": "done", ...}`` / ``stopped`` / ``error``)
* ephemeral transport deltas (``{"ephemeral": true, "type": "agent:stream_delta", ...}``)
* run-graph overlay events (``{"kind": "angelus.run-graph-event", ...}``)
* durable chat cards (from ``GET /api/sessions/{id}/messages``)

This module is the single place that knows those shapes.  Widgets render
:class:`~angelus.tui.contract.TimelineEvent` rows only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..contract import MessageCard, StreamFrame, TimelineEvent


# Display kinds.  The widget picks a symbol and a style per kind.
KIND_MESSAGE = "message"
KIND_TOOL = "tool"
KIND_PLAN = "plan"
KIND_TASK = "task"
KIND_APPROVAL = "approval"
KIND_STEER = "steer"
KIND_STATUS = "status"
KIND_ERROR = "error"
KIND_CONTEXT = "context"
KIND_EVENT = "event"

# Lifecycle types that the default timeline hides as low-signal plumbing.
# They still exist in the server journal; ``include_hidden`` exposes them.
HIDDEN_TYPES: frozenset[str] = frozenset(
    {
        "agent:start",
        "agent:round",
        "agent:usage",
        "agent:internal_usage",
        "agent:llm_request",
        "agent:remote_request",
        "agent:model_response",
        "agent:internal_response",
        "agent:internal_failed",
        "agent:submitted",
        "agent:completion_requested",
        "agent:context_checkpoint",
        "agent:complete",
        "agent:completed",
        "agent:stopped",
        # Execution plumbing: only terminal facts and execution_started are
        # shown; intermediate state transitions are low-signal noise.
        "execution_state_changed",
        "mcp_snapshot_selected",
        "execution_started",
    }
)

_TOOL_TYPES: frozenset[str] = frozenset(
    {
        "agent:tool_started",
        "agent:tool_call_started",
        "agent:tool_call_ready",
        "agent:tools_requested",
        "agent:tools_completed",
    }
)

_ERROR_TYPES: frozenset[str] = frozenset(
    {
        "error",
        "agent:error",
        "agent:failed",
        "agent:model_failed",
        "execution_failed",
    }
)

_APPROVAL_TYPES: frozenset[str] = frozenset(
    {"mcp_approval_requested", "mcp_approval_resolved"}
)

_STATUS_TYPES: frozenset[str] = frozenset(
    {"done", "stopped", "execution_completed", "execution_stopped"}
)

# Ephemeral deltas are token/chatter streams.  They update cursors but are
# not appended to the timeline as separate rows.
_IGNORED_EPHEMERAL: frozenset[str] = frozenset(
    {
        "agent:stream_delta",
        "agent:reasoning_delta",
        "agent:tool_call_started",
        "agent:tool_call_ready",
        "agent:tool_started",
        "agent:tools_completed",
    }
)


#: Lifecycle kinds that surface as slim system notices inside the chat log.
#: Tool/plan/task/event rows stay in the Activity (event timeline) view.
CHAT_NOTICE_KINDS: frozenset[str] = frozenset(
    {KIND_STATUS, KIND_ERROR, KIND_APPROVAL, KIND_STEER}
)


def classify_type(event_type: str) -> tuple[str, bool]:
    """Map one effective lifecycle event type to ``(kind, hidden)``.

    Args:
        event_type: The effective type, i.e. ``type`` for lifecycle records
            and ``event`` for terminal transport events.

    Returns:
        The display kind and whether the row is hidden by default.
    """
    hidden = event_type in HIDDEN_TYPES
    if event_type in _ERROR_TYPES:
        return KIND_ERROR, False
    if event_type in _APPROVAL_TYPES:
        return KIND_APPROVAL, False
    if event_type in _TOOL_TYPES:
        return KIND_TOOL, False
    if event_type in _STATUS_TYPES or event_type == "stopped":
        return KIND_STATUS, False
    if event_type == "execution_started":
        return KIND_STATUS, False
    if event_type.startswith(("graph:", "execution_", "mcp_")):
        return KIND_EVENT, True
    if event_type == "agent:control" or event_type == "agent:steer_applied":
        return KIND_STEER, False
    if event_type.startswith("plan:"):
        return KIND_PLAN, hidden
    if event_type.startswith("task:"):
        return KIND_TASK, hidden
    if event_type.startswith("context:compact_"):
        return KIND_CONTEXT, False
    if event_type.startswith(("dynamic:", "swarm:")):
        return KIND_EVENT, hidden
    return KIND_EVENT, hidden


def _tool_name(data: dict[str, Any]) -> str:
    """Best-effort tool name from a tool-related event payload."""
    for key in ("name", "tool_name", "tool"):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    calls = data.get("tool_calls")
    if isinstance(calls, list):
        names = [
            str(call.get("name") or call.get("tool") or "tool")
            for call in calls
            if isinstance(call, dict)
        ]
        if names:
            return ", ".join(dict.fromkeys(names))
    return ""


def _summarize(event_type: str, raw: dict[str, Any], data: dict[str, Any]) -> str:
    """Build the human message for one lifecycle event."""
    message = raw.get("message") or data.get("message")
    if event_type in _TOOL_TYPES:
        return _tool_name(data) or str(message or "tool call")
    if event_type in _APPROVAL_TYPES:
        server = str(data.get("server") or "")
        capability = str(data.get("capability") or "")
        label = f"{server} · {capability}" if server and capability else (server or capability)
        if event_type == "mcp_approval_resolved":
            decision = str(data.get("decision") or "")
            if label and decision:
                return f"{label} · {decision}"
            if label:
                return f"{label} resolved"
            if decision:
                return f"approval {decision}"
        if label:
            return label
        if message:
            return str(message)
        return "approval requested" if event_type == "mcp_approval_requested" else "approval resolved"
    if event_type in _ERROR_TYPES:
        return str(message or data.get("error") or "run failed")
    if event_type == "agent:retry":
        attempt = data.get("attempt")
        return str(message or (f"retry attempt {attempt}" if attempt else "retrying"))
    if event_type == "agent:control":
        action = str(data.get("action") or "")
        if action == "steer":
            return str(message or "steer")
        return str(message or action or event_type)
    if event_type == "agent:steer_applied":
        messages = data.get("messages")
        if isinstance(messages, list) and messages:
            return str(messages[-1])
        return str(message or "steer applied")
    if event_type.startswith("plan:"):
        return str(message or data.get("title") or data.get("status") or event_type)
    if event_type.startswith("task:"):
        return str(message or data.get("title") or data.get("name") or event_type)
    if event_type.startswith("context:compact_"):
        return str(message or event_type)
    if event_type == "execution_started":
        return "run started"
    if event_type in {"done", "execution_completed"}:
        return str(message or "run completed")
    if event_type in {"stopped", "execution_stopped"}:
        return str(message or "run stopped")
    return str(message or data.get("error") or event_type)


def _event_timestamp(raw: dict[str, Any]) -> float | None:
    """Return a numeric timestamp when the payload carries one."""
    value = raw.get("timestamp")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    data = raw.get("data")
    if isinstance(data, dict):
        nested = data.get("timestamp") or data.get("created_at")
        if isinstance(nested, (int, float)) and not isinstance(nested, bool):
            return float(nested)
    return None


@dataclass(frozen=True)
class StreamDelta:
    """One live text delta carried by the ephemeral lifecycle channel."""

    agent: str
    channel: str
    delta: str
    round: int | None = None


@dataclass(frozen=True)
class FrameResult:
    """Outcome of normalizing one ``StreamFrame``."""

    event: TimelineEvent | None = None
    delta: StreamDelta | None = None
    closed: bool = False
    cursor: int | None = None
    ephemeral_cursor: int | None = None


def normalize_frame(frame: StreamFrame) -> FrameResult:
    """Normalize one combined SSE frame.

    Args:
        frame: Decoded frame from ``BackendClient.stream_combined``.

    Returns:
        The timeline event to append (if any), the closed flag for control
        frames, and the cursor update for the frame's channel.
    """
    raw = frame.event if isinstance(frame.event, dict) else {}
    if frame.channel == "graph":
        sequence = raw.get("sequence")
        cursor = frame.cursor
        if cursor is None and isinstance(sequence, int) and not isinstance(sequence, bool):
            cursor = sequence
        return FrameResult(cursor=cursor)
    if frame.channel == "control":
        event_cursor = raw.get("event_cursor")
        ephemeral_cursor = raw.get("ephemeral_cursor")
        return FrameResult(
            closed=bool(raw.get("closed")),
            cursor=event_cursor if isinstance(event_cursor, int) else None,
            ephemeral_cursor=ephemeral_cursor if isinstance(ephemeral_cursor, int) else None,
        )

    data = raw.get("data")
    data = dict(data) if isinstance(data, dict) else {}

    if raw.get("ephemeral"):
        ephemeral_cursor = raw.get("ephemeral_sequence")
        if not isinstance(ephemeral_cursor, int) or isinstance(ephemeral_cursor, bool):
            ephemeral_cursor = frame.cursor
        effective = str(raw.get("type") or raw.get("event") or "")
        if effective == "agent:stream_delta":
            delta_text = data.get("delta")
            if isinstance(delta_text, str) and delta_text:
                round_value = data.get("round")
                round_number = (
                    round_value
                    if isinstance(round_value, int) and not isinstance(round_value, bool)
                    else None
                )
                return FrameResult(
                    ephemeral_cursor=ephemeral_cursor,
                    delta=StreamDelta(
                        agent=str(raw.get("agent") or data.get("agent") or ""),
                        channel=str(data.get("channel") or "content"),
                        delta=delta_text,
                        round=round_number,
                    ),
                )
        if effective in _APPROVAL_TYPES:
            return FrameResult(
                event=TimelineEvent(
                    kind=KIND_APPROVAL,
                    source="lifecycle",
                    type=effective,
                    agent=str(raw.get("agent") or data.get("agent") or ""),
                    timestamp=_event_timestamp(raw),
                    message=_summarize(effective, raw, data),
                    data=data,
                    seq=None,
                    hidden=False,
                ),
                ephemeral_cursor=ephemeral_cursor,
            )
        return FrameResult(ephemeral_cursor=ephemeral_cursor)

    event_name = raw.get("event")
    if event_name == "lifecycle" or not event_name:
        effective = str(raw.get("type") or "")
    else:
        effective = str(event_name)
    if not effective:
        return FrameResult(cursor=frame.cursor)

    kind, hidden = classify_type(effective)
    seq = raw.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool):
        seq = frame.cursor
    return FrameResult(
        event=TimelineEvent(
            kind=kind,
            source="lifecycle",
            type=effective,
            agent=str(raw.get("agent") or data.get("agent") or ""),
            timestamp=_event_timestamp(raw),
            message=_summarize(effective, raw, data),
            data=data,
            seq=seq,
            hidden=hidden,
        ),
        cursor=seq,
    )


def message_to_events(card: MessageCard) -> list[TimelineEvent]:
    """Convert one durable chat card into timeline rows.

    Assistant cards with tool calls produce a message row followed by one
    tool row per call, so the merged timeline shows tool activity in place.
    """
    if card.role == "user":
        return [
            TimelineEvent(
                kind=KIND_MESSAGE,
                source="message",
                type="user",
                agent=card.agent or "you",
                timestamp=card.created_at,
                message=card.content,
                data={"role": "user", "images": list(card.images)},
            )
        ]
    if card.role == "system":
        return [
            TimelineEvent(
                kind=KIND_CONTEXT,
                source="message",
                type="summary",
                agent=card.agent,
                timestamp=card.created_at,
                message=card.content,
                data={"role": "system"},
            )
        ]
    events: list[TimelineEvent] = []
    if card.content or card.reasoning or not card.tools:
        events.append(
            TimelineEvent(
                kind=KIND_MESSAGE,
                source="message",
                type="assistant",
                agent=card.agent,
                timestamp=card.created_at,
                message=card.content,
                data={
                    "role": "assistant",
                    "reasoning": card.reasoning,
                    "usage": dict(card.usage),
                },
            )
        )
    for index, tool in enumerate(card.tools):
        name = str(tool.get("name") or "tool")
        events.append(
            TimelineEvent(
                kind=KIND_TOOL,
                source="message",
                type="tool_call",
                agent=card.agent,
                timestamp=card.created_at,
                message=name,
                data={"tool": dict(tool), "call_index": index},
            )
        )
    return events


__all__ = [
    "CHAT_NOTICE_KINDS",
    "HIDDEN_TYPES",
    "FrameResult",
    "StreamDelta",
    "classify_type",
    "message_to_events",
    "normalize_frame",
]
