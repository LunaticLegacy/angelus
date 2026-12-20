"""Tests for the Angelus TUI workbench (M1) against an in-memory fake client.

The fake implements :class:`angelus.tui.contract.BackendClient`; every test
drives the real :class:`angelus.tui.app.AngelusTui` through Textual's
``run_test`` pilot.  Command-registry tests are plain functions.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from angelus.tui.app import AngelusTui
from angelus.tui.commands import (
    COMMANDS,
    GROUP_ORDER,
    CommandContext,
    CommandError,
    blocked_reason,
    execute_command,
    filter_commands,
    get_spec,
    group_commands,
    parse_command_line,
)
from angelus.tui.contract import (
    BackendClient,
    MessageCard,
    RunStatus,
    SessionBrief,
    StreamFrame,
)
from angelus.tui.widgets.confirm import ConfirmScreen
from angelus.tui.widgets.help import HelpScreen
from angelus.tui.widgets.new_session import NewSessionScreen
from angelus.tui.widgets.command_line import CommandInput, CommandLine
from textual.widgets import Input, TextArea

SIZE = (160, 48)


# ---------------------------------------------------------------------------
# In-memory fake backend
# ---------------------------------------------------------------------------
class FakeClient:
    """Minimal in-memory :class:`BackendClient` implementation."""

    base_url = "http://fake.local"

    def __init__(
        self,
        *,
        running: bool = False,
        messages: dict[str, list[MessageCard]] | None = None,
        stream_delay: float = 0.02,
    ) -> None:
        self.sessions: list[SessionBrief] = [
            SessionBrief(
                id="s1",
                name="Trace refactor",
                project_path="/work/angelus",
                status="running" if running else "idle",
            ),
            SessionBrief(id="s2", name="Graph script", status="idle"),
        ]
        self.messages: dict[str, list[MessageCard]] = messages or {
            "s1": [
                MessageCard(
                    role="user",
                    agent="you",
                    content="hello agents [x]",
                    created_at=1_700_000_000.0,
                ),
                MessageCard(
                    role="assistant",
                    agent="coordinator",
                    content="working on it",
                    created_at=1_700_000_060.0,
                    usage={"input": 100, "output": 50},
                ),
            ],
            "s2": [],
        }
        self.running = running
        self.stream_delay = stream_delay
        self.calls: list[tuple] = []
        self.closed = False
        self._next_id = 3

    # -- sessions ---------------------------------------------------------
    async def list_sessions(self) -> list[SessionBrief]:
        self.calls.append(("list_sessions",))
        return list(self.sessions)

    async def create_session(
        self,
        name: str,
        *,
        project_id: str | None = None,
        project_path: str | None = None,
    ) -> SessionBrief:
        self.calls.append(("create_session", name))
        brief = SessionBrief(id=f"s{self._next_id}", name=name, project_path=project_path)
        self._next_id += 1
        self.sessions.append(brief)
        self.messages[brief.id] = []
        return brief

    async def get_messages(
        self, session_id: str, *, agent: str | None = None, limit: int = 200
    ) -> list[MessageCard]:
        self.calls.append(("get_messages", session_id))
        return list(self.messages.get(session_id, []))

    async def get_run_status(self, session_id: str) -> RunStatus:
        self.calls.append(("get_run_status", session_id))
        if self.running:
            return RunStatus(
                session_id=session_id,
                status="running",
                active=True,
                started_at=time.time(),
            )
        return RunStatus(session_id=session_id, status="idle", active=False)

    # -- run control ------------------------------------------------------
    async def send_message(
        self,
        session_id: str,
        message: str,
        *,
        target_agent: str | None = None,
        connector_id: str | None = None,
    ) -> RunStatus:
        self.calls.append(("send_message", session_id, message))
        self.messages.setdefault(session_id, []).append(
            MessageCard(role="user", agent="you", content=message, created_at=time.time())
        )
        self.running = True
        return RunStatus(
            session_id=session_id,
            status="running",
            active=True,
            started_at=time.time(),
        )

    async def stop_run(
        self,
        session_id: str,
        *,
        force: bool = False,
        reason: str = "user_requested",
    ) -> dict:
        self.calls.append(("stop_run", session_id, force))
        self.running = False
        return {"session_id": session_id, "accepted": True, "state": "stopping"}

    async def control_run(
        self,
        session_id: str,
        *,
        action: str = "steer",
        message: str = "",
        agent_id: str = "all",
        reason: str = "user_requested",
    ) -> dict:
        self.calls.append(("control_run", session_id, action, message))
        return {"session_id": session_id, "accepted": True}

    async def stream_combined(
        self,
        session_id: str,
        *,
        graph_cursor: int = 0,
        event_cursor: int = 0,
        ephemeral_cursor: int | None = None,
    ):
        self.calls.append(("stream_combined", session_id, event_cursor, ephemeral_cursor))
        yield StreamFrame(
            channel="lifecycle",
            cursor=event_cursor + 1,
            event={
                "type": "agent:tool_started",
                "agent": "coordinator",
                "data": {"name": "read_file"},
            },
        )
        await asyncio.sleep(self.stream_delay)
        yield StreamFrame(channel="control", cursor=None, event={"closed": True})

    async def get_version(self) -> str:
        self.calls.append(("get_version",))
        return "0.9.9-test"

    async def aclose(self) -> None:
        self.calls.append(("aclose",))
        self.closed = True


def _calls(client: FakeClient, name: str) -> list[tuple]:
    return [call for call in client.calls if call[0] == name]


def _text(app, selector: str) -> str:
    """Plain text of the Static-like widget on the active screen."""
    widget = app.screen.query_one(selector)
    rendered = widget.render()
    return getattr(rendered, "plain", str(rendered))


async def _settle(pilot, predicate=None, attempts: int = 40) -> bool:
    """Pump the app until ``predicate`` is true (or attempts run out)."""
    for _ in range(attempts):
        await pilot.pause()
        if predicate is None:
            return True
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return bool(predicate()) if predicate is not None else True


# ---------------------------------------------------------------------------
# Pure command-registry tests
# ---------------------------------------------------------------------------
def test_registry_groups_and_order():
    assert GROUP_ORDER == ("Go", "Session", "Run", "View", "Context", "Graph", "Settings", "Data", "Help")
    groups_in_registry = []
    for spec in COMMANDS:
        if spec.group not in groups_in_registry:
            groups_in_registry.append(spec.group)
    assert tuple(groups_in_registry) == GROUP_ORDER
    names = [spec.name for spec in COMMANDS]
    assert len(names) == len(set(names))
    for required in (
        "sessions",
        "chat",
        "timeline",
        "inspector",
        "composer",
        "tab",
        "zoom",
        "rail",
        "follow",
        "split",
        "new",
        "switch",
        "rename",
        "project",
        "pin",
        "unpin",
        "delete",
        "clear",
        "filter",
        "agent",
        "all-agents",
        "send",
        "stop",
        "force-stop",
        "steer",
        "status",
        "retry",
        "approvals",
        "approve",
        "reject",
        "plan",
        "agents",
        "trace",
        "trace call",
        "trace req",
        "trace streams",
        "calls",
        "usage",
        "notes",
        "note new",
        "note pin",
        "handoffs",
        "artifacts",
        "events",
        "compact",
        "compactions",
        "context",
        "context graph",
        "context preview",
        "context export",
        "context import",
        "context archive",
        "graph",
        "graph info",
        "recover",
        "workflow",
        "workflow add-agent",
        "workflow rm-agent",
        "workflow connect",
        "workflow disconnect",
        "workflow mapper",
        "workflow router",
        "connectors",
        "connector test",
        "connector models",
        "settings",
        "run-profile",
        "tools",
        "context-handlers",
        "mcp",
        "mcp probe",
        "mcp bindings",
        "plugins",
        "external-agents",
        "theme",
        "export",
        "import",
        "open-folder",
        "workspace pick",
        "help",
        "keys",
        "version",
        "quit",
    ):
        assert get_spec(required) is not None, required


def test_composer_flags_exact_set():
    expected = {
        "help",
        "new",
        "switch",
        "delete",
        "clear",
        "plan",
        "agents",
        "usage",
        "trace",
        "agent",
        "stop",
        "force-stop",
        "compact",
        "connectors",
        "settings",
        "quit",
        "exit",
    }
    actual = {spec.name for spec in COMMANDS if spec.composer}
    assert actual == expected


def test_requires_values():
    assert get_spec("stop").requires == "running"
    assert get_spec("force-stop").requires == "running"
    assert get_spec("steer").requires == "running"
    assert get_spec("compact").requires == "idle"
    assert get_spec("context import").requires == "idle"
    for name in ("approvals", "approve", "reject"):
        assert get_spec(name).requires == "approval"
    for name in (
        "timeline",
        "inspector",
        "composer",
        "tab",
        "follow",
        "split",
        "rename",
        "project",
        "pin",
        "unpin",
        "delete",
        "clear",
        "filter",
        "agent",
        "all-agents",
        "send",
        "status",
        "plan",
        "agents",
        "trace",
        "trace call",
        "trace req",
        "trace streams",
        "calls",
        "usage",
        "notes",
        "note new",
        "note pin",
        "handoffs",
        "artifacts",
        "events",
        "graph",
        "graph info",
        "workflow",
        "workflow add-agent",
        "mcp bindings",
        "export",
        "open-folder",
    ):
        assert get_spec(name).requires == "session", name
    for name in ("sessions", "new", "switch", "zoom", "rail", "help", "keys", "version", "quit", "connectors", "settings"):
        assert get_spec(name).requires == "always", name
    assert {spec.requires for spec in COMMANDS} <= {"always", "session", "running", "idle", "approval"}


def test_parse_command_line():
    assert parse_command_line("//literal text") is None
    assert parse_command_line("plain text") is None
    assert parse_command_line("   ") is None
    assert parse_command_line(":") is None

    parsed = parse_command_line(":trace call abc-123")
    assert parsed is not None
    assert parsed.name == "trace call"
    assert parsed.args == ("abc-123",)

    parsed = parse_command_line("/steer please hurry")
    assert parsed is not None
    assert parsed.name == "steer"
    assert parsed.args == ("please", "hurry")

    parsed = parse_command_line(':new "my session" --project=p1 --path=/tmp/x --global')
    assert parsed is not None
    assert parsed.name == "new"
    assert parsed.args == ("my session",)
    assert parsed.flags == {"project": "p1", "path": "/tmp/x", "global": True}

    parsed = parse_command_line(":filter [brackets] allowed")
    assert parsed is not None
    assert parsed.name == "filter"
    assert parsed.args == ("[brackets]", "allowed")

    parsed = parse_command_line(":stop")
    assert parsed is not None and parsed.args == ()

    with pytest.raises(CommandError):
        parse_command_line(':send "unterminated')


def test_blocked_reason_messages():
    idle = CommandContext(session_selected=True, running=False, pending_approvals=0)
    no_session = CommandContext(session_selected=False, running=False, pending_approvals=0)
    running = CommandContext(session_selected=True, running=True, pending_approvals=0)
    approval = CommandContext(session_selected=True, running=False, pending_approvals=1)

    assert blocked_reason(get_spec("help"), no_session) is None
    assert blocked_reason(get_spec("timeline"), no_session) == "needs a selected session"
    assert blocked_reason(get_spec("timeline"), idle) is None
    assert blocked_reason(get_spec("stop"), idle) == "needs a running run"
    assert blocked_reason(get_spec("stop"), running) is None
    assert blocked_reason(get_spec("compact"), running) == "needs an idle session"
    assert blocked_reason(get_spec("compact"), idle) is None
    assert blocked_reason(get_spec("approvals"), idle) == "needs a pending approval"
    assert blocked_reason(get_spec("approvals"), approval) is None


def test_filter_and_group_commands():
    items = filter_commands("trace")
    names = [spec.name for spec, _ in items]
    assert names[0] == "trace"
    assert {"trace call", "trace req", "trace streams"} <= set(names)

    composer_items = filter_commands("", composer_only=True)
    assert all(spec.composer for spec, _ in composer_items)
    assert len(composer_items) == 17

    ctx = CommandContext(session_selected=False, running=False, pending_approvals=0)
    blocked = dict((spec.name, reason) for spec, reason in filter_commands("stop", ctx=ctx))
    assert blocked["stop"] == "needs a running run"

    grouped = group_commands(filter_commands(""))
    assert [group for group, _ in grouped] == list(GROUP_ORDER)
    assert all(group_items for _, group_items in grouped)


def test_execute_command_errors_without_app():
    class StubStore:
        def __init__(self, state):
            self.state = state

    class StubState:
        active_session_id = None
        is_running = False
        approvals = ()
        sessions = ()
        timeline = []
        messages = []

        def visible_timeline(self):
            return []

        def agent_names(self):
            return []

    class StubApp:
        def __init__(self):
            self.store = StubStore(StubState())
            self.toasts = []

        def action_show_help(self):
            self.toasts.append(("help",))

    app = StubApp()
    with pytest.raises(CommandError) as excinfo:
        execute_command(app, ":bogus")
    assert "unknown command: bogus" in str(excinfo.value)
    assert "try :help" in str(excinfo.value)

    with pytest.raises(CommandError) as excinfo:
        execute_command(app, ":compact")
    assert str(excinfo.value) == "needs a selected session"

    with pytest.raises(CommandError) as excinfo:
        execute_command(app, ":stop")
    assert str(excinfo.value) == "needs a running run"

    with pytest.raises(CommandError) as excinfo:
        execute_command(app, ":rename other")
    assert str(excinfo.value) == "needs a selected session"

    with pytest.raises(CommandError) as excinfo:
        execute_command(app, ":trace call abc")
    assert str(excinfo.value) == "needs a selected session"

    # Context commands need a session per the command-group spec.
    for line in (":context", ":context graph", ":compactions", ":context preview", ":context archive"):
        with pytest.raises(CommandError) as excinfo:
            execute_command(app, line)
        assert str(excinfo.value) == "needs a selected session", line


def test_command_registry_matches_spec():
    from angelus.tui.commands import COMMANDS

    assert list(dict.fromkeys(c.group for c in COMMANDS)) == [
        "Go", "Session", "Run", "View", "Context", "Graph", "Settings", "Data", "Help",
    ]
    requires = {c.name: c.requires for c in COMMANDS}
    assert requires["compact"] == "idle" and requires["context import"] == "idle"
    assert requires["stop"] == requires["force-stop"] == requires["steer"] == "running"
    assert requires["approve"] == requires["reject"] == requires["approvals"] == "approval"
    assert requires["switch"] == requires["new"] == requires["sessions"] == "always"
    assert requires["send"] == requires["mcp bindings"] == "session"
    assert requires["context"] == requires["context graph"] == "session"
    assert [c.name for c in COMMANDS if c.composer] == [
        "new", "switch", "delete", "clear", "agent", "stop", "force-stop",
        "plan", "agents", "trace", "usage", "compact", "connectors", "settings", "help",
        "quit", "exit",
    ]
    stop = next(c for c in COMMANDS if c.name == "stop")
    assert stop.alias == ("run.stop",)


def test_execute_command_not_available_in_milestone():
    class State:
        active_session_id = "s1"
        is_running = False
        approvals = ()
        sessions = ()
        timeline = []
        messages = []

    class App:
        def __init__(self):
            self.store = type("Store", (), {"state": State()})()

    app = App()
    for line in (":rename other", ":pin", ":trace call abc", ":graph", ":context export", ":connectors", ":export", ":workflow"):
        with pytest.raises(CommandError) as excinfo:
            execute_command(app, line)
        assert str(excinfo.value) == "not available in this milestone", line


# ---------------------------------------------------------------------------
# Workbench tests (Textual pilot)
# ---------------------------------------------------------------------------
def test_workbench_mounts_and_shows_session():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "Trace refactor" in _text(app, "#top-bar"))
            top = _text(app, "#top-bar")
            assert "Project: /work/angelus" in top
            assert "Session: Trace refactor" in top
            assert "idle" in top
            assert "approval" in top
            rail = _text(app, "#rail-rows")
            assert "Trace refactor" in rail
            assert "Graph script" in rail
            assert "live" in top
            # Timeline pane owns the initial focus.
            assert app.store.state.layout.focus == "timeline"
            assert app.screen is not None
            assert _calls(client, "list_sessions")
            assert _calls(client, "get_messages")[0][1] == "s1"
        assert client.closed is True

    asyncio.run(scenario())


def test_messages_hydrate_into_chat():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            ok = await _settle(
                pilot,
                lambda: "working on it" in _text(app, "#chat-rows")
                and "hello agents [x]" in _text(app, "#chat-rows"),
            )
            assert ok
            chat = _text(app, "#chat-rows")
            assert "hello agents [x]" in chat
            assert "working on it" in chat
            assert "you" in chat
            assert "@coordinator" in chat
            # Live tool events stay out of the chat log and appear in the
            # event timeline (secondary Activity view) instead.
            assert "read_file" not in chat
            activity = _text(app, "#timeline-rows")
            assert "hello agents [x]" in activity
            assert "read_file" in activity
            assert "❯" in activity
            assert "⚒" in activity
            # Top bar token total comes from message usage.
            assert "tok 150" in _text(app, "#top-bar")

    asyncio.run(scenario())


def test_center_defaults_to_chat_and_brackets_toggle_activity():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            assert app.store.state.layout.center_mode == "chat"
            assert app.query_one("#chat-pane").display is True
            assert app.query_one("#timeline-pane").display is False
            # `]` and `[` switch the center tab to Activity and back.
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("]")
            await _settle(pilot, lambda: app.store.state.layout.center_mode == "activity")
            assert app.query_one("#timeline-pane").display is True
            assert app.query_one("#chat-pane").display is False
            assert "view: activity" in app.store.state.toast.text
            await pilot.press("[")
            await _settle(pilot, lambda: app.store.state.layout.center_mode == "chat")
            assert app.query_one("#chat-pane").display is True
            assert "view: chat" in app.store.state.toast.text
            # Removed gt/gT bindings no longer switch the center view.
            await pilot.press("g", "t")
            await pilot.pause()
            assert app.store.state.layout.center_mode == "chat"

    asyncio.run(scenario())


def test_chat_shows_live_notices_but_keeps_tool_events_in_activity():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            app.store.apply_frame(
                "s1",
                StreamFrame(
                    channel="lifecycle",
                    cursor=1,
                    event={"seq": 1, "event": "lifecycle", "type": "agent:tool_started", "agent": "code", "data": {"name": "live_tool_xyz"}},
                ),
            )
            app.store.apply_frame(
                "s1",
                StreamFrame(
                    channel="lifecycle",
                    cursor=2,
                    event={"seq": 2, "event": "error", "type": "execution_failed", "data": {"error": "live_boom"}},
                ),
            )
            await pilot.pause()
            chat = _text(app, "#chat-rows")
            activity = _text(app, "#timeline-rows")
            assert "live_boom" in chat
            assert "live_tool_xyz" not in chat
            assert "live_tool_xyz" in activity
            assert "live_boom" in activity

    asyncio.run(scenario())


def test_ephemeral_stream_deltas_render_live_in_chat():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            await app.send_message("stream please")
            assert await _settle(pilot, lambda: app.store.state.is_running)
            app.store.apply_frame(
                "s1",
                StreamFrame(
                    channel="lifecycle",
                    cursor=1,
                    event={
                        "ephemeral": True,
                        "type": "agent:stream_delta",
                        "agent": "coordinator",
                        "ephemeral_sequence": 1,
                        "data": {"channel": "content", "round": 1, "delta": "Hello "},
                    },
                ),
            )
            app.store.apply_frame(
                "s1",
                StreamFrame(
                    channel="lifecycle",
                    cursor=2,
                    event={
                        "ephemeral": True,
                        "type": "agent:stream_delta",
                        "agent": "coordinator",
                        "ephemeral_sequence": 2,
                        "data": {"channel": "content", "round": 1, "delta": "world"},
                    },
                ),
            )
            shown = await _settle(
                pilot,
                lambda: "Hello world" in _text(app, "#chat-rows")
                and "streaming…" in _text(app, "#chat-rows"),
            )
            assert shown
            # Finishing the run clears the live row until durable history lands.
            client.running = False
            await app.refresh_status()
            await _settle(pilot, lambda: not app.store.state.is_running)
            assert "streaming…" not in _text(app, "#chat-rows")

    asyncio.run(scenario())


def test_events_and_chat_commands_switch_center_mode():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            app.execute_command(":events")
            assert await _settle(pilot, lambda: app.store.state.layout.center_mode == "activity")
            assert app.query_one("#timeline-pane").display is True
            app.execute_command(":chat")
            assert await _settle(pilot, lambda: app.store.state.layout.center_mode == "chat")
            assert app.query_one("#chat-pane").display is True

    asyncio.run(scenario())


def test_composer_enter_sends_message_and_echoes():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            app.focus_panel("composer")
            await pilot.pause()
            assert app.store.state.layout.focus == "composer"
            composer_input = app.query_one("#composer-input", TextArea)
            assert composer_input.has_focus
            assert app.mode.mode == "normal"
            await pilot.press("i")
            assert app.mode.mode == "insert"
            await pilot.press(*"ping")
            await pilot.pause()
            assert composer_input.text == "ping"
            await pilot.press("enter")
            sent = await _settle(pilot, lambda: bool(_calls(client, "send_message")))
            assert sent
            assert _calls(client, "send_message")[0] == ("send_message", "s1", "ping")
            assert composer_input.text == ""
            shown = await _settle(pilot, lambda: "ping" in _text(app, "#chat-rows"))
            assert shown

    asyncio.run(scenario())


def test_composer_newline_keys_insert_breaks_and_enter_sends_multiline():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "hello agents [x]" in _text(app, "#chat-rows"))
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            await pilot.press(*"first")
            await pilot.press("alt+enter")
            await pilot.press(*"second")
            await pilot.press("ctrl+j")
            await pilot.press(*"third")
            await pilot.press("shift+enter")
            await pilot.press(*"fourth")
            await pilot.pause()
            assert composer_input.text == "first\nsecond\nthird\nfourth"
            assert composer_input.size.height == 4
            assert _calls(client, "send_message") == []
            await pilot.press("enter")
            sent = await _settle(pilot, lambda: bool(_calls(client, "send_message")))
            assert sent
            assert _calls(client, "send_message")[0] == (
                "send_message",
                "s1",
                "first\nsecond\nthird\nfourth",
            )
            assert composer_input.text == ""
            assert composer_input.size.height == 1

    asyncio.run(scenario())


def test_composer_grows_caps_and_scrolls_for_long_input():
    from angelus.tui.widgets.composer import MAX_INPUT_ROWS

    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            composer = app.query_one("#composer")
            long_text = "\n".join(f"row {i}" for i in range(16))
            composer_input.text = long_text
            await pilot.pause()
            assert composer_input.size.height == MAX_INPUT_ROWS
            assert composer.size.height == MAX_INPUT_ROWS + 1
            assert composer_input.max_scroll_y > 0
            composer_input.scroll_to(y=0)
            await pilot.pause()
            assert composer_input.scroll_y == 0
            composer_input.scroll_to(y=4, animate=False)
            await pilot.pause()
            assert composer_input.scroll_y == 4
            # A soft-wrapped single long line grows the composer too and
            # eventually scrolls internally.
            composer_input.text = "x" * 2000
            await pilot.pause()
            assert composer_input.size.height == MAX_INPUT_ROWS
            assert composer_input.max_scroll_y > 0
            # Clearing the input collapses back to one row.
            composer_input.text = ""
            await pilot.pause()
            assert composer_input.size.height == 1
            assert composer.size.height == 2
            assert composer_input.max_scroll_y == 0

    asyncio.run(scenario())


def test_typing_in_composer_does_not_trigger_bindings():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            typed = "s?n1q:A"
            screen_before = app.screen
            await pilot.press(*typed)
            await pilot.pause()
            assert composer_input.text == typed
            assert app.screen is screen_before
            assert not app.query_one(CommandLine).active
            assert not isinstance(app.screen, HelpScreen)
            assert not isinstance(app.screen, NewSessionScreen)
            assert _calls(client, "stop_run") == []
            assert app.store.state.layout.inspector_tab == "plan"

    asyncio.run(scenario())


def test_modal_insert_escape_and_visual_yank():
    from angelus.tui.widgets.chat import ChatPane

    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "working on it" in _text(app, "#chat-rows"))
            app.focus_panel("timeline")
            await pilot.pause()
            chat = app.query_one(ChatPane)
            await pilot.press("g", "g")
            await pilot.press("v")
            await pilot.pause()
            assert app.mode.mode == "visual"
            assert chat._visual_anchor == 0
            await pilot.press("j")
            await pilot.press("y")
            await pilot.pause()
            assert app.mode.mode == "normal"
            assert "copied 2 items" in app.store.state.toast.text

            app.focus_panel("composer")
            await pilot.pause()
            assert app.mode.mode == "normal"
            await pilot.press("i")
            await pilot.press(*"draft")
            await pilot.press("escape")
            await pilot.pause()
            assert app.mode.mode == "normal"
            assert app.query_one("#composer-input", TextArea).text == "draft"
            # Space is unbound in Normal and does not open anything or edit text.
            await pilot.press("space")
            await pilot.pause()
            assert app.mode.mode == "normal"
            assert app.query_one("#composer-input", TextArea).text == "draft"

    asyncio.run(scenario())


def test_ctrl_c_stops_run_when_running():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            ok = await _settle(pilot, lambda: app.store.state.is_running)
            assert ok
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("ctrl+c")
            stopped = await _settle(pilot, lambda: bool(_calls(client, "stop_run")))
            assert stopped
            assert _calls(client, "stop_run")[0] == ("stop_run", "s1", False)
            assert "stop requested" in app.store.state.toast.text
            assert "stop requested" in _text(app, "#toast")

    asyncio.run(scenario())


def test_force_stop_command():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            await pilot.press(*"force-stop")
            await pilot.press("enter")
            await _settle(pilot, lambda: isinstance(app.screen, ConfirmScreen))
            await pilot.press("y")
            assert await _settle(pilot, lambda: bool(_calls(client, "stop_run")))
            assert _calls(client, "stop_run")[0] == ("stop_run", "s1", True)
            assert "force-stop requested" in app.store.state.toast.text

    asyncio.run(scenario())


def test_composer_enter_steers_while_running():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            assert "running — instruction applies at next safe turn boundary" in _text(app, "#composer-hint")
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            await pilot.press(*"hurry")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: bool(_calls(client, "control_run")))
            assert _calls(client, "control_run")[0] == ("control_run", "s1", "steer", "hurry")
            assert _calls(client, "send_message") == []
            assert composer_input.text == ""
            assert "steer queued" in app.store.state.toast.text
            assert "next safe turn boundary" in app.store.state.toast.text

    asyncio.run(scenario())


def test_composer_colon_quit_twice_when_running():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            await pilot.press(*":quit")
            await pilot.press("enter")
            await pilot.pause()
            assert app.return_code is None
            assert "quit again" in app.store.state.toast.text
            assert composer_input.text == ""
            assert _calls(client, "send_message") == []
            await pilot.press(*":quit")
            await pilot.press("enter")
            await pilot.pause()
            assert app.return_code == 0
            assert _calls(client, "send_message") == []

    asyncio.run(scenario())


def test_composer_colon_exit_quits_instead_of_sending():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            await pilot.press(*":exit")
            await pilot.press("enter")
            await pilot.pause()
            assert app.return_code == 0
            assert _calls(client, "send_message") == []

    asyncio.run(scenario())


def test_composer_slash_exit_quits():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("composer")
            await pilot.pause()
            composer_input = app.query_one("#composer-input", TextArea)
            await pilot.press("i")
            await pilot.press(*"/exit")
            await pilot.press("enter")
            await pilot.pause()
            assert app.return_code == 0
            assert _calls(client, "send_message") == []

    asyncio.run(scenario())


def test_composer_slash_command_and_literal_escape():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            composer_input = app.query_one("#composer-input", TextArea)
            app.focus_panel("composer")
            await pilot.pause()
            await pilot.press("i")
            composer_input.text = "/stop"
            await pilot.pause()
            await pilot.press("enter")
            assert await _settle(pilot, lambda: bool(_calls(client, "stop_run")))
            assert _calls(client, "stop_run")[0] == ("stop_run", "s1", False)
            assert composer_input.text == ""

            # Idle again: "//text" sends the literal text with one slash stripped.
            client.running = False
            await app.refresh_status()
            await _settle(pilot)
            composer_input.text = "//literal /slash"
            await pilot.pause()
            await pilot.press("enter")
            assert await _settle(pilot, lambda: bool(_calls(client, "send_message")))
            assert _calls(client, "send_message")[0] == ("send_message", "s1", "/literal /slash")

    asyncio.run(scenario())


def test_command_line_trace_switches_inspector_tab():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            assert app.screen.query_one(CommandLine) is line
            assert not app.store.state.layout.palette_open
            await pilot.press(*"trace")
            await pilot.pause()
            assert line.input.value == "trace"
            completions = _text(app, "#command-completions")
            assert "trace call <call_id>" in completions
            await pilot.press("enter")
            assert await _settle(pilot, lambda: app.store.state.layout.inspector_tab == "trace")
            assert await _settle(pilot, lambda: not line.active)
            assert app.store.state.layout.palette_open is False
            assert "Trace inspector arrives in M3." in _text(app, "#inspector-body")
            trace_button = app.query_one("#tab-trace")
            assert trace_button.has_class("-active")
            assert not app.query_one("#tab-plan").has_class("-active")

    asyncio.run(scenario())


def test_command_line_blocked_entry_stays_open():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            await pilot.press(*"approvals")
            await pilot.pause()
            completions = _text(app, "#command-completions")
            assert "needs a pending approval" in completions
            await pilot.press("enter")
            await _settle(pilot, lambda: "needs a pending approval" in app.store.state.toast.text)
            assert app.store.state.toast.text == "needs a pending approval"
            assert line.active
            assert line.input.value == "approvals"
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not line.active)
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_command_line_tab_completes_and_history_navigates():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            await pilot.press(*"sw")
            await pilot.pause()
            await pilot.press("tab")
            await pilot.pause()
            assert line.input.value == "switch "
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not line.active)
            # Submit a command, reopen the line, and recall history with Up.
            await pilot.press(":")
            await _settle(pilot, lambda: line.active)
            await pilot.press(*"version")
            await pilot.press("enter")
            await _settle(pilot, lambda: "0.9.9-test" in app.store.state.toast.text)
            await pilot.press(":")
            await _settle(pilot, lambda: line.active)
            # Pick a draft with no completion candidates so Up/Down browse
            # history instead of the anchored candidate list.
            await pilot.press(*"zz")
            await pilot.pause()
            await pilot.press("up")
            await pilot.pause()
            assert line.input.value == "version"
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not line.active)

    asyncio.run(scenario())


def test_help_overlay_opens_and_closes():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("f1")
            assert await _settle(pilot, lambda: isinstance(app.screen, HelpScreen))
            help_text = _text(app, "#help-body")
            assert "KEYS" in help_text
            assert "COMMANDS" in help_text
            for group in GROUP_ORDER:
                assert group.upper() in help_text
            assert "force-stop" in help_text
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not isinstance(app.screen, HelpScreen))
            assert app.store.state.layout.help_open is False

    asyncio.run(scenario())


def test_new_session_modal_creates_session():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "Trace refactor" in _text(app, "#top-bar"))
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            await pilot.press(*"new")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: isinstance(app.screen, NewSessionScreen))
            await pilot.press(*"alpha")
            await pilot.pause()
            assert app.screen.query_one("#new-session-input", Input).value == "alpha"
            await pilot.press("enter")
            assert await _settle(pilot, lambda: bool(_calls(client, "create_session")))
            assert _calls(client, "create_session")[0] == ("create_session", "alpha")
            assert await _settle(
                pilot,
                lambda: app.store.state.active_session_id == "s3"
                and "alpha" in _text(app, "#top-bar"),
            )
            assert not isinstance(app.screen, NewSessionScreen)
            rail = _text(app, "#rail-rows")
            assert "alpha" in rail
            assert "session created: alpha" in app.store.state.toast.text

    asyncio.run(scenario())


def test_toggle_rail_and_zoom():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            screen = app.screen
            assert app.store.state.layout.rail_visible is True
            app.execute_command(":rail")
            await pilot.pause()
            assert app.store.state.layout.rail_visible is False
            assert screen.has_class("rail-hidden")
            app.execute_command(":rail")
            await pilot.pause()
            assert app.store.state.layout.rail_visible is True
            assert not screen.has_class("rail-hidden")

            app.execute_command(":zoom")
            await pilot.pause()
            assert app.store.state.layout.zoom is True
            assert screen.has_class("zoomed")
            app.execute_command(":zoom")
            await pilot.pause()
            assert app.store.state.layout.zoom is False
            assert not screen.has_class("zoomed")

    asyncio.run(scenario())


def test_responsive_breakpoints():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            screen = app.screen
            assert not screen.has_class("narrow")
            assert not screen.has_class("minimal")
            await pilot.resize_terminal(90, 30)
            await _settle(pilot, lambda: screen.has_class("narrow"))
            assert screen.has_class("narrow")
            assert not screen.has_class("minimal")
            await pilot.resize_terminal(60, 24)
            await _settle(pilot, lambda: screen.has_class("minimal"))
            assert screen.has_class("minimal")
            assert screen.has_class("narrow")
            await pilot.resize_terminal(160, 48)
            await _settle(pilot, lambda: not screen.has_class("minimal"))
            assert not screen.has_class("narrow")
            assert not screen.has_class("minimal")

    asyncio.run(scenario())


def test_rail_navigation_enter_switches_session():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("rail")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"
            await pilot.press("j")
            await pilot.pause()
            await pilot.press("enter")
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s2")
            assert await _settle(pilot, lambda: "Graph script" in _text(app, "#top-bar"))

    asyncio.run(scenario())


def test_filter_agent_cycle_and_follow():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "working on it" in _text(app, "#chat-rows"))
            app.focus_panel("timeline")
            await pilot.pause()
            # Agent filter via ex commands (all -> one -> all).
            app.execute_command(":agent coordinator")
            await pilot.pause()
            assert app.store.state.agent_filter == "coordinator"
            app.execute_command(":all-agents")
            await pilot.pause()
            assert app.store.state.agent_filter is None
            assert "coordinator" in app.store.agent_names()

            # Follow toggle via ex command.
            app.execute_command(":follow")
            await pilot.pause()
            assert app.store.state.layout.follow is False
            app.execute_command(":follow")
            await pilot.pause()
            assert app.store.state.layout.follow is True

            # "/" opens the shared bottom command line with live search
            # preview; Esc restores the filter and the original focus.
            await pilot.press("/")
            await pilot.pause()
            line = app.query_one(CommandLine)
            assert line.active
            assert line.prompt == "/"
            assert app.focused is line.input
            await pilot.press(*"hello")
            await pilot.pause()
            assert app.store.state.text_filter == "hello"
            filtered = _text(app, "#chat-rows")
            assert "hello agents [x]" in filtered
            assert "working on it" not in filtered
            await pilot.press("escape")
            await pilot.pause()
            assert app.store.state.text_filter == ""
            assert "working on it" in _text(app, "#chat-rows")
            assert not line.active
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_inspector_tabs_and_click():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "working on it" in _text(app, "#chat-rows"))
            app.focus_panel("inspector")
            await pilot.pause()
            await pilot.press("]")
            await pilot.pause()
            assert app.store.state.layout.inspector_tab == "agents"
            agents_body = _text(app, "#inspector-body")
            assert "coordinator" in agents_body
            # A numeric count advances several tabs at once.
            await pilot.press("2", "]")
            await pilot.pause()
            assert app.store.state.layout.inspector_tab == "usage"
            usage_body = _text(app, "#inspector-body")
            assert "150" in usage_body
            await pilot.press("2", "]")
            await pilot.pause()
            assert app.store.state.layout.inspector_tab == "plan"
            # `[` wraps backwards from the first tab to the last.
            await pilot.press("[")
            await pilot.pause()
            assert app.store.state.layout.inspector_tab == "notes"
            assert "Session notes arrive in M2." in _text(app, "#inspector-body")
            # Clicking a tab header also switches.
            await pilot.click("#tab-plan")
            await _settle(pilot, lambda: app.store.state.layout.inspector_tab == "plan")
            assert app.store.state.layout.inspector_tab == "plan"
            assert "No plan loaded yet." in _text(app, "#inspector-body")

    asyncio.run(scenario())


async def _settle_chat_scroll(pilot, app, predicate=None, attempts: int = 80) -> bool:
    """Pump until the Chat scroller has settled, then check a predicate."""
    for _ in range(attempts):
        await pilot.pause()
        scroller = app.query_one("#chat-scroll")
        if not scroller.region.size:
            continue
        if predicate is not None and predicate():
            return True
        if predicate is None and scroller.scroll_offset.y == scroller.max_scroll_y:
            return True
    return predicate() if predicate is not None else False


def test_follow_scrolls_to_bottom():
    async def scenario():
        cards = [
            MessageCard(
                role="assistant" if index % 2 else "user",
                agent="coordinator" if index % 2 else "you",
                content=f"row number {index}",
                created_at=1_700_000_000.0 + index,
            )
            for index in range(80)
        ]
        client = FakeClient(messages={"s1": cards, "s2": []})
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            ok = await _settle(
                pilot,
                lambda: app.query_one("#chat-scroll").max_scroll_y > 0
                and app.query_one("#chat-scroll").scroll_offset.y > 0,
            )
            assert ok
            scroller = app.query_one("#chat-scroll")
            assert scroller.scroll_offset.y == scroller.max_scroll_y

    asyncio.run(scenario())


def test_chat_long_wrapped_rows_do_not_jump_after_g_then_k():
    from angelus.tui.widgets.chat import ChatPane

    async def scenario():
        cards = [
            MessageCard(
                role="assistant" if index % 2 else "user",
                agent="coordinator" if index % 2 else "you",
                content=("word " * 55) + f" row number {index}",
                created_at=1_700_000_000.0 + index,
            )
            for index in range(80)
        ]
        client = FakeClient(messages={"s1": cards, "s2": []})
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            await _settle(pilot)
            assert await _settle_chat_scroll(
                pilot,
                app,
                lambda: app.query_one("#chat-scroll").max_scroll_y > 0
                and app.query_one("#chat-scroll").scroll_offset.y
                == app.query_one("#chat-scroll").max_scroll_y,
            )
            app.focus_panel("timeline")
            await pilot.pause()
            scroller = app.query_one("#chat-scroll")
            chat = app.query_one(ChatPane)
            bottom = scroller.scroll_offset.y
            assert bottom == scroller.max_scroll_y

            await pilot.press("G")
            await pilot.pause()
            assert app.store.state.layout.follow is True
            assert chat.cursor == 79
            assert scroller.scroll_offset.y == scroller.max_scroll_y

            await pilot.press("k")
            await pilot.pause()
            assert app.store.state.layout.follow is False
            assert chat.cursor == 78
            # The cursor is still inside the bottom viewport; scrolling one row
            # up must not jump back to the old mid-list offset (was ~234).
            assert scroller.scroll_offset.y == bottom

            await pilot.press("j")
            await pilot.pause()
            assert chat.cursor == 79
            assert scroller.scroll_offset.y == bottom

            await pilot.press("ctrl+b")
            await pilot.pause()
            assert chat.cursor < 79
            assert scroller.scroll_offset.y < bottom

            await pilot.press("G")
            await pilot.pause()
            assert app.store.state.layout.follow is True
            assert chat.cursor == 79
            assert scroller.scroll_offset.y == scroller.max_scroll_y

            await pilot.press("ctrl+u")
            await pilot.pause()
            assert app.store.state.layout.follow is False
            assert chat.cursor < 79
            assert scroller.scroll_offset.y < bottom

    asyncio.run(scenario())


def test_chat_wheel_scroll_disables_follow_and_stays_put():
    async def scenario():
        cards = [
            MessageCard(
                role="assistant" if index % 2 else "user",
                agent="coordinator" if index % 2 else "you",
                content=("word " * 55) + f" row number {index}",
                created_at=1_700_000_000.0 + index,
            )
            for index in range(80)
        ]
        client = FakeClient(messages={"s1": cards, "s2": []})
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            await _settle(pilot)
            assert await _settle_chat_scroll(
                pilot,
                app,
                lambda: app.query_one("#chat-scroll").max_scroll_y > 0
                and app.query_one("#chat-scroll").scroll_offset.y
                == app.query_one("#chat-scroll").max_scroll_y,
            )
            app.focus_panel("timeline")
            await pilot.pause()
            scroller = app.query_one("#chat-scroll")
            bottom = scroller.scroll_offset.y
            scroller._scroll_up_for_pointer(animate=False)
            await pilot.pause()
            scrolled = scroller.scroll_offset.y
            assert scrolled < bottom
            assert app.store.state.layout.follow is False
            # A later store refresh must not snap the user back to bottom.
            app.store.set_agent_filter(None)
            await pilot.pause()
            assert scroller.scroll_offset.y == scrolled
            assert app.store.state.layout.follow is False

    asyncio.run(scenario())


def test_chat_g_restores_follow_from_a_scrolled_away_view():
    from angelus.tui.widgets.chat import ChatPane

    async def scenario():
        cards = [
            MessageCard(
                role="assistant" if index % 2 else "user",
                agent="coordinator" if index % 2 else "you",
                content=("word " * 55) + f" row number {index}",
                created_at=1_700_000_000.0 + index,
            )
            for index in range(80)
        ]
        client = FakeClient(messages={"s1": cards, "s2": []})
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            await _settle(pilot)
            assert await _settle_chat_scroll(
                pilot,
                app,
                lambda: app.query_one("#chat-scroll").max_scroll_y > 0
                and app.query_one("#chat-scroll").scroll_offset.y
                == app.query_one("#chat-scroll").max_scroll_y,
            )
            app.focus_panel("timeline")
            await pilot.pause()
            scroller = app.query_one("#chat-scroll")
            chat = app.query_one(ChatPane)
            bottom = scroller.max_scroll_y

            await pilot.press("ctrl+b")
            await pilot.pause()
            assert app.store.state.layout.follow is False
            assert scroller.scroll_offset.y < bottom

            await pilot.press("G")
            await pilot.pause()
            assert app.store.state.layout.follow is True
            assert chat.cursor == 79
            assert scroller.scroll_offset.y == scroller.max_scroll_y

            await pilot.press("k")
            await pilot.pause()
            assert app.store.state.layout.follow is False
            assert chat.cursor == 78
            assert scroller.scroll_offset.y == scroller.max_scroll_y

    asyncio.run(scenario())


def test_chat_resize_and_rail_toggle_keep_follow_consistent():
    async def scenario():
        cards = [
            MessageCard(
                role="assistant" if index % 2 else "user",
                agent="coordinator" if index % 2 else "you",
                content=("word " * 55) + f" row number {index}",
                created_at=1_700_000_000.0 + index,
            )
            for index in range(80)
        ]
        client = FakeClient(messages={"s1": cards, "s2": []})
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            await _settle(pilot)
            assert await _settle_chat_scroll(
                pilot,
                app,
                lambda: app.query_one("#chat-scroll").max_scroll_y > 0
                and app.query_one("#chat-scroll").scroll_offset.y
                == app.query_one("#chat-scroll").max_scroll_y,
            )
            app.store.set_rail_visible(False)
            assert await _settle_chat_scroll(
                pilot,
                app,
                lambda: app.query_one("#chat-scroll").scroll_offset.y
                == app.query_one("#chat-scroll").max_scroll_y,
            )
            scroller = app.query_one("#chat-scroll")
            assert scroller.scroll_offset.y == scroller.max_scroll_y
            assert app.store.state.layout.follow is True

    asyncio.run(scenario())


def test_ctrl_w_moves_to_spatial_neighbors():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("rail")
            await pilot.pause()
            await pilot.press("ctrl+w", "l")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"
            assert app.focused is app.query_one("#chat-pane")

            await pilot.press("ctrl+w", "l")
            await pilot.pause()
            assert app.store.state.layout.focus == "inspector"

            await pilot.press("ctrl+w", "h")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"

            await pilot.press("ctrl+w", "h")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"

            # Boundaries are no-ops instead of wrapping or skipping a column.
            await pilot.press("ctrl+w", "h")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"
            app.focus_panel("inspector")
            await pilot.pause()
            await pilot.press("ctrl+w", "l")
            await pilot.pause()
            assert app.store.state.layout.focus == "inspector"

            # Composer remembers which main pane it was entered from.
            await pilot.press("ctrl+w", "j")
            await pilot.pause()
            assert app.store.state.layout.focus == "composer"
            await pilot.press("ctrl+w", "k")
            await pilot.pause()
            assert app.store.state.layout.focus == "inspector"

            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("ctrl+w", "j")
            await pilot.pause()
            await pilot.press("ctrl+w", "k")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_ctrl_w_respects_zoom_and_responsive_hidden_panes():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=(120, 30)) as pilot:
            await _settle(pilot)
            app.store.set_zoom(True)
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"
            for target in ("h", "l"):
                await pilot.press("ctrl+w", target)
                await pilot.pause()
                assert app.store.state.layout.focus == "timeline"
            await pilot.press("ctrl+w", "j")
            await pilot.pause()
            assert app.store.state.layout.focus == "composer"
            await pilot.press("ctrl+w", "k")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"

        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=(90, 30)) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("ctrl+w", "l")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"
            await pilot.press("ctrl+w", "h")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"
            await pilot.press("ctrl+w", "l")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"

        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=(60, 30)) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            for target in ("h", "l"):
                await pilot.press("ctrl+w", target)
                await pilot.pause()
                assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_ctrl_w_cycle_and_zoom_remain_unchanged():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("ctrl+w", "w")
            await pilot.pause()
            assert app.store.state.layout.focus == "inspector"
            await pilot.press("ctrl+w", "o")
            await pilot.pause()
            assert app.store.state.layout.zoom is True
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_quit_while_running_requires_confirmation():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            app.focus_panel("timeline")
            await pilot.pause()
            screen_before = app.screen
            app.execute_command(":q")
            await _settle(pilot, lambda: "quit again" in app.store.state.toast.text)
            assert "quit again" in app.store.state.toast.text
            assert app.screen is screen_before
            assert app.return_code is None  # still running

    asyncio.run(scenario())


def test_approval_event_auto_opens_overlay_and_resolves():
    from angelus.tui.widgets.approval import ApprovalOverlay

    class ApprovalClient(FakeClient):
        async def stream_combined(
            self,
            session_id: str,
            *,
            graph_cursor: int = 0,
            event_cursor: int = 0,
            ephemeral_cursor: int | None = None,
        ):
            self.calls.append(("stream_combined", session_id, event_cursor, ephemeral_cursor))
            yield StreamFrame(
                channel="lifecycle",
                cursor=1,
                event={
                    "type": "mcp_approval_requested",
                    "agent": "coordinator",
                    "data": {
                        "approval_id": "a1",
                        "server": "fs-server",
                        "agent": "researcher",
                        "capability": "sampling",
                        "details": {"max_tokens": 128},
                    },
                },
            )
            await asyncio.sleep(self.stream_delay)
            yield StreamFrame(channel="control", cursor=None, event={"closed": True})

        async def resolve_mcp_approval(
            self,
            session_id: str,
            approval_id: str,
            *,
            decision: str,
            remember: bool = False,
            content: dict | None = None,
        ) -> dict:
            self.calls.append(
                ("resolve_mcp_approval", session_id, approval_id, decision, remember, content)
            )
            return {"ok": True}

    async def scenario():
        client = ApprovalClient(stream_delay=0.1)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            opened = await _settle(
                pilot,
                lambda: isinstance(app.screen, ApprovalOverlay),
                attempts=100,
            )
            assert opened
            assert "1/1" in _text(app, "#approval-title")
            assert "Max tokens: 128" in _text(app, "#approval-body")
            assert app.store.state.approvals[0]["id"] == "a1"

            await pilot.press("y")
            assert await _settle(
                pilot,
                lambda: bool(_calls(client, "resolve_mcp_approval")),
                attempts=100,
            )
            assert _calls(client, "resolve_mcp_approval")[0] == (
                "resolve_mcp_approval",
                "s1",
                "a1",
                "allow",
                False,
                None,
            )
            assert await _settle(pilot, lambda: not isinstance(app.screen, ApprovalOverlay))
            assert app.store.state.approvals == []
            assert "MCP approved: a1" in app.store.state.toast.text
            assert "a1" in app.query_one("#chat-rows").render().plain or "fs-server" in app.query_one(
                "#chat-rows"
            ).render().plain

    asyncio.run(scenario())


def test_global_keys_focus_cycle_and_approvals_toast():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("tab")
            await pilot.pause()
            assert app.store.state.layout.focus == "inspector"
            assert "[ / ] Tab" in _text(app, "#key-hints")
            await pilot.press("shift+tab")
            await pilot.pause()
            assert app.store.state.layout.focus == "timeline"
            await pilot.press("shift+tab")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"
            assert "j/k Move" in _text(app, "#key-hints")
            # `:approvals` is only executable when an approval is pending.
            app.execute_command(":approvals")
            await _settle(pilot, lambda: "needs a pending approval" in app.store.state.toast.text)
            assert app.store.state.toast.text == "needs a pending approval"
            # ': commands' is always the tail of the key hints.
            assert _text(app, "#key-hints").rstrip().endswith(": Commands")

    asyncio.run(scenario())


def test_app_execute_command_help_and_version():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.execute_command(":tab usage")
            assert app.store.state.layout.inspector_tab == "usage"
            app.execute_command(":bogus")
            assert "unknown command: bogus" in app.store.state.toast.text
            app.execute_command(":version")
            assert await _settle(pilot, lambda: "0.9.9-test" in app.store.state.toast.text)
            app.execute_command(":help")
            assert await _settle(pilot, lambda: isinstance(app.screen, HelpScreen))
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not isinstance(app.screen, HelpScreen))
            app.execute_command(":zoom")
            assert app.store.state.layout.zoom is True
            app.execute_command(":rail")
            assert app.store.state.layout.rail_visible is False
            app.execute_command(":filter needle")
            assert app.store.state.text_filter == "needle"
            app.execute_command(":clear")
            assert app.store.state.timeline == []

    asyncio.run(scenario())


def test_command_line_keyboard_completion_and_ime():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            assert line.selected_completion == 0
            # Arrow keys navigate the anchored completion list while keeping
            # focus on the command input.
            await pilot.press("down")
            await pilot.pause()
            assert line.selected_completion == 1
            assert app.focused is line.input
            await pilot.press("up")
            await pilot.pause()
            assert line.selected_completion == 0
            # j/k are ordinary text, not palette navigation.
            await pilot.press("j")
            await pilot.pause()
            assert app.focused is line.input
            await pilot.press("control+a")
            await pilot.press("backspace")
            # Chinese and other IME text is accepted verbatim in the command
            # input.
            await pilot.press(*"过滤")
            await pilot.pause()
            assert line.input.value == "过滤"
            await pilot.press("k")
            await pilot.pause()
            assert line.input.value == "过滤k"
            await pilot.press("escape")
            assert await _settle(pilot, lambda: not line.active)
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_command_bus_send_switch_and_filters():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.execute_command(":send hello world")
            assert await _settle(pilot, lambda: bool(_calls(client, "send_message")))
            assert _calls(client, "send_message")[0] == ("send_message", "s1", "hello world")
            client.running = False
            app.execute_command(":switch Graph")
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s2")
            assert "Graph script" in _text(app, "#top-bar")
            app.execute_command(":agent coordinator")
            assert app.store.state.agent_filter == "coordinator"
            app.execute_command(":all-agents")
            assert app.store.state.agent_filter is None
            app.execute_command(":steer nope")
            assert app.store.state.toast.text == "needs a running run"
            app.execute_command(":stop")
            assert app.store.state.toast.text == "needs a running run"
            app.execute_command(":switch missing")
            assert "session not found: missing" in app.store.state.toast.text

    asyncio.run(scenario())


def test_empty_sessions_state_and_create_from_empty():
    async def scenario():
        client = FakeClient()
        client.sessions = []
        client.messages = {}
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: "No sessions" in _text(app, "#rail-rows"))
            assert _text(app, "#rail-rows") == "No sessions — run :new to create one"
            assert "No messages yet — give an agent a task below." in _text(app, "#chat-rows")
            assert "No events yet — give an agent a task below." in _text(app, "#timeline-rows")
            assert "No session selected." in _text(app, "#inspector-body")
            top = _text(app, "#top-bar")
            assert "unassigned" in top
            assert "no session" in top
            assert "idle" in top
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            await pilot.press(*"new")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: isinstance(app.screen, NewSessionScreen))
            await pilot.press(*"fresh")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: bool(_calls(client, "create_session")))
            assert await _settle(
                pilot, lambda: app.store.state.active_session_id == "s3" and "fresh" in _text(app, "#top-bar")
            )
            assert "fresh" in _text(app, "#rail-rows")
            assert _text(app, "#rail-rows") != "No sessions — run :new to create one"

    asyncio.run(scenario())


def test_toast_auto_clears(monkeypatch):
    monkeypatch.setattr("angelus.tui.widgets.bottom_bar.TOAST_SECONDS", 0.05)

    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.store.toast("hello toast", "info")
            assert await _settle(pilot, lambda: "hello toast" in _text(app, "#toast"))
            assert await _settle(pilot, lambda: app.store.state.toast.text == "", attempts=100)
            assert _text(app, "#toast") == ""

    asyncio.run(scenario())


def test_status_poll_picks_up_external_run_and_restarts_stream():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client, status_interval=0.05, refresh_interval=0.05)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            assert await _settle(pilot, lambda: len(_calls(client, "stream_combined")) >= 1)
            assert app.store.state.is_running is False
            client.running = True
            ok = await _settle(
                pilot,
                lambda: app.store.state.is_running
                and len(_calls(client, "stream_combined")) >= 2,
                attempts=120,
            )
            assert ok
            assert "● running" in _text(app, "#top-bar")
            # The restarted stream resumes from the stored event cursor.
            assert _calls(client, "stream_combined")[1][2] >= 1

    asyncio.run(scenario())


def test_f10_opens_bottom_command_line_even_from_composer():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("composer")
            await pilot.pause()
            await pilot.press("f10")
            line = app.query_one(CommandLine)
            assert await _settle(pilot, lambda: line.active)
            assert line.prompt == ":"
            assert app.focused is line.input
            assert app.screen is app._workbench()

    asyncio.run(scenario())


def test_ctrl_c_gracefully_stops_running_attempt():
    async def scenario():
        client = FakeClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press("ctrl+c")
            assert await _settle(pilot, lambda: bool(_calls(client, "stop_run")))
            assert _calls(client, "stop_run")[0] == ("stop_run", "s1", False)
            assert app.return_code is None

    asyncio.run(scenario())



def test_command_line_reserves_row_and_search_esc_restores_origin_focus():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot, lambda: "working on it" in _text(app, "#chat-rows"))
            line = app.query_one(CommandLine)
            assert line.display is True
            assert not line.active
            assert line.input.display is False
            # The bar stays mounted and keeps its row in Normal and Insert.
            normal_region = line.region
            assert normal_region.height >= 1
            app.focus_panel("composer")
            await pilot.pause()
            await pilot.press("i")
            await pilot.pause()
            assert app.mode.mode == "insert"
            assert line.display is True
            assert line.region.height == normal_region.height
            await pilot.press("escape")
            await pilot.pause()
            # Search from the rail previews in the center but Esc returns
            # focus to the rail and restores the pre-search filter.
            app.focus_panel("rail")
            await pilot.pause()
            app.store.set_text_filter("old")
            await pilot.pause()
            await pilot.press("/")
            await pilot.pause()
            assert line.active and line.prompt == "/"
            assert app.store.state.layout.focus == "timeline"
            await pilot.press(*"hello")
            await pilot.pause()
            assert app.store.state.text_filter == "hello"
            await pilot.press("escape")
            await pilot.pause()
            assert not line.active
            assert app.store.state.text_filter == "old"
            assert app.store.state.layout.focus == "rail"
            # '?' uses the same bottom line, and Enter commits the filter.
            await pilot.press("?")
            await pilot.pause()
            assert line.active and line.prompt == "?"
            await pilot.press(*"working")
            await pilot.press("enter")
            await pilot.pause()
            assert not line.active
            assert app.store.state.text_filter == "working"
            assert app.store.state.layout.focus == "timeline"

    asyncio.run(scenario())


def test_command_line_unknown_and_invalid_commands_stay_editable():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            await pilot.pause()
            line = app.query_one(CommandLine)
            await pilot.press(*"bogus")
            await pilot.press("enter")
            await pilot.pause()
            assert line.active
            assert "unknown command: bogus" in app.store.state.toast.text
            assert line.input.value == "bogus"
            await pilot.press("escape")
            await pilot.pause()
            assert not line.active

    asyncio.run(scenario())


def test_startup_hint_renders_immediately_and_clears_when_bootstrap_finishes():
    from angelus.tui.widgets.chat import STARTING_CHAT_TEXT

    class GatedClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.gate = asyncio.Event()

        async def list_sessions(self):
            await self.gate.wait()
            return await super().list_sessions()

    async def scenario():
        client = GatedClient()
        app = AngelusTui(
            client,
            startup_hint="starting host…",
            startup_timeout=5.0,
        )
        async with app.run_test(size=SIZE) as pilot:
            # The workbench must be interactive while list_sessions is still
            # blocked in the embedded host.
            assert await _settle(
                pilot,
                lambda: "● starting host…" in _text(app, "#top-bar")
                and STARTING_CHAT_TEXT in _text(app, "#chat-rows"),
            )
            assert app.store.state.connection == "starting"
            assert app.store.state.active_session_id is None
            app.focus_panel("rail")
            await pilot.pause()
            assert app.store.state.layout.focus == "rail"
            assert "● starting host…" in _text(app, "#key-hints")
            client.gate.set()
            assert await _settle(
                pilot,
                lambda: app.store.state.active_session_id == "s1"
                and app.store.state.startup_hint == ""
                and "Trace refactor" in _text(app, "#top-bar"),
            )
            assert app.store.state.connection == "live"
            assert "starting host…" not in _text(app, "#top-bar")

    asyncio.run(scenario())


def test_startup_retries_until_deadline_and_manual_retry_recovers():
    class FlakyClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.fail = True

        async def list_sessions(self):
            self.calls.append(("list_sessions",))
            if self.fail:
                raise OSError("connection refused")
            return list(self.sessions)

    async def scenario():
        client = FlakyClient()
        app = AngelusTui(
            client,
            startup_hint="starting host…",
            startup_timeout=0.05,
        )
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(
                pilot,
                lambda: app.last_startup_error is not None,
                attempts=80,
            )
            assert app.store.state.connection == "offline"
            assert "host startup timed out after 0.05s" in app.last_startup_error
            assert ":retry / :q" in app.store.state.toast.text
            assert app.store.state.startup_hint == ""
            # Host comes up; `:retry` runs bootstrap again without blocking.
            client.fail = False
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            await pilot.pause()
            await pilot.press(*"retry")
            await pilot.press("enter")
            assert await _settle(
                pilot,
                lambda: app.store.state.active_session_id == "s1"
                and app.store.state.connection == "live",
            )
            assert app.last_startup_error is None
            assert "retrying host connection" in app.store.state.toast.text

    asyncio.run(scenario())


def test_startup_fatal_host_error_fails_fast_and_does_not_retry():
    class CountingClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.list_calls = 0

        async def list_sessions(self):
            self.list_calls += 1
            raise OSError("connection refused")

    async def scenario():
        client = CountingClient()
        app = AngelusTui(
            client,
            startup_hint="starting host…",
            startup_timeout=5.0,
            host_error=lambda: "address already in use",
        )
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(
                pilot,
                lambda: app.last_startup_error is not None,
            )
            assert app.last_startup_error == "host failed to start: address already in use"
            assert app.store.state.connection == "offline"
            assert "starting host…" not in _text(app, "#top-bar")
            assert client.list_calls == 0

    asyncio.run(scenario())


def test_status_command_refreshes_without_blocking_the_ui():
    from angelus.tui.contract import RunStatus

    class StatusClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.became_running = False

        async def get_run_status(self, session_id: str) -> RunStatus:
            if not self.became_running:
                return RunStatus(session_id=session_id, status="idle", active=False)
            return RunStatus(
                session_id=session_id,
                status="running",
                active=True,
                started_at=time.time(),
            )

    async def scenario():
        client = StatusClient()
        app = AngelusTui(client, status_interval=60.0)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            assert not app.store.state.is_running
            client.became_running = True
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            await pilot.pause()
            await pilot.press(*"status")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: app.store.state.is_running)
            assert "running" in _text(app, "#top-bar")

    asyncio.run(scenario())


def test_ui_event_handlers_spawn_network_work_and_do_not_block():
    class SlowClient(FakeClient):
        def __init__(self, *, running: bool = False) -> None:
            super().__init__(running=running)
            self.steer_gate = asyncio.Event()
            self.stop_gate = asyncio.Event()

        async def control_run(self, session_id, **kwargs):
            await self.steer_gate.wait()
            return await super().control_run(session_id, **kwargs)

        async def stop_run(self, session_id, **kwargs):
            await self.stop_gate.wait()
            return await super().stop_run(session_id, **kwargs)

    async def scenario():
        client = SlowClient(running=True)
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.is_running)
            composer = app.query_one("#composer-input", TextArea)
            app.focus_panel("composer")
            await pilot.pause()
            await pilot.press("i")
            composer.text = "queued message"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            # The UI stays reactive while the request is in flight.
            assert composer.text == ""
            assert app.mode.mode == "insert"
            assert app.store.state.layout.focus == "composer"
            client.steer_gate.set()
            assert await _settle(pilot, lambda: bool(_calls(client, "control_run")))
            await pilot.press("escape")
            await pilot.pause()
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.return_code is None
            client.stop_gate.set()
            assert await _settle(pilot, lambda: bool(_calls(client, "stop_run")))

    asyncio.run(scenario())


def test_session_switch_drops_stale_hydration_response():
    from angelus.tui.contract import MessageCard

    class SlowHydrateClient(FakeClient):
        def __init__(self) -> None:
            super().__init__()
            self.s1_release = asyncio.Event()
            self.s2_release = asyncio.Event()

        async def get_messages(self, session_id: str, **kwargs):
            if session_id == "s1":
                await self.s1_release.wait()
            else:
                await self.s2_release.wait()
            return [
                MessageCard(
                    role="user",
                    agent="you",
                    content=f"stale? {session_id}",
                    created_at=1.0,
                )
            ]

    async def scenario():
        client = SlowHydrateClient()
        app = AngelusTui(client, status_interval=60.0)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            # Switch to s2 while s1's hydration is still blocked.
            task = app.spawn(app.switch_session("s2"))
            assert task is not None
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s2")
            client.s1_release.set()
            await pilot.pause()
            assert "stale? s1" not in _text(app, "#chat-rows")
            client.s2_release.set()
            assert await _settle(
                pilot,
                lambda: "stale? s2" in _text(app, "#chat-rows"),
            )

    asyncio.run(scenario())


def test_command_line_history_is_browsable_after_closing():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            await _settle(pilot)
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            await pilot.pause()
            line = app.query_one(CommandLine)
            await pilot.press(*"version")
            await pilot.press("enter")
            assert await _settle(pilot, lambda: "0.9.9-test" in app.store.state.toast.text)
            await pilot.press(":")
            await pilot.pause()
            # Choose a draft that matches no completion, then walk history.
            await pilot.press(*"zzz")
            await pilot.pause()
            await pilot.press("up")
            await pilot.pause()
            assert line.input.value == "version"
            await pilot.press("escape")
            await pilot.pause()
            assert not line.active

    asyncio.run(scenario())

def test_chat_assistant_markdown_renders_styled_text():
    from angelus.tui.contract import TimelineEvent
    from angelus.tui.state.events import KIND_MESSAGE
    from angelus.tui.widgets.chat import chat_block
    from angelus.tui.widgets.markdown import render_markdown_text

    source = """# Heading

**bold** and *italic* with `code` and [docs](https://example.com).

- one
  - nested
- two

1. first
2. second

> quoted

```python
print("hi")
```

| Name | Value |
| --- | --- |
| alpha | 1 |
"""
    rendered = render_markdown_text(source)
    assert "Heading" in rendered.plain
    assert "**" not in rendered.plain
    assert "• one" in rendered.plain
    assert "  • nested" in rendered.plain
    assert "1. first" in rendered.plain
    assert "│ quoted" in rendered.plain
    assert "print(\"hi\")" in rendered.plain
    assert "docs (https://example.com)" in rendered.plain
    assert "alpha │ 1" in rendered.plain
    styles = [span.style for span in rendered.spans if span.style]
    assert any("bold bright_cyan" in style for style in styles)
    assert any("italic" in style for style in styles)
    assert any("bold bright_cyan" in style for style in styles)
    assert any("underline blue" in style for style in styles)

    assistant = TimelineEvent(
        kind=KIND_MESSAGE,
        source="stream",
        type="assistant_stream",
        agent="coordinator",
        message="**streaming** result",
    )
    block = chat_block(assistant)
    assert "@coordinator" in block.plain and "streaming…" in block.plain
    assert "**" not in block.plain
    assert "streaming result" in block.plain

    user = TimelineEvent(kind=KIND_MESSAGE, source="local", type="user", agent="you", message="**literal**")
    assert "**literal**" in chat_block(user).plain


def test_chat_render_blocks_for_messages_tools_and_notices():
    from angelus.tui.contract import TimelineEvent
    from angelus.tui.state.events import (
        KIND_APPROVAL,
        KIND_CONTEXT,
        KIND_ERROR,
        KIND_MESSAGE,
        KIND_STATUS,
        KIND_TOOL,
    )
    from angelus.tui.widgets.chat import chat_block, render_chat_rows

    user = TimelineEvent(kind=KIND_MESSAGE, source="message", type="user", agent="you", message="hi", timestamp=1_700_000_000.0)
    tool = TimelineEvent(
        kind=KIND_TOOL,
        source="message",
        type="tool_call",
        agent="coordinator",
        data={"tool": {"name": "read_file", "arguments": {"path": "a.py"}, "result": "ok"}},
    )
    assistant = TimelineEvent(
        kind=KIND_MESSAGE,
        source="message",
        type="assistant",
        agent="code",
        message="done",
        data={"reasoning": "thought about it"},
        timestamp=1_700_000_060.0,
    )
    summary = TimelineEvent(kind=KIND_CONTEXT, source="message", type="summary", message="abstract")
    error = TimelineEvent(kind=KIND_ERROR, source="lifecycle", type="error", message="boom")
    status = TimelineEvent(kind=KIND_STATUS, source="lifecycle", type="execution_started", message="run started")
    approval = TimelineEvent(kind=KIND_APPROVAL, source="lifecycle", type="mcp_approval_requested", message="fs · write")

    user_text = chat_block(user).plain
    assert "you" in user_text and "hi" in user_text
    assistant_text = chat_block(assistant).plain
    assert "@code" in assistant_text and "done" in assistant_text and "thought about it" in assistant_text
    tool_text = chat_block(tool).plain
    assert "⚒" in tool_text and "read_file" in tool_text and "path=a.py" in tool_text and "→ ok" in tool_text
    local = TimelineEvent(kind=KIND_MESSAGE, source="local", type="user", agent="you", message="sent")
    assert "sending" not in chat_block(local).plain
    pending = TimelineEvent(kind=KIND_MESSAGE, source="local", type="user_pending", agent="you", message="sent")
    assert "sending…" in chat_block(pending).plain
    assert "summary" in chat_block(summary).plain
    assert "boom" in chat_block(error).plain
    assert "run started" in chat_block(status).plain
    assert "fs · write" in chat_block(approval).plain
    rendered = render_chat_rows([user, assistant]).plain
    assert "\n\n" in rendered


def test_ctrl_space_is_preserved_for_host_ime():
    async def scenario():
        client = FakeClient()
        app = AngelusTui(client)
        async with app.run_test(size=SIZE) as pilot:
            assert await _settle(pilot, lambda: app.store.state.active_session_id == "s1")
            app.focus_panel("composer")
            await pilot.pause()
            await pilot.press("i")
            await pilot.press(*"hi", "ctrl+space", *"中文")
            await pilot.pause()
            composer = app.query_one("#composer-input", TextArea)
            assert composer.text == "hi中文"
            assert app.mode.mode == "insert"
            await pilot.press("escape")
            app.focus_panel("timeline")
            await pilot.pause()
            await pilot.press(":")
            await pilot.pause()
            line = app.query_one(CommandLine)
            await pilot.press(*"过滤", "ctrl+space")
            await pilot.pause()
            assert line.input.value == "过滤"
            assert app.mode.mode == "command"

    asyncio.run(scenario())


def test_windows_terminal_disables_kitty_keyboard_protocol_for_ime(monkeypatch):
    import os

    from textual import constants

    from angelus.tui import _host_ime_requires_legacy_keys
    from angelus.tui.app import _configure_terminal_keyboard_protocol

    monkeypatch.setenv("WT_SESSION", "test-session")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    monkeypatch.delenv("TERM_PROGRAM", raising=False)
    assert _host_ime_requires_legacy_keys()

    monkeypatch.setenv("TEXTUAL_DISABLE_KITTY_KEY", "1")
    monkeypatch.setattr(constants, "DISABLE_KITTY_KEY", False)
    _configure_terminal_keyboard_protocol()
    assert os.environ["TEXTUAL_DISABLE_KITTY_KEY"] == "1"
    assert constants.DISABLE_KITTY_KEY is True

    # An explicit opt-out is respected.
    monkeypatch.setenv("TEXTUAL_DISABLE_KITTY_KEY", "0")
    monkeypatch.setattr(constants, "DISABLE_KITTY_KEY", False)
    _configure_terminal_keyboard_protocol()
    assert constants.DISABLE_KITTY_KEY is False

    # Native terminals keep Textual's enhanced keyboard protocol.
    monkeypatch.delenv("WT_SESSION")
    monkeypatch.delenv("WSL_DISTRO_NAME")
    monkeypatch.delenv("TERM_PROGRAM", raising=False)
    assert not _host_ime_requires_legacy_keys()
