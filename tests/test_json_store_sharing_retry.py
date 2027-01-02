"""Regression coverage: Windows sharing retries in the shared JSON helpers.

On Windows a lock-free reader holds the destination open without
``FILE_SHARE_DELETE``, so ``os.replace`` fails with a sharing/access violation
(WinError 32/5/33) while the read is in flight.  ``write_json`` retries the
publish and ``read_json`` retries the open a bounded number of times; every
other failure (and every failure on POSIX) is surfaced immediately.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest import mock

from angelus.modules.settings_module import json_store


def _sharing_violation(winerror: int = 32) -> PermissionError:
    """Build the error Windows raises when a rename meets an open reader."""
    error = PermissionError(13, "The process cannot access the file")
    error.winerror = winerror
    return error


class JsonStoreSharingRetryTests(unittest.TestCase):
    """Sharing violations are transient and retried; real errors are not."""

    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        delay = mock.patch.object(json_store, "_RETRY_DELAY_SECONDS", 0.0)
        delay.start()
        self.addCleanup(delay.stop)

    def test_write_json_retries_a_transient_sharing_violation(self) -> None:
        real_replace = os.replace
        attempts: list[str] = []

        def flaky_replace(source, destination):
            attempts.append(str(destination))
            if len(attempts) <= 2:
                raise _sharing_violation(32)
            real_replace(source, destination)

        path = self.root / "document.json"
        with mock.patch.object(json_store.os, "replace", flaky_replace):
            json_store.write_json(path, {"version": 2})

        self.assertEqual(3, len(attempts))
        self.assertEqual({"version": 2}, json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual([path.name], [item.name for item in self.root.iterdir()])

    def test_write_json_gives_up_after_the_retry_budget(self) -> None:
        path = self.root / "document.json"
        json_store.write_json(path, {"version": 1})
        attempts: list[int] = []

        def always_busy(source, destination):
            attempts.append(1)
            raise _sharing_violation(5)

        with (
            mock.patch.object(json_store, "_RETRY_ATTEMPTS", 3),
            mock.patch.object(json_store.os, "replace", always_busy),
        ):
            with self.assertRaises(PermissionError):
                json_store.write_json(path, {"version": 2})

        self.assertEqual(3, len(attempts))
        self.assertEqual({"version": 1}, json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual(["document.json"], [item.name for item in self.root.iterdir()])

    def test_write_json_does_not_retry_a_real_permission_error(self) -> None:
        attempts: list[int] = []

        def denied(source, destination):
            attempts.append(1)
            raise PermissionError(13, "denied by policy")

        path = self.root / "document.json"
        with mock.patch.object(json_store.os, "replace", denied):
            with self.assertRaises(PermissionError):
                json_store.write_json(path, {"version": 1})

        self.assertEqual(1, len(attempts))
        self.assertFalse(path.exists())

    def test_read_json_retries_a_transient_sharing_violation(self) -> None:
        class _BusyPath:
            def __init__(self) -> None:
                self.calls = 0

            def read_text(self, encoding: str = "utf-8") -> str:
                self.calls += 1
                if self.calls == 1:
                    raise _sharing_violation(33)
                return '{"version": 7}'

            def __str__(self) -> str:
                return "busy-document.json"

        path = _BusyPath()
        self.assertEqual({"version": 7}, json_store.read_json(path, {}))
        self.assertEqual(2, path.calls)

    def test_read_json_surfaces_a_persistent_sharing_violation(self) -> None:
        class _AlwaysBusy:
            def __init__(self) -> None:
                self.calls = 0

            def read_text(self, encoding: str = "utf-8") -> str:
                self.calls += 1
                raise _sharing_violation(32)

            def __str__(self) -> str:
                return "busy-document.json"

        path = _AlwaysBusy()
        with mock.patch.object(json_store, "_RETRY_ATTEMPTS", 3):
            with self.assertRaises(ValueError):
                json_store.read_json(path, {})
        self.assertEqual(3, path.calls)

    def test_missing_document_still_returns_default_without_retries(self) -> None:
        class _Missing:
            def __init__(self) -> None:
                self.calls = 0

            def read_text(self, encoding: str = "utf-8") -> str:
                self.calls += 1
                raise FileNotFoundError(2, "No such file", "missing.json")

            def __str__(self) -> str:
                return "missing.json"

        path = _Missing()
        self.assertEqual({"default": True}, json_store.read_json(path, {"default": True}))
        self.assertEqual(1, path.calls)

    @unittest.skipUnless(os.name == "nt", "Windows sharing-violation semantics")
    def test_write_json_publishes_while_a_reader_holds_the_document(self) -> None:
        path = self.root / "document.json"
        json_store.write_json(path, {"version": 1})
        opened = threading.Event()

        def hold_open_briefly() -> None:
            with open(path, "rb") as handle:
                handle.read()
                opened.set()
                time.sleep(0.02)

        reader = threading.Thread(target=hold_open_briefly, daemon=True)
        reader.start()
        self.assertTrue(opened.wait(10))

        with mock.patch.object(json_store, "_RETRY_DELAY_SECONDS", 0.005):
            json_store.write_json(path, {"version": 2})

        reader.join(10)
        self.assertFalse(reader.is_alive())
        self.assertEqual({"version": 2}, json.loads(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
