"""Startup reconciliation follows authoritative Trace state and isolates failures."""

from __future__ import annotations

from contextlib import redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from angelus.core import AngelusCore
from angelus.modules.execution_module.journal import ExecutionJournal
from angelus.modules.execution_module.reconcile import (
    reconcile_interrupted_attempts,
    reconcile_startup_attempts,
)
from angelus.modules.execution_module.trace_store import TraceStore
from llmfetcher.context_handlers.linear import ContextHandlerLinear
from llmfetcher.llm_types import LLMBackendConfig


class _Compactor:
    default_backend_config = LLMBackendConfig(name="test", provider="test", model="model")


def _seed_execution(
    state: Path,
    session_id: str,
    execution_id: str,
    *,
    manifest_state: str = "running",
    trace_event: str | None = None,
    trace_data: dict[str, object] | None = None,
) -> tuple[Path, Path, ExecutionJournal]:
    session_root = state / "sessions" / session_id
    attempt_root = session_root / "executions" / execution_id
    attempt_root.mkdir(parents=True)
    journal = ExecutionJournal(attempt_root / "execution.events.ndjson", execution_id)
    if trace_event is not None:
        journal.append(trace_event, trace_data or {})
    manifest: dict[str, object] = {
        "schema_version": 1,
        "execution_id": execution_id,
        "attempt": 1,
        "state": manifest_state,
        "started_at": 1.0,
    }
    (attempt_root / "execution-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return session_root, attempt_root, journal


def _write_manifest(attempt_root: Path, manifest: dict[str, object]) -> None:
    (attempt_root / "execution-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


class StartupReconciliationTests(unittest.TestCase):
    def test_terminal_trace_states_repair_manifests_and_survive_two_restarts(self) -> None:
        for terminal in ("completed", "stopped", "failed", "interrupted"):
            with self.subTest(terminal=terminal), TemporaryDirectory() as directory:
                state = Path(directory) / "state"
                trace_data = {"error": "boom"} if terminal == "failed" else {}
                session_root, attempt_root, journal = _seed_execution(
                    state,
                    "demo",
                    "exec1",
                    manifest_state="queued",
                    trace_event=f"execution_{terminal}",
                    trace_data=trace_data,
                )
                snapshot = {"schema_version": 1, "kind": "angelus.run-graph", "event_cursor": 0}
                encoded = json.dumps(snapshot, sort_keys=True).encode("utf-8")
                (attempt_root / "run-graph").mkdir()
                (attempt_root / "run-graph" / "ckpt.json").write_bytes(encoded)
                checkpoint = {
                    "generation": "ckpt",
                    "reason": "test",
                    "run_graph": {
                        "path": "run-graph/ckpt.json",
                        "sha256": hashlib.sha256(encoded).hexdigest(),
                    },
                }
                manifest = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
                manifest["checkpoint"] = checkpoint
                _write_manifest(attempt_root, manifest)
                status = TraceStore(session_root, "demo", create=False).execution_status("exec1")
                assert status is not None

                AngelusCore(state_root=state)
                updated = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(terminal, updated["state"])
                self.assertEqual(checkpoint, updated["checkpoint"])
                self.assertEqual(status["finished_at"], updated["finished_at"])
                if terminal == "failed":
                    self.assertEqual("boom", updated["error"])
                types = [event["type"] for event in journal.events()]
                self.assertEqual([f"execution_{terminal}"], types)

                AngelusCore(state_root=state)
                after_second = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(updated, after_second)
                types = [event["type"] for event in journal.events()]
                self.assertEqual([f"execution_{terminal}"], types)

    def test_mid_reconciliation_failure_repairs_without_duplicate_event(self) -> None:
        with TemporaryDirectory() as directory:
            state = Path(directory) / "state"
            _, attempt_root, journal = _seed_execution(
                state,
                "demo",
                "exec1",
                manifest_state="running",
                trace_event="execution_started",
            )
            with redirect_stderr(io.StringIO()) as first_error:
                with patch(
                    "angelus.modules.execution_module.reconcile._write_json_atomically",
                    side_effect=OSError("disk interrupted"),
                ):
                    AngelusCore(state_root=state)
            self.assertIn("startup reconciliation isolated", first_error.getvalue())
            interrupted = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("running", interrupted["state"])
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in journal.events()],
            )

            AngelusCore(state_root=state)
            updated = json.loads((attempt_root / "execution-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("interrupted", updated["state"])
            self.assertEqual("host_restart", updated["error"])
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in journal.events()],
            )
            self.assertEqual((), reconcile_interrupted_attempts(state))
            report = reconcile_startup_attempts(state)
            self.assertEqual(("exec1",), report.interrupted)

    def test_durable_compaction_reconciles_after_interrupted_id_was_already_persisted(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=state)
            workspace = core.session_service.create("demo", "Demo", project)
            session_root = workspace.state_path
            path = session_root / "agents" / "coordinator" / "context.json"
            handler = ContextHandlerLinear(_Compactor())
            handler.bind_checkpoint(path)
            for index in range(5):
                handler.add_user_message(f"input-{index}")
            self.assertTrue(handler.save(path))
            identity = handler._durable.begin_compaction(
                {"round": 5}, {"archive": [], "retain": []}, "dead-execution"
            )
            request = SimpleNamespace(model="model", to_dict=lambda: {"messages": []})
            handler._durable.begin_attempt(identity, request, _Compactor.default_backend_config)
            generation = handler._durable.head().checkpoint_generation

            attempt_root = session_root / "executions" / "dead-execution"
            attempt_root.mkdir(parents=True)
            journal = ExecutionJournal(attempt_root / "execution.events.ndjson", "dead-execution")
            journal.append(
                "execution_interrupted",
                {"reason": "host_restart", "previous_state": "running", "error": "host_restart"},
            )
            status = TraceStore(session_root, "demo", create=False).execution_status("dead-execution")
            assert status is not None
            _write_manifest(
                attempt_root,
                {
                    "execution_id": "dead-execution",
                    "attempt": 1,
                    "state": "interrupted",
                    "started_at": status["started_at"],
                    "finished_at": status["finished_at"],
                    "error": status["error"],
                },
            )
            # Simulate a crash after the manifest committed but before startup
            # reconciled this Session's durable compaction rows.
            self.assertEqual("started", core.console_service.compaction_record("demo", "coordinator", identity)["status"])
            report = reconcile_startup_attempts(state)
            self.assertEqual((), report.reconciled)
            self.assertEqual(("dead-execution",), report.interrupted)

            restarted = AngelusCore(state_root=state)
            detail = restarted.console_service.compaction_record("demo", "coordinator", identity)
            self.assertEqual("interrupted", detail["status"])
            self.assertEqual("interrupted", detail["attempts"][0]["status"])
            self.assertEqual(generation, handler._durable.head().checkpoint_generation)

    def test_bad_sessions_are_isolated_with_diagnostics_while_healthy_session_starts(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=state)
            core.session_service.create("healthy", "Healthy", project)

            # Corrupt database.
            bad_db = state / "sessions" / "bad-db"
            (bad_db / "executions" / "exec1").mkdir(parents=True)
            (bad_db / "trace.json").write_text(
                json.dumps(
                    {
                        "format": "angelus.trace",
                        "format_version": 1,
                        "storage": "sqlite",
                        "database": "trace.sqlite3",
                        "session_id": "bad-db",
                    }
                ),
                encoding="utf-8",
            )
            (bad_db / "trace.sqlite3").write_bytes(b"not a sqlite database")
            _write_manifest(
                bad_db / "executions" / "exec1",
                {"execution_id": "exec1", "state": "running"},
            )

            # Missing execution row.
            session_root, _, _ = _seed_execution(state, "missing-row", "other")
            missing = session_root / "executions" / "exec1"
            missing.mkdir()
            _write_manifest(missing, {"execution_id": "exec1", "state": "running"})

            # Owner mismatch.
            owner_root, _, _ = _seed_execution(state, "bad-owner", "exec1")
            metadata = json.loads((owner_root / "trace.json").read_text(encoding="utf-8"))
            metadata["session_id"] = "another-session"
            (owner_root / "trace.json").write_text(json.dumps(metadata), encoding="utf-8")
            _write_manifest(
                owner_root / "executions" / "exec1",
                {"execution_id": "exec1", "state": "running"},
            )

            # Unsupported database version.
            version_root, version_attempt, _ = _seed_execution(
                state, "bad-version", "exec1", trace_event="execution_started"
            )
            with sqlite3.connect(version_root / "trace.sqlite3") as connection:
                connection.execute("PRAGMA user_version=1")
            _write_manifest(
                version_attempt, {"execution_id": "exec1", "state": "running"}
            )

            # Legacy ndjson-only history.
            legacy = state / "sessions" / "legacy" / "executions" / "exec1"
            legacy.mkdir(parents=True)
            (legacy / "execution.events.ndjson").write_text("{}\n", encoding="utf-8")
            _write_manifest(legacy, {"execution_id": "exec1", "state": "running"})

            # Valid terminal trace with an invalid manifest checkpoint pointer.
            checkpoint_root, checkpoint_attempt, _ = _seed_execution(
                state, "bad-checkpoint", "exec1", trace_event="execution_completed"
            )
            manifest = json.loads(
                (checkpoint_attempt / "execution-manifest.json").read_text(encoding="utf-8")
            )
            manifest["state"] = "running"
            manifest["checkpoint"] = {
                "generation": "bad",
                "run_graph": {"path": "../outside.json", "sha256": "0" * 64},
            }
            _write_manifest(checkpoint_attempt, manifest)

            with redirect_stderr(io.StringIO()) as diagnostics:
                restarted = AngelusCore(state_root=state)
            output = diagnostics.getvalue()
            for session_id in (
                "bad-db",
                "missing-row",
                "bad-owner",
                "bad-version",
                "legacy",
                "bad-checkpoint",
            ):
                self.assertIn(session_id, output)
            self.assertIn("startup reconciliation isolated", output)

            healthy = restarted.sessions.get("healthy")
            self.assertIsNotNone(healthy)
            attempt = healthy.execution.start(lambda control: "ok")
            self.assertTrue(healthy.execution.wait(3))
            self.assertEqual("completed", attempt.snapshot().state)

    def test_invalid_durable_context_pointer_is_visible_without_blocking_startup(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=state)
            core.session_service.create("bad-context", "Bad", project)
            bad_context = state / "sessions" / "bad-context" / "agents" / "coordinator" / "context.json"
            bad_context.parent.mkdir(parents=True)
            bad_context.write_text(
                json.dumps(
                    {
                        "format": "angelus.context",
                        "format_version": 99,
                        "storage": "sqlite",
                        "database": "context.json.sqlite3",
                        "context_id": "ctx",
                    }
                ),
                encoding="utf-8",
            )
            _seed_execution(
                state,
                "dead",
                "exec1",
                manifest_state="running",
                trace_event="execution_started",
            )

            with redirect_stderr(io.StringIO()) as diagnostics:
                restarted = AngelusCore(state_root=state)
            output = diagnostics.getvalue()
            self.assertIn("startup context reconciliation isolated", output)
            self.assertIn("bad-context", output)
            self.assertEqual(0, restarted.execution_service.status("bad-context").attempt)


    def test_terminal_manifest_with_active_trace_row_is_converged_not_skipped(self) -> None:
        """A terminal manifest whose commit never landed must be repaired."""
        with TemporaryDirectory() as directory:
            state = Path(directory) / "state"
            session_root, attempt_root, journal = _seed_execution(
                state,
                "demo",
                "exec1",
                manifest_state="failed",
                trace_event="execution_started",
            )
            store = TraceStore(session_root, "demo", create=False)
            before = store.execution_status("exec1")
            assert before is not None
            self.assertEqual("preparing", before["state"])

            with redirect_stderr(io.StringIO()) as diagnostics:
                report = reconcile_startup_attempts(state)

            self.assertIn("startup reconciliation repaired", diagnostics.getvalue())
            self.assertEqual(("exec1",), report.reconciled)
            self.assertEqual(("exec1",), report.interrupted)
            updated = json.loads(
                (attempt_root / "execution-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual("interrupted", updated["state"])
            self.assertEqual("trace_commit_failed", updated["error"])
            events = list(journal.events())
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in events],
            )
            self.assertEqual("trace_commit_failed", events[-1]["data"]["reason"])
            after = store.execution_status("exec1")
            assert after is not None
            self.assertEqual("interrupted", after["state"])
            self.assertIsNotNone(after["finished_at"])

            second = reconcile_startup_attempts(state)
            self.assertEqual((), second.reconciled)
            self.assertEqual(("exec1",), second.interrupted)
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in journal.events()],
            )


if __name__ == "__main__":
    unittest.main()
