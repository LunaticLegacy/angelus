"""HTTP/SSE transport for the Angelus terminal workbench.

:class:`HttpBackendClient` is the only module in the TUI that builds URLs,
speaks JSON or parses Server-Sent Events.  It projects the existing Angelus
HTTP API onto the frozen dataclasses defined in :mod:`angelus.tui.contract`
and turns every transport or protocol failure into
:class:`AngelusClientError`.

The client deliberately exposes no image upload path: the TUI composer sends
text messages only, matching ``POST /api/runs`` without an ``images`` key.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx

from .contract import MessageCard, RunStatus, SessionBrief, StreamFrame

__all__ = ["AngelusClientError", "HttpBackendClient"]


def _render_detail_item(item: object) -> str | None:
    """Render one validation-error entry from a FastAPI 422 ``detail`` list."""
    if item is None:
        return None
    if isinstance(item, str):
        return item.strip() or None
    if isinstance(item, dict):
        message = item.get("msg") or item.get("message")
        location = item.get("loc")
        if isinstance(message, str) and message.strip():
            if isinstance(location, (list, tuple)) and location:
                path = ".".join(str(part) for part in location)
                return f"{path}: {message.strip()}"
            return message.strip()
        try:
            return json.dumps(item, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            return str(item)
    return str(item)


def _render_detail(detail: object) -> str | None:
    """Render a FastAPI ``detail`` value as one readable English string."""
    if detail is None:
        return None
    if isinstance(detail, str):
        return detail.strip() or None
    if isinstance(detail, list):
        parts = [part for part in (_render_detail_item(item) for item in detail) if part]
        return "; ".join(parts) or None
    if isinstance(detail, dict):
        try:
            return json.dumps(detail, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            return str(detail)
    if isinstance(detail, bool):
        return "true" if detail else "false"
    return str(detail)


class AngelusClientError(RuntimeError):
    """Failure raised for any non-successful Angelus backend interaction.

    Attributes:
        status_code: HTTP status code, or ``None`` for connection, timeout and
            protocol failures that never produced a usable HTTP response.
        detail: Human-readable detail extracted from the backend response or
            the transport exception, or ``None`` when unavailable.
    """

    def __init__(self, status_code: int | None = None, detail: object = None) -> None:
        """Store the status code and readable detail.

        Args:
            status_code: HTTP status code, or ``None`` for transport failures.
                A non-integer first argument is treated as the detail for
                convenience.
            detail: Backend ``detail`` payload (string or FastAPI error list),
                transport exception text or ``None``.
        """
        if status_code is not None and (
            isinstance(status_code, bool) or not isinstance(status_code, int)
        ):
            if detail is None:
                detail = status_code
            status_code = None
        self.status_code: int | None = status_code
        self.detail: str | None = _render_detail(detail)
        super().__init__(self._message())

    def _message(self) -> str:
        """Return the human-readable English error description."""
        if self.status_code is not None:
            base = f"Angelus backend returned HTTP {self.status_code}"
            return f"{base}: {self.detail}" if self.detail else base
        if self.detail:
            return f"Angelus backend request failed: {self.detail}"
        return "Angelus backend request failed"

    def __str__(self) -> str:
        """Return the readable English error description."""
        return self._message()


def _quote(session_id: str) -> str:
    """Percent-encode one session identifier for interpolation into a URL path."""
    return quote(str(session_id), safe="")


def _compact(payload: dict[str, Any]) -> dict[str, Any]:
    """Return ``payload`` without keys whose value is ``None``."""
    return {key: value for key, value in payload.items() if value is not None}


def _transport_error(exc: httpx.HTTPError) -> AngelusClientError:
    """Map one httpx transport failure to an :class:`AngelusClientError`."""
    text = str(exc).strip()
    detail = f"{type(exc).__name__}: {text}" if text else type(exc).__name__
    return AngelusClientError(status_code=None, detail=detail)


def _error_detail(response: httpx.Response) -> str | None:
    """Extract a readable detail string from a non-2xx response body."""
    payload: object = None
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict) and "detail" in payload:
        rendered = _render_detail(payload.get("detail"))
        if rendered:
            return rendered
    try:
        text = response.text
    except (UnicodeDecodeError, ValueError):  # pragma: no cover - defensive
        text = ""
    text = (text or "").strip()
    if text:
        return text
    reason = getattr(response, "reason_phrase", "") or ""
    return str(reason).strip() or None


def _decode_sse_payload(text: str) -> dict[str, Any] | None:
    """Decode one completed SSE data payload, rejecting non-object frames."""
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _stream_frame(raw: dict[str, Any]) -> StreamFrame:
    """Build one :class:`StreamFrame` from a decoded combined-event JSON object."""
    cursor_value = raw.get("cursor")
    cursor = (
        cursor_value
        if isinstance(cursor_value, int) and not isinstance(cursor_value, bool)
        else None
    )
    event = raw.get("event")
    return StreamFrame(
        channel=str(raw.get("channel") or ""),
        cursor=cursor,
        event=event if isinstance(event, dict) else {},
    )


def _stream_closed(frame: StreamFrame, raw: dict[str, Any]) -> bool:
    """Whether a decoded frame terminates the combined stream."""
    if frame.channel != "control":
        return False
    return bool(frame.event.get("closed")) or raw.get("closed") is True


class HttpBackendClient:
    """HTTP/SSE implementation of :class:`angelus.tui.contract.BackendClient`."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Create a client bound to one Angelus backend origin.

        Args:
            base_url: Backend origin, for example ``http://127.0.0.1:8765``.
                Trailing slashes and surrounding whitespace are normalized.
            timeout: Per-request timeout used when this client creates its own
                :class:`httpx.AsyncClient`.
            transport: Optional httpx transport (used by tests with
                :class:`httpx.MockTransport`).  Ignored when ``client`` is
                supplied.
            client: Existing :class:`httpx.AsyncClient` to reuse.  The caller
                keeps ownership and remains responsible for closing it.
        """
        normalized = str(base_url).strip().rstrip("/")
        self._base_url = normalized
        self._owns_client = client is None
        if client is not None:
            self._client = client
        else:
            self._client = httpx.AsyncClient(
                timeout=timeout,
                transport=transport,
                base_url=normalized,
            )

    @property
    def base_url(self) -> str:
        """The normalized backend origin this client sends requests to."""
        return self._base_url

    async def __aenter__(self) -> "HttpBackendClient":
        """Return this client for ``async with`` usage."""
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Release the owned HTTP client on ``async with`` exit."""
        await self.aclose()

    def _url(self, path: str) -> str:
        """Join one absolute API path onto the configured base URL."""
        return f"{self._base_url}{path}" if self._base_url else path

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send one JSON request and return the decoded object response."""
        kwargs: dict[str, Any] = {"headers": {"Accept": "application/json"}}
        if params:
            kwargs["params"] = params
        if body is not None:
            kwargs["json"] = body
        try:
            response = await self._client.request(method, self._url(path), **kwargs)
        except httpx.HTTPError as exc:
            raise _transport_error(exc) from exc
        self._raise_for_status(response)
        return self._decode_object(response)

    def _raise_for_status(self, response: httpx.Response) -> None:
        """Raise :class:`AngelusClientError` for any non-2xx response."""
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AngelusClientError(
                status_code=response.status_code,
                detail=_error_detail(response),
            ) from exc

    def _decode_object(self, response: httpx.Response) -> dict[str, Any]:
        """Decode a JSON object response body or raise a client error."""
        try:
            payload = response.json()
        except ValueError as exc:
            raise AngelusClientError(
                status_code=response.status_code,
                detail="backend returned a non-JSON response",
            ) from exc
        if not isinstance(payload, dict):
            raise AngelusClientError(
                status_code=response.status_code,
                detail="backend returned an unexpected JSON payload",
            )
        return payload

    async def list_sessions(self) -> list[SessionBrief]:
        """Return every durable session from ``GET /api/sessions``."""
        payload = await self._request("GET", "/api/sessions")
        items = payload.get("sessions")
        if not isinstance(items, list):
            return []
        return [SessionBrief.from_api(item) for item in items if isinstance(item, dict)]

    async def create_session(
        self,
        name: str,
        *,
        project_id: str | None = None,
        project_path: str | None = None,
    ) -> SessionBrief:
        """Create one empty session workspace via ``POST /api/sessions``."""
        body = _compact(
            {
                "name": name,
                "project_id": project_id,
                "project_path": project_path,
            }
        )
        payload = await self._request("POST", "/api/sessions", body=body)
        return SessionBrief.from_api(payload)

    async def get_messages(
        self,
        session_id: str,
        *,
        agent: str | None = None,
        limit: int = 200,
    ) -> list[MessageCard]:
        """Return the chronological chat cards for one session."""
        params: dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if agent is not None:
            params["agent"] = agent
        payload = await self._request(
            "GET",
            f"/api/sessions/{_quote(session_id)}/messages",
            params=params,
        )
        default_agent = str(payload.get("agent") or "")
        items = payload.get("messages")
        if not isinstance(items, list):
            return []
        return [
            MessageCard.from_api(item, default_agent=default_agent)
            for item in items
            if isinstance(item, dict)
        ]

    async def get_run_status(self, session_id: str) -> RunStatus:
        """Return the current run status snapshot for one session."""
        payload = await self._request("GET", f"/api/runs/{_quote(session_id)}/status")
        return RunStatus.from_api(session_id, payload)

    async def send_message(
        self,
        session_id: str,
        message: str,
        *,
        target_agent: str | None = None,
        connector_id: str | None = None,
    ) -> RunStatus:
        """Start one attempt with the supplied text message (never images)."""
        body = _compact(
            {
                "session_id": session_id,
                "message": message,
                "target_agent": target_agent,
                "connector_id": connector_id,
            }
        )
        payload = await self._request("POST", "/api/runs", body=body)
        return RunStatus.from_api(session_id, payload)

    async def stop_run(
        self,
        session_id: str,
        *,
        force: bool = False,
        reason: str = "user_requested",
    ) -> dict[str, Any]:
        """Request a graceful or forced stop of the live attempt."""
        suffix = "force-stop" if force else "stop"
        return await self._request(
            "POST",
            f"/api/runs/{_quote(session_id)}/{suffix}",
            body={"reason": reason},
        )

    async def control_run(
        self,
        session_id: str,
        *,
        action: str = "steer",
        message: str = "",
        agent_id: str = "all",
        reason: str = "user_requested",
    ) -> dict[str, Any]:
        """Apply one runtime control action and return the receipt dictionary."""
        body = _compact(
            {
                "agent_id": agent_id,
                "action": action,
                "message": message,
                "reason": reason,
            }
        )
        return await self._request(
            "POST",
            f"/api/runs/{_quote(session_id)}/control",
            body=body,
        )

    async def resolve_mcp_approval(
        self,
        session_id: str,
        approval_id: str,
        *,
        decision: str,
        remember: bool = False,
        content: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve one pending MCP approval and return the receipt dictionary."""
        body: dict[str, Any] = {"decision": decision, "remember": remember}
        if content is not None:
            body["content"] = content
        return await self._request(
            "POST",
            (
                f"/api/runs/{_quote(session_id)}"
                f"/mcp-approvals/{_quote(approval_id)}"
            ),
            body=body,
        )

    async def stream_combined(
        self,
        session_id: str,
        *,
        graph_cursor: int = 0,
        event_cursor: int = 0,
        ephemeral_cursor: int | None = None,
    ) -> AsyncIterator[StreamFrame]:
        """Iterate decoded SSE frames from ``GET .../events/combined``.

        Comments (``: keep-alive``), ``event:``/``id:`` fields and blank lines
        without data are ignored.  Multi-line ``data:`` fields are joined with
        ``'\\n'`` and dispatched on the terminating blank line.  The iterator
        returns after yielding the ``control`` frame whose ``event.closed`` is
        true; :class:`asyncio.CancelledError` propagates to the caller.
        """
        params = _compact(
            {
                "graph_cursor": graph_cursor,
                "event_cursor": event_cursor,
                "ephemeral_cursor": ephemeral_cursor,
            }
        )
        url = self._url(f"/api/sessions/{_quote(session_id)}/events/combined")
        try:
            async with self._client.stream(
                "GET",
                url,
                params=params,
                headers={"Accept": "text/event-stream"},
            ) as response:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    await response.aread()
                    raise AngelusClientError(
                        status_code=response.status_code,
                        detail=_error_detail(response),
                    ) from exc
                data_lines: list[str] = []
                async for line in response.aiter_lines():
                    if line == "":
                        if not data_lines:
                            continue
                        payload_text = "\n".join(data_lines)
                        data_lines.clear()
                        raw = _decode_sse_payload(payload_text)
                        if raw is None:
                            continue
                        frame = _stream_frame(raw)
                        yield frame
                        if _stream_closed(frame, raw):
                            return
                        continue
                    if line.startswith(":"):
                        continue
                    field, _, value = line.partition(":")
                    if field != "data":
                        continue
                    if value.startswith(" "):
                        value = value[1:]
                    data_lines.append(value)
        except httpx.HTTPError as exc:
            raise _transport_error(exc) from exc

    async def get_version(self) -> str:
        """Return the backend ``angelus_version`` string."""
        payload = await self._request("GET", "/api/version")
        value = payload.get("angelus_version")
        return "" if value is None else str(value)

    async def aclose(self) -> None:
        """Close the HTTP client only when this instance owns it."""
        if self._owns_client and not self._client.is_closed:
            await self._client.aclose()
