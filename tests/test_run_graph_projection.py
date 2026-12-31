from __future__ import annotations

from trace_fixtures import write_facts
import json
import hashlib
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from angelus.modules.run_graph_module import RunGraphProjector, compact_checkpoint_snapshot
from angelus.modules.run_graph_module import projection as projection_module
from angelus.modules.run_graph_module.models import RunGraph
from angelus.modules.run_graph_module.reducer import apply_journal_event
from llmfetcher.swarm_module.snapshots import (
    GraphNodeState,
    GraphNodeView,
    SwarmViewSnapshot,
)


class RunGraphProjectionTests(unittest.TestCase):
    def test_projects_checkpoint_and_journal_into_normalized_states(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = root / "executions" / "run-1"
            (attempt / "run-graph").mkdir(parents=True)
            checkpoint = {
                "schema_version": 1, "kind": "angelus.run-graph", "session_id": "session-1",
                "execution_id": "run-1", "attempt": 2, "state": "running",
                "nodes": [{"id": "coordinator", "kind": "agent", "origin": "blueprint", "parent_id": None, "state": "running", "task_id": None, "plan_task_id": None, "message": "", "error": None, "reason": None, "updated_at": 10}],
                "edges": [], "event_cursor": 1, "started_at": 10, "finished_at": None,
                "error": None, "stop_reason": None, "checkpoint": None,
            }
            encoded = json.dumps(checkpoint, ensure_ascii=False, indent=2, sort_keys=True).encode()
            (attempt / "run-graph" / "checkpoint.json").write_bytes(encoded)
            (attempt / "execution-manifest.json").write_text(json.dumps({
                "execution_id": "run-1", "attempt": 2, "state": "failed",
                "started_at": 10, "finished_at": 20, "error": "root failed",
                "checkpoint": {"run_graph": {"path": "run-graph/checkpoint.json", "sha256": hashlib.sha256(encoded).hexdigest()}},
            }), encoding="utf-8")
            events = [
                {"type": "execution_started", "timestamp": 10, "data": {}},
                {"type": "agent:failed", "timestamp": 15, "agent": "worker", "message": "tool failed", "data": {"task_id": "task-1", "error": "bad schema"}},
                {"type": "execution_failed", "timestamp": 20, "data": {"error": "root failed"}},
            ]
            write_facts(attempt / "execution.events.ndjson", events)

            result = RunGraphProjector().project("session-1", root)

        self.assertEqual(result["kind"], "angelus.run-graph")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["event_cursor"], 3)
        nodes = {node["id"]: node for node in result["nodes"]}
        self.assertEqual(nodes["worker"]["state"], "failed")
        self.assertEqual(nodes["worker"]["error"], "bad schema")

    def test_live_snapshot_overlays_latest_attempt_without_changing_history_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = RunGraphProjector().project(
                "session-1", Path(temporary),
                live_snapshot=SwarmViewSnapshot(
                    nodes=(GraphNodeView("coordinator", "agent", False, None),),
                    edges=(),
                    max_concurrency_agents=3,
                    assignments={},
                    task_states={},
                    node_states={
                        "coordinator": GraphNodeState(
                            state="running", message="Round 1", updated_at=12
                        )
                    },
                ),
                live_status={"execution_id": "live-1", "attempt": 1, "state": "running", "started_at": 10},
            )

        self.assertEqual(result["execution_id"], "live-1")
        self.assertEqual(result["state"], "running")
        self.assertEqual(result["nodes"][0]["state"], "running")

    def test_recovery_requires_verified_run_graph_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = root / "executions" / "run-1"
            (attempt / "run-graph").mkdir(parents=True)
            payload = {
                "schema_version": 1, "kind": "angelus.run-graph", "session_id": "session-1",
                "execution_id": "run-1", "attempt": 1, "state": "interrupted",
                "nodes": [], "edges": [], "event_cursor": 1, "started_at": 10,
                "finished_at": 20, "error": "shutdown", "stop_reason": None, "checkpoint": None,
            }
            encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode()
            (attempt / "run-graph" / "checkpoint.json").write_bytes(encoded)
            (attempt / "execution-manifest.json").write_text(json.dumps({
                "execution_id": "run-1", "attempt": 1, "state": "interrupted",
                "checkpoint": {
                    "generation": "checkpoint", "run_graph": {
                        "path": "run-graph/checkpoint.json",
                        "sha256": hashlib.sha256(encoded).hexdigest(),
                    },
                    "recovery": {"schema_version": 1, "strategy": "new_attempt"},
                },
            }), encoding="utf-8")
            write_facts(attempt / 'execution.events.ndjson', [{'type':'execution_started','data':{'message':'original request'}}])

            recovered = RunGraphProjector().recovery_checkpoint(root, "run-1")

        self.assertEqual(recovered["source_execution_id"], "run-1")
        self.assertEqual(recovered["initial_message"], "original request")

    def test_events_are_standardized_without_the_raw_journal_envelope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = root / "executions" / "run-1"
            attempt.mkdir(parents=True)
            (attempt / "execution-manifest.json").write_text(json.dumps({"execution_id": "run-1", "attempt": 1}), encoding="utf-8")
            write_facts(attempt / 'execution.events.ndjson', [
                {'type':'execution_started','timestamp':1,'data':{}},
                {'type':'agent:failed','timestamp':2,'agent':'worker','message':'bad schema','data':{'error':'bad schema'}},
            ])

            page = RunGraphProjector().events("session-1", root)

        self.assertEqual(page["events"][0]["kind"], "angelus.run-graph-event")
        self.assertEqual(page["events"][0]["type"], "run.state_changed")
        self.assertEqual(page["events"][1]["type"], "node.state_changed")
        self.assertNotIn("timestamp", page["events"][1])


class RunGraphCheckpointReplayTests(unittest.TestCase):
    """Bounded replay must resume from the checkpoint cursor exactly.

    A checkpoint snapshot carries the ``event_cursor`` of the last fact folded
    into it.  Replay may skip that many valid journal lines and reduce the tail,
    but must never seek by the checkpoint's byte ``event_offset``: facts appended
    between the snapshot and the commit line would then be silently dropped,
    under-counting the cursor and losing node activity.
    """

    def _write_attempt(self, root: Path, events: list[dict[str, object]], *, checkpoint: dict[str, object] | None, execution_id: str = "run-1") -> Path:
        attempt = root / "executions" / execution_id
        (attempt / "run-graph").mkdir(parents=True, exist_ok=True)
        write_facts(attempt / 'execution.events.ndjson', events)
        manifest: dict[str, object] = {"execution_id": execution_id, "attempt": 1, "state": "failed"}
        if checkpoint is not None:
            encoded = json.dumps(checkpoint, ensure_ascii=False, indent=2, sort_keys=True).encode()
            (attempt / "run-graph" / "checkpoint.json").write_bytes(encoded)
            manifest["checkpoint"] = {
                "run_graph": {"path": "run-graph/checkpoint.json", "sha256": hashlib.sha256(encoded).hexdigest()},
            }
        (attempt / "execution-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return attempt

    def _reference(self, events: list[dict[str, object]], execution_id: str = "run-1") -> dict[str, object]:
        graph = RunGraph(session_id="session-1", execution_id=execution_id, attempt=1)
        for cursor, event in enumerate(events, start=1):
            apply_journal_event(graph, event, cursor=cursor)
        return graph.to_json()

    @staticmethod
    def _facts() -> list[dict[str, object]]:
        # Facts 3 and 4 are appended after the snapshot (cursor 2) but before the
        # checkpoint commit line (5); byte-offset seeking would skip them.
        return [
            {"type": "execution_started", "timestamp": 10, "data": {}},
            {"type": "task:dispatched", "timestamp": 11, "agent": "worker", "data": {"task_id": "t1"}},
            {"type": "agent:failed", "timestamp": 12, "agent": "worker", "message": "bad schema", "data": {"task_id": "t1", "error": "bad schema"}},
            {"type": "agent:retry", "timestamp": 13, "agent": "worker", "data": {"task_id": "t1"}},
            {"type": "checkpoint_committed", "timestamp": 14, "data": {"run_graph": {"path": "run-graph/checkpoint.json"}}},
            {"type": "agent:completed", "timestamp": 15, "agent": "worker", "data": {"task_id": "t1"}},
        ]

    def test_project_resumes_tail_from_cursor_without_skipping_interleaved_facts(self) -> None:
        events = self._facts()
        snapshot = self._reference(events[:2])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._write_attempt(root, events, checkpoint=snapshot)
            result = RunGraphProjector().project("session-1", root)
            reference = self._reference(events)

        self.assertEqual(reference["event_cursor"], result["event_cursor"])
        self.assertEqual(6, result["event_cursor"])
        nodes = {node["id"]: node for node in result["nodes"]}
        self.assertEqual("succeeded", nodes["worker"]["state"])
        self.assertIsNotNone(result["checkpoint"])

    def test_events_replays_from_start_when_cursor_precedes_checkpoint(self) -> None:
        events = self._facts()
        snapshot = self._reference(events[:2])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._write_attempt(root, events, checkpoint=snapshot)
            projector = RunGraphProjector()
            full = projector.events("session-1", root, cursor=0, limit=100)
            tail = projector.events("session-1", root, cursor=2, limit=100)

        self.assertEqual([1, 2, 3, 4, 5, 6], [event["sequence"] for event in full["events"]])
        self.assertFalse(full["has_more"])
        self.assertEqual(6, full["next_cursor"])
        # Resuming at the checkpoint must still surface every fact after it.
        self.assertEqual([3, 4, 5, 6], [event["sequence"] for event in tail["events"]])

    def test_journal_reader_seeks_checkpointed_seq_without_decoding_prefix(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'executions'/'run-1'/'execution.events.ndjson'
            write_facts(path,[{'type':'skipped'},{'type':'skipped'},{'type':'kept'}])
            kept=list(RunGraphProjector._events(path,skip_lines=2))
            self.assertEqual(['kept'],[event['type'] for event in kept])
            self.assertEqual([3],[event['seq'] for event in kept])

    def test_omitted_tasks_are_rebuilt_from_trace_v2_before_tail_replay(self) -> None:
        events = [
            {"type": "execution_started", "timestamp": 10, "data": {"message": "run this"}},
            {"type": "task:dispatched", "timestamp": 11, "agent": "worker", "data": {
                "task_id": "t1",
                "task": {"id": "t1", "agent": "worker", "state": "running", "title": "work"},
            }},
            {"type": "task:reported", "timestamp": 12, "agent": "worker", "data": {
                "task_id": "t1", "status": "completed", "report": {"summary": "ok"},
            }},
            {"type": "task:finalized", "timestamp": 13, "agent": "worker", "data": {
                "task_id": "t1", "state": "completed",
            }},
            {"type": "checkpoint_committed", "timestamp": 14, "data": {}},
        ]
        snapshot = self._reference(events[:3])
        snapshot["tasks"] = []
        snapshot["tasks_omitted"] = True
        snapshot["checkpoint"] = None
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = self._write_attempt(root, events, checkpoint=snapshot)
            manifest = json.loads((attempt / "execution-manifest.json").read_text(encoding="utf-8"))
            manifest["checkpoint"]["recovery"] = {"schema_version": 1, "strategy": "new_attempt"}
            (attempt / "execution-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            projector = RunGraphProjector()
            result = projector.project("session-1", root)
            recovery = projector.recovery_checkpoint(root)
            recovery_reference = self._reference(events[:3])

        reference = self._reference(events)
        self.assertEqual(result["tasks"], reference["tasks"])
        self.assertEqual(result["event_cursor"], len(events))
        self.assertEqual(recovery["run_graph"]["tasks"], recovery_reference["tasks"])
        self.assertNotIn("tasks_omitted", recovery["run_graph"])

    def test_omitted_tasks_without_trace_v2_fail_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = root / "executions" / "run-1"
            (attempt / "run-graph").mkdir(parents=True)
            snapshot = {
                "schema_version": 1, "kind": "angelus.run-graph", "session_id": "session-1",
                "execution_id": "run-1", "attempt": 1, "state": "failed",
                "nodes": [], "edges": [], "tasks": [], "tasks_omitted": True,
                "event_cursor": 1, "checkpoint": None,
            }
            encoded = json.dumps(snapshot).encode("utf-8")
            (attempt / "run-graph" / "checkpoint.json").write_bytes(encoded)
            (attempt / "execution-manifest.json").write_text(json.dumps({
                "execution_id": "run-1", "attempt": 1, "state": "failed",
                "checkpoint": {"run_graph": {
                    "path": "run-graph/checkpoint.json",
                    "sha256": hashlib.sha256(encoded).hexdigest(),
                }},
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "cannot reconstruct omitted run-graph tasks from Trace v2"):
                RunGraphProjector().project("session-1", root)


class RunGraphIncrementalPollingTests(unittest.TestCase):
    """Polling with the cursor a previous page returned must stay incremental.

    A live SSE reader calls ``events`` once per tick per connection with the
    ``next_cursor`` it was handed, so the projector must continue the reduction
    instead of re-reading the checkpoint and replaying every consumed fact.  The
    shortcut is memoization only: any other cursor, or a rewritten checkpoint,
    falls back to the full replay and must produce byte-identical pages.
    """

    @staticmethod
    def _facts() -> list[dict[str, object]]:
        facts: list[dict[str, object]] = [
            {"type": "execution_started", "timestamp": 1, "data": {"message": "run this"}},
        ]
        for index in range(1, 7):
            agent = f"worker-{index % 3}"
            facts.append({"type": "task:dispatched", "timestamp": 10 + index, "agent": agent, "data": {
                "task_id": f"t{index}",
                "task": {"id": f"t{index}", "agent": agent, "state": "running", "title": f"work {index}"},
            }})
            facts.append({"type": "agent:start", "timestamp": 20 + index, "agent": agent, "data": {"task_id": f"t{index}"}})
            facts.append({"type": "task:reported", "timestamp": 30 + index, "agent": agent, "data": {
                "task_id": f"t{index}", "status": "completed", "report": {"summary": f"done {index}"},
            }})
            facts.append({"type": "agent:completed", "timestamp": 40 + index, "agent": agent, "data": {"task_id": f"t{index}"}})
        facts.append({"type": "execution_completed", "timestamp": 99, "data": {}})
        return facts

    @staticmethod
    def _snapshot(events: list[dict[str, object]], through: int) -> dict[str, object]:
        graph = RunGraph(session_id="session-1", execution_id="run-1", attempt=1)
        for cursor, event in enumerate(events[:through], start=1):
            apply_journal_event(graph, event, cursor=cursor)
        # Omitted tasks force the Trace v2 reconstruction, which is the most
        # expensive part of a checkpointed replay.
        return compact_checkpoint_snapshot(graph.to_json())

    def _write_attempt(self, root: Path, events: list[dict[str, object]], *, checkpoint: dict[str, object] | None) -> Path:
        attempt = root / "executions" / "run-1"
        (attempt / "run-graph").mkdir(parents=True, exist_ok=True)
        write_facts(attempt / "execution.events.ndjson", events)
        manifest: dict[str, object] = {"execution_id": "run-1", "attempt": 1, "state": "running"}
        if checkpoint is not None:
            encoded = json.dumps(checkpoint, ensure_ascii=False, indent=2, sort_keys=True).encode()
            (attempt / "run-graph" / "checkpoint.json").write_bytes(encoded)
            manifest["checkpoint"] = {
                "run_graph": {"path": "run-graph/checkpoint.json", "sha256": hashlib.sha256(encoded).hexdigest()},
            }
        (attempt / "execution-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return attempt

    @staticmethod
    def _clear_caches() -> None:
        with projection_module._cache_lock:
            projection_module._PROJECTIONS.clear()
            projection_module._CHECKPOINT_PAYLOADS.clear()

    def _pages(self, root: Path, *, start: int = 0, limit: int = 5, cold: bool = False) -> list[dict[str, object]]:
        """Drain every page from ``start``; ``cold`` forces the full replay path."""
        projector = RunGraphProjector()
        pages: list[dict[str, object]] = []
        cursor = start
        while True:
            if cold:
                self._clear_caches()
            page = projector.events("session-1", root, cursor=cursor, limit=limit)
            pages.append(page)
            if not page["has_more"]:
                return pages
            cursor = page["next_cursor"]

    def test_resumed_poll_skips_checkpoint_read_and_journal_prefix(self) -> None:
        events = self._facts()
        snapshot = self._snapshot(events, 4)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._write_attempt(root, events, checkpoint=snapshot)
            self._clear_caches()
            original_events = RunGraphProjector._events
            original_prefix = RunGraphProjector._replay_prefix
            reads: list[tuple[int, int]] = []
            prefixes: list[int] = []

            def counting_events(path, skip_lines=0):
                rows = list(original_events(path, skip_lines))
                reads.append((skip_lines, len(rows)))
                return iter(rows)

            def counting_prefix(self, graph, attempt_root, manifest):
                prefixes.append(1)
                return original_prefix(self, graph, attempt_root, manifest)

            with mock.patch.object(RunGraphProjector, "_events", staticmethod(counting_events)), \
                    mock.patch.object(RunGraphProjector, "_replay_prefix", counting_prefix), \
                    mock.patch.object(projection_module, "hashlib") as hashing:
                hashing.sha256.side_effect = hashlib.sha256
                first = RunGraphProjector().events("session-1", root, cursor=0, limit=10)
                self.assertEqual(1, len(prefixes))
                self.assertEqual(1, hashing.sha256.call_count)
                self.assertEqual(10, first["next_cursor"])
                self.assertTrue(first["has_more"])
                del reads[:], prefixes[:]

                second = RunGraphProjector().events(
                    "session-1", root, cursor=first["next_cursor"], limit=10)
                self.assertEqual([], prefixes, "a resumed poll must not re-read the checkpoint")
                self.assertEqual(1, hashing.sha256.call_count, "a resumed poll must not re-hash the checkpoint")
                self.assertEqual([(10, len(events) - 10)], reads, "only the unconsumed tail may be decoded")
                self.assertEqual([11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
                                 [event["sequence"] for event in second["events"]])
                self.assertEqual(20, second["next_cursor"])
                self.assertTrue(second["has_more"])

    def test_incremental_polling_matches_full_replay_event_by_event(self) -> None:
        events = self._facts()
        snapshot = self._snapshot(events, 4)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._write_attempt(root, events, checkpoint=snapshot)
            self._clear_caches()
            incremental = self._pages(root, start=0, limit=5)
            cold = self._pages(root, start=0, limit=5, cold=True)
            resumed_mid = self._pages(root, start=17, limit=5)
            cold_mid = self._pages(root, start=17, limit=5, cold=True)

        self.assertEqual(cold, incremental)
        self.assertEqual(cold_mid, resumed_mid)
        sequences = [event["sequence"] for page in incremental for event in page["events"]]
        self.assertEqual(list(range(1, len(events) + 1)), sequences)
        self.assertEqual(len(events), incremental[-1]["next_cursor"])
        self.assertFalse(incremental[-1]["has_more"])

    def test_concurrent_polling_stays_correct(self) -> None:
        events = self._facts()
        snapshot = self._snapshot(events, 4)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._write_attempt(root, events, checkpoint=snapshot)
            self._clear_caches()
            golden = self._pages(root, start=0, limit=5, cold=True)
            errors: list[BaseException] = []
            results: dict[int, list[dict[str, object]]] = {}

            def poll(index: int) -> None:
                try:
                    results[index] = self._pages(root, start=0, limit=5)
                except BaseException as exc:  # pragma: no cover - failure path
                    errors.append(exc)

            threads = [threading.Thread(target=poll, args=(index,)) for index in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)

        self.assertEqual([], errors)
        self.assertEqual(8, len(results))
        for index, pages in results.items():
            self.assertEqual(golden, pages, f"thread {index} diverged from the full replay")

    def test_cursor_ahead_of_journal_never_poisons_the_cache(self) -> None:
        # The execution stays open so more facts can arrive after the too-early poll.
        events = self._facts()[:-1]
        snapshot = self._snapshot(events, 4)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = self._write_attempt(root, events, checkpoint=snapshot)
            self._clear_caches()
            projector = RunGraphProjector()
            ahead_cursor = len(events) + 5
            ahead = projector.events("session-1", root, cursor=ahead_cursor, limit=10)
            # The journal now grows past the cursor that was polled too early: the
            # graph must not have been cached as if it already stood there.
            write_facts(attempt / "execution.events.ndjson", [
                {"type": "agent:start", "timestamp": 200 + index, "agent": "worker-9",
                 "data": {"task_id": f"t{index}"}} for index in range(1, 9)
            ] + [{"type": "execution_completed", "timestamp": 300, "data": {}}])
            followed = projector.events("session-1", root, cursor=ahead_cursor, limit=10)
            cold = self._pages(root, start=ahead_cursor, limit=10, cold=True)

        self.assertEqual([], ahead["events"])
        self.assertFalse(ahead["has_more"])
        self.assertEqual(ahead_cursor, ahead["next_cursor"])
        self.assertEqual(cold[0], followed)
        self.assertEqual([31, 32, 33, 34], [event["sequence"] for event in followed["events"]])


if __name__ == "__main__":
    unittest.main()
