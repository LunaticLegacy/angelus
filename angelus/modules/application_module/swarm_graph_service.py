"""Single read/write gateway for a Session's swarm execution graph.

Every HTTP graph edit, model-facing ``swarm_*`` tool, control pre-registration
and UI projection must go through this service.  It is the only place allowed
to combine the durable ``ConsoleState`` blueprint with the live ``AgentSwarm``
and the only place allowed to apply a topology mutation to either.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from contextlib import nullcontext
import hashlib
import json
from typing import TYPE_CHECKING, Callable

from ..console_module import ConsoleDomainError, ConsoleState
from ..console_module.console_state import ConsoleBlueprint
from ..console_module.projection_service import RunGraphProjector
from ..execution_module import ExecutionState, is_active_state
from llmfetcher.swarm_module.snapshots import SwarmViewSnapshot
from llmfetcher.swarm_module.task_bus import append_subagent_report_instruction

if TYPE_CHECKING:
    from ...core import AngelusCore
    from ..session_module.session_handler import Session

_ACTIVE_STATES = {
    ExecutionState.RUNNING,
    ExecutionState.STOPPING,
    ExecutionState.FORCE_STOPPING,
}


def _rollback_failures(
    console: ConsoleState,
    previous: ConsoleBlueprint,
    cleanup: Callable[[], object] | None = None,
) -> list[BaseException]:
    """Attempt every rollback action and return failures for aggregation."""
    failures: list[BaseException] = []
    try:
        console.replace(previous)
        # The restore is durable only once its deferred write lands, so the
        # commit belongs to this rollback scope and its failure to ``failures``.
        console.commit()
    except BaseException as exc:
        failures.append(exc)
    if cleanup is not None:
        try:
            cleanup()
        except BaseException as exc:
            failures.append(exc)
    return failures


@dataclass(frozen=True)
class SwarmGraphResult:
    """Outcome of one topology mutation plus the canonical graph snapshot.

    Attributes:
        status: Model-facing status text describing the accepted mutation.
        snapshot: Canonical graph snapshot after the mutation.
        payload: Optional operation payload, such as a dispatched assignment.
    """

    status: str
    snapshot: dict[str, object]
    payload: object | None = None


class WorkflowError(ConsoleDomainError):
    """A structured workflow commit failure safe for HTTP presentation."""
    def __init__(self, code: str, message: str, revision: str | None = None):
        super().__init__(message)
        self.code = code
        self.revision = revision


class SwarmGraphService:
    """Read and mutate one Session's swarm execution graph through one path.

    The gateway is the only component that combines the durable
    ``ConsoleState`` blueprint with the live ``AgentSwarm``. Adapters must not
    call ``ConsoleState`` topology mutators or ``AgentSwarm`` dynamic methods
    directly.
    """

    def __init__(self, core: "AngelusCore") -> None:
        """Bind the gateway to the application composition root.

        Args:
            core: Process-wide composition root owning Sessions and services.
        """
        self._core = core
        self._projector = RunGraphProjector()

    def snapshot(self, session_id: str, execution_id: str | None = None, *, execution_only: bool = False) -> dict[str, object]:
        """Return the one canonical swarm execution graph snapshot.

        Args:
            session_id: Stable Session identity to inspect.
            execution_id: Optional attempt identity; ``None`` selects the
                latest/live attempt.

        Returns:
            Nodes, edges, assignments, task states and topology metadata.
            ``source`` is ``"live"`` when the active swarm supplied the graph,
            otherwise ``"durable"``.

        Raises:
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        executor = session.execution
        status = executor.snapshot() if executor is not None else None
        live_snapshot = self._live_view(session, execution_id)
        live = live_snapshot is not None
        live_status = None
        if live and status is not None:
            if is_dataclass(status):
                live_status = asdict(status)
            else:
                state = status.state
                live_status = {
                    "state": state.value if isinstance(state, ExecutionState) else state,
                    "execution_id": status.execution_id,
                }
        if executor is None:
            graph = self._projector.project(session_id, self._core.state_root / "sessions" / session_id)
        else:
            graph = self._projector.project(
                session_id,
                executor.root,
                execution_id=execution_id,
                live_snapshot=live_snapshot,
                live_status=live_status,
            )
        blueprint = session.console.blueprint() if session.console is not None else None
        if live_snapshot is not None and not graph.get("nodes"):
            graph["nodes"] = [node.to_json() for node in live_snapshot.nodes]
            graph["edges"] = [edge.to_json() for edge in live_snapshot.edges]
        if execution_only:
            # Historical inspection must not fill missing edges/nodes from the
            # current, possibly edited configuration.
            graph["source"] = "live" if live else "durable"
        else:
            # A default read represents the current Session graph.  When an
            # idle Session still has a completed attempt, its checkpoint is
            # history; only an explicit execution_id/execution_only query may
            # expose that old topology without the current workflow overlay.
            current_view = None
            if not live and execution_id is None:
                current_view = self._idle_view(session)
            self._decorate(
                graph,
                blueprint,
                live,
                overlay_workflow=execution_id is None,
                current_view=current_view,
            )
        return graph

    @staticmethod
    def _idle_view(session: "Session") -> SwarmViewSnapshot | None:
        """Read the materialized idle swarm view without changing its state.

        A custom or externally materialized swarm can legally contain Agent
        identities that predate the console blueprint (for example in
        migration tests).  The default idle projection unions that current
        view with the durable blueprint so topology stays aligned with saves
        while preserving identities the swarm already owns.
        """
        view = getattr(getattr(session, "swarm", None), "view_snapshot", None)
        if not callable(view):
            return None
        try:
            candidate = view()
        except Exception:
            return None
        return candidate if isinstance(candidate, SwarmViewSnapshot) else None

    def live_view(
        self, session_id: str, execution_id: str | None = None
    ) -> SwarmViewSnapshot | None:
        """Return the typed live view for an active Session attempt.

        The gateway is the only component allowed to read the live swarm, so
        adapters that need the typed snapshot (for example the execution
        service while committing a checkpoint) come through here instead of
        touching ``Session.swarm`` directly.

        Args:
            session_id: Stable Session identity to inspect.
            execution_id: Optional attempt identity; ``None`` accepts the
                current attempt.

        Returns:
            The live snapshot, or ``None`` when the Session has no active
            attempt or no materialized swarm.

        Raises:
            KeyError: If the Session does not exist.
        """
        return self._live_view(self._session(session_id), execution_id)

    def _live_view(
        self, session: "Session", execution_id: str | None
    ) -> SwarmViewSnapshot | None:
        """Read one live snapshot, or ``None`` when the attempt is not live."""
        executor = session.execution
        swarm = session.swarm
        if executor is None or swarm is None:
            return None
        status = executor.snapshot()
        if status.state not in _ACTIVE_STATES:
            return None
        if execution_id is not None and execution_id != status.execution_id:
            return None
        return swarm.view_snapshot()

    def topology(self, session_id: str) -> dict[str, object]:
        """Return the editable static topology derived from :meth:`snapshot`.

        Args:
            session_id: Stable Session identity to inspect.

        Returns:
            Agent nodes, dependency edges, mappers, routers and revision.

        Raises:
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        console = self._require_console(session)
        with console.transaction():
            blueprint = console.blueprint()
            document = self._workflow_document(blueprint)
            status = session.execution.snapshot() if session.execution else None
            active = status is not None and is_active_state(status.state)
            document.update(editable=not active, lock_reason="workflow_locked" if active else None,
                            execution_id=status.execution_id if status else None)
            return document

    @staticmethod
    def _workflow_document(blueprint: ConsoleBlueprint) -> dict[str, object]:
        """Project only durable configuration and hash its canonical content."""
        nodes = [{"id": "coordinator", "kind": "agent", "role": "coordinator", "system_prompt": ""}]
        nodes.extend({"id": worker.name, "kind": "agent", "role": worker.role,
                      "system_prompt": worker.system_prompt, "origin": worker.origin,
                      "created_by": worker.created_by, "participation": worker.participation}
                     for worker in sorted(blueprint.workers.values(), key=lambda item: item.name))
        content = {
            "nodes": nodes,
            "edges": [{"source": edge.source, "target": edge.target, "kind": "dependency"}
                      for edge in sorted(blueprint.connections, key=lambda edge: (edge.source, edge.target))],
            "mappers": dict(blueprint.mappers),
            "routers": {name: sorted(targets) for name, targets in blueprint.routers.items()},
        }
        canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return {"kind": "angelus.workflow", "schema_version": 1,
                "revision": hashlib.sha256(canonical.encode()).hexdigest(), **content}

    def replace_workflow(self, session_id: str, expected_revision: str, *, nodes: list[dict],
                         edges: list[dict], mappers: dict[str, str], routers: dict[str, list[str]]) -> dict[str, object]:
        """Commit a validated workflow atomically against execution start and other editors."""
        session = self._session(session_id)
        console = self._require_console(session)
        # Match the existing console -> executor lock order used by graph reads.
        with console.transaction():
            # Read-only preparation: copying the blueprint, hashing the
            # canonical revision and validating the complete draft do not
            # change Session state, and the console transaction already
            # excludes other editors while the admission lock is still free.
            previous = console.blueprint()
            revision = self._workflow_document(previous)["revision"]
            candidate: ConsoleBlueprint | None = None
            candidate_error: ConsoleDomainError | None = None
            try:
                candidate = console.workflow_candidate(nodes, edges, mappers, routers)
            except ConsoleDomainError as exc:
                # Reported below, so an active execution still answers
                # ``workflow_locked`` ahead of an invalid draft.
                candidate_error = exc
            guard = session.execution.idle_edit() if session.execution else nullcontext()
            try:
                with guard:
                    if expected_revision != revision:
                        raise WorkflowError("revision_conflict", "Workflow changed; reload before saving", str(revision))
                    if candidate_error is not None:
                        raise WorkflowError("invalid_workflow", str(candidate_error)) from candidate_error
                    if candidate is None:  # pragma: no cover - both paths set a value
                        raise WorkflowError("invalid_workflow", "Workflow draft could not be validated")
                    previous_swarm, previous_agents = session.swarm, session.agents
                    try:
                        console.replace(candidate)
                        self.materialize(session_id)
                        # The deferred durable write is part of the mutation:
                        # committing it here keeps a failed fsync inside the
                        # rollback scope instead of escaping after the guard.
                        console.commit()
                    except BaseException as exc:
                        session.swarm, session.agents = previous_swarm, previous_agents
                        failures = _rollback_failures(console, previous)
                        if failures:
                            raise WorkflowError("rollback_failed", "Workflow restore failed; reload and inspect server logs") from None
                        if not isinstance(exc, Exception):
                            raise
                        raise WorkflowError("materialization_failed", "Workflow could not be applied; previous configuration restored") from None
            except RuntimeError as exc:
                if str(exc) == "workflow_locked":
                    raise WorkflowError("workflow_locked", "Workflow editing is locked while an execution is active") from None
                raise
            # The projection is read-only: computing it after the admission
            # guard is released keeps attempt allocation unblocked for it.
            return self.topology(session_id)

    def materialize(self, session_id: str, *, connector_id: str | None = None) -> None:
        """Rebuild the live swarm from the durable blueprint.

        This is the write path's only materializer; callers must reach it
        through :meth:`apply`-style methods rather than calling
        ``SessionService.rebuild_swarm`` directly.

        Args:
            session_id: Stable Session identity whose live swarm is rebuilt.
            connector_id: Optional explicit connector for this materialization;
                passed through without modifying Session preferences.

        Returns:
            None. The Session's live ``AgentSwarm`` is replaced in place.

        Raises:
            KeyError: If the Session does not exist.
        """
        if connector_id is None:
            self._core.session_service.rebuild_swarm(session_id)
        else:
            self._core.session_service.rebuild_swarm(session_id, connector_id=connector_id)

    def control_nodes(self, session_id: str) -> list[dict[str, object]]:
        """Return agent nodes used to pre-register control views.

        Args:
            session_id: Stable Session identity whose attempt is starting.

        Returns:
            Agent nodes from the live graph when available, otherwise the
            durable blueprint. Routing and task nodes are excluded.

        Raises:
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        view = session.swarm.view_snapshot if session.swarm is not None else None
        if view is not None:
            try:
                candidate = view()
            except Exception:
                candidate = None
            if isinstance(candidate, SwarmViewSnapshot):
                agents = [
                    node.to_json()
                    for node in candidate.nodes
                    if node.kind == "agent"
                ]
                if agents:
                    return agents
            elif isinstance(candidate, dict):
                nodes = candidate.get("nodes")
                if isinstance(nodes, list):
                    agents = [
                        node for node in nodes
                        if isinstance(node, dict) and node.get("kind") == "agent"
                    ]
                    if agents:
                        return agents
        blueprint = session.console.blueprint() if session.console is not None else None
        if blueprint is None:
            return []
        return [
            {"id": "coordinator", "kind": "agent", "role": "coordinator"},
            *[
                {"id": worker.name, "kind": "agent", "role": worker.role}
                for worker in sorted(blueprint.workers.values(), key=lambda item: item.name)
            ],
        ]

    def add_agent(self, session_id: str, name: str, system_prompt: str, *, created_by="user") -> SwarmGraphResult:
        """Add one worker to the durable and live graph through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            name: Unique worker identity.
            system_prompt: Worker-specific instructions; never a secret.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the worker name is invalid or duplicated,
                or if the live swarm rejects the add.
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        console = self._require_console(session)
        with console.transaction():
            previous = console.blueprint()
            console.add_worker(name, system_prompt, origin="runtime" if self._is_live(session) else "blueprint", created_by=created_by)
            worker = None
            try:
                if self._is_live(session):
                    swarm = self._require_live_swarm(session)
                    worker = self._core.session_service.create_runtime_worker(session_id, name, system_prompt)
                    result = swarm.dynamic_add_agent(name, worker, created_by=created_by)
                    if str(result).startswith("Error:"):
                        raise ConsoleDomainError(str(result))
                    session.agents.append(worker)
                    if session.run_control is not None:
                        session.run_control.for_agent(name)
                else:
                    self.materialize(session_id)
                console.commit()
            except BaseException as exc:
                cleanup = (
                    (lambda: session.swarm.dynamic_remove_agent(name))
                    if worker is not None and session.swarm is not None
                    else None
                )
                failures = _rollback_failures(console, previous, cleanup)
                if failures:
                    raise BaseExceptionGroup(
                        "swarm graph mutation and rollback both failed",
                        [exc, *failures],
                    ) from exc
                raise
            return SwarmGraphResult(f"Agent '{name}' created", self.snapshot(session_id))

    def remove_agent(self, session_id: str, name: str) -> SwarmGraphResult:
        """Remove one worker from the durable and live graph through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            name: Existing worker identity.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the worker is unknown, is the coordinator,
                or if the live swarm rejects the removal.
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        console = self._require_console(session)
        with console.transaction():
            previous = console.blueprint()
            live = self._is_live(session)
            worker = None
            if live and session.swarm is not None:
                try:
                    worker = session.swarm.get_agent(name)
                except KeyError:
                    worker = None
            console.remove_worker(name)
            try:
                if live:
                    swarm = self._require_live_swarm(session)
                    result = swarm.dynamic_remove_agent(name)
                    if str(result).startswith("Error:"):
                        raise ConsoleDomainError(str(result))
                    session.agents = [agent for agent in session.agents if agent is not worker]
                    if session.run_control is not None:
                        session.run_control.forget_agent(name)
                else:
                    self.materialize(session_id)
                console.commit()
            except BaseException as exc:
                failures = _rollback_failures(console, previous)
                if failures:
                    raise BaseExceptionGroup(
                        "swarm graph mutation and rollback both failed",
                        [exc, *failures],
                    ) from exc
                raise
            return SwarmGraphResult(f"Agent '{name}' removed", self.snapshot(session_id))

    def dispatch_agent(
        self,
        session_id: str,
        name: str,
        system_prompt: str,
        dispatch: Callable[[object], object],
        *, created_by: str | None = None,
    ) -> SwarmGraphResult:
        """Create one Worker and dispatch its first task through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            name: Unique worker identity.
            system_prompt: Worker-specific instructions; never a secret.
            dispatch: Callback receiving the created worker and returning the
                TaskBus assignment; it must only dispatch, never persist.

        Returns:
            Mutation status, graph snapshot, and the dispatch payload.

        Raises:
            ConsoleDomainError: If the run is idle, the worker name is invalid,
                or the live swarm rejects the dispatch.
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        console = self._require_console(session)
        with console.transaction():
            previous = console.blueprint()
            worker_prompt = append_subagent_report_instruction(system_prompt)
            console.add_worker(name, worker_prompt, origin="runtime", created_by=created_by, participation="task")
            worker = None
            payload = None
            try:
                if not self._is_live(session):
                    raise ConsoleDomainError("dispatch requires an active run")
                worker = self._core.session_service.create_runtime_worker(session_id, name, worker_prompt)
                payload = dispatch(worker)
                session.agents.append(worker)
                if session.run_control is not None:
                    session.run_control.for_agent(name)
                from .task_history_service import persist_task_history
                persist_task_history(session)
                console.commit()
            except BaseException as exc:
                def cleanup():
                    from .task_history_service import persist_task_history
                    errors: list[BaseException] = []
                    rollback = getattr(session.swarm, "rollback_task", None)
                    if callable(rollback):
                        try:
                            rollback(name)
                        except BaseException as error:
                            errors.append(error)
                    try:
                        session.swarm.dynamic_remove_agent(name)
                    except BaseException as error:
                        errors.append(error)
                    try:
                        persist_task_history(session)
                    except BaseException as error:
                        errors.append(error)
                    if errors:
                        raise errors[0] if len(errors) == 1 else BaseExceptionGroup(
                            "dispatch rollback failed", errors
                        )

                failures = _rollback_failures(
                    console, previous,
                    cleanup if worker is not None and session.swarm is not None else None,
                )
                if failures:
                    raise BaseExceptionGroup(
                        "swarm graph mutation and rollback both failed",
                        [exc, *failures],
                    ) from exc
                raise
            return SwarmGraphResult(f"Task dispatched to '{name}'", self.snapshot(session_id), payload)

    def add_connection(self, session_id: str, source: str, target: str) -> SwarmGraphResult:
        """Add one acyclic dependency edge through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            source: Existing upstream Agent identity.
            target: Existing downstream Agent identity.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the edge is invalid, duplicated, cyclic, or
                rejected by the live swarm.
            KeyError: If the Session does not exist.
        """
        return self._mutate(
            session_id,
            lambda console: console.add_connection(source, target),
            lambda swarm: swarm.dynamic_add_connection(source, target),
            "Connection added",
        )

    def remove_connection(self, session_id: str, source: str, target: str) -> SwarmGraphResult:
        """Remove one dependency edge through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            source: Existing upstream Agent identity.
            target: Existing downstream Agent identity.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the edge is absent or rejected by the live
                swarm.
            KeyError: If the Session does not exist.
        """
        return self._mutate(
            session_id,
            lambda console: console.remove_connection(source, target),
            lambda swarm: swarm.dynamic_remove_connection(source, target),
            "Connection removed",
        )

    def set_mapper(self, session_id: str, agent: str, mode: str) -> SwarmGraphResult:
        """Set one declarative mapper through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            agent: Existing receiving Agent identity.
            mode: One of ``concat``, ``json``, or ``labelled``.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the Agent or mode is invalid, or the live
                swarm rejects the mapper.
            KeyError: If the Session does not exist.
        """
        return self._mutate(
            session_id,
            lambda console: console.mapper(agent, mode),
            lambda swarm: swarm.dynamic_set_mapper(agent, mode),
            f"Mapper for '{agent}' set to {mode}",
        )

    def set_router(self, session_id: str, agent: str, targets: list[str]) -> SwarmGraphResult:
        """Set one fixed router target list through one path.

        Args:
            session_id: Stable Session identity owning the graph.
            agent: Existing routing source Agent identity.
            targets: Existing successor Agent identities.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If any Agent is unknown or the live swarm
                rejects the router.
            KeyError: If the Session does not exist.
        """
        return self._mutate(
            session_id,
            lambda console: console.router(agent, targets),
            lambda swarm: swarm.dynamic_set_router(agent, targets),
            f"Router for '{agent}' updated",
        )

    def _mutate(
        self,
        session_id: str,
        mutate: Callable[[ConsoleState], None],
        apply_live: Callable[[object], str],
        status: str,
    ) -> SwarmGraphResult:
        """Apply one persisted topology mutation and mirror it to a live swarm.

        Args:
            session_id: Stable Session identity owning the graph.
            mutate: Callback that validates and persists the blueprint change.
            apply_live: Callback that mirrors the change to a live swarm.
            status: Model-facing status text for the accepted mutation.

        Returns:
            Mutation status and the graph snapshot after the write.

        Raises:
            ConsoleDomainError: If the live swarm rejects the change.
            KeyError: If the Session does not exist.
        """
        session = self._session(session_id)
        console = self._require_console(session)
        with console.transaction():
            previous = console.blueprint()
            mutate(console)
            try:
                if self._is_live(session):
                    swarm = self._require_live_swarm(session)
                    result = apply_live(swarm)
                    if str(result).startswith("Error:"):
                        raise ConsoleDomainError(str(result))
                else:
                    self.materialize(session_id)
                console.commit()
            except BaseException:
                console.replace(previous)
                raise
            return SwarmGraphResult(status, self.snapshot(session_id))

    def _decorate(
        self,
        graph: dict[str, object],
        blueprint: object,
        live: bool,
        *,
        overlay_workflow: bool = True,
        current_view: SwarmViewSnapshot | None = None,
    ) -> None:
        """Attach roles, mappers, routers, revision and the data source.

        Args:
            graph: Mutable projector output for the current Session.
            blueprint: Durable console blueprint, or ``None`` when unavailable.
            live: Whether the graph was built from the live swarm.
            overlay_workflow: Whether an idle graph should project the current
                persisted workflow instead of an earlier attempt's topology.
            current_view: Optional materialized idle swarm view to union with
                the durable blueprint before replacing historical topology.

        Returns:
            None. ``graph`` is updated in place.
        """
        roles = {"coordinator": "coordinator"}
        mappers: dict[str, str] = {}
        routers: dict[str, list[str]] = {}
        revision = 0
        workers = blueprint.workers if isinstance(blueprint, ConsoleBlueprint) else None
        if isinstance(workers, dict):
            for worker in workers.values():
                name = worker.name
                if name:
                    roles[name] = worker.role
        raw_mappers = blueprint.mappers if isinstance(blueprint, ConsoleBlueprint) else None
        if isinstance(raw_mappers, dict):
            mappers = {str(name): str(mode) for name, mode in raw_mappers.items()}
        raw_routers = blueprint.routers if isinstance(blueprint, ConsoleBlueprint) else None
        if isinstance(raw_routers, dict):
            routers = {str(name): [str(target) for target in targets] for name, targets in raw_routers.items()}
        revision = blueprint.schema_version if isinstance(blueprint, ConsoleBlueprint) else 0
        nodes = graph.get("nodes")
        if isinstance(nodes, list):
            for node in nodes:
                if isinstance(node, dict):
                    # One node schema for every consumer: the durable projector
                    # emits ``parent_id``/``origin`` while legacy payloads and
                    # synthesized nodes used ``parent``/``dynamic``.  Normalize
                    # both directions so the delegation tree stays renderable
                    # no matter which producer built the snapshot.
                    if not node.get("parent_id") and node.get("parent"):
                        node["parent_id"] = node["parent"]
                    node.setdefault("parent", node.get("parent_id"))
                    node.setdefault("dynamic", node.get("origin") == "runtime")
                    node.setdefault("role", roles.get(str(node.get("id")), "worker"))
        # An idle default read must follow workflow saves even when an older
        # completed attempt still exists on disk.  Historical node fields are
        # retained only for agents that remain current; topology and identity
        # metadata always come from the current durable workflow/materialized
        # swarm.  Explicit execution_id/execution_only reads skip this overlay.
        if not live and overlay_workflow and isinstance(workers, dict):
            previous_nodes = [
                node
                for node in (graph.get("nodes") or [])
                if isinstance(node, dict) and node.get("id")
            ]
            previous = {
                str(node.get("id")): node
                for node in previous_nodes
            }
            previous_edges = [
                edge
                for edge in (graph.get("edges") or [])
                if isinstance(edge, dict)
            ]
            runtime_fields = (
                "state", "message", "error", "reason", "updated_at",
                "task_id", "plan_task_id", "reply_to", "dispatched_by",
                "parent_id",
            )
            swarm_nodes: dict[str, dict[str, object]] = {}
            if isinstance(current_view, SwarmViewSnapshot):
                for raw in current_view.nodes:
                    if getattr(raw, "kind", "agent") != "agent":
                        continue
                    name = str(getattr(raw, "id", "") or "")
                    if not name:
                        continue
                    identity = raw.to_json()
                    swarm_nodes[name] = {
                        "id": name,
                        "kind": "agent",
                        "role": "coordinator" if name == "coordinator" else roles.get(name, "worker"),
                        "dynamic": bool(identity.get("dynamic")),
                        "origin": identity.get("origin", "unknown"),
                        "created_by": identity.get("created_by"),
                        "participation": identity.get("participation", "unknown"),
                        "parent": identity.get("parent"),
                        "parent_id": identity.get("reply_to"),
                        "reply_to": identity.get("reply_to"),
                        "dispatched_by": identity.get("dispatched_by"),
                        "task_id": identity.get("task_id"),
                    }
            nodes: list[dict[str, object]] = []
            seen: set[str] = set()
            for name in ["coordinator", *sorted(workers)]:
                if name in swarm_nodes:
                    node = dict(swarm_nodes[name])
                elif name == "coordinator":
                    node = {"id": "coordinator", "kind": "agent", "role": "coordinator"}
                else:
                    worker = workers[name]
                    node = {
                        "id": worker.name,
                        "kind": "agent",
                        "role": worker.role,
                        "dynamic": False,
                        "origin": worker.origin,
                        "created_by": worker.created_by,
                        "participation": worker.participation,
                        "parent": None,
                        "parent_id": None,
                    }
                nodes.append(node)
                seen.add(name)
            for name in sorted(swarm_nodes):
                if name not in seen:
                    nodes.append(dict(swarm_nodes[name]))
                    seen.add(name)
            # Retain runtime-created agents and task participants from the
            # latest attempt even though their identities are not part of the
            # durable workflow blueprint.  Static workers removed from the
            # saved workflow are intentionally omitted.
            for prior in previous_nodes:
                name = str(prior.get("id"))
                if name in seen:
                    continue
                runtime_agent = (
                    prior.get("origin") == "runtime"
                    or bool(prior.get("dynamic"))
                    or prior.get("participation") == "task"
                    or prior.get("task_id") is not None
                    or prior.get("dispatched_by") is not None
                )
                if not runtime_agent:
                    continue
                nodes.append(dict(prior))
                seen.add(name)
            for node in nodes:
                prior = previous.get(str(node["id"]))
                if not isinstance(prior, dict):
                    continue
                for field in runtime_fields:
                    if node.get(field) is None and prior.get(field) is not None:
                        node[field] = prior[field]
                if node.get("parent_id") is not None:
                    node["parent"] = node["parent_id"]
            graph["nodes"] = nodes
            connections = blueprint.connections
            edges = [
                {"source": edge.source, "target": edge.target, "kind": "dependency"}
                for edge in (connections if isinstance(connections, list) else [])
            ]
            if isinstance(current_view, SwarmViewSnapshot) and not edges:
                edges = [
                    {"source": edge.source, "target": edge.target, "kind": edge.kind}
                    for edge in current_view.edges
                ]
            # Dependency edges follow the saved workflow; runtime delegation
            # and report facts stay visible for the retained attempt nodes.
            known_edges = {
                (str(edge.get("source")), str(edge.get("target")), str(edge.get("kind", "dependency")))
                for edge in edges
            }
            for edge in previous_edges:
                kind = str(edge.get("kind", "dependency"))
                if kind == "dependency":
                    continue
                source, target = str(edge.get("source")), str(edge.get("target"))
                if source not in seen or target not in seen or (source, target, kind) in known_edges:
                    continue
                edges.append({"source": source, "target": target, "kind": kind})
                known_edges.add((source, target, kind))
            graph["edges"] = edges
        graph["source"] = "live" if live else "durable"
        graph["mappers"] = mappers
        graph["routers"] = routers
        graph["revision"] = revision

    def _session(self, session_id: str) -> "Session":
        """Resolve one Session without hiding an unknown identity.

        Args:
            session_id: Stable Session identity to resolve.

        Returns:
            The process-local Session aggregate.

        Raises:
            KeyError: If the Session does not exist.
        """
        return self._core.sessions.get(session_id)

    @staticmethod
    def _is_live(session: "Session") -> bool:
        """Return whether the Session has an active execution attempt.

        Args:
            session: Session aggregate to inspect.

        Returns:
            ``True`` while an attempt is running, stopping, or force-stopping.
        """
        executor = session.execution
        return executor is not None and executor.snapshot().state in _ACTIVE_STATES

    @staticmethod
    def _require_console(session: "Session") -> ConsoleState:
        """Require the durable console state used by every topology mutation.

        Args:
            session: Session aggregate to inspect.

        Returns:
            The Session's durable console state.

        Raises:
            ConsoleDomainError: If the Session has no console state.
        """
        if session.console is None:
            raise ConsoleDomainError("Session console state is unavailable")
        return session.console

    @staticmethod
    def _require_live_swarm(session: "Session") -> object:
        """Require a materialized live swarm for an active mutation.

        Args:
            session: Session aggregate to inspect.

        Returns:
            The Session's live ``AgentSwarm``.

        Raises:
            ConsoleDomainError: If the Session has no materialized swarm.
        """
        if session.swarm is None:
            raise ConsoleDomainError("Session swarm is not materialized")
        return session.swarm
