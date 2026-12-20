"""Formatting helpers shared by the workbench widgets.

Everything here is pure: it turns contract dataclasses and store state into
short English strings and Rich ``Text`` fragments.  Symbols always accompany
colour so the UI never relies on colour alone.
"""

from __future__ import annotations

import time
from typing import Any, Iterable

from rich.text import Text

from ..contract import ACTIVE_RUN_STATES, MessageCard, RunStatus, TimelineEvent
from ..state.events import (
    KIND_APPROVAL,
    KIND_CONTEXT,
    KIND_ERROR,
    KIND_EVENT,
    KIND_MESSAGE,
    KIND_PLAN,
    KIND_STATUS,
    KIND_STEER,
    KIND_TASK,
    KIND_TOOL,
)

# --- run / connection symbols ------------------------------------------------
SYMBOL_RUNNING = "●"
SYMBOL_IDLE = "○"
SYMBOL_DONE = "✔"
SYMBOL_ERROR = "✖"
SYMBOL_APPROVAL = "⚠"

#: Timeline row symbols per display kind (message rows split by role).
KIND_SYMBOLS: dict[str, str] = {
    KIND_MESSAGE: "◆",
    KIND_TOOL: "⚒",
    KIND_APPROVAL: "⚠",
    KIND_STEER: "➤",
    KIND_PLAN: "▸",
    KIND_TASK: "▪",
    KIND_STATUS: "●",
    KIND_ERROR: "✖",
    KIND_CONTEXT: "▤",
    KIND_EVENT: "·",
}

#: Rich styles per display kind.
KIND_STYLES: dict[str, str] = {
    KIND_MESSAGE: "",
    KIND_TOOL: "cyan",
    KIND_APPROVAL: "yellow",
    KIND_STEER: "magenta",
    KIND_PLAN: "bright_blue",
    KIND_TASK: "green",
    KIND_STATUS: "green",
    KIND_ERROR: "bold red",
    KIND_CONTEXT: "dim",
    KIND_EVENT: "dim",
}

CONNECTION_STYLES: dict[str, str] = {
    "live": "green",
    "connecting": "yellow",
    "starting": "bold yellow",
    "reconnecting": "yellow",
    "offline": "bold red",
}

_INPUT_KEYS = ("input", "input_tokens", "prompt_tokens")
_OUTPUT_KEYS = ("output", "output_tokens", "completion_tokens")
_TOTAL_KEYS = ("total", "total_tokens")

_INSPECTOR_TAB_LABELS: dict[str, str] = {
    "plan": "Plan",
    "agents": "Agents",
    "trace": "Trace",
    "usage": "Usage",
    "notes": "Notes",
}


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _first_number(usage: dict[str, Any], keys: Iterable[str]) -> float | None:
    for key in keys:
        value = _number(usage.get(key))
        if value is not None:
            return value
    return None


def usage_parts(usage: dict[str, Any] | None) -> tuple[float | None, float | None, float | None]:
    """Return ``(total, input, output)`` token counts from one usage mapping.

    ``total`` falls back to ``input + output`` when the server did not send a
    combined total.  Every element is ``None`` when the mapping has no usage.
    """
    if not isinstance(usage, dict) or not usage:
        return None, None, None
    total = _first_number(usage, _TOTAL_KEYS)
    input_tokens = _first_number(usage, _INPUT_KEYS)
    output_tokens = _first_number(usage, _OUTPUT_KEYS)
    if total is None and (input_tokens is not None or output_tokens is not None):
        total = (input_tokens or 0.0) + (output_tokens or 0.0)
    return total, input_tokens, output_tokens


def usage_totals(
    messages: Iterable[MessageCard],
) -> tuple[float | None, float | None, float | None]:
    """Sum token usage across durable message cards.

    Returns ``(None, None, None)`` when no message carries usage data.
    """
    total = 0.0
    input_total = 0.0
    output_total = 0.0
    seen = False
    seen_input = False
    seen_output = False
    for card in messages:
        card_total, card_input, card_output = usage_parts(card.usage)
        if card_total is None and card_input is None and card_output is None:
            continue
        seen = True
        if card_total is not None:
            total += card_total
        if card_input is not None:
            input_total += card_input
            seen_input = True
        if card_output is not None:
            output_total += card_output
            seen_output = True
    if not seen:
        return None, None, None
    return total, (input_total if seen_input else None), (output_total if seen_output else None)


def format_tokens(value: float | int | None) -> str:
    """Compact token count (``128.4k``) or an em dash when unknown."""
    if value is None:
        return "—"
    number = float(value)
    if number < 1000:
        return str(int(number))
    if number < 1_000_000:
        return f"{number / 1000:.1f}k"
    return f"{number / 1_000_000:.1f}M"


def format_elapsed(seconds: float | None) -> str:
    """Format a duration as ``MM:SS`` (minutes may exceed 59)."""
    if seconds is None:
        return "00:00"
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def format_timestamp(timestamp: float | None) -> str:
    """Format a UNIX timestamp as local ``HH:MM`` (``--:--`` when missing)."""
    if timestamp is None:
        return "--:--"
    try:
        return time.strftime("%H:%M", time.localtime(timestamp))
    except (OverflowError, OSError, ValueError):
        return "--:--"


def run_indicator(run: RunStatus | None, now: float | None = None) -> tuple[str, str]:
    """Return the top-bar run indicator text and its Rich style.

    Forms: ``● running MM:SS``, ``○ idle``, ``✔ done``, ``✖ error``.
    """
    now = time.time() if now is None else now
    if run is None:
        return f"{SYMBOL_IDLE} idle", "dim"
    if run.is_active:
        label = (run.status or "running").strip() or "running"
        elapsed = format_elapsed(now - run.started_at) if run.started_at else "00:00"
        return f"{SYMBOL_RUNNING} {label} {elapsed}", "bold green"
    status = (run.status or "").strip().lower()
    if status in {"completed", "done"}:
        return f"{SYMBOL_DONE} done", "green"
    if status in {"failed", "error"}:
        return f"{SYMBOL_ERROR} error", "bold red"
    return f"{SYMBOL_IDLE} idle", "dim"


def session_symbol(status: str | None) -> str:
    """Rail symbol: filled dot for an in-flight run, hollow dot otherwise."""
    return SYMBOL_RUNNING if (status or "") in ACTIVE_RUN_STATES else SYMBOL_IDLE


def event_symbol(event: TimelineEvent) -> str:
    """Return the row symbol for one timeline event."""
    if event.kind == KIND_MESSAGE:
        return "❯" if event.type in {"user", "user_pending"} else "◆"
    return KIND_SYMBOLS.get(event.kind, "·")


def event_style(event: TimelineEvent) -> str:
    """Return the Rich style for one timeline event's symbol."""
    return KIND_STYLES.get(event.kind, "")


def agent_label(agent: str) -> str:
    """Render an agent name for the timeline (``@name``, or ``you``)."""
    name = (agent or "").strip()
    if not name:
        return "—"
    if name in {"you", "user"}:
        return "you"
    return f"@{name}"


def collapse_text(text: str) -> str:
    """Collapse a multi-line message into one timeline row."""
    return " ".join((text or "").split())


def tool_call_preview(tool: dict[str, Any]) -> str:
    """Compact one-line preview of a tool call for the chat log.

    Renders ``name(k=v, ...) → short result`` with long values clipped so a
    tool-heavy turn stays scannable.
    """
    name = str(tool.get("name") or "tool")
    arguments = tool.get("arguments")
    parts: list[str] = []
    if isinstance(arguments, dict):
        for key in list(arguments)[:3]:
            value = arguments[key]
            if isinstance(value, (dict, list)):
                rendered = collapse_text(str(value))
            else:
                rendered = collapse_text(str(value))
            parts.append(f"{key}={truncate(rendered, 48)}")
    elif isinstance(arguments, str) and arguments.strip():
        parts.append(truncate(collapse_text(arguments), 72))
    result = tool.get("result")
    suffix = ""
    if isinstance(result, str) and result.strip():
        suffix = f" → {truncate(collapse_text(result), 48)}"
    call = f"{name}({', '.join(parts)})" if parts else name
    return f"{call}{suffix}"


def truncate(text: str, width: int) -> str:
    """Clip ``text`` to ``width`` cells with an ellipsis when needed."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1] + "…"


def inspector_tab_label(tab: str) -> str:
    """Display label for one inspector tab key."""
    return _INSPECTOR_TAB_LABELS.get(tab, tab.capitalize())


__all__ = [
    "CONNECTION_STYLES",
    "KIND_STYLES",
    "KIND_SYMBOLS",
    "SYMBOL_APPROVAL",
    "SYMBOL_DONE",
    "SYMBOL_ERROR",
    "SYMBOL_IDLE",
    "SYMBOL_RUNNING",
    "agent_label",
    "collapse_text",
    "event_style",
    "event_symbol",
    "format_elapsed",
    "format_timestamp",
    "format_tokens",
    "inspector_tab_label",
    "run_indicator",
    "session_symbol",
    "tool_call_preview",
    "truncate",
    "usage_parts",
    "usage_totals",
]
