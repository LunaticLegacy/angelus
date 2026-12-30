"""Coalesce live deltas into durable UTF-8 batches owned by TraceStore.

A stream header is committed before its first transport event is published.
Only text bytes enter the buffer: timestamps, usage and per-delta envelopes
remain transport concerns. Terminal handling flushes this buffer before the
store seals stream bodies. A crash can lose the uncommitted final batch.
"""
from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, TypeAlias, cast

from llmfetcher.llm_types.json import JsonObject

from .trace_store import TraceStore

StreamChannel: TypeAlias = Literal["content", "reasoning", "tool_arguments"]
StreamKey: TypeAlias = tuple[str, StreamChannel, str | None]
_MAX_FRAGMENT_BYTES = 1024 * 1024


@dataclass
class _StreamHead:
    """Local stream identity, published byte position and committed revision.

    ``live_bytes`` includes pending bytes; ``revision`` advances only after a
    successful store commit. Both fields are protected by TraceBuffer._lock.
    """

    stream_id: str
    live_bytes: int = 0
    revision: int = 0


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
    The first background write failure is retained and raised by subsequent
    append/flush/close calls; failed batches remain in memory for diagnosis.

    Lock discipline: ``_lock`` protects in-memory state only and is never held
    across store I/O, writer-thread start or writer-thread join. ``_write_lock``
    serializes every store write; when both are needed ``_write_lock`` is taken
    first, and no holder of ``_lock`` ever waits for ``_write_lock``. A producer
    that would exceed the hard pending ceiling waits on a ``Condition`` over
    ``_lock``, so its wait releases ``_lock``; the flush that frees capacity
    wakes it after releasing ``_write_lock`` and never waits for a producer.
    """

    def __init__(
        self,
        store: TraceStore,
        execution_id: str,
        *,
        flush_interval: float = 0.25,
        flush_at: int = 32768,
        max_pending: int | None = None,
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

        Raises:
            ValueError: If any buffering bound is nonpositive.
        """
        if flush_interval <= 0 or flush_at <= 0:
            raise ValueError("trace flush interval and byte threshold must be positive")
        if max_pending is None:
            max_pending = flush_at * 4
        if max_pending <= 0:
            raise ValueError("trace pending ceiling must be positive")
        self.store: TraceStore = store
        self.execution_id: str = execution_id
        self._interval: float = flush_interval
        self._threshold: int = flush_at
        self._max_pending: int = max_pending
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
        self._error: Exception | None = None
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
            RuntimeError: If closed or a background write has already failed.
            Exception: A store commit failure propagates without clearing bytes.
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
            # Reserve capacity before publishing byte cursors, so the aggregate
            # accepted bytes cannot outrun the hard ceiling while several
            # producers queue for _write_lock behind a slow commit.
            self._reserve_locked(len(raw))
            head = self._heads[key]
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

    def _reserve_locked(self, size: int) -> None:
        """Wait for capacity, releasing ``_lock``, before accepting ``size``.

        A fragment is always accepted when nothing is pending, so a validated
        fragment never blocks on itself; otherwise the aggregate stays at or
        below ``_max_pending``. Writability is re-checked after every wait, so a
        producer parked here raises the same closed/failed error ``append``
        raises elsewhere instead of entering a buffer that is shutting down. A
        stopped timer accepts the fragment rather than waiting for a flush that
        can no longer happen.
        """
        while True:
            if self._closed or self._closing:
                raise RuntimeError("trace buffer is closed")
            if self._error is not None:
                raise RuntimeError("trace flush failed") from self._error
            fits = self._pending_bytes == 0 or self._pending_bytes + size <= self._max_pending
            if fits:
                return
            if self._stop.is_set():
                # No timer flush can free capacity; the caller's own flush
                # below reports the store failure instead of hanging here.
                return
            self._cond.wait()

    def _require_writable_locked(self) -> None:
        """Reject new deltas on a closed buffer or after a retained failure."""
        if self._closed or self._closing:
            raise RuntimeError("trace buffer is closed")
        if self._error is not None:
            raise RuntimeError("trace flush failed") from self._error

    def _require_flushable_locked(self) -> None:
        """Reject a flush once a background write failure has been retained."""
        if self._error is not None:
            raise RuntimeError("trace flush failed") from self._error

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
        uses its expected durable revision. A failure leaves that stream and all
        later batches pending; earlier successful commits remain cleared, so a
        retry cannot duplicate their byte ranges.

        Producers blocked by the hard ceiling are woken only after
        ``_write_lock`` is released, so a woken producer never competes with
        the commit that freed its capacity.
        """
        try:
            with self._write_lock:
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
                        self.store.append_chunk(
                            stream_id, payload, expected_revision=revision
                        )
                        with self._lock:
                            self._heads[key].revision = revision + 1
                            del self._pending[key][: len(payload)]
                            self._pending_bytes -= len(payload)
        finally:
            with self._lock:
                self._cond.notify_all()

    def flush(self) -> None:
        """Commit every pending byte or raise the retained/store write failure.

        The execution owner calls this before finalizing an attempt or marking
        interruption. Returning successfully means all accepted bytes are durable.
        """
        with self._lock:
            self._require_flushable_locked()
        self._flush_pending()

    def close(self) -> None:
        """Flush the tail and stop the timer; repeated successful closes are safe.

        The stop signal is set even when flushing fails. A failed close raises
        and retains pending bytes; it never reports an incomplete flush as saved.
        """
        thread: threading.Thread | None = None
        try:
            with self._write_lock:
                with self._lock:
                    if self._closed:
                        return
                    self._require_flushable_locked()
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
            # A failed close leaves _closing cleared, so the stop signal is the
            # only state a still-waiting producer can re-check; wake it here.
            with self._lock:
                self._cond.notify_all()
        if thread is not None:
            thread.join(timeout=2)

    def _run(self) -> None:
        """Flush on the timer until stopped or the first store error is retained.

        Background errors cannot reach the publisher's stack directly. Retaining
        the first error makes the next public operation fail visibly instead.
        """
        while not self._stop.wait(self._interval):
            try:
                self._flush_pending()
            except Exception as exc:
                with self._lock:
                    self._error = exc
                    self._stop.set()
                    self._cond.notify_all()
