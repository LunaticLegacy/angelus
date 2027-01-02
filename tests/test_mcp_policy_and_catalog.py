"""Regression coverage for the MCP profile gate and catalog name uniqueness.

Two invariants are pinned here:

* CR3-P1-09 — a Session whose profile does not grant the ``mcp`` category gets
  no MCP tool, whatever its bindings say.
* CR3-P1-10 — renaming a server onto an existing name is rejected before
  anything is published, and one broken or duplicate catalog entry can never
  make the whole MCP catalog unreadable.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

from angelus.api.mcp import _call
from angelus.core import AngelusCore
from angelus.modules.mcp_module import MCPToolError
from angelus.modules.mcp_module.records import (
    MCPBinding,
    MCPCapabilities,
    MCPProbe,
)
from angelus.modules.mcp_module.service import MCPToolProvider
from angelus.modules.tool_module import ToolPolicy


class MCPToolPolicyGateTests(TestCase):
    """CR3-P1-09: ``MCPToolProvider.materialize`` must consult the Session policy."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.core = AngelusCore(state_root=self.root)
        self.core.session_service.create("demo", "Demo")
        self.session = self.core.sessions.get("demo")
        self.service = self.core.mcp_service
        server = self.service.create_server(
            {"name": "echo", "transport": "stdio", "command": "echo"}
        )
        self.service.store.set_probe(
            server.id, MCPProbe(ok=True, checked_at=0.0), MCPCapabilities()
        )
        self.service.replace_bindings(
            "demo", [MCPBinding(server.id, ("coordinator",), ())]
        )
        self.provider = MCPToolProvider(self.service)

    def policy(self, *, mcp: bool) -> ToolPolicy:
        """Build the profile policy a Session would materialize with."""
        return ToolPolicy.from_profile(
            {
                "categories": {"shell": True, "mcp": mcp},
                "tools": {"shell": True, "mcp": mcp},
            }
        )

    def discovered(self):
        """Patch the runtime so its bridge discovers one MCP tool."""

        def new_runtime(key, servers):
            tools = [
                SimpleNamespace(
                    name=f"mcp.{item.record.name}.{name}",
                    description="",
                    schemas=[],
                    handler=lambda: None,
                )
                for item in servers
                for name in ("allowed", "other")
            ]
            return SimpleNamespace(
                bridge=SimpleNamespace(
                    tools_for=lambda agent: tools,
                    set_approval_handler=lambda f: None,
                    set_sampling_handler=lambda f: None,
                )
            )

        return patch.object(
            self.service._runtimes, "ensure_ready", side_effect=new_runtime
        )

    def test_ungranted_mcp_category_reaches_no_transport(self):
        """A Session without the ``mcp`` grant never opens an MCP transport."""
        never = patch.object(
            self.service,
            "tools",
            side_effect=AssertionError("MCP transport must not be touched"),
        )
        with never:
            tools = self.provider.materialize(
                self.session, self.policy(mcp=False), "coordinator"
            )
        self.assertEqual(tools, [])

    def test_granted_mcp_category_materializes_bound_tools(self):
        """The default grant still materializes every bound MCP tool."""
        with self.discovered():
            tools = self.provider.materialize(
                self.session, self.policy(mcp=True), "coordinator"
            )
        self.assertEqual(
            [tool.name for tool in tools], ["mcp.echo.allowed", "mcp.echo.other"]
        )

    def test_registry_materialization_drops_mcp_tools_without_the_grant(self):
        """The registry path honors the same gate as a direct provider call."""
        never = patch.object(
            self.service,
            "tools",
            side_effect=AssertionError("MCP transport must not be touched"),
        )
        with never:
            tools = self.core.tool_registry.materialize(
                self.session, self.policy(mcp=False), "coordinator"
            )
        self.assertFalse(any(tool.name.startswith("mcp.") for tool in tools))

    def test_default_profile_keeps_mcp_authorized(self):
        """The shipped default profile still grants the MCP category."""
        profile = self.core.run_profiles.effective("demo")
        policy = ToolPolicy.from_profile(profile.get("tool_permissions"))
        self.assertIn("mcp", policy.categories)


class MCPCatalogUniquenessTests(TestCase):
    """CR3-P1-10: name collisions are rejected and never brick the catalog."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.core = AngelusCore(state_root=self.root)
        self.core.session_service.create("demo", "Demo")
        self.service = self.core.mcp_service
        self.store = self.service.store
        self.alpha = self.store.create(
            {"name": "alpha", "transport": "stdio", "command": "echo"}
        ).id
        self.beta = self.store.create(
            {"name": "beta", "transport": "stdio", "command": "echo"}
        ).id

    def test_replace_rejects_a_name_another_server_owns(self):
        """Renaming onto an existing name fails instead of corrupting the catalog."""
        with self.assertRaisesRegex(MCPToolError, "name already exists"):
            self.service.replace_server(
                self.beta, {"name": "alpha", "transport": "stdio", "command": "echo"}
            )
        self.assertEqual([item.name for item in self.store.list()], ["alpha", "beta"])

    def test_name_conflict_surfaces_as_a_client_error(self):
        """The HTTP boundary reports the conflict as a 422, not a 500."""
        with self.assertRaises(HTTPException) as caught:
            _call(
                lambda: self.service.replace_server(
                    self.beta,
                    {"name": "alpha", "transport": "stdio", "command": "echo"},
                )
            )
        self.assertEqual(caught.exception.status_code, 422)
        self.assertIn("name already exists", str(caught.exception.detail))

    def test_replace_keeps_its_own_name(self):
        """A rename onto itself is not a collision with the record being replaced."""
        updated = self.service.replace_server(
            self.alpha,
            {
                "name": "alpha",
                "transport": "stdio",
                "command": "echo",
                "args": ["--flag"],
            },
        )
        self.assertEqual(updated.name, "alpha")
        self.assertEqual(updated.args, ("--flag",))
        self.assertEqual([item.name for item in self.store.list()], ["alpha", "beta"])

    def test_one_bad_entry_does_not_hide_healthy_servers(self):
        """A duplicate name and an unreadable entry are skipped, not fatal."""
        path = self.root / "settings" / "mcp-servers.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        duplicate = dict(document["servers"][0], id="duplicate1")
        unreadable = dict(document["servers"][1], id="unreadable1", name="ghost", transport=7)
        document["servers"] = [*document["servers"], duplicate, unreadable]
        path.write_text(json.dumps(document), encoding="utf-8")

        self.assertEqual([item.name for item in self.service.list_servers()], ["alpha", "beta"])
        self.assertEqual(self.store.get_internal(self.alpha).record.name, "alpha")
        self.assertEqual(self.store.get_internal(self.beta).record.name, "beta")

    def test_a_catalog_written_before_the_collision_check_still_repairs(self):
        """The write path heals a duplicated catalog instead of re-publishing it."""
        path = self.root / "settings" / "mcp-servers.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        duplicate = dict(document["servers"][0], id="duplicate1")
        document["servers"] = [*document["servers"], duplicate]
        path.write_text(json.dumps(document), encoding="utf-8")

        self.service.replace_server(
            self.beta, {"name": "gamma", "transport": "stdio", "command": "echo"}
        )
        names = [item.name for item in self.service.list_servers()]
        self.assertEqual(names, ["alpha", "gamma"])
