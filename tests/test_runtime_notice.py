"""Contract tests for durable runtime warnings shared across subsystems."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from angelus.core import AngelusCore
from angelus.modules.execution_module import (
    ExecutionAttempt,
    ExecutionState,
    RUNTIME_WARNING_EVENT,
    RuntimeNotice,
    RuntimeSeverity,
)
from angelus.modules.run_graph_module.models import RunGraph, RunNodeState, RunState
from angelus.modules.run_graph_module.projection import _run_graph_event
from angelus.modules.run_graph_module.reducer import apply_journal_event


class RuntimeNoticeContractTests(unittest.TestCase):
    """Pin the structured warning envelope and its non-terminal semantics."""

    def test_attempt_warn_persists_structured_warning_without_changing_state(self) -> None:
        """A warning is a durable runtime fact and never a terminal outcome."""
        with TemporaryDirectory() as directory:
            attempt = ExecutionAttempt("session-1", 1, Path(directory))
            event = attempt.warn(
                "plugin.load_failed",
                "plugin demo could not load",
                source="plugin",
                details={"plugin": "demo"},
                agent="coordinator",
                event_id="warning-1",
            )
            events = list(attempt.journal.events())

        self.assertEqual(RUNTIME_WARNING_EVENT, "runtime:warning")
        self.assertEqual(event["event_id"], "warning-1")
        self.assertEqual(attempt.snapshot().state, ExecutionState.IDLE)
        self.assertEqual(len(events), 1)
        stored = events[0]
        self.assertEqual(stored["type"], "runtime:warning")
        self.assertEqual(stored["agent"], "coordinator")
        self.assertEqual(stored["message"], "plugin demo could not load")
        self.assertEqual(stored["data"], {
            "severity": "warning",
            "code": "plugin.load_failed",
            "source": "plugin",
            "message": "plugin demo could not load",
            "details": {"plugin": "demo"},
        })

    def test_warn_event_id_is_idempotent(self) -> None:
        """Replaying the same notice identity must not duplicate the warning."""
        with TemporaryDirectory() as directory:
            attempt = ExecutionAttempt("session-1", 1, Path(directory))
            first = attempt.warn(
                "tool.provider_unavailable",
                "provider unavailable",
                source="tool",
                event_id="same-warning",
            )
            second = attempt.warn(
                "tool.provider_unavailable",
                "provider unavailable",
                source="tool",
                event_id="same-warning",
            )
            events = list(attempt.journal.events())

        self.assertEqual(first["seq"], second["seq"])
        self.assertEqual(len(events), 1)

    def test_notice_rejects_missing_identity_fields(self) -> None:
        """The contract requires a stable code and source for every notice."""
        with self.assertRaises(ValueError):
            RuntimeNotice(
                severity=RuntimeSeverity.WARNING,
                code="",
                source="mcp",
                message="broken",
            )
        with self.assertRaises(ValueError):
            RuntimeNotice(
                severity=RuntimeSeverity.WARNING,
                code="connection_failed",
                source="",
                message="broken",
            )

    def test_projection_exposes_warning_as_lifecycle_event_without_terminal_status(self) -> None:
        """SSE projection keeps warning data intact and leaves terminal state alone."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            session = core.sessions.get("demo")
            release = Event()
            session.execution.start(lambda controller: release.wait(3))
            try:
                session.execution.attempt.warn(
                    "mcp.connection_failed",
                    "connection refused",
                    source="mcp",
                    details={"server": "broken"},
                )
                page = core.console_service.events("demo")
                history = core.console_service.event_page("demo")
            finally:
                release.set()
                self.assertTrue(session.execution.wait(3))

        projected = next(
            event for event in page["events"] if event["type"] == "runtime:warning"
        )
        self.assertEqual(projected["event"], "lifecycle")
        self.assertEqual(projected["type"], "runtime:warning")
        self.assertEqual(projected["data"]["severity"], "warning")
        self.assertEqual(projected["data"]["source"], "mcp")
        self.assertEqual(projected["data"]["details"], {"server": "broken"})
        historical = next(
            event for event in history["events"] if event["type"] == "runtime:warning"
        )
        self.assertEqual(historical["data"]["details"], {"server": "broken"})

    def test_run_graph_ignores_runtime_warning(self) -> None:
        """A warning must not alter run state, node state or node activity."""
        graph = RunGraph("session-1", "execution-1")
        apply_journal_event(
            graph,
            {"type": "execution_started", "timestamp": 1, "data": {}},
            cursor=1,
        )
        node = graph.ensure_node("coordinator")
        node.state = RunNodeState.RUNNING
        node.message = "working"
        apply_journal_event(
            graph,
            {
                "type": "runtime:warning",
                "timestamp": 2,
                "agent": "coordinator",
                "message": "MCP server broken failed to connect",
                "data": {
                    "severity": "warning",
                    "code": "connection_failed",
                    "source": "mcp",
                    "message": "MCP server broken failed to connect",
                    "details": {"server": "broken"},
                },
            },
            cursor=2,
        )

        self.assertEqual(graph.state, RunState.RUNNING)
        self.assertEqual(graph.event_cursor, 2)
        self.assertEqual(node.state, RunNodeState.RUNNING)
        self.assertEqual(node.message, "working")
        event = _run_graph_event(
            graph,
            {
                "type": "runtime:warning",
                "timestamp": 2,
                "agent": "coordinator",
                "message": "warning",
                "data": {"severity": "warning"},
            },
            sequence=2,
            previous_run_state=RunState.RUNNING,
            previous_node_state=RunNodeState.RUNNING,
        )
        self.assertIsNone(event["node_id"])
        self.assertEqual(event["type"], "run.activity")


if __name__ == "__main__":
    unittest.main()
