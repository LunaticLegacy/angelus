"""Task control is scoped to the dispatcher and report recipient."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from angelus.core import AngelusCore
from angelus.modules.console_module.console_tools import SessionConsoleTools, ToolPermissionPolicy
from llmfetcher.swarm_module.execution_graph import ExecutionGraph
from llmfetcher.swarm_module.swarm import AgentSwarm


class _Agent:
    def __init__(self, name: str) -> None:
        self.name = name
        self.system_prompt = f"prompt for {name}"
        self.hooks: list[object] = []

    def add_hook(self, hook: object) -> None:
        self.hooks.append(hook)


class TaskAuthorizationTests(unittest.TestCase):
    def _seed(self) -> tuple[ExecutionGraph, dict[str, object]]:
        graph = ExecutionGraph()
        graph.execution_id = "exec-1"
        graph.add_agent("coordinator", _Agent("coordinator"))
        graph.set_agent_identity(
            "coordinator", origin="blueprint", created_by="user", participation="workflow"
        )
        assignments = {}
        for name in ("builder", "reviewer", "scout"):
            assignments[name] = graph.dispatch_task(
                agent_name=name,
                agent_instance=_Agent(name),
                objective=f"{name} objective",
                handoff="",
                reply_to="coordinator",
                dispatched_by="coordinator",
                created_by="coordinator",
            )
        graph.report_task(
            task_id=assignments["builder"].id,
            reporter="builder",
            status="completed",
            summary="builder finished",
        )
        for name in ("reviewer", "scout"):
            graph.task_bus.set_terminal_state(assignments[name].id, "completed")
        return graph, assignments

    def test_scout_cannot_revive_or_wait_for_coordinator_tasks(self) -> None:
        graph, assignments = self._seed()
        builder_task = assignments["builder"]
        with self.assertRaisesRegex(ValueError, "not owned"):
            graph.redispatch_task(
                agent_name="builder",
                objective="sibling takeover",
                handoff="",
                reply_to="coordinator",
                dispatched_by="scout",
                requested_by="scout",
            )
        with self.assertRaisesRegex(ValueError, "not accessible"):
            graph.wait_for_reports([builder_task.id], 0.01, requested_by="scout")
        with self.assertRaisesRegex(ValueError, "not accessible"):
            graph.wait_for_reports([assignments["scout"].id], 0.01, requested_by="scout")

        reports = graph.wait_for_reports([builder_task.id], 0.01, requested_by="coordinator")
        self.assertEqual(["builder finished"], [report.summary for report in reports])
        revived = graph.redispatch_task(
            agent_name="builder",
            objective="coordinator follow-up",
            handoff="",
            reply_to="coordinator",
            dispatched_by="coordinator",
            requested_by="coordinator",
        )
        self.assertEqual("coordinator", revived.dispatched_by)

    def test_nested_dispatcher_retains_control_of_its_own_child(self) -> None:
        graph, _ = self._seed()
        child = graph.dispatch_task(
            agent_name="child",
            agent_instance=_Agent("child"),
            objective="nested inspection",
            handoff="",
            reply_to="coordinator",
            dispatched_by="scout",
            created_by="scout",
        )
        graph.report_task(
            task_id=child.id,
            reporter="child",
            status="completed",
            summary="nested finished",
        )
        reports = graph.wait_for_reports([child.id], 0.01, requested_by="scout")
        self.assertEqual(["nested finished"], [report.summary for report in reports])
        revived = graph.redispatch_task(
            agent_name="child",
            objective="nested follow-up",
            handoff="",
            reply_to="scout",
            dispatched_by="scout",
            requested_by="scout",
        )
        self.assertEqual("scout", revived.dispatched_by)

    def test_scoped_wait_rejects_unknown_task(self) -> None:
        graph, _ = self._seed()
        with self.assertRaisesRegex(ValueError, "Unknown task"):
            graph.wait_for_reports(["missing-task"], 0.01, requested_by="coordinator")

    def test_console_tools_pass_calling_agent_to_task_controls(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            session = core.sessions.get("demo")
            swarm = AgentSwarm()
            swarm.add_agent("coordinator", _Agent("coordinator"))
            swarm.set_agent_identity(
                "coordinator", origin="blueprint", created_by="user", participation="workflow"
            )
            first = swarm.dispatch_task(
                agent_name="builder",
                agent_instance=_Agent("builder"),
                objective="build",
                handoff="",
                reply_to="coordinator",
                dispatched_by="coordinator",
                created_by="coordinator",
            )
            swarm.report_task(
                task_id=first.id,
                reporter="builder",
                status="completed",
                summary="built",
            )
            session.swarm = swarm
            policy = ToolPermissionPolicy(
                frozenset({"swarm"}),
                frozenset({"revive_agent", "wait_for_reports"}),
            )
            scout_tools = SessionConsoleTools(session, policy, agent_name="scout")
            coordinator_tools = SessionConsoleTools(session, policy, agent_name="coordinator")
            with self.assertRaisesRegex(ValueError, "not accessible"):
                scout_tools.wait_for_reports([first.id])
            with self.assertRaisesRegex(ValueError, "not owned"):
                scout_tools.revive_agent("builder", "takeover")
            payload = json.loads(coordinator_tools.wait_for_reports([first.id]))
            self.assertEqual("built", payload["reports"][0]["summary"])
            revived = json.loads(coordinator_tools.revive_agent("builder", "follow-up"))
            self.assertEqual("builder", revived["agent_name"])
            self.assertNotEqual(first.id, revived["task_id"])


if __name__ == "__main__":
    unittest.main()
