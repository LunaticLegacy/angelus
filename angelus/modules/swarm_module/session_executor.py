"""Session-owned boundary that serializes replaceable execution attempts."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from collections.abc import Callable
from pathlib import Path
from typing import Generic, TypeVar

from llmfetcher.execution import ExecutionController

from ..execution_module import ExecutionAttempt, ExecutionSnapshot, ExecutionState, is_active_state


ResultT = TypeVar("ResultT")


class SessionExecutor(Generic[ResultT]):
    """Allocate replaceable attempts for one logical Session.

    Despite its historical module location, this is not a swarm registry and
    never owns another Session.  ``Session.execution`` owns exactly one of
    these objects, which retains the latest attempt for inspection/replay.
    """

    def __init__(self, session_id: str, root: Path) -> None:
        """Create an idle execution owner rooted in one Session directory.

        Args:
            session_id: Stable logical Session identifier written to attempts.
            root: Parent directory where attempt directories are created.
        """
        normalized = session_id.strip()
        if not normalized:
            raise ValueError("session_id must not be blank")
        # Normalized identity shared by synthetic idle snapshots and attempts.
        self.session_id = normalized
        # Session-owned durable parent; each attempt adds executions/<uuid>.
        self.root = root
        # Monotonic number that distinguishes retries within this process.
        self._attempt_number = 0
        # Latest attempt; retained after terminal completion for inspection.
        self._attempt: ExecutionAttempt[ResultT] | None = None
        # Serializes start/stop/snapshot against concurrent API callers.
        self._lock = threading.RLock()
        # True while one caller is building an attempt outside the lock.  It
        # reserves the attempt slot, so a second ``start``/``idle_edit`` sees
        # the same exclusion the lock used to provide for the whole call.
        self._starting = False
        # Thread that owns the open reservation.  It may still re-enter through
        # a ``before_start`` callback, exactly as the re-entrant lock allowed
        # before, and must never wait on its own reservation.
        self._starting_thread: int | None = None
        # Cleared while a reservation is open and set when it closes, so
        # ``request_stop``/``snapshot``/``wait``/``result`` callers block the
        # way they used to block on the admission lock, while the lock itself
        # is released between every wakeup.
        self._start_ready = threading.Event()
        self._start_ready.set()

    def _await_start_settled(self) -> None:
        """Block until no caller is building an attempt, without the lock.

        The reservation event is read under ``self._lock`` and waited on
        outside it, then the closed/reserved condition is re-checked after
        every wakeup.  Holding the lock across the wait would deadlock: the
        reserving caller needs it to publish the attempt.
        """
        current = threading.get_ident()
        while True:
            with self._lock:
                if not self._starting:
                    return
                owner = self._starting_thread
                ready = self._start_ready
            if owner == current:
                # Re-entrant access from the reserving caller itself.
                return
            ready.wait()

    @contextmanager
    def _settled(self):
        """Hold ``self._lock`` only once any in-flight reservation closed.

        Yields with the lock held and no open reservation, which is the state
        the admission critical section used to guarantee for these callers.
        """
        while True:
            self._await_start_settled()
            with self._lock:
                if self._starting and self._starting_thread != threading.get_ident():
                    # A new reservation opened before the lock was acquired.
                    continue
                yield
                return

    def _release_start_reservation(self) -> None:
        """Close the reservation window and wake every waiting caller.

        Callers must hold ``self._lock`` so no waiter can observe an open
        reservation together with an already-set ``_start_ready``.
        """
        self._starting = False
        self._starting_thread = None
        self._start_ready.set()

    @contextmanager
    def idle_edit(self):
        """Serialize configuration commits against attempt allocation."""
        with self._lock:
            if self._starting or is_active_state(self.snapshot().state):
                raise RuntimeError("workflow_locked")
            yield

    def start(self, operation: Callable[[ExecutionController], ResultT], *, before_start: Callable[[ExecutionAttempt[ResultT]], None] | None = None, start_data: dict[str, object] | None = None) -> ExecutionAttempt[ResultT]:
        """Start one operation in its attempt's non-daemon worker thread.

        Args:
            operation: Callable receiving this attempt's unique controller.

        Raises:
            RuntimeError: If a prior attempt remains live.
        """
        with self._lock:
            if self._starting or (self._attempt is not None and self._attempt.snapshot().state in {
                ExecutionState.QUEUED, ExecutionState.PREPARING, ExecutionState.MATERIALIZING_TOOLS,
                ExecutionState.CONNECTING_MCP, ExecutionState.MATERIALIZING_SWARM,
                ExecutionState.LOADING_CONTEXT, ExecutionState.RUNNING, ExecutionState.STOPPING,
                ExecutionState.FORCE_STOPPING,
            }):
                raise RuntimeError(f"Executor {self.session_id!r} already has a live attempt")
            self._attempt_number += 1
            number = self._attempt_number
            previous = self._attempt
            # Reserve the slot; the attempt itself is built below, unlocked.
            # Callers that used to serialize behind the whole ``start`` call
            # now wait on ``_start_ready`` instead of on the lock.
            self._starting = True
            self._starting_thread = threading.get_ident()
            self._start_ready.clear()
        # Declared before the reservation opens so the guarded region starts
        # immediately after it: no exception path may leave a reservation open.
        published = False
        attempt: ExecutionAttempt[ResultT] | None = None
        try:
            # Opening the attempt's TraceStore, registering the execution and
            # fsyncing its manifest are slow and touch no Session state, so
            # they must not extend the admission critical section that
            # ``idle_edit`` callers wait on.
            attempt = ExecutionAttempt(self.session_id, number, self.root)
            if before_start is not None:
                before_start(attempt)
            with self._lock:
                # Publish before the worker starts: the worker's first action
                # reads ``executor.attempt`` through this same lock.
                self._attempt = attempt
                published = True
            attempt.start(operation, start_data=start_data)
        except BaseException:
            with self._lock:
                # Roll back to the exact state seen before admission so woken
                # waiters observe the previous attempt, never a half-built one.
                if published and self._attempt is attempt:
                    self._attempt = previous
                self._attempt_number = number - 1
                # Waiters blocked on this reservation must always be released,
                # even when construction failed.
                self._release_start_reservation()
            raise
        with self._lock:
            # The reservation still excludes another ``start`` here, so the
            # published attempt is this call's attempt.
            started = self._attempt
            self._release_start_reservation()
        assert started is not None
        return started

    def request_stop(self, *, force: bool = False, reason: str = "user_requested") -> ExecutionSnapshot:
        """Signal cancellation and return the immediately visible state.

        Args:
            force: Also set the terminal I/O cancellation event when true.

        Returns:
            Updated execution snapshot. Terminal executors are unchanged.
        """
        with self._settled():
            return self._attempt.request_stop(force=force, reason=reason) if self._attempt else self.snapshot()

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for operation exit without joining its worker thread.

        Args:
            timeout: Maximum seconds to wait; ``None`` waits indefinitely.

        Returns:
            ``True`` when no attempt exists or the current attempt is terminal.
        """
        with self._settled():
            attempt = self._attempt
        # Wait outside the lock: the worker's first action is to read
        # ``executor.attempt`` (which takes this same lock), so holding the
        # lock across the blocking wait can starve it for the whole timeout.
        return attempt.wait(timeout) if attempt is not None else True

    def snapshot(self) -> ExecutionSnapshot:
        """Return current attempt snapshot or a synthetic Session-idle snapshot."""
        with self._settled():
            return self._attempt.snapshot() if self._attempt else ExecutionSnapshot(
                self.session_id, None, self._attempt_number, ExecutionState.IDLE, None, None, None,
            )

    @property
    def result(self) -> ResultT | None:
        """Return only the successful worker result of the latest attempt."""
        """Return the completed operation result, or ``None`` before success."""
        with self._settled():
            return self._attempt.result if self._attempt else None

    @property
    def attempt(self) -> ExecutionAttempt[ResultT] | None:
        """Return current/latest attempt identity without creating a new one."""
        with self._lock:
            return self._attempt
