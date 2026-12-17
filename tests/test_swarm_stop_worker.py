"""Regression tests for the model-facing Worker stop tool."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from angelus.core import AngelusCore
from angelus.modules.application_module.agent_control import SessionRunControl
from angelus.modules.console_module import ConsoleDomainError, SessionConsoleTools, ToolPermissionPolicy
from llmfetcher.execution import ExecutionController
from llmfetcher.swarm_module.swarm import AgentSwarm


class _Agent:
    def __init__(self, name: str) -> None:
        self.name = name
        self.system_prompt = f"prompt for {name}"
        self.hooks: list[object] = []

    def add_hook(self, hook: object) -> None:
        self.hooks.append(hook)


class SwarmStopWorkerTests(unittest.TestCase):
    def _tools(self, session: object, *, control_agent=None, agent_name: str = "coordinator") -> dict[str, object]:
        policy = ToolPermissionPolicy(
            frozenset({"swarm"}),
            frozenset({"swarm_stop_worker"}),
        )
        tools = SessionConsoleTools(session, policy, agent_name=agent_name, control_agent=control_agent).build()
        return {tool.name: tool for tool in tools}

    def _session(self, root: Path) -> object:
        core = AngelusCore(state_root=root / "state")
        core.session_service.create("demo", "Demo", root)
        session = core.sessions.get("demo")
        swarm = AgentSwarm()
        for name in ("coordinator", "worker", "worker2"):
            swarm.add_agent(name, _Agent(name))
        session.swarm = swarm
        return session

    def test_soft_stop_maps_to_graceful_stop_and_keeps_runtime_agents(self) -> None:
        with TemporaryDirectory() as directory:
            session = self._session(Path(directory))
            session.run_control = SessionRunControl(ExecutionController())
            worker = session.run_control.for_agent("worker")
            coordinator = session.run_control.for_agent("coordinator")
            tool = self._tools(session)["swarm_stop_worker"]

            payload = json.loads(tool.handler(name="worker", mode="soft", reason="not needed"))

            self.assertEqual("stop", payload["action"])
            self.assertTrue(payload["queued"])
            self.assertEqual(["worker"], payload["target_agents"])
            self.assertTrue(worker.should_stop())
            self.assertFalse(coordinator.should_stop())
            self.assertFalse(session.runtime_agents_dirty)

    def test_hard_stop_maps_to_force_stop_and_marks_runtime_agents_dirty(self) -> None:
        with TemporaryDirectory() as directory:
            session = self._session(Path(directory))
            session.run_control = SessionRunControl(ExecutionController())
            worker = session.run_control.for_agent("worker")

            payload = json.loads(
                self._tools(session)["swarm_stop_worker"].handler(name="worker", mode="hard")
            )

            self.assertEqual("force_stop", payload["action"])
            self.assertFalse(payload["queued"])
            self.assertEqual(["worker"], payload["target_agents"])
            self.assertTrue(worker.force_stopped.is_set())
            self.assertTrue(session.runtime_agents_dirty)

    def test_production_control_callback_receives_canonical_action(self) -> None:
        calls: list[tuple[str, str, str]] = []

        def control_agent(agent_id: str, action: str, reason: str) -> object:
            calls.append((agent_id, action, reason))
            return SimpleNamespace(target_agents=(agent_id,), queued=action == "stop")

        with TemporaryDirectory() as directory:
            session = self._session(Path(directory))
            tool = self._tools(session, control_agent=control_agent)["swarm_stop_worker"]

            soft = json.loads(tool.handler(name="worker", mode="soft", reason="pause"))
            hard = json.loads(tool.handler(name="worker2", mode="hard", reason="cancel"))

            self.assertEqual(
                [
                    ("worker", "stop", "pause"),
                    ("worker2", "force_stop", "cancel"),
                ],
                calls,
            )
            self.assertEqual("stop", soft["action"])
            self.assertEqual("force_stop", hard["action"])

    def test_rejects_invalid_worker_targets_and_modes(self) -> None:
        with TemporaryDirectory() as directory:
            session = self._session(Path(directory))
            tool = self._tools(session)["swarm_stop_worker"]
            for name in ("", "all", "coordinator", "missing"):
                with self.subTest(name=name):
                    with self.assertRaises(ConsoleDomainError):
                        tool.handler(name=name, mode="soft")
            with self.assertRaisesRegex(ConsoleDomainError, "mode"):
                tool.handler(name="worker", mode="harder")
            with self.assertRaisesRegex(ConsoleDomainError, "cannot stop itself"):
                worker_tool = self._tools(session, agent_name="worker")["swarm_stop_worker"]
                worker_tool.handler(name="worker", mode="soft")

    def test_requires_active_control_boundary(self) -> None:
        with TemporaryDirectory() as directory:
            session = self._session(Path(directory))
            tool = self._tools(session)["swarm_stop_worker"]
            with self.assertRaisesRegex(ConsoleDomainError, "no active Agent control boundary"):
                tool.handler(name="worker", mode="hard")


if __name__ == "__main__":
    unittest.main()
