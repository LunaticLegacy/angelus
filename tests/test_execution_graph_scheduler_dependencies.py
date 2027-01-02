"""Regression coverage for scheduler dependency accounting and lock scope.

Three defects are pinned here:

* **CR3-P1-01** — a router result was handed to ``_activate`` unfiltered and
  undeduplicated, so a name that is not a direct successor (or a repeated
  name) consumed dependency slots it did not own and activated a node whose
  predecessors had produced no output (``_build_input`` then raised
  ``KeyError`` out of ``run()``).
* **CR3-P1-02** — ``remaining_dependencies`` was a ``run()``-local snapshot
  that ``dynamic_add_connection`` / ``dynamic_remove_connection`` /
  ``dynamic_remove_agent`` never recomputed, and the ``_activate`` fallback
  used ``len(predecessors) - 1``, which over-counts whenever a predecessor
  finished before the node was registered.
* **R4-1** — user callables (a node mapper, a graph hook) were invoked while
  ``_topology_lock`` was held, contradicting the class' own lock contract.
"""

from __future__ import annotations

import threading
import time
import unittest

from llmfetcher.swarm_module.execution_graph import ExecutionGraph


class _CountingAgent:
    """Minimal graph node that records its inputs and can run extra work."""

    def __init__(self, name: str, work=None) -> None:
        self.name = name
        self.work = work
        self.messages: list[object] = []
        self.hooks: list[object] = []
        self.system_prompt = f"prompt for {name}"

    def add_hook(self, hook: object) -> None:
        self.hooks.append(hook)

    def run(self, message: object, **_kwargs: object) -> str:
        self.messages.append(message)
        if self.work is not None:
            self.work()
        return f"{self.name}:out"


def _lock_is_free(graph: ExecutionGraph, timeout: float = 2.0) -> bool:
    """Return whether another thread can take the graph topology lock.

    ``_topology_lock`` is an ``RLock`` owned by the thread that holds it, so a
    second thread acquiring it proves the owner is *not* holding it while the
    caller's callback runs.
    """
    outcome: list[bool] = []

    def probe() -> None:
        if graph._topology_lock.acquire(timeout=timeout):
            graph._topology_lock.release()
            outcome.append(True)
        else:
            outcome.append(False)

    worker = threading.Thread(target=probe, daemon=True)
    worker.start()
    worker.join(timeout + 1.0)
    return bool(outcome and outcome[0])


class RouterSelectionValidationTests(unittest.TestCase):
    """CR3-P1-01: router output is filtered to direct successors and deduped."""

    def test_router_naming_a_non_successor_does_not_steal_its_slot(self) -> None:
        graph = ExecutionGraph()
        agent_a = _CountingAgent("a")
        agent_b = _CountingAgent("b")
        graph.add_agent("coordinator", _CountingAgent("coordinator"))
        graph.add_agent("a", agent_a)
        graph.add_agent("b", agent_b)
        graph.add_connection("coordinator", "a")
        graph.add_connection("a", "b")
        # ``b`` is a grandchild of ``coordinator``, not a direct successor.
        graph.set_router("coordinator", lambda _output: ["a", "b"])

        outputs = graph.run("go")

        self.assertEqual({"coordinator", "a", "b"}, set(outputs))
        self.assertEqual(1, len(agent_b.messages))
        self.assertIn("a:out", str(agent_b.messages[0]))

    def test_router_repeating_a_successor_does_not_double_decrement(self) -> None:
        graph = ExecutionGraph()
        agent_a = _CountingAgent("a")
        graph.add_agent("coordinator", _CountingAgent("coordinator"))
        graph.add_agent("c", _CountingAgent("c"))
        graph.add_agent("a", agent_a)
        graph.add_connection("coordinator", "a")
        graph.add_connection("coordinator", "c")
        graph.add_connection("c", "a")
        # ``a`` has two predecessors; naming it twice must only consume one.
        graph.set_router("coordinator", lambda _output: ["a", "a", "c"])

        outputs = graph.run("go")

        self.assertEqual({"coordinator", "c", "a"}, set(outputs))
        self.assertEqual(1, len(agent_a.messages))
        self.assertIn("c:out", str(agent_a.messages[0]))

    def test_missing_predecessor_output_raises_a_contextual_error(self) -> None:
        graph = ExecutionGraph()
        graph.add_agent("a", _CountingAgent("a"))
        graph.add_agent("b", _CountingAgent("b"))
        graph.add_connection("a", "b")

        with self.assertRaises(ValueError) as caught:
            graph._build_input("b", "hello", {})

        message = str(caught.exception)
        self.assertIn("'b'", message)
        self.assertIn("'a'", message)


class DynamicTopologyDependencyTests(unittest.TestCase):
    """CR3-P1-02: mid-run topology edits keep the dependency counters honest."""

    def test_connection_added_mid_run_waits_for_the_new_source(self) -> None:
        graph = ExecutionGraph()
        edge_added = threading.Event()

        def source_work() -> None:
            graph.dynamic_add_connection("source", "target")
            edge_added.set()
            time.sleep(0.3)

        def fast_work() -> None:
            # Only complete after the new edge exists, so a scheduler that
            # kept the stale snapshot would activate ``target`` first.
            edge_added.wait(5.0)

        target = _CountingAgent("target")
        graph.add_agent("coordinator", _CountingAgent("coordinator"))
        graph.add_agent("fast", _CountingAgent("fast", fast_work))
        graph.add_agent("source", _CountingAgent("source", source_work))
        graph.add_agent("target", target)
        for source, sink in (
            ("coordinator", "fast"),
            ("coordinator", "source"),
            ("fast", "target"),
        ):
            graph.add_connection(source, sink)

        outputs = graph.run("go")

        self.assertEqual(
            {"coordinator", "fast", "source", "target"}, set(outputs)
        )
        self.assertEqual(1, len(target.messages))
        self.assertIn("fast:out", str(target.messages[0]))
        self.assertIn("source:out", str(target.messages[0]))

    def test_removed_agent_releases_its_dependents(self) -> None:
        graph = ExecutionGraph()

        def remove_worker() -> None:
            graph.dynamic_remove_agent("worker")

        graph.add_agent("coordinator", _CountingAgent("coordinator", remove_worker))
        graph.add_agent("worker", _CountingAgent("worker"))
        graph.add_agent("orphan", _CountingAgent("orphan"))
        graph.add_connection("coordinator", "worker")
        graph.add_connection("worker", "orphan")

        outputs = graph.run("go")

        self.assertNotIn("worker", outputs)
        self.assertIn("orphan", outputs)

    def test_removed_connection_releases_its_target(self) -> None:
        graph = ExecutionGraph()

        def drop_edge() -> None:
            graph.dynamic_remove_connection("worker", "orphan")

        graph.add_agent("coordinator", _CountingAgent("coordinator", drop_edge))
        graph.add_agent("worker", _CountingAgent("worker"))
        graph.add_agent("orphan", _CountingAgent("orphan"))
        graph.add_connection("coordinator", "worker")
        graph.add_connection("worker", "orphan")

        outputs = graph.run("go")

        self.assertIn("worker", outputs)
        self.assertIn("orphan", outputs)


class TopologyLockContractTests(unittest.TestCase):
    """R4-1: user callables never run while ``_topology_lock`` is held."""

    def test_node_mapper_runs_outside_the_topology_lock(self) -> None:
        graph = ExecutionGraph()
        probes: list[bool] = []

        def mapper(predecessor_outputs: dict[str, object]) -> str:
            probes.append(_lock_is_free(graph))
            return "mapped:" + ",".join(sorted(predecessor_outputs))

        graph.add_agent("a", _CountingAgent("a"))
        graph.add_agent("b", _CountingAgent("b"))
        graph.add_connection("a", "b")
        graph.set_mapper("b", mapper)

        graph.run("go")

        self.assertEqual([True], probes)

    def test_remove_agent_hook_runs_outside_the_topology_lock(self) -> None:
        graph = ExecutionGraph()
        probes: list[bool] = []

        def hook(event) -> None:
            if event.event_type == "dynamic:remove_agent":
                probes.append(_lock_is_free(graph))

        graph.add_hook(hook)
        graph.add_agent("worker", _CountingAgent("worker"))

        graph.dynamic_remove_agent("worker")

        self.assertEqual([True], probes)
