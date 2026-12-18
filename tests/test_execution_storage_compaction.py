"""Regression coverage for execution storage slimming and offline cleanup."""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from trace_fixtures import write_facts

from angelus.modules.application_module.execution_service import _GraphCheckpointCadence
from angelus.modules.execution_module.checkpoint_store import CheckpointStore, _json_bytes
from angelus.modules.execution_module.journal import ExecutionJournal
from angelus.modules.run_graph_module import RunGraphProjector, compact_checkpoint_snapshot
from angelus.modules.run_graph_module.models import RunGraph
from angelus.modules.run_graph_module.reducer import apply_journal_event
from angelus.modules.session_memory_module.store import SessionMemoryStore
import scripts.compact_execution_storage as compaction_tool


def _run_tool(arguments: list[str]) -> tuple[int, dict[str, object]]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = compaction_tool.main(arguments)
    return code, json.loads(buffer.getvalue())


class CheckpointCadenceTests(unittest.TestCase):
    def test_first_context_checkpoint_then_structural_and_fallback_triggers(self) -> None:
        cadence = _GraphCheckpointCadence(event_threshold=5, seconds_threshold=10.0)
        self.assertFalse(cadence.should_commit("graph:identities", 1, 0.0))
        self.assertTrue(cadence.should_commit("agent:context_checkpoint", 2, 1.0))
        cadence.committed(3, 1.0, context_safe=True)
        self.assertFalse(cadence.should_commit("agent:round", 4, 2.0))
        self.assertTrue(cadence.should_commit("task:reported", 5, 2.0))
        cadence.committed(6, 2.0)
        self.assertFalse(cadence.should_commit("agent:round", 7, 3.0))
        self.assertTrue(cadence.should_commit("agent:round", 11, 3.0))
        cadence.committed(12, 3.0)
        self.assertFalse(cadence.should_commit("agent:round", 13, 5.0))
        self.assertTrue(cadence.should_commit("agent:round", 14, 13.0))


class CheckpointStoreSlimmingTests(unittest.TestCase):
    def test_compact_self_contained_snapshot_and_two_generation_retention(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "session_a"
            attempt_root = root / "executions" / "run-1"
            attempt_root.mkdir(parents=True)
            (attempt_root / "run-graph").mkdir()
            (attempt_root / "run-graph" / "keep.txt").write_text("keep", encoding="utf-8")
            journal = ExecutionJournal(attempt_root / "execution.events.ndjson", attempt_root.name)
            store = CheckpointStore(attempt_root, journal)
            for index in range(3):
                graph = RunGraph(session_id="session_a", execution_id=attempt_root.name, attempt=1)
                graph.tasks["t1"] = {"id": "t1", "state": "running"}
                payload = graph.to_json()
                payload["checkpoint"] = {"run_graph": {"path": "run-graph/previous.json", "sha256": "0" * 64}}
                manifest = store.commit(
                    f"gen-{index}",
                    reason=f"reason-{index}",
                    run_graph=payload,
                    recovery={"schema_version": 1, "strategy": "new_attempt"},
                )
                files = sorted((attempt_root / "run-graph").glob("*.json"))
                expected = [f"gen-{index}.json"]
                if index > 0:
                    expected.insert(0, f"gen-{index - 1}.json")
                self.assertEqual([path.name for path in files], expected)
                current = attempt_root / "run-graph" / f"gen-{index}.json"
                raw = current.read_bytes()
                stored = json.loads(raw)
                self.assertIsNone(stored["checkpoint"])
                self.assertEqual(stored["tasks"], [{"id": "t1", "state": "running"}])
                self.assertEqual(raw, _json_bytes(stored, compact=True))
                self.assertEqual(manifest["checkpoint"]["run_graph"]["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertTrue((attempt_root / "run-graph" / "keep.txt").is_file())

    def test_compact_checkpoint_snapshot_marks_omitted_tasks_without_mutating_input(self) -> None:
        payload = {"tasks": [{"id": "t1"}], "checkpoint": {"run_graph": {"path": "old"}}}
        compacted = compact_checkpoint_snapshot(payload)
        self.assertEqual(compacted["tasks"], [])
        self.assertIs(compacted["tasks_omitted"], True)
        self.assertIsNone(compacted["checkpoint"])
        self.assertEqual(payload["tasks"], [{"id": "t1"}])
        self.assertIsNotNone(payload["checkpoint"])


class ExecutionStorageCompactionTests(unittest.TestCase):
    execution_id = "e" * 32

    @staticmethod
    def _events() -> list[dict[str, object]]:
        return [
            {"type": "execution_started", "timestamp": 1, "data": {"message": "hello"}},
            {
                "type": "task:dispatched", "timestamp": 2, "agent": "worker",
                "data": {"task_id": "t1", "task": {"id": "t1", "agent": "worker", "state": "running", "title": "work"}},
            },
            {
                "type": "task:reported", "timestamp": 3, "agent": "worker",
                "data": {"task_id": "t1", "status": "completed", "report": {"summary": "ok"}},
            },
            {"type": "checkpoint_committed", "timestamp": 4, "data": {}},
            {"type": "agent:completed", "timestamp": 5, "agent": "worker", "data": {"task_id": "t1"}},
        ]

    @staticmethod
    def _reference(events: list[dict[str, object]], cursor: int, session_id: str = "session_a", execution_id: str = execution_id) -> dict[str, object]:
        graph = RunGraph(session_id=session_id, execution_id=execution_id, attempt=1)
        for index, event in enumerate(events[:cursor], start=1):
            apply_journal_event(graph, event, cursor=index)
        return graph.to_json()

    def _seed_session(
        self,
        directory: str,
        *,
        manifest_state: str = "completed",
        include_trace: bool = True,
        snapshot: dict[str, object] | None = None,
        events: list[dict[str, object]] | None = None,
        extra_generations: int = 2,
        artifacts: list[bytes] | None = None,
    ) -> tuple[Path, Path, list[dict[str, object]]]:
        state_root = Path(directory) / "state"
        session_root = state_root / "sessions" / "session_a"
        attempt_root = session_root / "executions" / self.execution_id
        (attempt_root / "run-graph").mkdir(parents=True)
        source_events = events if events is not None else self._events()
        if include_trace:
            write_facts(attempt_root / "execution.events.ndjson", source_events)
        if snapshot is None:
            snapshot = self._reference(source_events, 3)
            snapshot["checkpoint"] = {"run_graph": {"path": "run-graph/older.json", "sha256": "0" * 64}}
        old_path = attempt_root / "run-graph" / "old.json"
        old_path.write_bytes(json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"))
        for index in range(extra_generations):
            (attempt_root / "run-graph" / f"older-{index}.json").write_text(
                json.dumps({"schema_version": 1, "kind": "angelus.run-graph", "index": index}),
                encoding="utf-8",
            )
        old_bytes = old_path.read_bytes()
        manifest = {
            "schema_version": 1,
            "execution_id": self.execution_id,
            "attempt": 1,
            "state": manifest_state,
            "checkpoint": {
                "generation": "old",
                "reason": "worker:round:1",
                "committed_at": 1.0,
                "run_graph": {"path": "run-graph/old.json", "sha256": hashlib.sha256(old_bytes).hexdigest()},
                "recovery": {"schema_version": 1, "strategy": "new_attempt"},
            },
        }
        (attempt_root / "execution-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8",
        )
        if artifacts:
            tool_dir = attempt_root / "tool-results"
            tool_dir.mkdir()
            for payload in artifacts:
                digest = hashlib.sha256(payload).hexdigest()
                (tool_dir / f"{digest}.txt").write_bytes(payload)
        return session_root, attempt_root, source_events

    def test_dry_run_reports_plan_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            payload = ("large evidence\n" * 6000).encode("utf-8")
            session_root, attempt_root, _ = self._seed_session(directory, artifacts=[payload])
            before = {path.relative_to(attempt_root).as_posix(): path.read_bytes() for path in attempt_root.rglob("*") if path.is_file()}
            code, report = _run_tool([str(session_root), "--compress-tool-results"])
            self.assertEqual(code, 0)
            self.assertEqual(report["mode"], "dry-run")
            session = report["sessions"][0]
            self.assertEqual(session["status"], "processed")
            execution = session["executions"][0]
            self.assertEqual(execution["status"], "planned")
            self.assertTrue(execution["run_graph"]["rewrote_snapshot"])
            self.assertLess(execution["run_graph"]["after_bytes"], execution["run_graph"]["before_bytes"])
            self.assertEqual(execution["artifacts"]["compressed_files"], 1)
            after = {path.relative_to(attempt_root).as_posix(): path.read_bytes() for path in attempt_root.rglob("*") if path.is_file()}
            self.assertEqual(before, after)

    def test_apply_strips_tasks_prunes_generations_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_root, attempt_root, events = self._seed_session(directory)
            code, report = _run_tool([str(session_root), "--apply"])
            self.assertEqual(code, 0)
            execution = report["sessions"][0]["executions"][0]
            self.assertEqual(execution["status"], "compacted")
            self.assertTrue(execution["run_graph"]["rewrote_snapshot"])
            self.assertTrue(execution["run_graph"]["tasks_omitted"])
            files = sorted((attempt_root / "run-graph").glob("*.json"))
            self.assertEqual(len(files), 1)
            manifest = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
            reference = manifest["checkpoint"]["run_graph"]
            self.assertEqual(Path(reference["path"]).name, files[0].name)
            raw = files[0].read_bytes()
            self.assertEqual(reference["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertNotIn(b"\n", raw)
            snapshot = json.loads(raw)
            self.assertEqual(snapshot["tasks"], [])
            self.assertIs(snapshot["tasks_omitted"], True)
            self.assertIsNone(snapshot["checkpoint"])

            projector = RunGraphProjector()
            projected = projector.project("session_a", session_root, execution_id=self.execution_id)
            expected = self._reference(events, len(events))
            self.assertEqual(projected["tasks"], expected["tasks"])
            self.assertEqual(projected["event_cursor"], len(events))
            recovery = projector.recovery_checkpoint(session_root, self.execution_id)
            self.assertEqual(recovery["run_graph"]["tasks"], expected["tasks"])
            self.assertNotIn("tasks_omitted", recovery["run_graph"])

            before_second = {
                path.relative_to(attempt_root).as_posix(): path.read_bytes()
                for path in attempt_root.rglob("*") if path.is_file()
            }
            code, second = _run_tool([str(session_root), "--apply"])
            self.assertEqual(code, 0)
            second_execution = second["sessions"][0]["executions"][0]
            self.assertEqual(second_execution["status"], "unchanged")
            self.assertFalse(second_execution["run_graph"]["rewrote_snapshot"])
            self.assertEqual(second_execution["run_graph"]["removed_files"], 0)
            after_second = {
                path.relative_to(attempt_root).as_posix(): path.read_bytes()
                for path in attempt_root.rglob("*") if path.is_file()
            }
            self.assertEqual(before_second, after_second)

    def test_keep_two_then_prune_to_one(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_root, attempt_root, _ = self._seed_session(directory, extra_generations=3)
            code, _report = _run_tool([str(session_root), "--apply", "--keep", "2"])
            self.assertEqual(code, 0)
            self.assertEqual(len(list((attempt_root / "run-graph").glob("*.json"))), 2)
            code, _report = _run_tool([str(session_root), "--apply", "--keep", "1"])
            self.assertEqual(code, 0)
            self.assertEqual(len(list((attempt_root / "run-graph").glob("*.json"))), 1)

    def test_apply_falls_back_to_embedded_tasks_when_trace_cannot_rebuild_them(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            events = [{"type": "execution_started", "timestamp": 1, "data": {"message": "hello"}}]
            snapshot = RunGraph(session_id="session_a", execution_id=self.execution_id, attempt=1).to_json()
            snapshot["tasks"] = [{"id": "ghost", "state": "running"}]
            snapshot["event_cursor"] = 1
            session_root, attempt_root, _ = self._seed_session(
                directory, include_trace=True, snapshot=snapshot, events=events, extra_generations=0,
            )
            dry_code, dry = _run_tool([str(session_root)])
            self.assertEqual(dry_code, 0)
            dry_execution = dry["sessions"][0]["executions"][0]
            self.assertFalse(dry_execution["run_graph"]["tasks_omitted"])
            self.assertTrue(dry_execution["run_graph"]["fallback_reason"])
            code, report = _run_tool([str(session_root), "--apply"])
            self.assertEqual(code, 0)
            execution = report["sessions"][0]["executions"][0]
            self.assertEqual(execution["status"], "compacted")
            self.assertFalse(execution["run_graph"]["tasks_omitted"])
            self.assertTrue(execution["run_graph"]["fallback_reason"])
            manifest = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
            snapshot_path = attempt_root / manifest["checkpoint"]["run_graph"]["path"]
            stored = json.loads(snapshot_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["tasks"], [{"id": "ghost", "state": "running"}])
            self.assertNotIn("tasks_omitted", stored)
            projected = RunGraphProjector().project("session_a", session_root, execution_id=self.execution_id)
            self.assertEqual(projected["tasks"], [{"id": "ghost", "state": "running"}])

    def test_active_session_is_refused_without_writes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            payload = ("artifact\n" * 7000).encode("utf-8")
            session_root, attempt_root, _ = self._seed_session(
                directory, manifest_state="running", artifacts=[payload],
            )
            before = {path.relative_to(attempt_root).as_posix(): path.read_bytes() for path in attempt_root.rglob("*") if path.is_file()}
            code, report = _run_tool([str(session_root), "--apply", "--compress-tool-results"])
            self.assertEqual(code, 2)
            self.assertEqual(report["sessions"][0]["status"], "refused")
            self.assertIn("active", report["sessions"][0]["reason"])
            after = {path.relative_to(attempt_root).as_posix(): path.read_bytes() for path in attempt_root.rglob("*") if path.is_file()}
            self.assertEqual(before, after)

    def test_corrupted_snapshot_skips_execution_and_missing_trace_refuses_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_root, attempt_root, _ = self._seed_session(directory)
            snapshot = attempt_root / "run-graph" / "old.json"
            snapshot.write_bytes(b'{"kind":"tampered"}')
            code, report = _run_tool([str(session_root), "--apply"])
            self.assertEqual(code, 0)
            execution = report["sessions"][0]["executions"][0]
            self.assertEqual(execution["status"], "skipped")
            self.assertIn("sha256 mismatch", execution["reason"])
            self.assertEqual(snapshot.read_bytes(), b'{"kind":"tampered"}')
        with tempfile.TemporaryDirectory() as directory:
            session_root, attempt_root, _ = self._seed_session(directory, include_trace=False)
            before = (attempt_root / "execution-manifest.json").read_bytes()
            code, report = _run_tool([str(session_root), "--apply"])
            self.assertEqual(code, 2)
            self.assertEqual(report["sessions"][0]["status"], "refused")
            self.assertIn("Trace v2 unavailable", report["sessions"][0]["reason"])
            self.assertEqual(before, (attempt_root / "execution-manifest.json").read_bytes())

    def test_artifact_compression_is_transparent_to_memory_and_reader(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            large = ("needle line\n" + "x" * 70_000).encode("utf-8")
            small = b"small artifact"
            duplicate = ("duplicate\n" * 7000).encode("utf-8")
            corrupt = b"wrong digest bytes"
            session_root, attempt_root, _ = self._seed_session(
                directory, artifacts=[large, small, duplicate], extra_generations=0,
            )
            tool_dir = attempt_root / "tool-results"
            duplicate_digest = hashlib.sha256(duplicate).hexdigest()
            duplicate_gz = tool_dir / f"{duplicate_digest}.txt.gz"
            duplicate_gz.write_bytes(gzip.compress(duplicate, mtime=0))
            corrupt_name = "0" * 64
            (tool_dir / f"{corrupt_name}.txt").write_bytes(corrupt)

            code, report = _run_tool([str(session_root), "--apply", "--compress-tool-results"])
            self.assertEqual(code, 0)
            execution = report["sessions"][0]["executions"][0]
            artifacts = execution["artifacts"]
            self.assertEqual(artifacts["compressed_files"], 1)
            self.assertEqual(artifacts["deduplicated_files"], 1)
            self.assertTrue(any(item["file"] == f"{corrupt_name}.txt" and item["reason"] == "digest mismatch" for item in artifacts["skipped"]))
            large_digest = hashlib.sha256(large).hexdigest()
            large_gz = tool_dir / f"{large_digest}.txt.gz"
            self.assertTrue(large_gz.is_file())
            self.assertFalse((tool_dir / f"{large_digest}.txt").exists())
            self.assertEqual(gzip.decompress(large_gz.read_bytes()), large)
            self.assertTrue((tool_dir / f"{hashlib.sha256(small).hexdigest()}.txt").is_file())
            self.assertFalse((tool_dir / f"{duplicate_digest}.txt").exists())
            self.assertTrue(duplicate_gz.is_file())
            self.assertTrue((tool_dir / f"{corrupt_name}.txt").is_file())

            memory = SessionMemoryStore(Path(directory) / "state", lambda _session_id: None)
            manifest = memory.manifest("session_a")
            artifact = next(item for item in manifest["artifacts"] if item["logical_name"] == f"{large_digest}.txt")
            self.assertEqual(artifact["sha256"], large_digest)
            self.assertEqual(artifact["size"], len(large))
            self.assertTrue(artifact["relative_path"].endswith(f"{large_digest}.txt.gz"))
            copied = memory.copy_artifact("session_a", artifact["artifact_id"], "session_b")
            target = Path(copied["readonly_copy"])
            self.assertEqual(target.read_bytes(), large)
            self.assertEqual(target.stat().st_mode & 0o777, 0o400)

    def test_no_strip_tasks_keeps_embedded_tasks_while_compacting_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_root, attempt_root, _ = self._seed_session(directory)
            code, report = _run_tool([str(session_root), "--apply", "--no-strip-tasks"])
            self.assertEqual(code, 0)
            execution = report["sessions"][0]["executions"][0]
            self.assertEqual(execution["status"], "compacted")
            self.assertFalse(execution["run_graph"]["tasks_omitted"])
            manifest = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
            stored = json.loads((attempt_root / manifest["checkpoint"]["run_graph"]["path"]).read_text(encoding="utf-8"))
            self.assertEqual([task["id"] for task in stored["tasks"]], ["t1"])
            self.assertNotIn("tasks_omitted", stored)
            self.assertIsNone(stored["checkpoint"])

    def test_single_session_and_session_id_filter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_root, _attempt_root, _ = self._seed_session(directory)
            state_root = session_root.parents[1]
            code, by_session = _run_tool([str(session_root)])
            self.assertEqual(code, 0)
            self.assertEqual(by_session["sessions"][0]["session_id"], "session_a")
            code, by_state = _run_tool([str(state_root), "--session-id", "session_a"])
            self.assertEqual(code, 0)
            self.assertEqual(by_state["sessions"][0]["session_id"], "session_a")


if __name__ == "__main__":
    unittest.main()
