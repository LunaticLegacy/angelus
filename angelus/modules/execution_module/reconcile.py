"""Reconcile attempts left non-terminal by an unclean host exit."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from .checkpoint_store import _write_json_atomically
from .journal import ExecutionJournal
from .trace_store import TERMINAL, TraceStore

_ACTIVE_STATES = {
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
_TRACE_ACTIVE_STATES = {"preparing", "running", "stopping"}


@dataclass(frozen=True)
class ReconciliationReport:
    """Outcome of one startup reconciliation pass.

    ``reconciled`` lists execution ids whose manifests changed during this
    pass. ``interrupted`` lists every valid execution whose authoritative
    state is interrupted, including attempts reconciled on an earlier startup
    so durable context reconciliation remains idempotent after a mid-pass
    crash.
    """

    reconciled: tuple[str, ...]
    interrupted: tuple[str, ...]


def _warning(subject: str, exc: BaseException) -> None:
    """Emit a visible per-Session diagnostic without aborting host startup."""
    detail = str(exc).strip() or type(exc).__name__
    print(
        f"Angelus: startup reconciliation isolated {subject}: "
        f"{type(exc).__name__}: {detail}",
        file=sys.stderr,
        flush=True,
    )


def _notice(subject: str, exc: BaseException) -> None:
    """Report one repaired inconsistency without claiming isolation."""
    detail = str(exc).strip() or type(exc).__name__
    print(
        f"Angelus: startup reconciliation repaired {subject}: "
        f"{type(exc).__name__}: {detail}",
        file=sys.stderr,
        flush=True,
    )


def _validate_checkpoint(attempt_root: Path, manifest: dict[str, Any]) -> None:
    """Reject an unusable manifest checkpoint pointer before rewriting it."""
    if "checkpoint" not in manifest:
        return
    checkpoint = manifest.get("checkpoint")
    if checkpoint is None:
        return
    if not isinstance(checkpoint, dict):
        raise ValueError("invalid checkpoint pointer: checkpoint must be an object")
    reference = checkpoint.get("run_graph")
    if reference is None:
        return
    if not isinstance(reference, dict):
        raise ValueError("invalid checkpoint pointer: run_graph must be an object")
    relative = reference.get("path")
    if not isinstance(relative, str) or not relative:
        raise ValueError("invalid checkpoint pointer: run_graph path is missing")
    path = Path(relative)
    if path.is_absolute():
        raise ValueError("invalid checkpoint pointer: run_graph path must be relative")
    candidate = attempt_root / path
    resolved_root = attempt_root.resolve()
    resolved = candidate.resolve()
    if resolved_root not in resolved.parents:
        raise ValueError("invalid checkpoint pointer: run_graph path escapes the attempt")
    if candidate.is_symlink() or resolved.is_symlink():
        raise ValueError("invalid checkpoint pointer: run_graph path must not be a symlink")
    if not resolved.is_file():
        raise ValueError("invalid checkpoint pointer: run_graph file is missing")
    expected = reference.get("sha256")
    if expected is not None:
        if not isinstance(expected, str) or not expected:
            raise ValueError("invalid checkpoint pointer: run_graph sha256 is invalid")
        if hashlib.sha256(resolved.read_bytes()).hexdigest() != expected:
            raise ValueError("invalid checkpoint pointer: run_graph sha256 mismatch")
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("invalid checkpoint pointer: run_graph snapshot is unreadable") from exc
    if not isinstance(payload, dict):
        raise ValueError("invalid checkpoint pointer: run_graph snapshot must be an object")


def _repair_manifest(
    manifest: dict[str, Any],
    status: dict[str, Any],
    previous_state: Any,
) -> dict[str, Any]:
    """Project authoritative TraceStore lifecycle facts onto one manifest."""
    updated = dict(manifest)
    state = status.get("state")
    updated["state"] = state
    finished_at = status.get("finished_at")
    if finished_at is not None:
        updated["finished_at"] = finished_at
    if updated.get("started_at") is None and status.get("started_at") is not None:
        updated["started_at"] = status["started_at"]
    error = status.get("error")
    if error is None and state == "interrupted":
        # Interrupted facts conventionally carried ``reason`` rather than a
        # separate error; older already-projected manifests keep their error.
        reason = status.get("reason")
        error = reason if isinstance(reason, str) and reason else manifest.get("error")
    elif error is None and previous_state == "interrupted":
        error = manifest.get("error")
    updated["error"] = error
    return updated


def _reconcile_manifest(manifest_path: Path, manifest: dict[str, Any]) -> tuple[str, bool, bool]:
    """Reconcile one manifest and return ``(execution_id, changed, interrupted)``."""
    if manifest_path.is_symlink():
        raise ValueError("execution manifest must not be a symlink")
    attempt_root = manifest_path.parent
    session_root = manifest_path.parents[2]
    if attempt_root.is_symlink() or session_root.is_symlink():
        raise ValueError("Session execution path must not be a symbolic link")
    session_id = session_root.name
    execution_id = manifest.get("execution_id")
    if not isinstance(execution_id, str) or not execution_id:
        raise ValueError("execution manifest has no execution_id")
    if execution_id != attempt_root.name:
        raise ValueError("manifest execution_id does not match its attempt directory")
    manifest_session = manifest.get("session_id")
    if manifest_session is not None and manifest_session != session_id:
        raise ValueError("execution manifest belongs to another Session")
    _validate_checkpoint(attempt_root, manifest)

    store = TraceStore(session_root, session_id, create=False)
    if not store.available:
        raise ValueError("trace store is unavailable")
    status = store.execution_status(execution_id)
    if status is None:
        raise ValueError("trace execution row is missing")
    previous = manifest.get("state")
    # A manifest that already claims a completed/stopped/failed lifecycle while
    # the authoritative trace row is still active is what a failed terminal
    # commit leaves behind; it must never be skipped silently.
    terminal_claim = (
        isinstance(previous, str) and previous in TERMINAL and previous != "interrupted"
    )
    trace_state = status.get("state")
    if trace_state in TERMINAL:
        if terminal_claim:
            # Already-terminal manifests are never rewritten from a terminal
            # trace (fixtures and old stores may have projected terminal
            # state independently); only an active trace contradicts them.
            return execution_id, False, trace_state == "interrupted"
    elif trace_state in _TRACE_ACTIVE_STATES:
        journal = ExecutionJournal(
            attempt_root / "execution.events.ndjson",
            execution_id,
            store=store,
            create=False,
        )
        journal.append(
            "execution_interrupted",
            {
                "reason": "trace_commit_failed" if terminal_claim else "host_restart",
                "previous_state": previous if previous in _ACTIVE_STATES else trace_state,
            },
        )
        if terminal_claim:
            _notice(
                f"session {session_id!r} execution {execution_id!r}",
                ValueError(
                    f"manifest claimed {previous!r} while the trace row was "
                    f"{trace_state!r}; converged to interrupted"
                ),
            )
        status = store.execution_status(execution_id)
        if status is None or status.get("state") != "interrupted":
            raise ValueError("trace execution did not become interrupted")
        trace_state = "interrupted"
    else:
        raise ValueError(f"unsupported trace execution state: {trace_state!r}")

    previous_state = manifest.get("state")
    updated = _repair_manifest(manifest, status, previous_state)
    changed = any(
        updated.get(key) != manifest.get(key)
        for key in ("state", "started_at", "finished_at", "error")
    )
    interrupted = trace_state == "interrupted"
    if changed:
        try:
            # Startup reconciliation is the only production caller
            # (``AngelusCore.__init__``) and it runs before this process can own
            # an attempt, so no writer of this manifest exists yet: the repair
            # is published without ``manifest_lock`` on purpose.  Taking the
            # lock here alone would not buy a read-modify-write guarantee
            # anyway, because the manifest was read before this point; a
            # mid-run caller would have to re-read it inside the lock first.
            _write_json_atomically(manifest_path, updated)
        except Exception as exc:
            _warning(f"session {session_id!r} execution {execution_id!r}", exc)
            return execution_id, False, interrupted
    return execution_id, changed, interrupted


def reconcile_startup_attempts(state_root: Path) -> ReconciliationReport:
    """Reconcile manifests against each Session's authoritative TraceStore.

    Active manifests whose trace is already terminal only repair the compact
    manifest, preserving any valid checkpoint and appending no duplicate
    event. Active trace rows are interrupted once, including a trace row
    left active by a terminal manifest whose commit never landed (that
    inconsistency is repaired and reported). Already interrupted
    executions are included in ``interrupted`` on every pass so durable
    context reconciliation can finish after a crash between separate writes.

    One unreadable, corrupt, misowned, version-mismatched or incomplete
    Session is isolated with a visible stderr diagnostic; healthy Sessions
    still reconcile and the host still starts.
    """
    sessions = state_root / "sessions"
    if not sessions.is_dir():
        return ReconciliationReport(reconciled=(), interrupted=())
    reconciled: list[str] = []
    interrupted_ids: list[str] = []
    seen_interrupted: set[str] = set()
    for manifest_path in sorted(
        sessions.glob("*/executions/*/execution-manifest.json")
    ):
        label = (
            f"session {manifest_path.parents[2].name!r} "
            f"execution {manifest_path.parent.name!r}"
        )
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            _warning(label, exc)
            continue
        if not isinstance(manifest, dict):
            _warning(label, ValueError("execution manifest must be an object"))
            continue
        # A manifest that claims a terminal state while its trace row is
        # still active is exactly what a failed terminal commit leaves
        # behind, so every manifest is reconciled against its TraceStore and
        # an already-consistent one simply needs no write.
        try:
            execution_id, changed, interrupted = _reconcile_manifest(
                manifest_path, manifest
            )
        except Exception as exc:
            _warning(label, exc)
            continue
        if changed:
            reconciled.append(execution_id)
        if interrupted and execution_id not in seen_interrupted:
            seen_interrupted.add(execution_id)
            interrupted_ids.append(execution_id)
    return ReconciliationReport(
        reconciled=tuple(reconciled),
        interrupted=tuple(interrupted_ids),
    )


def reconcile_interrupted_attempts(state_root: Path) -> tuple[str, ...]:
    """Return execution ids whose manifests were reconciled during this pass.

    The function is idempotent: a second pass over already-repaired manifests
    changes nothing and returns ``()``.
    """
    return reconcile_startup_attempts(state_root).reconciled


__all__ = [
    "ReconciliationReport",
    "reconcile_interrupted_attempts",
    "reconcile_startup_attempts",
]
