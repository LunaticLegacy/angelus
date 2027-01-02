"""Regression tests for the async-task descriptor lease.

No pseudo terminal is required: the descriptor life cycle is simulated with
plain ``os.pipe()`` descriptors, which is enough to reproduce the close plus
descriptor-number reuse race that the lease has to survive.
"""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import types
import unittest


PLUGIN_DIR = Path(__file__).resolve().parents[1]


class _StubActionResult:
    """Stand-in for the host result type used by the panel handlers."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        self.args = args
        self.kwargs = kwargs


def _stub_module(name: str, **attrs: object) -> types.ModuleType:
    """Register one stub module under ``name``."""
    module = types.ModuleType(name)
    module.__path__ = []  # type: ignore[attr-defined]
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


def _install_host_stubs() -> None:
    """Provide the host-only names the plugin imports at module load."""
    for name in ("angelus", "angelus.modules", "angelus.modules.plugin_module"):
        if name not in sys.modules:
            _stub_module(name)
    host = sys.modules["angelus.modules.plugin_module"]
    for attr in (
        "PluginRuntime",
        "PluginToolCategory",
        "PluginToolContribution",
        "PluginToolDefinition",
        "PluginUiActionRequest",
    ):
        if not hasattr(host, attr):
            setattr(host, attr, type(attr, (), {}))
    if not hasattr(host, "PluginUiActionResult"):
        host.PluginUiActionResult = _StubActionResult
    try:
        import llmfetcher  # noqa: F401
    except ImportError:
        _stub_module(
            "llmfetcher",
            Tool=type("Tool", (), {}),
            ToolParameter=type("ToolParameter", (), {}),
            ToolSchema=type("ToolSchema", (), {}),
        )


def _load_plugin():
    """Load the plugin module from its file path with stubbed host types."""
    _install_host_stubs()
    spec = spec_from_file_location("async_task_plugin_test", PLUGIN_DIR / "main.py")
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


module = _load_plugin()


def _try_read(fd: int, size: int = 4096) -> bytes:
    """Read whatever is immediately available on one descriptor."""
    os.set_blocking(fd, False)
    try:
        return os.read(fd, size)
    except BlockingIOError:
        return b""


def _plain_write(fd: int, data: bytes) -> int | None:
    """Write without the plugin select loop, which needs sockets on Windows."""
    try:
        return os.write(fd, data)
    except OSError:
        return None


def _close_quietly(fd: int) -> None:
    """Close a descriptor that a test may already have closed."""
    try:
        os.close(fd)
    except OSError:
        pass


class DescriptorLeaseTests(unittest.TestCase):
    """Lease behaviour in isolation, without the task service."""

    def test_lease_survives_close_and_descriptor_reuse(self):
        old_read, old_write = os.pipe()
        self.addCleanup(_close_quietly, old_read)
        lease = module._lease_descriptor(old_write)
        self.assertIsNotNone(lease)
        if not lease.owned:
            self.skipTest("platform refused os.dup for pipe descriptors")
        # The worker finishes the task and closes the registered descriptor.
        os.close(old_write)
        # A new task reuses the freed number for its own descriptor.
        new_read, new_write = os.pipe()
        self.addCleanup(_close_quietly, new_write)
        if new_read != old_write:
            self.skipTest("freed descriptor number was not reused")
        probe = os.dup(new_read)
        self.addCleanup(_close_quietly, probe)
        os.close(new_read)
        recycled_write = os.dup(new_write)
        self.addCleanup(_close_quietly, recycled_write)
        self.assertEqual(recycled_write, old_write)
        # The pending byte must reach the retired descriptor only.
        os.write(lease.fd, b"\x03")
        self.assertEqual(_try_read(old_read), b"\x03")
        self.assertEqual(_try_read(probe), b"")
        # The recycled number really is a live write end of the new pipe.
        os.write(recycled_write, b"X")
        self.assertEqual(_try_read(probe), b"X")
        lease.close()
        self.assertFalse(lease.verify())
        # Releasing the lease never closes the recycled descriptor.
        os.write(recycled_write, b"Y")
        self.assertEqual(_try_read(probe), b"Y")

    def test_lease_falls_back_when_duplication_is_refused(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, read_fd)
        self.addCleanup(_close_quietly, write_fd)
        original_dup = os.dup

        def refusing_dup(fd: int) -> int:
            raise OSError("dup refused")

        os.dup = refusing_dup
        try:
            lease = module._lease_descriptor(write_fd)
        finally:
            os.dup = original_dup
        self.assertIsNotNone(lease)
        self.assertFalse(lease.owned)
        self.assertEqual(lease.fd, write_fd)
        self.assertEqual(lease.source_fd, write_fd)
        self.assertTrue(lease.verify())
        lease.close()
        # A borrowed lease must leave the descriptor it borrowed open.
        os.write(write_fd, b"x")
        self.assertEqual(_try_read(read_fd), b"x")

    def test_lease_reports_closed_descriptor(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, read_fd)
        os.close(write_fd)
        self.assertIsNone(module._lease_descriptor(write_fd))


class InterruptDescriptorReuseTests(unittest.TestCase):
    """Service level regressions: input must not follow a reused descriptor."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state_path = Path(self._tmp.name)
        self.service = module.TaskService(
            self.state_path,
            max_workers=1,
            default_timeout_seconds=30,
            max_output_bytes=4096,
        )
        row = self.service._store.create(
            "sleep 30",
            str(self.state_path),
            "agent",
            30,
            input_mode="pty",
        )
        self.assertIsNotNone(row)
        self.task_id = row["id"]
        self.assertTrue(self.service._store.mark_running(self.task_id))
        self.read_fd, self.write_fd = os.pipe()
        self.addCleanup(_close_quietly, self.read_fd)
        self.addCleanup(_close_quietly, self.write_fd)
        # Stand in for the PTY master registered by TaskService._run.
        self.service._pty_fds[self.task_id] = self.write_fd

    def _patch_write_fd(self, replacement) -> None:
        """Install one replacement for the blocking write used by the lease."""
        original = module.TaskService._write_fd
        module.TaskService._write_fd = staticmethod(replacement)
        self.addCleanup(
            setattr, module.TaskService, "_write_fd", staticmethod(original)
        )

    def _recycling_write(self, freed: int, reused: dict[str, int]):
        """Build a write replacement that closes and recycles ``freed``."""

        def racing_write(fd: int, data: bytes) -> int | None:
            # Mirrors TaskService._run's finally block: drop the registration,
            # close the descriptor, then let the next task reuse the number.
            registered = self.service._pty_fds.pop(self.task_id, None)
            self.assertEqual(registered, freed)
            os.close(freed)
            new_read, new_write = os.pipe()
            reused["read"] = new_read
            reused["write"] = new_write
            return _plain_write(fd, data)

        return racing_write

    def _assert_byte_stayed_on_the_retired_descriptor(
        self,
        reused: dict[str, int],
        expected: bytes,
    ) -> None:
        self.addCleanup(_close_quietly, reused["read"])
        self.addCleanup(_close_quietly, reused["write"])
        self.assertIn(self.write_fd, (reused["read"], reused["write"]))
        self.assertEqual(_try_read(self.read_fd), expected)
        self.assertEqual(_try_read(reused["read"]), b"")

    def test_interrupt_byte_never_reaches_reused_descriptor(self):
        reused: dict[str, int] = {}
        self._patch_write_fd(self._recycling_write(self.write_fd, reused))
        payload = self.service.interrupt(self.task_id)
        self.assertTrue(payload["ok"], payload)
        self.assertTrue(payload["interrupted"])
        self._assert_byte_stayed_on_the_retired_descriptor(reused, b"\x03")

    def test_write_input_byte_never_reaches_reused_descriptor(self):
        reused: dict[str, int] = {}
        self._patch_write_fd(self._recycling_write(self.write_fd, reused))
        payload = self.service.write_input(self.task_id, "hello")
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["written"], 6)
        self._assert_byte_stayed_on_the_retired_descriptor(reused, b"hello\n")

    def test_write_is_skipped_after_registration_is_reclaimed(self):
        original_lease = module._lease_descriptor

        def leasing_then_reclaim(fd: int):
            lease = original_lease(fd)
            # The worker reclaims the registration right after the snapshot.
            self.service._pty_fds.pop(self.task_id, None)
            return lease

        module._lease_descriptor = leasing_then_reclaim
        self.addCleanup(setattr, module, "_lease_descriptor", original_lease)
        lease = self.service._lease_input_descriptor(self.task_id, "pty")
        self.assertIsNotNone(lease)
        written = self.service._write_leased(self.task_id, "pty", lease, b"\x03")
        self.assertIsNone(written)
        self.assertEqual(_try_read(self.read_fd), b"")


class WriteDescriptorTests(unittest.TestCase):
    """``_write_fd`` must deliver bytes on plain pipe descriptors on every OS."""

    def test_write_fd_writes_into_a_pipe(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, read_fd)
        self.addCleanup(_close_quietly, write_fd)
        os.set_blocking(write_fd, False)
        written = module.TaskService._write_fd(write_fd, b"hello\n")
        self.assertEqual(written, 6)
        self.assertEqual(_try_read(read_fd), b"hello\n")

    def test_write_fd_loops_until_a_full_pipe_is_drained(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, read_fd)
        self.addCleanup(_close_quietly, write_fd)
        os.set_blocking(write_fd, False)
        os.set_blocking(read_fd, False)
        previous_timeout = module.INPUT_WRITE_TIMEOUT_SECONDS
        module.INPUT_WRITE_TIMEOUT_SECONDS = 5.0
        self.addCleanup(
            setattr, module, "INPUT_WRITE_TIMEOUT_SECONDS", previous_timeout
        )
        payload = b"z" * 100_000
        received = bytearray()

        def drain() -> None:
            deadline = time.monotonic() + 5.0
            while len(received) < len(payload) and time.monotonic() < deadline:
                try:
                    chunk = os.read(read_fd, 65_536)
                except BlockingIOError:
                    time.sleep(0.0005)
                    continue
                if not chunk:
                    break
                received.extend(chunk)

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        written = module.TaskService._write_fd(write_fd, payload)
        reader.join(timeout=5.0)
        self.assertEqual(written, len(payload))
        self.assertEqual(bytes(received), payload)

    def test_write_fd_reports_closed_descriptor(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, read_fd)
        os.close(write_fd)
        self.assertIsNone(module.TaskService._write_fd(write_fd, b"x"))


class DrainStreamHandleTests(unittest.TestCase):
    """Drain threads must not fail when the worker closed the capture file."""

    def test_drain_stream_ignores_a_closed_capture_handle(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(_close_quietly, write_fd)
        stream = os.fdopen(read_fd, "rb", buffering=0)
        self.addCleanup(stream.close)
        os.write(write_fd, b"late output\n")
        os.close(write_fd)
        with tempfile.TemporaryDirectory() as tmp:
            handle = (Path(tmp) / "out.log").open("wb", buffering=0)
            handle.close()  # the worker closes it after a join timeout
            results = [(0, False), (0, False)]
            module.TaskService._drain_stream(stream, handle, 4096, results, 0)
        self.assertEqual(results[0], (0, False))


if __name__ == "__main__":
    unittest.main()
