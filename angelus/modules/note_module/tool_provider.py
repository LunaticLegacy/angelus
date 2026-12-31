"""Agent tools for editable Agent, Session, Project and Global notes."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from llmfetcher import Tool, ToolParameter, ToolSchema

from ..tool_module import ToolCategory, ToolDefinition, ToolPolicy
from ..tool_module.tool_registry import ToolProviderRegistration
from .store import NoteError, NoteStore

if TYPE_CHECKING:
    from ...core import AngelusCore


class NoteToolProvider:
    """Publish note CRUD and pin tools bound to the caller's own scopes."""

    def __init__(self, core: "AngelusCore") -> None:
        """Retain the composition root owning project access and workspaces."""
        self.core = core

    def _session_id(self, session: object) -> str:
        """Return the live Session identity owning this materialization."""
        return session.execution.session_id if session.execution is not None else ""

    def _store(self, session: object, agent: str) -> NoteStore:
        """Bind note storage; project scope follows Session ownership only."""
        session_id = self._session_id(session)
        workspace = self.core.workspaces.get(session_id)
        project_root = self.core.project_access.notes_root(session_id)
        return NoteStore(workspace.state_path, self.core.state_root / "global",
         agent_name=agent, project_root=project_root)

    def materialize(self, session: object, policy: ToolPolicy, role: str, agent_name: str | None = None) -> list[Tool]:
        """Return the permitted note tools for one Agent."""
        if not policy.allows("notes", "note_list"):
            return []
        agent = agent_name or role
        session_id = self._session_id(session)
        access = self.core.project_access
        schema = lambda *properties: ToolSchema(properties=list(properties))

        def current_store() -> NoteStore:
            """Resolve storage on every call so ownership changes take effect live."""
            return self._store(session, agent)
        scope = ToolParameter("scope", description="agent, session, project or global")
        note_id = ToolParameter("note_id", required=False)
        revision = ToolParameter("revision", type="integer", required=False)

        def authorize(scope: str, *, write: bool = False) -> None:
            """Require the project's explicit Global grant for Global notes.

            Project scope is bounded by Session ownership resolved in the store;
            Agent and Session scopes stay inside the caller's own directories.
            """
            if scope != "global":
                return
            allowed = access.can_write_global(session_id) if write else access.can_read_global(session_id)
            if not allowed:
                raise NoteError("Global notes are not authorized for this project")

        def encode(value: Any) -> str:
            """Serialize notes or pin references for tool output."""
            if isinstance(value, list):
                return json.dumps([item.as_dict() if hasattr(item, "as_dict") else list(item) for item in value], ensure_ascii=False)
            return json.dumps(value.as_dict(), ensure_ascii=False)
        def encode_write(operation: str, scope: str, note: Any) -> str:
            """Avoid returning existing Global content to a write-only Agent."""
            if scope == "global" and not access.can_read_global(session_id):
                return json.dumps({
                    "operation": operation,
                    "note_id": note.note_id,
                    "scope": note.scope,
                    "status": note.status,
                    "revision": note.revision,
                }, ensure_ascii=False)
            return encode(note)
        def list_notes(scope: str = "session") -> str:
            authorize(scope)
            return encode(current_store().list(scope))
        def search(scope: str, query: str) -> str:
            authorize(scope)
            return encode(current_store().search(scope, query))
        def read(scope: str, note_id: str) -> str:
            authorize(scope)
            return encode(current_store().read(scope, note_id))
        def create(scope: str, title: str, content: str, tags: list[str] | None = None) -> str:
            authorize(scope, write=True)
            note = current_store().create(scope, title, content, tags or [])
            return encode_write("create", scope, note)
        def update(scope: str, note_id: str, title: str | None = None, content: str | None = None, tags: list[str] | None = None, revision: int | None = None) -> str:
            authorize(scope, write=True)
            note = current_store().update(scope, note_id, title=title, content=content, tags=tags, revision=revision)
            return encode_write("update", scope, note)
        def delete(scope: str, note_id: str, revision: int | None = None) -> str:
            authorize(scope, write=True)
            note = current_store().delete(scope, note_id, revision)
            return encode_write("delete", scope, note)
        def pin(scope: str, note_id: str) -> str:
            authorize(scope)
            return encode(current_store().pin(agent, scope, note_id))
        def unpin(scope: str, note_id: str) -> str:
            return encode(current_store().unpin(agent, scope, note_id))
        definitions = [
            ("note_list", list_notes, schema(scope)),
            ("note_search", search, schema(scope, ToolParameter("query"))),
            ("note_read", read, schema(scope, note_id)),
            ("note_create", create, schema(scope, ToolParameter("title"), ToolParameter("content"), ToolParameter("tags", type="array", required=False))),
            ("note_update", update, schema(scope, ToolParameter("note_id"), ToolParameter("title", required=False), ToolParameter("content", required=False), ToolParameter("tags", type="array", required=False), revision)),
            ("note_delete", delete, schema(scope, note_id, revision)),
            ("note_pin", pin, schema(scope, note_id)),
            ("note_unpin", unpin, schema(scope, note_id)),
        ]
        return [Tool(name, "Manage durable Agent notes.", tool_schema, handler) for name, handler, tool_schema in definitions if policy.allows("notes", name)]


def note_tool_registration(core: "AngelusCore") -> ToolProviderRegistration:
    """Register the note capability and its Agent tool definitions."""
    names = ("note_list", "note_search", "note_read", "note_create", "note_update", "note_delete", "note_pin", "note_unpin")
    titles = {
        "note_list": "列出笔记", "note_search": "搜索笔记", "note_read": "读取笔记",
        "note_create": "创建笔记", "note_update": "更新笔记", "note_delete": "删除笔记",
        "note_pin": "固定笔记", "note_unpin": "取消固定笔记",
    }
    return ToolProviderRegistration(
        "notes",
        NoteToolProvider(core),
        (ToolCategory("notes", "笔记", "Agent 可维护的 Agent、Session、项目组与 Global 笔记。"),),
        tuple(ToolDefinition(name, "notes", titles[name], "读取、修改或固定 Agent 笔记。", "notes", frozenset({"coordinator", "worker"})) for name in names),
    )
