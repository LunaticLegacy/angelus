"""Managed MCP lifecycle plus dynamic ToolRegistry provider."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from uuid import uuid4
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING

from llmfetcher import Tool
from llmfetcher.llm_types import JsonValue, ToolCallable

from ..tool_module import ToolCategory, ToolPolicy
from ..tool_module.tool_registry import ToolProviderRegistration
from .bridge import MCPBridgeWarning, MCPServer, MCPToolBridge, MCPToolError
from .records import (
    MCPBinding,
    MCPCapabilities,
    MCPProbe,
    MCPPublicServer,
    MCPResolvedServer,
)
from .store import MCPStore
from .runtime import (
    MCPRegistrySnapshot,
    MCPRuntime,
    MCPRuntimeKey,
    MCPRuntimeManager,
    MCPServerSnapshot,
)

_LOGGER = logging.getLogger(__name__)


#: Upper bound for waiting on another caller's in-flight bridge start.  It
#: exceeds the bridge readiness timeout (120s) plus its bounded closes so a
#: waiter never gives up while the owning attempt is still making progress.
_BRIDGE_START_WAIT = 180.0

#: Non-fatal notice for a start whose configuration was revoked while it ran.
_BRIDGE_CONFIG_CHANGED = "MCP configuration changed while connecting"


@dataclass
class MCPOperation:
    id: str
    kind: str
    state: str = "queued"
    result: object | None = None
    error: str | None = None


@dataclass
class _BridgeStart:
    """One in-flight bridge start that concurrent callers wait on.

    The future carries ``(bridge, error)``: either the usable bridge, or the
    message of the failed start, or neither when the start was cancelled by an
    ``invalidate`` that removed the configuration it was connecting to.  A
    cancelled start is never published to the bridge cache.
    """

    future: "Future[tuple[MCPToolBridge | None, str | None]]" = field(default_factory=Future)
    cancelled: bool = False
    #: Servers this attempt is connecting to.  A server-scoped ``invalidate``
    #: revokes exactly the starts whose resolved set contains that server, the
    #: same way it selects the runtimes that became stale.
    servers: tuple[MCPResolvedServer, ...] = ()


@dataclass(frozen=True)
class _DetachedTransports:
    """Transports and runtimes one detach removed from the caches.

    The pair is what makes the slow half safe: ``_detach_bridges`` decides
    inside the service lock which instances stop being reachable, and
    ``_release_bridges`` afterwards closes exactly those instances without
    consulting a registry again.
    """

    bridges: tuple[MCPToolBridge, ...] = ()
    runtimes: tuple[MCPRuntime, ...] = ()


def _probe_error(exc: BaseException) -> str:
    """Flatten AnyIO/TaskGroup wrappers into an actionable probe error."""
    if isinstance(exc, BaseExceptionGroup):
        return "; ".join(_probe_error(item) for item in exc.exceptions)
    code = getattr(exc, "code", None)
    data = getattr(exc, "data", None)
    detail = str(exc)
    if code is not None:
        detail = f"{detail} (code {code})"
    if data not in (None, ""):
        detail = f"{detail}: {data}"
    return f"{type(exc).__name__}: {detail}"

if TYPE_CHECKING:
    from ...core import AngelusCore
    from ..session_module import Session


def _resolved_fingerprint(servers: Sequence[MCPResolvedServer]) -> str:
    """Hash the non-secret identity of the resolved servers.

    Credentials are excluded, but ``updated_at`` changes whenever a secret is
    replaced, so a rotated token still forces a new bridge.
    """
    projection = [
        {
            "id": item.record.id,
            "name": item.record.name,
            "transport": item.record.transport,
            "command": item.record.command,
            "args": item.record.args,
            "cwd": item.record.cwd,
            "url": item.record.url,
            "auth_type": item.record.auth_type,
            "oauth_expires_at": item.record.oauth_expires_at,
            "updated_at": item.record.updated_at,
            "tools": item.tool_allowlist,
        }
        for item in servers
    ]
    return hashlib.sha256(
        json.dumps(projection, sort_keys=True).encode()
    ).hexdigest()


class MCPService:
    """Own Session MCP bridges and expose the tools authorized for each Agent."""

    def __init__(self, core: "AngelusCore") -> None:
        """Create the service over one Angelus state root."""
        self._core = core
        self.store = MCPStore(core.state_root)
        self._lock = threading.RLock()
        self._bridges: dict[tuple[str, str], MCPToolBridge] = {}
        self._bridge_starts: dict[tuple[str, str], _BridgeStart] = {}
        self._warning_lock = threading.Lock()
        self._reported_warnings: dict[str, set[tuple[str, str, str]]] = {}
        self._warning_cache: dict[tuple[str, str], tuple[MCPBridgeWarning, ...]] = {}
        self._runtimes = MCPRuntimeManager()
        self._revision = 0
        self._operations: dict[str, MCPOperation] = {}
        self._operation_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="angelus-mcp-op")

    def revision(self) -> int:
        """Return the in-process catalog revision used by new attempts."""
        with self._lock:
            return self._revision

    def operation(self, operation_id: str) -> MCPOperation:
        with self._lock:
            operation = self._operations.get(operation_id)
            if operation is None:
                raise KeyError(operation_id)
            return replace(operation)

    def register_async(self, payload: Mapping[str, JsonValue]) -> MCPOperation:
        operation = self._new_operation("register")
        self._operation_pool.submit(self._run_operation, operation.id, lambda: self.create_server(payload))
        return operation

    def remove_async(self, server_id: str) -> MCPOperation:
        operation = self._new_operation("delete")
        self._operation_pool.submit(self._run_operation, operation.id, lambda: self.remove_server(server_id))
        return operation

    def _new_operation(self, kind: str) -> MCPOperation:
        operation = MCPOperation(uuid4().hex, kind)
        with self._lock:
            self._operations[operation.id] = operation
        return operation

    def _run_operation(self, operation_id: str, action: Callable[[], object]) -> None:
        with self._lock:
            operation = self._operations[operation_id]
            operation.state = "running"
        try:
            result = action()
        except Exception as exc:
            with self._lock:
                operation.state = "failed"
                operation.error = f"{type(exc).__name__}: {exc}"
        else:
            with self._lock:
                operation.state = "completed"
                operation.result = result

    def snapshot(self, session_id: str, role: str) -> MCPRegistrySnapshot:
        """Return a secret-free, revisioned MCP view for an attempt."""
        workspace = self._core.workspaces.get(session_id)
        servers = self.store.resolve(
            session_id, workspace.project_path or workspace.state_path, role,
            agent_id=self._core.sessions.get(session_id).coordinator_name if role == "coordinator" else None,
        )
        return MCPRegistrySnapshot(
            revision=self.revision(),
            servers=tuple(MCPServerSnapshot(
                server_id=item.record.id, server_revision=item.record.updated_at,
                name=item.record.name, transport=item.record.transport,
                tool_allowlist=item.tool_allowlist,
            ) for item in servers),
        )

    def list_servers(self) -> tuple[MCPPublicServer, ...]:
        """Return every configured server without credentials."""
        return self.store.list()

    def create_server(self, payload: Mapping[str, JsonValue]) -> MCPPublicServer:
        """Create one server and bump the catalog revision."""
        # No cached bridge can cover the server that is about to exist:
        # bindings reference existing ids and ``resolve`` skips unknown ones.
        # Creating a server therefore revokes nothing, and the former
        # parameterless ``invalidate()`` only closed every Session's healthy
        # transport (and, at slow-close time, every runtime) for nothing.
        result = self.store.create(payload)
        with self._lock:
            self._revision += 1
        return result

    def replace_server(
        self, server_id: str, payload: Mapping[str, JsonValue]
    ) -> MCPPublicServer:
        """Replace one server and revoke the bridges that resolved it."""
        # ``updated_at`` is part of the resolved fingerprint, so every Session
        # that resolved this server became stale -- and only those.
        self.invalidate(server_id=server_id)
        result = self.store.replace(server_id, payload)
        with self._lock:
            self._revision += 1
        return result

    def remove_server(self, server_id: str) -> None:
        """Delete one server and revoke the bridges that resolved it."""
        # ``remove`` also drops every binding to this server, so the Sessions
        # that resolved it are exactly the ones whose bridges became stale.
        self.invalidate(server_id=server_id)
        self.store.remove(server_id)
        with self._lock:
            self._revision += 1

    def bindings(self, session_id: str) -> tuple[MCPBinding, ...]:
        """Return one Session's server bindings."""
        self._core.sessions.get(session_id)
        return self.store.read_bindings(session_id)

    @staticmethod
    def _agent_participation(session: "Session") -> dict[str, str]:
        if session.console is None:
            return {}
        return {name: worker.participation for name, worker in session.console.blueprint().workers.items()}

    def binding_targets(self, session_id: str) -> list[dict[str, str]]:
        """Expose the current Session's grantable Agent identities."""
        session = self._core.sessions.get(session_id)
        types = {"task": "subagent", "workflow": "workflow"}
        return [
            {"id": session.coordinator_name, "kind": "coordinator"},
            *(
                {"id": name, "kind": types.get(participation, "unknown")}
                for name, participation in sorted(self._agent_participation(session).items())
            ),
        ]

    def fingerprint(self, session_id: str, role: str) -> str:
        """Return a secret-free identity that forces future Agent rebuilding."""
        workspace = self._core.workspaces.get(session_id)
        servers = self.store.resolve(
            session_id, workspace.project_path or workspace.state_path, role,
            agent_id=self._core.sessions.get(session_id).coordinator_name if role == "coordinator" else None,
        )
        return _resolved_fingerprint(servers)

    def replace_bindings(
        self, session_id: str, bindings: Sequence[MCPBinding]
    ) -> tuple[MCPBinding, ...]:
        """Commit changes while the Session is idle and rebuild its tools.

        The Console transaction plus the execution admission guard serialize the
        binding write with a starting execution, so the validation and the
        SQLite write must stay inside them.  Only the bridge *detach* stays
        inside too: revoking cached transports is bookkeeping that has to be
        ordered before any new Agent materialization.  The slow half -- closing
        the detached transports and draining their runtimes, which joins the
        foreign MCP event-loop thread -- runs after both guards are released so
        a transport shutdown never extends the admission window.
        """
        session = self._core.sessions.get(session_id)
        # Match workflow edits: Console first, then the execution admission lock.
        console_guard = session.console.transaction() if session.console is not None else nullcontext()
        detached = _DetachedTransports()
        try:
            with console_guard:
                guard = session.execution.idle_edit() if session.execution is not None else nullcontext()
                try:
                    with guard:
                        known = {item["id"] for item in self.binding_targets(session_id)}
                        previous = {
                            item.server_id: set(item.agent_ids)
                            for item in self.store.read_bindings(session_id)
                        }
                        for binding in bindings:
                            unknown = set(binding.agent_ids) - known - previous.get(binding.server_id, set())
                            if unknown:
                                raise MCPToolError("Unknown Agent in MCP binding: " + ", ".join(sorted(unknown)))
                        result = self.store.write_bindings(session_id, bindings)
                        session.runtime_agents_dirty = True
                        detached = self._detach_bridges(session_id)
                        with self._lock:
                            self._revision += 1
                except RuntimeError as exc:
                    if str(exc) == "workflow_locked":
                        raise MCPToolError("Stop the Session execution before changing MCP authorization") from exc
                    raise
        finally:
            # Released guards: transport cleanup is not part of the edit.
            self._release_bridges(detached)
        return result

    def probe(self, server_id: str) -> MCPPublicServer:
        """Connect once, persist the discovery snapshot, and disconnect."""
        stored = self.store.get_internal(server_id)
        server = MCPResolvedServer(
            record=stored.record,
            secrets=stored.secrets,
            tool_allowlist=(),
            project_root="",
        )
        bridge = MCPToolBridge([server])
        try:
            bridge.start()
            if bridge.warnings:
                raise MCPToolError(bridge.warnings[0].message)
            capabilities = bridge.capability_snapshot()
            probe = MCPProbe(ok=True, checked_at=time.time())
        except Exception as exc:
            capabilities = MCPCapabilities()
            probe = MCPProbe(
                ok=False,
                checked_at=time.time(),
                error=_probe_error(exc)[:1000],
            )
        finally:
            bridge.close()
        # ``set_probe`` rewrites ``updated_at`` (part of the fingerprint) and
        # ``probe.ok`` gates ``resolve``, so only the Sessions that resolved
        # this server need a new bridge; other Sessions keep theirs.
        self.invalidate(server_id=server_id)
        return self.store.set_probe(server_id, probe, capabilities)

    @staticmethod
    def _prepare_servers(
        servers: Sequence[MCPResolvedServer],
    ) -> tuple[list[MCPResolvedServer], list[MCPBridgeWarning]]:
        """Split resolved servers into connectable entries and non-fatal warnings."""
        valid: list[MCPResolvedServer] = []
        warnings: list[MCPBridgeWarning] = []
        seen: set[str] = set()
        for item in servers:
            try:
                parsed = MCPServer.from_record(item.record, item.secrets)
            except MCPToolError as exc:
                warnings.append(MCPBridgeWarning(
                    server=item.record.name or item.record.id,
                    transport=item.record.transport,
                    code="invalid_config",
                    message=_probe_error(exc)[:1000],
                ))
                continue
            if parsed.name in seen:
                warnings.append(MCPBridgeWarning(
                    server=parsed.name,
                    transport=parsed.transport,
                    code="duplicate_name",
                    message=(
                        f"MCP server name {parsed.name!r} is duplicated; "
                        "only the first binding is used"
                    ),
                ))
                continue
            seen.add(parsed.name)
            valid.append(item)
        return valid, warnings

    def _report_warning(
        self, session: "Session", agent_name: str, warning: MCPBridgeWarning
    ) -> None:
        """Persist one MCP warning through the shared runtime notice contract."""
        attempt = session.execution.attempt if session.execution is not None else None
        if attempt is None:
            return
        execution_id = str(getattr(attempt, "execution_id", "") or "")
        key = (warning.server, warning.code, warning.message)
        with self._warning_lock:
            seen = self._reported_warnings.get(execution_id)
            if seen is None:
                seen = set()
                self._reported_warnings[execution_id] = seen
                while len(self._reported_warnings) > 64:
                    self._reported_warnings.pop(next(iter(self._reported_warnings)))
            if key in seen:
                return
            seen.add(key)
        try:
            attempt.warn(
                warning.code,
                warning.message,
                source="mcp",
                details={
                    "server": warning.server,
                    "transport": warning.transport,
                },
                agent=agent_name,
            )
        except Exception as exc:
            _LOGGER.warning(
                "Could not persist MCP warning for %s: %s", warning.server, exc
            )

    def tools(
        self, session: "Session", role: str, agent_name: str
    ) -> list[Tool]:
        """Return the Session's MCP tools allowed for one Agent.

        A server that cannot connect is reported as a durable warning and
        skipped; healthy servers still contribute tools, and an all-failed MCP
        set leaves the Agent running without MCP tools.
        """
        session_id = session.execution.session_id
        workspace = self._core.workspaces.get(session_id)
        participation = self._agent_participation(session).get(agent_name) if role == "worker" else None
        servers = self.store.resolve(
            session_id, workspace.project_path or workspace.state_path, role,
            agent_id=agent_name, participation=participation,
        )
        if not servers:
            return []
        fingerprint = _resolved_fingerprint(servers)
        valid_servers, warnings = self._prepare_servers(servers)
        key = (session_id, fingerprint)
        bridge: MCPToolBridge | None = None
        runtime: MCPRuntime | None = None
        if valid_servers:
            bridge = self._obtain_bridge(key, valid_servers, warnings)
        if bridge is not None:
            runtime = self._runtimes.lookup(MCPRuntimeKey(key[0], key[1]))
            if runtime is not None and runtime.bridge is not bridge:
                # Only the generation that owns this bridge may be leased for
                # its tool calls; a foreign instance is ignored and the call
                # takes the plain path the closed bridge already rejects.
                runtime = None
            warnings.extend(getattr(bridge, "warnings", ()))
        with self._warning_lock:
            if warnings:
                self._warning_cache[key] = tuple(warnings)
            else:
                self._warning_cache.pop(key, None)
        for warning in warnings:
            self._report_warning(session, agent_name, warning)
        if bridge is None:
            return []

        def approve_mcp(_server, _agent, _capability, _details):
            control = session.run_control
            handler = getattr(control, "approval_handler", None) if control is not None else None
            if handler is None:
                return {"decision": "reject", "reason": "no_active_approval_handler"}
            return handler(_server, _agent, _capability, _details)

        def sample_mcp(params):
            control = session.run_control
            connector_id = getattr(control, "connector_id", None) if control is not None else None
            return self._core.session_service.sample_mcp(session_id, params, connector_id=connector_id)

        bridge.set_approval_handler(approve_mcp)
        bridge.set_sampling_handler(sample_mcp)

        result: list[Tool] = []
        for tool in bridge.tools_for(agent_name):
            server = next(
                (
                    item
                    for item in valid_servers
                    if tool.name.startswith(f"mcp.{item.record.name}.")
                ),
                None,
            )
            if server is None:
                continue
            allowed = server.tool_allowlist
            remote = tool.name.rsplit(".", 1)[-1]
            if not allowed or tool.name in allowed or remote in allowed:
                remote_handler = tool.handler

                def controlled_handler(
                    _handler: ToolCallable = remote_handler,
                    **arguments: object,
                ) -> object:
                    unregister = lambda: None
                    if session.run_control is not None:
                        unregister = session.run_control.for_agent(
                            agent_name
                        ).register_force_canceller(
                            lambda _request: bridge.cancel_agent(agent_name)
                        )
                    try:
                        if runtime is None:
                            return _handler(**arguments)
                        # The lease keeps a concurrent invalidation's drain
                        # waiting for this call instead of cancelling it when
                        # the transport closes.
                        with runtime.lease():
                            return _handler(**arguments)
                    finally:
                        unregister()

                result.append(
                    Tool(
                        tool.name,
                        tool.description,
                        tool.schemas,
                        controlled_handler,
                    )
                )
        return result

    def report_warnings(
        self, session: "Session", role: str, agent_name: str
    ) -> None:
        """Re-emit cached MCP warnings for a later attempt using the same bridge."""
        session_id = session.execution.session_id
        workspace = self._core.workspaces.get(session_id)
        participation = self._agent_participation(session).get(agent_name) if role == "worker" else None
        servers = self.store.resolve(
            session_id, workspace.project_path or workspace.state_path, role,
            agent_id=agent_name, participation=participation,
        )
        if not servers:
            return
        key = (session_id, _resolved_fingerprint(servers))
        with self._warning_lock:
            warnings = self._warning_cache.get(key, ())
        for warning in warnings:
            self._report_warning(session, agent_name, warning)

    @staticmethod
    def _runtime_failed_warning(
        valid_servers: Sequence[MCPResolvedServer], message: str
    ) -> MCPBridgeWarning:
        """Build the non-fatal notice for a runtime that could not be started."""
        return MCPBridgeWarning(
            server=", ".join(item.record.name for item in valid_servers),
            transport=", ".join(item.record.transport for item in valid_servers),
            code="runtime_failed",
            message=message,
        )

    def _obtain_bridge(
        self,
        key: tuple[str, str],
        valid_servers: Sequence[MCPResolvedServer],
        warnings: list[MCPBridgeWarning],
    ) -> MCPToolBridge | None:
        """Return the bridge for one resolved server set, starting it single-flight.

        The service lock only guards the cache bookkeeping.  Connecting a remote
        MCP server -- its event-loop thread, readiness wait and tool discovery --
        and waiting for another caller's attempt both happen outside it, so a
        slow handshake cannot stall any other Session's revision, operation or
        binding work.  Exactly one caller per key performs the start; the others
        wait for its outcome.  A failed start is not cached, so a later call
        retries it, and every caller reports the failure as the same durable
        warning.
        """
        with self._lock:
            cached = self._bridges.get(key)
            if cached is not None:
                # No liveness check on the hit path: ``_detach_bridges`` drops
                # this entry in the same critical section that detaches the
                # runtime behind it, so a bridge that is about to be closed is
                # no longer reachable here.
                return cached
            start = self._bridge_starts.get(key)
            leader = start is None
            if leader:
                start = _BridgeStart(servers=tuple(valid_servers))
                self._bridge_starts[key] = start
        if leader:
            bridge, error = self._start_bridge(key, start, valid_servers)
        else:
            try:
                bridge, error = start.future.result(timeout=_BRIDGE_START_WAIT)
            except TimeoutError:
                bridge = None
                error = f"MCP bridge start is still running after {_BRIDGE_START_WAIT:.0f}s"
        if error is not None:
            warnings.append(self._runtime_failed_warning(valid_servers, error))
        return bridge

    def _start_bridge(
        self,
        key: tuple[str, str],
        start: _BridgeStart,
        valid_servers: Sequence[MCPResolvedServer],
    ) -> tuple[MCPToolBridge | None, str | None]:
        """Connect one runtime as the single flight and publish its outcome.

        Releasing the start slot, deciding whether the bridge becomes reachable
        and detaching a runtime this attempt will not publish all belong to one
        service-lock critical section, so a retry for the same key either waits
        for this attempt or starts from a clean cache.  The slow half -- closing
        the discarded bridge and draining the detached runtime, which joins the
        MCP event-loop thread -- runs after that section, so no close and no
        join ever happens while the lock is held.
        """
        bridge: MCPToolBridge | None = None
        error: str | None = None
        runtime_key = MCPRuntimeKey(key[0], key[1])
        owned_runtime: MCPRuntime | None = None
        try:
            with self._lock:
                revoked = start.cancelled
            if revoked:
                # invalidate() already removed this configuration, so do not
                # spend a remote handshake on a bridge nobody may use.
                error = _BRIDGE_CONFIG_CHANGED
            else:
                # Blocking work: never under the service lock.
                owned_runtime = self._runtimes.ensure_ready(
                    runtime_key, valid_servers
                )
                bridge = owned_runtime.bridge
        except Exception as exc:
            error = _probe_error(exc)[:1000]
        finally:
            if bridge is None and error is None:
                # A non-Exception interruption still has to release waiters.
                error = "MCP bridge start was interrupted"
            discarded: MCPToolBridge | None = None
            stale_runtime: MCPRuntime | None = None
            with self._lock:
                if self._bridge_starts.get(key) is start:
                    self._bridge_starts.pop(key, None)
                if bridge is not None:
                    if start.cancelled:
                        # invalidate() revoked this configuration while it was
                        # connecting: the bridge must not become reachable.
                        discarded, bridge = bridge, None
                        error = _BRIDGE_CONFIG_CHANGED
                    else:
                        self._bridges[key] = bridge
                if bridge is None and owned_runtime is not None:
                    # An invalidate() that revoked this start may have drained
                    # _runtimes before ensure_ready() registered the runtime of
                    # this attempt, so that runtime is reclaimed here instead of
                    # squatting under a stale key.  Detaching it is bookkeeping
                    # and belongs inside the critical section: it has to be
                    # atomic with releasing the start slot, or a retry for the
                    # same key would reuse the runtime this attempt is about to
                    # shut down.  A failed start is reclaimed by ensure_ready
                    # itself, which owns the instance it created.
                    stale_runtime = self._runtimes.detach(
                        runtime_key, expected=owned_runtime
                    )
            if not start.future.done():
                start.future.set_result((bridge, error))
            # Slow half: no transport close, join or drain under the lock.
            if discarded is not None:
                discarded.close()
            if stale_runtime is not None:
                stale_runtime.drain()
        return bridge, error

    def _detach_bridges(
        self, session_id: str | None = None, *, server_id: str | None = None
    ) -> _DetachedTransports:
        """Remove cached bridges, pending starts and their runtimes, without closing.

        Bookkeeping only, so it can run inside a caller's critical section; the
        returned transports and runtimes are closed by ``_release_bridges``
        outside it.

        The runtimes are detached by identity inside the same critical section,
        and every cache entry that pointed at a detached runtime is dropped
        there too.  That is what keeps a revoked bridge out of reach of a later
        ``_obtain_bridge`` and, just as important, keeps a runtime another
        attempt registers for the same Session while the slow close is still
        running out of this invalidation's reach.

        Args:
            session_id: Session to revoke; ``None`` selects every Session.
            server_id: Configured server record id; only bridges whose resolved
                server set contains it are revoked, so an unrelated Session's
                healthy transport survives a catalog edit.
        """
        with self._lock:
            runtimes = self._runtimes.detach_matching(
                server_id=session_id, uses_server=server_id
            )
            keys: list[tuple[str, str]] = []
            for runtime in runtimes:
                key = (runtime.key.server_id, runtime.key.server_revision)
                # Identity, not just the key: only the entry this call detached
                # is revoked, never a newer generation published under it.
                if self._bridges.get(key) is runtime.bridge:
                    keys.append(key)
            if session_id is not None or server_id is None:
                # A Session-scoped or global revoke takes every fingerprint of
                # that scope, including entries whose runtime is not registered
                # (a start that has not published yet).
                keys.extend(
                    key
                    for key in self._bridges
                    if session_id is None or key[0] == session_id
                )
            bridges: list[MCPToolBridge] = []
            for key in dict.fromkeys(keys):
                bridge = self._bridges.pop(key, None)
                if bridge is not None:
                    bridges.append(bridge)
            for key, start in self._bridge_starts.items():
                if session_id is not None and key[0] != session_id:
                    continue
                if server_id is not None and not any(
                    item.record.id == server_id for item in start.servers
                ):
                    continue
                start.cancelled = True
            revoked = set(keys)
        with self._warning_lock:
            for key in [
                key for key in self._warning_cache
                if (session_id is None and server_id is None)
                or key in revoked
                or (session_id is not None and key[0] == session_id)
            ]:
                self._warning_cache.pop(key, None)
        return _DetachedTransports(tuple(bridges), runtimes)

    def _release_bridges(
        self, detached: _DetachedTransports, *, timeout: float = 5.0
    ) -> None:
        """Drain detached runtimes, then close detached transports, outside every lock.

        Draining comes first because ``bridge.close`` cancels every in-flight
        call of the transport, while ``runtime.drain`` waits for the tool-call
        leases a running Agent holds.  Closing first would cancel the very call
        the drain is supposed to let finish.

        Only the instances ``_detach_bridges`` returned are touched; the runtime
        registry is never scanned here, so a runtime that another attempt
        registers while this close is still joining the MCP event-loop thread
        keeps running.  ``drain`` closes the bridge of its own runtime and
        ``bridge.close`` is idempotent, so the second loop only closes bridges
        that carried no runtime entry.
        """
        for runtime in detached.runtimes:
            runtime.drain(timeout=timeout)
        for bridge in detached.bridges:
            bridge.close(timeout=timeout)

    def invalidate(
        self,
        session_id: str | None = None,
        *,
        server_id: str | None = None,
        timeout: float = 5.0,
    ) -> None:
        """Revoke cached bridges for one Session, one server, or everything.

        Args:
            session_id: Session whose bridges are revoked; ``None`` selects
                every Session.
            server_id: Configured server record id; only bridges whose resolved
                server set contains it are revoked.
            timeout: Upper bound passed to each transport close and runtime drain.
        """
        # Slow transport cleanup must never run under the service lock.
        self._release_bridges(
            self._detach_bridges(session_id, server_id=server_id), timeout=timeout
        )

    def close(self, *, timeout: float = 5.0) -> None:
        """Close every cached bridge."""
        self.invalidate(timeout=timeout)
        self._operation_pool.shutdown(wait=False, cancel_futures=True)


class MCPToolProvider:
    """Materialize MCP tools for one Agent within an Agent role."""

    def __init__(self, service: MCPService) -> None:
        self._service = service

    def materialize(
        self,
        session: "Session",
        policy: ToolPolicy,
        role: str,
        agent_name: str | None = None,
    ) -> list[Tool]:
        """Return the MCP tools bound to this Session and Agent.

        The Session profile owns external-MCP authorization: a Session whose
        ``mcp`` category is not granted receives no MCP tool at all, whatever
        its bindings say.  Discovered MCP tool names are
        ``mcp.<server>.<tool>`` and are therefore neither enumerable in a
        persisted profile nor expressible as individual Tool grants, so the
        category switch is the profile-level grant and per-tool narrowing stays
        on the Session binding's own ``tools`` allowlist, which is a different
        layer than the profile.
        """
        if "mcp" not in policy.categories:
            return []
        return self._service.tools(
            session,
            role,
            agent_name or ("coordinator" if role == "coordinator" else "worker"),
        )


def mcp_tool_registration(service: MCPService) -> ToolProviderRegistration:
    """Register the Session-scoped MCP tool provider."""
    return ToolProviderRegistration(
        "mcp",
        MCPToolProvider(service),
        (ToolCategory("mcp", "MCP", "Session 绑定的外部 MCP 工具。"),),
        (),
    )
