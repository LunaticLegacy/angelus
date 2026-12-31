"""Capture order of the durable TaskBus mirror under concurrent captures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
import json
import threading
import unittest
from angelus.modules.console_module.task_history import TaskHistoryStore


class TaskHistoryCaptureOrderTests(unittest.TestCase):
    def test_stalled_capture_still_publishes_the_newest_snapshot(self) -> None:
        """A capture that reads late must win over one that published earlier.

        Interleaving (A-04): capture A takes the smaller ordinal and then stalls
        inside its supplier; capture B takes the bigger ordinal and publishes;
        A finally reads the newest live state but used to be dropped as stale,
        which froze the mirror on B's older snapshot until the next capture.
        """
        with TemporaryDirectory() as directory:
            store = TaskHistoryStore(directory)
            path = Path(directory) / "task-history.json"
            live = {"version": 1}
            stalled = threading.Event()
            release = threading.Event()
            second_read = threading.Event()
            errors = []

            def first_supplier():
                # Read after the stall: this capture holds the smaller ordinal
                # but observes the newest live state.
                stalled.set()
                if not release.wait(10):
                    raise AssertionError("first capture was never released")
                return dict(live)

            def second_supplier():
                # Read before signalling, so the newest live state below is
                # only advanced once this capture has observed version 2.
                snapshot = dict(live)
                second_read.set()
                return snapshot

            def run(supplier):
                try:
                    store.capture(supplier)
                except BaseException as error:  # surfaced by the assertion below
                    errors.append(error)

            first = threading.Thread(target=run, args=(first_supplier,), daemon=True)
            first.start()
            self.assertTrue(stalled.wait(10), "first capture never entered its supplier")

            # Another owner of the live TaskBus state (the Console transaction
            # path, which holds no mirror lock) advances and captures it while
            # the first capture is stalled.
            live["version"] = 2
            second = threading.Thread(target=run, args=(second_supplier,), daemon=True)
            second.start()
            # Bounded wait: a capture without the per-file gate reads and
            # publishes version 2 here; with the gate it stays blocked until
            # the first capture has read live state and released the gate.
            second_read_while_gate_held = second_read.wait(0.5)
            published_while_gate_held = path.exists()

            live["version"] = 3
            release.set()
            first.join(10)
            second.join(10)
            self.assertFalse(first.is_alive() or second.is_alive(), "captures did not finish")
            self.assertEqual([], errors)

            persisted = json.loads(path.read_text(encoding="utf-8"))["task_bus"]
            self.assertEqual(
                {"version": 3},
                persisted,
                "the mirror froze on an older snapshot than the newest capture read",
            )
            self.assertEqual({"version": 3}, store.load())
            self.assertFalse(
                second_read_while_gate_held,
                "the second capture read live state while the capture gate was held",
            )
            self.assertFalse(
                published_while_gate_held,
                "a capture published while the first one still held the capture gate",
            )

    def test_write_phase_still_drops_an_older_ordinal(self) -> None:
        """The ``written`` fallback keeps an out-of-order publish from regressing."""
        from angelus.modules.console_module import task_history

        with TemporaryDirectory() as directory:
            store = TaskHistoryStore(directory)
            # Force the out-of-order case the gate normally prevents, so the
            # write-phase guard is exercised directly.
            with mock.patch.object(task_history, "_tokens", iter([7, 6])):
                store.capture(lambda: {"version": "newer"})
                store.capture(lambda: {"version": "older"})
            self.assertEqual({"version": "newer"}, store.load())


if __name__ == "__main__":
    unittest.main()
