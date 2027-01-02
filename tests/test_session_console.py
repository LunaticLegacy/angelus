"""Regression tests for typed Session-console durability and controlled tools."""
from __future__ import annotations
from trace_fixtures import write_facts, dispatch, usage

import asyncio
import threading
import json
import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes, session_console
from angelus.core import AngelusCore
from angelus.modules.console_module import ConsoleDomainError, ConsoleProjectionService, SessionConsoleTools, ToolPermissionPolicy
from angelus.modules.console_module.projection_service import (
    BackendInfo, CallUsage, CallsPayload, CallsStats, ContentPreview,
    InternalCall, PrimaryCall, RequestConfig, RequestMessage, ToolCallContent,
    ToolResult, ToolResultPreview,
)
from angelus.modules.tool_module import ToolPolicy
from angelus.modules.execution_module import ExecutionState
from angelus.modules.execution_module.journal import ExecutionJournal
from llmfetcher.context_handlers.linear import ContextHandlerLinear
from llmfetcher.llm_types import (
    AssistantTurnInput,
    LLMOutput,
    LLMToolCall,
    TokenUsage,
    ToolCallInput,
    ToolResultInput,
)
from llmfetcher.swarm_module.snapshots import (
    GraphEdgeView,
    GraphNodeView,
    SwarmViewSnapshot,
)


class _Journal:
    """Capture secret-free console events emitted by a test tool call."""
    def __init__(self) -> None: self.events: list[tuple[str, dict[str, object]]] = []
    def append(self, event_type: str, data: dict[str, object], **_kwargs: object) -> None: self.events.append((event_type, data))


class _Attempt:
    """Minimal attempt façade exposing the journal used by console tools."""
    def __init__(self) -> None: self.journal = _Journal()


class _Execution:
    """Minimal execution façade retaining the current attempt."""
    def __init__(self) -> None:
        self.attempt = _Attempt()
        self.session_id = "demo"
        self.root = Path(".")
    def snapshot(self) -> SimpleNamespace:
        """Return an active attempt so topology tools take the live path."""
        return SimpleNamespace(state=ExecutionState.RUNNING, execution_id="exec-test")


class _Swarm:
    """Minimal dynamic swarm façade used to verify direct dynamic calls."""
    def view_snapshot(self) -> SwarmViewSnapshot:
        """Return the topology the gateway expects from a live swarm."""
        return SwarmViewSnapshot(
            nodes=(
                GraphNodeView("coordinator", "agent", False, None),
                GraphNodeView("worker", "agent", False, None),
            ),
            edges=(GraphEdgeView("coordinator", "worker", "dependency"),),
            max_concurrency_agents=4,
            assignments={},
            task_states={},
            node_states={},
        )
    def dynamic_add_connection(self, source: str, target: str) -> str: return f"Connected: {source} -> {target}"
    def dynamic_remove_connection(self, source: str, target: str) -> str: return f"Disconnected: {source} -> {target}"
    def dynamic_set_mapper(self, agent: str, mode: str) -> str: return f"Mapper {mode}: {agent}"
    def dynamic_set_router(self, agent: str, targets: list[str]) -> str: return f"Router {agent}: {targets}"


class _PreviewHandler:
    """Minimal provider facade proving request composition performs no I/O."""

    def prepare_tools(self, _tools: object) -> list[object]:
        """Return an empty schema list for the isolated preview test.

        Args:
            _tools: Model-visible tools that would be provider-prepared.

        Returns:
            Empty schema list because this test does not exercise providers.
        """
        return []


class SessionConsoleTests(unittest.TestCase):
    """Verify state recovery, validation, and Agent-owned mutation writes."""

    def test_restart_restores_topology_and_rejects_cycle(self) -> None:
        """The persisted blueprint is recovered without a connector or secret."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            service = core.console_service
            service.add_worker("demo", "worker", "")
            service.add_connection("demo", "coordinator", "worker")
            with self.assertRaises(ConsoleDomainError):
                service.add_connection("demo", "worker", "coordinator")
            restored = AngelusCore(state_root=root / "state")
            self.assertEqual(restored.console_service.workflow("demo")["edges"], [{"source": "coordinator", "target": "worker", "kind": "dependency"}])
            self.assertEqual(
                [agent["id"] for agent in restored.console_service.agents("demo")["agents"]],
                ["coordinator", "worker"],
            )

    def test_worker_removal_cleans_router_targets(self) -> None:
        """Removing a worker leaves no invalid persisted router target behind."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            state = core.sessions.get("demo").console
            state.add_worker("first")
            state.add_worker("second")
            state.add_connection("first", "second")
            state.router("first", ["second"])
            state.remove_worker("second")
            self.assertEqual(state.blueprint().routers["first"], [])

    def test_plan_and_dynamic_connection_tools_share_one_state_and_journal(self) -> None:
        """Agent tools persist the plan/topology and append no secret-bearing data."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            session.execution = _Execution()  # type: ignore[assignment]
            session.swarm = _Swarm()  # type: ignore[assignment]
            core.swarm_graph._projector = SimpleNamespace(project=lambda *args, **kwargs: {"nodes": [], "edges": [], "state": "running"})
            policy = ToolPermissionPolicy(frozenset({"planning", "swarm"}), frozenset({"plan_upsert", "plan_read", "swarm_connect", "swarm_disconnect", "swarm_set_mapper", "swarm_set_router"}))
            tools = SessionConsoleTools(session, policy, swarm_graph=core.swarm_graph)
            tools.plan_upsert("task-1", "running", "Inspect")
            session.console.add_worker("worker")
            tools.swarm_connect("coordinator", "worker")
            self.assertEqual(session.console.plan()[0].id, "task-1")
            self.assertTrue(session.execution.attempt.journal.events)
            self.assertNotIn("api_key", str(session.execution.attempt.journal.events))

    def test_live_topology_rejection_restores_the_blueprint(self) -> None:
        """A live graph rejection leaves the durable blueprint unchanged."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            session.execution = _Execution()  # type: ignore[assignment]
            session.swarm = _Swarm()  # type: ignore[assignment]
            core.swarm_graph._projector = SimpleNamespace(project=lambda *args, **kwargs: {"nodes": [], "edges": [], "state": "running"})
            session.console.add_worker("worker")

            class _RejectingSwarm(_Swarm):
                def dynamic_add_connection(self, source: str, target: str) -> str:
                    return "Error: rejected"

            session.swarm = _RejectingSwarm()  # type: ignore[assignment]
            with self.assertRaises(ConsoleDomainError):
                core.swarm_graph.add_connection("demo", "coordinator", "worker")
            self.assertEqual([], session.console.blueprint().connections)

    def test_permissions_omit_disabled_tools_from_agent_registration(self) -> None:
        """A persisted false permission removes its Tool before model exposure."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            policy = ToolPermissionPolicy.from_profile({"categories": {"planning": True, "swarm": False}, "tools": {"plan_upsert": True, "plan_read": False, "swarm_connect": True}})
            names = [tool.name for tool in SessionConsoleTools(session, policy).build()]
            self.assertEqual(names, ["plan_upsert"])

    def test_set_task_plan_schema_names_the_task_fields(self) -> None:
        """The Agent learns which task fields it may author from the schema."""
        with TemporaryDirectory() as directory:
            root = Path(directory); (root / "project").mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root / "project")
            session = core.sessions.get("demo")
            policy = ToolPermissionPolicy(frozenset({"planning"}), frozenset({"set_task_plan"}))
            tools = {tool.name: tool for tool in SessionConsoleTools(session, policy).build()}
            description = tools["set_task_plan"].schemas.to_dict()["properties"]["tasks"]["description"]
            for field in ("priority", "estimated_minutes", "subtasks", "critical"):
                self.assertIn(field, description)

    def test_restart_projects_persisted_agent_context_into_chat_messages(self) -> None:
        """The chat endpoint source survives restart without legacy transcripts.

        Returns:
            ``None`` after asserting the durable context card projection.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            workspace = core.session_service.create("demo", "Demo", project)
            context = ContextHandlerLinear(object())
            context.add_user_message("persisted user request")
            context.save(workspace.state_path / "agents" / "coordinator" / "context.json")
            restored = AngelusCore(state_root=root / "state")
            page = restored.console_service.messages("demo", "all", None, 200)
            self.assertEqual("all", page["agent"])
            self.assertEqual(["persisted user request"], [entry["content"] for entry in page["messages"]])

    def test_chat_messages_preserve_per_response_usage_metadata(self) -> None:
        """A saved assistant turn retains its own primary-call observability."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            workspace = core.session_service.create("demo", "Demo", project)
            context = ContextHandlerLinear(object())
            context.add_assistant_message(
                AssistantTurnInput(
                    content="durable answer",
                    reasoning="",
                    tool_calls=(),
                    usage=TokenUsage(
                        input_tokens=100, cached_tokens=80, output_tokens=20,
                        reasoning_tokens=5, total_tokens=120,
                    ),
                    model_duration_ms=250,
                    round_duration_ms=400,
                    created_at=1_700_000_000.5,
                ),
            )
            context.save(workspace.state_path / "agents" / "coordinator" / "context.json")

            restored = AngelusCore(state_root=root / "state")
            message = restored.console_service.messages("demo", "coordinator", None, 200)["messages"][0]
            self.assertEqual(
                {"input": 100, "cached": 80, "output": 20, "reasoning": 5, "total": 120},
                message["usage"],
            )
            self.assertEqual(250, message["model_duration_ms"])
            self.assertEqual(400, message["round_duration_ms"])
            self.assertEqual(1_700_000_000.5, message["created_at"])

    def test_chat_messages_project_full_tool_payloads(self) -> None:
        """The chat view restores each tool call's full arguments and result."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            workspace = core.session_service.create("demo", "Demo", project)
            context = ContextHandlerLinear(object())
            context.add_user_message("read the plan")
            context.add_assistant_message(
                AssistantTurnInput(
                    content="done",
                    reasoning="",
                    tool_calls=(ToolCallInput(
                        call_id="call-1",
                        name="plan_read",
                        arguments={"token": "sk-secret-argument"},
                    ),),
                    usage=TokenUsage(),
                    model_duration_ms=None,
                    round_duration_ms=None,
                    created_at=None,
                ),
                (ToolResultInput(
                    call_id="call-1",
                    tool_name="plan_read",
                    output="SECRET TOOL RESULT",
                    images=(),
                    ok=True,
                    duration_ms=None,
                    created_at=None,
                ),),
            )
            context.save(workspace.state_path / "agents" / "coordinator" / "context.json")

            restored = AngelusCore(state_root=root / "state")
            page = restored.console_service.messages("demo", "coordinator", None, 200)
            assistant = next(m for m in page["messages"] if m["role"] == "assistant")
            # The transcript is the operator's own view: the assistant card
            # carries the full per-tool payload, not just a names list.
            self.assertEqual(
                [{"name": "plan_read", "arguments": {"token": "sk-secret-argument"},
                  "result": "SECRET TOOL RESULT", "images": []}],
                assistant["tools"],
            )
            # Re-serializing the page must round-trip both argument and result
            # payloads verbatim; the chat renderer consumes them directly.
            serialized = json.dumps(page, ensure_ascii=False)
            self.assertIn("sk-secret-argument", serialized)
            self.assertIn("SECRET TOOL RESULT", serialized)
            self.assertTrue(all(isinstance(name, str) for name in page["available_tools"]))

    def test_runtime_registry_exposes_and_materializes_project_shell(self) -> None:
        """Shell is both catalog-visible and a real authorized Agent Tool.

        Returns:
            ``None`` after asserting registry catalog and materialized tool.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            catalog = core.tool_registry.catalog()
            self.assertIn("shell", [category.id for category in catalog.categories])
            swarm = next(category for category in catalog.categories if category.id == "swarm")
            self.assertEqual(
                {
                    "swarm_connect", "swarm_disconnect", "swarm_set_mapper", "swarm_set_router",
                    "swarm_add_worker", "swarm_remove_worker", "swarm_stop_worker", "swarm_info", "dispatch_subagent",
                    "dispatch_subagents", "revive_agent", "wait_for_reports",
                },
                {tool.id for tool in swarm.tools},
            )
            tools = core.tool_registry.materialize(
                core.sessions.get("demo"),
                ToolPolicy(frozenset({"shell"}), frozenset({"shell"})),
                "coordinator",
            )
            self.assertEqual(
                ["artifact_info", "artifact_read", "artifact_search", "shell"],
                [tool.name for tool in tools],
            )

    def test_steering_projection_rebuilds_recipient_delivery_state(self) -> None:
        """One journaled steering command becomes one durable UI record."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            session = core.sessions.get("demo")
            gate = threading.Event()
            attempt = session.execution.start(lambda _control: gate.wait(2))
            attempt.journal.append(
                "agent:control",
                {"action": "steer", "agent_id": "all", "steer_id": "steer-1",
                 "target_agents": ["coordinator", "worker"]},
                message="Use primary sources.",
            )
            attempt.journal.append(
                "agent:steer_applied",
                {"steer_ids": ["steer-1"], "messages": ["Use primary sources."]},
                agent="worker",
            )

            gate.set()
            self.assertTrue(session.execution.wait(1))
            records = core.console_service.steering("demo")
            self.assertEqual(1, len(records))
            self.assertEqual("Use primary sources.", records[0]["text"])
            self.assertEqual(["coordinator", "worker"], records[0]["recipients"])
            self.assertEqual(["worker"], records[0]["applied_agents"])
            self.assertEqual([], records[0]["images"])

    def test_steering_projection_resolves_image_previews(self) -> None:
        """A durable steering record surfaces Session attachment metadata and URL."""
        import io
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "red").save(buffer, format="PNG")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            session = core.sessions.get("demo")
            metadata = session.attachments.put(buffer.getvalue(), "adjust.png")
            ref = {"attachment_id": metadata["attachment_id"], "media_type": "image/png", "detail": "high"}
            gate = threading.Event()
            attempt = session.execution.start(lambda _control: gate.wait(2))
            attempt.journal.append(
                "agent:control",
                {"action": "steer", "agent_id": "all", "steer_id": "steer-image",
                 "target_agents": ["coordinator"], "images": [ref]},
                message="",
            )
            attempt.journal.append(
                "agent:steer_applied",
                {"steer_ids": ["steer-image"], "messages": [""]},
                agent="coordinator",
            )

            records = core.console_service.steering("demo")
            self.assertEqual(1, len(records))
            self.assertEqual("", records[0]["text"])
            self.assertEqual(["coordinator"], records[0]["applied_agents"])
            image = records[0]["images"][0]
            self.assertEqual(metadata["attachment_id"], image["attachment_id"])
            self.assertEqual("adjust.png", image["filename"])
            self.assertEqual("high", image["detail"])
            self.assertEqual(
                f"/api/sessions/demo/attachments/images/{metadata['attachment_id']}",
                image["url"],
            )
            gate.set()
            self.assertTrue(session.execution.wait(1))

    def test_detached_previews_restore_context_without_dispatch_or_writes(self) -> None:
        """Both previews compose from checkpoint state without saving the draft.

        Returns:
            ``None`` after asserting preview-only draft isolation.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "preview-model",
                "api_url": "", "api_key": "preview-secret",
            })
            profile = core.settings_service.session_profile("demo")["effective"]
            profile["connector_id"] = connector.id
            profile["compaction_output_max_tokens"] = 12000
            core.settings_service.replace_session_profile("demo", profile)
            with patch(
                "llmfetcher.llm_fetcher.LLMBackendHandler.create_for_backend",
                return_value=_PreviewHandler(),
            ):
                seeded = core.session_service.preview_agent("demo", "coordinator")
                seeded.context_handler.add_user_message("persisted evidence")
                self.assertTrue(seeded.context_handler.save(seeded.context_path))
                seeded.close()
                preview = core.console_service.request_preview("demo", "coordinator", "draft only")
                compact = core.console_service.compaction_input("demo", "coordinator")
            metadata = core.console_service.context("demo", "coordinator")

            self.assertIn("draft only", str(preview["request"]))
            self.assertNotIn("preview-secret", str(preview))
            sources = {block["source"]: block for block in preview["blocks"]}
            self.assertIn("angelus.workspace", sources)
            self.assertEqual("工作区信息", sources["angelus.workspace"]["label"])
            self.assertEqual(0, sources["angelus.workspace"]["default_priority"])
            self.assertNotIn("system_prompt", sources)
            self.assertIn("persisted evidence", str(compact["text"]))
            self.assertEqual(12000, compact["request"]["max_tokens"])
            self.assertNotIn("draft only", str(metadata["metadata"]))

    def test_request_preview_keeps_handler_slots_that_are_empty(self) -> None:
        """A compacted window emits no current_input block, but keeps its slot.

        Returns:
            ``None`` after asserting the empty source is still ordered.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "preview-model",
                "api_url": "", "api_key": "preview-secret",
            })
            profile = core.settings_service.session_profile("demo")["effective"]
            profile["connector_id"] = connector.id
            profile["context_handler"] = "linear"
            profile["context_block_order"] = {
                "angelus.workspace": 10,
                "linear.previous": 50,
                "linear.last_round": 60,
                "linear.current_input": 70,
            }
            core.settings_service.replace_session_profile("demo", profile)
            with patch(
                "llmfetcher.llm_fetcher.LLMBackendHandler.create_for_backend",
                return_value=_PreviewHandler(),
            ):
                seeded = core.session_service.preview_agent("demo", "coordinator")
                seeded.context_handler.add_assistant_message(AssistantTurnInput(
                    content="finished",
                    reasoning="",
                    tool_calls=(),
                    usage=TokenUsage(),
                    model_duration_ms=None,
                    round_duration_ms=None,
                    created_at=None,
                ))
                self.assertTrue(seeded.context_handler.save(seeded.context_path))
                seeded.close()
                preview = core.console_service.request_preview("demo", "coordinator", "")

            sources = {block["source"]: block for block in preview["blocks"]}
            current = sources["linear.current_input"]
            self.assertFalse(current["present"])
            self.assertFalse(current["unlisted"])
            self.assertEqual(70, current["priority"])
            self.assertEqual(0, current["messages"])

    def test_context_blocks_preview_skips_the_request_and_reuses_its_rows(self) -> None:
        """The order editor reads block rows only, and a repeat read is cached.

        Returns:
            ``None`` after asserting the lean payload and the cache hit.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "preview-model",
                "api_url": "", "api_key": "preview-secret",
            })
            profile = core.settings_service.session_profile("demo")["effective"]
            profile["connector_id"] = connector.id
            core.settings_service.replace_session_profile("demo", profile)
            with patch(
                "llmfetcher.llm_fetcher.LLMBackendHandler.create_for_backend",
                return_value=_PreviewHandler(),
            ):
                seeded = core.session_service.preview_agent("demo", "coordinator")
                seeded.context_handler.add_user_message("persisted evidence")
                self.assertTrue(seeded.context_handler.save(seeded.context_path))
                seeded.close()
                with patch.object(
                    core.session_service, "preview_agent",
                    wraps=core.session_service.preview_agent,
                ) as composed:
                    first = core.console_service.context_blocks("demo", "coordinator")
                    second = core.console_service.context_blocks("demo", "coordinator")
                    # A plugin panel action can add or drop contributed rows, so
                    # the plugin revision belongs to the cache key.
                    with patch.object(
                        type(core.plugin_manager), "revision",
                        new_callable=PropertyMock, return_value=7,
                    ):
                        third = core.console_service.context_blocks("demo", "coordinator")
                        # The refresh button asks to recompose instead of taking
                        # the cached rows, and the fresh rows are cached in turn.
                        refreshed = core.console_service.context_blocks(
                            "demo", "coordinator", fresh=True,
                        )
                        reread = core.console_service.context_blocks("demo", "coordinator")

            self.assertNotIn("request", first)
            self.assertEqual("coordinator", first["agent"])
            self.assertEqual(
                [block["source"] for block in first["blocks"]],
                [block["source"] for block in second["blocks"]],
            )
            self.assertTrue(any(block["characters"] for block in first["blocks"]))
            self.assertNotIn("request", refreshed)
            self.assertEqual(
                [block["source"] for block in first["blocks"]],
                [block["source"] for block in refreshed["blocks"]],
            )
            self.assertEqual(
                [block["source"] for block in refreshed["blocks"]],
                [block["source"] for block in reread["blocks"]],
            )
            # first, third (new revision) and the fresh read composed; the plain
            # reads around them came from the cache.
            self.assertEqual(3, composed.call_count)
            self.assertEqual(
                [block["source"] for block in first["blocks"]],
                [block["source"] for block in third["blocks"]],
            )
            first["blocks"][0]["characters"] = -1
            self.assertNotEqual(-1, second["blocks"][0]["characters"])
            self.assertNotEqual(first["blocks"][0], second["blocks"][0])

    def test_context_blocks_route_returns_rows_without_the_request_body(self) -> None:
        """The order editor's route answers with block rows and no request body.

        Returns:
            ``None`` after asserting the route wiring and lean response size.
        """
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", project)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "preview-model",
                "api_url": "", "api_key": "preview-secret",
            })
            profile = core.settings_service.session_profile("demo")["effective"]
            profile["connector_id"] = connector.id
            core.settings_service.replace_session_profile("demo", profile)
            with patch(
                "llmfetcher.llm_fetcher.LLMBackendHandler.create_for_backend",
                return_value=_PreviewHandler(),
            ):
                seeded = core.session_service.preview_agent("demo", "coordinator")
                seeded.context_handler.add_user_message("persisted evidence")
                self.assertTrue(seeded.context_handler.save(seeded.context_path))
                seeded.close()
                app = FastAPI()
                include_api_routes(app, core)
                with TestClient(app) as client:
                    lean = client.get("/api/sessions/demo/agents/coordinator/context/blocks")
                    refreshed = client.get(
                        "/api/sessions/demo/agents/coordinator/context/blocks?fresh=1",
                    )
                    full = client.post(
                        "/api/sessions/demo/agents/coordinator/context/request-preview",
                        json={"message": ""},
                    )

            self.assertEqual(200, lean.status_code)
            self.assertEqual(200, refreshed.status_code)
            self.assertEqual(200, full.status_code)
            payload = lean.json()
            self.assertEqual(
                [block["source"] for block in payload["blocks"]],
                [block["source"] for block in refreshed.json()["blocks"]],
            )
            self.assertEqual("coordinator", payload["agent"])
            self.assertNotIn("request", payload)
            self.assertNotIn("preview-secret", json.dumps(payload))
            self.assertEqual(
                [block["source"] for block in payload["blocks"]],
                [block["source"] for block in full.json()["blocks"]],
            )
            self.assertLess(len(lean.content), len(full.content))

    def test_usage_series_projects_per_round_points_and_compactions(self) -> None:
        """Per-round journal facts become chart points without a runtime Agent."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            workspace = core.session_service.create("demo", "Demo", project)
            execution = workspace.state_path / "executions" / "exec-1"
            execution.mkdir(parents=True)
            (execution / "execution-manifest.json").write_text(json.dumps({
                "execution_id": "exec-1",
                "attempt": 2,
                "started_at": 1.0,
                "finished_at": 9.0,
                "state": "completed",
            }), encoding="utf-8")
            events = [
                {
                    "type": "agent:usage", "timestamp": 2.0, "agent": "coordinator",
                    "usage": {"input": 100, "output": 10, "total": 110, "cached": 80, "reasoning": 2},
                    "data": {"kind": "primary", "round": 1, "duration_ms": 400},
                },
                {
                    "type": "agent:round", "timestamp": 2.1, "agent": "coordinator",
                    "data": {"round": 1, "duration_ms": 700, "model_duration_ms": 400, "tool_call_count": 3},
                },
                {
                    "type": "agent:internal_usage", "timestamp": 2.2, "agent": "coordinator",
                    "usage": {"input": 20, "output": 2, "total": 22, "cached": 0, "reasoning": 0},
                    "data": {"kind": "internal", "round": 1},
                },
                {
                    "type": "context:compact_success", "timestamp": 3.0,
                    "data": {"round": 1, "archived_messages": 5},
                },
            ]
            write_facts(execution / 'execution.events.ndjson', events)

            series = core.console_service.usage_series("demo")

            self.assertEqual(2, len(series["points"]))
            primary = next(point for point in series["points"] if point["kind"] == "primary")
            self.assertEqual(1, primary["round"])
            self.assertEqual(2, primary["attempt"])
            self.assertEqual(700, primary["duration_ms"])
            self.assertEqual(400, primary["model_duration_ms"])
            self.assertEqual(3, primary["tool_call_count"])
            self.assertEqual(
                {"input": 100, "output": 10, "cached": 80, "reasoning": 2, "total": 110},
                {key: primary[key] for key in ("input", "output", "cached", "reasoning", "total")},
            )
            internal = next(point for point in series["points"] if point["kind"] == "internal")
            self.assertEqual(20, internal["input"])
            self.assertEqual(1, len(series["compactions"]))
            self.assertEqual(5, series["compactions"][0]["archived_messages"])
            self.assertEqual(2, series["attempts"][0]["attempt"])

    def test_usage_projection_separates_the_newest_run_from_lifetime(self) -> None:
        """A cache-hit rate divides primary calls of one execution, not history."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            core = AngelusCore(state_root=root / "state")
            workspace = core.session_service.create("demo", "Demo", project)
            executions = workspace.state_path / "executions"

            def seed(name: str, events: list[dict[str, object]], modified: float) -> None:
                execution_path = executions / name
                execution_path.mkdir(parents=True)
                (execution_path / "execution-manifest.json").write_text(json.dumps({
                    "execution_id": name,
                    "attempt": 1,
                    "started_at": modified,
                    "finished_at": modified + 1.0,
                    "state": "completed",
                }), encoding="utf-8")
                write_facts(execution_path / 'execution.events.ndjson', events)

            seed("exec-old", [
                {
                    "type": "agent:usage", "agent": "coordinator",
                    "usage": {"input": 100, "output": 10, "total": 110, "cached": 50, "reasoning": 1},
                    "data": {"kind": "primary", "round": 1},
                },
                {
                    "type": "agent:internal_usage", "agent": "coordinator",
                    "usage": {"input": 40, "output": 2, "total": 42, "cached": 0, "reasoning": 0},
                    "data": {"kind": "internal", "round": 1},
                },
            ], 1_000.0)
            seed("exec-new", [
                {
                    "type": "agent:usage", "agent": "coordinator",
                    "usage": {"input": 200, "output": 20, "total": 220, "cached": 190, "reasoning": 2},
                    "data": {"kind": "primary", "round": 1},
                },
            ], 2_000.0)

            payload = core.console_service.usage("demo")

            self.assertEqual(
                {"input": 340, "output": 32, "total": 372, "cached": 240, "reasoning": 3},
                payload["usage"],
            )
            self.assertEqual(
                {"input": 300, "output": 30, "total": 330, "cached": 240, "reasoning": 3},
                payload["primary"],
            )
            self.assertEqual(
                {"input": 200, "output": 20, "total": 220, "cached": 190, "reasoning": 2},
                payload["run"],
            )
            self.assertEqual(payload["run"], payload["run_primary"])
            self.assertEqual(
                [{
                    "id": "coordinator",
                    "usage": {"input": 340, "output": 32, "total": 372, "cached": 240, "reasoning": 3},
                }],
                payload["agents"],
            )


async def _first_stream_chunk(response: object) -> str:
    """Return only the first SSE chunk so a running stream can be inspected.

    Args:
        response: Streaming response whose body iterator emits one frame.

    Returns:
        The first decoded chunk, or an empty string for an empty stream.
    """
    async for chunk in response.body_iterator:  # type: ignore[attr-defined]
        return chunk.decode("utf-8") if isinstance(chunk, bytes) else str(chunk)
    return ""


class GraphEventStreamTests(unittest.TestCase):
    """The run-graph SSE route must emit spec-framed real newlines.

    A regression returned literal backslash-n sequences, so browsers never
    dispatched any ``message`` event and live runs silently stopped updating.
    """

    def _core_with_completed_attempt(self, root: Path) -> AngelusCore:
        """Build one Session whose terminal attempt has durable journal facts."""
        (root / "project").mkdir()
        core = AngelusCore(state_root=root / "state")
        core.session_service.create("demo", "Demo", root / "project")
        session = core.sessions.get("demo")
        def record(attempt):
            attempt.journal.append('agent:failed',{'error':'bad schema'},agent='worker',message='bad schema')
        attempt=session.execution.start(lambda _control:None,before_start=record)
        self.assertTrue(session.execution.wait(2))
        return core

    def test_graph_events_sse_frames_use_real_newlines(self) -> None:
        """Raw HTTP bytes are id/data frames separated by real blank lines."""
        with TemporaryDirectory() as directory:
            core = self._core_with_completed_attempt(Path(directory))
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                response = client.get("/api/sessions/demo/graph/events?cursor=0")
            self.assertEqual(200, response.status_code)
            self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
            body = response.content
            self.assertEqual(body.count(b"\\n"), 0, "literal backslash-n leaked into the stream")
            self.assertIn(b"\n", body)
            frames = [frame for frame in body.decode("utf-8").split("\n\n") if frame]
            self.assertEqual(3, len(frames))
            for index, frame in enumerate(frames, start=1):
                lines = frame.split("\n")
                self.assertEqual(f"id: {index}", lines[0])
                self.assertTrue(lines[1].startswith("data: "))
                payload = json.loads(lines[1][len("data: "):])
                self.assertEqual("angelus.run-graph-event", payload["kind"])
                self.assertEqual(index, payload["sequence"])

    def test_keep_alive_frame_uses_real_newlines_while_running(self) -> None:
        """An idle poll while the attempt runs emits a real newline keep-alive."""
        status = SimpleNamespace(execution_id="run-1", state="running")
        service = SimpleNamespace(
            graph_events=lambda *_args, **_kwargs: {
                "events": [], "next_cursor": 0, "has_more": False, "execution_id": "run-1"},
            ephemeral_cursor=lambda _session_id: 0,
        )
        core = SimpleNamespace(
            execution_service=SimpleNamespace(status=lambda _session_id: status),
            console_service=service)
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(angelus_core=core)))
        with patch.object(session_console, "_service", lambda _request: service):
            response = session_console.graph_events("demo", request, cursor=0, last_event_id=None)
            chunk = asyncio.run(_first_stream_chunk(response))
        self.assertEqual(": keep-alive\n\n", chunk)

    def test_events_stream_initializes_ephemeral_cursor_before_live_poll(self) -> None:
        """A running stream with no durable events must not raise UnboundLocalError."""
        status = SimpleNamespace(execution_id="run-1", state="running")
        service = SimpleNamespace(
            events=lambda *_args, **_kwargs: {"events": []},
            ephemeral_cursor=lambda _session_id: 0,
            ephemeral_events=lambda _session_id, _cursor: {"events": []},
        )
        core = SimpleNamespace(
            execution_service=SimpleNamespace(status=lambda _session_id: status),
            console_service=service,
        )
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(angelus_core=core)))
        with patch.object(session_console, "_service", lambda _request: service):
            response = session_console.events_stream("demo", request, cursor=0, last_event_id=None)
            chunk = asyncio.run(_first_stream_chunk(response))
        self.assertEqual(": keep-alive\n\n", chunk)



class _FakeAttempt:
    """Minimal attempt façade exposing a real append-only journal."""

    def __init__(self, journal: ExecutionJournal) -> None:
        self.journal = journal
        self.execution_id = journal.execution_id


class _FakeExecution:
    """Minimal execution façade retaining the current attempt."""

    def __init__(self, attempt: _FakeAttempt) -> None:
        self.attempt = attempt


class _FakeSession:
    """Minimal session façade exposing only the execution attempt."""

    def __init__(self, attempt: _FakeAttempt) -> None:
        self.execution = _FakeExecution(attempt)


class _FakeCore:
    """Minimal composition root whose session lookup returns one fake."""

    def __init__(self, session: _FakeSession) -> None:
        self.sessions = SimpleNamespace(get=lambda _session_id: session)


class JournalProjectionCacheTests(unittest.TestCase):
    """Per-request projections must read only the un-consumed journal tail."""

    def _service(self, root: Path) -> tuple[ConsoleProjectionService, ExecutionJournal]:
        journal = ExecutionJournal(root / "executions" / "run-1" / "execution.events.ndjson", "run-1")
        service = ConsoleProjectionService(_FakeCore(_FakeSession(_FakeAttempt(journal))))
        return service, journal

    def test_steering_projection_reads_only_appended_journal_bytes(self) -> None:
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append(
                "agent:control",
                {"action": "steer", "agent_id": "all", "steer_id": "steer-1", "target_agents": ["worker"]},
                message="first",
            )
            journal.append("agent:steer_applied", {"steer_ids": ["steer-1"]}, agent="worker")
            first = service.steering("demo")
            self.assertEqual(["steer-1"], [record["id"] for record in first])
            self.assertEqual(["worker"], first[0]["applied_agents"])

            original=journal.events
            def _forbidden_transcript(*,after=0,**options):
                self.assertGreater(after,0)
                return original(after=after,**options)

            journal.events = _forbidden_transcript  # type: ignore[assignment]
            journal.append(
                "agent:control",
                {"action": "steer", "agent_id": "coordinator", "steer_id": "steer-2", "target_agents": ["coordinator"]},
                message="second",
            )
            journal.append("agent:steer_applied", {"steer_ids": ["steer-2"]}, agent="coordinator")
            second = service.steering("demo")
            self.assertEqual(["steer-1", "steer-2"], [record["id"] for record in second])
            self.assertEqual(["coordinator"], second[1]["applied_agents"])
            self.assertEqual(["steer-2"], [record["id"] for record in service.steering("demo", "coordinator")])

    def test_steering_cache_observes_new_execution_identity(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory))
            journal.append('agent:control',{'action':'steer','agent_id':'all','steer_id':'old','target_agents':['worker']},message='old')
            self.assertEqual(['old'],[record['id'] for record in service.steering('demo')])
            replacement=ExecutionJournal(Path(directory)/'executions'/'run-2'/'execution.events.ndjson','run-2')
            replacement.append('agent:control',{'action':'steer','agent_id':'all','steer_id':'new','target_agents':['worker']},message='new')
            service._session('demo').execution.attempt=_FakeAttempt(replacement)
            self.assertEqual(['new'],[record['id'] for record in service.steering('demo')])

    def test_events_page_streams_from_cursor_with_bounded_lookahead(self) -> None:
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            for index in range(5):
                journal.append("agent:activity", {"index": index}, agent="worker", message=str(index))
            attempt = service._session("demo").execution.attempt
            consumed: list[dict[str, object]] = []
            original=attempt.journal.store.events
            def counting_events(*args,**kwargs):
                values=original(*args,**kwargs);consumed.extend(values);return values
            attempt.journal.store.events=counting_events
            first = service.events("demo", cursor=0, limit=2)
            self.assertEqual([0, 1], [event["data"]["index"] for event in first["events"]])
            self.assertTrue(first["has_more"])
            self.assertEqual(2, first["next_cursor"])
            # Two results plus a single look-ahead prove the whole journal is
            # never materialized for one bounded page.
            self.assertEqual(3, len(consumed))
            second = service.events("demo", cursor=first["next_cursor"], limit=2)
            self.assertEqual([2, 3], [event["data"]["index"] for event in second["events"]])
            self.assertTrue(second["has_more"])
            third = service.events("demo", cursor=second["next_cursor"], limit=2)
            self.assertEqual([4], [event["data"]["index"] for event in third["events"]])
            self.assertFalse(third["has_more"])
            self.assertIsNone(third["next_cursor"])

    def test_events_strip_legacy_remote_request_bodies(self) -> None:
        """A legacy journal body is reduced to its content-free index on read."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("agent:remote_request", {
                "round": 1,
                "request": {
                    "request_id": "req-legacy", "round": 1, "model": "legacy-model",
                    "stream": False, "temperature": 0.1, "max_tokens": 256,
                    "messages": [{"role": "user", "content": "SECRET PROMPT",
                                  "record_id": "entity:secret"}],
                    "tools": [{"name": "danger", "description": "SECRET TOOL SCHEMA",
                               "parameters": {"type": "object"}}],
                    "base_url": "https://secret.example/v1",
                },
            }, agent="coordinator", message="Remote request prepared for round 1")

            payload = service.events("demo")
            event = payload["events"][0]
            self.assertEqual("agent:remote_request", event["type"])
            # Only whitelisted, content-free index keys survive the projection.
            self.assertEqual(
                {"round": 1, "request": {
                    "request_id": "req-legacy", "round": 1, "model": "legacy-model",
                    "stream": False, "temperature": 0.1, "max_tokens": 256}},
                event["data"],
            )
            self.assertNotIn("messages", event["data"]["request"])
            self.assertNotIn("tools", event["data"]["request"])
            serialized = json.dumps(payload, ensure_ascii=False, default=str)
            self.assertNotIn("SECRET PROMPT", serialized)
            self.assertNotIn("SECRET TOOL SCHEMA", serialized)
            self.assertNotIn("secret.example", serialized)

    def test_events_leave_non_request_events_intact(self) -> None:
        """Sanitizing remote requests must not rewrite other journal facts."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("agent:activity", {"index": 7, "detail": "kept"}, agent="worker")
            event = service.events("demo")["events"][0]
            self.assertEqual({"index": 7, "detail": "kept"}, event["data"])

    def test_events_surface_terminal_failure_reason(self) -> None:
        """A failed run must expose its real reason, not one bare phrase."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("execution_started", {"message": "original request"})
            journal.append("execution_failed", {"error": "RuntimeError: model returned no content"})
            terminal = next(event for event in service.events("demo")["events"] if event["event"] == "error")
            self.assertEqual("RuntimeError: model returned no content", terminal["message"])
            self.assertEqual("RuntimeError: model returned no content", terminal["data"]["error"])

    def test_events_keep_generic_phrase_when_failure_has_no_reason(self) -> None:
        """A reason-less terminal fact still falls back to the generic phrase."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("execution_failed", {})
            terminal = next(event for event in service.events("demo")["events"] if event["event"] == "error")
            self.assertEqual("\u8fd0\u884c\u5931\u8d25\u3002", terminal["message"])

    def test_events_classify_plan_and_graph_sources_for_frontend_reloads(self) -> None:
        """Plan mutations must carry source=="plan" so the panel auto-reloads."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("plan:set", {"agent": "coordinator", "goal": "g", "tasks": 2})
            journal.append("plan:upsert", {"id": "t1", "status": "doing", "title": "T1"})
            journal.append("plan:status", {"agent": "worker", "task_id": "t1", "status": "done"})
            journal.append("task:reported", {"task_id": "t1", "status": "done"})
            journal.append("dynamic:node", {"node": "worker"})
            journal.append("agent:activity", {"index": 0})

            events = service.events("demo")["events"]
            by_type = {event["type"]: event["source"] for event in events}
            # Every ``plan:*`` mutation is classified as a plan mutation so the
            # frontend's scheduleGraphPlanReload fires even though the type
            # never contains the ``task:`` token.
            self.assertEqual("plan", by_type["plan:set"])
            self.assertEqual("plan", by_type["plan:upsert"])
            self.assertEqual("plan", by_type["plan:status"])
            # Run-graph and task facts keep the graph bucket.
            self.assertEqual("graph", by_type["task:reported"])
            self.assertEqual("graph", by_type["dynamic:node"])
            # Unrelated lifecycle facts stay unclassified.
            self.assertEqual("", by_type["agent:activity"])

    def test_events_reduce_llm_request_to_a_content_free_index(self) -> None:
        """A live llm_request keeps only round/sampling/backend/tool names."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("agent:llm_request", {
                "round": 2,
                "message": "SECRET USER MESSAGE",
                "msg": "SECRET FIRST MESSAGE",
                "system_prompt": "SECRET SYSTEM PROMPT",
                "temperature": 0.4,
                "max_tokens": 4096,
                "backend": {"name": "test", "provider": "openai", "model": "test-model",
                            "base_url": "https://secret.example/v1", "api_key": "sk-secret"},
                "tools": [{"name": "plan_read", "description": "SECRET TOOL SCHEMA"}],
            }, agent="coordinator", message="LLM request round 2")

            payload = service.events("demo")
            event = payload["events"][0]
            self.assertEqual("agent:llm_request", event["type"])
            # Only content-free index fields survive; the trace renders events
            # verbatim, so the raw prompt/message/tool body must never leak.
            self.assertEqual(
                {"round": 2, "temperature": 0.4, "max_tokens": 4096,
                 "backend": {"name": "test", "provider": "openai", "model": "test-model"},
                 "tool_names": ["plan_read"]},
                event["data"],
            )
            serialized = json.dumps(payload, ensure_ascii=False, default=str)
            for secret in ("SECRET USER MESSAGE", "SECRET FIRST MESSAGE",
                           "SECRET SYSTEM PROMPT", "SECRET TOOL SCHEMA",
                           "secret.example", "sk-secret"):
                self.assertNotIn(secret, serialized)


    def test_events_strip_new_format_request_content(self) -> None:
        """A new-format ``request_content`` sibling never reaches the trace page."""
        with TemporaryDirectory() as directory:
            service, journal = self._service(Path(directory))
            journal.append("agent:remote_request", {
                "round": 1,
                "request": {"request_id": "req-new", "round": 1, "model": "test-model",
                            "stream": False, "temperature": 0.2, "max_tokens": 512},
                "request_content": {
                    "round": 1, "model": "test-model", "omitted_messages": 3,
                    "messages": [{"role": "user", "content": "SECRET REQUEST BODY",
                                  "characters": 19, "truncated": False}],
                },
            }, agent="coordinator", message="Remote request prepared for round 1")

            payload = service.events("demo")
            event = payload["events"][0]
            self.assertEqual("agent:remote_request", event["type"])
            # Only the content-free index sibling survives; request_content is
            # dropped so the trace can never re-serialize a request body.
            self.assertEqual(
                {"round": 1, "request": {"request_id": "req-new", "round": 1,
                                         "model": "test-model", "stream": False,
                                         "temperature": 0.2, "max_tokens": 512}},
                event["data"],
            )
            self.assertNotIn("request_content", event["data"])
            self.assertNotIn("messages", event["data"]["request"])
            serialized = json.dumps(payload, ensure_ascii=False, default=str)
            self.assertNotIn("SECRET REQUEST BODY", serialized)


class _LedgerSession:
    """Minimal Session façade carrying one attempt plus persisted role metadata."""

    def __init__(self, attempt: _FakeAttempt) -> None:
        self.execution = SimpleNamespace(attempt=attempt)
        self.swarm = SimpleNamespace(get_agent=lambda _name: None)
        self.console = SimpleNamespace(blueprint=lambda: SimpleNamespace(workers=["worker"]))


class _LedgerCore:
    """Minimal composition root exposing one durable Session lookup."""

    def __init__(self, session: _LedgerSession) -> None:
        self.sessions = SimpleNamespace(get=lambda _session_id: session)


class CallLedgerProjectionTests(unittest.TestCase):
    """Normalized lists are light; request/output/tool bodies load on selection."""
    def _service(self,root):
        journal=ExecutionJournal(root/'executions'/'run-1'/'execution.events.ndjson','run-1')
        return ConsoleProjectionService(_LedgerCore(_LedgerSession(_FakeAttempt(journal)))),journal

    def test_calls_project_attempts_usage_and_internal_entries(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory));ids=dispatch(journal)
            journal.append('agent:model_response',{**ids,'assistant_content':'answer','usage':{'input':100,'output':20,'total':120}},agent='coordinator')
            usage(journal,ids,{'input':100,'output':20,'total':120})
            internal=dispatch(journal,'internal',internal=True);usage(journal,internal,{'input':10,'output':5,'total':15},internal=True)
            worker=dispatch(journal,'worker',agent='worker')
            payload=service.calls('demo','coordinator').as_wire()
            self.assertEqual(2,payload['stats']['total']);self.assertEqual(135,payload['stats']['usage']['total'])
            self.assertEqual(['primary','internal'],[c['kind'] for c in payload['calls']])
            self.assertEqual(1,service.calls('demo','worker').stats.total)
            self.assertFalse(any(c['agent']=='worker' for c in payload['calls']))
            self.assertNotIn('sequence',payload['calls'][0])

    def test_list_does_not_read_request_or_output_bodies(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory));ids=dispatch(journal)
            original=journal.store.get
            def read(db,identity):
                row=db.execute('SELECT media_type FROM content_blocks WHERE content_id=?',(identity,)).fetchone() if identity else None
                if row and row[0].startswith('text/'):raise AssertionError('list read output')
                return original(db,identity)
            journal.append('agent:model_response',{**ids,'assistant_content':'x'*300000},agent='coordinator')
            with patch.object(journal.store,'get',side_effect=read):
                record=service.calls('demo','coordinator').calls[0]
            self.assertIsNone(record.assistant_content);self.assertEqual([],record.request_messages)

    def test_window_stats_and_clamping(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory))
            for index in range(1,6):dispatch(journal,str(index),round=index)
            payload=service.calls('demo','coordinator',2)
            self.assertEqual([4,5],[r.round for r in payload.calls]);self.assertEqual(5,payload.stats.total);self.assertTrue(payload.has_more)
            self.assertEqual(1,len(service.calls('demo','coordinator',0).calls))

    def test_calls_use_entities_without_replaying_journal(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory));dispatch(journal)
            with patch.object(journal,'events',side_effect=AssertionError('full replay')):
                self.assertEqual(1,service.calls('demo','coordinator').stats.total)
                dispatch(journal,'2',round=2)
                self.assertEqual(2,service.calls('demo','coordinator').stats.total)

    def test_caller_mutation_does_not_change_persisted_calls(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory));ids=dispatch(journal);usage(journal,ids,{'total':3})
            first=service.calls('demo','coordinator').as_wire();first['calls'][0]['usage']['total']=999
            self.assertEqual(3,service.calls('demo','coordinator').stats.usage.total)

    def test_detail_and_complete_request_are_not_truncated(self):
        with TemporaryDirectory() as directory:
            service,journal=self._service(Path(directory))
            request={'model':'m','messages':[{'role':'user','content':'x'*250000}],'tools':[]}
            ids=dispatch(journal,request=request)
            full=journal.store.request(ids['trace_attempt_id'])
            self.assertEqual(request,full['request']);self.assertEqual('complete',full['completeness'])
            from angelus.modules.console_module.projection_service.trace_calls import call_detail
            detail=call_detail(service,journal.store,ids['trace_call_id'])
            self.assertTrue(detail['request_messages'][0]['truncated'])
            self.assertEqual(250000,detail['request_messages'][0]['characters'])


@unittest.skip("legacy static frontend retired; React/Tauri frontend is canonical")
class FrontendContextLoadTests(unittest.TestCase):
    """Static guards for the payload and lazy-tab frontend regressions."""

    def _read(self, relative: str) -> str:
        root = Path(__file__).resolve().parents[1]
        return (root / relative).read_text(encoding="utf-8")

    def test_initial_message_page_is_bounded_below_server_cap(self) -> None:
        app = self._read("frontend/static/app.js")
        self.assertIn("MESSAGES_PAGE_SIZE = 60", app)
        messages_line = next(line for line in app.splitlines() if line.startswith("function messagesUrl"))
        self.assertIn("limit=MESSAGES_PAGE_SIZE", messages_line)
        self.assertNotIn('"200"', messages_line)

    def test_context_dialog_tabs_hydrate_lazily(self) -> None:
        app = self._read("frontend/static/app.js")
        self.assertIn("const contextDialogLoaded = new Set();", app)
        self.assertIn("function ensureContextDialogTab(tab)", app)
        opener = app.split("async function openAgentContextInspector", 1)[1].split("\nfunction ", 1)[0]
        self.assertNotIn("Promise.allSettled", opener)
        self.assertIn('ensureContextDialogTab("graph")', opener)
        self.assertEqual(1, opener.count("ensureContextDialogTab("))
        tab_handler = next(line for line in app.splitlines() if "data-context-dialog-tab" in line and "addEventListener" in line)
        self.assertIn("ensureContextDialogTab(tab)", tab_handler)

    def test_per_round_tool_chips_render_in_the_calls_tab_only(self) -> None:
        app = self._read("frontend/static/app.js")
        # Per-round tool *names* render as chips inside the call ledger.
        self.assertIn("function toolNameChips(names)", app)
        self.assertIn('class="tool-chips"', app)
        self.assertIn('class="tool-chip"', app)
        self.assertIn("toolNameChips(record.tool_names)", app)
        # Per-round input/output content is rendered in the same ledger.
        self.assertIn("function callContentBlock(label, preview)", app)
        self.assertIn("function callRoundContent(record)", app)
        self.assertIn("record.tool_calls", app)
        self.assertIn("record.tool_results", app)
        self.assertIn("function renderCallRequestConfig(config)", app)
        self.assertIn('$("context-calls-available").hidden=!availableTools.length', app)
        self.assertIn('colspan="12"', app)
        # The agent-visible tool registry is projected names-only as well.
        self.assertIn('$("context-calls-available").innerHTML', app)
        self.assertIn("agent 可见哪些 tool", app)
        # app.js drives the ledger, never the main chat payload renderer.
        self.assertNotIn("tool.arguments", app)
        self.assertNotIn("tool.result", app)
        # The 调用 tab carries the request-config host and the per-round headers.
        html = self._read("frontend/templates/index.html")
        self.assertIn('id="context-calls-request"', html)
        self.assertIn('id="context-calls-available"', html)
        self.assertIn("本轮用了哪些 tool", html)
        self.assertIn("本轮输入/输出", html)
        # The main chat renders its own full-payload tool block again.
        chat_view = self._read("frontend/static/components/chat-view.js")
        for restored in (
            "renderTools",
            "renderToolPayload",
            "decodeJson",
            "renderJson",
            "tool.arguments",
            "tool.result",
            "tool-calls",
        ):
            self.assertIn(restored, chat_view)

    def test_chat_view_renders_tool_payloads(self) -> None:
        chat_view = self._read("frontend/static/components/chat-view.js")
        # Full-payload renderers are restored after the names-only regression.
        for restored in (
            "renderTools",
            "renderToolPayload",
            "decodeJson",
            "renderJson",
        ):
            self.assertIn(restored, chat_view)
        # Tool arguments and results reach the chat DOM again.
        self.assertIn("tool.arguments", chat_view)
        self.assertIn("tool.result", chat_view)
        self.assertIn("tool-calls", chat_view)

    def test_chat_view_cache_buster_is_bumped(self) -> None:
        app = self._read("frontend/static/app.js")
        self.assertIn("chat-view.js?v=native-vision-5", app)
        self.assertNotIn("chat-view.js?v=native-vision-4", app)
        self.assertNotIn("chat-view.js?v=native-vision-3", app)

    def test_static_cache_buster_is_bumped(self) -> None:
        html = self._read("frontend/templates/index.html")
        self.assertIn("/static/app.js?v=external-hub-10", html)
        self.assertNotIn("/static/app.js?v=external-hub-9", html)
        self.assertIn("/static/app.css?v=workbench-86", html)
        self.assertNotIn("/static/app.css?v=workbench-85", html)

    def test_plan_mutations_trigger_a_plan_reload(self) -> None:
        """``plan:*`` lifecycle facts must schedule the debounced plan reload.

        The backend's plan mutations are journaled as ``plan:set`` /
        ``plan:upsert`` / ``plan:status``; none contains the ``task:`` token, so
        the reload condition must also match a ``plan:`` prefix (or the emitted
        ``source === "plan"``).
        """
        app = self._read("frontend/static/app.js")
        reload_line = next(
            line for line in app.splitlines()
            if "scheduleGraphPlanReload()" in line
            and 'startsWith("plan:")' in line)
        self.assertIn('event.source === "plan"', reload_line)
        self.assertIn('event.type.startsWith("plan:")', reload_line)

    def test_legacy_chat_handler_also_reloads_on_plan_mutations(self) -> None:
        """The legacy chat.js handler must mirror the plan-prefix guard."""
        chat = self._read("frontend/static/chat.js")
        condition_line = next(
            line for line in chat.splitlines()
            if 'startsWith("plan:")' in line
            and "onGraphChange" not in line)
        # The guard sits on the line immediately preceding the reload call.
        self.assertIn('event.type.startsWith("plan:")', condition_line)
        self.assertIn('event.source === "graph"', condition_line)

    def test_round_content_renders_readable_request_messages(self) -> None:
        """The per-round input block renders the literal model:/messages: layout."""
        app = self._read("frontend/static/app.js")
        self.assertIn("function readableRequestMessages(model, messages, omitted)", app)
        self.assertIn("record.request_messages", app)
        self.assertIn('`model: ${model||"未记录"}`', app)
        self.assertIn('`messages:`', app)
        self.assertIn("role: ${role} / content: ${content}", app)
        # The projector emits the capped preview under ``text`` (not the
        # leak-prone ``content`` key), so the renderer must read ``text`` or
        # every per-round input would render empty.
        self.assertIn("decodePromptText(message?.text??", app)
        self.assertNotIn("decodePromptText(message?.content??", app)
        # The input block prefers the per-round window and only falls back to
        # the legacy single input_message when no window was projected.
        self.assertIn('callContentBlock("输入",record.input_message)', app)

    def test_calls_tab_is_wired_to_the_journal_ledger(self) -> None:
        html = self._read("frontend/templates/index.html")
        self.assertIn('data-context-dialog-tab="calls"', html)
        self.assertIn('id="context-panel-calls"', html)
        app = self._read("frontend/static/app.js")
        self.assertIn("function renderCalls(payload)", app)
        self.assertIn("async function loadCalls(agentId)", app)
        self.assertIn('else if(tab==="calls") loadCalls(agentId)', app)
        self.assertIn('calls:{title:"调用"', app)
        self.assertIn("refreshOpenContextCalls", app)
        self.assertIn('$("context-panel-calls").hidden=chrome.selected!=="calls"', app)


if __name__ == "__main__":
    unittest.main()
