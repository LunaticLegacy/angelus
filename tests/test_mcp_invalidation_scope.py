"""Regression: MCP invalidation revokes only the transports it detached.

A-01: the slow half of an invalidation used to scan the runtime registry by
Session id *after* closing the old bridge, so a new bridge generation created
during that window was drained and closed while its cache entry stayed
reachable ("MCP bridge is closed" until the next invalidation), and a
parameterless ``invalidate()`` closed the whole registry while other Sessions
were still starting runtimes.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import patch

from angelus.core import AngelusCore
from angelus.modules.mcp_module import MCPToolBridge
from angelus.modules.mcp_module.records import (
    MCPBinding,
    MCPCapabilities,
    MCPProbe,
)
from angelus.modules.mcp_module.runtime import MCPRuntimeKey, MCPRuntimeState


async def _fake_ensure_client(self, server):
    """Stand in for a live MCP connection: no process and no socket is opened."""
    return object()


async def _fake_discover_tools(self, server, client):
    """Publish one deterministic tool per resolved server."""
    self._tools.append((
        f"mcp.{server.name}.echo",
        server.name,
        "echo",
        {"type": "object", "properties": {}},
        "echo",
    ))


class MCPInvalidationScopeTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.core = AngelusCore(state_root=self.root / "state")
        project = self.root / "project"
        project.mkdir()
        for session_id in ("demo", "other"):
            self.core.session_service.create(session_id, session_id.title(), project)
        self.service = self.core.mcp_service
        self.addCleanup(self.service.close)
        connector = patch.multiple(
            MCPToolBridge,
            _ensure_client=_fake_ensure_client,
            _discover_tools=_fake_discover_tools,
        )
        connector.start()
        self.addCleanup(connector.stop)

    def server(self, name):
        server = self.service.create_server({
            "name": name, "transport": "stdio", "command": "echo",
        })
        self.service.store.set_probe(
            server.id, MCPProbe(ok=True, checked_at=0.0), MCPCapabilities()
        )
        return server.id

    def bind(self, session_id, server_id):
        self.service.replace_bindings(
            session_id, [MCPBinding(server_id, ("coordinator",), ())]
        )

    def materialize(self, session_id):
        """Materialize one Session's MCP tools and return the Session."""
        session = self.core.sessions.get(session_id)
        self.assertTrue(self.service.tools(session, "coordinator", "coordinator"))
        return session

    @staticmethod
    def delay_close(bridge, entered, gate):
        """Make one transport's close block until ``gate`` is set."""
        original = bridge.close

        def delayed(*, timeout: float = 5.0):
            entered.set()
            gate.wait(10)
            original(timeout=timeout)

        bridge.close = delayed

    def runtime_for(self, key):
        return self.service._runtimes._runtimes[MCPRuntimeKey(key[0], key[1])]

    def test_session_invalidation_keeps_a_bridge_created_while_the_old_one_closes(self):
        """A new fingerprint generation survives the old invalidation's close."""
        server_id = self.server("alpha")
        self.bind("demo", server_id)
        self.materialize("demo")
        first_key, first_bridge = next(iter(self.service._bridges.items()))
        entered, gate = Event(), Event()
        self.delay_close(first_bridge, entered, gate)
        invalidator = Thread(target=self.service.invalidate, args=("demo",))
        invalidator.start()
        try:
            self.assertTrue(entered.wait(10), "the old close never started")
            # New generation: set_probe moves updated_at, which is part of the
            # resolved fingerprint, so this Session needs a different bridge.
            self.service.store.set_probe(
                server_id, MCPProbe(ok=True, checked_at=1.0), MCPCapabilities()
            )
            self.materialize("demo")
        finally:
            gate.set()
            invalidator.join(10)
        self.assertFalse(invalidator.is_alive())

        self.assertNotIn(first_key, self.service._bridges)
        self.assertNotIn(
            MCPRuntimeKey(first_key[0], first_key[1]),
            self.service._runtimes._runtimes,
        )
        new_key, new_bridge = next(iter(self.service._bridges.items()))
        self.assertNotEqual(new_key, first_key)
        runtime = self.runtime_for(new_key)
        self.assertIs(runtime.bridge, new_bridge)
        self.assertIs(runtime.state, MCPRuntimeState.READY)
        with runtime.lease() as leased:
            self.assertIs(leased, new_bridge)
        self.materialize("demo")

    def test_server_catalog_edits_only_revoke_bridges_that_resolved_that_server(self):
        """A catalog edit no longer closes every Session's healthy transport."""
        demo_server = self.server("alpha")
        other_server = self.server("beta")
        self.bind("demo", demo_server)
        self.bind("other", other_server)
        self.materialize("demo")
        other_session = self.materialize("other")
        other_key = next(key for key in self.service._bridges if key[0] == "other")
        other_bridge = self.service._bridges[other_key]

        self.service.replace_server(demo_server, {
            "name": "alpha", "transport": "stdio", "command": "echo",
        })
        # create_server used to invalidate every cached bridge in the process.
        self.service.create_server({
            "name": "gamma", "transport": "stdio", "command": "echo",
        })

        self.assertEqual(list(self.service._bridges), [other_key])
        self.assertIs(self.service._bridges[other_key], other_bridge)
        runtime = self.runtime_for(other_key)
        self.assertIs(runtime.state, MCPRuntimeState.READY)
        with runtime.lease() as leased:
            self.assertIs(leased, other_bridge)
        self.assertTrue(
            self.service.tools(other_session, "coordinator", "coordinator")
        )

    def test_global_invalidation_only_closes_the_runtimes_it_detached(self):
        """The slow close of a global invalidation spares runtimes started after it."""
        demo_server = self.server("alpha")
        other_server = self.server("beta")
        self.bind("demo", demo_server)
        self.bind("other", other_server)
        self.materialize("demo")
        other_session = self.materialize("other")
        entered, gate = Event(), Event()
        for bridge in self.service._bridges.values():
            self.delay_close(bridge, entered, gate)
        invalidator = Thread(target=self.service.invalidate)
        invalidator.start()
        try:
            self.assertTrue(entered.wait(10), "the old close never started")
            # The registry was emptied by the detach, so this materializes a
            # brand new runtime for a Session whose bridge is still closing.
            self.materialize("other")
        finally:
            gate.set()
            invalidator.join(10)
        self.assertFalse(invalidator.is_alive())

        other_key = next(key for key in self.service._bridges if key[0] == "other")
        bridge = self.service._bridges[other_key]
        runtime = self.runtime_for(other_key)
        self.assertIs(runtime.bridge, bridge)
        self.assertIs(runtime.state, MCPRuntimeState.READY)
        with runtime.lease() as leased:
            self.assertIs(leased, bridge)
        self.assertTrue(
            self.service.tools(other_session, "coordinator", "coordinator")
        )


if __name__ == "__main__":
    import unittest

    unittest.main()
