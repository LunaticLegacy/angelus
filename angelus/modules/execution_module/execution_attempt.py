"""The single live owner of one session execution attempt."""

from __future__ import annotations

import sys
import threading
import time
import uuid
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Generic, TypeVar

from llmfetcher.execution import ExecutionController, StopMode
from llmfetcher.agent import AgentRunStopped

from .checkpoint_store import CheckpointStore, _write_json_atomically, manifest_lock
from .journal import ExecutionJournal
from .notice import RUNTIME_WARNING_EVENT, RuntimeNotice, RuntimeSeverity
from .state import ExecutionSnapshot, ExecutionState
from .trace_buffer import TraceBuffer
from .trace_store import TraceStore


ResultT = TypeVar("ResultT")


class ExecutionAttempt(Generic[ResultT]):
    """Own the complete lifecycle of one concrete execution attempt.

    A ``Session`` may be run, retried, or resumed more than once.  Each such
    run receives a fresh attempt, with a distinct controller and durable
    directory.  That isolation is deliberate: a force-stop, registered
    resource, terminal state, or result from an earlier attempt must never
    leak into a later one.

    This object is the single owner of the attempt's execution controller,
    append-only event journal, checkpoint store, and non-daemon worker thread.
    ``SessionExecutor`` owns attempts; API routes and signal handling request
    state changes through this object rather than keeping parallel lifecycle
    state of their own.
    """

    def __init__(self, session_id: str, attempt: int, root: Path) -> None:
        """Create an idle attempt and its isolated durable state.

        Args:
            session_id: Stable logical session that owns this attempt.
            attempt: Monotonic attempt number within ``session_id``; it makes
                retries and resumed executions distinguishable to callers.
            root: Durable directory for the session.  This attempt writes only
                below ``root / 'executions' / execution_id``.

        Attributes:
            execution_id: Globally unique identifier for this concrete run and
                its journal/checkpoint directory.
            root: Attempt-local durable directory, never shared with a later
                attempt for the same session.
            controller: Per-attempt cancellation authority.  Graceful and
                forced stop requests both enter here, so a stopped controller
                cannot contaminate a subsequent run.
            journal: Append-only record of lifecycle facts such as start, stop
                requests, checkpoint commits, and terminal completion.
            checkpoints: Atomically persists graph and context generations,
                then records their committed generation in ``journal``.
            _state: Current lifecycle state, initially ``IDLE`` and changed
                only while holding ``_lock``.
            _started_at: Wall-clock timestamp set when the worker starts.
            _finished_at: Wall-clock timestamp set after a terminal outcome.
            _error: Error summary for a failed attempt, if any; the journal
                remains the detailed durable history.
            _result: Successful value produced by the operation, if any.
            _done: Cross-thread terminal-state signal used by ``wait``.
            _terminal_committed: Gate that lets exactly one of the worker
                terminal section and ``mark_interrupted`` decide the terminal
                lifecycle fact; the winner persists outside ``_lock``.
            _pending_terminal_event: Terminal journal fact that could not be
                committed yet; retried by the worker terminal section and
                converged by startup reconciliation if the process exits.
            _lifecycle_lock: Re-entrant lock that orders one lifecycle fact's
                state transition against its journal append, so the durable
                event order still matches the in-memory state order while
                ``_lock`` is released for the fsync itself.
            _lock: Re-entrant lock protecting all mutable lifecycle fields
                from worker, API stop, and signal-handling races.
        """
        # Parent Session identity, copied into manifest and lifecycle events.
        self.session_id = session_id
        # Per-Session monotonic retry/run ordinal.
        self.attempt = attempt
        # Globally unique durable attempt identity; never reused after restart.
        self.execution_id = uuid.uuid4().hex
        # Exclusive state root for this concrete attempt.
        self.root = root / "executions" / self.execution_id
        # Cancellation/resource authority consumed by Agent, LLM, and tools.
        self.controller = ExecutionController()
        # Append-only source of durable lifecycle facts for this attempt.
        self.trace = TraceStore(root, session_id, create=True)
        self.trace.register_execution(self.execution_id, attempt)
        self.journal = ExecutionJournal(self.trace.path, self.execution_id, store=self.trace)
        # Generation writer for graph/context snapshots associated with journal.
        self.checkpoints = CheckpointStore(self.root, self.journal)
        # Current lifecycle state, changed only while holding _lock.
        self._state = ExecutionState.IDLE
        # Wall-clock start timestamp, set immediately before worker scheduling.
        self._started_at: float | None = None
        # Wall-clock terminal/interruption timestamp, if one is known.
        self._finished_at: float | None = None
        # Compact terminal error for status/manifest; detail stays in journal.
        self._error: str | None = None
        # Successful worker return value; absent for stop/failure/interruption.
        self._result: ResultT | None = None
        # Cross-thread signal that a worker reached confirmed terminal cleanup.
        self._done = threading.Event()
        # Single-winner gate for the terminal lifecycle fact; set under _lock.
        self._terminal_committed = False
        # Terminal fact whose append failed; retried, never silently dropped.
        self._pending_terminal_event: tuple[str, dict[str, Any]] | None = None
        # Token deltas are live transport events, not durable replay facts.
        self._ephemeral_events: list[dict[str, Any]] = []
        self._ephemeral_sequence = 0
        # Coalescing durable copy of the same deltas: a hard kill loses at most
        # one flush window instead of the whole in-flight round.
        self._stream = TraceBuffer(self.trace, self.execution_id)
        # Serializes lifecycle-fact publication (state transition plus the
        # journal append that records it).  Acquisition order is always
        # _lifecycle_lock -> _lock and never the reverse, because durable I/O
        # runs after _lock is released.
        self._lifecycle_lock = threading.RLock()
        # Serializes lifecycle fields and in-memory projection reads.
        self._lock = threading.RLock()
        # In-memory MCP sampling/elicitation approvals scoped to this attempt.
        self._mcp_approvals: dict[str, dict[str, Any]] = {}
        self._mcp_remembered_approvals: set[tuple[str, str]] = set()
        self._mcp_approval_condition = threading.Condition(self._lock)
        self._sse_subscribers =0

    def publish_ephemeral(self, event_type: str, data: dict[str, Any], *, agent: str = "", message: str = "", usage: dict[str, Any] | None = None, persist: bool = True) -> None:
        """Publish one live transport event and optionally its trace copy."""
        with self._lock:
            self._ephemeral_sequence += 1
            record = {
                "event": "lifecycle", "type": event_type, "agent": agent,
                "message": message, "usage": usage or {}, "data": data,
                "ephemeral": True, "ephemeral_sequence": self._ephemeral_sequence,
            }
            if persist:
                self._stream.append(record)
            self._ephemeral_events.append(record)
            if len(self._ephemeral_events) > 4096:
                del self._ephemeral_events[:-2048]


    def warn(
        self,
        code: str,
        message: str,
        *,
        source: str,
        details: dict[str, Any] | None = None,
        agent: str = "",
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist one non-terminal runtime warning without changing run state.

        Args:
            code: Stable reason code owned by the emitting subsystem.
            message: Human-readable detail shown to the user.
            source: Subsystem that produced the warning, such as ``mcp``.
            details: Small structured fields for localized titles and Trace.
            agent: Agent associated with the warning, when one exists.
            event_id: Optional idempotency key supplied by the caller.

        Returns:
            The committed journal event envelope.
        """
        notice = RuntimeNotice(
            severity=RuntimeSeverity.WARNING,
            code=code,
            source=source,
            message=message,
            agent=agent,
            details=dict(details or {}),
        )
        return self.journal.append(
            RUNTIME_WARNING_EVENT,
            notice.as_data(),
            agent=agent,
            message=message,
            event_id=event_id,
        )

    def flush_trace(self) -> None:
        self._stream.flush()

    def ephemeral_cursor(self) -> int:
        with self._lock:
            return self._ephemeral_sequence

    def ephemeral_events(self, after: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(event) for event in self._ephemeral_events if int(event.get("ephemeral_sequence", 0)) > after]

    def start(self, operation: Callable[[ExecutionController], ResultT], *, start_data: dict[str, object] | None = None) -> None:
        """Schedule exactly one operation under this attempt's controller.

        The durable start event and initial manifest are committed before the
        worker begins.  The non-daemon worker keeps Python alive only until a
        cooperative operation returns; force-stop cannot kill arbitrary Python
        code and therefore relies on registered resource cancellers.
        """
        # _lifecycle_lock orders this start fact against a concurrent
        # request_stop; _lock covers only the state transition, so the manifest
        # fsync and the journal write below never block snapshot() readers.
        with self._lifecycle_lock:
            with self._lock:
                if self._state is not ExecutionState.IDLE:
                    raise RuntimeError("execution attempt is not idle")
                self._state = ExecutionState.QUEUED
                self._started_at = time.time()
            self._write_manifest()
            self.journal.append("execution_started", {"session_id": self.session_id, "attempt": self.attempt, **(start_data or {})})
        # Scheduling happens only after execution_started is durable, so no
        # worker event can precede it in the journal.
        threading.Thread(target=self._run, args=(operation,), name=f"angelus-execution-{self.execution_id}", daemon=False).start()

    def transition(self, state: ExecutionState, *, data: dict[str, object] | None = None) -> None:
        """Publish a non-terminal preparation or execution lifecycle state."""
        with self._lifecycle_lock:
            with self._lock:
                if self._state in {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.STOPPED, ExecutionState.INTERRUPTED}:
                    return
                self._state = state
            # The fact is appended with _lock released; _lifecycle_lock keeps it
            # ordered between execution_started and any terminal event.
            self.journal.append("execution_state_changed", {"state": state, **(data or {})}, sync=False)

    def request_mcp_approval(self, server: str, agent: str, capability: str, details: dict[str, Any]) -> dict[str, Any]:
        """Block one MCP capability request until a browser or stop resolves it.

        Args:
            server: Configured MCP server name.
            agent: Concrete Agent that initiated the request.
            capability: ``sampling`` or ``elicitation``.
            details: Credential-free request summary for display.

        Returns:
            Browser decision mapping, or an explicit rejection when the
            execution is stopped/expired without a subscriber.
        """
        key = (server, capability)
        with self._mcp_approval_condition:
            if capability == "sampling" and key in self._mcp_remembered_approvals:
                return {"decision": "allow", "remember": True}
            if self._sse_subscribers <=0:
                return {"decision": "reject", "reason": "no_browser_client"}
            if self._done.is_set():
                return {"decision": "reject", "reason": "execution_finished"}
            approval_id = uuid.uuid4().hex
            record = {
                "id": approval_id, "server": server, "agent": agent,
                "capability": capability, "details": dict(details or {}),
                "created_at": time.time(), "response": None,
            }
            self._mcp_approvals[approval_id] = record
        self.publish_ephemeral(
            "mcp_approval_requested",
            {key: value for key, value in record.items() if key != "response"},
            agent=agent,
            persist=False,
        )
        with self._mcp_approval_condition:
            self._mcp_approval_condition.wait_for(
                lambda: self._mcp_approvals.get(approval_id, {}).get("response") is not None or self._done.is_set(),
                timeout=300,
            )
            response = self._mcp_approvals.pop(approval_id, {}).get("response")
            return response if isinstance(response, dict) else {"decision": "reject", "reason": "timeout"}

    def resolve_mcp_approval(self, approval_id: str, response: dict[str, Any]) -> dict[str, Any]:
        """Resolve one pending MCP approval and optionally remember it.

        Args:
            approval_id: Opaque identifier emitted in the live approval event.
            response: Browser decision mapping with ``decision``, optional
            ``remember`` and elicitation ``content``.

        Returns:
            Credential-free audit summary for the HTTP response.

        Raises:
            KeyError: When the approval is unknown or was already resolved.
            ValueError: When ``decision`` is not allow/reject.
        """
        with self._mcp_approval_condition:
            record = self._mcp_approvals.get(approval_id)
            if record is None or record.get("response") is not None:
                raise KeyError(approval_id)
            decision = str(response.get("decision", ""))
            if decision not in {"allow", "reject"}:
                raise ValueError("decision must be allow or reject")
            remember = bool(response.get("remember", False))
            content: dict[str, str] = {}
            if decision == "allow" and record.get("capability") == "elicitation":
                allowed = set((record.get("details") or {}).get("fields") or [])
                raw = response.get("content") if isinstance(response.get("content"), dict) else {}
                content = {
                    str(key): str(value)
                    for key, value in raw.items()
                    if not allowed or str(key) in allowed
                }
            sanitized: dict[str, Any] = {"decision": decision, "remember": remember}
            if content:
                sanitized["content"] = content
            record["response"] = sanitized
            if remember and decision == "allow":
                self._mcp_remembered_approvals.add((str(record.get("server", "")), str(record.get("capability", ""))))
            self._mcp_approval_condition.notify_all()
            return {
                "server": record.get("server", ""),
                "agent": record.get("agent", ""),
                "capability": record.get("capability", ""),
                "decision": decision,
                "remember": remember,
                "fields": sorted(content.keys()),
            }

    def attach_sse(self) -> None:
        """Register one live browser SSE consumer for approval reachability."""
        with self._mcp_approval_condition:
            self._sse_subscribers +=1

    def detach_sse(self) -> None:
        """Drop one SSE consumer; reject pending approvals when nobody remains."""
        with self._mcp_approval_condition:
            self._sse_subscribers = max(0, self._sse_subscribers -1)
            remaining = self._sse_subscribers
        if remaining ==0:
            self._reject_pending_approvals("browser_disconnected")

    def _reject_pending_approvals(self, reason: str) -> None:
        """Reject every unresolved MCP approval so blocked tool threads exit."""
        with self._mcp_approval_condition:
            changed = False
            for record in self._mcp_approvals.values():
                if record.get("response") is None:
                    record["response"] = {"decision": "reject", "reason": reason}
                    changed = True
            if changed:
                self._mcp_approval_condition.notify_all()

    def request_stop(self, *, force: bool, reason: str) -> ExecutionSnapshot:
        """Record one stop request and propagate it to every resource owner.

        Args:
            force: Select forced cancellation strategy rather than graceful.
            reason: Durable human/machine reason included in journal/manifest.

        Returns:
            Snapshot after accepting the request, or unchanged terminal state.
        """
        # _lifecycle_lock keeps stop_requested ordered after execution_started
        # and before the worker's terminal event, while _lock covers only the
        # in-memory transition and the returned snapshot.
        with self._lifecycle_lock:
            with self._lock:
                if self._state not in {ExecutionState.QUEUED, ExecutionState.PREPARING, ExecutionState.MATERIALIZING_TOOLS, ExecutionState.CONNECTING_MCP, ExecutionState.MATERIALIZING_SWARM, ExecutionState.LOADING_CONTEXT, ExecutionState.RUNNING, ExecutionState.STOPPING, ExecutionState.FORCE_STOPPING}:
                    return self.snapshot()
                mode = StopMode.FORCE if force else StopMode.GRACEFUL
                # The controller only sets its own request/events, so the state
                # transition stays in the same critical section as the snapshot.
                request = self.controller.request_stop(mode, reason=reason)
                self._state = ExecutionState.FORCE_STOPPING if request.mode is StopMode.FORCE else ExecutionState.STOPPING
                snapshot = self.snapshot()
            # Durable stop fact and manifest projection run with _lock released.
            self.journal.append("stop_requested", {"mode": request.mode, "reason": request.reason, "requested_at": request.requested_at})
            self._write_manifest()
        # Approvals are in-memory only and need _lock, so they are rejected with
        # no lifecycle lock held.
        self._reject_pending_approvals("force_stop" if force else "stop_requested")
        return snapshot

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for worker terminal cleanup without attempting to join it."""
        return self._done.wait(timeout)

    def snapshot(self) -> ExecutionSnapshot:
        """Return a consistent process-local state projection."""
        with self._lock:
            return ExecutionSnapshot(self.session_id, self.execution_id, self.attempt, self._state, self._started_at, self._finished_at, self._error)

    @property
    def result(self) -> ResultT | None:
        """Return a successful result only after the worker has supplied one."""
        with self._lock:
            return self._result

    def commit_checkpoint(
        self,
        generation: str,
        *,
        reason: str,
        run_graph: dict[str, object] | None = None,
        recovery: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """Commit one complete generation through this attempt.

        The checkpoint store writes payloads then journals the commit; readers
        must treat only journal-referenced generations as recoverable.
        """
        with self._lock:
            return self.checkpoints.commit(generation, reason=reason, run_graph=run_graph, recovery=recovery)

    def _commit_terminal_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        state_on_failure: ExecutionState | None = None,
    ) -> bool:
        """Append the terminal lifecycle fact, keeping it pending on failure.

        A terminal fact must never be dropped by one failed append: the
        pending copy is retried by the worker terminal section when the host
        interrupted the attempt first, and startup reconciliation converges
        the still-active trace row if the process exits before any retry.
        The caller must hold ``_lifecycle_lock`` so the fact stays ordered
        after any earlier lifecycle event.

        Args:
            event_type: Terminal journal event type, e.g. ``execution_failed``.
            payload: Event payload recorded in the journal.
            state_on_failure: Lifecycle state projected when the append fails,
                or ``None`` to keep the already committed in-memory state.

        Returns:
            ``True`` only when the fact is durably committed.
        """
        try:
            self.journal.append(event_type, payload)
        except Exception as exc:
            with self._lock:
                self._pending_terminal_event = (event_type, payload)
                if state_on_failure is not None:
                    self._state = state_on_failure
            self._record_terminal_failure("TraceCommitError", exc)
            return False
        with self._lock:
            self._pending_terminal_event = None
        return True

    def _record_terminal_failure(self, label: str, exc: BaseException) -> None:
        """Keep one failed terminal persistence step visible without raising."""
        detail = str(exc).strip() or type(exc).__name__
        with self._lock:
            self._error = f"{self._error or ''}; {label}: {detail}".lstrip("; ")
        print(
            f"Angelus: execution {self.execution_id} {label}: "
            f"{type(exc).__name__}: {detail}",
            file=sys.stderr,
            flush=True,
        )

    def mark_interrupted(self, reason: str) -> None:
        """Persist an unconfirmed terminal when host shutdown exceeds deadline.

        This marks durable state but does not pretend the non-cooperative
        worker exited; ``_done`` remains unset until that worker returns. Only
        the in-memory terminal fields are committed under ``_lock``; the trace
        flush, journal append and manifest projection run outside it.
        """
        with self._lock:
            if self._done.is_set() or self._terminal_committed:
                return
            # Winning this gate is the only way to record an interruption, so
            # a concurrent worker terminal outcome can never be committed twice.
            self._terminal_committed = True
            self._state = ExecutionState.INTERRUPTED
            self._error = reason
            self._finished_at = time.time()
        try:
            self._stream.flush()
        except Exception as exc:
            # Record the failure; the interruption itself must still land.
            with self._lock:
                self._error = f"{reason}; TraceFlushError: {exc}"
        with self._lifecycle_lock:
            # Ordered with the other lifecycle facts, with _lock released.
            # A failed append neither escapes into host shutdown nor drops
            # the terminal fact: it stays pending for the worker terminal
            # section and for startup reconciliation. The manifest is
            # projected regardless, so it never keeps claiming an active
            # state while the in-memory attempt is already interrupted.
            self._commit_terminal_event("execution_interrupted", {"reason": reason})
        try:
            self._write_manifest()
        except Exception as exc:
            self._record_terminal_failure("ManifestWriteError", exc)

    def _run(self, operation: Callable[[ExecutionController], ResultT]) -> None:
        """Run operation and publish one mutually exclusive terminal outcome.

        Every operation result/exception is converted to a durable terminal
        journal event.  A previously recorded interruption is intentionally
        not overwritten when a late worker finally returns.
        """
        failure = None
        try:
            result = operation(self.controller)
            self._stream.flush()
        except BaseException as exc:
            failure = exc
            try:
                self._stream.flush()
            except Exception as flush_error:
                failure = RuntimeError(f'{exc}; TraceFlushError: {flush_error}')
        try:
            with self._lifecycle_lock:
                with self._lock:
                    # Only the terminal fields are committed here; a previously
                    # recorded interruption owns the outcome and nothing durable is
                    # written (and no store I/O or thread join runs) under _lock.
                    event_type = None
                    terminal_error = None
                    if not self._terminal_committed and self._state is not ExecutionState.INTERRUPTED:
                        self._terminal_committed = True
                        if failure is not None:
                            self._error = f'{type(failure).__name__}: {failure}'
                            stopped = self.controller.should_stop() or isinstance(failure, AgentRunStopped)
                            self._state = ExecutionState.STOPPED if stopped else ExecutionState.FAILED
                        else:
                            self._result = result
                            self._state = ExecutionState.STOPPED if self.controller.should_stop() else ExecutionState.COMPLETED
                        event_type = {ExecutionState.COMPLETED:'execution_completed',
                                      ExecutionState.STOPPED:'execution_stopped',
                                      ExecutionState.FAILED:'execution_failed'}[self._state]
                        terminal_error = self._error
                if event_type is not None:
                    # _lock released: the terminal fact is appended under
                    # _lifecycle_lock so an earlier stop_requested cannot be
                    # overtaken by this terminal event. A failed trace commit
                    # must never leave a successful status in the independently
                    # readable manifest, so it downgrades the state and keeps
                    # the fact pending instead of dropping it.
                    self._commit_terminal_event(
                        event_type,
                        {'error':terminal_error} if terminal_error else {},
                        state_on_failure=ExecutionState.FAILED,
                    )
                else:
                    with self._lock:
                        pending = self._pending_terminal_event
                    if pending is not None:
                        # An interruption whose append failed before the worker
                        # returned gets its second commit attempt here.
                        self._commit_terminal_event(*pending)
            try:
                self._stream.close()
            except Exception as close_error:
                with self._lock:
                    self._error = f'{self._error or ""}; TraceFlushError: {close_error}'.lstrip('; ')
            with self._lock:
                if self._finished_at is None:
                    self._finished_at = time.time()
            self._write_manifest()
        finally:
            self._reject_pending_approvals("execution_finished")
            self._done.set()

    def _write_manifest(self) -> None:
        """Atomically project current lifecycle and latest checkpoint to manifest.

        The journal remains authoritative for event order; this compact file is
        the restart/status entry point and preserves an already committed
        checkpoint reference while lifecycle facts change.
        """
        request = self.controller.stop_request
        with self._lock:
            # Snapshot the projection so callers may persist outside _lock.
            state = self._state
            started_at = self._started_at
            finished_at = self._finished_at
            error = self._error
        with manifest_lock(self.checkpoints.manifest_path):
            checkpoint = None
            try:
                existing = json.loads(self.checkpoints.manifest_path.read_text(encoding="utf-8"))
                checkpoint = existing.get("checkpoint") if isinstance(existing, dict) else None
            except (OSError, json.JSONDecodeError):
                pass
            manifest = {
                "schema_version": 1,
                "session_id": self.session_id,
                "execution_id": self.execution_id,
                "attempt": self.attempt,
                "state": state,
                "started_at": started_at,
                "finished_at": finished_at,
                "error": error,
                "stop_request": {
                    "mode": request.mode,
                    "reason": request.reason,
                    "requested_at": request.requested_at,
                } if request is not None else None,
            }
            if isinstance(checkpoint, dict):
                manifest["checkpoint"] = checkpoint
            _write_json_atomically(self.checkpoints.manifest_path, manifest)
