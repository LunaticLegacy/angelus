"""Thin HTTP adapter for session execution attempts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict, model_validator

from ..modules.application_module import UnknownSession
from ..modules.execution_module import ExecutionState, is_active_state
from .dependencies import get_core

if TYPE_CHECKING:
    from ..core import AngelusCore


router = APIRouter()


def _status_wire(snapshot: Any) -> dict[str, Any]:
    """Expose the stable React run projection from the kernel snapshot."""
    state = snapshot.state.value if hasattr(snapshot.state, "value") else str(snapshot.state)
    return {
        "run_id": snapshot.execution_id or snapshot.session_id,
        "session_id": snapshot.session_id,
        "status": state,
        "active": is_active_state(state),
        "started_at": snapshot.started_at,
        "finished_at": snapshot.finished_at,
        "error": snapshot.error,
    }


class RunImageReference(BaseModel):
    """An existing Session image, never arbitrary paths or remote URLs."""

    model_config = ConfigDict(extra="forbid")
    attachment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    media_type: Literal["image/png", "image/jpeg", "image/webp", "image/gif"]
    detail: Literal["auto", "low", "high"] = "auto"


class RunRequest(BaseModel):
    """HTTP input for one configured Session execution."""

    session_id: str = Field(min_length=1, max_length=80)
    message: str = Field(default="", max_length=100_000)
    images: list[RunImageReference] = Field(default_factory=list, max_length=8)
    target_agent: str | None = Field(default=None, min_length=1, max_length=80)
    connector_id: str | None = Field(default=None, min_length=1, max_length=120)

    @model_validator(mode="after")
    def require_input(self) -> "RunRequest":
        if not self.message.strip() and not self.images:
            raise ValueError("A message or image is required")
        return self


class StopRequest(BaseModel):
    """HTTP input for either graceful or forced stop."""

    reason: str = Field(default="user_requested", min_length=1, max_length=512)


class McpApprovalRequest(BaseModel):
    """HTTP input resolving one pending MCP sampling/elicitation approval."""

    model_config = ConfigDict(extra="forbid")
    approval_id: str | None = Field(default=None, min_length=1, max_length=120)
    decision: Literal["allow", "reject"]
    remember: bool = False
    content: dict[str, str] | None = None


@dataclass
class AgentControlRequest:
    """Typed input for an all-Agent or targeted runtime command.

    Args:
        agent_id: ``all`` for broadcast or one concrete live Agent identity.
        action: ``steer``, ``invoke``, ``stop``, or ``force_stop``.
        message: Required non-empty instruction for ``steer`` or ``invoke``.
        reason: Journal-safe reason for stop actions.
        images: Image references a client mistakenly attached to a steering
            command. Steering stays text-only this iteration, so a non-empty
            value is rejected explicitly rather than silently ignored.
    """

    agent_id: str = "all"
    action: str = "steer"
    message: str = ""
    reason: str = "user_requested"
    images: list[RunImageReference] = field(default_factory=list)


def _core(request: Request) -> AngelusCore:
    """Resolve the app-owned core without constructing a fallback instance."""
    return get_core(request)


@router.post("/api/runs")
def start_run(payload: RunRequest, request: Request) -> dict[str, Any]:
    """Start one attempt against the Session's configured coordinator."""
    core = _core(request)
    try:
        snapshot = core.execution_service.start(
            payload.session_id, payload.message,
            images=[image.model_dump() for image in payload.images],
            target_agent=payload.target_agent,
            connector_id=payload.connector_id,
        )
    except UnknownSession as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {**_status_wire(snapshot), "execution_id": snapshot.execution_id, "attempt": snapshot.attempt, "target_agent": payload.target_agent}


@router.get("/api/runs/{session_id}/status")
def run_status(session_id: str, request: Request) -> dict[str, Any]:
    """Return current process state; manifest is the restart source."""
    try:
        snapshot = _core(request).execution_service.status(session_id)
    except UnknownSession as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    return {**_status_wire(snapshot), "execution_id": snapshot.execution_id, "attempt": snapshot.attempt}


def _stop(session_id: str, payload: StopRequest, request: Request, *, force: bool) -> dict[str, Any]:
    try:
        snapshot = _core(request).execution_service.stop(session_id, force=force, reason=payload.reason)
    except UnknownSession as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    return {
        "session_id": snapshot.session_id,
        "execution_id": snapshot.execution_id,
        "state": snapshot.state,
        "accepted": snapshot.state in {ExecutionState.STOPPING, ExecutionState.FORCE_STOPPING},
    }


@router.post("/api/runs/{session_id}/stop")
def stop_run(session_id: str, payload: StopRequest, request: Request) -> dict[str, Any]:
    """Request graceful stop through the attempt's only controller."""
    return _stop(session_id, payload, request, force=False)


@router.post("/api/runs/{session_id}/force-stop")
def force_stop_run(session_id: str, payload: StopRequest, request: Request) -> dict[str, Any]:
    """Escalate the same request and close every registered live resource."""
    return _stop(session_id, payload, request, force=True)


def _resolve_mcp_approval(
    request: Request,
    session_id: str,
    approval_id: str,
    payload: McpApprovalRequest,
    ) -> dict[str, Any]:
    """Validate and route one MCP approval decision to the live attempt."""
    response: dict[str, Any] = {
        "decision": payload.decision,
        "remember": payload.remember,
    }
    if payload.content is not None:
        response["content"] = payload.content
    try:
        return _core(request).execution_service.resolve_mcp_approval(
            session_id, approval_id, response,
        )
    except UnknownSession as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown or expired MCP approval") from exc
    except LookupError as exc:
        raise HTTPException(status_code=409, detail="Session has no execution attempt") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.post("/api/runs/{session_id}/mcp-approval")
@router.post("/api/runs/{session_id}/approval", include_in_schema=False)
def resolve_mcp_approval(session_id: str, payload: McpApprovalRequest, request: Request) -> dict[str, Any]:
    """Resolve one pending MCP approval for this Session's live attempt."""
    if not payload.approval_id:
        raise HTTPException(status_code=422, detail="approval_id is required")
    return _resolve_mcp_approval(request, session_id, payload.approval_id, payload)

@router.post("/api/runs/{session_id}/mcp-approvals/{approval_id}")
@router.post("/api/runs/{session_id}/approval/{approval_id}", include_in_schema=False)
def resolve_mcp_approval_by_path(
    session_id: str,
    approval_id: str,
    payload: McpApprovalRequest,
    request: Request,
    ) -> dict[str, Any]:
    """Resolve one pending MCP approval addressed by path identifier."""
    return _resolve_mcp_approval(request, session_id, approval_id, payload)


@router.post("/api/runs/{session_id}/control")
def control_run(session_id: str, payload: AgentControlRequest, request: Request) -> dict[str, object]:
    """Apply one control command to every Agent or one selected Agent.

    Args:
        session_id: Session owning the active execution.
        payload: Validated control scope, action, and optional instruction.
        request: Incoming request carrying the Angelus application core.

    Returns:
        Accepted command receipt including resolved target Agent identities.
    """
    if payload.images:
        # Image steering is out of scope for the text-only control path. Fail
        # loudly so a caller never believes an attachment reached the Agent.
        raise HTTPException(
            status_code=422,
            detail="Image steering is not supported; send images with a new run request instead",
        )
    try:
        receipt = _core(request).execution_service.control(
            session_id, payload.agent_id, payload.action, payload.message, payload.reason,
        )
    except UnknownSession as exc:
        raise HTTPException(status_code=404, detail="Unknown session") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown active agent") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return asdict(receipt)


__all__ = ["router"]
