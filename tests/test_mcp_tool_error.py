"""Regression: MCP connection failures must raise MCPToolError, never NameError."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from angelus.core import AngelusCore
from angelus.modules.mcp_module import MCPToolError
from angelus.modules.mcp_module.records import MCPBinding, MCPCapabilities, MCPProbe


class MCPToolErrorTests(unittest.TestCase):
    def test_failed_mcp_connection_raises_mcp_tool_error(self) -> None:
        """A bound server that cannot start must surface MCPToolError (was NameError)."""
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
            with self.assertRaises(MCPToolError) as caught:
                service.tools(core.sessions.get("demo"), "coordinator", "coordinator")
            self.assertIn("connecting_mcp failed", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
