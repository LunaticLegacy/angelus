"""Agent-scoped controls layered over one Session execution controller."""
from __future__ import annotations

import threading
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from llmfetcher.execution import ExecutionController, StopMode, StopRequest
from llmfetcher.multimodal import UserMessage, validate_images


class SteeringInstruction(str):
    """A model-visible steering string with a durable delivery identity."""

    def __new__(
        cls,
        message: str,
        steer_id: str,
        images: list[dict[str, Any]] | None = None,
    ) -> "SteeringInstruction":
        value = super().__new__(cls, message)
        value.steer_id = steer_id
        value.images = validate_images(list(images or []))
        return value


@dataclass(frozen=True)
class SteeringSubmission:
    """One queued steering command and its fixed recipient snapshot."""

    steer_id: str
    target_agents: tuple[str, ...]


class _CombinedForceEvent:
    """Expose the force state of a global and local controller as one event."""

    def __init__(self, global_control: ExecutionController, view: "AgentControlView") -> None:
        """Retain the global source and the invocation view owning local state.

        Args:
            global_control: Session-wide attempt controller.
            view: Agent control view whose current invocation is observed.
        """
        self._global_control = global_control
        self._view = view

    def is_set(self) -> bool:
        """Return whether either force-stop source is active.

        Returns:
            ``True`` when this Agent's provider I/O must be cancelled.
        """
        return (
            self._global_control.force_stopped.is_set()
            or self._view._effective_local().force_stopped.is_set()
        )

    def wait(self, timeout: float | None = None) -> bool:
        """Wait briefly for either force-stop source.

        Args:
            timeout: Maximum wait duration in seconds.

        Returns:
            Whether either source became active before the deadline.
        """
        if self.is_set():
            return True
        awakened = threading.Event()
        timer = threading.Timer(max(0.0, timeout or 0.0), awakened.set)
        timer.daemon = True
        timer.start()
        try:
            while not awakened.wait(0.025):
                if self.is_set():
                    return True
            return self.is_set()
        finally:
            timer.cancel()


class AgentControlView:
    """Duck-typed llmfetcher control view for one concrete Agent."""

    def __init__(self, owner: "SessionRunControl", agent_id: str) -> None:
        """Bind a view to one Agent identity.

        Args:
            owner: Session-level control registry.
            agent_id: Agent receiving this local view.
        """
        self._owner = owner
        self._agent_id = agent_id
        self._lock = threading.RLock()
        # Local stop/steer state belongs to one invocation.  A fresh explicit
        # invoke/revive replaces it after the previous invocation exits; a
        # controller queued while the old invocation still runs is kept
        # separately so a stop received after queueing reaches that invocation.
        self._local = ExecutionController()
        self._queued_locals: deque[ExecutionController] = deque()
        self._active = False
        self.force_stopped = _CombinedForceEvent(owner.global_control, self)

    def _effective_local(self) -> ExecutionController:
        """Return the local controller owning the next or active invocation."""
        with self._lock:
            if not self._active and self._queued_locals:
                return self._queued_locals[0]
            return self._local

    def reset_for_new_invocation(self) -> None:
        """Register fresh local state when a new invocation is accepted.

        The caller invokes this atomically with queue admission so a stop
        arriving after the new invocation is queued applies to the new local
        controller and is never cleared by its start.
        """
        fresh = ExecutionController()
        with self._lock:
            if self._active or self._queued_locals:
                self._queued_locals.append(fresh)
            else:
                self._local = fresh

    def begin_invocation(self) -> None:
        """Activate the local controller selected for the next submitted run."""
        with self._lock:
            if self._queued_locals:
                self._local = self._queued_locals.popleft()
            self._active = True

    def end_invocation(self) -> None:
        """Mark the current invocation as exited without discarding queued state."""
        with self._lock:
            self._active = False

    def abandon_queued_invocation(self) -> None:
        """Drop the local controller of a queued invocation skipped by stop."""
        with self._lock:
            if self._queued_locals:
                self._queued_locals.popleft()

    def should_stop(self) -> bool:
        """Return whether global or local cooperative stop is requested.

        Returns:
            ``True`` when the Agent must stop at its next safe boundary.
        """
        return self.stop_request is not None

    @property
    def stop_request(self) -> StopRequest | None:
        """Return the effective global-or-local stop request for this Agent.

        A force request always wins over a graceful request so downstream
        LLMFetcher code can reliably decide whether to cancel active provider
        I/O.  This mirrors :class:`ExecutionController`'s control contract.

        Returns:
            The effective request, or ``None`` while this Agent may continue.
        """
        local_request = self._effective_local().stop_request
        global_request = self._owner.global_control.stop_request
        if global_request is not None and global_request.mode is StopMode.FORCE:
            return global_request
        if local_request is not None and local_request.mode is StopMode.FORCE:
            return local_request
        return global_request or local_request

    def drain_steers(self) -> list[str]:
        """Return pending steering messages in FIFO order.

        Returns:
            Pending user instructions for this Agent only. Each item may carry
            durable image references in its ``images`` attribute.
        """
        return self._effective_local().drain_steers()

    def steer(
        self,
        message: str,
        steer_id: str,
        images: list[dict[str, Any]] | None = None,
    ) -> None:
        """Queue one Agent-specific steering message.

        Args:
            message: Instruction text applied at a safe boundary; may be empty
                when image references are present.
            steer_id: Durable delivery identity shared by broadcast recipients.
            images: Validated Session image references to apply with the text.
        """
        self._effective_local().steer(SteeringInstruction(message, steer_id, images))

    def request_stop(self, force: bool, reason: str) -> None:
        """Request a local cooperative or forceful stop.

        Args:
            force: Whether active provider and tool resources must be cancelled.
            reason: Journal-safe explanation for the interruption.
        """
        with self._lock:
            targets = (self._local, *self._queued_locals)
        mode = StopMode.FORCE if force else StopMode.GRACEFUL
        # A stop applies to the active invocation and to a newly queued
        # invocation so the queued call cannot start with cleared state.
        for target in targets:
            target.request_stop(mode, reason=reason)

    def register_force_canceller(self, cancel: Callable[[StopRequest], None]) -> Callable[[], None]:
        """Register a resource canceller with both global and local scope.

        Args:
            cancel: Provider or tool resource closer.

        Returns:
            Idempotent callback removing both registrations.
        """
        with self._lock:
            local = self._effective_local()
        unregister_local = local.register_force_canceller(cancel)
        unregister_global = self._owner.global_control.register_force_canceller(cancel)

        def unregister() -> None:
            """Detach both force-cancellation registrations."""
            unregister_local()
            unregister_global()
        return unregister


class SessionRunControl:
    """Route Session-wide and Agent-local controls to active swarm Agents."""

    def __init__(
     self,
     global_control: ExecutionController,
     *,
     approval_handler: Callable[..., dict[str, object]] | None = None,
     connector_id: str | None = None,
    ) -> None:
        """Create an empty Agent-control registry.

        Args:
            global_control: Existing attempt controller owning Session-wide stop.
        """
        self.global_control = global_control
        self._lock = threading.RLock()
        self._agents: dict[str, AgentControlView] = {}
        self.approval_handler = approval_handler
        self.connector_id = connector_id
        # Live scheduler callback registered for the current execution attempt.
        self._invoker: Callable[[str, Any], bool] | None = None
        # Incremented when an accepted invocation resets an Agent's local
        # control state; lets invoke avoid clearing a stop that raced in after
        # the scheduler already registered the new invocation.
        self._reset_epoch = 0

    def for_agent(self, agent_id: str) -> AgentControlView:
        """Return the persistent local control view for one Agent.

        Args:
            agent_id: Runtime graph Agent identity.

        Returns:
            Independent control view used by llmfetcher Agent execution.
        """
        with self._lock:
            view = self._agents.get(agent_id)
            if view is None:
                view = AgentControlView(self, agent_id)
                self._agents[agent_id] = view
            return view

    def reset_for_new_invocation(self, agent_id: str) -> None:
        """Give one Agent fresh local stop state for an accepted invocation.

        Args:
            agent_id: Concrete Agent identity whose next invocation starts.
        """
        with self._lock:
            view = self._agents.get(agent_id)
            if view is None:
                return
            view.reset_for_new_invocation()
            self._reset_epoch += 1

    def abandon_queued_invocation(self, agent_id: str) -> None:
        """Consume a queued invocation's local state after a skip by stop.

        Args:
            agent_id: Concrete Agent identity whose queued turn was skipped.
        """
        with self._lock:
            view = self._agents.get(agent_id)
            if view is None:
                return
            view.abandon_queued_invocation()

    def bind_invoker(self, invoker: Callable[[str, Any], bool] | None) -> None:
        """Bind the live scheduler callback used to wake an idle Agent.

        Args:
            invoker: Callback taking ``(agent_id, message)`` and returning
                whether the active scheduler accepted the new user turn. The
                message is a ``UserMessage`` when image references are present.
        """
        with self._lock:
            self._invoker = invoker

    def unbind_invoker(self) -> None:
        """Detach the live scheduler callback when the attempt finishes."""
        with self._lock:
            self._invoker = None

    def invoke(
        self,
        agent_id: str,
        message: str,
        images: list[dict[str, Any]] | None = None,
    ) -> tuple[str, ...]:
        """Schedule a fresh user turn for one idle or terminal live Agent.

        Args:
            agent_id: Concrete Agent identity known to the active attempt.
            message: User instruction for the new turn; may be empty when
                image references are present.
            images: Validated Session image references to send with the turn.

        Returns:
            The concrete recipient tuple.

        Raises:
            ValueError: If no message or image is supplied or scope is ``all``.
            KeyError: If the Agent is unknown to the active attempt.
            RuntimeError: If no live scheduler accepts the invocation.
        """
        image_refs = validate_images(list(images or []))
        if not message.strip() and not image_refs:
            raise ValueError("message or image is required")
        if agent_id == "all":
            raise ValueError("invoke requires a concrete agent_id")
        if self.global_control.should_stop():
            raise RuntimeError("Session is stopping; cannot invoke another Agent")
        with self._lock:
            if agent_id not in self._agents:
                raise KeyError(agent_id)
            invoker = self._invoker
            epoch = self._reset_epoch
        if invoker is None:
            raise RuntimeError("Session has no active Agent invocation boundary")
        user_input: Any = UserMessage(text=message, images=image_refs) if image_refs else message
        if not invoker(agent_id, user_input):
            raise RuntimeError("Agent invocation could not be scheduled; the run is finishing")
        # A live ExecutionGraph coordinates the reset with queue admission.
        # Simpler host invokers cannot do that, so reset after acceptance when
        # no reset was recorded during the call.
        with self._lock:
            if self._reset_epoch == epoch:
                view = self._agents.get(agent_id)
                if view is not None:
                    view.reset_for_new_invocation()
                    self._reset_epoch += 1
        return (agent_id,)

    def forget_agent(self, agent_id: str) -> None:
        """Drop one Agent's control view after it leaves the live graph.

        Args:
            agent_id: Runtime graph Agent identity to forget.

        Returns:
            None. A missing view is ignored.
        """
        with self._lock:
            self._agents.pop(agent_id, None)

    def should_stop(self, agent_id: str = "all") -> bool:
        """Return the stop state used by AgentSwarm scheduling.

        Args:
            agent_id: ``all`` for the Session or one concrete Agent identity.

        Returns:
            Whether the requested scope has a stop request.
        """
        if agent_id == "all":
            return self.global_control.should_stop()
        return self.for_agent(agent_id).should_stop()

    def steer(
        self,
        agent_id: str,
        message: str,
        images: list[dict[str, Any]] | None = None,
    ) -> SteeringSubmission:
        """Queue steering for all Agents or one existing Agent.

        Args:
            agent_id: ``all`` for every Agent registered at submission time,
                or one concrete Agent identity.
            message: Instruction applied at the next safe boundary; may be
                empty when image references are present.
            images: Validated Session image references applied with the text.

        Returns:
            Durable steering identity and Agent IDs that will receive it.

        Raises:
            KeyError: If a targeted Agent has not entered the active graph.
            ValueError: If neither message text nor images are supplied.
        """
        image_refs = validate_images(list(images or []))
        if not message.strip() and not image_refs:
            raise ValueError("message or image is required")
        with self._lock:
            steer_id = uuid.uuid4().hex
            if agent_id == "all":
                targets = tuple(sorted(self._agents))
                for target in targets:
                    self._agents[target].steer(message, steer_id, image_refs)
                return SteeringSubmission(steer_id, targets)
            if agent_id not in self._agents:
                raise KeyError(agent_id)
            self._agents[agent_id].steer(message, steer_id, image_refs)
            return SteeringSubmission(steer_id, (agent_id,))

    def stop(self, agent_id: str, force: bool, reason: str) -> tuple[str, ...]:
        """Request stop for all Agents or one active Agent.

        Args:
            agent_id: ``all`` for Session cancellation or a concrete Agent.
            force: Whether to cancel active provider and tool I/O immediately.
            reason: Journal-safe interruption explanation.

        Returns:
            Agent IDs receiving the request; empty for an early global stop.

        Raises:
            KeyError: If a targeted Agent has not entered the active graph.
        """
        if agent_id == "all":
            self.global_control.request_stop(StopMode.FORCE if force else StopMode.GRACEFUL, reason=reason)
            with self._lock:
                return tuple(sorted(self._agents))
        with self._lock:
            if agent_id not in self._agents:
                raise KeyError(agent_id)
            self._agents[agent_id].request_stop(force, reason)
            return (agent_id,)

@dataclass(frozen=True)
class AgentControlReceipt:
    """Acknowledgement for one accepted Agent control command.

    Args:
        session_id: Owning Session identity.
        execution_id: Active execution receiving the command.
        agent_id: Requested ``all`` or concrete Agent identity.
        action: Accepted action identifier.
        target_agents: Concrete Agent recipients known at acceptance time.
        queued: Whether execution applies the command at a safe boundary.
    """

    session_id: str
    execution_id: str
    agent_id: str
    action: str
    target_agents: tuple[str, ...]
    queued: bool
    steer_id: str | None = None
