"""Tests for the TUI seam: contract models, event normalization and store."""

from __future__ import annotations

import unittest

from angelus.tui.contract import (
    MessageCard,
    RunStatus,
    SessionBrief,
    StreamFrame,
)
from angelus.tui.state.events import (
    KIND_APPROVAL,
    KIND_CONTEXT,
    KIND_ERROR,
    KIND_MESSAGE,
    KIND_PLAN,
    KIND_STATUS,
    KIND_STEER,
    KIND_TOOL,
    message_to_events,
    normalize_frame,
)
from angelus.tui.state.store import AppStore


def _lifecycle(seq: int, etype: str, **data: object) -> StreamFrame:
    return StreamFrame(
        channel="lifecycle",
        cursor=seq,
        event={"seq": seq, "event": "lifecycle", "type": etype, "data": data},
    )


class ContractModelTests(unittest.TestCase):
    def test_session_brief_from_api(self) -> None:
        brief = SessionBrief.from_api(
            {
                "id": "s1",
                "name": "Demo",
                "project_path": "/tmp/demo",
                "project_id": "p1",
                "status": "running",
                "created_at": 10,
                "last_activity_at": 12.5,
            }
        )
        self.assertEqual(brief.id, "s1")
        self.assertEqual(brief.status, "running")
        self.assertTrue(brief.is_active_run)
        self.assertEqual(brief.created_at, 10.0)

    def test_run_status_from_api_defaults_active_by_state(self) -> None:
        running = RunStatus.from_api("s1", {"status": "queued"})
        self.assertTrue(running.is_active)
        failed = RunStatus.from_api("s1", {"status": "failed", "active": False, "error": "boom"})
        self.assertFalse(failed.is_active)
        self.assertEqual(failed.error, "boom")

    def test_message_card_from_api_keeps_tools_and_usage(self) -> None:
        card = MessageCard.from_api(
            {
                "role": "assistant",
                "content": "done",
                "tools": [{"name": "read", "result": "ok"}],
                "usage": {"input": 3, "output": 4},
                "created_at": 99,
                "timeline": 7,
            },
            default_agent="coordinator",
        )
        self.assertEqual(card.agent, "coordinator")
        self.assertEqual(card.tools[0]["name"], "read")
        self.assertEqual(card.usage["input"], 3)
        self.assertEqual(card.timeline, 7)


class EventNormalizationTests(unittest.TestCase):
    def test_tool_plan_approval_steer_and_error_kinds(self) -> None:
        cases = {
            "agent:tool_started": KIND_TOOL,
            "plan:upsert": KIND_PLAN,
            "mcp_approval_requested": KIND_APPROVAL,
            "agent:control": KIND_STEER,
            "agent:failed": KIND_ERROR,
        }
        for index, (etype, expected) in enumerate(cases.items(), start=1):
            result = normalize_frame(_lifecycle(index, etype, name="read"))
            self.assertIsNotNone(result.event)
            self.assertEqual(result.event.kind, expected, etype)
            self.assertFalse(result.event.hidden, etype)

    def test_execution_plumbing_is_hidden_but_terminal_events_show(self) -> None:
        hidden = normalize_frame(_lifecycle(1, "execution_state_changed", state="preparing"))
        self.assertTrue(hidden.event.hidden)
        started = normalize_frame(_lifecycle(2, "execution_started"))
        self.assertEqual(started.event.kind, KIND_STATUS)
        self.assertEqual(started.event.message, "run started")
        failed = normalize_frame(
            StreamFrame(
                channel="lifecycle",
                cursor=3,
                event={"seq": 3, "event": "error", "type": "execution_failed", "data": {"error": "boom"}},
            )
        )
        self.assertEqual(failed.event.kind, KIND_ERROR)
        self.assertEqual(failed.event.message, "boom")

    def test_ephemeral_delta_only_updates_cursor(self) -> None:
        frame = StreamFrame(
            channel="lifecycle",
            event={"ephemeral": True, "type": "agent:stream_delta", "ephemeral_sequence": 9, "data": {"delta": "x"}},
        )
        result = normalize_frame(frame)
        self.assertIsNone(result.event)
        self.assertEqual(result.ephemeral_cursor, 9)
        self.assertIsNotNone(result.delta)
        self.assertEqual(result.delta.delta, "x")
        self.assertEqual(result.delta.channel, "content")

    def test_graph_channel_only_updates_cursor(self) -> None:
        frame = StreamFrame(
            channel="graph",
            event={"kind": "angelus.run-graph-event", "sequence": 4, "type": "node.activity"},
        )
        result = normalize_frame(frame)
        self.assertIsNone(result.event)
        self.assertEqual(result.cursor, 4)

    def test_control_frame_reports_closed_and_cursors(self) -> None:
        frame = StreamFrame(
            channel="control",
            event={"closed": True, "event_cursor": 12, "ephemeral_cursor": 5},
        )
        result = normalize_frame(frame)
        self.assertTrue(result.closed)
        self.assertEqual(result.cursor, 12)
        self.assertEqual(result.ephemeral_cursor, 5)

    def test_message_to_events_expands_tool_calls(self) -> None:
        card = MessageCard(
            role="assistant",
            agent="code",
            content="edited",
            tools=({"name": "edit", "arguments": {}}, {"name": "read", "result": "x"}),
            created_at=1.0,
        )
        rows = message_to_events(card)
        self.assertEqual([row.kind for row in rows], [KIND_MESSAGE, KIND_TOOL, KIND_TOOL])
        self.assertEqual(rows[0].agent, "code")
        self.assertEqual(rows[1].message, "edit")
        self.assertEqual(rows[2].message, "read")

    def test_message_to_events_user_and_summary(self) -> None:
        user_rows = message_to_events(MessageCard(role="user", content="hi"))
        self.assertEqual(user_rows[0].kind, KIND_MESSAGE)
        self.assertEqual(user_rows[0].agent, "you")
        summary_rows = message_to_events(MessageCard(role="system", content="abstract", agent="coordinator"))
        self.assertEqual(summary_rows[0].kind, KIND_CONTEXT)


class AppStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = AppStore(max_buffers=2)
        self.store.set_sessions(
            [
                SessionBrief(id="a", name="Alpha", status="idle"),
                SessionBrief(id="b", name="Beta", status="idle"),
                SessionBrief(id="c", name="Gamma", status="idle"),
            ]
        )

    def test_switch_session_restores_buffer_and_cursors(self) -> None:
        self.store.set_active_session("a")
        self.store.apply_frame("a", _lifecycle(1, "agent:tool_started", name="read"))
        self.store.apply_frame("a", StreamFrame(channel="control", event={"closed": True, "event_cursor": 7}))
        self.assertEqual(self.store.resume_cursors("a"), (7, None))
        self.store.set_active_session("b")
        self.assertEqual(self.store.state.timeline, [])
        self.store.set_active_session("a")
        self.assertEqual(len(self.store.state.timeline), 1)
        self.assertTrue(self.store.state.stream_closed)

    def test_buffer_lru_keeps_active_session(self) -> None:
        self.store.set_active_session("a")
        self.store.set_active_session("b")
        self.store.set_active_session("c")
        self.assertIsNotNone(self.store.buffer("c"))
        self.assertIsNotNone(self.store.buffer("b"))
        self.assertIsNone(self.store.buffer("a"))

    def test_hydrate_messages_replaces_durable_rows_and_keeps_live_rows(self) -> None:
        self.store.set_active_session("a")
        self.store.append_local_message("a", "hello")
        self.store.apply_frame("a", _lifecycle(1, "agent:tool_started", name="read"))
        self.store.hydrate_messages("a", [MessageCard(role="user", content="hello")])
        kinds = [(row.source, row.kind) for row in self.store.state.timeline]
        self.assertEqual(kinds[0], ("message", KIND_MESSAGE))
        self.assertEqual(kinds[1], ("lifecycle", KIND_TOOL))

    def test_hydrate_messages_keeps_unmatched_optimistic_echo(self) -> None:
        self.store.set_active_session("a")
        self.store.append_local_message("a", "failed turn")
        self.store.hydrate_messages("a", [])
        rows = self.store.visible_chat()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].type, "user_pending")
        self.assertIn("failed turn", [row.message for row in rows])

    def test_terminal_run_settles_pending_echo(self) -> None:
        self.store.set_active_session("a")
        self.store.append_local_message("a", "failed turn")
        self.store.set_run(RunStatus(session_id="a", status="failed", active=False))
        rows = self.store.visible_chat()
        self.assertEqual(rows[0].type, "user")
        self.assertFalse(rows[0].data["pending"])

    def test_pending_echo_settles_when_run_starts(self) -> None:
        self.store.set_active_session("a")
        self.store.append_local_message("a", "hello")
        self.store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e1"))
        row = self.store.visible_chat()[0]
        self.assertEqual(row.type, "user")
        self.assertFalse(row.data["pending"])

    def test_execution_change_resets_cursors_and_stream(self) -> None:
        self.store.set_active_session("a")
        self.store.set_run(RunStatus(session_id="a", status="completed", active=False, execution_id="e1"))
        self.store.apply_frame("a", StreamFrame(channel="control", event={"closed": True, "event_cursor": 12, "ephemeral_cursor": 7}))
        self.assertEqual(self.store.resume_cursors("a"), (12, 7))
        self.store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e2"))
        self.assertEqual(self.store.resume_cursors("a"), (0, 0))
        self.assertEqual(self.store.execution_id("a"), "e2")
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=1,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 1, "data": {"channel": "content", "round": 1, "delta": "Hel"}},
            ),
        )
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=2,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 2, "data": {"channel": "content", "round": 1, "delta": "lo"}},
            ),
        )
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=3,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 3, "data": {"channel": "reasoning", "round": 1, "delta": "thinking"}},
            ),
        )
        rows = self.store.visible_chat()
        self.assertEqual(rows[-1].source, "stream")
        self.assertEqual(rows[-1].type, "assistant_stream")
        self.assertEqual(rows[-1].message, "Hello")
        self.assertEqual(rows[-1].data["reasoning"], "thinking")
        # A terminal run clears the live row.
        self.store.set_run(RunStatus(session_id="a", status="completed", active=False, execution_id="e2"))
        self.assertFalse(any(row.source == "stream" for row in self.store.visible_chat()))

    def test_stream_round_change_resets_accumulated_text(self) -> None:
        self.store.set_active_session("a")
        self.store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e1"))
        for seq, (round_no, delta) in enumerate(((1, "first"), (2, "second")), 1):
            self.store.apply_frame(
                "a",
                StreamFrame(
                    channel="lifecycle",
                    cursor=seq,
                    event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": seq, "data": {"channel": "content", "round": round_no, "delta": delta}},
                ),
            )
        row = self.store.visible_chat()[-1]
        self.assertEqual(row.type, "assistant_stream")
        self.assertEqual(row.message, "second")
        self.store.hydrate_messages("a", [MessageCard(role="assistant", content="final")])
        self.assertFalse(any(row.source == "stream" for row in self.store.visible_chat()))

    def test_metrics_and_tool_argument_deltas_are_ignored(self) -> None:
        self.store.set_active_session("a")
        self.store.set_run(RunStatus(session_id="a", status="running", active=True, execution_id="e1"))
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=1,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 1, "data": {"channel": "tool_arguments", "round": 1, "delta": "{\"path\":\"a.py\"}"}},
            ),
        )
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=2,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 2, "data": {"channel": "metrics", "round": 1, "delta": "ignored"}},
            ),
        )
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=3,
                event={"ephemeral": True, "type": "agent:stream_delta", "agent": "coordinator", "ephemeral_sequence": 3, "data": {"channel": "content", "round": 1, "delta": "visible"}},
            ),
        )
        rows = self.store.visible_chat()
        self.assertEqual(rows[-1].message, "visible")

    def test_visible_timeline_applies_hidden_agent_and_text_filters(self) -> None:
        self.store.set_active_session("a")
        self.store.apply_frame("a", _lifecycle(1, "agent:tool_started", name="read_file"))
        self.store.apply_frame("a", _lifecycle(2, "agent:failed", error="boom"))
        self.store.apply_frame("a", _lifecycle(3, "execution_state_changed", state="running"))
        self.store.apply_frame(
            "a",
            StreamFrame(
                channel="lifecycle",
                cursor=4,
                event={"seq": 4, "event": "lifecycle", "type": "agent:tool_started", "agent": "code", "data": {"name": "write_file"}},
            ),
        )
        self.assertEqual(len(self.store.visible_timeline()), 3)
        self.assertEqual(len(self.store.visible_timeline(include_hidden=True)), 4)
        self.store.set_agent_filter("code")
        self.assertEqual([row.message for row in self.store.visible_timeline()], ["write_file"])
        self.store.set_agent_filter(None)
        self.store.set_text_filter("BOOM")
        self.assertEqual([row.message for row in self.store.visible_timeline()], ["boom"])
        self.assertEqual(self.store.agent_names(), ["code"])

    def test_visible_chat_keeps_messages_and_notices_only(self) -> None:
        self.store.set_active_session("a")
        self.store.hydrate_messages(
            "a",
            [
                MessageCard(role="user", content="hello", agent="you"),
                MessageCard(role="assistant", content="done", agent="code"),
            ],
        )
        self.store.apply_frame("a", _lifecycle(10, "agent:tool_started", name="read_file"))
        self.store.apply_frame("a", _lifecycle(11, "agent:failed", error="boom"))
        self.store.apply_frame("a", _lifecycle(12, "execution_state_changed", state="running"))
        chat_kinds = [row.kind for row in self.store.visible_chat()]
        self.assertEqual(chat_kinds.count(KIND_MESSAGE), 2)
        self.assertEqual(chat_kinds.count(KIND_TOOL), 0)
        self.assertEqual(chat_kinds.count(KIND_ERROR), 1)
        # Activity view still carries the tool event and hides plumbing.
        activity_kinds = [row.kind for row in self.store.visible_timeline()]
        self.assertEqual(activity_kinds.count(KIND_TOOL), 1)
        self.assertEqual(activity_kinds.count(KIND_ERROR), 1)

    def test_center_mode_toggle(self) -> None:
        self.assertEqual(self.store.state.layout.center_mode, "chat")
        self.assertEqual(self.store.toggle_center_mode(), "activity")
        self.assertEqual(self.store.state.layout.center_mode, "activity")
        self.store.set_center_mode("bogus")
        self.assertEqual(self.store.state.layout.center_mode, "chat")

    def test_listeners_fire_and_unsubscribe(self) -> None:
        calls: list[int] = []
        unsubscribe = self.store.subscribe(lambda: calls.append(1))
        self.store.set_active_session("a")
        self.assertEqual(len(calls), 1)
        unsubscribe()
        self.store.set_active_session("b")
        self.assertEqual(len(calls), 1)

    def test_toast_serial_and_clear(self) -> None:
        self.store.toast("hello", "success")
        serial = self.store.state.toast.serial
        self.assertEqual(self.store.state.toast.text, "hello")
        self.store.clear_toast(serial - 1)
        self.assertEqual(self.store.state.toast.text, "hello")
        self.store.clear_toast(serial)
        self.assertEqual(self.store.state.toast.text, "")

    def test_run_status_tracks_active_session(self) -> None:
        self.store.set_active_session("a")
        self.store.set_run(RunStatus.from_api("a", {"status": "running", "active": True}))
        self.assertTrue(self.store.state.is_running)
        self.store.set_active_session("b")
        self.assertFalse(self.store.state.is_running)
        self.store.set_active_session("a")
        self.assertTrue(self.store.state.is_running)


if __name__ == "__main__":
    unittest.main()
