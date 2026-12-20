"""Tests for the MCP approval overlay widget and its pure helpers.

The overlay is driven through Textual's ``run_test`` pilot against a tiny
in-memory host app exposing the same seams as
:class:`angelus.tui.app.AngelusTui`: an :class:`AppStore`, ``spawn`` and
``resolve_approval``.  Pure helper tests are plain functions.
"""

from __future__ import annotations

import asyncio
import re
import time

import pytest
from textual.app import App
from textual.widgets import Input

from angelus.tui.contract import SessionBrief, StreamFrame
from angelus.tui.state.store import AppStore
from angelus.tui.widgets.approval import (
    APPROVAL_TIMEOUT_SECONDS,
    REMEMBER_SAMPLING_ONLY_TOAST,
    ApprovalOverlay,
    approval_decision_payload,
    approval_detail_lines,
    approval_fields,
    approval_remaining_seconds,
)

SIZE = (120, 40)


# ---------------------------------------------------------------------------
# Fixtures / host app
# ---------------------------------------------------------------------------
def _sampling(
    approval_id: str = "a1",
    *,
    server: str = "fs-server",
    agent: str = "researcher",
    max_tokens: int = 1024,
    created_at: float | None = None,
) -> dict:
    return {
        "id": approval_id,
        "server": server,
        "agent": agent,
        "capability": "sampling",
        "details": {"max_tokens": max_tokens},
        "created_at": time.time() if created_at is None else created_at,
        "session_id": "s1",
    }


def _elicitation(
    approval_id: str = "e1",
    *,
    server: str = "docs-server",
    agent: str = "coordinator",
    fields: tuple[str, ...] = ("name", "email"),
    created_at: float | None = None,
) -> dict:
    return {
        "id": approval_id,
        "server": server,
        "agent": agent,
        "capability": "elicitation",
        "details": {"fields": list(fields)},
        "created_at": time.time() if created_at is None else created_at,
        "session_id": "s1",
    }


class FakeTui(App[None]):
    """Minimal host exposing the seams :class:`ApprovalOverlay` relies on."""

    def __init__(self, approvals: tuple[dict, ...] | list[dict] = (), *, fail: str | None = None) -> None:
        super().__init__()
        self.store = AppStore()
        self.store.state.approvals = [dict(item) for item in approvals]
        self.calls: list[tuple] = []
        self.fail = fail
        self._background: set[asyncio.Task] = set()

    # -- AngelusTui seams -------------------------------------------------
    def spawn(self, coro):
        task = asyncio.get_running_loop().create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    async def resolve_approval(self, approval_id, decision, remember=False, content=None):
        self.calls.append((approval_id, decision, remember, content))
        if self.fail is not None:
            raise RuntimeError(self.fail)
        self.drop(approval_id)

    # -- store helpers ----------------------------------------------------
    def drop(self, approval_id: str) -> None:
        self.store.state.approvals = [
            item for item in self.store.state.approvals if item.get("id") != approval_id
        ]
        self.store._emit()

    def add(self, approval: dict) -> None:
        self.store.state.approvals = [*self.store.state.approvals, dict(approval)]
        self.store._emit()


def _text(app: App, selector: str) -> str:
    """Plain text of one Static-like widget on the active screen."""
    widget = app.screen.query_one(selector)
    rendered = widget.render()
    return getattr(rendered, "plain", str(rendered))


async def _settle(pilot, predicate=None, attempts: int = 60) -> bool:
    """Pump the app until ``predicate`` is true (or attempts run out)."""
    for _ in range(attempts):
        await pilot.pause()
        if predicate is None:
            return True
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return bool(predicate()) if predicate is not None else True


async def _open_overlay(app: FakeTui, pilot) -> list[bool]:
    """Push the overlay and wait until it is showing (or already dismissed)."""
    results: list[bool] = []
    app.push_screen(ApprovalOverlay(), callback=results.append)
    await _settle(pilot, lambda: isinstance(app.screen, ApprovalOverlay) or bool(results))
    return results


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------
def test_remaining_seconds_counts_down_from_the_300s_window():
    assert APPROVAL_TIMEOUT_SECONDS == 300
    approval = {"created_at": 1000.0}
    assert approval_remaining_seconds(approval, now=1000.0) == 300
    assert approval_remaining_seconds(approval, now=1050.0) == 250
    assert approval_remaining_seconds(approval, now=1299.5) == 1
    assert approval_remaining_seconds(approval, now=1300.0) == 0
    assert approval_remaining_seconds(approval, now=9999.0) == 0


def test_remaining_seconds_custom_timeout_and_missing_created_at():
    approval = {"created_at": 100.0}
    assert approval_remaining_seconds(approval, now=110.0, timeout=60.0) == 50
    assert approval_remaining_seconds(approval, now=200.0, timeout=60.0) == 0
    # Missing / malformed / future created_at keeps the full window.
    assert approval_remaining_seconds({}, now=500.0) == 300
    assert approval_remaining_seconds({"created_at": "nope"}, now=500.0) == 300
    assert approval_remaining_seconds({"created_at": 900.0}, now=500.0) == 300


def test_detail_lines_for_sampling_show_details_and_remaining_time():
    approval = _sampling(created_at=1000.0)
    approval["details"]["model"] = "claude-x"
    lines = approval_detail_lines(approval, now=1200.0)
    assert lines == [
        "Server: fs-server",
        "Agent: researcher",
        "Capability: sampling",
        "Time left: 100s of 300s",
        "Max tokens: 1024",
        "Model: claude-x",
    ]


def test_detail_lines_for_elicitation_show_fields_and_values():
    approval = _elicitation(created_at=1000.0)
    lines = approval_detail_lines(approval, now=1000.0, values={"name": "Ada"})
    assert lines == [
        "Server: docs-server",
        "Agent: coordinator",
        "Capability: elicitation",
        "Time left: 300s of 300s",
        "Fields: name, email",
        "  name = Ada",
        "  email = (empty)",
    ]
    empty = approval_detail_lines(approval, now=1000.0)
    assert "  name = (empty)" in empty
    assert "  email = (empty)" in empty
    no_fields = approval_detail_lines(_elicitation(fields=()), now=1000.0)
    assert "Fields: (none declared)" in no_fields


def test_approval_fields_only_for_elicitation():
    assert approval_fields(_elicitation(fields=("a", "b", "a"))) == ["a", "b"]
    assert approval_fields(_sampling()) == []
    assert approval_fields({"capability": "elicitation", "details": {}}) == []
    assert approval_fields({"capability": "elicitation"}) == []
    assert approval_fields({"capability": "elicitation", "details": {"fields": "only"}}) == ["only"]


def test_decision_payload_sampling_allow_and_remember():
    approval = _sampling()
    assert approval_decision_payload(approval, "allow") == {
        "approval_id": "a1",
        "decision": "allow",
        "remember": False,
        "content": None,
    }
    allowed = approval_decision_payload(approval, "allow", remember=True)
    assert allowed["remember"] is True
    assert allowed["content"] is None
    rejected = approval_decision_payload(approval, "reject", remember=True)
    assert rejected == {
        "approval_id": "a1",
        "decision": "reject",
        "remember": False,
        "content": None,
    }


def test_decision_payload_elicitation_filters_content_to_declared_fields():
    approval = _elicitation()
    payload = approval_decision_payload(
        approval,
        "allow",
        remember=True,
        content={"name": "Ada", "email": "ada@example.com", "extra": "drop"},
    )
    assert payload["decision"] == "allow"
    assert payload["remember"] is False  # remember is sampling-only
    assert payload["content"] == {"name": "Ada", "email": "ada@example.com"}

    normalized = approval_decision_payload(approval, "allow", content={"name": None, "email": 7})
    assert normalized["content"] == {"name": "", "email": "7"}
    assert approval_decision_payload(approval, "allow")["content"] == {}
    rejected = approval_decision_payload(approval, "reject", content={"name": "Ada"})
    assert rejected["content"] is None
    assert rejected["remember"] is False


def test_decision_payload_rejects_bad_input():
    with pytest.raises(ValueError):
        approval_decision_payload(_sampling(), "maybe")
    with pytest.raises(ValueError):
        approval_decision_payload({"capability": "sampling"}, "allow")


# ---------------------------------------------------------------------------
# Widget tests
# ---------------------------------------------------------------------------
def test_overlay_shows_queue_position_details_and_remaining_seconds():
    async def scenario():
        app = FakeTui([_sampling("a1"), _elicitation("e1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            assert isinstance(app.screen, ApprovalOverlay)
            title = _text(app, "#approval-title")
            assert "1/2" in title and "sampling" in title

            body = _text(app, "#approval-body")
            assert "Server: fs-server" in body
            assert "Agent: researcher" in body
            assert "Capability: sampling" in body
            assert "Max tokens: 1024" in body
            assert re.search(r"Time left: (29\d|300)s of 300s", body), body
            assert _text(app, "#approval-fields") == ""
            assert "y allow once" in _text(app, "#approval-hint")
            assert app.screen.query_one("#approval-field-input", Input).display is False
            assert results == []

            await pilot.press("j")
            await pilot.pause()
            title = _text(app, "#approval-title")
            assert "2/2" in title and "elicitation" in title
            body = _text(app, "#approval-body")
            assert "Server: docs-server" in body
            assert "Agent: coordinator" in body
            assert "Capability: elicitation" in body
            assert "Fields: name, email" in body
            assert "  name = (empty)" in body
            assert _text(app, "#approval-fields") == "> name = (empty)\n  email = (empty)"

            await pilot.press("k")
            await pilot.pause()
            assert "1/2" in _text(app, "#approval-title")

            await pilot.press("down")
            await pilot.pause()
            assert "2/2" in _text(app, "#approval-title")
            await pilot.press("up")
            await pilot.pause()
            assert "1/2" in _text(app, "#approval-title")
            assert app.calls == []

    asyncio.run(scenario())


def test_j_and_k_wrap_around_and_ignore_single_item_queue():
    async def scenario():
        app = FakeTui([_sampling("a1"), _sampling("a2"), _sampling("a3")])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            await pilot.press("k")
            await pilot.pause()
            assert "3/3" in _text(app, "#approval-title")
            await pilot.press("j")
            await pilot.pause()
            assert "1/3" in _text(app, "#approval-title")
            assert app.calls == []

    asyncio.run(scenario())

    async def single():
        app = FakeTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            for key in ("j", "k", "down", "up"):
                await pilot.press(key)
                await pilot.pause()
                assert "1/1" in _text(app, "#approval-title")
            assert app.calls == []

    asyncio.run(single())


def test_allow_once_resolves_and_stays_while_queue_remains():
    async def scenario():
        app = FakeTui([_sampling("a1"), _sampling("a2", server="other-server")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("y")
            assert await _settle(pilot, lambda: app.calls == [("a1", "allow", False, None)])
            assert await _settle(pilot, lambda: "1/1" in _text(app, "#approval-title"))
            assert isinstance(app.screen, ApprovalOverlay)
            assert "other-server" in _text(app, "#approval-body")
            assert results == []

            await pilot.press("n")
            assert await _settle(pilot, lambda: len(app.calls) == 2)
            assert app.calls[1] == ("a2", "reject", False, None)
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [True]

    asyncio.run(scenario())


def test_allow_remember_resolves_sampling():
    async def scenario():
        app = FakeTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("a")
            assert await _settle(pilot, lambda: app.calls == [("a1", "allow", True, None)])
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [True]

    asyncio.run(scenario())


def test_allow_remember_on_elicitation_toasts_and_does_not_resolve():
    async def scenario():
        app = FakeTui([_elicitation("e1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("a")
            assert await _settle(
                pilot, lambda: app.store.state.toast.text == REMEMBER_SAMPLING_ONLY_TOAST
            )
            assert "sampling" in app.store.state.toast.text
            await pilot.pause()
            assert app.calls == []
            assert isinstance(app.screen, ApprovalOverlay)
            assert "1/1" in _text(app, "#approval-title")
            assert results == []

    asyncio.run(scenario())


def test_escape_dismisses_without_resolving():
    async def scenario():
        app = FakeTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert app.calls == []
            assert results == [False]
            assert len(app.store.state.approvals) == 1

    asyncio.run(scenario())


def test_empty_queue_dismisses_immediately():
    async def scenario():
        app = FakeTui([])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [False]
            assert app.calls == []

    asyncio.run(scenario())


def test_store_updates_refresh_and_empty_queue_dismisses():
    async def scenario():
        app = FakeTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            app.add(_elicitation("e1"))
            assert await _settle(pilot, lambda: "1/2" in _text(app, "#approval-title"))
            app.drop("a1")
            assert await _settle(pilot, lambda: "1/1" in _text(app, "#approval-title"))
            assert "elicitation" in _text(app, "#approval-title")
            app.drop("e1")
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [False]
            assert app.calls == []

    asyncio.run(scenario())


def test_resolve_returning_false_does_not_mark_overlay_resolved():
    async def scenario():
        class RefusingTui(FakeTui):
            async def resolve_approval(self, approval_id, decision, remember=False, content=None):
                self.calls.append((approval_id, decision, remember, content))
                return False

        app = RefusingTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("y")
            assert await _settle(pilot, lambda: len(app.calls) == 1)
            await pilot.pause()
            assert isinstance(app.screen, ApprovalOverlay)
            assert results == []
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [False]

    asyncio.run(scenario())


def test_resolve_error_toasts_and_keeps_the_item():
    async def scenario():
        app = FakeTui([_sampling("a1")], fail="backend 409")
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            await pilot.press("y")
            assert await _settle(
                pilot, lambda: "approval failed: backend 409" in app.store.state.toast.text
            )
            await pilot.pause()
            assert app.store.state.toast.level == "error"
            assert app.calls == [("a1", "allow", False, None)]
            assert isinstance(app.screen, ApprovalOverlay)
            assert "1/1" in _text(app, "#approval-title")
            assert results == []

            app.fail = None
            await pilot.press("y")
            assert await _settle(pilot, lambda: len(app.calls) == 2)
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [True]

    asyncio.run(scenario())


def test_elicitation_editing_collects_content_and_keeps_chinese_text():
    async def scenario():
        app = FakeTui([_elicitation("e1", fields=("name", "email"))])
        async with app.run_test(size=SIZE) as pilot:
            results = await _open_overlay(app, pilot)
            field_input = app.screen.query_one("#approval-field-input", Input)
            assert field_input.display is False

            await pilot.press("i")
            assert await _settle(pilot, lambda: field_input.display and app.focused is field_input)
            await pilot.press("你", "好")
            await pilot.pause()
            assert field_input.value == "你好"

            # Esc leaves the input, preserves the value and keeps the overlay.
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, ApprovalOverlay)
            assert field_input.display is False
            fields_text = _text(app, "#approval-fields")
            assert "> name = 你好" in fields_text
            assert "  email = (empty)" in fields_text
            assert app.calls == []

            await pilot.press("tab")
            await pilot.pause()
            assert "> email = (empty)" in _text(app, "#approval-fields")

            await pilot.press("i")
            await pilot.pause()
            assert app.focused is field_input
            assert field_input.value == ""
            await pilot.press(*"ada@example.com")
            await pilot.press("enter")
            await pilot.pause()
            assert field_input.display is False
            fields_text = _text(app, "#approval-fields")
            assert "  name = 你好" in fields_text
            assert "email = ada@example.com" in fields_text

            await pilot.press("y")
            assert await _settle(pilot, lambda: len(app.calls) == 1)
            assert app.calls == [
                ("e1", "allow", False, {"name": "你好", "email": "ada@example.com"})
            ]
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [True]

    asyncio.run(scenario())


def test_tab_and_shift_tab_cycle_elicitation_fields():
    async def scenario():
        app = FakeTui([_elicitation("e1", fields=("name", "email", "role"))])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            assert "> name = (empty)" in _text(app, "#approval-fields")
            await pilot.press("tab")
            await pilot.pause()
            assert "> email = (empty)" in _text(app, "#approval-fields")
            await pilot.press("shift+tab")
            await pilot.pause()
            assert "> name = (empty)" in _text(app, "#approval-fields")
            await pilot.press("shift+tab")
            await pilot.pause()
            assert "> role = (empty)" in _text(app, "#approval-fields")
            await pilot.press("tab")
            await pilot.pause()
            assert "> name = (empty)" in _text(app, "#approval-fields")

    asyncio.run(scenario())


def test_typing_during_edit_does_not_trigger_overlay_keys():
    async def scenario():
        app = FakeTui([_elicitation("e1")])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            await pilot.press("i")
            await pilot.pause()
            await pilot.press("y", "a", "n", "j", "k")
            await pilot.pause()
            assert app.screen.query_one("#approval-field-input", Input).value == "yanjk"
            assert app.calls == []
            assert isinstance(app.screen, ApprovalOverlay)
            await pilot.press("escape")
            await pilot.pause()
            assert "> name = yanjk" in _text(app, "#approval-fields")
            assert app.calls == []
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))

    asyncio.run(scenario())


def test_tab_while_editing_saves_and_keeps_editing_next_field():
    async def scenario():
        app = FakeTui([_elicitation("e1", fields=("name", "email"))])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            await pilot.press("i")
            await pilot.pause()
            field_input = app.screen.query_one("#approval-field-input", Input)
            await pilot.press(*"Ada")
            await pilot.press("tab")
            await pilot.pause()
            assert app.focused is field_input
            assert field_input.value == ""
            fields_text = _text(app, "#approval-fields")
            assert "  name = Ada" in fields_text
            assert "> email = (empty)" in fields_text
            assert "Editing email" in _text(app, "#approval-hint")

    asyncio.run(scenario())


def test_edit_key_on_sampling_only_toasts():
    async def scenario():
        app = FakeTui([_sampling("a1")])
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            await pilot.press("i")
            await pilot.pause()
            assert app.store.state.toast.text == "Only elicitation fields can be edited."
            assert app.screen.query_one("#approval-field-input", Input).display is False
            assert app.calls == []

    asyncio.run(scenario())


def _approval_frame(seq: int, event_type: str, **data) -> StreamFrame:
    """One ephemeral lifecycle frame shaped like the backend approval events."""
    return StreamFrame(
        channel="lifecycle",
        cursor=seq,
        event={
            "event": "lifecycle",
            "type": event_type,
            "agent": str(data.get("agent") or ""),
            "ephemeral": True,
            "ephemeral_sequence": seq,
            "data": dict(data),
        },
    )


def test_overlay_follows_real_store_approval_events():
    async def scenario():
        app = FakeTui([])
        app.store.set_sessions([SessionBrief(id="s1", name="Demo", status="idle")])
        app.store.set_active_session("s1")
        async with app.run_test(size=SIZE) as pilot:
            await _open_overlay(app, pilot)
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))

            app.store.apply_frame(
                "s1",
                _approval_frame(
                    1,
                    "mcp_approval_requested",
                    id="ap-1",
                    server="files",
                    agent="worker-1",
                    capability="sampling",
                    details={"max_tokens": 256},
                    created_at=time.time(),
                ),
            )
            assert len(app.store.state.approvals) == 1

            results = await _open_overlay(app, pilot)
            assert isinstance(app.screen, ApprovalOverlay)
            assert "1/1" in _text(app, "#approval-title")
            body = _text(app, "#approval-body")
            assert "Server: files" in body
            assert "Agent: worker-1" in body
            assert "Max tokens: 256" in body

            app.store.apply_frame(
                "s1",
                _approval_frame(2, "mcp_approval_resolved", id="ap-1", decision="allow"),
            )
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert results == [False]
            assert app.calls == []

    asyncio.run(scenario())
