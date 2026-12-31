"""Session console HTTP projection routes."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import time
from collections.abc import Iterator
from fastapi import APIRouter, Body, Header, HTTPException, Request, Query
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from ..core import AngelusCore
from ..modules.console_module import ConsoleDomainError
from ..modules.execution_module import is_active_state
from ..modules.external_agent_hub_module import ContextExchangeError, ContextPackage
from ..modules.external_agent_hub_module.context_codec import parse_context_package
from .dependencies import get_core

def _tracked_stream(request: Request, session_id: str, generator: Iterator[str]) -> Iterator[str]:
    """Attach one SSE response to the current attempt for MCP approvals."""
    def wrapped() -> Iterator[str]:
        attempt = None
        try:
            session = get_core(request).sessions.get(session_id)
            attempt = session.execution.attempt if session.execution is not None else None
        except Exception:
            attempt = None
        if attempt is not None:
            attempt.attach_sse()
        try:
            yield from generator
        finally:
            if attempt is not None:
                attempt.detach_sse()
    return wrapped()
router = APIRouter(prefix="/api/sessions/{session_id}")

@dataclass
class AgentEdit:
    """Typed input for an idle graph worker edit.

    Args:
        name: Worker identity with Session graph naming constraints.
        system_prompt: Optional worker-only instructions, never a secret.
    """
    name: str
    system_prompt: str = ""

@dataclass
class ConnectionEdit:
    """Typed input for a directed dependency mutation.

    Args:
        source: Existing upstream Agent identity.
        target: Existing downstream Agent identity.
    """
    source: str
    target: str

@dataclass
class MapperEdit:
    """Typed input for a declarative input mapper.

    Args:
        agent: Existing Agent receiving predecessor results.
        mode: Supported mapper mode.
    """
    agent: str
    mode: str

@dataclass
class RouterEdit:
    """Typed input for a declarative dynamic router.

    Args:
        agent: Existing Agent whose completion invokes the router.
        targets: Existing successor identities selected by the router.
    """
    agent: str
    targets: list[str] = field(default_factory=list)


@dataclass
class RequestPreviewInput:
    """Typed input for one no-send next-request composition.

    Args:
        message: Hypothetical next user message added only to a detached
            in-memory context copy.
        context_handler: Optional handler id composed instead of the
            saved profile handler; nothing is persisted.
    """

    message: str
    context_handler: str | None = None


@dataclass
class RecoveryRequest:
    """Optional source execution selected for safe guided recovery."""

    execution_id: str | None = None


class WorkflowNode(BaseModel):
    """Stable identity and instructions of one persisted Agent."""
    model_config = {"extra": "forbid"}
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
    system_prompt: str = Field(default="", max_length=32_000)


class WorkflowEdge(BaseModel):
    """One declared dependency, never a runtime delegation."""
    model_config = {"extra": "forbid"}
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)


class WorkflowPayload(BaseModel):
    """One complete draft; plans and credentials are not editable here."""
    model_config = {"extra": "forbid"}
    nodes: list[WorkflowNode] = Field(min_length=1, max_length=200)
    edges: list[WorkflowEdge] = Field(default_factory=list, max_length=2000)
    mappers: dict[str, str] = Field(default_factory=dict, max_length=200)
    routers: dict[str, list[str]] = Field(default_factory=dict, max_length=200)


class PlanPayload(BaseModel):
    goal: str = Field(min_length=1, max_length=4_000)
    summary: str = Field(default="", max_length=12_000)
    tasks: list[dict[str, object]] = Field(default_factory=list)


class TaskStatusPayload(BaseModel):
    status: str

def _service(request: Request):
    """Resolve the installed console projection service.

    Args:
        request: Incoming FastAPI request carrying application state.

    Returns:
        The Session-console projection service.

    Raises:
        RuntimeError: If the application has no installed Angelus core.
    """
    return get_core(request).console_service
def _call(fn):
    """Map console-domain failures raised by one deferred route action.

    Args:
        fn: Zero-argument route action that calls the projection service.

    Returns:
        JSON-safe service result.
    """
    try: return fn()
    except KeyError as exc: raise HTTPException(404, "Unknown trace record" if exc.args and str(exc.args[0]).startswith("unknown trace") else "Unknown execution" if exc.args == ("unknown execution",) else "Unknown compaction" if exc.args == ("unknown compaction",) else "Unknown session") from exc
    except ConsoleDomainError as exc: raise HTTPException(409, str(exc)) from exc
    except (ValueError, RuntimeError) as exc: raise HTTPException(422, str(exc)) from exc

@router.get("/agents")
def agents(session_id: str, request: Request):
    """Return safe metadata for all Session Agents.

    Args:
        session_id: Stable Session identity to inspect.
        request: Incoming request carrying the application core.

    Returns:
        JSON Agent metadata projection.
    """
    return _call(lambda:_service(request).agents(session_id))
@router.get("/agents/{agent_id}/tasks")
def agent_tasks(session_id: str, agent_id: str, request: Request, execution_id: str | None = None,
                limit: int = Query(50, ge=1, le=200), before: int = Query(0, ge=0)):
    from ..modules.application_module.task_history_service import session_has_agent, task_records
    core = get_core(request)
    records = _call(lambda: task_records(core, session_id, agent_id, execution_id))
    if not records and not _call(lambda: session_has_agent(core, session_id, agent_id)):
        raise HTTPException(404, "Unknown Agent")
    page = records[before:before + limit]
    keys = ("id", "recipient", "dispatched_by", "reply_to", "execution_id", "plan_task_id", "created_at", "state")
    return {"tasks": [{**{key: row.get(key) for key in keys}, "title": str(row.get("objective", ""))[:160]} for row in page],
            "next_cursor": before + limit if before + limit < len(records) else None}

@router.get("/agents/{agent_id}/tasks/{task_id}")
def agent_task(session_id: str, agent_id: str, task_id: str, request: Request, execution_id: str | None = None):
    from ..modules.application_module.task_history_service import bounded_task_record, task_records
    records = _call(lambda: task_records(get_core(request), session_id, agent_id, execution_id))
    record = next((row for row in records if row.get("id") == task_id), None)
    if record is None:
        raise HTTPException(404, "Unknown task")
    return {"task": bounded_task_record(record)}

@router.get("/graph")
def graph(session_id: str, request: Request, execution_id: str | None = None, execution_only: bool = False):
    """Return the selected/latest execution graph for this Session.

    Args:
        session_id: Stable Session identity to inspect.
        request: Incoming request carrying the application core.

    Returns:
        JSON-safe graph topology and state.
    """
    return _call(lambda:_service(request).graph(session_id, execution_id, execution_only=execution_only))
@router.get("/graph/events")
def graph_events(session_id: str, request: Request, cursor: int = 0, execution_id: str | None = None, last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    """Replay and follow standardized RunGraph events for one execution."""
    def stream() -> Iterator[str]:
        try:
            resumed_cursor = int(last_event_id) if last_event_id is not None else 0
        except ValueError:
            resumed_cursor = 0
        next_cursor = max(0, cursor, resumed_cursor)
        try:
            ephemeral_cursor = _service(request).ephemeral_cursor(session_id)
        except (KeyError, LookupError):
            ephemeral_cursor = 0
        try:
            while True:
                page = _service(request).graph_events(session_id, next_cursor, execution_id)
                events = page["events"]
                for event in events:
                    next_cursor = int(event["sequence"])
                    yield f"id: {next_cursor}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                core = get_core(request)
                status = core.execution_service.status(session_id)
                selected = page.get("execution_id")
                if execution_id is not None or selected != status.execution_id or not is_active_state(status.state):
                    return
                if not events:
                    yield ": keep-alive\n\n"
                    time.sleep(0.25)
        except (KeyError, LookupError):
            return
    return StreamingResponse(
        _tracked_stream(request, session_id, stream()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
@router.get("/workflow")
def workflow(session_id: str, request: Request):
    """Return the persisted, editable Session workflow blueprint."""
    return _call(lambda:_service(request).workflow(session_id))
@router.put("/workflow")
def save_workflow(session_id: str, body: WorkflowPayload, request: Request,
                  if_match: str | None = Header(default=None)):
    """Replace a complete idle workflow with optimistic concurrency."""
    from ..modules.application_module.swarm_graph_service import WorkflowError
    if not if_match or if_match == "*":
        raise HTTPException(428, detail={"code": "revision_required", "message": "If-Match revision is required"})
    try:
        return get_core(request).swarm_graph.replace_workflow(
            session_id, if_match.strip('"'), **body.model_dump())
    except KeyError:
        raise HTTPException(404, "Unknown session") from None
    except WorkflowError as exc:
        status = 422 if exc.code == "invalid_workflow" else 500 if exc.code in {"rollback_failed", "materialization_failed"} else 409
        raise HTTPException(status, detail={"code": exc.code, "message": str(exc), "revision": exc.revision}) from None


@router.post("/graph/recover")
def recover_graph(session_id: str, body: RecoveryRequest, request: Request):
    """Create a new guided attempt from a verified RunGraph checkpoint."""
    try:
        snapshot = get_core(request).execution_service.recover(session_id, body.execution_id)
    except KeyError as exc:
        raise HTTPException(404, "Unknown session") from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"session_id": snapshot.session_id, "execution_id": snapshot.execution_id, "attempt": snapshot.attempt, "state": snapshot.state}
@router.get("/graph/info")
def graph_info(session_id: str, request: Request):
    """Return compact graph counts and editability.

    Args:
        session_id: Stable Session identity to inspect.
        request: Incoming request carrying the application core.

    Returns:
        Graph count and run-state projection.
    """
    return _call(lambda:_service(request).graph_info(session_id))
@router.post("/workflow/agents")
def add_agent(session_id: str, body: AgentEdit, request: Request):
    """Persist one worker and rebuild the idle graph.

    Args:
        session_id: Stable Session identity to modify.
        body: Validated worker name and instructions.
        request: Incoming request carrying the application core.

    Returns:
        Updated graph projection.
    """
    return _call(lambda:_service(request).add_worker(session_id, body.name, body.system_prompt))
@router.delete("/workflow/agents/{name}")
def delete_agent(session_id: str, name: str, request: Request): return _call(lambda:_service(request).remove_worker(session_id, name))
@router.delete("/workflow/agents")
def delete_agent_body(session_id: str, body: AgentEdit, request: Request): return _call(lambda:_service(request).remove_worker(session_id, body.name))
@router.post("/workflow/connections")
def add_connection(session_id: str, body: ConnectionEdit, request: Request): return _call(lambda:_service(request).add_connection(session_id, body.source, body.target))
@router.delete("/workflow/connections")
def delete_connection(session_id: str, body: ConnectionEdit, request: Request): return _call(lambda:_service(request).remove_connection(session_id, body.source, body.target))
@router.post("/workflow/mapper")
def mapper(session_id: str, body: MapperEdit, request: Request): return _call(lambda:_service(request).set_mapper(session_id, body.agent, body.mode))
@router.post("/workflow/router")
def router_edit(session_id: str, body: RouterEdit, request: Request): return _call(lambda:_service(request).set_router(session_id, body.agent, body.targets))
@router.get("/plan")
def plan(session_id: str, request: Request, agent: str | None = None): return _call(lambda:_service(request).plan(session_id, agent))


@router.put("/plan")
def replace_plan(session_id: str, body: PlanPayload, request: Request, agent: str = "coordinator"):
    return _call(lambda:_service(request).replace_plan(session_id, agent, body.goal, body.summary, body.tasks))


@router.patch("/plan/tasks/{task_id}")
def update_plan_task(session_id: str, task_id: str, body: TaskStatusPayload, request: Request, agent: str = "coordinator"):
    return _call(lambda:_service(request).update_task_status(session_id, agent, task_id, body.status))
@router.get("/events")
def events(session_id: str, request: Request, execution_id: str | None = None, before: int | None = None, limit: int = 200):
    return _call(lambda: _service(request).event_page(session_id, execution_id=execution_id, before=before, limit=limit))


@router.get("/events/attempts")
def event_attempts(session_id: str, request: Request):
    return _call(lambda: {"attempts": _service(request).event_attempts(session_id)})


@router.get("/steers")
def steers(session_id: str, request: Request, agent: str | None = None): return _call(lambda:_service(request).steering(session_id, agent))


@router.get("/events/stream")
def events_stream(session_id: str, request: Request, cursor: int = 0, ephemeral_cursor: int | None = None, last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    """Follow durable lifecycle facts so the browser renders live deltas."""
    def stream() -> Iterator[str]:
        try:
            resumed_cursor = int(last_event_id) if last_event_id is not None else 0
        except ValueError:
            resumed_cursor = 0
        next_cursor = max(0, cursor, resumed_cursor)
        # Ephemeral records use their own cursor and are not part of the
        # durable SSE id sequence.  Initialize it before the first poll so
        # the stream also works when no live records have been emitted yet.
        live_after = ephemeral_cursor
        if live_after is None:
            try:
                live_after = _service(request).ephemeral_cursor(session_id)
            except (KeyError, LookupError, ValueError, TypeError):
                live_after = 0
        try:
            while True:
                # Deltas first.  The two channels have independent cursors and a
                # round's trailing deltas are published *before* the round's own
                # durable fact, so draining the journal first would hand the
                # browser a settled card followed by deltas for the same round.
                live = _service(request).ephemeral_events(session_id, live_after)
                for event in live["events"]:
                    live_after = int(event["ephemeral_sequence"])
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                page = _service(request).events(session_id, next_cursor, 500)
                records = page["events"]
                for event in records:
                    next_cursor = int(event.get("seq",next_cursor+1))
                    yield f"id: {next_cursor}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                core = get_core(request)
                status = core.execution_service.status(session_id)
                if not is_active_state(status.state):
                    return
                if not records:
                    yield ": keep-alive\n\n"
                    time.sleep(0.25)
        except (KeyError, LookupError):
            return
    return StreamingResponse(
        _tracked_stream(request, session_id, stream()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _combined_event_frame(channel: str, cursor: object, event: object) -> str:
    """Encode one combined-channel SSE frame.

    Args:
     channel: Source channel (``graph``, ``lifecycle`` or ``control``).
     cursor: Channel-local cursor for this frame.
     event: Channel payload, or the control closure descriptor.

    Returns:
     A complete SSE frame ending in a blank line.
    """
    payload = {"channel": channel, "cursor": cursor, "event": event}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("/events/combined")
def events_combined(
    session_id: str,
    request: Request,
    graph_cursor: int = 0,
    event_cursor: int = 0,
    ephemeral_cursor: int | None = None,
    execution_id: str | None = None,
    last_event_id: str | None = Header(default=None),
) -> StreamingResponse:
    """Follow graph and lifecycle events over one SSE connection.

    Graph frames carry the run-graph sequence as their cursor. Lifecycle
    ephemeral frames carry ``ephemeral_sequence``; lifecycle durable frames
    carry the journal ``seq`` (or the next cursor when absent). Each channel
    keeps its own cursor and replay ordering, and the lifecycle channel still
    drains live deltas before durable facts. When the execution is inactive
    and both channels are drained, one ``control`` frame with a ``closed``
    event is emitted and the stream ends. An explicit historical
    ``execution_id`` replays its graph page(s) and then ends the same way.
    """
    def frame(channel: str, cursor: object, event: object) -> str:
        return _combined_event_frame(channel, cursor, event)

    def stream() -> Iterator[str]:
        try:
            resumed_cursor = int(last_event_id) if isinstance(last_event_id, str) else 0
        except ValueError:
            resumed_cursor = 0
        next_graph = max(0, graph_cursor, resumed_cursor)
        next_event = max(0, event_cursor, resumed_cursor)
        live_after = ephemeral_cursor
        service = _service(request)
        if live_after is None:
            try:
                live_after = service.ephemeral_cursor(session_id)
            except (KeyError, LookupError, ValueError, TypeError, AttributeError):
                live_after = 0
        try:
            while True:
                emitted = False

                # Lifecycle channel: live deltas first, then durable facts.
                # Keep each channel's failures isolated so one unavailable
                # channel cannot tear down the other one's live stream.
                try:
                    live = service.ephemeral_events(session_id, live_after)
                    live_events = live.get("events", []) if isinstance(live, dict) else []
                except Exception:
                    live_events = []
                for event in live_events:
                    try:
                        cursor = int(event.get("ephemeral_sequence", live_after))
                    except (TypeError, ValueError):
                        cursor = live_after
                    live_after = cursor
                    yield frame("lifecycle", cursor, event)
                    emitted = True

                lifecycle_more = False
                try:
                    lifecycle_page = service.events(session_id, next_event, 500)
                    records = lifecycle_page.get("events", []) if isinstance(lifecycle_page, dict) else []
                    lifecycle_more = bool(lifecycle_page.get("has_more")) if isinstance(lifecycle_page, dict) else False
                except Exception:
                    records = []
                for event in records:
                    try:
                        cursor = int(event.get("seq", next_event + 1))
                    except (TypeError, ValueError):
                        cursor = next_event + 1
                    next_event = cursor
                    yield frame("lifecycle", cursor, event)
                    emitted = True

                # Graph channel: its own cursor and run-graph ordering.
                graph_more = False
                graph_page: dict[str, object] = {}
                try:
                    graph_page = service.graph_events(session_id, next_graph, execution_id)
                    graph_records = graph_page.get("events", []) if isinstance(graph_page, dict) else []
                    graph_more = bool(graph_page.get("has_more")) if isinstance(graph_page, dict) else False
                except Exception:
                    graph_records = []
                for event in graph_records:
                    try:
                        cursor = int(event.get("sequence", next_graph + 1))
                    except (TypeError, ValueError):
                        cursor = next_graph + 1
                    next_graph = cursor
                    yield frame("graph", cursor, event)
                    emitted = True

                core = get_core(request)
                try:
                    status = core.execution_service.status(session_id)
                except (KeyError, LookupError):
                    return
                selected = graph_page.get("execution_id") if isinstance(graph_page, dict) else None
                closed_reason = None
                if execution_id is not None:
                    # An explicit execution is a finite replay, not a live follow.
                    if not graph_more and not lifecycle_more:
                        closed_reason = "execution_replay"
                elif not is_active_state(status.state):
                    if not graph_more and not lifecycle_more:
                        closed_reason = "inactive"
                elif selected and getattr(status, "execution_id", None) and selected != status.execution_id:
                    closed_reason = "execution_changed"
                if closed_reason is not None:
                    cursors = {
                        "graph": next_graph,
                        "event": next_event,
                        "ephemeral": live_after,
                        "graph_cursor": next_graph,
                        "event_cursor": next_event,
                        "ephemeral_cursor": live_after,
                    }
                    control = {
                        "channel": "control",
                        "cursor": cursors,
                        "graph_cursor": next_graph,
                        "event_cursor": next_event,
                        "ephemeral_cursor": live_after,
                        "closed": True,
                        "event": {"type": "closed", "closed": True, "reason": closed_reason},
                    }
                    yield f"data: {json.dumps(control, ensure_ascii=False)}\n\n"
                    return
                if graph_more or lifecycle_more:
                    continue
                if emitted:
                    continue
                yield ": keep-alive\n\n"
                time.sleep(0.25)
        except (KeyError, LookupError):
            return
    return StreamingResponse(
        _tracked_stream(request, session_id, stream()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


combined_events = events_combined


@router.get("/usage")
def usage(session_id: str, request: Request): return _call(lambda:_service(request).usage(session_id))
@router.get("/usage/series")
def usage_series(session_id: str, request: Request): return _call(lambda:_service(request).usage_series(session_id))
@router.get("/agents/{agent}/context")
def context(session_id: str, agent: str, request: Request, before: int | None = None, limit: int = 200):
    """Return the newest context page or one older cursor page.

    Args:
        session_id: Stable Session identity owning the Agent.
        agent: Valid coordinator or worker identity.
        request: Incoming request carrying the application core.
        before: Exclusive older-than timeline cursor from the prior response.
        limit: Requested entry count, bounded by the durable reader to 200.

    Returns:
        Chronological context metadata page and older-page cursor.
    """
    return _call(lambda:_service(request).context(session_id, agent, before, limit))


@router.get("/agents/{agent}/context/archive")
def archive_context(session_id: str, agent: str, request: Request, before: int | None = None, limit: int = 50):
    """Return one archive-only page of one Agent's compacted-out context.

    Args:
        session_id: Stable Session identity owning the Agent.
        agent: Valid coordinator or worker identity.
        request: Incoming request carrying the application core.
        before: Exclusive older-than timeline cursor from the prior response.
        limit: Requested entry count, bounded by the durable reader to 200.

    Returns:
        Chronological archived entries, the next older cursor, and whether
        another older page exists.
    """
    return _call(lambda:_service(request).archive(session_id, agent, before, limit))


@router.get("/agents/{agent}/context/export")
def export_context(
    session_id: str,
    agent: str,
    request: Request,
    before: int | None = None,
    limit: int = 200,
) -> dict[str, object]:
    """Export one bounded durable context page without reading all history.

    Args:
        session_id: Stable Session identity owning the source Agent.
        agent: Valid coordinator or worker identity whose history is exported.
        request: Incoming request carrying the application core.
        before: Exclusive older-than timeline cursor from a prior export page.
        limit: Maximum records to export, from 1 through 200.

    Returns:
        Credential-redacted portable package and an older-page cursor.

    Raises:
        HTTPException: If the Session/Agent is unavailable or export input is
            invalid.
    """
    try:
        package, next_before, has_more = _core_context_exchange(request).export_page(session_id, agent, before, limit)
        return {"package": _package(package), "next_before": next_before, "has_more": has_more}
    except (KeyError, ConsoleDomainError) as exc:
        raise HTTPException(status_code=404, detail=str(exc) or "unknown Session or Agent") from exc
    except ContextExchangeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agents/{agent}/context/import")
def import_context(session_id: str, agent: str, request: Request, payload: object = Body(...)):
    """Append a selected portable package to one idle Session Agent.

    Args:
        session_id: Stable Session identity receiving historical context.
        agent: Valid materialized coordinator or worker identity.
        request: Incoming request carrying the application core.
        payload: Strict portable context package selected by a user.

    Returns:
        Import acknowledgement including accepted and rejected record counts.

    Raises:
        HTTPException: If the package is invalid, the target is active, or the
            checkpoint cannot be safely persisted.
    """
    try:
        package = parse_context_package(payload)
        result = _core_context_exchange(request).append_package(session_id, agent, package)
        return {"result": {"direction": result.direction, "agent_id": result.agent_id, "context_id": result.context_id, "accepted_messages": result.accepted_messages, "rejected_messages": result.rejected_messages, "detail": result.detail}}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="unknown Session") from exc
    except ContextExchangeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
@router.get("/agents/{agent}/context-graph")
def context_graph(session_id: str, agent: str, request: Request): return _call(lambda:_service(request).context_graph(session_id,agent))
@router.post("/agents/{agent}/context/request-preview")
def request_preview(session_id: str, agent: str, body: RequestPreviewInput, request: Request):
    """Compose the next dispatch-ready model request without sending it.

    Args:
        session_id: Stable Session identity owning the Agent context.
        agent: Valid coordinator or Worker identity.
        body: Hypothetical next user message for the detached preview,
            optionally composed with an unsaved context handler.
        request: Incoming request carrying the application core.

    Returns:
        Credential-free model request snapshot and composition statistics.
    """
    return _call(lambda:_service(request).request_preview(session_id, agent, body.message, body.context_handler))
@router.get("/agents/{agent}/context/blocks")
def context_blocks(
    session_id: str,
    agent: str,
    request: Request,
    context_handler: str = "",
    fresh: bool = False,
):
    """Return the context block order rows without composing a request body.

    Args:
        session_id: Stable Session identity owning the Agent context.
        agent: Valid coordinator or Worker identity.
        request: Incoming request carrying the application core.
        context_handler: Optional unsaved handler id the editor is showing.
        fresh: Whether to skip the cached rows, for the editor's refresh button.

    Returns:
        Block rows, sources and stats; never the composed request.
    """
    return _call(lambda: _service(request).context_blocks(session_id, agent, context_handler or None, fresh))

@router.get("/agents/{agent}/context/compaction-input")
def compaction_input(session_id: str, agent: str, request: Request): return _call(lambda:_service(request).compaction_input(session_id,agent))

@router.get("/agents/{agent}/calls")
def agent_calls(session_id: str, agent: str, request: Request, limit: int = 200,
                execution_id: str | None = None):
    """Return the journal-derived LLM call ledger for one Agent.

    Args:
        session_id: Stable Session identity owning the Agent.
        agent: Valid coordinator or worker identity.
        request: Incoming request carrying the application core.
        limit: Maximum newest calls to return, bounded to a safe window.
        execution_id: Persisted attempt identity; defaults to live/latest.

    Returns:
        Primary and internal call records plus aggregate statistics.
    """
    return _call(lambda:_service(request).calls(session_id, agent, limit, execution_id).as_wire())




def _core_context_exchange(request: Request):
    """Resolve the application-owned portable context exchange service.

    Args:
        request: Incoming request carrying application state.

    Returns:
        Context exchange service owned by the active Angelus core.

    Raises:
        RuntimeError: If the application has no installed Angelus core.
    """
    return get_core(request).context_exchange_service


def _package(value: ContextPackage) -> dict[str, object]:
    """Serialize one portable package without exposing executable tool data.

    Args:
        value: Typed portable context package.

    Returns:
        JSON-safe package representation.
    """
    return {"format_version": value.format_version, "source": value.source, "source_session_id": value.source_session_id, "source_agent": value.source_agent, "messages": [{"sequence": item.sequence, "role": item.role, "content": item.content, "reasoning": item.reasoning, "tool_calls": [{"name": tool.name, "arguments_json": tool.arguments_json, "result": tool.result} for tool in item.tool_calls], "created_at": item.created_at} for item in value.messages], "summary": value.summary, "redactions": list(value.redactions)}

__all__=["router"]


@router.get('/agents/{agent}/context/compactions')
def compaction_history(session_id: str, agent: str, request: Request, before: int | None = None, limit: int = 50):
    return _call(lambda: _service(request).compaction_history(session_id,agent,before=before,limit=limit))


@router.get('/agents/{agent}/context/compactions/{compaction_id}')
def compaction_record(session_id: str, agent: str, compaction_id: str, request: Request):
    return _call(lambda: _service(request).compaction_record(session_id,agent,compaction_id))

@router.get('/trace/calls/{call_id}')
def trace_call(session_id: str, call_id: str, request: Request):
    return _call(lambda:_service(request).trace_call(session_id,call_id))

@router.get('/trace/requests/{attempt_id}')
def trace_request(session_id: str, attempt_id: str, request: Request):
    return _call(lambda:_service(request).trace_request(session_id,attempt_id))

@router.get('/trace/streams')
def trace_streams(session_id: str, request: Request, execution_id: str | None = None):
    return _call(lambda:_service(request).trace_streams(session_id,execution_id))

@router.get('/trace/streams/{stream_id}')
def trace_stream(session_id: str, stream_id: str, request: Request, after_byte: int = 0, max_bytes: int = 65536):
    return _call(lambda:_service(request).trace_stream(session_id,stream_id,after_byte,max_bytes))
