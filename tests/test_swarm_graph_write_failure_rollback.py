"""Regression coverage: a failed deferred console write must roll back.

``ConsoleState.transaction`` defers the fsync of ``save()`` to an explicit
``commit()``.  Every graph mutation therefore commits inside its own rollback
scope; when the commit escaped only as the transaction closed, the candidate
blueprint, the materialized live swarm and the Agent list had already been
applied while the rollback never ran.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from angelus.core import AngelusCore
from angelus.modules.application_module.swarm_graph_service import WorkflowError


class SwarmGraphWriteFailureTests(unittest.TestCase):
    """A failed state-file write must restore every owner of the mutation."""

    def _core(self, directory: str) -> AngelusCore:
        """Build one idle Session whose graph gateway owns a console state."""
        root = Path(directory)
        (root / "project").mkdir()
        core = AngelusCore(state_root=root / "state")
        core.session_service.create("demo", "Demo", root / "project")
        return core

    def _draft(self) -> dict[str, object]:
        """Return one valid complete workflow draft distinct from the seed."""
        return {
            "nodes": [
                {"id": "coordinator", "system_prompt": ""},
                {"id": "writer", "system_prompt": "Write the report"},
            ],
            "edges": [{"source": "coordinator", "target": "writer"}],
            "mappers": {},
            "routers": {},
        }

    def test_workflow_write_failure_restores_durable_and_live_graph(self) -> None:
        """A persistent write failure rolls back instead of escaping the guard."""
        with TemporaryDirectory() as directory:
            core = self._core(directory)
            session = core.sessions.get("demo")
            console = session.console
            core.swarm_graph.add_agent("demo", "researcher", "Find evidence")
            revision = core.swarm_graph.topology("demo")["revision"]
            previous = console.blueprint()
            durable = console.path.read_text(encoding="utf-8")
            previous_swarm, previous_agents = session.swarm, session.agents

            with patch.object(
                console._writer, "commit", side_effect=OSError("injected write failure")
            ):
                with self.assertRaises(WorkflowError) as caught:
                    core.swarm_graph.replace_workflow("demo", revision, **self._draft())

            self.assertEqual("rollback_failed", caught.exception.code)
            self.assertEqual(previous, console.blueprint())
            self.assertEqual(revision, core.swarm_graph.topology("demo")["revision"])
            self.assertEqual(durable, console.path.read_text(encoding="utf-8"))
            self.assertIs(previous_swarm, session.swarm)
            self.assertIs(previous_agents, session.agents)
            self.assertIsNone(console._pending_write)

    def test_workflow_write_failure_keeps_the_previous_snapshot_on_disk(self) -> None:
        """A one-shot write failure leaves the restored snapshot on disk."""
        with TemporaryDirectory() as directory:
            core = self._core(directory)
            session = core.sessions.get("demo")
            console = session.console
            core.swarm_graph.add_agent("demo", "researcher", "Find evidence")
            revision = core.swarm_graph.topology("demo")["revision"]
            durable = console.path.read_text(encoding="utf-8")
            real_commit = console._writer.commit
            attempts: list[int] = []

            def fail_first(sequence: int, payload: dict[str, object]) -> None:
                attempts.append(sequence)
                if len(attempts) == 1:
                    raise OSError("injected write failure")
                real_commit(sequence, payload)

            with patch.object(console._writer, "commit", side_effect=fail_first):
                with self.assertRaises(WorkflowError) as caught:
                    core.swarm_graph.replace_workflow("demo", revision, **self._draft())

            # The candidate write is the only failed attempt; the restored
            # snapshot is then written once with the higher ordinal.
            self.assertEqual("materialization_failed", caught.exception.code)
            self.assertEqual(2, len(attempts))
            self.assertEqual(durable, console.path.read_text(encoding="utf-8"))
            self.assertEqual(revision, core.swarm_graph.topology("demo")["revision"])
            self.assertIsNone(console._pending_write)

    def test_agent_write_failure_restores_the_blueprint(self) -> None:
        """``add_agent`` reports the failed write and restores its snapshot."""
        with TemporaryDirectory() as directory:
            core = self._core(directory)
            console = core.sessions.get("demo").console
            core.swarm_graph.add_agent("demo", "researcher", "Find evidence")
            previous = console.blueprint()
            durable = console.path.read_text(encoding="utf-8")

            with patch.object(
                console._writer, "commit", side_effect=OSError("injected write failure")
            ):
                with self.assertRaises(BaseExceptionGroup):
                    core.swarm_graph.add_agent("demo", "worker", "Instructions")

            self.assertEqual(previous, console.blueprint())
            self.assertEqual(durable, console.path.read_text(encoding="utf-8"))
            self.assertIsNone(console._pending_write)

    def test_edge_write_failure_restores_the_blueprint(self) -> None:
        """``_mutate`` restores its snapshot when the deferred write fails."""
        with TemporaryDirectory() as directory:
            core = self._core(directory)
            console = core.sessions.get("demo").console
            core.swarm_graph.add_agent("demo", "left", "Left")
            core.swarm_graph.add_agent("demo", "right", "Right")
            previous = console.blueprint()
            durable = console.path.read_text(encoding="utf-8")

            with patch.object(
                console._writer, "commit", side_effect=OSError("injected write failure")
            ):
                with self.assertRaises(OSError):
                    core.swarm_graph.add_connection("demo", "left", "right")

            self.assertEqual(previous, console.blueprint())
            self.assertEqual(durable, console.path.read_text(encoding="utf-8"))
            self.assertIsNone(console._pending_write)


if __name__ == "__main__":
    unittest.main()
