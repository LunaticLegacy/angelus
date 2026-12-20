"""Tests for the Angelus TUI HTTP/SSE transport client."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from angelus.tui.client import AngelusClientError, HttpBackendClient
from angelus.tui.contract import (
    BackendClient,
    MessageCard,
    RunStatus,
    SessionBrief,
    StreamFrame,
)

BASE_URL = "http://angelus.test"


def _make_client(
    handler: Any,
    *,
    base_url: str = BASE_URL,
    **kwargs: Any,
) -> HttpBackendClient:
    """Build an HttpBackendClient backed by an httpx MockTransport."""
    return HttpBackendClient(base_url, transport=httpx.MockTransport(handler), **kwargs)


def _json_body(request: httpx.Request) -> dict[str, Any]:
    """Decode one request JSON body."""
    return json.loads(request.content.decode("utf-8"))


def _sse_body(lines: list[str]) -> bytes:
    """Join SSE lines and append the blank line that dispatches the last frame."""
    return ("\n".join(lines) + "\n").encode("utf-8")


class _BlockingByteStream(httpx.AsyncByteStream):
    """SSE byte stream that yields one frame and then waits for cancellation."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.closed = False

    async def __aiter__(self):
        yield b'data: {"channel": "graph", "cursor": 1, "event": {"type": "first"}}\n\n'
        self.started.set()
        await asyncio.sleep(30)

    async def aclose(self) -> None:
        self.closed = True


def test_base_url_normalization_and_protocol_conformance():
    async def scenario():
        async def handler(request):
            return httpx.Response(200, json={"sessions": []})

        client = _make_client(handler, base_url="  http://angelus.test///  ")
        try:
            assert client.base_url == "http://angelus.test"
            assert isinstance(client, BackendClient)
            assert await client.list_sessions() == []
        finally:
            await client.aclose()

    asyncio.run(scenario())


def test_list_sessions_parses_session_briefs():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "sessions": [
                        {
                            "id": "s1",
                            "name": "Alpha",
                            "project_path": "/tmp/a",
                            "project_id": "p1",
                            "status": "running",
                            "created_at": 1,
                            "updated_at": 2,
                            "last_activity_at": 3,
                        },
                        {
                            "id": "s2",
                            "name": "",
                            "project_path": None,
                            "project_id": None,
                            "status": None,
                            "created_at": None,
                            "updated_at": None,
                            "last_activity_at": None,
                        },
                    ]
                },
            )

        client = _make_client(handler)
        sessions = await client.list_sessions()
        await client.aclose()

        assert len(requests) == 1
        assert requests[0].method == "GET"
        assert requests[0].url.raw_path == b"/api/sessions"
        assert sessions[0] == SessionBrief(
            id="s1",
            name="Alpha",
            project_path="/tmp/a",
            project_id="p1",
            status="running",
            created_at=1.0,
            updated_at=2.0,
            last_activity_at=3.0,
        )
        assert sessions[0].is_active_run is True
        assert sessions[1].id == "s2"
        assert sessions[1].name == "s2"
        assert sessions[1].status == "idle"
        assert sessions[1].is_active_run is False

    asyncio.run(scenario())


def test_list_sessions_tolerates_missing_or_malformed_items():
    async def scenario():
        responses = [
            httpx.Response(200, json={}),
            httpx.Response(200, json={"sessions": "not-a-list"}),
            httpx.Response(200, json={"sessions": [None, {"id": "ok"}]}),
        ]

        async def handler(request):
            return responses.pop(0)

        client = _make_client(handler)
        assert await client.list_sessions() == []
        assert await client.list_sessions() == []
        sessions = await client.list_sessions()
        await client.aclose()

        assert [session.id for session in sessions] == ["ok"]
        assert sessions[0].name == "ok"

    asyncio.run(scenario())


def test_create_session_omits_unset_optional_fields():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                201,
                json={
                    "id": "session_new",
                    "name": "New",
                    "project_path": None,
                    "project_id": None,
                    "status": "idle",
                },
            )

        client = _make_client(handler)
        created = await client.create_session("New")
        assert created == SessionBrief(
            id="session_new",
            name="New",
            project_path=None,
            project_id=None,
            status="idle",
        )

        await client.create_session("Grouped", project_id="proj-1", project_path="/tmp/work")
        await client.aclose()

        assert requests[0].method == "POST"
        assert requests[0].url.raw_path == b"/api/sessions"
        assert _json_body(requests[0]) == {"name": "New"}
        assert requests[1].method == "POST"
        assert _json_body(requests[1]) == {
            "name": "Grouped",
            "project_id": "proj-1",
            "project_path": "/tmp/work",
        }

    asyncio.run(scenario())


def test_get_messages_encodes_session_id_and_parses_cards():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "agent": "coordinator",
                    "messages": [
                        {
                            "role": "user",
                            "content": "hello",
                            "timeline": 1,
                            "created_at": 10.5,
                            "tools": [],
                            "images": [],
                        },
                        {
                            "role": "assistant",
                            "agent": "worker-1",
                            "content": "hi",
                            "reasoning": "thinking",
                            "tools": [{"name": "search"}, "bad"],
                            "images": [{"attachment_id": "abc"}],
                            "timeline": 2,
                            "created_at": 11.0,
                            "usage": {"total_tokens": 12},
                            "model_duration_ms": 100,
                            "round_duration_ms": 200,
                        },
                    ],
                },
            )

        client = _make_client(handler)
        cards = await client.get_messages("session/a b?c", limit=50)
        await client.aclose()

        assert len(requests) == 1
        request = requests[0]
        assert request.method == "GET"
        assert (
            request.url.raw_path
            == b"/api/sessions/session%2Fa%20b%3Fc/messages?limit=50"
        )
        assert dict(request.url.params) == {"limit": "50"}
        assert cards[0] == MessageCard(
            role="user",
            agent="coordinator",
            content="hello",
            timeline=1,
            created_at=10.5,
        )
        assert cards[1] == MessageCard(
            role="assistant",
            agent="worker-1",
            content="hi",
            reasoning="thinking",
            tools=({"name": "search"},),
            images=({"attachment_id": "abc"},),
            timeline=2,
            created_at=11.0,
            usage={"total_tokens": 12},
            model_duration_ms=100.0,
            round_duration_ms=200.0,
        )

    asyncio.run(scenario())


def test_get_messages_sends_agent_filter_with_default_limit():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"agent": "worker-1", "messages": []})

        client = _make_client(handler)
        cards = await client.get_messages("s1", agent="worker-1")
        await client.aclose()

        assert cards == []
        request = requests[0]
        assert (
            request.url.raw_path
            == b"/api/sessions/s1/messages?limit=200&agent=worker-1"
        )
        assert dict(request.url.params) == {"limit": "200", "agent": "worker-1"}

    asyncio.run(scenario())


def test_get_run_status_encodes_session_and_parses_snapshot():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "session_id": "session/one",
                    "status": "running",
                    "active": True,
                    "run_id": "run-9",
                    "execution_id": "exec-1",
                    "attempt": 2,
                    "started_at": 100.25,
                    "finished_at": None,
                    "error": None,
                },
            )

        client = _make_client(handler)
        status = await client.get_run_status("session/one")
        await client.aclose()

        assert requests[0].method == "GET"
        assert requests[0].url.raw_path == b"/api/runs/session%2Fone/status"
        assert status == RunStatus(
            session_id="session/one",
            status="running",
            active=True,
            run_id="run-9",
            execution_id="exec-1",
            attempt=2,
            started_at=100.25,
            finished_at=None,
            error=None,
        )
        assert status.is_active is True

    asyncio.run(scenario())


def test_get_run_status_derives_active_when_flag_is_missing():
    async def scenario():
        async def handler(request):
            return httpx.Response(200, json={"status": "completed", "error": "boom"})

        client = _make_client(handler)
        status = await client.get_run_status("s1")
        await client.aclose()

        assert status.session_id == "s1"
        assert status.status == "completed"
        assert status.active is False
        assert status.is_active is False
        assert status.error == "boom"

    asyncio.run(scenario())


def test_send_message_posts_text_only_body_and_parses_status():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "run_id": "run-1",
                    "session_id": "s1",
                    "status": "queued",
                    "active": True,
                    "started_at": 1.0,
                    "finished_at": None,
                    "error": None,
                    "execution_id": "exec-1",
                    "attempt": 1,
                    "target_agent": None,
                },
            )

        client = _make_client(handler)
        status = await client.send_message("s1", "hello")
        assert requests[0].method == "POST"
        assert requests[0].url.raw_path == b"/api/runs"
        first_body = _json_body(requests[0])
        assert first_body == {"session_id": "s1", "message": "hello"}
        assert "images" not in first_body
        assert status == RunStatus(
            session_id="s1",
            status="queued",
            active=True,
            run_id="run-1",
            execution_id="exec-1",
            attempt=1,
            started_at=1.0,
            finished_at=None,
            error=None,
        )
        assert status.is_active is True

        await client.send_message(
            "s1", "hello again", target_agent="worker-1", connector_id="conn-1"
        )
        await client.aclose()

        second_body = _json_body(requests[1])
        assert second_body == {
            "session_id": "s1",
            "message": "hello again",
            "target_agent": "worker-1",
            "connector_id": "conn-1",
        }
        assert "images" not in second_body

    asyncio.run(scenario())


def test_stop_run_uses_stop_and_force_stop_paths():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "session_id": "s/1",
                    "execution_id": "exec-1",
                    "state": "stopping",
                    "accepted": True,
                },
            )

        client = _make_client(handler)
        result = await client.stop_run("s/1")
        assert requests[0].method == "POST"
        assert requests[0].url.raw_path == b"/api/runs/s%2F1/stop"
        assert _json_body(requests[0]) == {"reason": "user_requested"}
        assert result == {
            "session_id": "s/1",
            "execution_id": "exec-1",
            "state": "stopping",
            "accepted": True,
        }

        forced = await client.stop_run("s/1", force=True, reason="operator_forced")
        await client.aclose()

        assert requests[1].method == "POST"
        assert requests[1].url.raw_path == b"/api/runs/s%2F1/force-stop"
        assert _json_body(requests[1]) == {"reason": "operator_forced"}
        assert forced["accepted"] is True

    asyncio.run(scenario())


def test_control_run_posts_control_fields_and_returns_receipt():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "session_id": "s1",
                    "agent_id": "all",
                    "action": "steer",
                    "accepted": True,
                    "targets": ["all"],
                },
            )

        client = _make_client(handler)
        receipt = await client.control_run("s1", message="focus")
        assert requests[0].method == "POST"
        assert requests[0].url.raw_path == b"/api/runs/s1/control"
        first_body = _json_body(requests[0])
        assert first_body == {
            "agent_id": "all",
            "action": "steer",
            "message": "focus",
            "reason": "user_requested",
        }
        assert "images" not in first_body
        assert receipt["accepted"] is True

        await client.control_run(
            "s1", action="force_stop", agent_id="worker-1", reason="abort"
        )
        await client.aclose()

        second_body = _json_body(requests[1])
        assert second_body == {
            "agent_id": "worker-1",
            "action": "force_stop",
            "message": "",
            "reason": "abort",
        }
        assert "images" not in second_body

    asyncio.run(scenario())


def test_get_version_parses_angelus_version():
    async def scenario():
        requests: list[httpx.Request] = []
        responses = [
            httpx.Response(
                200,
                json={
                    "angelus_version": "0.7.0",
                    "llmfetcher_version": "0.7.2",
                    "llmfetcher_compatibility": ">=0.7.1,<0.8.0",
                },
            ),
            httpx.Response(200, json={}),
        ]

        async def handler(request):
            requests.append(request)
            return responses.pop(0)

        client = _make_client(handler)
        assert await client.get_version() == "0.7.0"
        assert await client.get_version() == ""
        await client.aclose()

        assert [request.url.raw_path for request in requests] == [
            b"/api/version",
            b"/api/version",
        ]

    asyncio.run(scenario())


def test_http_error_with_string_detail_raises_client_error():
    async def scenario():
        async def handler(request):
            return httpx.Response(404, json={"detail": "Unknown session"})

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            await client.get_run_status("missing")
        await client.aclose()

        exc = excinfo.value
        assert isinstance(exc, RuntimeError)
        assert exc.status_code == 404
        assert exc.detail == "Unknown session"
        assert "404" in str(exc)
        assert "Unknown session" in str(exc)

    asyncio.run(scenario())


def test_http_error_with_list_detail_is_rendered_readably():
    async def scenario():
        async def handler(request):
            return httpx.Response(
                422,
                json={
                    "detail": [
                        {
                            "loc": ["body", "message"],
                            "msg": "Field required",
                            "type": "missing",
                        },
                        {
                            "loc": ["body", "agent_id"],
                            "msg": "String should have at least 1 character",
                            "type": "string_too_short",
                        },
                    ]
                },
            )

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            await client.send_message("s1", "")
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code == 422
        assert exc.detail is not None
        assert "body.message: Field required" in exc.detail
        assert "body.agent_id: String should have at least 1 character" in exc.detail
        assert "422" in str(exc)

    asyncio.run(scenario())


def test_http_error_with_plain_text_body_falls_back_to_body():
    async def scenario():
        async def handler(request):
            return httpx.Response(
                503,
                text="Service Unavailable",
                headers={"content-type": "text/plain"},
            )

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            await client.list_sessions()
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code == 503
        assert exc.detail == "Service Unavailable"

    asyncio.run(scenario())


def test_invalid_json_success_response_raises_client_error():
    async def scenario():
        responses = [
            httpx.Response(200, text="<html>nope</html>", headers={"content-type": "text/html"}),
            httpx.Response(200, json=[1, 2, 3]),
        ]

        async def handler(request):
            return responses.pop(0)

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as non_json:
            await client.list_sessions()
        with pytest.raises(AngelusClientError) as non_object:
            await client.list_sessions()
        await client.aclose()

        assert non_json.value.status_code == 200
        assert non_json.value.detail == "backend returned a non-JSON response"
        assert non_object.value.status_code == 200
        assert non_object.value.detail == "backend returned an unexpected JSON payload"

    asyncio.run(scenario())


def test_transport_error_maps_to_client_error_without_status():
    async def scenario():
        async def handler(request):
            raise httpx.ConnectError("connection refused", request=request)

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            await client.list_sessions()
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code is None
        assert exc.detail is not None
        assert "ConnectError" in exc.detail
        assert "connection refused" in exc.detail
        assert "connection refused" in str(exc)

    asyncio.run(scenario())


def test_timeout_maps_to_client_error_without_status():
    async def scenario():
        async def handler(request):
            raise httpx.ReadTimeout("timed out", request=request)

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            await client.get_version()
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code is None
        assert exc.detail is not None
        assert "ReadTimeout" in exc.detail
        assert "timed out" in str(exc)

    asyncio.run(scenario())


def test_stream_combined_parses_sse_and_stops_on_closed_control_frame():
    async def scenario():
        requests: list[httpx.Request] = []
        body = _sse_body(
            [
                ": keep-alive",
                "",
                'data: {"channel": "graph", "cursor": 3, "event": {"kind": "angelus.run-graph-event", "sequence": 3}}',
                "",
                "event: lifecycle",
                "id: 5",
                'data: {"channel": "lifecycle",',
                'data: "cursor": 9, "event": {"type": "agent:round"}}',
                "",
                'data: {"channel": "control", "cursor": {"graph": 3, "event": 9}, "graph_cursor": 3, "event_cursor": 9, "closed": true, "event": {"type": "closed", "closed": true, "reason": "inactive"}}',
                "",
                'data: {"channel": "lifecycle", "cursor": 10, "event": {"type": "after_close"}}',
                "",
            ]
        )

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=body,
            )

        client = _make_client(handler)
        frames = [
            frame
            async for frame in client.stream_combined(
                "session/one", graph_cursor=2, event_cursor=4
            )
        ]
        await client.aclose()

        assert len(requests) == 1
        request = requests[0]
        assert request.method == "GET"
        assert (
            request.url.raw_path
            == b"/api/sessions/session%2Fone/events/combined?graph_cursor=2&event_cursor=4"
        )
        assert dict(request.url.params) == {
            "graph_cursor": "2",
            "event_cursor": "4",
        }
        assert request.headers["accept"] == "text/event-stream"
        assert frames == [
            StreamFrame(
                channel="graph",
                cursor=3,
                event={"kind": "angelus.run-graph-event", "sequence": 3},
            ),
            StreamFrame(
                channel="lifecycle",
                cursor=9,
                event={"type": "agent:round"},
            ),
            StreamFrame(
                channel="control",
                cursor=None,
                event={"type": "closed", "closed": True, "reason": "inactive"},
            ),
        ]

    asyncio.run(scenario())


def test_stream_combined_sends_ephemeral_cursor_and_bare_data_fields():
    async def scenario():
        requests: list[httpx.Request] = []
        body = _sse_body(
            [
                'data:{"channel": "lifecycle", "cursor": 1, "event": {"ephemeral": true}}',
                "",
                'data: {"channel": "control", "cursor": 1, "event": {"closed": true}}',
                "",
            ]
        )

        async def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=body,
            )

        client = _make_client(handler)
        frames = [
            frame async for frame in client.stream_combined("s1", ephemeral_cursor=7)
        ]
        await client.aclose()

        assert (
            requests[0].url.raw_path
            == b"/api/sessions/s1/events/combined?graph_cursor=0&event_cursor=0&ephemeral_cursor=7"
        )
        assert dict(requests[0].url.params) == {
            "graph_cursor": "0",
            "event_cursor": "0",
            "ephemeral_cursor": "7",
        }
        assert frames == [
            StreamFrame(
                channel="lifecycle",
                cursor=1,
                event={"ephemeral": True},
            ),
            StreamFrame(
                channel="control",
                cursor=1,
                event={"closed": True},
            ),
        ]

    asyncio.run(scenario())


def test_stream_combined_skips_undecodable_and_non_object_frames():
    async def scenario():
        body = _sse_body(
            [
                "data: not-json",
                "",
                "data: [1, 2, 3]",
                "",
                'data: {"channel": "graph", "cursor": null, "event": "not-a-dict"}',
                "",
                'data: {"channel": "control", "event": {"closed": true}}',
                "",
            ]
        )

        async def handler(request):
            return httpx.Response(200, content=body)

        client = _make_client(handler)
        frames = [frame async for frame in client.stream_combined("s1")]
        await client.aclose()

        assert frames == [
            StreamFrame(channel="graph", cursor=None, event={}),
            StreamFrame(channel="control", cursor=None, event={"closed": True}),
        ]

    asyncio.run(scenario())


def test_stream_combined_maps_http_error_to_client_error():
    async def scenario():
        async def handler(request):
            return httpx.Response(404, json={"detail": "Unknown session"})

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            _ = [frame async for frame in client.stream_combined("missing")]
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code == 404
        assert exc.detail == "Unknown session"

    asyncio.run(scenario())


def test_stream_combined_maps_transport_error_to_client_error():
    async def scenario():
        async def handler(request):
            raise httpx.ConnectError("connection refused", request=request)

        client = _make_client(handler)
        with pytest.raises(AngelusClientError) as excinfo:
            _ = [frame async for frame in client.stream_combined("s1")]
        await client.aclose()

        exc = excinfo.value
        assert exc.status_code is None
        assert exc.detail is not None
        assert "ConnectError" in exc.detail

    asyncio.run(scenario())


def test_cancelled_error_propagates_from_client_calls():
    async def scenario():
        calls = 0

        async def handler(request):
            nonlocal calls
            calls += 1
            raise asyncio.CancelledError()

        client = _make_client(handler)
        with pytest.raises(asyncio.CancelledError):
            await client.list_sessions()
        with pytest.raises(asyncio.CancelledError):
            _ = [frame async for frame in client.stream_combined("s1")]
        await client.aclose()

        assert calls == 2

    asyncio.run(scenario())


def test_stream_combined_propagates_task_cancellation_and_closes_response():
    async def scenario():
        stream = _BlockingByteStream()

        async def handler(request):
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=stream,
            )

        client = HttpBackendClient(BASE_URL, transport=httpx.MockTransport(handler))
        seen: list[StreamFrame] = []

        async def consume():
            async for frame in client.stream_combined("s1"):
                seen.append(frame)

        task = asyncio.create_task(consume())
        await asyncio.wait_for(stream.started.wait(), timeout=2)
        for _ in range(100):
            if seen:
                break
            await asyncio.sleep(0.01)
        assert [frame.cursor for frame in seen] == [1]
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await client.aclose()

        assert stream.closed is True

    asyncio.run(scenario())


def test_injected_client_is_used_and_not_closed():
    async def scenario():
        requests: list[httpx.Request] = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"sessions": []})

        injected = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = HttpBackendClient(BASE_URL + "/", client=injected)
        assert client.base_url == BASE_URL

        await client.list_sessions()
        assert [str(request.url) for request in requests] == [
            f"{BASE_URL}/api/sessions"
        ]
        await client.aclose()
        assert injected.is_closed is False

        # The caller still owns the injected client and can keep using it.
        await client.list_sessions()
        assert len(requests) == 2
        await injected.aclose()
        assert injected.is_closed is True

    asyncio.run(scenario())


def test_owned_client_is_closed_by_aclose_and_context_manager():
    async def scenario():
        async def handler(request):
            return httpx.Response(200, json={"sessions": []})

        owned = _make_client(handler)
        assert owned._owns_client is True
        assert owned._client.is_closed is False
        await owned.aclose()
        assert owned._client.is_closed is True
        await owned.aclose()
        assert owned._client.is_closed is True

        async with _make_client(handler) as contextual:
            await contextual.list_sessions()
            inner = contextual._client
        assert inner.is_closed is True

    asyncio.run(scenario())


def test_angelus_client_error_has_readable_rendering():
    with_status = AngelusClientError(404, "Unknown session")
    assert isinstance(with_status, RuntimeError)
    assert with_status.status_code == 404
    assert with_status.detail == "Unknown session"
    assert str(with_status) == "Angelus backend returned HTTP 404: Unknown session"

    without_detail = AngelusClientError(500)
    assert without_detail.status_code == 500
    assert without_detail.detail is None
    assert str(without_detail) == "Angelus backend returned HTTP 500"

    transport_failure = AngelusClientError(None, "ConnectError: connection refused")
    assert transport_failure.status_code is None
    assert str(transport_failure) == (
        "Angelus backend request failed: ConnectError: connection refused"
    )

    list_detail = AngelusClientError(
        422, [{"loc": ["body", "name"], "msg": "Field required"}]
    )
    assert list_detail.detail == "body.name: Field required"
    assert "422" in str(list_detail)
    assert "body.name: Field required" in str(list_detail)
