"""ToolRegistry provider for explicit cross-Session retrieval."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from llmfetcher import Tool, ToolParameter, ToolSchema

from ..tool_module import ToolCategory, ToolDefinition, ToolPolicy
from ..tool_module.tool_registry import ToolProviderRegistration
from ..workspace_module import ProjectAccessError
from .store import SessionMemoryError, SessionMemoryStore

if TYPE_CHECKING:
    from ...core import AngelusCore


class SessionMemoryToolProvider:
    def __init__(self, core: "AngelusCore") -> None:
        self._core = core
        self._store = SessionMemoryStore(
            core.state_root,
            lambda session_id: core.workspaces.get(session_id).project_path,
        )

    def materialize(self, session: object, policy: ToolPolicy, role: str, agent_name: str | None = None) -> list[Tool]:
        session_id = session.execution.session_id if session.execution is not None else ""
        profile = self._core.run_profiles.effective(session_id)
        grants = {
            "search": set(profile["session_memory_search_sessions"]), "read": set(profile["session_memory_read_sessions"]),
            "artifact_search": set(profile["session_artifact_search_sessions"]), "artifact_open": set(profile["session_artifact_open_sessions"]),
        }
        schema = lambda *p: ToolSchema(properties=list(p))
        tools: list[Tool] = []
        def allowed(kind: str, source: str) -> None:
            if source not in grants[kind]:
                raise SessionMemoryError("session is not authorized for this operation")
            try:
                self._core.project_access.assert_same_project(session_id, source)
            except (ProjectAccessError, KeyError) as exc:
                raise SessionMemoryError("target session is outside the current project") from exc

        def project_sources(kind: str) -> list[str]:
            """Return only granted sources that share the caller's project boundary."""
            sources: list[str] = []
            for source in sorted(grants[kind]):
                try:
                    self._core.project_access.assert_same_project(session_id, source)
                except (ProjectAccessError, KeyError):
                    continue
                sources.append(source)
            return sources

        def search(query: str, session_ids: list[str] | None = None, include_attachments: bool = False, include_handoffs: bool = True) -> str:
            results: list[dict[str, Any]] = []; needle = query.casefold()
            for source in (session_ids if session_ids is not None else project_sources("search")):
                allowed("search", source); manifest = self._store.snapshot(source)
                results.extend({**{k: item.get(k) for k in ("evidence_id", "kind", "agent", "timeline", "summary")}, "session_id": source, "generation": manifest["generation"]} for item in manifest["evidence"] if needle in (item["summary"] + "\n" + item["body"]).casefold() and (include_handoffs or item["kind"] != "handoff"))
                if include_attachments: results.extend({**{k: v for k, v in item.items() if k != "relative_path"}, "session_id": source, "generation": manifest["generation"]} for item in manifest["artifacts"] if needle in item["logical_name"].casefold())
            return json.dumps({"results": results[:100]}, ensure_ascii=False)
        def read(session_id: str, evidence_ids: list[str]) -> str:
            allowed("read", session_id); manifest = self._store.snapshot(session_id); wanted = set(evidence_ids)
            return json.dumps({"session_id": session_id, "generation": manifest["generation"], "evidence": [x for x in manifest["evidence"] if x["evidence_id"] in wanted]}, ensure_ascii=False)
        def search_artifacts(session_id: str, query: str) -> str:
            allowed("artifact_search", session_id); manifest = self._store.snapshot(session_id); needle = query.casefold()
            return json.dumps({"session_id": session_id, "generation": manifest["generation"], "results": [{k:v for k,v in x.items() if k != "relative_path"} for x in manifest["artifacts"] if needle in x["logical_name"].casefold()]}, ensure_ascii=False)
        def open_artifact(session_id: str, artifact_id: str) -> str:
            allowed("artifact_open", session_id); return json.dumps(self._store.copy_artifact(session_id, artifact_id, session.execution.session_id), ensure_ascii=False)
        def create_handoff(handoff: dict[str, Any]) -> str: return json.dumps(self._store.create_handoff(session_id, handoff), ensure_ascii=False)
        def read_handoff(session_id: str, handoff_id: str) -> str:
            allowed("read", session_id); return json.dumps(self._store.read_handoff(session_id, handoff_id), ensure_ascii=False)
        definitions = [
            ("search_session_memory", search, schema(ToolParameter("query"), ToolParameter("session_ids", type="array", required=False), ToolParameter("include_attachments", type="boolean", required=False, default=False), ToolParameter("include_handoffs", type="boolean", required=False, default=True))),
            ("read_session_memory", read, schema(ToolParameter("session_id"), ToolParameter("evidence_ids", type="array"))),
            ("search_session_artifacts", search_artifacts, schema(ToolParameter("session_id"), ToolParameter("query"))),
            ("open_session_artifact", open_artifact, schema(ToolParameter("session_id"), ToolParameter("artifact_id"))),
            ("create_session_handoff", create_handoff, schema(ToolParameter("handoff", type="object"))),
            ("read_session_handoff", read_handoff, schema(ToolParameter("session_id"), ToolParameter("handoff_id"))),
        ]
        for name, handler, tool_schema in definitions:
            if policy.allows("session_memory", name): tools.append(Tool(name, "Explicitly authorized cross-Session memory operation.", tool_schema, handler))
        return tools


def session_memory_tool_registration(core: "AngelusCore") -> ToolProviderRegistration:
    titles = {
        "search_session_memory": "搜索记忆",
        "read_session_memory": "读取记忆",
        "search_session_artifacts": "搜索附件",
        "open_session_artifact": "取用附件",
        "create_session_handoff": "创建交接",
        "read_session_handoff": "读取交接",
    }
    descriptions = {
        "search_session_memory": "在其他会话的已归档记忆中检索证据；可附带附件与交接。",
        "read_session_memory": "按证据 ID 读取指定会话的记忆条目。",
        "search_session_artifacts": "按名称检索指定会话的附件清单。",
        "open_session_artifact": "把指定会话的附件复制到当前会话。",
        "create_session_handoff": "为后续会话写入一份结构化交接记录。",
        "read_session_handoff": "按 ID 读取指定会话的交接记录。",
    }
    return ToolProviderRegistration("session_memory", SessionMemoryToolProvider(core),
        (ToolCategory("session_memory", "跨对话记忆", "显式授权的会话快照、交接与只读附件访问。"),),
        tuple(ToolDefinition(name, "session_memory", titles[name], descriptions[name], "session_memory", frozenset({"coordinator", "worker"})) for name in titles))
