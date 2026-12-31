"""Hard-ceiling backpressure and waiter wake-up regressions for TraceBuffer."""
import threading
import time
import unittest
from angelus.modules.execution_module.trace_buffer import TraceBuffer


class _FakeStore:
    """Minimal TraceStore stand-in with injectable commit behavior.

    ``fail_times`` counts commit failures to raise before succeeding; ``None``
    fails every commit. ``block`` parks every commit until the event is set,
    which is how the tests simulate a slow SQLite transaction.
    """

    def __init__(self, *, fail_times=0, block=None, delay=0.0):
        self.fail_times = fail_times
        self.block = block
        self.delay = delay
        self.entered = threading.Event()
        self.commits = []
        self._lock = threading.Lock()

    def open_stream(self, execution_id, attempt, channel, tool):
        return f"{execution_id}:{attempt}:{channel}:{tool}"

    def append_chunk(self, stream_id, raw, *, expected_revision):
        if self.block is not None:
            self.entered.set()
            self.block.wait(10)
        if self.delay:
            time.sleep(self.delay)
        with self._lock:
            if self.fail_times is None or self.fail_times > 0:
                if self.fail_times is not None:
                    self.fail_times -= 1
                raise OSError("store unavailable")
            self.commits.append((stream_id, expected_revision, len(raw)))

    def committed_bytes(self):
        with self._lock:
            return sum(size for _, _, size in self.commits)


def _record(attempt, text):
    return {"data": {"trace_attempt_id": attempt, "channel": "content", "delta": text}}


def _pending_bytes(buffer):
    """Read the accepted-but-not-durable counter under its own lock."""
    with buffer._lock:
        return buffer._pending_bytes


def _wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.001)
    return predicate()


class TraceBufferBackpressureTests(unittest.TestCase):
    def test_default_ceiling_is_four_times_the_soft_threshold(self):
        self.assertEqual(4000, TraceBuffer(_FakeStore(), "e", flush_at=1000)._max_pending)
        with self.assertRaises(ValueError):
            TraceBuffer(_FakeStore(), "e", max_pending=0)

    def test_hard_ceiling_blocks_a_producer_queued_behind_a_slow_commit(self):
        gate = threading.Event()
        store = _FakeStore(block=gate)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=2048)
        owner = threading.Thread(target=buffer.append, args=(_record("a", "x" * 1024),))
        owner.start()
        self.assertTrue(store.entered.wait(5), "owner never reached the store commit")
        self.assertEqual(1024, _pending_bytes(buffer))

        queued = threading.Thread(target=buffer.append, args=(_record("b", "y" * 1024),))
        queued.start()
        # The queued producer appends and then blocks on _write_lock, so its
        # bytes count against the ceiling while the owner's commit is in flight.
        self.assertTrue(_wait_until(lambda: _pending_bytes(buffer) == 2048))

        blocked = threading.Thread(target=buffer.append, args=(_record("c", "z" * 1024),))
        blocked.start()
        blocked.join(0.5)
        self.assertTrue(blocked.is_alive(), "producer above the ceiling must block")
        self.assertEqual(2048, _pending_bytes(buffer))

        gate.set()
        for thread in (owner, queued, blocked):
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(3072, store.committed_bytes())
        self.assertEqual(0, _pending_bytes(buffer))
        buffer.close()

    def test_lone_fragment_larger_than_the_ceiling_still_makes_progress(self):
        gate = threading.Event()
        store = _FakeStore(block=gate)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        big = "x" * 4096
        owner = threading.Thread(target=buffer.append, args=(_record("a", big),))
        owner.start()
        self.assertTrue(store.entered.wait(5), "owner never reached the store commit")
        # A fragment bigger than the ceiling is accepted when nothing is pending,
        # so it never blocks on itself.
        self.assertEqual(4096, _pending_bytes(buffer))

        follower = threading.Thread(target=buffer.append, args=(_record("b", "y" * 1024),))
        follower.start()
        follower.join(0.5)
        self.assertTrue(follower.is_alive(), "follower must wait for the ceiling")

        gate.set()
        for thread in (owner, follower):
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(5120, store.committed_bytes())
        buffer.close()

    def test_concurrent_producers_never_exceed_the_hard_ceiling(self):
        store = _FakeStore(delay=0.002)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=2048)
        workers, rounds = 8, 6
        peak = [0]
        sampling = threading.Event()

        def sample():
            while not sampling.is_set():
                peak[0] = max(peak[0], _pending_bytes(buffer))
                time.sleep(0.0005)

        def write(worker):
            for index in range(rounds):
                buffer.append(_record(f"a{worker}", f"{worker}:{index}".ljust(500, "x")))

        sampler = threading.Thread(target=sample)
        sampler.start()
        writers = [threading.Thread(target=write, args=(worker,)) for worker in range(workers)]
        try:
            for thread in writers:
                thread.start()
            for thread in writers:
                thread.join(30)
                self.assertFalse(thread.is_alive())
        finally:
            sampling.set()
            sampler.join(5)
        self.assertLessEqual(peak[0], 2048)
        buffer.close()
        self.assertEqual(workers * rounds * 500, store.committed_bytes())
        self.assertEqual(0, _pending_bytes(buffer))

    def test_close_wakes_a_producer_waiting_for_capacity(self):
        store = _FakeStore(fail_times=1)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        # The first commit fails in the caller's stack, leaving the ceiling full
        # while no background failure has been retained yet.
        with self.assertRaises(OSError):
            buffer.append(_record("a", "x" * 1024))
        self.assertEqual(1024, _pending_bytes(buffer))

        errors = []

        def wait_for_capacity():
            try:
                buffer.append(_record("b", "y" * 1024))
            except BaseException as exc:
                errors.append(exc)

        waiter = threading.Thread(target=wait_for_capacity)
        waiter.start()
        waiter.join(0.2)
        self.assertTrue(waiter.is_alive(), "producer should be parked above the ceiling")
        buffer.close()
        waiter.join(5)
        self.assertFalse(waiter.is_alive(), "close() must wake a parked producer")
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], RuntimeError)
        self.assertEqual("trace buffer is closed", str(errors[0]))
        self.assertEqual(1024, store.committed_bytes())

    def test_background_failure_wakes_a_producer_waiting_for_capacity(self):
        store = _FakeStore(fail_times=None)
        buffer = TraceBuffer(store, "e", flush_interval=0.01, flush_at=1024, max_pending=1024)
        with self.assertRaises(OSError):
            buffer.append(_record("a", "x" * 1024))
        self.assertEqual(1024, _pending_bytes(buffer))

        errors = []

        def wait_for_capacity():
            try:
                buffer.append(_record("b", "y" * 1024))
            except BaseException as exc:
                errors.append(exc)

        waiter = threading.Thread(target=wait_for_capacity)
        waiter.start()
        waiter.join(10)
        self.assertFalse(waiter.is_alive(), "a retained failure must wake a parked producer")
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], RuntimeError)
        self.assertEqual("trace flush failed", str(errors[0]))
        with self.assertRaises(RuntimeError):
            buffer.close()
