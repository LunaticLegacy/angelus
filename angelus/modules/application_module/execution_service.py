"""The one host-neutral entry point for session execution lifecycle actions."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from ..execution_module import ExecutionAttempt, ExecutionSnapshot, ExecutionState
from ..attachment_module.store import MAX_IMAGES_PER_RUN, MAX_IMAGES_TOTAL_BYTES
from ..run_graph_module import RunGraphProjector, compact_checkpoint_snapshot
from llmfetcher.swarm_module import AgentFailure
from llmfetcher.agent import AgentRunStopped
from llmfetcher.multimodal import UserMessage
from .agent_control import AgentControlReceipt, SessionRunControl

if TYPE_CHECKING:
    from ...core import AngelusCore


class UnknownSession(LookupError):
    """Raised when a lifecycle request does not name a registered session."""


@dataclass
class _JournalBinding:
    """Attempt-scoped target used by a swarm hook before worker scheduling.

    Attributes:
        attempt: Durable attempt receiving normalized swarm events.
    """

    attempt: ExecutionAttempt[object] | None = None


_GRAPH_CHECKPOINT_EVENTS = frozenset({
    "graph:identities",
    "dynamic:add_agent",
    "dynamic:remove_agent",
    "dynamic:connect",
    "dynamic:disconnect",
    "dynamic:set_mapper",
    "dynamic:set_router",
    "task:dispatched",
    "task:redispatched",
    "task:reported",
    "task:finalized",
    "task:report_missing",
    "agent:submitted",
    "agent:start",
    "agent:complete",
    "agent:completed",
    "agent:failed",
    "agent:error",
    "agent:stopped",
    "agent:termination",
    "agent:completion_requested",
})


# Upper bound on the per-attempt set of sequences already claimed for a
# checkpoint write; older claims are trimmed because the cadence itself rejects
# any sequence it has already committed.
_MAX_CLAIMED_CHECKPOINTS = 512


class _GraphCheckpointCadence:
    """Decide when a RunGraph snapshot is worth committing.

    The first context checkpoint is always a recoverable snapshot.  Later
    graph snapshots follow structural/lifecycle facts, with event-count and
    wall-clock fallbacks that bound replay after activity-only rounds.
    """

    def __init__(self, *, event_threshold: int = 200, seconds_threshold: float = 60.0) -> None:
        self.event_threshold = event_threshold
        self.seconds_threshold = seconds_threshold
        self.context_safe = False
        self.last_seq = 0
        self.last_at: float | None = None

    def should_commit(self, event_type: str, sequence: int, now: float) -> bool:
        """Return whether this persisted event warrants a new snapshot."""
        if not self.context_safe:
            return event_type == "agent:context_checkpoint"
        if sequence <= self.last_seq:
            return False
        if event_type in _GRAPH_CHECKPOINT_EVENTS:
            return True
        if sequence - self.last_seq >= self.event_threshold:
            return True
        return self.last_at is not None and now - self.last_at >= self.seconds_threshold

    def committed(self, sequence: int, now: float, *, context_safe: bool = False) -> None:
        """Record a successful snapshot commit."""
        self.context_safe = self.context_safe or context_safe
        self.last_seq = max(self.last_seq, sequence)
        self.last_at = now


def _identity_facts(session: object) -> list[dict[str, object]]:
    """Copy explicit Agent identity facts before the scheduler starts."""
    view = getattr(getattr(session, "swarm", None), "view_snapshot", None)
    if not callable(view):
        return []
    try:
        snapshot = view()
    except Exception:
        return []
    raw_nodes = snapshot.get("nodes") if isinstance(snapshot, dict) else getattr(snapshot, "nodes", None)
    if not isinstance(raw_nodes, (list, tuple)):
        return []
    facts: list[dict[str, object]] = []
    for raw in raw_nodes:
        if isinstance(raw, dict):
            node_id = raw.get("id")
            kind = raw.get("kind", "agent")
            origin = raw.get("origin", "unknown")
            created_by = raw.get("created_by")
            participation = raw.get("participation", "unknown")
            task_id = raw.get("task_id")
            reply_to = raw.get("reply_to", raw.get("parent"))
            dispatched_by = raw.get("dispatched_by")
        else:
            node_id = getattr(raw, "id", None)
            kind = getattr(raw, "kind", "agent")
            origin = getattr(raw, "origin", "unknown")
            created_by = getattr(raw, "created_by", None)
            participation = getattr(raw, "participation", "unknown")
            task_id = getattr(raw, "task_id", None)
            reply_to = getattr(raw, "parent", None)
            dispatched_by = getattr(raw, "dispatched_by", None)
        if not isinstance(node_id, str) or not node_id:
            continue
        facts.append({
            "id": node_id,
            "kind": str(kind or "agent"),
            "origin": str(origin or "unknown"),
            "created_by": created_by if isinstance(created_by, str) else None,
            "participation": str(participation or "unknown"),
            "task_id": task_id if isinstance(task_id, str) and task_id else None,
            "reply_to": reply_to if isinstance(reply_to, str) and reply_to else None,
            "dispatched_by": dispatched_by if isinstance(dispatched_by, str) and dispatched_by else None,
        })
    return facts


def _remove_journal_hook(swarm: object, hook: object) -> None:
    """Best-effort remove an attempt-local hook across supported swarm builds.

    Args:
        swarm: Session-owned swarm that received the hook.
        hook: Exact callback object registered for the current Attempt.

    Returns:
        None. Cleanup failures are intentionally ignored so they cannot turn a
        successful model result into an execution failure.
    """
    remover = getattr(swarm, "remove_hook", None)
    if callable(remover):
        try:
            remover(hook)
        except (AttributeError, RuntimeError, ValueError):
            pass
        return
    graph = getattr(swarm, "_graph", None)
    hooks = getattr(graph, "hooks", None)
    if not isinstance(hooks, list):
        return
    lock = getattr(graph, "_hooks_lock", None)
    try:
        if lock is None:
            hooks.remove(hook)
        else:
            with lock:
                hooks.remove(hook)
    except (ValueError, RuntimeError):
        pass


class ExecutionService:
    """Perform Session execution lifecycle use cases without transport code.

    It never owns an executor: every lookup traverses ``Session.execution``.
    Every execution starts the Session-owned ``AgentSwarm``; the coordinator
    remains the root result used to determine the request outcome.
    """

    def __init__(self, core: "AngelusCore") -> None:
        """Use the process's single ``AngelusCore`` as lifecycle authority.

        Args:
            core: Composition root that owns Session aggregates and services.
        """
        # Service dependency; it grants access to Session-owned execution.
        self._core = core

    def start(self, session_id: str, message: str, *, recovery: dict[str, object] | None = None,
              images: list[dict[str, Any]] | None = None, target_agent: str | None = None,
              connector_id: str | None = None) -> ExecutionSnapshot:
        """Start the configured Session AgentSwarm under a fresh attempt.

        Args:
            session_id: Existing Session whose execution boundary is used.
            message: Initial user instruction submitted through the root
                coordinator to the configured swarm.

        Returns:
            Snapshot immediately after the worker is scheduled.

        Raises:
            UnknownSession: If the Session is not registered.
            RuntimeError: If it lacks an Agent/boundary or another attempt runs.
        """
        try:
            session = self._core.sessions.get(session_id)
        except KeyError as exc:
            raise UnknownSession(session_id) from exc
        image_refs = self._validate_images(session, images or [])
        if not message.strip() and not image_refs:
            raise ValueError("A message or image is required")
        executor = session.execution
        if executor is None:
            raise RuntimeError("Session has no execution boundary")
        self._core.session_service.touch_activity(session_id)
        # Hooks are attached inside the attempt operation, before the swarm
        # scheduler starts, so even a very fast root Agent cannot outrun the
        # durable trace subscription.
        binding = _JournalBinding()
        cadence = _GraphCheckpointCadence()
        checkpoint_lock = threading.Lock()
        # Claim bookkeeping for one checkpoint at a time.  This lock is only
        # ever held for a few field updates and never across I/O, so it is safe
        # to wait on while the gate above stays non-blocking.
        checkpoint_state_lock = threading.Lock()
        # Sequences already claimed for a durable commit; the same generation
        # is never written twice, and a second emitter cannot write while one
        # claim is still in flight.
        claimed_checkpoints: set[int] = set()
        checkpoint_in_flight = False

        def _journal_hook(event: Any) -> None:
            """Journal one swarm event and commit a safe graph generation.

            Args:
                event: LLMFetcher lifecycle event emitted by the Session swarm.

            Returns:
                None. Context-checkpoint events additionally commit a graph
                view and Agent-owned context references through the attempt.
            """
            nonlocal checkpoint_in_flight
            attempt = binding.attempt
            if attempt is None:
                return
            if event.event_type=='agent:start':
                agent=session.swarm.get_agent(event.agent_name)
                linear=getattr(getattr(agent,'context_handler',None),'linear',None)
                if linear is not None and hasattr(linear,'execution_id'):linear.execution_id=attempt.execution_id
            data = event.data if isinstance(event.data, dict) else {"event_data": event.data}
            data = dict(data)  # Envelope identity/message are stored once by TraceStore.
            usage = data.get("usage") or data.get("round_usage") or {}
            if event.event_type == "agent:stream_delta":
                attempt.publish_ephemeral(
                    event.event_type, data, agent=event.agent_name,
                    message=event.message,
                    usage=usage if isinstance(usage, dict) else {},
                )
                return
            if event.event_type in {"task:dispatched", "task:redispatched", "task:reported", "task:finalized", "task:report_missing", "agent:context_checkpoint"}:
                from .task_history_service import persist_task_history
                persist_task_history(session)
            if event.event_type in {'agent:model_response', 'agent:model_failed', 'agent:internal_response', 'agent:internal_failed', 'agent:retry'}:
                attempt.flush_trace()
            journaled = attempt.journal.append(
                event.event_type or "swarm_event", data, agent=event.agent_name,
                message=event.message, usage=usage if isinstance(usage, dict) else {},
                duration_ms=data.get("duration_ms") or data.get("model_duration_ms"),
            )
            # TaskBus assignment IDs are the durable correlation between a
            # dispatched worker and a plan leaf. Reports and worker failures
            # therefore advance the same nested plan rather than a shadow UI
            # state; stale revival assignments are ignored by ConsoleState.
            if session.console is not None and event.event_type in {"task:reported", "task:report_missing", "agent:failed"}:
                assignment_id = str(data.get("task_id", ""))
                if not assignment_id and event.event_type == "agent:failed":
                    try: assignment_id = session.swarm.task_id_for_agent(event.agent_name)
                    except (KeyError, ValueError): assignment_id = ""
                if assignment_id:
                    report_status = str(data.get("status", ""))
                    plan_status = "completed" if event.event_type == "task:reported" and report_status == "completed" else "blocked"
                    session.console.update_assignment_status(assignment_id, plan_status)
            event_type = str(event.event_type or "")
            # Only read the durable cursor when the append returned no sequence;
            # the default argument would open the Trace store on every event.
            sequence = int(journaled["seq"]) if isinstance(journaled, dict) and "seq" in journaled else attempt.journal.cursor
            # Facts above are already durable. A checkpoint is a replay
            # optimization, so a concurrent emitter must not wait for it:
            # dispatch can hold Console while a snapshot is reading Console.
            # Waiting here would invert those locks and freeze the Session.
            now = time.monotonic()
            # The cadence predicate reads attempt-local counters only, so the
            # usual "nothing to commit" event is decided without the gate.
            if not cadence.should_commit(event_type, sequence, now):
                return
            # The gate now only claims this generation.  One emitter decides at
            # a time and only the claimer persists it; projection, the Console
            # blueprint read and the checkpoint write all happen below, after
            # the gate is released.
            if not checkpoint_lock.acquire(blocking=False):
                return
            try:
                with checkpoint_state_lock:
                    # A concurrent emitter may have committed, or be writing,
                    # while this one was deciding: re-read the cheap predicate
                    # and honour the single in-flight claim.
                    if checkpoint_in_flight or sequence in claimed_checkpoints:
                        return
                    if not cadence.should_commit(event_type, sequence, now):
                        return
                    first_context = not cadence.context_safe and event_type == "agent:context_checkpoint"
                    # Advance the cadence exactly as a completed commit would,
                    # so competing emitters take the same decision they took
                    # when the write happened under the gate.
                    previous_cadence = (cadence.context_safe, cadence.last_seq, cadence.last_at)
                    claimed_checkpoints.add(sequence)
                    checkpoint_in_flight = True
                    cadence.committed(sequence, now, context_safe=first_context)
            finally:
                checkpoint_lock.release()
            committed = False
            cursor_after: int | None = None
            finished_at: float | None = None
            try:
                if first_context:
                    reason = f"{event.agent_name}:round:{data.get('round')}"
                elif event_type in _GRAPH_CHECKPOINT_EVENTS:
                    reason = f"{event.agent_name}:{event_type}"
                else:
                    reason = f"{event.agent_name}:fallback"
                live_graph = self._core.swarm_graph.live_view(session_id)
                if live_graph is not None:
                    run_graph = RunGraphProjector().project(
                        session_id,
                        attempt.root.parent.parent,
                        execution_id=attempt.execution_id,
                        live_snapshot=live_graph,
                        live_status=asdict(attempt.snapshot()),
                    )
                    recovery_descriptor = {
                        "schema_version": 1,
                        "strategy": "new_attempt",
                        "safe_boundary": "agent_context_checkpoint",
                        "unfinished_node_policy": "mark_interrupted_or_cancelled",
                        "workflow_revision": session.console.blueprint().schema_version if session.console is not None else 0,
                    }
                    attempt.commit_checkpoint(
                        uuid4().hex,
                        reason=reason,
                        run_graph=compact_checkpoint_snapshot(run_graph),
                        recovery=recovery_descriptor,
                    )
                    committed = True
                    # The journal cursor may have advanced while the write ran;
                    # read it here because it is a store read, not bookkeeping.
                    cursor_after = int(attempt.journal.cursor)
                    finished_at = time.monotonic()
            finally:
                with checkpoint_state_lock:
                    if committed:
                        if cursor_after is not None:
                            cadence.last_seq = max(cadence.last_seq, cursor_after)
                        if finished_at is not None:
                            cadence.last_at = finished_at
                        if len(claimed_checkpoints) > _MAX_CLAIMED_CHECKPOINTS:
                            newest = sorted(claimed_checkpoints)[-(_MAX_CLAIMED_CHECKPOINTS // 2):]
                            claimed_checkpoints.intersection_update(newest)
                    else:
                        # Nothing reached the disk: release the claim and
                        # restore the cadence an uncommitted event leaves, so a
                        # later event can still take this generation.
                        cadence.context_safe, cadence.last_seq, cadence.last_at = previous_cadence
                        claimed_checkpoints.discard(sequence)
                    checkpoint_in_flight = False
        def journal_hook(event):
            from llmfetcher.events import TracePersistenceError
            try:
                return _journal_hook(event)
            except Exception as exc:
                raise TracePersistenceError('cannot persist execution trace') from exc

        def install_hook(attempt: Any) -> None:
            binding.attempt = attempt
            if recovery is not None:
                attempt.journal.append("execution_recovery_started", recovery)
        def run_swarm(controller: object) -> object:
            """Run the current swarm and convert root-agent failures to attempts.

            Args:
                controller: Attempt cancellation controller forwarded to Agents.

            Returns:
                The swarm output map when the root coordinator succeeded.

            Raises:
                RuntimeError: If the coordinator returned an ``AgentFailure``.
            """
            attempt = executor.attempt
            if attempt is None:
                raise RuntimeError("Execution attempt was not allocated")
            attempt.transition(ExecutionState.PREPARING)
            mcp_snapshot = self._core.mcp_service.snapshot(session_id, "coordinator")
            attempt.journal.append("mcp_snapshot_selected", {
                "revision": mcp_snapshot.revision,
                "servers": [asdict(server) for server in mcp_snapshot.servers],
            }, sync=False)
            attempt.transition(ExecutionState.MATERIALIZING_TOOLS)
            if connector_id:
                self._core.session_service.ensure_coordinator(session_id, connector_id=connector_id)
            else:
                self._core.session_service.ensure_coordinator(session_id)
            if not session.agents:
                raise RuntimeError("Session coordinator could not be constructed")
            # A cached coordinator may skip MCP tool materialization; replay
            # its cached degradation warnings so this attempt still records
            # why an MCP server is absent without failing the run.
            self._core.mcp_service.report_warnings(
                session, "coordinator", session.coordinator_name
            )
            attempt.transition(ExecutionState.CONNECTING_MCP)
            # MCP bridges are created by tool materialization above; this state
            # is emitted separately so slow discovery is visible to clients.
            attempt.transition(ExecutionState.MATERIALIZING_SWARM)
            if target_agent is not None:
                selected = str(target_agent).strip()
                if not selected or selected == "all" or session.swarm.get_agent(selected) is None:
                    raise ValueError("Unknown Session Agent target")
            target = str(target_agent).strip() if target_agent is not None else None
            if hasattr(session.swarm, "set_execution_id"):
                session.swarm.set_execution_id(attempt.execution_id)
            session.swarm.add_hook(journal_hook)
            binding.attempt = attempt
            attempt.transition(ExecutionState.LOADING_CONTEXT)
            run_control = SessionRunControl(controller, approval_handler=attempt.request_mcp_approval, connector_id=connector_id)
            # Register the persisted topology before scheduling begins.  A
            # worker can otherwise remain queued long enough for the browser
            # to select it, while its per-Agent control view does not exist
            # yet.  Pre-registration lets a stop or steering instruction
            # target every Agent that was present when this attempt began.
            nodes = self._core.swarm_graph.control_nodes(session_id)
            if isinstance(nodes, list):
                for node in nodes:
                    if not isinstance(node, dict):
                        continue
                    agent_name = node.get("id")
                    if node.get("kind") == "agent" and isinstance(agent_name, str):
                        run_control.for_agent(agent_name)
            session.run_control = run_control
            invoker = getattr(session.swarm, "invoke_agent", None)
            if callable(invoker):
                run_control.bind_invoker(invoker)
            try:
                user_input = UserMessage(text=message, images=image_refs) if image_refs else message
                run_kwargs: dict[str, object] = {"control": run_control}
                if target is not None:
                    run_kwargs["target_agent"] = target
                else:
                    # A browser-originated turn enters the graph at the
                    # coordinator only; unconnected workers must not become
                    # implicit roots and receive the same user message.
                    run_kwargs["entry_agent"] = session.coordinator_name
                attempt.transition(ExecutionState.RUNNING)
                identities = _identity_facts(session)
                if identities:
                    attempt.journal.append(
                        "graph:identities",
                        {"nodes": identities},
                        message="Recorded Agent identity facts",
                    )
                output = session.swarm.run(user_input, **run_kwargs)
                root_name = target or session.coordinator_name
                root = output.get(root_name) if isinstance(output, dict) else None
                if isinstance(root, AgentFailure):
                    # A local stop does not set the Session controller. Keep
                    # its cancellation type so the attempt records STOPPED
                    # without cancelling unrelated Agents in the graph.
                    if isinstance(root.exception, AgentRunStopped):
                        raise root.exception
                    raise RuntimeError(f"{root.agent_name} failed: {root.error}")
                return output
            finally:
                from .task_history_service import persist_task_history
                persist_task_history(session)
                run_control.unbind_invoker()
                _remove_journal_hook(session.swarm, journal_hook)
                session.run_control = None

        attempt = executor.start(run_swarm, before_start=install_hook,
                                 start_data={"message": message, "images": image_refs,
                                             "target_agent": target_agent})
        return attempt.snapshot()

    @staticmethod
    def _validate_images(session: Any, images: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Resolve ownership and metadata before an execution can start."""
        if not isinstance(images, list) or len(images) > MAX_IMAGES_PER_RUN:
            raise ValueError(f"At most {MAX_IMAGES_PER_RUN} images may be sent in one turn")
        if not images:
            return []
        if session.attachments is None:
            raise ValueError("Session image storage is unavailable")
        refs = []
        total_bytes = 0
        for ref in images:
            if not isinstance(ref, dict) or set(ref) - {"attachment_id", "media_type", "detail"}:
                raise ValueError("Invalid image reference")
            attachment_id = ref.get("attachment_id", "")
            if not isinstance(attachment_id, str) or not attachment_id:
                raise ValueError("Invalid image reference")
            try:
                metadata = session.attachments.get(attachment_id)
            except (KeyError, FileNotFoundError) as exc:
                raise ValueError("Image is not available in this Session") from exc
            if ref.get("media_type") != metadata["media_type"]:
                raise ValueError("Image media type does not match stored bytes")
            detail = ref.get("detail", "auto")
            if detail not in {"auto", "low", "high"}:
                raise ValueError("Invalid image detail")
            total_bytes += metadata["size_bytes"]
            refs.append({"attachment_id": metadata["attachment_id"],
                         "media_type": metadata["media_type"], "detail": detail})
        if total_bytes > MAX_IMAGES_TOTAL_BYTES:
            raise ValueError(f"Images exceed the {MAX_IMAGES_TOTAL_BYTES // (1024 * 1024)} MiB per-turn upload budget")
        return refs

    def recover(self, session_id: str, execution_id: str | None = None) -> ExecutionSnapshot:
        """Start a safe, guided continuation from a verified RunGraph checkpoint.

        Recovery never restores a Python thread, a live provider request, or a
        running TaskBus item. It creates a new attempt whose coordinator is
        told to continue only unresolved work using its durable Agent context.
        """
        self._require_session(session_id)
        session = self._core.sessions.get(session_id)
        executor = session.execution
        if executor is None:
            raise RuntimeError("Session has no execution boundary")
        current = executor.snapshot()
        if current.state in {ExecutionState.RUNNING, ExecutionState.STOPPING, ExecutionState.FORCE_STOPPING}:
            raise RuntimeError("A live execution must stop before recovery")
        source = RunGraphProjector().recovery_checkpoint(executor.root, execution_id)
        checkpoint = source["checkpoint"]
        checkpoint_data = checkpoint if isinstance(checkpoint, dict) else {}
        generation = str(checkpoint_data.get("generation", ""))
        recovery = {
            "source_execution_id": source["source_execution_id"],
            "source_attempt": source["source_attempt"],
            "source_state": source["source_state"],
            "checkpoint_generation": generation,
            "strategy": "guided_new_attempt",
        }
        prompt = (
            "Continue the prior execution from its durable checkpoint. Do not blindly repeat "
            "work already completed; inspect your persisted context and complete only unresolved work. "
            f"Prior execution: {source['source_execution_id']}.\n\n"
            f"Original user request:\n{source['initial_message']}"
        )
        return self.start(session_id, prompt, recovery=recovery, images=source.get("initial_images", []))

    def status(self, session_id: str) -> ExecutionSnapshot:
        """Return current in-process execution state, or synthetic idle state.

        A synthetic idle snapshot is returned for a valid Session whose
        execution boundary has not been configured; unknown Sessions still
        raise ``UnknownSession``.
        """
        self._require_session(session_id)
        session = self._core.sessions.get(session_id)
        if session.execution is None:
            return ExecutionSnapshot(session_id, None, 0, ExecutionState.IDLE, None, None, None)
        return session.execution.snapshot()

    def stop(self, session_id: str, *, force: bool, reason: str) -> ExecutionSnapshot:
        """Request graceful or forced cancellation through the same controller.

        ``force`` changes cancellation strategy only.  Both paths converge on
        the same stopped outcome and journal/checkpoint lifecycle.
        """
        self._require_session(session_id)
        session = self._core.sessions.get(session_id)
        executor = session.execution
        if executor is None:
            return self.status(session_id)
        snapshot = executor.request_stop(force=force, reason=reason)
        if force:
            # A forced stop tears down the live provider clients held by the
            # cached coordinator/worker Agents.  Flag the runtime Agents dirty
            # so the next run rebuilds them rather than reusing closed clients
            # (which surfaces as a spurious `Connection error`).
            session.runtime_agents_dirty = True
        return snapshot

    def control(
        self,
        session_id: str,
        agent_id: str,
        action: str,
        message: str,
        reason: str,
        images: list[dict[str, Any]] | None = None,
    ) -> AgentControlReceipt:
        """Route one typed browser command to all or one active Agent.

        Args:
            session_id: Session owning the current execution attempt.
            agent_id: ``all`` or one live graph Agent identity.
            action: ``steer``, ``invoke``, ``stop``, or ``force_stop``.
            message: Instruction for ``steer``/``invoke``; may be empty when
                images are supplied. Ignored by stop actions.
            reason: Journal-safe explanation for a stop request.
            images: Validated Session image references for ``steer``/``invoke``.
                Stop actions reject images because they carry no user input.

        Returns:
            Receipt recording the resolved target Agent identities.

        Raises:
            UnknownSession: If the Session does not exist.
            RuntimeError: If no active Session execution can accept control.
            KeyError: If the requested targeted Agent is not active.
            ValueError: If the action, input, or image references are invalid.
        """
        self._require_session(session_id)
        session = self._core.sessions.get(session_id)
        if images and action not in {"steer", "invoke"}:
            raise ValueError("Images are only supported for steer or invoke")
        image_refs = self._validate_images(session, images) if images else []
        executor = session.execution
        snapshot = executor.snapshot() if executor is not None else None
        control = session.run_control
        if snapshot is None or snapshot.state not in {ExecutionState.RUNNING, ExecutionState.STOPPING, ExecutionState.FORCE_STOPPING} or control is None:
            raise RuntimeError("Session has no active Agent control boundary")
        if action == "invoke":
            if snapshot.state != ExecutionState.RUNNING:
                raise RuntimeError("Session is stopping; cannot invoke another Agent")
            targets = control.invoke(agent_id, message, image_refs)
            steer_id = None
            queued = True
        elif action == "steer":
            steering = control.steer(agent_id, message, image_refs)
            targets = steering.target_agents
            steer_id = steering.steer_id
            queued = True
        elif action == "stop":
            targets = control.stop(agent_id, False, reason)
            queued = True
        elif action == "force_stop":
            targets = control.stop(agent_id, True, reason)
            # Forced Agent control closes the same live provider clients; mark
            # the runtime Agents dirty so the next run rebuilds them.
            session.runtime_agents_dirty = True
            queued = False
        else:
            raise ValueError("action must be steer, invoke, stop, or force_stop")
        control_data: dict[str, Any] = {
            "agent_id": agent_id, "action": action, "target_agents": list(targets), "reason": reason,
        }
        if action == "steer":
            control_data["steer_id"] = steer_id
        if image_refs:
            control_data["images"] = image_refs
        session.execution.attempt.journal.append(
            "agent:control",
            control_data,
            agent=agent_id,
            message=message if action in {"steer", "invoke"} else (message or reason),
        )
        return AgentControlReceipt(session_id, snapshot.execution_id or "", agent_id, action, targets, queued,
                                   steer_id if action == "steer" else None)

    def resolve_mcp_approval(self, session_id: str, approval_id: str, response: dict[str, Any]) -> dict[str, Any]:
        """Resolve one pending MCP approval and append a redacted audit event."""
        self._require_session(session_id)
        session = self._core.sessions.get(session_id)
        attempt = session.execution.attempt if session.execution is not None else None
        if attempt is None:
            raise LookupError("Session has no execution attempt")
        summary = attempt.resolve_mcp_approval(approval_id, response)
        audit = {
            "server": summary.get("server", ""),
            "agent": summary.get("agent", ""),
            "capability": summary.get("capability", ""),
            "decision": summary.get("decision", ""),
            "fields": summary.get("fields", []),
        }
        attempt.journal.append("mcp_approval_resolved", audit, agent=str(audit["agent"]), message=str(audit["decision"]))
        attempt.publish_ephemeral("mcp_approval_resolved", {"id": approval_id, **audit}, agent=str(audit["agent"]), persist=False)
        return {**summary, "session_id": session_id, "approval_id": approval_id}

    def events(self, session_id: str) -> Iterator[dict[str, Any]]:
        """Yield durable events from the most recent in-process attempt.

        Raises:
            UnknownSession: If ``session_id`` is not registered.
            LookupError: If no attempt has been started in this process.
        """
        self._require_session(session_id)
        executor = self._core.sessions.get(session_id).execution
        attempt = executor.attempt if executor is not None else None
        if attempt is None:
            raise LookupError("Session has no execution attempt")
        yield from attempt.journal.events()

    def _require_session(self, session_id: str) -> None:
        """Raise ``UnknownSession`` before an operation reaches Session state."""
        if not self._core.sessions.exists(session_id):
            raise UnknownSession(session_id)
