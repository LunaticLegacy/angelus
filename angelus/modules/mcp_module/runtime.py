"""Independent MCP runtime ownership and revision-scoped leases.

The registry/configuration layer must not own live transports.  This module
keeps bridge lifecycle state separate from Agent and Tool materialization so a
server can be replaced or drained without mutating an active attempt's view.
"""

from __future__ import annotations

import threading
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from collections.abc import Iterator, Sequence
from typing import Any

from .bridge import MCPToolBridge
from .records import MCPResolvedServer

_LOGGER = logging.getLogger(__name__)


class MCPRuntimeState(StrEnum):
    STARTING = "starting"
    READY = "ready"
    FAILED = "failed"
    DRAINING = "draining"
    CLOSED = "closed"

@dataclass(frozen=True)
class MCPServerSnapshot:
    server_id: str
    server_revision: float
    name: str
    transport: str
    tool_allowlist: tuple[str, ...]

@dataclass(frozen=True)
class MCPRegistrySnapshot:
    revision: int
    servers: tuple[MCPServerSnapshot, ...]


@dataclass(frozen=True)
class MCPRuntimeKey:
    server_id: str
    server_revision: str


class MCPRuntime:
    """Own one revision-scoped bridge and its active call leases."""

    def __init__(self, key: MCPRuntimeKey, servers: Sequence[MCPResolvedServer]) -> None:
        self.key = key
        self.servers = tuple(servers)
        self._lock = threading.RLock()
        self._drained = threading.Condition(self._lock)
        self._active_calls = 0
        self._state = MCPRuntimeState.STARTING
        self._error: str | None = None
        self.bridge = MCPToolBridge(self.servers)

    @property
    def state(self) -> MCPRuntimeState:
        with self._lock:
            return self._state

    @property
    def error(self) -> str | None:
        with self._lock:
            return self._error

    def start(self) -> None:
        with self._lock:
            if self._state is not MCPRuntimeState.STARTING:
                return
        try:
            self.bridge.start()
        except Exception as exc:
            with self._lock:
                # A drain that ran while the transport was connecting already
                # owns this instance: its state must not be overwritten.
                if self._state is MCPRuntimeState.STARTING:
                    self._state = MCPRuntimeState.FAILED
                    self._error = f"{type(exc).__name__}: {exc}"
            self.bridge.close()
            raise
        with self._lock:
            # Only the STARTING -> READY transition belongs to the start.  A
            # concurrent drain()/close() has already moved this instance to
            # DRAINING/CLOSED and closes its transport, so writing READY here
            # would let lease() hand out a bridge that is being shut down.
            if self._state is MCPRuntimeState.STARTING:
                self._state = MCPRuntimeState.READY

    @contextmanager
    def lease(self) -> Iterator[MCPToolBridge]:
        with self._lock:
            if self._state is not MCPRuntimeState.READY:
                raise RuntimeError(f"MCP runtime is {self._state}")
            self._active_calls += 1
        try:
            yield self.bridge
        finally:
            with self._drained:
                self._active_calls -= 1
                if self._active_calls <= 0:
                    self._drained.notify_all()

    def drain(self, timeout: float = 5.0) -> None:
        with self._drained:
            if self._state is MCPRuntimeState.CLOSED:
                return
            self._state = MCPRuntimeState.DRAINING
            drained = self._drained.wait_for(lambda: self._active_calls == 0, timeout=timeout)
            if not drained:
                _LOGGER.warning(
                    "MCP runtime %s still has %d active call(s) after %.1fs; forcing transport close",
                    self.key.server_id,
                    self._active_calls,
                    timeout,
                )
        self.bridge.close(timeout=timeout)
        with self._lock:
            self._state = MCPRuntimeState.CLOSED


class MCPRuntimeManager:
    """Revision-scoped runtime cache with lock-free slow cleanup."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._runtimes: dict[MCPRuntimeKey, MCPRuntime] = {}

    def ensure_ready(self, key: MCPRuntimeKey, servers: Sequence[MCPResolvedServer]) -> MCPRuntime:
        with self._lock:
            runtime = self._runtimes.get(key)
            if runtime is None or runtime.state in {MCPRuntimeState.CLOSED, MCPRuntimeState.FAILED}:
                runtime = MCPRuntime(key, servers)
                self._runtimes[key] = runtime
        try:
            runtime.start()
        except BaseException:
            # A runtime that could not start reaches no caller through the
            # cache, so the attempt reclaims the instance it created instead of
            # leaving a dead transport under the key.  The start error itself is
            # what the caller must see, hence the guarded cleanup.
            self._reclaim(key, runtime)
            raise
        return runtime

    def _reclaim(self, key: MCPRuntimeKey, runtime: MCPRuntime) -> None:
        """Drop an owned runtime, never masking the caller's own failure."""
        try:
            self.drop(key, expected=runtime)
        except Exception as exc:
            _LOGGER.warning(
                "Could not reclaim MCP runtime %s: %s", key.server_id, exc
            )

    def detach(
        self,
        key: MCPRuntimeKey,
        *,
        expected: MCPRuntime | None = None,
    ) -> MCPRuntime | None:
        """Remove one key's cached runtime without draining it.

        Bookkeeping only, so a caller may run it inside its own critical
        section: an attempt that was revoked or failed has to disappear from
        the cache atomically with releasing the key that new attempts wait on,
        otherwise a retry starting during the multi-second transport close
        would pick up the dying runtime and publish a dead bridge.  The slow
        drain -- waiting for active call leases, then closing the transport,
        which joins the MCP event-loop thread -- stays outside every lock, as
        in ``drop`` below and ``_release_bridges`` on the service side.

        ``expected`` pins the ownership to the instance the caller created, so
        a slow attempt can only reclaim its own runtime and never the one a
        newer attempt already published for the same key.

        Returns the detached runtime, or ``None`` when nothing was removed.
        """
        with self._lock:
            runtime = self._runtimes.get(key)
            if runtime is None or (expected is not None and runtime is not expected):
                return None
            self._runtimes.pop(key, None)
            return runtime

    def drop(
        self,
        key: MCPRuntimeKey,
        *,
        expected: MCPRuntime | None = None,
        timeout: float = 5.0,
    ) -> bool:
        """Detach one key's runtime and drain exactly that instance outside the lock.

        A start that was revoked or that failed reaches no caller through the
        cache, so its runtime must not squat under its key until the next
        ``drain``/``close``: a later ``ensure_ready`` would hand the dead bridge
        back out.  Returns whether an entry was removed.
        """
        runtime = self.detach(key, expected=expected)
        if runtime is None:
            return False
        runtime.drain(timeout=timeout)
        return True

    def detach_matching(
        self,
        *,
        server_id: str | None = None,
        revision: str | None = None,
        uses_server: str | None = None,
    ) -> tuple[MCPRuntime, ...]:
        """Remove every matching runtime and return exactly the detached instances.

        Bookkeeping only, so a caller may run it inside its own critical
        section.  The returned instances are the *only* runtimes a later, slow
        drain may touch: nothing is looked up in the registry once this lock is
        released, so a runtime that a concurrent attempt registers under a
        matching key afterwards is never closed by an invalidation that started
        before it existed.  The identity of each returned instance is the
        generation the caller revoked.

        Args:
            server_id: Runtime-key owner to match.  The key's ``server_id``
                carries the Session id, not a configured server.
            revision: Runtime-key revision to match.
            uses_server: Configured server record id.  Matches the runtimes
                whose resolved server set contains it, which is how a catalog
                edit selects the bridges that actually became stale instead of
                every bridge in the process.
        """
        with self._lock:
            selected = [
                (key, runtime)
                for key, runtime in self._runtimes.items()
                if (server_id is None or key.server_id == server_id)
                and (revision is None or key.server_revision == revision)
                and (
                    uses_server is None
                    or any(item.record.id == uses_server for item in runtime.servers)
                )
            ]
            for key, _ in selected:
                self._runtimes.pop(key, None)
        return tuple(runtime for _, runtime in selected)

    def drain(
        self,
        *,
        server_id: str | None = None,
        revision: str | None = None,
        uses_server: str | None = None,
        timeout: float = 5.0,
    ) -> None:
        """Detach matching runtimes and drain exactly those instances outside the lock."""
        for runtime in self.detach_matching(
            server_id=server_id, revision=revision, uses_server=uses_server
        ):
            runtime.drain(timeout=timeout)

    def close(self, *, timeout: float = 5.0) -> None:
        self.drain(timeout=timeout)

    def lookup(self, key: MCPRuntimeKey) -> MCPRuntime | None:
        """Return the cached runtime for one key without creating or starting it.

        Bookkeeping only, so a tool materialization can resolve the runtime
        that owns the bridge it is about to hand out and lease every call
        against it.  The returned instance may be detached and drained by a
        concurrent invalidation at any time; its ``lease`` then refuses the
        call instead of letting it race the transport close.

        Args:
            key: Runtime key (Session id plus resolved server fingerprint).

        Returns:
            The registered runtime for ``key``, or ``None`` when no generation
            is registered under it.
        """
        with self._lock:
            return self._runtimes.get(key)
