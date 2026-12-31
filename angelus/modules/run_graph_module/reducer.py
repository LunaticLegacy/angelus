"""Deterministic reduction from current journal facts to :mod:`run_graph` state."""

from __future__ import annotations

from typing import Any, Mapping

from llmfetcher.swarm_module.snapshots import SwarmViewSnapshot

from .models import RunGraph, RunNodeState, RunState


TASK_FACT_EVENT_TYPES = (
    "task:dispatched",
    "task:redispatched",
    "task:reported",
    "task:finalized",
    "task:report_missing",
)

_NODE_STATES = {
    "idle": RunNodeState.PENDING, "pending": RunNodeState.PENDING,
    "queued": RunNodeState.QUEUED, "submitted": RunNodeState.RUNNING,
    "running": RunNodeState.RUNNING, "completed": RunNodeState.SUCCEEDED,
    "succeeded": RunNodeState.SUCCEEDED, "failed": RunNodeState.FAILED,
    "stopped": RunNodeState.STOPPED, "interrupted": RunNodeState.STOPPED,
    "cancelled": RunNodeState.CANCELLED, "skipped": RunNodeState.SKIPPED,
}


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def apply_task_event(tasks: dict[str, dict], event: Mapping[str, Any]) -> None:
    """Fold one journal fact into the task-record map without touching nodes."""
    event_type = str(event.get("type", ""))
    data = event.get("data")
    data = data if isinstance(data, Mapping) else {}
    task_record = data.get("task")
    if isinstance(task_record, Mapping) and isinstance(task_record.get("id"), str):
        tasks[task_record["id"]] = dict(task_record)
    reported_id = _text(data.get("task_id"))
    if reported_id in tasks:
        record = tasks[reported_id]
        if event_type == "task:reported":
            record.update(state=str(data.get("status", "unknown")), report=dict(data))
        elif event_type in {"task:report_missing", "task:finalized"}:
            record["state"] = str(data.get("state", "failed"))


def apply_live_snapshot(graph: RunGraph, snapshot: SwarmViewSnapshot) -> None:
    """Current topology comes only from nodes; assignment history is audit."""
    live_ids = {node.id for node in snapshot.nodes}
    graph.removed_nodes.update(set(graph.nodes) - live_ids)
    graph.removed_nodes.difference_update(live_ids)
    graph.nodes = {key: node for key, node in graph.nodes.items() if key in live_ids}
    graph.edges = {}
    for raw in snapshot.nodes:
        node = graph.ensure_node(raw.id, kind=raw.kind, origin=raw.origin,
            created_by=raw.created_by, participation=raw.participation)
        node.task_id = raw.task_id
        node.reply_to = raw.parent
        node.dispatched_by = raw.dispatched_by
        node.parent_id = None  # A report recipient is not a creation parent.
        record = snapshot.node_states.get(raw.id)
        if record is not None:
            node.state = _NODE_STATES.get(record.state, node.state)
            node.message = record.message
            node.updated_at = record.updated_at
        task = next((row for row in snapshot.tasks if row.get("id") == raw.task_id), None)
        if task:
            node.plan_task_id = task.get("plan_task_id") or None
    for task in snapshot.tasks:
        graph.tasks[task["id"]] = dict(task)
    for edge in snapshot.edges:
        graph.add_edge(edge.source, edge.target, edge.kind)
    for node in snapshot.nodes:
        if node.dispatched_by and node.task_id and node.dispatched_by in live_ids:
            graph.add_edge(node.dispatched_by, node.id, "delegation")
        if node.parent and node.task_id and node.parent in live_ids:
            graph.add_edge(node.id, node.parent, "report")


def apply_run_graph_snapshot(graph: RunGraph, snapshot: Mapping[str, Any]) -> None:
    """Hydrate a graph from a previously committed RunGraph checkpoint."""
    if snapshot.get("kind") != "angelus.run-graph":
        return
    graph.execution_id = _text(snapshot.get("execution_id")) or graph.execution_id
    graph.attempt = int(snapshot.get("attempt", 0)) if isinstance(snapshot.get("attempt"), int) else graph.attempt
    graph.state = _run_state(snapshot.get("state"), graph.state)
    graph.event_cursor = int(snapshot.get("event_cursor", 0)) if isinstance(snapshot.get("event_cursor"), int) else graph.event_cursor
    graph.started_at = snapshot.get("started_at") if isinstance(snapshot.get("started_at"), (int, float)) else graph.started_at
    graph.finished_at = snapshot.get("finished_at") if isinstance(snapshot.get("finished_at"), (int, float)) else graph.finished_at
    graph.error = _text(snapshot.get("error")) or graph.error
    graph.stop_reason = _text(snapshot.get("stop_reason")) or graph.stop_reason
    graph.removed_nodes = set(snapshot.get("removed_nodes", []))
    for task in snapshot.get("tasks", []):
        if isinstance(task, dict) and isinstance(task.get("id"), str):
            graph.tasks[task["id"]] = dict(task)
    for raw in snapshot.get("nodes", []):
        if not isinstance(raw, Mapping) or not isinstance(raw.get("id"), str):
            continue
        node = graph.ensure_node(raw["id"], kind=str(raw.get("kind", "agent")), origin=str(raw.get("origin", "unknown")), parent_id=_text(raw.get("parent_id")))
        for field in ("created_by", "participation", "dispatched_by", "reply_to"):
            if field in raw:
                setattr(node, field, raw[field])
        node.state = _NODE_STATES.get(str(raw.get("state", "")), node.state)
        node.task_id = _text(raw.get("task_id")) or node.task_id
        node.plan_task_id = _text(raw.get("plan_task_id")) or node.plan_task_id
        node.message = str(raw.get("message", node.message))
        node.error = _text(raw.get("error")) or node.error
        node.reason = _text(raw.get("reason")) or node.reason
        node.updated_at = raw.get("updated_at") if isinstance(raw.get("updated_at"), (int, float)) else node.updated_at
    for raw in snapshot.get("edges", []):
        if isinstance(raw, Mapping):
            graph.add_edge(str(raw.get("source", "")), str(raw.get("target", "")), str(raw.get("kind", "dependency")))


def apply_journal_event(graph: RunGraph, event: Mapping[str, Any], *, cursor: int) -> None:
    """Apply one durable execution-journal record without side effects."""
    graph.event_cursor = cursor
    event_type = str(event.get("type", ""))
    data = event.get("data")
    data = data if isinstance(data, Mapping) else {}
    timestamp = event.get("timestamp")
    when = float(timestamp) if isinstance(timestamp, (int, float)) else None
    agent = _text(event.get("agent")) or _text(data.get("agent"))
    message = str(event.get("message", ""))

    if event_type == "execution_started":
        graph.state = RunState.RUNNING
        graph.started_at = when or graph.started_at
        return
    if event_type == "stop_requested":
        graph.state = RunState.FORCE_STOPPING if data.get("mode") == "force" else RunState.STOPPING
        graph.stop_reason = _text(data.get("reason"))
        return
    terminal = {
        "execution_completed": RunState.COMPLETED,
        "execution_failed": RunState.FAILED,
        "execution_stopped": RunState.STOPPED,
        "execution_interrupted": RunState.INTERRUPTED,
    }.get(event_type)
    if terminal is not None:
        graph.state = terminal
        graph.finished_at = when
        graph.error = _text(data.get("error")) or _text(data.get("reason")) or graph.error
        return
    if event_type == "checkpoint_committed":
        graph.checkpoint = dict(data)
        return
    if event_type == "runtime:warning":
        # Warnings are durable user-visible notices; they never change run or
        # node state and must not overwrite a node's last activity message.
        return
    if event_type == "graph:identities":
        raw_nodes = data.get("nodes")
        if isinstance(raw_nodes, list):
            for raw in raw_nodes:
                if not isinstance(raw, Mapping) or not isinstance(raw.get("id"), str):
                    continue
                node_id = raw["id"]
                node = graph.ensure_node(
                    node_id,
                    kind=str(raw.get("kind") or "agent"),
                    origin=str(raw.get("origin") or "unknown"),
                    created_by=raw.get("created_by"),
                    participation=str(raw.get("participation") or "unknown"),
                )
                task_id = _text(raw.get("task_id"))
                if task_id:
                    node.task_id = task_id
                reply_to = _text(raw.get("reply_to"))
                if reply_to:
                    node.reply_to = reply_to
                    graph.add_edge(node_id, reply_to, "report")
                dispatched_by = _text(raw.get("dispatched_by"))
                if dispatched_by:
                    node.dispatched_by = dispatched_by
                    graph.add_edge(dispatched_by, node_id, "delegation")
        return
    if not agent:
        return
    if event_type == "dynamic:remove_agent":
        graph.nodes.pop(agent, None)
        graph.removed_nodes.add(agent)
        graph.edges = {key: edge for key, edge in graph.edges.items() if edge.source != agent and edge.target != agent}
        return
    task_record = data.get("task")
    apply_task_event(graph.tasks, event)
    if agent in graph.removed_nodes:
        if event_type not in {"task:dispatched", "dynamic:add_agent"}:
            return
        graph.removed_nodes.discard(agent)
    task_id = _text(data.get("task_id"))
    # Delegation is the only fact that makes the subagent tree renderable, and
    # it may arrive on the dispatch fact under three different key names.  Once
    # known it must survive every later state-only fact for the same node.
    parent_id = _text(data.get("parent_id")) or _text(data.get("parent")) or _text(data.get("reply_to"))
    node = graph.ensure_node(agent)
    identity = data.get("identity")
    if isinstance(identity, Mapping):
        for field in ("origin", "created_by", "participation"):
            if field in identity:
                setattr(node, field, identity[field])
    if isinstance(task_record, Mapping):
        node.dispatched_by = task_record.get("dispatched_by")
        node.reply_to = task_record.get("reply_to")
        if node.dispatched_by:
            graph.add_edge(node.dispatched_by, agent, "delegation")
        if node.reply_to:
            graph.add_edge(agent, node.reply_to, "report")
    if parent_id and parent_id != agent:
        node.reply_to = parent_id
    node.task_id = task_id or node.task_id
    node.plan_task_id = _text(data.get("plan_task_id")) or node.plan_task_id
    node.message = message or node.message
    node.updated_at = when or node.updated_at
    if event_type in {"task:dispatched", "task:redispatched"}:
        node.state = RunNodeState.QUEUED
    elif event_type in {"agent:completed", "agent:complete"}:
        node.state = RunNodeState.SUCCEEDED
    elif event_type in {"agent:failed", "agent:error", "task:report_missing"}:
        node.state = RunNodeState.FAILED
        node.error = _text(data.get("error")) or message or node.error
    elif event_type in {"agent:stopped", "agent:termination"}:
        node.state = RunNodeState.STOPPED
        node.reason = _text(data.get("reason")) or _text(data.get("termination")) or message or node.reason
    elif event_type == "task:finalized":
        node.state = _NODE_STATES.get(str(data.get("state", "")), node.state)
    elif event_type == "task:reported":
        node.state = _NODE_STATES.get(str(data.get("status", "")), node.state)
    elif event_type.startswith("agent:"):
        node.state = RunNodeState.RUNNING


def _run_state(value: object, fallback: RunState) -> RunState:
    try:
        return RunState(str(value))
    except ValueError:
        return fallback
