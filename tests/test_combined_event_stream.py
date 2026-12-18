"""Regression tests for the combined graph+lifecycle SSE route."""
from __future__ import annotations

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import session_console


def _graph_event(sequence: int) -> dict[str, object]:
    """Build one normalized run-graph event."""
    return {"kind": "angelus.run-graph-event", "sequence": sequence, "type": "node.activity", "data": {}}


def _durable(seq: int) -> dict[str, object]:
    """Build one durable lifecycle fact."""
    return {"seq": seq, "type": "agent:round", "data": {}}


def _live(sequence: int) -> dict[str, object]:
    """Build one ephemeral lifecycle delta."""
    return {"type": "agent:stream_delta", "ephemeral": True, "ephemeral_sequence": sequence, "data": {"delta": str(sequence)}}


def _status(state: str = "idle", execution_id: str = "run-1") -> SimpleNamespace:
    """Build the minimal execution status read by the combined route."""
    return SimpleNamespace(state=state, execution_id=execution_id)


def _request(service: object, status: object) -> SimpleNamespace:
    """Wrap a stub projection service in the request shape the route expects."""
    core = SimpleNamespace(execution_service=SimpleNamespace(status=lambda _session_id: status), console_service=service)
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(angelus_core=core)))


def _frames(body: str) -> list[dict[str, object]]:
    """Decode JSON data frames, ignoring SSE comments and blank separators."""
    frames: list[dict[str, object]] = []
    for raw in body.split("\n\n"):
        cleaned = raw.strip()
        if not cleaned or cleaned.startswith(":"):
            continue
        data = "\n".join(line[len("data: "):] for line in cleaned.split("\n") if line.startswith("data: "))
        frames.append(json.loads(data))
    return frames


class _StubService:
    """Serve independent graph, durable lifecycle and ephemeral channels."""

    def __init__(
        self,
        *,
        graph: list[dict[str, object]] | None = None,
        durable: list[dict[str, object]] | None = None,
        live: list[dict[str, object]] | None = None,
        ephemeral_cursor: int =0,
        graph_execution_id: str = "run-1",
        graph_page_size: int | None = None,
        durable_page_size: int | None = None,
    ) -> None:
        self.graph = list(graph or [])
        self.durable = list(durable or [])
        self.live = list(live or [])
        self.ephemeral_start = ephemeral_cursor
        self.graph_execution_id = graph_execution_id
        self.graph_page_size = graph_page_size
        self.durable_page_size = durable_page_size
        self.graph_calls: list[tuple[str, int, str | None]] = []
        self.durable_calls: list[int] = []
        self.live_calls: list[int] = []

    def ephemeral_cursor(self, _session_id: str) -> int:
        return self.ephemeral_start

    def ephemeral_events(self, _session_id: str, cursor: int =0) -> dict[str, object]:
        self.live_calls.append(cursor)
        pending = [event for event in self.live if int(event["ephemeral_sequence"]) > cursor]
        return {"events": pending, "next_cursor": cursor + len(pending)}

    def events(self, _session_id: str, cursor: int =0, limit: int =200) -> dict[str, object]:
        self.durable_calls.append(cursor)
        pending = [event for event in self.durable if int(event.get("seq",0)) > cursor]
        page = pending[: self.durable_page_size] if self.durable_page_size else pending
        more = bool(self.durable_page_size and len(pending) > self.durable_page_size)
        return {"events": page, "next_cursor": cursor + len(page), "has_more": more}

    def graph_events(self, session_id: str, cursor: int =0, execution_id: str | None = None) -> dict[str, object]:
        self.graph_calls.append((session_id, cursor, execution_id))
        pending = [event for event in self.graph if int(event["sequence"]) > cursor]
        page = pending[: self.graph_page_size] if self.graph_page_size else pending
        more = bool(self.graph_page_size and len(pending) > self.graph_page_size)
        return {"events": page, "next_cursor": cursor + len(page), "has_more": more, "execution_id": self.graph_execution_id}


class _GraphFailureService(_StubService):
    """Stub whose graph channel is unavailable while lifecycle still works."""

    def graph_events(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise LookupError("no execution attempt")


class _LifecycleFailureService(_StubService):
    """Stub whose lifecycle channel is unavailable while graph still works."""

    def ephemeral_events(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise RuntimeError("live unavailable")

    def events(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise RuntimeError("journal unavailable")


class CombinedEventStreamTests(unittest.TestCase):
    """Pin cursor, replay, closure and channel-isolation behavior."""

    def _body(self, service: object, *, status: object | None = None, query: str = "") -> object:
        """Open the combined stream once and return its complete HTTP response."""
        app = FastAPI()
        app.include_router(session_console.router)
        current = status or _status()
        app.state.angelus_core = SimpleNamespace(
            execution_service=SimpleNamespace(status=lambda _session_id: current),
            console_service=service,
        )
        with TestClient(app) as client:
            return client.get("/api/sessions/s1/events/combined" + query)

    def test_combined_frames_wrap_graph_and_lifecycle_channels(self) -> None:
        """Graph and lifecycle frames share one SSE body with explicit channels."""
        service = _StubService(
            graph=[_graph_event(1), _graph_event(2)],
            durable=[_durable(1), _durable(2)],
            live=[_live(1)],
        )
        response = self._body(service)
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        self.assertEqual("no-cache", response.headers["cache-control"])
        self.assertEqual("no", response.headers["x-accel-buffering"])
        frames = _frames(response.text)
        self.assertTrue(all({"channel", "cursor", "event"} <= set(frame) for frame in frames))
        lifecycle = [frame for frame in frames if frame["channel"] == "lifecycle"]
        graph = [frame for frame in frames if frame["channel"] == "graph"]
        control = [frame for frame in frames if frame["channel"] == "control"]
        self.assertEqual(3, len(lifecycle), lifecycle)
        self.assertEqual(2, len(graph), graph)
        self.assertEqual(1, len(control), control)
        # The lifecycle channel drains live deltas before durable facts.
        self.assertTrue(lifecycle[0]["event"].get("ephemeral"))
        self.assertEqual(1, lifecycle[0]["cursor"])
        self.assertEqual([1,2], [frame["cursor"] for frame in lifecycle[1:]])
        self.assertEqual([1,2], [frame["event"]["sequence"] for frame in graph])
        self.assertEqual([1,2], [frame["cursor"] for frame in graph])
        closed = control[0]
        self.assertTrue(closed["closed"])
        self.assertTrue(closed["event"]["closed"])
        self.assertEqual("closed", closed["event"]["type"])
        self.assertEqual("inactive", closed["event"]["reason"])

    def test_each_channel_resumes_from_its_own_cursor(self) -> None:
        """Passing graph/event/ephemeral cursors filters only its own channel."""
        service = _StubService(
            graph=[_graph_event(1), _graph_event(2), _graph_event(3)],
            durable=[_durable(1), _durable(2), _durable(3)],
            live=[_live(1), _live(2)],
        )
        response = self._body(service, query="?graph_cursor=2&event_cursor=1&ephemeral_cursor=1")
        frames = _frames(response.text)
        graph = [frame for frame in frames if frame["channel"] == "graph"]
        lifecycle = [frame for frame in frames if frame["channel"] == "lifecycle"]
        self.assertEqual([3], [frame["cursor"] for frame in graph])
        self.assertEqual(3, graph[0]["event"]["sequence"])
        self.assertTrue(lifecycle[0]["event"].get("ephemeral"))
        self.assertEqual(2, lifecycle[0]["cursor"])
        self.assertEqual([2,3], [frame["cursor"] for frame in lifecycle[1:]])
        self.assertEqual(1, len([frame for frame in frames if frame["channel"] == "control"]))

    def test_inactive_execution_drains_paginated_channels_before_single_close(self) -> None:
        """Both channels finish every page before exactly one control.closed."""
        service = _StubService(
            graph=[_graph_event(1), _graph_event(2)],
            durable=[_durable(1), _durable(2)],
            live=[_live(1)],
            graph_page_size=1,
            durable_page_size=1,
        )
        response = self._body(service)
        frames = _frames(response.text)
        self.assertNotIn(": keep-alive", response.text)
        graph = [frame for frame in frames if frame["channel"] == "graph"]
        lifecycle = [frame for frame in frames if frame["channel"] == "lifecycle"]
        control = [frame for frame in frames if frame["channel"] == "control"]
        self.assertEqual([1,2], [frame["event"]["sequence"] for frame in graph])
        self.assertEqual([1,2], [frame["cursor"] for frame in lifecycle[1:]])
        self.assertEqual(1, len(control))
        self.assertIs(control[0], frames[-1])

    def test_explicit_execution_id_replays_and_closes_while_active(self) -> None:
        """A historical execution replays its graph then ends even when active."""
        service = _StubService(graph=[_graph_event(1), _graph_event(2)])
        response = self._body(service, status=_status("running"), query="?execution_id=run-1")
        frames = _frames(response.text)
        graph = [frame for frame in frames if frame["channel"] == "graph"]
        control = [frame for frame in frames if frame["channel"] == "control"]
        self.assertEqual([1,2], [frame["event"]["sequence"] for frame in graph])
        self.assertEqual(1, len(control))
        self.assertTrue(control[0]["closed"])
        self.assertEqual("execution_replay", control[0]["event"]["reason"])
        self.assertEqual(("s1",0, "run-1"), service.graph_calls[0])

    def test_one_channel_failure_does_not_break_the_other_channel(self) -> None:
        """An unavailable channel stays isolated from the surviving channel."""
        service = _GraphFailureService(durable=[_durable(1)], live=[_live(1)])
        response = self._body(service)
        frames = _frames(response.text)
        lifecycle = [frame for frame in frames if frame["channel"] == "lifecycle"]
        self.assertEqual([1,1], [frame["cursor"] for frame in lifecycle])
        self.assertEqual(1, len([frame for frame in frames if frame["channel"] == "control"]))
        service = _LifecycleFailureService(graph=[_graph_event(1)])
        response = self._body(service)
        frames = _frames(response.text)
        graph = [frame for frame in frames if frame["channel"] == "graph"]
        self.assertEqual([1], [frame["event"]["sequence"] for frame in graph])
        self.assertEqual(1, len([frame for frame in frames if frame["channel"] == "control"]))

    def test_active_stream_emits_keep_alive_then_sleeps_250ms(self) -> None:
        """An idle active poll keeps the single connection alive for250ms."""
        class _StopPolling(Exception):
            pass
        delays: list[float] = []
        chunks: list[bytes] = []
        def stop(delay: float) -> None:
            delays.append(delay)
            raise _StopPolling
        request = _request(_StubService(), _status("running"))
        response = session_console.events_combined(
            "s1", request, graph_cursor=0, event_cursor=0, ephemeral_cursor=None)
        async def drain() -> None:
            async for chunk in response.body_iterator: # type: ignore[attr-defined]
                chunks.append(chunk)
        with patch.object(session_console, "time", SimpleNamespace(sleep=stop)):
            with self.assertRaises(_StopPolling):
                asyncio.run(drain())
        self.assertEqual([0.25], delays)
        self.assertEqual(": keep-alive\n\n", chunks[0].decode() if isinstance(chunks[0], bytes) else chunks[0])

    def test_legacy_graph_and_lifecycle_routes_remain_registered(self) -> None:
        """The combined route is additive; the old two routes must stay."""
        paths = {route.path for route in session_console.router.routes}
        self.assertIn("/api/sessions/{session_id}/graph/events", paths)
        self.assertIn("/api/sessions/{session_id}/events/stream", paths)
        self.assertIn("/api/sessions/{session_id}/events/combined", paths)


if __name__ == "__main__": unittest.main()
