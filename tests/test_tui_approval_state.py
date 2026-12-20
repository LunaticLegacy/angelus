"""Tests for MCP approval transport and TUI approval state normalization."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from angelus.tui.client import AngelusClientError, HttpBackendClient
from angelus.tui.contract import RunStatus, SessionBrief, StreamFrame
from angelus.tui.state.events import KIND_APPROVAL, normalize_frame
from angelus.tui.state.store import AppStore

BASE_URL = "http://angelus.test"


def _make_client(handler: Any) -> HttpBackendClient:
    """Build an HttpBackendClient backed by an httpx MockTransport."""
    return HttpBackendClient(BASE_URL, transport=httpx.MockTransport(handler))


def _json_body(request: httpx.Request) -> dict[str, Any]:
    """Decode one request JSON body."""
    return json.loads(request.content.decode("utf-8"))


def _ephemeral(seq: int, event_type: str, *, frame_agent: str = "", **data: object) -> StreamFrame:
    """Build one ephemeral lifecycle frame shaped like the backend stream."""
    return StreamFrame(
        channel="lifecycle",
        cursor=seq,
        event={
            "event": "lifecycle",
            "type": event_type,
            "agent": frame_agent,
            "message": "",
            "usage": {},
            "ephemeral": True,
            "ephemeral_sequence": seq,
            "data": dict(data),
        },
    )


def _requested(seq: int, approval_id: str = "ap-1", **overrides: object) -> StreamFrame:
    """Build an ephemeral ``mcp_approval_requested`` frame."""
    data: dict[str, object] = {
        "id": approval_id,
        "server": "files",
        "agent": "worker-1",
        "capability": "sampling",
        "details": {"prompt": "read /tmp/a"},
        "created_at": 123.5,
    }
    data.update(overrides)
    return _ephemeral(seq, "mcp_approval_requested", frame_agent="worker-1", **data)


def _resolved(seq: int, approval_id: str = "ap-1", **overrides: object) -> StreamFrame:
    """Build an ephemeral ``mcp_approval_resolved`` frame."""
    data: dict[str, object] = {
        "id": approval_id,
        "server": "files",
        "agent": "worker-1",
        "capability": "sampling",
        "decision": "allow",
        "fields": [],
    }
    data.update(overrides)
    return _ephemeral(seq, "mcp_approval_resolved", frame_agent="worker-1", **data)


def _store(max_buffers: int = 4) -> AppStore:
    """Build a store with three idle sessions."""
    store = AppStore(max_buffers=max_buffers)
    store.set_sessions(
        [
            SessionBrief(id="a", name="Alpha", status="idle"),
            SessionBrief(id="b", name="Beta", status="idle"),
            SessionBrief(id="c", name="Gamma", status="idle"),
        ]
    )
    return store


# --------------------------------------------------------------------- client
def test_resolve_mcp_approval_posts_quoted_path_and_body():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "session_id": "session/one",
                    "approval_id": "ap/1",
                    "decision": "allow",
                    "remember": True,
                    "fields": [],
                },
            )

        client = _make_client(handler)
        try:
            receipt = await client.resolve_mcp_approval(
                "session/one", "ap/1", decision="allow", remember=True
            )
        finally:
            await client.aclose()

        assert receipt["decision"] == "allow"
        assert receipt["approval_id"] == "ap/1"
        assert len(requests) == 1
        request = requests[0]
        assert request.method == "POST"
        assert (
            request.url.raw_path
            == b"/api/runs/session%2Fone/mcp-approvals/ap%2F1"
        )
        body = _json_body(request)
        assert body == {"decision": "allow", "remember": True}
        assert "content" not in body

    asyncio.run(scenario())


def test_resolve_mcp_approval_sends_content_only_when_provided():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "session_id": "s1",
                    "approval_id": "ap-2",
                    "decision": "reject",
                    "remember": False,
                    "fields": ["answer"],
                },
            )

        client = _make_client(handler)
        try:
            await client.resolve_mcp_approval(
                "s1",
                "ap-2",
                decision="reject",
                content={"answer": "no"},
            )
        finally:
            await client.aclose()

        assert requests[0].url.raw_path == b"/api/runs/s1/mcp-approvals/ap-2"
        assert _json_body(requests[0]) == {
            "decision": "reject",
            "remember": False,
            "content": {"answer": "no"},
        }

    asyncio.run(scenario())


def test_resolve_mcp_approval_maps_http_error_to_client_error():
    async def scenario():
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                409, json={"detail": "Session has no execution attempt"}
            )

        client = _make_client(handler)
        try:
            with pytest.raises(AngelusClientError) as excinfo:
                await client.resolve_mcp_approval("s1", "ap-1", decision="allow")
        finally:
            await client.aclose()

        exc = excinfo.value
        assert exc.status_code == 409
        assert exc.detail == "Session has no execution attempt"
        assert "409" in str(exc)

    asyncio.run(scenario())


def test_resolve_mcp_approval_maps_transport_error_without_status():
    async def scenario():
        async def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused", request=request)

        client = _make_client(handler)
        try:
            with pytest.raises(AngelusClientError) as excinfo:
                await client.resolve_mcp_approval("s1", "ap-1", decision="reject")
        finally:
            await client.aclose()

        exc = excinfo.value
        assert exc.status_code is None
        assert exc.detail is not None
        assert "ConnectError" in exc.detail

    asyncio.run(scenario())


# ---------------------------------------------------------- event normalization
def test_ephemeral_approval_requested_becomes_visible_timeline_event():
    frame = _requested(7)
    result = normalize_frame(frame)

    assert result.ephemeral_cursor == 7
    assert result.delta is None
    event = result.event
    assert event is not None
    assert event.kind == KIND_APPROVAL
    assert event.source == "lifecycle"
    assert event.type == "mcp_approval_requested"
    assert event.hidden is False
    assert event.agent == "worker-1"
    assert event.message == "files · sampling"
    assert event.data["id"] == "ap-1"
    assert event.data["server"] == "files"
    assert event.data["capability"] == "sampling"
    assert event.data["details"] == {"prompt": "read /tmp/a"}
    assert event.data["created_at"] == 123.5


def test_ephemeral_approval_resolved_becomes_visible_timeline_event():
    frame = _resolved(8, decision="reject")
    result = normalize_frame(frame)

    assert result.ephemeral_cursor == 8
    event = result.event
    assert event is not None
    assert event.kind == KIND_APPROVAL
    assert event.source == "lifecycle"
    assert event.type == "mcp_approval_resolved"
    assert event.hidden is False
    assert event.agent == "worker-1"
    assert event.message == "files · sampling · reject"
    assert event.data["id"] == "ap-1"
    assert event.data["decision"] == "reject"


def test_ephemeral_stream_delta_behavior_is_preserved():
    frame = StreamFrame(
        channel="lifecycle",
        event={
            "ephemeral": True,
            "type": "agent:stream_delta",
            "ephemeral_sequence": 9,
            "data": {"delta": "x", "channel": "content", "round": 1},
        },
    )
    result = normalize_frame(frame)
    assert result.event is None
    assert result.ephemeral_cursor == 9
    assert result.delta is not None
    assert result.delta.delta == "x"


# --------------------------------------------------------------- store lifecycle
def test_store_tracks_pending_approvals_and_dedupes_replay():
    store = _store()
    store.set_active_session("a")
    frame = _requested(1)

    store.apply_frame("a", frame)
    assert store.buffer("a").ephemeral_cursor == 1
    assert store.state.approvals == [
        {
            "session_id": "a",
            "id": "ap-1",
            "server": "files",
            "agent": "worker-1",
            "capability": "sampling",
            "details": {"prompt": "read /tmp/a"},
            "created_at": 123.5,
        }
    ]

    # Reconnect/replay of the same event must not duplicate queue or timeline.
    store.apply_frame("a", frame)
    assert len(store.state.approvals) == 1
    assert len(store.buffer("a").approvals) == 1
    approval_rows = [row for row in store.state.timeline if row.kind == KIND_APPROVAL]
    assert len(approval_rows) == 1
    assert approval_rows[0].type == "mcp_approval_requested"


def test_store_resolved_event_removes_pending_approval():
    store = _store()
    store.set_active_session("a")
    store.apply_frame("a", _requested(1))
    store.apply_frame("a", _requested(2, "ap-2", server="git"))

    assert [item["id"] for item in store.state.approvals] == ["ap-1", "ap-2"]

    store.apply_frame("a", _resolved(3, "ap-1"))
    assert [item["id"] for item in store.state.approvals] == ["ap-2"]
    assert [item["id"] for item in store.buffer("a").approvals] == ["ap-2"]

    types = [row.type for row in store.state.timeline if row.kind == KIND_APPROVAL]
    assert types == [
        "mcp_approval_requested",
        "mcp_approval_requested",
        "mcp_approval_resolved",
    ]

    # Replaying the resolved event is harmless.
    store.apply_frame("a", _resolved(3, "ap-1"))
    assert [item["id"] for item in store.state.approvals] == ["ap-2"]


def test_approvals_restore_on_session_switch_and_remove_helper():
    store = _store()
    store.set_active_session("a")
    store.apply_frame("a", _requested(1, "ap-a"))

    store.set_active_session("b")
    assert store.state.approvals == []
    store.apply_frame("b", _requested(1, "ap-b"))
    assert [item["id"] for item in store.state.approvals] == ["ap-b"]

    store.set_active_session("a")
    assert [item["id"] for item in store.state.approvals] == ["ap-a"]

    assert store.remove_approval("a", "ap-a") is True
    assert store.state.approvals == []
    assert store.remove_approval("a", "ap-a") is False

    store.set_active_session("b")
    assert [item["id"] for item in store.state.approvals] == ["ap-b"]
    assert store.remove_approval("missing", "ap-b") is False


def test_new_execution_resets_stale_approvals():
    store = _store()
    store.set_active_session("a")
    store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e1"))
    store.apply_frame("a", _requested(1, "ap-1"))
    assert len(store.state.approvals) == 1

    # A new status execution id clears the previous attempt's queue.
    store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e2"))
    assert store.state.approvals == []
    assert store.buffer("a").approvals == []

    # A frame that moves the stream onto a newer execution also clears it.
    store.apply_frame("a", _requested(2, "ap-2"))
    assert len(store.state.approvals) == 1
    new_execution = StreamFrame(
        channel="lifecycle",
        cursor=3,
        event={
            "execution_id": "e3",
            "ephemeral": True,
            "type": "agent:stream_delta",
            "ephemeral_sequence": 3,
            "data": {"delta": "hi", "channel": "content", "round": 1},
        },
    )
    store.apply_frame("a", new_execution)
    assert store.state.approvals == []
    assert store.buffer("a").approvals == []
