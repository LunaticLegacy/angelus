"""Regression coverage for retained terminated rounds, resume notes, and controls."""

from __future__ import annotations

import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from angelus.core import AngelusCore
from angelus.modules.application_module.agent_control import SessionRunControl
from angelus.modules.execution_module.execution_attempt import ExecutionAttempt
from llmfetcher.agent import Agent, AgentRunStopped, ContextSaveError
from llmfetcher.context_handlers.linear import ContextHandlerLinear
from llmfetcher.execution import ExecutionController, StopMode
from llmfetcher.llm_types import (
    AssistantTurnInput,
    LLMBackendConfig,
    LLMBackendError,
    LLMOutput,
    LLMRequestCancelled,
    LLMToolCall,
    TokenUsage,
    Tool,
    ToolSchema,
)
from llmfetcher.swarm_module.execution_graph import ExecutionGraph


class _Fetcher:
    """Offline fetcher double with configurable single and streaming replies."""

    default_backend_config = LLMBackendConfig(
        name="fake", provider="fake", model="test"
    )

    def __init__(self) -> None:
        self.fetch_reply = None
        self.fetch_error: BaseException | None = None
        self.fetch_errors: list[BaseException] = []
        self.fetch_calls = 0
        self.stream_calls = 0
        self.stream_factory = None
        self.seen_messages: list[list[object]] = []

    def fetch(self, **kwargs):
        """Return one scripted response or raise a scripted provider error."""
        self.fetch_calls += 1
        context_handler = kwargs.get("context_handler")
        if context_handler is not None:
            self.seen_messages.append(context_handler.build_messages())
        if self.fetch_errors:
            raise self.fetch_errors.pop(0)
        if self.fetch_error is not None:
            raise self.fetch_error
        if callable(self.fetch_reply):
            return self.fetch_reply(**kwargs)
        if self.fetch_reply is not None:
            return self.fetch_reply
        return LLMOutput(
            content="ok",
            provider="fake",
            backend_name="fake",
            model="test",
        )

    def fetch_stream(self, **kwargs):
        """Yield one scripted provider stream."""
        self.stream_calls += 1
        context_handler = kwargs.get("context_handler")
        if context_handler is not None:
            self.seen_messages.append(context_handler.build_messages())
        if callable(self.stream_factory):
            yield from self.stream_factory(**kwargs)
            return
        yield "ok"


class _FlakySaveHandler(ContextHandlerLinear):
    """Linear handler that can fail one checkpoint commit on demand."""

    def __init__(self, fetcher) -> None:
        super().__init__(fetcher)
        self.fail_next_save = False

    def save(self, path, **kwargs):  # type: ignore[override]
        if self.fail_next_save:
            self.fail_next_save = False
            self.last_save_error = OSError("disk full")
            return False
        return super().save(path, **kwargs)


def _agent(
    fetcher: _Fetcher,
    handler: ContextHandlerLinear | None = None,
    *,
    context_path: Path | None = None,
    max_concurrency: int = 3,
) -> Agent:
    """Build one offline Agent with an isolated linear handler."""
    return Agent(
        fetcher,
        system_prompt="System",
        context_handler=handler or ContextHandlerLinear(fetcher),
        context_path=context_path,
        context_providers=(),
        max_concurrency=max_concurrency,
    )


def _events(agent: Agent) -> list[object]:
    """Attach a hook that retains every lifecycle event in order."""
    collected: list[object] = []
    agent.add_hook(collected.append)
    return collected


def _terminations(events: list[object]) -> list[object]:
    """Return only persisted round termination events."""
    return [event for event in events if event.event_type == "agent:round_terminated"]


def _append_termination(
    attempt: ExecutionAttempt,
    *,
    invocation_id: str,
    round_number: int,
    context_timeline: int,
    content: str = "",
    tool_calls: list[dict[str, object]] | None = None,
    timestamp: float | None = None,
    agent: str = "coordinator",
) -> None:
    """Persist one synthetic termination fact through the real journal."""
    data: dict[str, object] = {
        "invocation_id": invocation_id,
        "round": round_number,
        "round_id": f"{invocation_id}:{round_number}",
        "phase": "tool_execution" if tool_calls else "model_generation",
        "outcome": "stopped",
        "reason": "cancelled",
        "assistant_content": content,
        "reasoning_content": "",
        "tool_arguments": "",
        "tool_calls": tool_calls or [],
        "context_timeline": context_timeline,
    }
    if timestamp is not None:
        data["timestamp"] = timestamp
    attempt.journal.append(
        "agent:round_terminated", data, agent=agent, message="terminated"
    )


def _seed_committed_context(root: Path, core: AngelusCore, rounds: int = 3) -> Path:
    """Create one durable linear checkpoint with complete committed turns."""
    core.session_service.create("demo", "Demo", root / "project")
    workspace = core.workspaces.get("demo")
    handler = ContextHandlerLinear(None)
    for index in range(rounds):
        handler.add_user_message(f"question {index + 1}")
        handler.add_assistant_message(
            AssistantTurnInput(
                content=f"answer {index + 1}",
                reasoning="",
                tool_calls=(),
                usage=TokenUsage(),
                model_duration_ms=None,
                round_duration_ms=None,
                created_at=float(index + 1),
            )
        )
    path = workspace.state_path / "agents" / "coordinator" / "context.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    assert handler.save(path)
    return path


class TerminatedRoundProjectionTests(unittest.TestCase):
    """Verify terminated cards merge into bounded committed pages without skips."""

    def test_projection_retains_partial_content_and_tool_status(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            _seed_committed_context(root, core, rounds=1)
            workspace = core.workspaces.get("demo")
            attempt = ExecutionAttempt("demo", 1, workspace.state_path)
            _append_termination(
                attempt,
                invocation_id="inv-1",
                round_number=2,
                context_timeline=2,
                content="partial answer",
                tool_calls=[
                    {
                        "name": "write_file",
                        "arguments": {"path": "a.txt"},
                        "status": "unconfirmed",
                        "call_id": "call-1",
                    }
                ],
            )
            page = core.console_service.messages("demo", "coordinator", None, 20)
            cards = page["messages"]
            terminated = [card for card in cards if card.get("kind") == "terminated_round"]
            self.assertEqual(len(terminated), 1)
            card = terminated[0]
            self.assertEqual(card["content"], "partial answer")
            self.assertEqual(card["phase"], "tool_execution")
            self.assertEqual(card["outcome"], "stopped")
            self.assertEqual(card["context_timeline"], 2)
            self.assertFalse(card["committed"])
            self.assertEqual(card["tools"][0]["status"], "unconfirmed")
            self.assertEqual(card["tools"][0]["arguments"], {"path": "a.txt"})
            self.assertEqual(card["agent"], "coordinator")

    def test_bounded_pages_do_not_skip_older_terminated_cards(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            _seed_committed_context(root, core, rounds=3)
            workspace = core.workspaces.get("demo")
            attempt = ExecutionAttempt("demo", 1, workspace.state_path)
            for invocation, round_number, anchor in (
                ("inv-zero", 1, 0),
                ("inv-one", 1, 1),
                ("inv-five", 1, 5),
            ):
                _append_termination(
                    attempt,
                    invocation_id=invocation,
                    round_number=round_number,
                    context_timeline=anchor,
                    content=f"terminated-{anchor}",
                    timestamp=float(anchor + 0.5),
                )

            pages: list[dict[str, object]] = []
            before: int | None = None
            for _ in range(8):
                page = core.console_service.messages(
                    "demo", "coordinator", before, 2
                )
                pages.append(page)
                if not page["has_more"] or page["next_cursor"] is None:
                    break
                before = int(page["next_cursor"])

            seen_terminated: list[int] = []
            seen_timelines: list[int] = []
            for page in pages:
                for card in page["messages"]:
                    if card.get("kind") == "terminated_round":
                        seen_terminated.append(int(card["context_timeline"]))
                    else:
                        seen_timelines.append(int(card["timeline"]))

            self.assertEqual(sorted(seen_timelines), [1, 2, 3, 4, 5, 6])
            self.assertEqual(sorted(seen_terminated), [0, 1, 5])
            self.assertEqual(len(seen_timelines), len(set(seen_timelines)))
            self.assertEqual(len(seen_terminated), len(set(seen_terminated)))
            first_page = pages[0]
            self.assertEqual(first_page["next_cursor"], 5)
            self.assertEqual(
                [
                    card.get("context_timeline")
                    for card in first_page["messages"]
                    if card.get("kind") == "terminated_round"
                ],
                [5],
            )

    def test_anchor_zero_terminated_card_has_its_own_page(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            core.sessions.get("demo").console.add_worker("worker", "Worker")
            workspace = core.workspaces.get("demo")
            attempt = ExecutionAttempt("demo", 1, workspace.state_path)
            for invocation, anchor in (("inv-zero", 0), ("inv-one", 1)):
                _append_termination(
                    attempt,
                    invocation_id=invocation,
                    round_number=1,
                    context_timeline=anchor,
                    content=f"terminated-{anchor}",
                    timestamp=float(anchor + 0.5),
                    agent="worker",
                )

            first = core.console_service.messages("demo", "worker", None, 1)
            self.assertEqual(len(first["messages"]), 1)
            self.assertEqual(first["messages"][0]["context_timeline"], 1)
            self.assertTrue(first["has_more"])
            self.assertEqual(first["next_cursor"], 1)

            second = core.console_service.messages(
                "demo", "worker", int(first["next_cursor"]), 1
            )
            self.assertEqual(len(second["messages"]), 1)
            self.assertEqual(second["messages"][0]["context_timeline"], 0)
            self.assertFalse(second["has_more"])
            self.assertIsNone(second["next_cursor"])


class AgentTerminationTests(unittest.TestCase):
    """Exercise real Agent termination paths and context retention boundaries."""

    def test_force_stop_during_model_generation_keeps_partial_and_discards_context(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.fetch_reply = LLMOutput(
                content="committed answer",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            events = _events(agent)
            agent.run("first question", max_rounds=1)
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)

            def stream_with_stop(**kwargs):
                controller = kwargs["controller"]
                yield "\n<think>\n"
                yield "partial reasoning"
                yield "\n</think>\n"
                yield "partial answer"
                controller.request_stop(True, "force stopped")
                raise LLMRequestCancelled("provider stream cancelled")

            fetcher.stream_factory = stream_with_stop
            control = SessionRunControl(ExecutionController())
            view = control.for_agent("coordinator")
            events.clear()
            with self.assertRaises(AgentRunStopped):
                agent.run("second question", max_rounds=1, stream=True, control=view)

            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            data = terminations[0].data
            self.assertEqual(data["phase"], "model_generation")
            self.assertEqual(data["outcome"], "stopped")
            self.assertTrue(data["force_stopped"])
            self.assertEqual(data["assistant_content"], "partial answer")
            self.assertEqual(data["reasoning_content"], "partial reasoning")
            self.assertEqual(data["context_timeline"], 2)
            self.assertEqual(data["tool_calls"], [])
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)
            self.assertIsNotNone(handler.pending_resume_context)
            self.assertIsNone(handler.resume_note)
            self.assertNotIn("second question", str(handler.build_messages()))
            reloaded = ContextHandlerLinear(fetcher)
            self.assertTrue(reloaded.load(path))
            self.assertEqual([item.timeline for item in reloaded.messages], [1, 2])
            self.assertIsNotNone(reloaded.pending_resume_context)
            self.assertIsNone(reloaded.resume_note)

    def test_force_stop_during_tools_marks_completed_unconfirmed_not_started(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            fetcher = _Fetcher()
            fetcher.fetch_reply = LLMOutput(
                content="running tools",
                provider="fake",
                backend_name="fake",
                model="test",
                tool_calls=[
                    LLMToolCall(name="first", call_id="call-1", arguments={}),
                    LLMToolCall(name="second", call_id="call-2", arguments={}),
                    LLMToolCall(name="third", call_id="call-3", arguments={}),
                ],
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path, max_concurrency=1)
            first_done = threading.Event()
            second_started = threading.Event()
            release_second = threading.Event()

            def first_handler():
                first_done.set()
                return "first result"

            def second_handler():
                second_started.set()
                release_second.wait(5)
                return "second result"

            agent.add_tool(Tool("first", "First", ToolSchema(), first_handler))
            agent.add_tool(Tool("second", "Second", ToolSchema(), second_handler))
            agent.add_tool(Tool("third", "Third", ToolSchema(), lambda: "third result"))
            events = _events(agent)
            control = SessionRunControl(ExecutionController())
            view = control.for_agent("coordinator")
            failure: list[BaseException] = []

            def run_agent():
                try:
                    agent.run("run tools", max_rounds=1, control=view)
                except BaseException as exc:  # noqa: BLE001 - test records terminal error
                    failure.append(exc)

            worker = threading.Thread(target=run_agent)
            worker.start()
            try:
                self.assertTrue(first_done.wait(2))
                self.assertTrue(second_started.wait(2))
                control.stop("coordinator", True, "force stop tools")
                worker.join(5)
            finally:
                release_second.set()
                worker.join(2)

            self.assertFalse(worker.is_alive())
            self.assertEqual(len(failure), 1)
            self.assertIsInstance(failure[0], AgentRunStopped)
            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            data = terminations[0].data
            self.assertEqual(data["phase"], "tool_execution")
            self.assertEqual(data["outcome"], "stopped")
            self.assertTrue(data["force_stopped"])
            statuses = [entry["status"] for entry in data["tool_calls"]]
            self.assertEqual(statuses, ["completed", "unconfirmed", "not_started"])
            self.assertEqual(handler.messages, [])
            self.assertEqual(handler._committed_timeline, 0)
            self.assertIsNotNone(handler.pending_resume_context)
            context = handler.pending_resume_context
            assert context is not None
            self.assertEqual(
                [entry["call_id"] for entry in context["completed_tools"]], ["call-1"]
            )
            self.assertEqual(
                [entry["call_id"] for entry in context["unconfirmed_tools"]], ["call-2"]
            )
            self.assertEqual(
                [entry["call_id"] for entry in context["not_started_tools"]], ["call-3"]
            )

    def test_model_failure_emits_termination_with_error_details(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            fetcher = _Fetcher()
            fetcher.fetch_error = RuntimeError("provider exploded")
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            events = _events(agent)
            with self.assertRaises(RuntimeError):
                agent.run("fail me", max_rounds=1)

            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            data = terminations[0].data
            self.assertEqual(data["phase"], "model_generation")
            self.assertEqual(data["outcome"], "failed")
            self.assertEqual(data["reason"], "provider exploded")
            self.assertEqual(data["error"]["type"], "RuntimeError")
            self.assertEqual(data["error"]["message"], "provider exploded")
            self.assertFalse(data["save_failed"])
            self.assertEqual(handler.messages, [])
            self.assertIsNotNone(handler.pending_resume_context)

    def test_context_save_failure_keeps_content_out_of_active_context(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.fetch_reply = LLMOutput(
                content="first committed",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = _FlakySaveHandler(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            events = _events(agent)
            agent.run("first", max_rounds=1)
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])

            fetcher.fetch_reply = LLMOutput(
                content="uncommitted answer",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler.fail_next_save = True
            events.clear()
            with self.assertRaises(ContextSaveError):
                agent.run("second", max_rounds=1)

            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            data = terminations[0].data
            self.assertEqual(data["phase"], "context_commit")
            self.assertEqual(data["outcome"], "failed")
            self.assertEqual(data["assistant_content"], "uncommitted answer")
            self.assertEqual(data["context_timeline"], 2)
            self.assertTrue(data["save_failed"])
            self.assertEqual(data["save_error"]["type"], "ContextSaveError")
            self.assertIn("disk full", data["save_error"]["message"])
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)
            self.assertIsNotNone(handler.pending_resume_context)
            reloaded = ContextHandlerLinear(fetcher)
            self.assertTrue(reloaded.load(path))
            self.assertEqual([item.timeline for item in reloaded.messages], [1, 2])
            # The commit failure prevented persisting the descriptor too; the
            # old checkpoint remains intact and valid.
            self.assertIsNone(reloaded.pending_resume_context)
            self.assertIsNone(reloaded.resume_note)

    def test_normal_stop_after_commit_does_not_create_terminated_round(self) -> None:
        with TemporaryDirectory():
            fetcher = _Fetcher()
            fetcher.fetch_reply = LLMOutput(
                content="committed before stop",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler)
            events = _events(agent)
            control = SessionRunControl(ExecutionController())
            view = control.for_agent("coordinator")
            view.request_stop(False, "user requested")

            with self.assertRaises(AgentRunStopped):
                agent.run("normal stop", max_rounds=1, control=view)

            self.assertEqual(_terminations(events), [])
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)
            self.assertIsNone(handler.pending_resume_context)
            self.assertIsNone(handler.resume_note)

    def test_agent_termination_event_is_projected_from_real_trace(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            attempt = ExecutionAttempt("demo", 1, root / "state")
            fetcher = _Fetcher()
            fetcher.fetch_error = RuntimeError("provider failed")
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler)
            agent._agent_name_in_graph = "coordinator"

            def hook(event):
                if event.event_type == "agent:round_terminated":
                    attempt.journal.append(
                        event.event_type,
                        event.data,
                        agent=event.agent_name,
                        message=event.message,
                    )

            agent.add_hook(hook)
            with self.assertRaises(RuntimeError):
                agent.run("fail for trace", max_rounds=1)

            rows = attempt.trace.terminated_rounds(agent="coordinator")
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["data"]["outcome"], "failed")
            self.assertEqual(row["data"]["error"]["message"], "provider failed")
            self.assertEqual(row["agent"], "coordinator")


class ResumeNoteTests(unittest.TestCase):
    """Verify the pending descriptor is explicit and clears after commit."""

    def test_pending_resume_note_is_consumed_by_explicit_run_and_cleared(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.fetch_reply = LLMOutput(
                content="continued answer",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = ContextHandlerLinear(fetcher)
            handler.add_user_message("previous question")
            handler.add_assistant_message(
                AssistantTurnInput(
                    content="previous answer",
                    reasoning="",
                    tool_calls=(),
                    usage=TokenUsage(),
                    model_duration_ms=None,
                    round_duration_ms=None,
                    created_at=1.0,
                )
            )
            self.assertTrue(handler.save(path))
            handler.record_resume_context(
                {
                    "round": 2,
                    "phase": "tool_execution",
                    "outcome": "stopped",
                    "reason": "force stopped",
                    "unconfirmed_tools": [
                        {
                            "name": "write_file",
                            "arguments": {"path": "a.txt"},
                            "status": "unconfirmed",
                        }
                    ],
                }
            )
            self.assertTrue(handler.save(path))

            loaded = ContextHandlerLinear(fetcher)
            self.assertTrue(loaded.load(path))
            self.assertIsNone(loaded.resume_note)
            self.assertIsNotNone(loaded.pending_resume_context)
            before = str(loaded.build_messages())
            self.assertNotIn("结果未确认", before)
            self.assertNotIn("禁止盲目重放", before)

            agent = _agent(fetcher, loaded, context_path=path)
            agent.run("continue explicitly", max_rounds=1)
            self.assertTrue(fetcher.seen_messages)
            request_text = str(fetcher.seen_messages[-1])
            self.assertIn("结果未确认", request_text)
            self.assertIn("禁止盲目重放", request_text)
            self.assertEqual(
                [item.timeline for item in loaded.messages], [1, 2, 3, 4]
            )
            self.assertIsNone(loaded.pending_resume_context)
            self.assertIsNone(loaded.resume_note)
            self.assertNotIn("结果未确认", str(loaded.build_messages()))

            reloaded = ContextHandlerLinear(fetcher)
            self.assertTrue(reloaded.load(path))
            self.assertIsNone(reloaded.pending_resume_context)
            self.assertIsNone(reloaded.resume_note)
            self.assertNotIn("结果未确认", str(reloaded.build_messages()))


class ModelAutoRecoveryTests(unittest.TestCase):
    """Verify bounded automatic recovery for failed model rounds."""

    def test_transient_model_error_auto_recovers_and_commits_once(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.default_backend_config = LLMBackendConfig(
                name="fake", provider="fake", model="test", max_retries=2
            )
            fetcher.fetch_errors = [LLMBackendError("temporary outage")]
            fetcher.fetch_reply = LLMOutput(
                content="recovered answer",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            agent._model_recovery_backoff_seconds = 0.0
            events = _events(agent)

            result = agent.run("please recover", max_rounds=1)

            self.assertEqual(result.content, "recovered answer")
            self.assertEqual(fetcher.fetch_calls, 2)
            self.assertEqual(_terminations(events), [])
            retries = [event for event in events if event.event_type == "agent:retry"]
            self.assertEqual(len(retries), 1)
            self.assertEqual(retries[0].data["scope"], "round")
            self.assertTrue(retries[0].data["recovery"])
            self.assertEqual(retries[0].data["error"]["type"], "LLMBackendError")
            self.assertEqual(len(fetcher.seen_messages), 2)
            self.assertIn("please recover", str(fetcher.seen_messages[-1]))
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)
            self.assertIsNone(handler.pending_resume_context)

            reloaded = ContextHandlerLinear(fetcher)
            self.assertTrue(reloaded.load(path))
            self.assertEqual([item.timeline for item in reloaded.messages], [1, 2])
            self.assertEqual(
                [item.content for item in reloaded.messages],
                ["please recover", "recovered answer"],
            )

    def test_streamed_partial_output_is_discarded_before_recovery(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.default_backend_config = LLMBackendConfig(
                name="fake", provider="fake", model="test", max_retries=1
            )
            attempts = 0

            def stream_factory(**kwargs):
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    yield "\n<think>\n"
                    yield "partial reasoning"
                    yield "\n</think>\n"
                    yield "partial answer"
                    raise LLMBackendError("stream dropped")
                yield "final answer"

            fetcher.stream_factory = stream_factory
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            agent._model_recovery_backoff_seconds = 0.0
            events = _events(agent)

            result = agent.run("stream recover", max_rounds=1, stream=True)

            self.assertEqual(result.content, "final answer")
            self.assertEqual(attempts, 2)
            self.assertEqual(_terminations(events), [])
            self.assertEqual(
                [event.event_type for event in events].count("agent:retry"), 1
            )
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler.messages[-1].content, "final answer")

    def test_recovery_exhaustion_keeps_one_termination_and_last_commit(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.default_backend_config = LLMBackendConfig(
                name="fake", provider="fake", model="test", max_retries=2
            )
            fetcher.fetch_reply = LLMOutput(
                content="first committed",
                provider="fake",
                backend_name="fake",
                model="test",
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            agent._model_recovery_backoff_seconds = 0.0
            events = _events(agent)
            agent.run("first", max_rounds=1)
            self.assertEqual(fetcher.fetch_calls, 1)
            events.clear()

            fetcher.fetch_reply = None
            fetcher.fetch_error = LLMBackendError("provider still down")
            with self.assertRaises(LLMBackendError):
                agent.run("second", max_rounds=1)

            self.assertEqual(fetcher.fetch_calls, 4)
            retries = [event for event in events if event.event_type == "agent:retry"]
            self.assertEqual(len(retries), 2)
            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            data = terminations[0].data
            self.assertEqual(data["outcome"], "failed")
            self.assertEqual(data["reason"], "provider still down")
            self.assertEqual(data["context_timeline"], 2)
            self.assertEqual([item.timeline for item in handler.messages], [1, 2])
            self.assertEqual(handler._committed_timeline, 2)
            self.assertIsNotNone(handler.pending_resume_context)

    def test_force_stop_cancellation_is_not_auto_recovered(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.default_backend_config = LLMBackendConfig(
                name="fake", provider="fake", model="test", max_retries=3
            )
            fetcher.fetch_error = LLMRequestCancelled(
                "LLM request cancelled by force-stop"
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            agent._model_recovery_backoff_seconds = 0.0
            events = _events(agent)

            with self.assertRaises(AgentRunStopped):
                agent.run("force stop", max_rounds=1)

            self.assertEqual(fetcher.fetch_calls, 1)
            self.assertEqual(
                [event for event in events if event.event_type == "agent:retry"], []
            )
            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            self.assertEqual(terminations[0].data["outcome"], "stopped")
            self.assertTrue(terminations[0].data["stop_requested"])

    def test_stop_request_blocks_automatic_recovery(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "context.json"
            fetcher = _Fetcher()
            fetcher.default_backend_config = LLMBackendConfig(
                name="fake", provider="fake", model="test", max_retries=2
            )
            handler = ContextHandlerLinear(fetcher)
            agent = _agent(fetcher, handler, context_path=path)
            agent._model_recovery_backoff_seconds = 0.0
            events = _events(agent)
            control = SessionRunControl(ExecutionController())
            view = control.for_agent("coordinator")

            def fail_after_stop(**kwargs):
                control.stop("coordinator", False, "stop requested")
                raise LLMBackendError("after stop")

            fetcher.fetch_reply = fail_after_stop
            with self.assertRaises(LLMBackendError):
                agent.run("stop now", max_rounds=1, control=view)

            self.assertEqual(fetcher.fetch_calls, 1)
            self.assertEqual(
                [event for event in events if event.event_type == "agent:retry"], []
            )
            terminations = _terminations(events)
            self.assertEqual(len(terminations), 1)
            self.assertTrue(terminations[0].data["stop_requested"])


class AgentControlIsolationTests(unittest.TestCase):
    """Verify per-invocation local controls and global stop admission."""

    def test_old_invocation_stop_does_not_leak_into_new_local_control(self) -> None:
        control = SessionRunControl(ExecutionController())
        view = control.for_agent("worker")
        view.begin_invocation()
        control.stop("worker", True, "stop old call")
        self.assertTrue(view.should_stop())
        self.assertTrue(view.force_stopped.is_set())
        view.end_invocation()

        control.reset_for_new_invocation("worker")
        view.begin_invocation()
        self.assertFalse(view.should_stop())
        self.assertFalse(view.force_stopped.is_set())
        view.end_invocation()

    def test_queued_stop_is_retained_for_the_queued_invocation(self) -> None:
        control = SessionRunControl(ExecutionController())
        view = control.for_agent("worker")
        view.begin_invocation()
        control.reset_for_new_invocation("worker")
        control.stop("worker", True, "stop queued call")
        view.end_invocation()
        view.begin_invocation()
        self.assertTrue(view.should_stop())
        self.assertTrue(view.force_stopped.is_set())
        self.assertIs(view.stop_request.mode, StopMode.FORCE)
        view.end_invocation()

    def test_global_stop_rejects_invoke_without_calling_scheduler(self) -> None:
        global_control = ExecutionController()
        control = SessionRunControl(global_control)
        control.for_agent("worker")
        calls: list[tuple[str, object]] = []
        control.bind_invoker(
            lambda agent, message: calls.append((agent, message)) or True
        )
        global_control.request_stop(StopMode.GRACEFUL, reason="session stopping")
        with self.assertRaisesRegex(RuntimeError, "stopping"):
            control.invoke("worker", "do not start")
        self.assertEqual(calls, [])

    def test_graph_queued_invocation_gets_fresh_control_after_old_stop(self) -> None:
        class BlockingAgent:
            def __init__(self) -> None:
                self.name = "worker"
                self.system_prompt = "prompt"
                self.hooks: list[object] = []
                self.runs: list[str] = []
                self.entered = threading.Event()
                self.release = threading.Event()

            def add_hook(self, hook) -> None:
                self.hooks.append(hook)

            def run(self, message, *, control):
                self.runs.append(str(message))
                if len(self.runs) == 1:
                    self.entered.set()
                    self.release.wait(5)
                    if control.should_stop():
                        raise AgentRunStopped("first invocation stopped")
                if control.should_stop():
                    raise AgentRunStopped("fresh invocation inherited stop")
                return f"done:{message}"

        control = SessionRunControl(ExecutionController())
        graph = ExecutionGraph()
        agent = BlockingAgent()
        graph.add_agent("worker", agent)
        outputs: dict[str, object] = {}
        runner = threading.Thread(
            target=lambda: outputs.update(graph.run("first", control=control))
        )
        runner.start()
        try:
            self.assertTrue(agent.entered.wait(2))
            control.stop("worker", False, "stop first")
            self.assertTrue(graph.invoke_agent("worker", "second"))
            agent.release.set()
            runner.join(5)
        finally:
            agent.release.set()
            runner.join(2)

        self.assertFalse(runner.is_alive())
        self.assertEqual(agent.runs, ["first", "second"])
        self.assertEqual(outputs.get("worker"), "done:second")

    def test_graph_queued_stop_skips_queued_invocation(self) -> None:
        class BlockingAgent:
            def __init__(self) -> None:
                self.name = "worker"
                self.system_prompt = "prompt"
                self.hooks: list[object] = []
                self.runs: list[str] = []
                self.entered = threading.Event()
                self.release = threading.Event()

            def add_hook(self, hook) -> None:
                self.hooks.append(hook)

            def run(self, message, *, control):
                self.runs.append(str(message))
                self.entered.set()
                self.release.wait(5)
                if control.should_stop():
                    raise AgentRunStopped("stopped")
                return f"done:{message}"

        control = SessionRunControl(ExecutionController())
        graph = ExecutionGraph()
        agent = BlockingAgent()
        graph.add_agent("worker", agent)
        outputs: dict[str, object] = {}
        runner = threading.Thread(
            target=lambda: outputs.update(graph.run("first", control=control))
        )
        runner.start()
        try:
            self.assertTrue(agent.entered.wait(2))
            self.assertTrue(graph.invoke_agent("worker", "second"))
            control.stop("worker", True, "stop both")
            agent.release.set()
            runner.join(5)
        finally:
            agent.release.set()
            runner.join(2)

        self.assertFalse(runner.is_alive())
        self.assertEqual(agent.runs, ["first"])
        self.assertIn("worker", outputs)
        view = control.for_agent("worker")
        # The old local stop remains on the completed invocation; a fresh
        # explicit invocation resets it instead of inheriting the stop.
        control.reset_for_new_invocation("worker")
        view.begin_invocation()
        self.assertFalse(view.should_stop())
        view.end_invocation()


if __name__ == "__main__":
    unittest.main()
