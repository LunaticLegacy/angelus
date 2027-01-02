"""Regression coverage for the shared mapper/router invariants (CR3-P1-05 / M1-26).

The whole-graph workflow validator and the incremental writer methods must
enforce one invariant set: a mapper names a known Agent with a supported mode,
and router targets are unique direct successors of their source.  An
incremental write therefore can never persist a blueprint that a later
``PUT /workflow`` would reject.
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from angelus.modules.console_module.console_state import (
    ConsoleDomainError,
    ConsoleState,
)


def _workflow_payload(state: ConsoleState) -> tuple[list[dict], list[dict], dict, dict]:
    """Return the whole-graph payload equivalent to the persisted blueprint.

    Args:
        state: Console state whose blueprint is projected for a workflow save.

    Returns:
        ``(nodes, edges, mappers, routers)`` exactly as ``PUT /workflow`` sends.
    """
    blueprint = state.blueprint()
    nodes: list[dict] = [{"id": "coordinator"}]
    for worker in blueprint.workers.values():
        nodes.append({"id": worker.name, "system_prompt": worker.system_prompt})
    edges = [
        {"source": edge.source, "target": edge.target}
        for edge in blueprint.connections
    ]
    return (
        nodes,
        edges,
        dict(blueprint.mappers),
        {name: list(targets) for name, targets in blueprint.routers.items()},
    )


class ConsoleRouterInvariantTests(unittest.TestCase):
    """The incremental router/mapper writes reuse the whole-graph validator."""

    def test_router_rejects_a_target_without_a_dependency_edge(self) -> None:
        """A router cannot select an Agent that is not a direct successor."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            with self.assertRaises(ConsoleDomainError):
                state.router("first", ["second"])
            self.assertEqual(state.blueprint().routers, {})

    def test_router_persists_unique_direct_successors(self) -> None:
        """A direct successor set is accepted and remains workflow-saveable."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            state.add_connection("first", "second")
            state.router("first", ["second"])
            self.assertEqual(state.blueprint().routers["first"], ["second"])
            state.workflow_candidate(*_workflow_payload(state))

    def test_router_rejects_duplicate_targets(self) -> None:
        """Repeated router targets fail exactly like the whole-graph path."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            state.add_connection("first", "second")
            with self.assertRaises(ConsoleDomainError):
                state.router("first", ["second", "second"])
            self.assertEqual(state.blueprint().routers, {})

    def test_router_rejects_non_array_targets(self) -> None:
        """A string target list cannot be iterated Agent by Agent."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            state.add_connection("first", "second")
            with self.assertRaises(ConsoleDomainError):
                state.router("first", "second")  # type: ignore[arg-type]
            with self.assertRaises(ConsoleDomainError):
                state.router("first", [["second"]])  # type: ignore[list-item]
            self.assertEqual(state.blueprint().routers, {})

    def test_remove_connection_prunes_the_router_target(self) -> None:
        """Removing an edge drops the router target the edge used to justify."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            state.add_connection("first", "second")
            state.router("first", ["second"])
            state.remove_connection("first", "second")
            self.assertEqual(state.blueprint().routers["first"], [])
            # The point of the fix: a later whole-graph save still validates.
            state.workflow_candidate(*_workflow_payload(state))

    def test_remove_connection_keeps_other_routers_intact(self) -> None:
        """Only the removed edge's source loses the target; peers keep theirs."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("first", "handle first")
            state.add_worker("second", "handle second")
            state.add_worker("shared", "handle shared")
            state.add_connection("first", "shared")
            state.add_connection("second", "shared")
            state.router("first", ["shared"])
            state.router("second", ["shared"])
            state.remove_connection("first", "shared")
            self.assertEqual(state.blueprint().routers["first"], [])
            self.assertEqual(state.blueprint().routers["second"], ["shared"])
            state.workflow_candidate(*_workflow_payload(state))

    def test_mapper_mode_enum_is_shared_with_the_workflow_validator(self) -> None:
        """The incremental mapper write rejects the same modes as the editor."""
        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            state.add_worker("worker", "handle work")
            with self.assertRaises(ConsoleDomainError):
                state.mapper("worker", "yaml")
            with self.assertRaises(ConsoleDomainError):
                state.mapper("missing", "json")
            self.assertEqual(state.blueprint().mappers, {})
            state.mapper("worker", "labelled")
            self.assertEqual(state.blueprint().mappers["worker"], "labelled")
            state.workflow_candidate(*_workflow_payload(state))


if __name__ == "__main__":
    unittest.main()
