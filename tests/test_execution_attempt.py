"""Durability tests for one session execution attempt."""

from __future__ import annotations

from contextlib import redirect_stderr
import io
import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from angelus.core import AngelusCore
from angelus.modules.swarm_module.session_executor import SessionExecutor
from angelus.modules.execution_module import ExecutionState, SigintSupervisor
from angelus.modules.execution_module.reconcile import reconcile_startup_attempts
from angelus.modules.execution_module.trace_store import TraceStore


class ExecutionAttemptTests(unittest.TestCase):
    """Verify one controller, journal, and committed checkpoint generation."""

    def test_force_stop_is_journaled_and_reaches_stopped(self) -> None:
        """A forced request is one event before the cooperative worker exits."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            entered = threading.Event()

            def operation(controller):
                entered.set()
                controller.wait_for_stop(1)
                return "released"

            attempt = executor.start(operation)
            self.assertTrue(entered.wait(1))
            executor.request_stop(force=True, reason="test")
            self.assertTrue(executor.wait(1))

            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)
            event_types = [event["type"] for event in attempt.journal.events()]
            self.assertEqual(event_types, ["execution_started", "stop_requested", "execution_stopped"])

    def test_checkpoint_is_retained_when_execution_reaches_terminal_state(self) -> None:
        """Terminal manifest updates preserve the last journal-committed generation."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            gate = threading.Event()
            attempt = executor.start(lambda _controller: gate.wait(2))
            manifest = attempt.commit_checkpoint(
                "ckpt_1",
                reason="completed_boundary",
                run_graph={"schema_version": 1, "nodes": [], "edges": []},
            )
            gate.set()
            self.assertTrue(executor.wait(1))

            persisted = json.loads(attempt.checkpoints.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["checkpoint"]["generation"], "ckpt_1")
            self.assertEqual(persisted["checkpoint"]["committed_event_id"], manifest["checkpoint"]["committed_event_id"])
            self.assertIn("run_graph", persisted["checkpoint"])

    def test_checkpoint_without_payload_writes_no_generation_directory(self) -> None:
        """A checkpoint with no payload must not create any generation directory."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            gate = threading.Event()
            attempt = executor.start(lambda _controller: gate.wait(2))
            attempt.commit_checkpoint(
                "ckpt_1", reason="context_boundary",
            )
            gate.set()
            self.assertTrue(executor.wait(1))
            manifest = json.loads(attempt.checkpoints.manifest_path.read_text(encoding="utf-8"))
            self.assertNotIn("graph", manifest["checkpoint"])
            self.assertNotIn("contexts", manifest["checkpoint"])
            self.assertNotIn("run_graph", manifest["checkpoint"])
            self.assertFalse((attempt.root / "graph").exists())
            self.assertFalse((attempt.root / "contexts").exists())
            self.assertFalse((attempt.root / "run-graph").exists())

    def test_manifest_projection_keeps_checkpoint_under_concurrent_writes(self) -> None:
        """Lifecycle manifest projections cannot drop a committed checkpoint."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            gate = threading.Event()
            attempt = executor.start(lambda _controller: gate.wait(5))
            stop = threading.Event()

            def project() -> None:
                while not stop.is_set():
                    attempt._write_manifest()
                    time.sleep(0.002)

            writer = threading.Thread(target=project, daemon=True)
            writer.start()
            try:
                for index in range(25):
                    attempt.commit_checkpoint(f"ckpt_{index}", reason="context_boundary")
            finally:
                stop.set()
                writer.join(5)
                gate.set()
                self.assertTrue(executor.wait(2))

            persisted = json.loads(attempt.checkpoints.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["checkpoint"]["generation"], "ckpt_24")
            self.assertEqual(persisted["state"], ExecutionState.COMPLETED.value)

    def test_sigint_receipt_is_signal_safe_and_drain_applies_force_stop(self) -> None:
        """The signal receiver only marks pending work; drain performs shutdown."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            entered = threading.Event()
            attempt = executor.start(lambda control: (entered.set(), control.wait_for_stop(1))[1])
            self.assertTrue(entered.wait(1))
            supervisor = SigintSupervisor(lambda: (attempt,), deadline_seconds=1)

            with redirect_stderr(io.StringIO()) as diagnostics:
                supervisor.note_sigint()

            # Receipt alone: no announcement, no cancel request, no journal fact.
            self.assertEqual("", diagnostics.getvalue())
            self.assertNotIn("stop_requested", [event["type"] for event in attempt.journal.events()])
            self.assertTrue(supervisor.take_pending())
            self.assertFalse(supervisor.take_pending())
            supervisor.force_stop_all(reason="sigint")
            self.assertTrue(executor.wait(1))
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)

    def test_sigint_supervisor_owns_no_process_signal_handler(self) -> None:
        """Angelus never installs or restores a SIGINT handler of its own."""
        self.assertFalse(hasattr(SigintSupervisor, "install"))
        self.assertFalse(hasattr(SigintSupervisor, "restore"))
        self.assertFalse(hasattr(SigintSupervisor, "drain"))
        self.assertFalse(hasattr(AngelusCore, "install_signal_handlers"))
        self.assertTrue(hasattr(AngelusCore, "start_signal_drain"))

    def test_host_shutdown_force_stops_live_attempt(self) -> None:
        """An ASGI shutdown hook can persist termination without owning SIGINT."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            entered = threading.Event()
            attempt = executor.start(lambda control: (entered.set(), control.wait_for_stop(1))[1])
            self.assertTrue(entered.wait(1))
            supervisor = SigintSupervisor(lambda: (attempt,), deadline_seconds=1)

            supervisor.force_stop_all(reason="host_shutdown")

            self.assertTrue(executor.wait(1))
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)

    def _started_attempt(self, core: AngelusCore):
        """Create one live attempt that only exits after a stop request."""
        state_root = core.state_root
        session = core.sessions.create("demo", execution_root=state_root / "sessions" / "demo")
        executor = session.execution
        self.assertIsNotNone(executor)
        assert executor is not None
        entered = threading.Event()
        attempt = executor.start(lambda control: (entered.set(), control.wait_for_stop(1))[1])
        self.assertTrue(entered.wait(1))
        return executor, attempt

    def test_receive_sigint_only_notes_receipt_without_lock_or_io(self) -> None:
        """The SIGINT callback sets a flag and does no lock, stderr or journal work."""
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            executor, attempt = self._started_attempt(core)
            before = attempt.snapshot().state
            locked = threading.Event()
            release = threading.Event()

            def hold_shutdown_lock() -> None:
                with core._shutdown_lock:
                    locked.set()
                    release.wait(5)

            holder = threading.Thread(target=hold_shutdown_lock, daemon=True)
            holder.start()
            self.assertTrue(locked.wait(1))
            try:
                with redirect_stderr(io.StringIO()) as diagnostics:
                    began = time.monotonic()
                    core.receive_sigint()
                    elapsed = time.monotonic() - began
            finally:
                release.set()
                holder.join(5)

            # A signal callback must never wait on a lock another thread holds.
            self.assertLess(elapsed, 0.5)
            self.assertEqual("", diagnostics.getvalue())
            self.assertEqual(attempt.snapshot().state, before)
            self.assertNotIn("stop_requested", [event["type"] for event in attempt.journal.events()])

            with redirect_stderr(io.StringIO()):
                core.shutdown()
            self.assertTrue(executor.wait(1))
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)

    def test_drain_signals_applies_receipt_and_announces_off_handler(self) -> None:
        """The durable force-stop runs in the drain step, not the callback."""
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            executor, attempt = self._started_attempt(core)
            core.receive_sigint()

            with redirect_stderr(io.StringIO()) as diagnostics:
                self.assertTrue(core.drain_signals())

            self.assertIn("received Ctrl+C", diagnostics.getvalue())
            self.assertIn(
                attempt.snapshot().state,
                {ExecutionState.FORCE_STOPPING, ExecutionState.STOPPED},
            )
            stop_events = [
                event for event in attempt.journal.events() if event["type"] == "stop_requested"
            ]
            self.assertEqual(1, len(stop_events))
            self.assertEqual("sigint", stop_events[0]["data"]["reason"])
            self.assertFalse(core.drain_signals())

            with redirect_stderr(io.StringIO()):
                core.shutdown()
            self.assertTrue(executor.wait(1))
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)

    def test_host_started_drain_worker_force_stops_after_receipt(self) -> None:
        """The host-started worker turns a noted Ctrl+C into a stopped attempt."""
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            executor, attempt = self._started_attempt(core)
            core.start_signal_drain()
            try:
                with redirect_stderr(io.StringIO()) as diagnostics:
                    core.receive_sigint()
                    self.assertTrue(executor.wait(3))
            finally:
                with redirect_stderr(io.StringIO()):
                    core.shutdown()

            self.assertIn("received Ctrl+C", diagnostics.getvalue())
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)
            self.assertIn(
                "stop_requested",
                [event["type"] for event in attempt.journal.events()],
            )

    def test_shutdown_applies_undrained_receipt_with_sigint_reason(self) -> None:
        """Host shutdown still persists Ctrl+C force-stop with no drain worker."""
        with TemporaryDirectory() as directory:
            core = AngelusCore(state_root=Path(directory) / "state")
            executor, attempt = self._started_attempt(core)
            core.receive_sigint()

            with redirect_stderr(io.StringIO()) as diagnostics:
                core.shutdown()

            self.assertTrue(executor.wait(1))
            self.assertEqual(attempt.snapshot().state, ExecutionState.STOPPED)
            self.assertIn("received Ctrl+C", diagnostics.getvalue())
            self.assertIn("persisted", diagnostics.getvalue())
            stop_events = [
                event for event in attempt.journal.events() if event["type"] == "stop_requested"
            ]
            self.assertEqual(1, len(stop_events))
            self.assertEqual("sigint", stop_events[0]["data"]["reason"])


    def test_mark_interrupted_append_failure_is_compensated(self) -> None:
        """A failed interruption append never escapes into host shutdown."""
        with TemporaryDirectory() as directory:
            executor = SessionExecutor("demo", Path(directory))
            gate = threading.Event()
            attempt = executor.start(lambda _controller: gate.wait(5))
            original = attempt.journal.append
            failures = {"count": 0}

            def flaky(event_type, data=None, **kwargs):
                failures["count"] += 1
                if failures["count"] == 1:
                    raise RuntimeError("database is locked")
                return original(event_type, data, **kwargs)

            attempt.journal.append = flaky  # type: ignore[method-assign]
            with redirect_stderr(io.StringIO()) as diagnostics:
                attempt.mark_interrupted("host_shutdown")

            self.assertIn("TraceCommitError", diagnostics.getvalue())
            snapshot = attempt.snapshot()
            self.assertEqual(ExecutionState.INTERRUPTED, snapshot.state)
            self.assertIn("TraceCommitError", snapshot.error)
            manifest = json.loads(
                attempt.checkpoints.manifest_path.read_text(encoding="utf-8")
            )
            self.assertEqual("interrupted", manifest["state"])
            self.assertIn("TraceCommitError", manifest["error"])
            self.assertEqual(
                ["execution_started"],
                [event["type"] for event in attempt.journal.events()],
            )

            # The worker that finally returns retries the pending interruption.
            gate.set()
            self.assertTrue(executor.wait(3))
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in attempt.journal.events()],
            )

    def test_terminal_commit_failure_is_converged_by_startup_reconciliation(self) -> None:
        """A failed terminal commit downgrades the manifest and is repaired."""
        with TemporaryDirectory() as directory:
            state_root = Path(directory) / "state"
            session_root = state_root / "sessions" / "demo"
            session_root.mkdir(parents=True)
            executor = SessionExecutor("demo", session_root)
            gate = threading.Event()
            attempt = executor.start(lambda _controller: (gate.wait(5), "ok")[1])
            original = attempt.journal.append

            def failing_terminal(event_type, data=None, **kwargs):
                if event_type == "execution_completed":
                    raise RuntimeError("database is locked")
                return original(event_type, data, **kwargs)

            attempt.journal.append = failing_terminal  # type: ignore[method-assign]
            with redirect_stderr(io.StringIO()) as diagnostics:
                gate.set()
                self.assertTrue(executor.wait(3))
            self.assertIn("TraceCommitError", diagnostics.getvalue())

            snapshot = attempt.snapshot()
            self.assertEqual(ExecutionState.FAILED, snapshot.state)
            self.assertIn("TraceCommitError", snapshot.error)
            manifest = json.loads(
                attempt.checkpoints.manifest_path.read_text(encoding="utf-8")
            )
            self.assertEqual("failed", manifest["state"])
            store = TraceStore(session_root, "demo", create=False)
            active = store.execution_status(attempt.execution_id)
            assert active is not None
            self.assertEqual("preparing", active["state"])

            with redirect_stderr(io.StringIO()) as reconciled_diagnostics:
                report = reconcile_startup_attempts(state_root)

            self.assertIn("startup reconciliation repaired", reconciled_diagnostics.getvalue())
            self.assertEqual((attempt.execution_id,), report.interrupted)
            repaired = json.loads(
                attempt.checkpoints.manifest_path.read_text(encoding="utf-8")
            )
            self.assertEqual("interrupted", repaired["state"])
            self.assertEqual("trace_commit_failed", repaired["error"])
            terminal = store.execution_status(attempt.execution_id)
            assert terminal is not None
            self.assertEqual("interrupted", terminal["state"])
            self.assertEqual(
                ["execution_started", "execution_interrupted"],
                [event["type"] for event in attempt.journal.events()],
            )


if __name__ == "__main__":
    unittest.main()
