"""Coalesce live deltas into durable UTF-8 batches owned by TraceStore.

A stream header is committed before its first transport event is published.
Only text bytes enter the buffer: timestamps, usage and per-delta envelopes
remain transport concerns. Terminal handling flushes this buffer before the
store seals stream bodies. A crash can lose the uncommitted final batch.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, TypeAlias, cast

from llmfetcher.llm_types.json import JsonObject

from .trace_store import TraceStore

StreamChannel: TypeAlias = Literal["content", "reasoning", "tool_arguments"]
StreamKey: TypeAlias = tuple[str, StreamChannel, str | None]
_MAX_FRAGMENT_BYTES = 1024 * 1024
# Upper bound on how long a producer parked on the hard ceiling waits for a
# flush to free capacity before it raises instead of parking forever.
_DEFAULT_RESERVE_TIMEOUT = 30.0


@dataclass
class _StreamHead:
    """Local stream identity, published byte position and committed revision.

    ``live_bytes`` includes pending bytes; ``revision`` advances only after a
    successful store commit. ``rejected`` marks a stream whose batch the store
    refused permanently (sealed, or its revision moved): its remaining bytes are
    discarded instead of being retried forever. All fields are protected by
    TraceBuffer._lock.
    """

    stream_id: str
    live_bytes: int = 0
    revision: int = 0
    rejected: bool = False


class _StreamOpen:
    """Reservation for one in-flight stream header.

    Exactly one caller owns ``store.open_stream``; every other caller waits on
    ``done`` without holding any lock and then re-reads the committed head.
    ``error`` carries the owner's failure so waiters raise the same exception
    instead of accepting a delta without a durable header.
    """

    __slots__ = ("done", "error")

    def __init__(self) -> None:
        self.done = threading.Event()
        self.error: BaseException | None = None


class TraceBuffer:
    """Serialize per-stream batches with timer flushes and synchronous backpressure.

    State belongs to one execution. Each attempt/channel/tool tuple owns a
    separate head and bytearray, so retries and concurrent Agents never mix.

    Failure semantics: a store failure belongs to the caller whose flush raised
    it. The accepted bytes stay pending, so the next ``append``/``flush``/
    ``close`` retries them, and the first successful flush clears the retained
    error. A batch the store refuses permanently (its stream was sealed or its
    revision moved) is discarded per stream instead of being retried, so one
    dead stream never fails unrelated streams or holds the pending ceiling.
    The buffer therefore never becomes permanently unwritable.

    Lock discipline: ``_lock`` protects in-memory state only and is never held
    across store I/O, writer-thread start or writer-thread join. ``_write_lock``
    serializes every store write; when both are needed ``_write_lock`` is taken
    first, and no holder of ``_lock`` ever waits for ``_write_lock``. A producer
    that would exceed the hard pending ceiling waits on a ``Condition`` over
    ``_lock``, so its wait releases ``_lock``; the flush that frees capacity
    wakes it after releasing ``_write_lock`` and never waits for a producer.
    That wait is bounded: every event that can free capacity (a commit, a flush
    failure, ``close``) wakes it, and its deadline ends a wait no flusher can
    satisfy.
    """

    def __init__(
        self,
        store: TraceStore,
        execution_id: str,
        *,
        flush_interval: float = 0.25,
        flush_at: int = 32768,
        max_pending: int | None = None,
        reserve_timeout: float = _DEFAULT_RESERVE_TIMEOUT,
    ) -> None:
        """Configure a lazy timer, a soft pending threshold and a hard ceiling.

        Args:
            store: Session-owned durable trace boundary.
            execution_id: Execution whose attempts may open buffered streams.
            flush_interval: Positive number of seconds between timer flushes.
            flush_at: Positive total pending byte count forcing a caller flush.
            max_pending: Positive hard ceiling on accepted-but-not-durable
                bytes; defaults to four times ``flush_at``. Producers block on a
                condition above it instead of growing the buffer further.
            reserve_timeout: Positive number of seconds a producer may wait for
                capacity before it raises.

        Raises:
            ValueError: If any buffering bound is nonpositive.
        """
        if flush_interval <= 0 or flush_at <= 0:
            raise ValueError("trace flush interval and byte threshold must be positive")
        if max_pending is None:
            max_pending = flush_at * 4
        if max_pending <= 0:
            raise ValueError("trace pending ceiling must be positive")
        if reserve_timeout <= 0:
            raise ValueError("trace capacity wait bound must be positive")
        self.store: TraceStore = store
        self.execution_id: str = execution_id
        self._interval: float = flush_interval
        self._threshold: int = flush_at
        self._max_pending: int = max_pending
        self._reserve_timeout: float = reserve_timeout
        self._lock = threading.RLock()
        # Wakes producers blocked by the hard ceiling; shares _lock as its
        # underlying lock so no second lock is introduced.
        self._cond = threading.Condition(self._lock)
        # Serializes store writes (open_stream/append_chunk) and the writer
        # thread handshake; never acquired while holding _lock.
        self._write_lock = threading.RLock()
        self._pending: dict[StreamKey, bytearray] = {}
        # Accepted-but-not-durable bytes: pending bytes plus the bytes a flush
        # has claimed but not yet committed, which stay in _pending until their
        # commit succeeds. Protected by _lock; drives the hard ceiling.
        self._pending_bytes: int = 0
        self._heads: dict[StreamKey, _StreamHead] = {}
        # Headers being opened outside _lock, keyed like _heads.
        self._opening: dict[StreamKey, _StreamOpen] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # Last store failure, cleared by the next fully committed flush. Never
        # a latch: it records why a flush failed, it does not refuse later work.
        self._error: Exception | None = None
        # Failed flush attempts, used as an epoch so producers parked on the
        # ceiling raise once for the failure that stranded them without failing
        # callers that arrive after the store healed.
        self._flush_failures: int = 0
        # Streams the store refused permanently and the bytes discarded with
        # them, retained for diagnosis.
        self._rejected: dict[StreamKey, BaseException] = {}
        self._dropped_bytes: int = 0
        self._closed: bool = False
        # Set before the closing flush and cleared again if that flush fails, so
        # close() stays atomic for callers without holding _lock during I/O.
        self._closing: bool = False

    def append(self, record: Mapping[str, object]) -> None:
        """Accept a delta and annotate its nested data with stream/byte cursors.

        Args:
            record: Live envelope containing mutable JSON ``data`` with an
                attempt ID, channel, text delta and optional provisional tool ID.
                The nested data object receives stream_id/byte_start/byte_end;
                the caller publishes that same object after this method returns.

        Raises:
            ValueError: If identity, channel or text is invalid, or a fragment
                exceeds 1 MiB. Invalid input is rejected before opening a header.
            RuntimeError: If the buffer is closed, or if the hard ceiling cannot
                be met because no flush can free capacity.
            Exception: A store commit failure propagates without clearing bytes;
                the batch stays pending and the next flush retries it.
        """
        payload = record.get("data")
        if not isinstance(payload, dict):
            raise ValueError("stream record requires JSON data")
        data = cast(JsonObject, payload)
        attempt = data.get("trace_attempt_id")
        channel = data.get("channel", "content")
        delta = data.get("delta", "")
        tool = data.get("trace_tool_id") if channel == "tool_arguments" else None
        if not isinstance(attempt, str) or not attempt:
            raise ValueError("stream requires trace_attempt_id")
        if channel not in ("content", "reasoning", "tool_arguments"):
            raise ValueError("unsupported trace stream channel")
        if not isinstance(delta, str):
            raise ValueError("stream delta must be text")
        if tool is not None and not isinstance(tool, str):
            raise ValueError("trace_tool_id must be text")
        if channel == "tool_arguments" and not tool:
            raise ValueError("tool stream requires trace_tool_id")
        raw = delta.encode("utf-8")
        if len(raw) > _MAX_FRAGMENT_BYTES:
            raise ValueError("trace delta exceeds 1 MiB fragment limit")
        key: StreamKey = (attempt, cast(StreamChannel, channel), tool)
        # Header creation happens before any byte is queued, but outside _lock.
        self._open_stream_once(key, attempt, channel, tool)
        with self._lock:
            self._require_writable_locked()
            if self._heads[key].rejected:
                # The store already refused this stream, so these bytes can
                # never become durable: annotate the envelope without taking
                # capacity or moving the byte cursor.
                self._drop_locked(key, data, len(raw))
                return
            # Reserve capacity before publishing byte cursors, so the aggregate
            # accepted bytes cannot outrun the hard ceiling while several
            # producers queue for _write_lock behind a slow commit.
            self._reserve_locked(len(raw))
            head = self._heads[key]
            if head.rejected:
                # The waiting reservation may have outlived a flush that
                # rejected this stream; drop rather than queue dead bytes.
                self._drop_locked(key, data, len(raw))
                return
            data.update(
                stream_id=head.stream_id,
                byte_start=head.live_bytes,
                byte_end=head.live_bytes + len(raw),
            )
            head.live_bytes += len(raw)
            self._pending[key].extend(raw)
            self._pending_bytes += len(raw)
            # Crossing the soft threshold forces a caller flush; the hard
            # ceiling above bounds what the flush can be asked to hold.
            pressure = self._pending_bytes >= self._threshold
            wants_thread = self._thread is None and not self._stop.is_set()
        if wants_thread:
            self._start_writer()
        if pressure:
            self._flush_pending()

    def _drop_locked(self, key: StreamKey, data: JsonObject, size: int) -> None:
        """Annotate a delta whose stream the store can no longer accept.

        The envelope keeps the stream identity and a zero-length byte range so
        publishers still emit a well-formed event, but no byte is queued and no
        capacity is charged for it.
        """
        head = self._heads[key]
        data.update(
            stream_id=head.stream_id,
            byte_start=head.live_bytes,
            byte_end=head.live_bytes,
        )
        self._dropped_bytes += size

    def _fits_locked(self, size: int) -> bool:
        """Report whether ``size`` fits without waiting for a flush to drain.

        Accepted bytes stay at or below ``_max_pending``, except for one
        fragment that is itself larger than the ceiling (append caps fragments
        at 1 MiB): a delta cannot be split, so it is accepted only when the
        buffer is otherwise empty. The aggregate therefore never exceeds
        ``max(_max_pending, size)`` and a second producer waits for the drain
        instead of letting oversized fragments through.
        """
        if size > self._max_pending:
            return self._pending_bytes == 0
        return self._pending_bytes + size <= self._max_pending

    def _reserve_locked(self, size: int) -> None:
        """Wait for capacity, releasing ``_lock``, before accepting ``size``.

        A validated fragment is always accepted when nothing is pending, so it
        never blocks on itself; otherwise the aggregate stays at or below
        ``_max_pending``. Writability is re-checked after every wait, so a
        producer parked here raises the same closed error ``append`` raises
        elsewhere instead of entering a buffer that is shutting down.

        The wait is finite and woken by everything that can change its answer:
        a flush failure broadcasts its epoch, ``close`` flips writability and
        the deadline ends a wait that no flusher can satisfy. A stopped timer
        accepts nothing above the ceiling either, so the buffer cannot grow
        past it once the timer is gone.

        Raises:
            RuntimeError: If the buffer is closed/closing, if the flush that
                could free capacity failed, if the timer is stopped with the
                ceiling still exceeded, or if the capacity wait timed out.
        """
        failures = self._flush_failures
        deadline = time.monotonic() + self._reserve_timeout
        while True:
            self._require_writable_locked()
            if self._fits_locked(size):
                return
            if self._flush_failures != failures:
                # A flush failed while this producer was parked: report that
                # failure instead of waiting for capacity it could not free.
                raise RuntimeError("trace flush failed") from self._error
            if self._stop.is_set():
                # No timer flush can free capacity any more; refuse the fragment
                # instead of accepting it and growing without bound.
                raise RuntimeError("trace buffer is stopped above its pending ceiling")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("trace buffer capacity wait timed out")
            self._cond.wait(remaining)

    def _require_writable_locked(self) -> None:
        """Reject new deltas once the buffer is closing or closed.

        A retained flush failure is deliberately not checked here: it is only
        the reason the previous flush raised, and the retry decides whether it
        still applies.
        """
        if self._closed or self._closing:
            raise RuntimeError("trace buffer is closed")

    def _open_stream_once(
        self, key: StreamKey, attempt: str, channel: str, tool: str | None
    ) -> None:
        """Commit this stream's durable header exactly once, outside _lock.

        The reservation makes one caller responsible for the SQLite write; peers
        wait on its event while holding no lock. A failed open is raised to the
        owner and re-raised to waiters, so no delta is accepted without a header.
        """
        while True:
            with self._lock:
                self._require_writable_locked()
                if key in self._heads:
                    return
                reservation = self._opening.get(key)
                owner = reservation is None
                if owner:
                    reservation = self._opening[key] = _StreamOpen()
            assert reservation is not None
            if not owner:
                reservation.done.wait()
                if reservation.error is not None:
                    raise reservation.error
                continue
            try:
                identity = self.store.open_stream(
                    self.execution_id, attempt, channel, tool
                )
            except BaseException as exc:
                with self._lock:
                    self._opening.pop(key, None)
                    reservation.error = exc
                reservation.done.set()
                raise
            with self._lock:
                self._opening.pop(key, None)
                self._heads[key] = _StreamHead(identity)
                self._pending[key] = bytearray()
            reservation.done.set()
            return

    def _start_writer(self) -> None:
        """Start the single timer thread outside _lock, at most once.

        Creation and ``start()`` both happen under ``_write_lock``, which
        ``close()`` also takes before reading ``_thread``; a reserved but
        unstarted thread is therefore never observable and never joined.
        """
        with self._write_lock:
            with self._lock:
                if self._thread is not None or self._stop.is_set():
                    return
            thread = threading.Thread(
                target=self._run, daemon=True, name="angelus-trace-batches"
            )
            thread.start()
            with self._lock:
                self._thread = thread

    def _flush_pending(self) -> None:
        """Commit pending batches while holding ``_write_lock`` alone.

        Batches are claimed under _lock as immutable copies, committed without
        _lock, then their committed prefix is dropped under _lock. Each stream
        uses its expected durable revision. A store failure leaves that stream
        and all later batches pending and raises to the caller; earlier
        successful commits remain cleared, so a retry cannot duplicate their
        byte ranges, and the retained error is cleared by the next flush that
        drains the buffer.

        The failure is also broadcast to producers parked on the hard ceiling,
        because the capacity they are waiting for is exactly what this commit
        would have freed. Producers are woken only after ``_write_lock`` is
        released, so a woken producer never competes with the commit that freed
        its capacity.
        """
        try:
            with self._write_lock:
                self._commit_pending_locked()
        except BaseException as exc:
            with self._lock:
                self._flush_failures += 1
                self._error = exc
            raise
        else:
            with self._lock:
                self._error = None
        finally:
            with self._lock:
                self._cond.notify_all()

    def _commit_pending_locked(self) -> None:
        """Commit every pending batch in revision order.

        The caller holds ``_write_lock`` and never ``_lock`` across the store
        write. A batch the store refuses permanently is discarded per stream so
        the loop keeps draining the streams that can still commit.
        """
        while True:
            with self._lock:
                claimed = [
                    (
                        key,
                        self._heads[key].stream_id,
                        self._heads[key].revision,
                        bytes(raw),
                    )
                    for key, raw in self._pending.items()
                    if raw
                ]
            if not claimed:
                return
            for key, stream_id, revision, payload in claimed:
                try:
                    self.store.append_chunk(
                        stream_id, payload, expected_revision=revision
                    )
                except ValueError as exc:
                    # The stream was sealed or rolled back: this prefix can
                    # never commit, so discard it instead of retrying it into
                    # every later flush and holding the ceiling forever.
                    self._discard_rejected(key, len(payload), exc)
                    continue
                with self._lock:
                    self._heads[key].revision = revision + 1
                    del self._pending[key][: len(payload)]
                    self._pending_bytes -= len(payload)

    def _discard_rejected(self, key: StreamKey, size: int, exc: BaseException) -> None:
        """Drop one refused batch, release its bytes and mark the stream dead.

        Only ``_write_lock`` is held: the committed prefix is removed under
        ``_lock``, which keeps this in the one allowed acquisition order.
        """
        with self._lock:
            head = self._heads.get(key)
            if head is not None:
                head.rejected = True
            pending = self._pending.get(key)
            if pending is not None:
                del pending[:size]
            self._pending_bytes -= size
            self._rejected[key] = exc
            self._dropped_bytes += size

    def flush(self) -> None:
        """Commit every pending byte or raise the store write failure.

        The execution owner calls this before finalizing an attempt or marking
        interruption. Returning successfully means all accepted bytes are
        durable. A failure leaves the bytes pending and clears nothing, so this
        call is also the retry path for an earlier background failure.
        """
        self._flush_pending()

    def close(self) -> None:
        """Flush the tail and stop the timer; repeated successful closes are safe.

        The stop signal is set even when flushing fails. A failed close raises
        and keeps the pending bytes for a retry; it never reports an incomplete
        flush as saved, and it leaves the buffer retryable while refusing new
        bytes above the pending ceiling.
        """
        thread: threading.Thread | None = None
        try:
            with self._write_lock:
                with self._lock:
                    if self._closed:
                        return
                    # Refuse new deltas before the final flush so a delta
                    # accepted earlier cannot outlive the committed tail; the
                    # flag is cleared again when the flush fails.
                    self._closing = True
                    # Producers waiting for capacity must fail closed instead of
                    # waiting for a flush that will never free room for them.
                    self._cond.notify_all()
                try:
                    self._flush_pending()
                except BaseException:
                    with self._lock:
                        self._closing = False
                        self._cond.notify_all()
                    raise
                with self._lock:
                    self._closed = True
                    thread = self._thread
                    self._cond.notify_all()
        finally:
            self._stop.set()
            # A failed close leaves _closing cleared, so the stop signal and the
            # broadcast flush failure are the only state a still-waiting
            # producer can re-check; wake it here.
            with self._lock:
                self._cond.notify_all()
        if thread is not None:
            thread.join(timeout=2)

    def _run(self) -> None:
        """Flush on the timer until stopped, retrying after store errors.

        Background errors cannot reach the publisher's stack, so
        ``_flush_pending`` retains the failure and broadcasts it to producers
        parked on the ceiling. The timer itself keeps ticking: the retained
        batch gets another chance, and a transient outage heals instead of
        poisoning every later delta.
        """
        while not self._stop.wait(self._interval):
            try:
                self._flush_pending()
            except Exception:
                # Already recorded, broadcast and still pending: keep ticking so
                # a later attempt can commit the batch.
                continue
