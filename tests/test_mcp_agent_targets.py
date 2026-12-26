"""MCP binding compatibility and Agent-specific tool materialization."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json

from angelus.core import AngelusCore
from angelus.modules.mcp_module import MCPToolError
from angelus.modules.mcp_module.records import MCPBinding, MCPCapabilities, MCPProbe


class MCPAgentTargetTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.core = AngelusCore(state_root=self.root)
        self.core.session_service.create("demo", "Demo")
        self.session = self.core.sessions.get("demo")
        self.session.console.add_worker("alpha", "")
        self.session.console.add_worker("beta", "")
        self.session.console.add_worker("gamma", "", origin="runtime", participation="task")
        self.service = self.core.mcp_service

    def server(self, name):
        server = self.service.create_server({"name": name, "transport": "stdio", "command": "echo"})
        self.service.store.set_probe(server.id, MCPProbe(ok=True, checked_at=0.0), MCPCapabilities())
        return server.id

    def test_old_worker_binding_covers_workflow_and_subagents(self):
        server = self.server("legacy")
        path = self.session.execution.root / "mcp-bindings.json"
        path.write_text(json.dumps({
            "schema_version": 1,
            "bindings": [{"server_id": server, "roles": ["worker"], "tools": []}],
        }))
        self.assertEqual(self.service.bindings("demo")[0].agent_ids, ())
        for participation in ("workflow", "task"):
            self.assertEqual(len(self.service.store.resolve(
                "demo", self.root, "worker", participation=participation,
            )), 1)
        self.assertEqual(self.service.store.resolve("demo", self.root, "coordinator"), ())

    def test_explicit_and_type_grants_materialize_distinct_tool_sets(self):
        server = self.server("specific")
        workflow = self.server("regular")
        self.service.replace_bindings("demo", [
            MCPBinding(server, ("subagent",), ("allowed",), agent_ids=("alpha",)),
            MCPBinding(workflow, ("workflow",), ()),
        ])

        def new_runtime(key, servers):
            tools = [
                SimpleNamespace(name=f"mcp.{item.record.name}.{name}", description="", schemas=[], handler=lambda: None)
                for item in servers for name in ("allowed", "other")
            ]
            return SimpleNamespace(bridge=SimpleNamespace(
                tools_for=lambda agent: tools, set_approval_handler=lambda f: None,
                set_sampling_handler=lambda f: None,
            ))

        with patch.object(self.service._runtimes, "ensure_ready", side_effect=new_runtime) as runtime:
            for agent, expected in (
                ("alpha", {"mcp.specific.allowed", "mcp.regular.allowed", "mcp.regular.other"}),
                ("beta", {"mcp.regular.allowed", "mcp.regular.other"}),
                ("gamma", {"mcp.specific.allowed"}),
                ("alpha", {"mcp.specific.allowed", "mcp.regular.allowed", "mcp.regular.other"}),
            ):
                self.assertEqual({tool.name for tool in self.service.tools(self.session, "worker", agent)}, expected)
        self.assertEqual(runtime.call_count, 3)
        self.assertTrue(self.session.runtime_agents_dirty)

    def test_revoke_and_reject_unknown_or_active_targets(self):
        server = self.server("guarded")
        grant = MCPBinding(server, (), (), agent_ids=("alpha",))
        self.service.replace_bindings("demo", [grant])
        with self.assertRaisesRegex(MCPToolError, "Unknown Agent"):
            self.service.replace_bindings("demo", [MCPBinding(server, (), (), agent_ids=("foreign",))])
        release = Event()
        self.session.execution.start(lambda controller: release.wait(3))
        try:
            with self.assertRaisesRegex(MCPToolError, "Stop the Session"):
                self.service.replace_bindings("demo", [])
            self.assertEqual(self.service.bindings("demo"), (grant,))
        finally:
            release.set()
            self.assertTrue(self.session.execution.wait(3))
        self.service.replace_bindings("demo", [])
        self.assertEqual(self.service.bindings("demo"), ())
