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


class _SealingStore(_FakeStore):
    """Fake store that can refuse one stream the way TraceStore seals bodies."""

    def __init__(self, **options):
        super().__init__(**options)
        self.sealed = set()

    def append_chunk(self, stream_id, raw, *, expected_revision):
        if stream_id in self.sealed:
            raise ValueError("stream is closed or revision changed")
        super().append_chunk(stream_id, raw, expected_revision=expected_revision)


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
        with self.assertRaises(ValueError):
            TraceBuffer(_FakeStore(), "e", reserve_timeout=0)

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

    def test_oversized_fragment_never_admits_a_second_fragment(self):
        gate = threading.Event()
        store = _FakeStore(block=gate)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        owner = threading.Thread(target=buffer.append, args=(_record("a", "x" * 4096),))
        owner.start()
        self.assertTrue(store.entered.wait(5), "owner never reached the store commit")

        # Another oversized fragment must not ride along: the ceiling covers the
        # one unsplittable fragment only, and everything else waits for a drain.
        oversized = threading.Thread(target=buffer.append, args=(_record("b", "y" * 4096),))
        oversized.start()
        oversized.join(0.5)
        self.assertTrue(oversized.is_alive(), "a second oversized fragment must wait")
        self.assertEqual(4096, _pending_bytes(buffer))

        gate.set()
        for thread in (owner, oversized):
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(8192, store.committed_bytes())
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
        # The first commit fails in the caller's stack, leaving the ceiling full.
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
        self.assertFalse(waiter.is_alive(), "a flush failure must wake a parked producer")
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], RuntimeError)
        self.assertEqual("trace flush failed", str(errors[0]))
        # close() reports the store failure itself: the batch is still pending
        # and retryable, so nothing was saved and nothing was poisoned.
        with self.assertRaises(OSError):
            buffer.close()

    def test_caller_flush_failure_is_retryable_and_never_poisons(self):
        store = _FakeStore(fail_times=1)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        with self.assertRaises(OSError):
            buffer.append(_record("a", "x" * 1024))
        # The failed batch stays pending instead of latching the buffer shut.
        self.assertEqual(1024, _pending_bytes(buffer))
        self.assertIsNotNone(buffer._error)

        # The next flush retries the same bytes and clears the retained failure.
        buffer.flush()
        self.assertEqual(1024, store.committed_bytes())
        self.assertEqual(0, _pending_bytes(buffer))
        self.assertIsNone(buffer._error)

        # Later deltas are accepted and made durable as well.
        buffer.append(_record("a", "y" * 100))
        buffer.flush()
        self.assertEqual(1124, store.committed_bytes())
        buffer.close()

    def test_background_flush_failure_recovers_when_the_store_heals(self):
        store = _FakeStore(fail_times=2)
        buffer = TraceBuffer(store, "e", flush_interval=0.01, flush_at=1024, max_pending=1024)
        # Below the soft threshold: only the background timer commits it.
        buffer.append(_record("a", "x" * 100))
        self.assertEqual(100, _pending_bytes(buffer))
        self.assertTrue(
            _wait_until(lambda: store.committed_bytes() == 100, timeout=5),
            "the timer must retry a failed flush instead of poisoning the buffer",
        )
        self.assertEqual(0, _pending_bytes(buffer))
        self.assertIsNone(buffer._error)

        buffer.append(_record("a", "y" * 100))
        buffer.flush()
        self.assertEqual(200, store.committed_bytes())
        buffer.close()

    def test_sealed_stream_is_dropped_per_key_without_poisoning_the_buffer(self):
        store = _SealingStore()
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        buffer.append(_record("a", "x" * 1024))
        self.assertEqual(1024, store.committed_bytes())

        # The store seals that stream body; a late delta for it can never commit.
        store.sealed.add("e:a:content:None")
        buffer.append(_record("a", "y" * 512))
        buffer.flush()
        self.assertEqual(0, _pending_bytes(buffer))
        self.assertEqual(512, buffer._dropped_bytes)
        self.assertIsNone(buffer._error)
        self.assertIn(("a", "content", None), buffer._rejected)

        # The dead stream is annotated but neither charged nor retried.
        buffer.append(_record("a", "z" * 2048))
        self.assertEqual(0, _pending_bytes(buffer))
        self.assertEqual(2560, buffer._dropped_bytes)

        # Unrelated streams keep using the same buffer.
        buffer.append(_record("b", "w" * 1024))
        buffer.flush()
        self.assertEqual(2048, store.committed_bytes())
        buffer.close()
        self.assertIsNone(buffer._error)

    def test_stopped_buffer_never_grows_past_the_ceiling(self):
        store = _FakeStore(fail_times=None)
        buffer = TraceBuffer(store, "e", flush_interval=60, flush_at=1024, max_pending=1024)
        with self.assertRaises(OSError):
            buffer.append(_record("a", "x" * 1024))
        with self.assertRaises(OSError):
            buffer.close()  # the tail cannot be flushed, so the timer stops

        # No timer can free capacity any more: further deltas are refused rather
        # than accepted without bound, and nothing is parked on a dead flusher.
        for size in (512, 4096, 512):
            with self.assertRaises(RuntimeError):
                buffer.append(_record("b", "y" * size))
            self.assertEqual(1024, _pending_bytes(buffer))

        # The retained batch stays retryable once the store heals.
        store.fail_times = 0
        buffer.close()
        self.assertEqual(1024, store.committed_bytes())
        self.assertEqual(0, _pending_bytes(buffer))

    def test_capacity_wait_is_bounded_when_no_flush_can_drain(self):
        gate = threading.Event()
        store = _FakeStore(block=gate)
        buffer = TraceBuffer(
            store, "e", flush_interval=60, flush_at=1024, max_pending=1024, reserve_timeout=0.2
        )
        owner = threading.Thread(target=buffer.append, args=(_record("a", "x" * 1024),))
        owner.start()
        self.assertTrue(store.entered.wait(5), "owner never reached the store commit")

        errors = []

        def wait_for_capacity():
            try:
                buffer.append(_record("b", "y" * 1024))
            except BaseException as exc:
                errors.append(exc)

        waiter = threading.Thread(target=wait_for_capacity)
        waiter.start()
        waiter.join(5)
        self.assertFalse(waiter.is_alive(), "a stalled flush must not park a producer forever")
        self.assertEqual(1, len(errors))
        self.assertIsInstance(errors[0], RuntimeError)
        self.assertIn("timed out", str(errors[0]))
        self.assertEqual(1024, _pending_bytes(buffer))

        gate.set()
        owner.join(10)
        self.assertFalse(owner.is_alive())
        buffer.close()
        self.assertEqual(1024, store.committed_bytes())
