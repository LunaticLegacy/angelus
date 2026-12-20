"""Pending MCP approval overlay: queue, details and allow / reject keys.

The backend blocks one MCP ``sampling`` / ``elicitation`` request for at most
:data:`APPROVAL_TIMEOUT_SECONDS` seconds and publishes it as a live
``mcp_approval_requested`` event.  The TUI keeps those requests in
``store.state.approvals``; this modal renders the queue and calls back into
:meth:`angelus.tui.app.AngelusTui.resolve_approval`.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Mapping
from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from .base import TuiAware

#: Seconds the backend waits for a decision on one pending approval.
APPROVAL_TIMEOUT_SECONDS = 300.0

CAPABILITY_SAMPLING = "sampling"
CAPABILITY_ELICITATION = "elicitation"

#: Keys shown in the overlay footer while no field is being edited.
APPROVAL_HINT = (
    "y allow once · a allow + remember (sampling) · n reject · "
    "j/k queue · Tab field · i edit · Esc dismiss"
)

#: Footer template while an elicitation field input has focus.
APPROVAL_EDIT_HINT = "Editing {field} · Enter save · Esc back · Tab next field"

APPROVAL_FIELD_PLACEHOLDER = "Field value…  (Enter save · Esc back)"

#: Toast shown when ``a`` is pressed on a non-sampling approval.
REMEMBER_SAMPLING_ONLY_TOAST = "allow + remember is sampling-only."


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------
def approval_remaining_seconds(
    approval: Mapping[str, Any],
    *,
    now: float | None = None,
    timeout: float = APPROVAL_TIMEOUT_SECONDS,
) -> int:
    """Return the whole seconds left before the server times out ``approval``.

    Args:
        approval: One pending approval mapping (``created_at`` in UNIX seconds).
        now: Clock override for tests; defaults to :func:`time.time`.
        timeout: Server-side approval window in seconds.

    Returns:
        An integer in ``[0, timeout]``.  A missing or malformed ``created_at``
        counts as "just created", i.e. the full window remains.
    """
    clock = time.time() if now is None else float(now)
    limit = float(timeout)
    if limit <= 0:
        return 0
    created_raw = approval.get("created_at")
    try:
        created_at = float(created_raw) if created_raw is not None else clock
    except (TypeError, ValueError):
        created_at = clock
    remaining = limit - (clock - created_at)
    if remaining <= 0:
        return 0
    return int(math.ceil(min(remaining, limit)))


def approval_fields(approval: Mapping[str, Any]) -> list[str]:
    """Return the elicitation fields the server declared for ``approval``.

    Sampling approvals (and malformed details) declare no fields.
    """
    if str(approval.get("capability") or "") != CAPABILITY_ELICITATION:
        return []
    details = approval.get("details")
    raw = details.get("fields") if isinstance(details, Mapping) else None
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return []
    fields: list[str] = []
    for item in raw:
        name = str(item)
        if name and name not in fields:
            fields.append(name)
    return fields


def _detail_label(key: str) -> str:
    """Human label for one extra ``details`` key (``max_tokens`` → Max tokens)."""
    return key.replace("_", " ").strip().capitalize()


def _detail_value(value: Any) -> str:
    """Render one detail value as a single display string."""
    if isinstance(value, (list, tuple, set, frozenset)):
        return ", ".join(str(item) for item in value)
    if isinstance(value, Mapping):
        return ", ".join(f"{key}={item}" for key, item in value.items())
    return str(value)


def approval_detail_lines(
    approval: Mapping[str, Any],
    *,
    now: float | None = None,
    values: Mapping[str, str] | None = None,
    timeout: float = APPROVAL_TIMEOUT_SECONDS,
) -> list[str]:
    """Render the body lines for one pending approval.

    Args:
        approval: One pending approval mapping (``server``, ``agent``,
            ``capability``, ``details``, ``created_at``).
        now: Clock override for tests.
        values: Field values collected so far, keyed by elicitation field.
        timeout: Server-side approval window in seconds.

    Returns:
        Plain text lines: server, agent, capability, remaining seconds out of
        the window, then sampling ``max_tokens`` / details or the elicitation
        declared fields with their collected values.
    """
    capability = str(approval.get("capability") or "unknown")
    details = approval.get("details")
    detail_map: Mapping[str, Any] = details if isinstance(details, Mapping) else {}
    collected = values if isinstance(values, Mapping) else {}
    remaining = approval_remaining_seconds(approval, now=now, timeout=timeout)

    lines = [
        f"Server: {approval.get('server') or 'unknown'}",
        f"Agent: {approval.get('agent') or 'unknown'}",
        f"Capability: {capability}",
        f"Time left: {remaining}s of {int(float(timeout))}s",
    ]

    if capability == CAPABILITY_ELICITATION:
        fields = approval_fields(approval)
        if fields:
            lines.append("Fields: " + ", ".join(fields))
            for name in fields:
                value = str(collected.get(name, "") or "")
                lines.append(f"  {name} = {value if value else '(empty)'}")
        else:
            lines.append("Fields: (none declared)")

    extra_keys = [
        key
        for key in detail_map
        if key not in {"fields"} and detail_map.get(key) not in (None, "", [], {})
    ]
    extra_keys.sort(key=lambda key: (key != "max_tokens", str(key)))
    for key in extra_keys:
        lines.append(f"{_detail_label(str(key))}: {_detail_value(detail_map[key])}")
    return lines


def approval_decision_payload(
    approval: Mapping[str, Any],
    decision: str,
    *,
    remember: bool = False,
    content: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the keyword payload for ``tui.resolve_approval``.

    Args:
        approval: One pending approval mapping (needs ``id`` and ``capability``).
        decision: ``"allow"`` or ``"reject"``.
        remember: Remember the decision for the rest of the attempt; only
            honoured for sampling approvals that are allowed.
        content: Elicitation field values collected from the user; only kept
            for allowed elicitation approvals and only for declared fields.

    Returns:
        ``{"approval_id", "decision", "remember", "content"}`` suitable for
        ``await tui.resolve_approval(**payload)``.

    Raises:
        ValueError: When ``decision`` is unsupported or the approval has no id.
    """
    normalized = str(decision or "").strip().lower()
    if normalized not in {"allow", "reject"}:
        raise ValueError(f"unsupported approval decision: {decision!r}")
    approval_id = str(approval.get("id") or "")
    if not approval_id:
        raise ValueError("approval is missing an id")

    capability = str(approval.get("capability") or "")
    allow = normalized == "allow"
    payload: dict[str, Any] = {
        "approval_id": approval_id,
        "decision": normalized,
        "remember": bool(remember) and allow and capability == CAPABILITY_SAMPLING,
        "content": None,
    }
    if allow and capability == CAPABILITY_ELICITATION:
        declared = approval_fields(approval)
        allowed = set(declared)
        raw = content if isinstance(content, Mapping) else {}
        payload["content"] = {
            str(key): "" if value is None else str(value)
            for key, value in raw.items()
            if not allowed or str(key) in allowed
        }
    return payload


# ---------------------------------------------------------------------------
# Widget
# ---------------------------------------------------------------------------
class _ApprovalContainer(Vertical):
    """Focusable box so overlay keys keep working after editing a field."""

    can_focus = True


class ApprovalOverlay(TuiAware, ModalScreen[bool]):
    """Modal queue for pending MCP ``sampling`` / ``elicitation`` approvals.

    Dismisses with ``True`` when at least one approval was resolved while the
    overlay was open, otherwise ``False``.
    """

    AUTO_FOCUS = "#approval-container"

    BINDINGS = [
        Binding("escape", "cancel", "Dismiss", show=False),
        Binding("y", "allow_once", "Allow once", show=False),
        Binding("a", "allow_remember", "Allow + remember", show=False),
        Binding("n", "reject", "Reject", show=False),
        Binding("j", "next_approval", "Next approval", show=False),
        Binding("down", "next_approval", "Next approval", show=False),
        Binding("k", "previous_approval", "Previous approval", show=False),
        Binding("up", "previous_approval", "Previous approval", show=False),
        Binding("tab", "next_field", "Next field", show=False),
        Binding("shift+tab", "previous_field", "Previous field", show=False),
        Binding("i", "edit_field", "Edit field", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._index = 0
        self._current_id: str | None = None
        self._field_index = 0
        self._editing = False
        self._busy = False
        self._resolved_any = False
        self._dismissed = False
        self._values: dict[str, dict[str, str]] = {}
        self._input: Input | None = None

    # ------------------------------------------------------------------ compose
    def compose(self) -> ComposeResult:
        with _ApprovalContainer(id="approval-container"):
            yield Static("", id="approval-title", markup=False)
            yield Static("", id="approval-body", markup=False)
            yield Static("", id="approval-fields", markup=False)
            yield Input(id="approval-field-input", placeholder=APPROVAL_FIELD_PLACEHOLDER)
            yield Static(APPROVAL_HINT, id="approval-hint", markup=False)

    def on_mount(self) -> None:
        try:
            self._input = self.query_one("#approval-field-input", Input)
        except Exception:  # pragma: no cover - defensive
            self._input = None
        self._hide_input()
        self._focus_overlay()
        self._subscribe_store()

    def on_unmount(self) -> None:
        self._unsubscribe_store()

    # ------------------------------------------------------------------ state
    def _approvals(self) -> list[dict[str, Any]]:
        """Current pending approvals snapshot from the store."""
        try:
            approvals = self.tui.store.state.approvals
        except Exception:  # pragma: no cover - defensive
            return []
        return [item for item in (approvals or []) if isinstance(item, dict)]

    def _current(self) -> dict[str, Any] | None:
        """The approval the overlay is currently showing, if any."""
        approvals = self._approvals()
        if not approvals:
            return None
        index = max(0, min(self._index, len(approvals) - 1))
        return approvals[index]

    def _current_fields(self) -> list[str]:
        approval = self._current()
        return approval_fields(approval) if approval is not None else []

    def _current_field(self) -> str | None:
        fields = self._current_fields()
        if not fields:
            return None
        index = max(0, min(self._field_index, len(fields) - 1))
        return fields[index]

    def _values_for(self, approval_id: str) -> dict[str, str]:
        return self._values.setdefault(approval_id, {})

    # ------------------------------------------------------------------ render
    def refresh_from_store(self) -> None:
        """Re-render from the store; dismiss once the queue is empty."""
        if self._dismissed:
            return
        approvals = self._approvals()
        if not approvals:
            self._dismiss()
            return
        self._index = max(0, min(self._index, len(approvals) - 1))
        current = approvals[self._index]
        current_id = str(current.get("id") or "")
        if current_id != self._current_id:
            self._current_id = current_id
            self._field_index = 0
            if self._editing:
                self._stop_editing()
        self._paint(approvals, current)

    def _paint(self, approvals: list[dict[str, Any]], approval: dict[str, Any]) -> None:
        total = len(approvals)
        position = self._index + 1
        capability = str(approval.get("capability") or "unknown")
        approval_id = str(approval.get("id") or "")
        values = self._values.get(approval_id, {})

        self._update(
            "#approval-title",
            f"Approval {position}/{total} · {capability}",
        )
        self._update(
            "#approval-body",
            "\n".join(approval_detail_lines(approval, values=values)),
        )
        self._update("#approval-fields", self._fields_text(approval, values))
        self._update("#approval-hint", self._hint_text())

    def _fields_text(self, approval: dict[str, Any], values: Mapping[str, str]) -> str:
        fields = approval_fields(approval)
        if not fields:
            self._field_index = 0
            return ""
        self._field_index = max(0, min(self._field_index, len(fields) - 1))
        lines: list[str] = []
        for index, name in enumerate(fields):
            marker = ">" if index == self._field_index else " "
            value = str(values.get(name, "") or "")
            lines.append(f"{marker} {name} = {value if value else '(empty)'}")
        return "\n".join(lines)

    def _hint_text(self) -> str:
        if self._editing:
            field = self._current_field()
            if field:
                return APPROVAL_EDIT_HINT.format(field=field)
        return APPROVAL_HINT

    def _dismiss(self) -> None:
        """Dismiss the overlay once, reporting whether anything was resolved."""
        if self._dismissed:
            return
        self._dismissed = True
        self.dismiss(self._resolved_any)

    def _update(self, selector: str, text: str) -> None:
        try:
            self.query_one(selector, Static).update(text)
        except Exception:  # pragma: no cover - defensive
            pass

    # ------------------------------------------------------------------ focus
    def _focus_overlay(self) -> None:
        try:
            self.query_one("#approval-container", _ApprovalContainer).focus()
        except Exception:  # pragma: no cover - defensive
            pass

    def _hide_input(self) -> None:
        if self._input is not None:
            self._input.display = False

    def _show_input(self) -> None:
        if self._input is not None:
            self._input.display = True

    # ------------------------------------------------------------------ editing
    def _start_editing(self) -> None:
        approval = self._current()
        field = self._current_field()
        if approval is None or field is None or self._input is None:
            return
        approval_id = str(approval.get("id") or "")
        value = self._values.get(approval_id, {}).get(field, "")
        self._editing = True
        self._input.value = value
        self._show_input()
        try:
            self._input.focus()
            self._input.cursor_position = len(value)
        except Exception:  # pragma: no cover - defensive
            pass
        self.refresh_from_store()

    def _commit_editing(self) -> None:
        """Store the input value for the selected field and leave edit mode."""
        approval = self._current()
        field = self._current_field()
        if approval is not None and field is not None and self._input is not None:
            approval_id = str(approval.get("id") or "")
            self._values_for(approval_id)[field] = self._input.value
        self._stop_editing()

    def _stop_editing(self) -> None:
        self._editing = False
        self._focus_overlay()
        self._hide_input()

    # ------------------------------------------------------------------ queue
    def _move_approval(self, delta: int) -> None:
        if self._busy or self._editing:
            return
        approvals = self._approvals()
        if len(approvals) <= 1:
            return
        self._index = (self._index + delta) % len(approvals)
        self.refresh_from_store()

    def action_next_approval(self) -> None:
        self._move_approval(1)

    def action_previous_approval(self) -> None:
        self._move_approval(-1)

    def _move_field(self, delta: int) -> None:
        if self._busy:
            return
        approval = self._current()
        if approval is None:
            return
        fields = approval_fields(approval)
        if not fields:
            return
        was_editing = self._editing
        if was_editing:
            self._commit_editing()
        self._field_index = (self._field_index + delta) % len(fields)
        if was_editing:
            self._start_editing()
        else:
            self.refresh_from_store()

    def action_next_field(self) -> None:
        self._move_field(1)

    def action_previous_field(self) -> None:
        self._move_field(-1)

    def action_edit_field(self) -> None:
        if self._busy:
            return
        approval = self._current()
        if approval is None:
            return
        if str(approval.get("capability") or "") != CAPABILITY_ELICITATION:
            self.tui.store.toast("Only elicitation fields can be edited.", "info")
            return
        fields = approval_fields(approval)
        if not fields:
            self.tui.store.toast("This elicitation declares no fields.", "info")
            return
        if self._editing:
            self._commit_editing()
            self.refresh_from_store()
            return
        self._start_editing()

    def action_cancel(self) -> None:
        """Esc: back out of field editing, otherwise dismiss unresolved."""
        if self._editing:
            self._commit_editing()
            self.refresh_from_store()
            return
        self._dismiss()

    # ------------------------------------------------------------------ resolve
    def action_allow_once(self) -> None:
        self._resolve_in_background("allow")

    def action_reject(self) -> None:
        self._resolve_in_background("reject")

    def action_allow_remember(self) -> None:
        approval = self._current()
        if approval is None or self._busy:
            return
        if str(approval.get("capability") or "") != CAPABILITY_SAMPLING:
            self.tui.store.toast(REMEMBER_SAMPLING_ONLY_TOAST, "info")
            return
        self._resolve_in_background("allow", remember=True)

    def _resolve_in_background(self, decision: str, *, remember: bool = False) -> None:
        if self._busy:
            return
        self.tui.spawn(self._resolve(decision, remember=remember))

    def _collected_content(self, approval: Mapping[str, Any]) -> dict[str, str]:
        approval_id = str(approval.get("id") or "")
        values = self._values.get(approval_id, {})
        fields = approval_fields(approval)
        return {name: str(values.get(name, "") or "") for name in fields}

    async def _resolve(self, decision: str, *, remember: bool = False) -> None:
        if self._busy:
            return
        approval = self._current()
        if approval is None:
            return
        capability = str(approval.get("capability") or "")
        content = None
        if decision == "allow" and capability == CAPABILITY_ELICITATION:
            content = self._collected_content(approval)
        try:
            payload = approval_decision_payload(
                approval, decision, remember=remember, content=content
            )
        except ValueError as exc:
            self.tui.store.toast(str(exc), "error")
            return
        previous_resolved = self._resolved_any
        # Optimistically mark the overlay as "resolved" so a store emit that
        # empties the queue while ``resolve_approval`` is in flight reports
        # ``True``; a failure restores the previous value and keeps the item.
        self._resolved_any = True
        self._busy = True
        try:
            resolved = await self.tui.resolve_approval(**payload)
            if resolved is False:
                self._resolved_any = previous_resolved
        except asyncio.CancelledError:
            self._resolved_any = previous_resolved
            raise
        except Exception as exc:
            self._resolved_any = previous_resolved
            self.tui.store.toast(f"approval failed: {exc}", "error")
            return
        finally:
            self._busy = False
        if not self._dismissed:
            self.refresh_from_store()

    # ------------------------------------------------------------------ events
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "approval-field-input":
            return
        event.stop()
        self._commit_editing()
        self.refresh_from_store()


__all__ = [
    "APPROVAL_EDIT_HINT",
    "APPROVAL_FIELD_PLACEHOLDER",
    "APPROVAL_HINT",
    "APPROVAL_TIMEOUT_SECONDS",
    "ApprovalOverlay",
    "CAPABILITY_ELICITATION",
    "CAPABILITY_SAMPLING",
    "REMEMBER_SAMPLING_ONLY_TOAST",
    "approval_decision_payload",
    "approval_detail_lines",
    "approval_fields",
    "approval_remaining_seconds",
]
