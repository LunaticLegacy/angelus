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


class TraceBuffer:
    """Serialize per-stream batches with timer flushes and synchronous backpressure.

    State belongs to one execution. Each attempt/channel/tool tuple owns a
    separate head and bytearray, so retries and concurrent Agents never mix.
    The first background write failure is retained and raised by subsequent
    append/flush/close calls; failed batches remain in memory for diagnosis.
    """

    def __init__(
        self,
        store: TraceStore,
        execution_id: str,
        *,
        flush_interval: float = 0.25,
        flush_at: int = 32768,
    ) -> None:
        """Configure a lazy timer and a total pending UTF-8 byte threshold.

        Args:
            store: Session-owned durable trace boundary.
            execution_id: Execution whose attempts may open buffered streams.
            flush_interval: Positive number of seconds between timer flushes.
            flush_at: Positive total pending byte count forcing a caller flush.

        Raises:
            ValueError: If either buffering bound is nonpositive.
        """
        if flush_interval <= 0 or flush_at <= 0:
            raise ValueError("trace flush interval and byte threshold must be positive")
        self.store: TraceStore = store
        self.execution_id: str = execution_id
        self._interval: float = flush_interval
        self._threshold: int = flush_at
        self._lock = threading.RLock()
        self._pending: dict[StreamKey, bytearray] = {}
        self._heads: dict[StreamKey, _StreamHead] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: Exception | None = None
        self._closed: bool = False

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
        with self._lock:
            if self._closed:
                raise RuntimeError("trace buffer is closed")
            if self._error is not None:
                raise RuntimeError("trace flush failed") from self._error
            if key not in self._heads:
                identity = self.store.open_stream(self.execution_id, attempt, channel, tool)
                self._heads[key] = _StreamHead(identity)
                self._pending[key] = bytearray()
            head = self._heads[key]
            data.update(
                stream_id=head.stream_id,
                byte_start=head.live_bytes,
                byte_end=head.live_bytes + len(raw),
            )
            head.live_bytes += len(raw)
            self._pending[key].extend(raw)
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._run, daemon=True, name="angelus-trace-batches"
                )
                self._thread.start()
            # Synchronous flushing bounds the aggregate pending bytes to the
            # threshold plus at most one validated incoming fragment.
            if sum(len(value) for value in self._pending.values()) >= self._threshold:
                self._flush_locked()

    def _flush_locked(self) -> None:
        """Commit pending batches while holding _lock, clearing only successes.

        Each stream uses its expected durable revision. A failure leaves that
        stream and all later batches pending; earlier successful commits remain
        cleared, so a retry cannot duplicate their byte ranges.
        """
        for key, raw in self._pending.items():
            if not raw:
                continue
            head = self._heads[key]
            self.store.append_chunk(
                head.stream_id, bytes(raw), expected_revision=head.revision
            )
            head.revision += 1
            raw.clear()

    def flush(self) -> None:
        """Commit every pending byte or raise the retained/store write failure.

        The execution owner calls this before finalizing an attempt or marking
        interruption. Returning successfully means all accepted bytes are durable.
        """
        with self._lock:
            if self._error is not None:
                raise RuntimeError("trace flush failed") from self._error
            self._flush_locked()

    def close(self) -> None:
        """Flush the tail and stop the timer; repeated successful closes are safe.

        The stop signal is set even when flushing fails. A failed close raises
        and retains pending bytes; it never reports an incomplete flush as saved.
        """
        try:
            with self._lock:
                if self._closed:
                    return
                self.flush()
                self._closed = True
        finally:
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        """Flush on the timer until stopped or the first store error is retained.

        Background errors cannot reach the publisher's stack directly. Retaining
        the first error makes the next public operation fail visibly instead.
        """
        while not self._stop.wait(self._interval):
            with self._lock:
                try:
                    self._flush_locked()
                except Exception as exc:
                    self._error = exc
                    self._stop.set()
