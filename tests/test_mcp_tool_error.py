"""Regression: MCP connection failures degrade to warnings without blocking runs."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
import unittest

from angelus.core import AngelusCore
from angelus.modules.mcp_module import MCPToolBridge, MCPToolError
from angelus.modules.mcp_module.records import (
    MCPBinding,
    MCPCapabilities,
    MCPProbe,
    MCPResolvedServer,
)


class MCPConnectionDegradationTests(unittest.TestCase):
    def test_failed_mcp_connection_returns_no_tools_and_records_warning(self) -> None:
        """A bound server that cannot start is skipped and leaves a warning."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            core = AngelusCore(state_root=root / "state")
            project = root / "project"
            project.mkdir()
            core.session_service.create("demo", "Demo", project)
            service = core.mcp_service
            server = service.create_server({
                "name": "broken",
                "transport": "stdio",
                "command": "/nonexistent-angelus-mcp-binary",
                "args": [],
                "env": {},
                "headers": {},
                "bearer_token": "",
            })
            service.store.set_probe(
                server.id, MCPProbe(ok=True, checked_at=0.0), MCPCapabilities(tools=()),
            )
            service.replace_bindings(
                "demo",
                [MCPBinding(server_id=server.id, roles=("coordinator",), tools=())],
            )
            session = core.sessions.get("demo")
            release = Event()
            session.execution.start(lambda controller: release.wait(3))
            try:
                self.assertEqual(
                    service.tools(session, "coordinator", "coordinator"), []
                )
                events = list(session.execution.attempt.journal.events())
                warnings = [
                    event for event in events if event.get("type") == "runtime:warning"
                ]
                self.assertEqual(len(warnings), 1)
                data = warnings[0]["data"]
                self.assertEqual(data["severity"], "warning")
                self.assertEqual(data["source"], "mcp")
                self.assertEqual(data["code"], "connection_failed")
                self.assertEqual(data["details"]["server"], "broken")
                self.assertEqual(data["details"]["transport"], "stdio")
                self.assertIn("FileNotFoundError", data["message"])
            finally:
                release.set()
                self.assertTrue(session.execution.wait(3))

    def test_coordinator_builds_when_bound_mcp_server_cannot_connect(self) -> None:
        """Coordinator materialization continues with the remaining native tools."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "test-model",
                "api_url": "", "api_key": "secret",
            })
            profile = core.settings_service.session_profile("demo")["effective"]
            profile["connector_id"] = connector.id
            core.settings_service.replace_session_profile("demo", profile)
            service = core.mcp_service
            server = service.create_server({
                "name": "broken",
                "transport": "stdio",
                "command": "/nonexistent-angelus-mcp-binary",
                "args": [],
                "env": {},
                "headers": {},
                "bearer_token": "",
            })
            service.store.set_probe(
                server.id, MCPProbe(ok=True, checked_at=0.0), MCPCapabilities(tools=()),
            )
            service.replace_bindings(
                "demo",
                [MCPBinding(server_id=server.id, roles=("coordinator",), tools=())],
            )
            with patch(
                "angelus.modules.application_module.session_service.create_agent",
                return_value=object(),
            ) as factory:
                core.session_service.ensure_coordinator("demo")
            self.assertEqual(factory.call_count, 1)
            tools = factory.call_args.args[1]
            self.assertTrue(tools)
            self.assertFalse(any(tool.name.startswith("mcp.") for tool in tools))
            session = core.sessions.get("demo")
            release = Event()
            session.execution.start(lambda controller: release.wait(3))
            try:
                service.report_warnings(session, "coordinator", "coordinator")
                events = list(session.execution.attempt.journal.events())
                self.assertTrue(any(
                    event.get("type") == "runtime:warning" for event in events
                ))
            finally:
                release.set()
                self.assertTrue(session.execution.wait(3))

    def test_bridge_keeps_healthy_tools_when_peer_fails(self) -> None:
        """One unreachable server must not discard healthy peers' discovered tools."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            service = core.mcp_service
            good = service.create_server({
                "name": "good", "transport": "stdio", "command": "echo",
            })
            broken = service.create_server({
                "name": "broken", "transport": "stdio", "command": "echo",
            })
            resolved = []
            for server_id in (good.id, broken.id):
                stored = service.store.get_internal(server_id)
                resolved.append(MCPResolvedServer(
                    record=stored.record,
                    secrets=stored.secrets,
                    tool_allowlist=(),
                    project_root="",
                ))
            bridge = MCPToolBridge(resolved)

            async def fake_open(server):
                if server.name == "broken":
                    raise MCPToolError("connection refused")
                return object()

            async def fake_discover(server, client):
                bridge._tools.append((
                    f"mcp.{server.name}.echo",
                    server.name,
                    "echo",
                    {"type": "object", "properties": {}},
                    "echo",
                ))

            try:
                with patch.object(bridge, "_open_client", side_effect=fake_open), \
                        patch.object(bridge, "_discover_tools", side_effect=fake_discover):
                    tools = bridge.start()
                self.assertEqual([tool.name for tool in tools], ["mcp.good.echo"])
                self.assertEqual(
                    [(warning.server, warning.code) for warning in bridge.warnings],
                    [("broken", "connection_failed")],
                )
                self.assertIn("connection refused", bridge.warnings[0].message)
            finally:
                bridge.close()


if __name__ == "__main__":
    unittest.main()
