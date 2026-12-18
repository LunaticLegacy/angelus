"""Regression coverage for control-node pre-registration from live views."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from angelus.core import AngelusCore
from llmfetcher.events import ExecutionEvent
from llmfetcher.swarm_module.execution_graph import ExecutionGraph


class _Agent:
    """Minimal Agent accepted by ExecutionGraph registration."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.system_prompt = f"prompt for {name}"
        self.hooks: list[object] = []

    def add_hook(self, hook: object) -> None:
        """Retain hooks installed by graph registration."""
        self.hooks.append(hook)


class SwarmGraphControlNodesTests(unittest.TestCase):
    """Verify control pre-registration reads typed live graph snapshots."""

    def test_live_typed_snapshot_preserves_dynamic_worker_over_blueprint(self) -> None:
        """A dispatched live worker must not be hidden by the durable fallback."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            session.console.add_worker("durable-worker")

            graph = ExecutionGraph()
            graph.add_agent("coordinator", _Agent("coordinator"))
            graph.add_agent("live-worker", _Agent("live-worker"))
            graph.add_routing_node("router", lambda _message: [])
            graph.dispatch_task(
                agent_name="dynamic-worker",
                agent_instance=_Agent("dynamic-worker"),
                objective="inspect regression",
                handoff="coordinator context",
                reply_to="coordinator",
            )
            session.swarm = graph # type: ignore[assignment]

            nodes = core.swarm_graph.control_nodes("demo")

            by_id = {str(node["id"]): node for node in nodes}
            self.assertEqual(
                {"coordinator", "dynamic-worker", "live-worker"},
                set(by_id),
            )
            self.assertNotIn("durable-worker", by_id)
            self.assertNotIn("router", by_id)
            self.assertEqual(
                {
                    "id": "dynamic-worker",
                    "kind": "agent",
                    "dynamic": True,
                    "parent": "coordinator",
                },
                {key: by_id["dynamic-worker"][key] for key in ("id", "kind", "dynamic", "parent")},
            )
            self.assertEqual(
                {
                    "id": "live-worker",
                    "kind": "agent",
                    "dynamic": False,
                    "parent": None,
                },
                {key: by_id["live-worker"][key] for key in ("id", "kind", "dynamic", "parent")},
            )

    def test_dynamic_remove_clears_node_state_but_keeps_task_audit(self) -> None:
        """Removing a dynamic worker drops UI state without losing its task."""
        graph = ExecutionGraph()
        coordinator = _Agent("coordinator")
        graph.add_agent("coordinator", coordinator)
        worker = _Agent("dynamic-worker")
        assignment = graph.dispatch_task(
            agent_name="dynamic-worker",
            agent_instance=worker,
            objective="inspect stale state",
            handoff="coordinator context",
            reply_to="coordinator",
        )

        before = graph.view_snapshot()
        self.assertIn("dynamic-worker", before.node_states)

        message = graph.dynamic_remove_agent("dynamic-worker")
        self.assertIn("removed", message)

        snapshot = graph.view_snapshot()
        self.assertNotIn("dynamic-worker", [node.id for node in snapshot.nodes])
        self.assertNotIn("dynamic-worker", snapshot.node_states)
        self.assertEqual("dynamic-worker", snapshot.assignments[assignment.id])
        self.assertEqual(assignment.id, graph.task_id_for_agent("dynamic-worker"))
        self.assertIn(assignment.id, snapshot.task_states)

        forward = worker.hooks[0]
        forward(
            ExecutionEvent(
                source="agent",
                agent_name="dynamic-worker",
                event_type="agent:completed",
                message="late completion",
            )
        )
        forward(
            ExecutionEvent(
                source="agent",
                agent_name="dynamic-worker",
                event_type="task:reported",
                message="late report",
                data={"status": "completed", "task_id": assignment.id},
            )
        )
        self.assertNotIn("dynamic-worker", graph.view_snapshot().node_states)

        coordinator.hooks[0](
            ExecutionEvent(
                source="agent",
                agent_name="coordinator",
                event_type="agent:completed",
                message="coordinator done",
            )
        )
        self.assertEqual(
            "completed",
            graph.view_snapshot().node_states["coordinator"].state,
        )


if __name__ == "__main__":
    unittest.main()
