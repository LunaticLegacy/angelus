"""Coordinate the Session's live mailbox and durable mirror."""
from ..console_module.task_history import TaskHistoryStore

def persist_task_history(session):
    snapshot = getattr(session.swarm, "task_history_snapshot", None)
    if session.console is not None and callable(snapshot):
        TaskHistoryStore(session.console.root).capture(snapshot)

def restore_task_history(session, swarm):
    snapshot = TaskHistoryStore(session.console.root).load()
    if snapshot is not None:
        swarm.restore_task_history(snapshot)

def session_has_agent(core, session_id, agent_id):
    """Return whether the identity belongs to the Session's current roster."""
    session = core.sessions.get(session_id)
    if agent_id == getattr(session, "coordinator_name", None):
        return True
    console = getattr(session, "console", None)
    if console is not None and agent_id in console.blueprint().workers:
        return True
    return any(getattr(agent, "name", None) == agent_id for agent in (getattr(session, "agents", None) or []))


def _clip(value, limit):
    text = str(value or "")
    return text if len(text) <= limit else text[:limit] + "\n… [truncated]"


def bounded_task_record(record):
    """Return a detail payload with bounded work-package fields."""
    out = dict(record)
    for key in ("objective", "handoff"):
        out[key] = _clip(out.get(key), 4000)
    artifacts = out.get("expected_artifacts")
    if isinstance(artifacts, (list, tuple)):
        out["expected_artifacts"] = [_clip(item, 2000) for item in list(artifacts)[:30]]
    return out


def task_records(core, session_id, agent_id, execution_id=None):
    """Read task facts without installing a historical scheduler."""
    session = core.sessions.get(session_id)
    if execution_id:
        records = core.swarm_graph.snapshot(session_id, execution_id, execution_only=True).get("tasks", [])
    else:
        live = getattr(session.swarm, "task_history_snapshot", None)
        snapshot = live() if callable(live) else TaskHistoryStore(session.console.root).load()
        snapshot = snapshot or {"assignments": [], "reports": [], "task_states": {}}
        reports = {row["task_id"]: row for row in snapshot["reports"]}
        records = [{**row, "state": snapshot["task_states"].get(row["id"]), "report": reports.get(row["id"])}
                   for row in snapshot["assignments"]]
    return sorted([row for row in records if row.get("recipient") == agent_id
        and (not execution_id or row.get("execution_id") == execution_id)],
        key=lambda row: (row.get("created_at", 0), row["id"]), reverse=True)
