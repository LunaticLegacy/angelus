"""Targeted contract tests for Agent identity, tasks, projection and rollback."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.application_module.task_history_service import bounded_task_record
from angelus.modules.console_module.console_state import ConsoleBlueprint, ConsoleDomainError, WorkerBlueprint
from angelus.modules.console_module.task_history import TaskHistoryStore
from angelus.modules.execution_module import ExecutionState
from angelus.modules.run_graph_module.models import RunGraph
from angelus.modules.run_graph_module.reducer import apply_journal_event, apply_live_snapshot
from llmfetcher import AgentSwarm
from llmfetcher.swarm_module.execution_graph import ExecutionGraph
from llmfetcher.swarm_module.snapshots import GraphEdgeView, GraphNodeView, SwarmViewSnapshot


class _Agent:
    """Minimal Agent accepted by the graph with no provider or schedule."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.system_prompt = f"prompt for {name}"
        self.hooks: list[object] = []

    def add_hook(self, hook: object) -> None:
        self.hooks.append(hook)


class _Execution:
    """Minimal active-attempt facade for gateway live-path tests."""

    def __init__(self, root: Path = Path(".")) -> None:
        self.root = root
        self.attempt = None

    def snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(state=ExecutionState.RUNNING, execution_id="exec-test")


class AgentIdentityAndTaskFactsTests(unittest.TestCase):
    def _graph(self) -> tuple[ExecutionGraph, _Agent]:
        graph = ExecutionGraph()
        coordinator = _Agent("coordinator")
        graph.add_agent("coordinator", coordinator)
        graph.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        graph.execution_id = "exec-1"
        return graph, coordinator

    def test_dispatch_records_separate_identity_and_task_actors(self) -> None:
        graph, _ = self._graph()
        assignment = graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="inspect",
            handoff="context",
            reply_to="coordinator",
            dispatched_by="coordinator",
            created_by="creator",
        )

        snapshot = graph.view_snapshot()
        nodes = {node.id: node for node in snapshot.nodes}
        worker = nodes["worker"]
        self.assertEqual(worker.origin, "runtime")
        self.assertEqual(worker.created_by, "creator")
        self.assertEqual(worker.participation, "task")
        self.assertEqual(worker.dispatched_by, "coordinator")
        self.assertEqual(worker.parent, "coordinator")
        self.assertEqual(worker.task_id, assignment.id)
        self.assertEqual(snapshot.tasks[0]["execution_id"], "exec-1")
        self.assertEqual(snapshot.tasks[0]["dispatched_by"], "coordinator")

    def test_dynamic_add_without_task_keeps_workflow_participation(self) -> None:
        graph, _ = self._graph()
        graph.dynamic_add_agent("extra", _Agent("extra"), created_by="coordinator")
        node = {item.id: item for item in graph.view_snapshot().nodes}["extra"]
        self.assertEqual(node.origin, "runtime")
        self.assertEqual(node.created_by, "coordinator")
        self.assertEqual(node.participation, "workflow")
        self.assertIsNone(node.task_id)
        self.assertIsNone(node.parent)

    def test_dispatcher_and_report_recipient_are_independent_actors(self) -> None:
        graph, _ = self._graph()
        for name in ("a", "b"):
            graph.add_agent(name, _Agent(name))
            graph.set_agent_identity(
                name, origin="runtime", created_by="coordinator", participation="workflow"
            )
        graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="inspect",
            handoff="",
            reply_to="b",
            dispatched_by="a",
            created_by="creator",
        )
        node = {item.id: item for item in graph.view_snapshot().nodes}["worker"]
        self.assertEqual("creator", node.created_by)
        self.assertEqual("a", node.dispatched_by)
        self.assertEqual("b", node.parent)

    def test_redispatch_keeps_history_and_rejects_active_report_cycles(self) -> None:
        graph, _ = self._graph()
        first = graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="first",
            handoff="",
            reply_to="coordinator",
            dispatched_by="coordinator",
        )
        graph.task_bus.set_terminal_state(first.id, "completed")
        second = graph.redispatch_task(
            agent_name="worker",
            objective="second",
            handoff="",
            reply_to="coordinator",
            dispatched_by="coordinator",
        )

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(graph.task_id_for_agent("worker"), second.id)
        self.assertEqual(len(graph.view_snapshot().tasks), 2)
        self.assertEqual(
            graph.task_bus.get_assignment(first.id).objective, "first"
        )

        graph.task_bus.set_terminal_state(second.id, "completed")
        with self.assertRaises(ValueError):
            graph.redispatch_task(
                agent_name="worker",
                objective="self",
                handoff="",
                reply_to="worker",
            )

        other = graph.dispatch_task(
            agent_name="other",
            agent_instance=_Agent("other"),
            objective="other",
            handoff="",
            reply_to="coordinator",
        )
        active = graph.redispatch_task(
            agent_name="worker",
            objective="active again",
            handoff="",
            reply_to="other",
        )
        graph.task_bus.set_terminal_state(other.id, "completed")
        with self.assertRaises(ValueError):
            graph.redispatch_task(
                agent_name="other",
                objective="cycle",
                handoff="",
                reply_to="worker",
            )
        self.assertEqual(active.reply_to, "other")

    def test_report_target_rejects_unknown_self_and_routing_targets(self) -> None:
        graph, _ = self._graph()
        graph.add_routing_node("router", lambda _message: [])
        for target in ("missing", "worker", "router"):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    graph.dispatch_task(
                        agent_name="worker",
                        agent_instance=_Agent("worker"),
                        objective="inspect",
                        handoff="",
                        reply_to=target,
                    )

    def test_rollback_task_closes_queued_task_without_report(self) -> None:
        graph, _ = self._graph()
        assignment = graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="inspect",
            handoff="",
            reply_to="coordinator",
        )
        events: list[str] = []
        graph.add_hook(lambda event: events.append(event.event_type))
        self.assertEqual({assignment.id: "cancelled"}, graph.rollback_task("worker"))
        self.assertEqual(graph.view_snapshot().task_states[assignment.id], "cancelled")
        self.assertIn("task:finalized", events)
        self.assertNotIn(assignment.id, graph.task_bus._reports)


class TaskHistoryRestoreTests(unittest.TestCase):
    def test_store_round_trip_and_version_rejection_preserves_file(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            store = TaskHistoryStore(root)
            store.capture(lambda: {"assignments": [], "reports": [], "task_states": {}, "inboxes": {}})
            self.assertEqual(
                store.load(),
                {"assignments": [], "reports": [], "task_states": {}, "inboxes": {}},
            )
            source = store.path.read_text(encoding="utf-8")
            store.path.write_text(json.dumps({"schema_version": 99, "task_bus": {}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                store.load()
            self.assertTrue(store.path.exists())
            self.assertNotEqual(store.path.read_text(encoding="utf-8"), source)

    def test_restore_normalizes_unfinished_tasks_and_does_not_schedule(self) -> None:
        graph = ExecutionGraph()
        graph.add_agent("coordinator", _Agent("coordinator"))
        graph.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        assignment = graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="inspect",
            handoff="",
            reply_to="coordinator",
        )
        snapshot = graph.task_bus.to_snapshot()
        snapshot["task_states"][assignment.id] = "running"

        restored = ExecutionGraph()
        restored.add_agent("coordinator", _Agent("coordinator"))
        restored.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        restored.add_agent("worker", _Agent("worker"))
        restored.set_agent_identity(
            "worker", origin="runtime", created_by="coordinator", participation="task"
        )
        restored.restore_task_history(snapshot)

        self.assertEqual(
            restored.view_snapshot().task_states[assignment.id], "interrupted"
        )
        self.assertEqual(restored.task_id_for_agent("worker"), assignment.id)
        self.assertTrue(restored._dynamic_ready.empty())
        self.assertEqual(
            restored.task_history_snapshot()["task_states"][assignment.id],
            "interrupted",
        )

        queued = graph.task_bus.to_snapshot()
        restored.restore_task_history(queued)
        self.assertEqual(
            restored.view_snapshot().task_states[assignment.id], "cancelled"
        )


class ProjectionRemovalTests(unittest.TestCase):
    def test_live_snapshot_removal_is_audit_only_and_late_event_stays_gone(self) -> None:
        graph = ExecutionGraph()
        graph.add_agent("coordinator", _Agent("coordinator"))
        graph.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        assignment = graph.dispatch_task(
            agent_name="worker",
            agent_instance=_Agent("worker"),
            objective="inspect",
            handoff="",
            reply_to="coordinator",
            dispatched_by="coordinator",
        )
        before = graph.view_snapshot()
        graph.dynamic_remove_agent("worker")
        after = graph.view_snapshot()

        projected = RunGraph(session_id="s", execution_id="exec-1")
        apply_live_snapshot(projected, before)
        self.assertIn("worker", projected.nodes)
        self.assertIn("delegation", {edge.kind for edge in projected.edges.values()})
        self.assertIn("report", {edge.kind for edge in projected.edges.values()})

        apply_live_snapshot(projected, after)
        self.assertNotIn("worker", projected.nodes)
        self.assertIn("worker", projected.removed_nodes)
        self.assertEqual(projected.tasks[assignment.id]["recipient"], "worker")

        apply_journal_event(
            projected,
            {"type": "agent:completed", "agent": "worker", "message": "late"},
            cursor=2,
        )
        self.assertNotIn("worker", projected.nodes)
        self.assertIn(assignment.id, projected.tasks)

    def test_live_snapshot_reappearance_clears_removed_marker(self) -> None:
        projected = RunGraph(session_id="s", execution_id="exec-1")
        projected.removed_nodes.add("worker")
        graph = ExecutionGraph()
        graph.add_agent("worker", _Agent("worker"))
        graph.set_agent_identity(
            "worker", origin="runtime", created_by="coordinator", participation="workflow"
        )
        apply_live_snapshot(projected, graph.view_snapshot())
        self.assertNotIn("worker", projected.removed_nodes)
        apply_journal_event(
            projected,
            {"type": "dynamic:add_agent", "agent": "worker", "message": "created"},
            cursor=1,
        )
        self.assertIn("worker", projected.nodes)


class IdentityJournalRestartTests(unittest.TestCase):
    def test_identity_event_restores_workflow_and_task_facts(self) -> None:
        graph = RunGraph(session_id="s", execution_id="e")
        apply_journal_event(
            graph,
            {
                "type": "graph:identities",
                "data": {
                    "nodes": [
                        {
                            "id": "coordinator", "kind": "agent",
                            "origin": "blueprint", "created_by": "user",
                            "participation": "workflow",
                        },
                        {
                            "id": "worker", "kind": "agent",
                            "origin": "runtime", "created_by": "creator",
                            "participation": "task", "task_id": "t1",
                            "dispatched_by": "dispatcher", "reply_to": "reviewer",
                        },
                    ]
                },
            },
            cursor=1,
        )
        nodes = graph.nodes
        self.assertEqual("workflow", nodes["coordinator"].participation)
        self.assertEqual("blueprint", nodes["coordinator"].origin)
        self.assertEqual("task", nodes["worker"].participation)
        self.assertEqual("t1", nodes["worker"].task_id)
        self.assertEqual("reviewer", nodes["worker"].reply_to)
        self.assertEqual(
            {("dispatcher", "worker", "delegation"), ("worker", "reviewer", "report")},
            set(graph.edges),
        )

    def test_execution_start_journals_identity_and_restart_projection_keeps_it(self) -> None:
        class _Swarm:
            def __init__(self) -> None:
                self.hooks: list[object] = []

            def add_hook(self, hook: object) -> None:
                self.hooks.append(hook)

            def remove_hook(self, hook: object) -> bool:
                if hook in self.hooks:
                    self.hooks.remove(hook)
                    return True
                return False

            def view_snapshot(self) -> SwarmViewSnapshot:
                return SwarmViewSnapshot(
                    nodes=(
                        GraphNodeView(
                            "coordinator", "agent", False, None,
                            origin="blueprint", created_by="user", participation="workflow",
                        ),
                        GraphNodeView(
                            "worker", "agent", False, None,
                            origin="blueprint", created_by="user", participation="workflow",
                        ),
                    ),
                    edges=(GraphEdgeView("coordinator", "worker", "dependency"),),
                    max_concurrency_agents=2,
                    assignments={},
                    task_states={},
                    node_states={},
                )

            def get_agent(self, name: str) -> object:
                raise KeyError(name)

            def run(self, message: object, *, control: object, **kwargs: object) -> dict[str, object]:
                return {"coordinator": "ok"}

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            session.swarm = _Swarm()  # type: ignore[assignment]
            session.agents = [object()]  # type: ignore[list-item]
            core.session_service.ensure_coordinator = lambda _session_id: None  # type: ignore[method-assign]

            core.execution_service.start("demo", "hello")
            self.assertTrue(session.execution.wait(2))
            attempt = session.execution.attempt
            events = list(attempt.journal.events())
            identity_events = [event for event in events if event["type"] == "graph:identities"]
            self.assertEqual(1, len(identity_events))
            facts = {row["id"]: row for row in identity_events[0]["data"]["nodes"]}
            self.assertEqual("workflow", facts["worker"]["participation"])

            snapshot = core.swarm_graph.snapshot("demo")
            nodes = {node["id"]: node for node in snapshot["nodes"]}
            self.assertEqual("workflow", nodes["worker"]["participation"])
            self.assertEqual("blueprint", nodes["worker"]["origin"])
            self.assertEqual("user", nodes["worker"]["created_by"])
            agents = {agent["id"]: agent for agent in core.console_service.agents("demo")["agents"]}
            self.assertEqual("workflow", agents["worker"]["participation"])


class DispatchRollbackAndApiTests(unittest.TestCase):
    def _core(self, root: Path) -> tuple[AngelusCore, AgentSwarm]:
        (root / "project").mkdir()
        core = AngelusCore(state_root=root / "state")
        core.session_service.create("demo", "Demo", root / "project")
        session = core.sessions.get("demo")
        session.execution = _Execution(root / "state")  # type: ignore[assignment]
        swarm = AgentSwarm()
        swarm.add_agent("coordinator", _Agent("coordinator"))
        swarm.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        session.swarm = swarm
        return core, swarm

    def test_dispatch_failure_marks_task_terminal_and_removes_orphan(self) -> None:
        with TemporaryDirectory() as directory:
            core, swarm = self._core(Path(directory))
            session = core.sessions.get("demo")
            created: list[object] = []

            def failing_dispatch(worker: object) -> object:
                assignment = swarm.dispatch_task(
                    agent_name="worker",
                    agent_instance=worker,
                    objective="inspect",
                    handoff="",
                    reply_to="coordinator",
                    dispatched_by="coordinator",
                )
                created.append(assignment)
                raise RuntimeError("host bind failed")

            with patch.object(
                core.session_service, "create_runtime_worker",
                return_value=_Agent("worker"),
            ):
                with self.assertRaises(RuntimeError):
                    core.swarm_graph.dispatch_agent(
                        "demo", "worker", "prompt", failing_dispatch, created_by="coordinator"
                    )

            snapshot = swarm.view_snapshot()
            self.assertNotIn("worker", {node.id for node in snapshot.nodes})
            task = snapshot.tasks[0]
            self.assertEqual(task["id"], created[0].id)
            self.assertEqual(task["state"], "cancelled")
            self.assertIsNone(task.get("report"))
            self.assertNotIn("worker", session.console.blueprint().workers)
            self.assertNotIn("worker", {agent.name for agent in session.agents})
            persisted = TaskHistoryStore(session.console.root).load()
            self.assertEqual(persisted["task_states"][created[0].id], "cancelled")

    def test_task_api_lists_history_bounds_detail_and_rejects_unknown_agent(self) -> None:
        with TemporaryDirectory() as directory:
            core, swarm = self._core(Path(directory))
            session = core.sessions.get("demo")
            first = swarm.dispatch_task(
                agent_name="worker",
                agent_instance=_Agent("worker"),
                objective="x" * 5000,
                handoff="y" * 5000,
                reply_to="coordinator",
                dispatched_by="coordinator",
            )
            swarm._graph.task_bus.set_terminal_state(first.id, "completed")
            assignment = swarm.redispatch_task(
                agent_name="worker",
                objective="newest",
                handoff="",
                reply_to="coordinator",
                dispatched_by="coordinator",
            )
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                listed = client.get("/api/sessions/demo/agents/worker/tasks?limit=1")
                older = client.get("/api/sessions/demo/agents/worker/tasks?limit=1&before=1")
                detail = client.get(
                    f"/api/sessions/demo/agents/worker/tasks/{first.id}"
                )
                missing = client.get("/api/sessions/demo/agents/unknown/tasks")
                bad_limit = client.get("/api/sessions/demo/agents/worker/tasks?limit=201")
                empty_known = client.get("/api/sessions/demo/agents/coordinator/tasks")

            self.assertEqual(200, listed.status_code)
            rows = listed.json()["tasks"]
            self.assertEqual(assignment.id, rows[0]["id"])
            self.assertEqual(listed.json()["next_cursor"], 1)
            self.assertEqual(200, older.status_code)
            self.assertEqual([first.id], [row["id"] for row in older.json()["tasks"]])
            self.assertEqual(None, older.json()["next_cursor"])
            self.assertEqual(200, detail.status_code)
            task = detail.json()["task"]
            self.assertLessEqual(len(task["objective"]), 4000 + 20)
            self.assertLessEqual(len(task["handoff"]), 4000 + 20)
            self.assertEqual("coordinator", task["dispatched_by"])
            self.assertEqual(404, missing.status_code)
            self.assertEqual(422, bad_limit.status_code)
            self.assertEqual(200, empty_known.status_code)
            self.assertEqual([], empty_known.json()["tasks"])

    def test_bounded_task_record_preserves_small_values(self) -> None:
        record = {
            "objective": "short",
            "handoff": "context",
            "expected_artifacts": ["a.md"],
            "report": {"status": "completed"},
        }
        self.assertEqual(record, bounded_task_record(record))

    def test_blueprint_round_trip_and_invalid_identity_fields(self) -> None:
        blueprint = ConsoleBlueprint(
            workers={
                "worker": WorkerBlueprint(
                    "worker", "prompt", "worker",
                    origin="runtime", created_by="coordinator", participation="task",
                )
            }
        )
        decoded = ConsoleBlueprint.from_json(
            json.loads(json.dumps(blueprint.to_json()))
        )
        self.assertEqual(blueprint, decoded)
        document = json.loads(json.dumps(blueprint.to_json()))
        document["workers"]["worker"]["origin"] = "invented"
        with self.assertRaises(ConsoleDomainError):
            ConsoleBlueprint.from_json(document)
        document["workers"]["worker"]["origin"] = ["unhashable"]
        with self.assertRaises(ConsoleDomainError):
            ConsoleBlueprint.from_json(document)


if __name__ == "__main__":
    unittest.main()
