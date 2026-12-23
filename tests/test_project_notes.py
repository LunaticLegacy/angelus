"""Project note scope, four-layer index policy and Global note authorization."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from llmfetcher.context_handlers import ContextSnapshot

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.context_module import ContextProviderRequest
from angelus.modules.note_module.context_provider import NoteContextFactory
from angelus.modules.note_module.policy import NoteIndexPolicy
from angelus.modules.note_module.store import NoteError, NoteStore
from angelus.modules.note_module.tool_provider import NoteToolProvider
from angelus.modules.tool_module import ToolPolicy

_NOTE_TOOLS = frozenset({
    "note_list", "note_search", "note_read", "note_create",
    "note_update", "note_delete", "note_pin", "note_unpin",
})
_RESOLVED_SCOPES = {"agent": None, "session": None, "project": None, "global": None}


def _workspace(root: Path, name: str) -> Path:
    """Create one user project directory for a test Session."""
    path = root / "workspaces" / name
    path.mkdir(parents=True)
    return path


def _tools(core: AngelusCore, session_id: str, agent: str = "coordinator") -> dict[str, object]:
    """Materialize the note tools for one Session Agent."""
    provider = NoteToolProvider(core)
    policy = ToolPolicy(frozenset({"notes"}), _NOTE_TOOLS)
    return {tool.name: tool for tool in provider.materialize(core.sessions.get(session_id), policy, "coordinator", agent)}


def _provider(core: AngelusCore, session_id: str, agent: str = "coordinator"):
    """Build the real note context provider bound to one Session Agent."""
    workspace = core.workspaces.get(session_id)
    request = ContextProviderRequest(
        session=core.sessions.get(session_id), workspace=workspace,
        policy=ToolPolicy(frozenset({"notes"}), _NOTE_TOOLS), role="coordinator", agent_name=agent,
    )
    return NoteContextFactory(core.state_root, core.project_access).build(request)[0]


def _context_text(provider) -> str:
    """Join the provider's injected blocks into one searchable string."""
    return "\n".join(block.content for block in provider.build_blocks(ContextSnapshot(handler=None)))


class ProjectNoteScopeTests(unittest.TestCase):
    """Project notes are shared inside one project only and never cross it."""

    def _core(self, root: Path) -> AngelusCore:
        core = AngelusCore(state_root=root / "state")
        core.project_service.create_project("First", "first")
        core.project_service.create_project("Second", "second")
        core.session_service.create("alpha", "Alpha", _workspace(root, "alpha"), "first")
        core.session_service.create("beta", "Beta", _workspace(root, "beta"), "first")
        core.session_service.create("gamma", "Gamma", _workspace(root, "gamma"), "second")
        return core

    def test_project_notes_are_shared_inside_one_project_only(self) -> None:
        """Same-project Sessions read Project notes; another project stays empty."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            alpha, beta, gamma = (_tools(core, name) for name in ("alpha", "beta", "gamma"))
            created = json.loads(alpha["note_create"].handler(scope="project", title="Shared", content="Project body"))
            self.assertEqual(created["scope"], "project")

            listed = json.loads(beta["note_list"].handler(scope="project"))
            self.assertEqual([note["title"] for note in listed], ["Shared"])
            self.assertEqual(json.loads(beta["note_read"].handler(scope="project", note_id=created["note_id"]))["content"], "Project body")
            self.assertEqual(json.loads(gamma["note_list"].handler(scope="project")), [])
            with self.assertRaises(NoteError):
                gamma["note_read"].handler(scope="project", note_id=created["note_id"])

            alpha["note_create"].handler(scope="session", title="Private", content="Session body")
            self.assertEqual(json.loads(beta["note_list"].handler(scope="session")), [])
            self.assertTrue((core.state_root / "projects" / "first" / "notes.sqlite3").is_file())
            self.assertEqual(json.loads(gamma["note_search"].handler(scope="project", query="Shared")), [])

    def test_note_tools_accept_no_caller_supplied_project_id(self) -> None:
        """Project storage cannot be steered by a model argument."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            tools = _tools(core, "alpha")
            for name, tool in tools.items():
                with self.subTest(tool=name):
                    self.assertNotIn("project_id", [param.name for param in tool.schemas.properties])

    def test_unassigned_legacy_session_has_no_project_notes(self) -> None:
        """A legacy Session without project_id cannot use Project note scope."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            state.mkdir(parents=True)
            (state / "workspaces.json").write_text(json.dumps({
                "schema_version":1,
                "legacy_workspace_imported": True,
                "workspaces": [{
                    "session_id": "legacy", "name": "Legacy", "project_path": None,
                    "state_path": str(state / "sessions" / "legacy"),
                    "created_at":1.0, "updated_at":1.0, "last_activity_at":1.0,
                }],
            }), encoding="utf-8")
            core = AngelusCore(state_root=state)
            tools = _tools(core, "legacy")
            with self.assertRaises(NoteError):
                tools["note_list"].handler(scope="project")
            with self.assertRaises(NoteError):
                tools["note_create"].handler(scope="project", title="x", content="y")
            self.assertIsNone(core.project_access.notes_root("legacy"))
            self.assertFalse(core.project_access.can_read_global("legacy"))

    def test_retained_note_tools_and_context_follow_project_move(self) -> None:
        """Providers and tools created before a move resolve the new Project live."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            provider = _provider(core, "alpha")
            tools = _tools(core, "alpha")
            tools["note_create"].handler(scope="project", title="First note", content="First body")
            self.assertIn("First note", _context_text(provider))

            core.project_service.move_session("alpha", "second")

            self.assertEqual(json.loads(tools["note_list"].handler(scope="project")), [])
            self.assertNotIn("First note", _context_text(provider))

    def test_project_move_rebuilds_live_coordinator_for_new_project(self) -> None:
        """A retained Coordinator instance is invalidated and sees only the new Project."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            connector = core.settings_service.create_connector({
                "name": "Test", "provider": "openai", "model": "test-model",
                "api_url": "", "api_key": "secret",
            })
            profile = core.settings_service.session_profile("alpha")["effective"]
            profile["connector_id"] = connector.id
            core.settings_service.replace_session_profile("alpha", profile)
            core.session_service.ensure_coordinator("alpha")
            session = core.sessions.get("alpha")
            coordinator = session.coordinator
            assert coordinator is not None
            coordinator.tool_handler.get("note_create").handler(
                scope="project", title="First note", content="First body",
            )
            before = "\n".join(
                block.content for block in coordinator.context_composer.blocks(ContextSnapshot(handler=None))
            )
            self.assertIn("First note", before)

            core.project_service.move_session("alpha", "second")

            self.assertTrue(session.runtime_agents_dirty)
            # Even the retained old tool closure follows live ownership.
            self.assertEqual(
                json.loads(coordinator.tool_handler.get("note_list").handler(scope="project")),
                [],
            )
            core.session_service.ensure_coordinator("alpha")
            self.assertIsNot(session.coordinator, coordinator)
            self.assertIs(session.coordinator, session.swarm.get_agent("coordinator"))
            after = "\n".join(
                block.content for block in session.coordinator.context_composer.blocks(ContextSnapshot(handler=None))
            )
            self.assertNotIn("First note", after)
            self.assertEqual(
                json.loads(session.coordinator.tool_handler.get("note_list").handler(scope="project")),
                [],
            )

    def test_move_stops_old_project_notes_and_clears_project_pins(self) -> None:
        """Moving a Session follows the new Project store only."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            alpha = _tools(core, "alpha")
            created = json.loads(alpha["note_create"].handler(scope="project", title="First note", content="First body"))
            alpha["note_pin"].handler(scope="project", note_id=created["note_id"])
            self.assertIn("First note", _context_text(_provider(core, "alpha")))

            core.project_service.move_session("alpha", "second")
            self.assertNotIn("First note", _context_text(_provider(core, "alpha")))
            moved = _tools(core, "alpha")
            self.assertEqual(json.loads(moved["note_list"].handler(scope="project")), [])
            state_path = core.workspaces.get("alpha").state_path
            with sqlite3.connect(state_path / "notes.sqlite3") as db:
                scopes = [row[0] for row in db.execute("SELECT scope FROM note_pins")]
            self.assertEqual(scopes, [])


class GlobalNoteAuthorizationTests(unittest.TestCase):
    """Global notes stay closed until the owning Project grants read or write."""

    def _core(self, root: Path) -> AngelusCore:
        core = AngelusCore(state_root=root / "state")
        core.project_service.create_project("First", "first")
        core.project_service.create_project("Second", "second")
        core.session_service.create("alpha", "Alpha", _workspace(root, "alpha"), "first")
        core.session_service.create("gamma", "Gamma", _workspace(root, "gamma"), "second")
        return core

    def test_agent_tools_need_explicit_read_and_write_grants(self) -> None:
        """Read and write grants are independent and never cross projects."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            alpha, gamma = _tools(core, "alpha"), _tools(core, "gamma")

            with self.assertRaises(NoteError):
                alpha["note_list"].handler(scope="global")
            with self.assertRaises(NoteError):
                alpha["note_create"].handler(scope="global", title="Global", content="Shared body")

            core.project_service.set_global_notes_access("first", read=True)
            self.assertEqual(json.loads(alpha["note_list"].handler(scope="global")), [])
            with self.assertRaises(NoteError):
                alpha["note_create"].handler(scope="global", title="Global", content="Shared body")

            core.project_service.set_global_notes_access("first", write=True)
            note = json.loads(alpha["note_create"].handler(scope="global", title="Global", content="Shared body"))
            self.assertEqual(json.loads(alpha["note_read"].handler(scope="global", note_id=note["note_id"]))["content"], "Shared body")

            with self.assertRaises(NoteError):
                gamma["note_list"].handler(scope="global")
            with self.assertRaises(NoteError):
                gamma["note_read"].handler(scope="global", note_id=note["note_id"])

            core.project_service.set_global_notes_access("first", read=False)
            with self.assertRaises(NoteError):
                alpha["note_list"].handler(scope="global")
            with self.assertRaises(NoteError):
                alpha["note_read"].handler(scope="global", note_id=note["note_id"])
            with self.assertRaises(NoteError):
                alpha["note_pin"].handler(scope="global", note_id=note["note_id"])

    def test_user_http_management_keeps_user_permission(self) -> None:
        """The user note UI can still manage Global notes without Agent grants."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                base = "/api/sessions/alpha"
                created = client.post(base + "/notes?agent=all", json={"scope": "global", "title": "User global", "content": "Body"})
                self.assertEqual(created.status_code,201, created.text)
                listed = client.get(base + "/notes?scope=global&agent=all")
                self.assertEqual([note["title"] for note in listed.json()["notes"]], ["User global"])
                self.assertFalse(core.project_access.can_read_global("alpha"))

    def test_retained_provider_and_tools_observe_global_revoke(self) -> None:
        """Revoking Global read removes injection from an already-created provider."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            policy = NoteIndexPolicy(core.state_root)
            policy.update({"global": True}, global_default=True)
            core.project_service.set_global_notes_access("first", read=True)
            workspace = core.workspaces.get("alpha")
            store = NoteStore(workspace.state_path, core.state_root / "global", agent_name="coordinator")
            note = store.create("global", "Global title", "Global body")
            store.pin("coordinator", "global", note.note_id)
            provider = _provider(core, "alpha")
            tools = _tools(core, "alpha")
            self.assertIn("Global title", _context_text(provider))
            self.assertIn("Global body", _context_text(provider))

            core.project_service.set_global_notes_access("first", read=False)

            text = _context_text(provider)
            self.assertNotIn("Global title", text)
            self.assertNotIn("Global body", text)
            with self.assertRaises(NoteError):
                tools["note_read"].handler(scope="global", note_id=note.note_id)

            core.project_service.set_global_notes_access("first", read=True)
            self.assertIn("Global body", _context_text(provider))

    def test_global_write_only_responses_omit_existing_note_body(self) -> None:
        """Write-only Global callers get operation metadata without note content."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            core.project_service.set_global_notes_access("first", write=True)
            workspace = core.workspaces.get("alpha")
            store = NoteStore(workspace.state_path, core.state_root / "global", agent_name="coordinator")
            existing = store.create("global", "Secret title", "Secret body", ["secret-tag"])
            tools = _tools(core, "alpha")
            with self.assertRaises(NoteError):
                tools["note_read"].handler(scope="global", note_id=existing.note_id)

            created = json.loads(tools["note_create"].handler(
                scope="global", title="Another secret", content="Another body", tags=["another-tag"],
            ))
            self.assertEqual({"operation", "note_id", "scope", "status", "revision"}, set(created))
            self.assertEqual("create", created["operation"])

            updated = json.loads(tools["note_update"].handler(
                scope="global", note_id=existing.note_id,
                title="Updated secret title", content="Updated secret body", tags=["updated-tag"],
            ))
            self.assertEqual({"operation", "note_id", "scope", "status", "revision"}, set(updated))
            self.assertEqual("update", updated["operation"])
            self.assertNotIn("Secret", json.dumps(updated, ensure_ascii=False))
            self.assertNotIn("secret-tag", json.dumps(updated, ensure_ascii=False))

            deleted = json.loads(tools["note_delete"].handler(scope="global", note_id=existing.note_id))
            self.assertEqual({"operation", "note_id", "scope", "status", "revision"}, set(deleted))
            self.assertEqual("delete", deleted["operation"])
            self.assertNotIn("Secret", json.dumps(deleted, ensure_ascii=False))

    def test_global_injection_requires_read_grant_and_enabled_index(self) -> None:
        """Global index rows need both the project read grant and the index switch."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            alpha = _tools(core, "alpha")
            core.project_service.set_global_notes_access("first", write=True)
            note = json.loads(alpha["note_create"].handler(scope="global", title="Global title", content="Global body"))

            self.assertNotIn("Global title", _context_text(_provider(core, "alpha")))
            core.project_service.set_global_notes_access("first", read=True)
            self.assertNotIn("Global title", _context_text(_provider(core, "alpha")))

            policy = NoteIndexPolicy(core.state_root)
            policy.update({"global": True}, global_default=True)
            text = _context_text(_provider(core, "alpha"))
            self.assertIn("Global title", text)
            self.assertNotIn("Global body", text)
            self.assertNotIn("Global title", _context_text(_provider(core, "gamma")))

            alpha["note_pin"].handler(scope="global", note_id=note["note_id"])
            self.assertIn("Global body", _context_text(_provider(core, "alpha")))
            core.project_service.set_global_notes_access("first", read=False)
            self.assertNotIn("Global body", _context_text(_provider(core, "alpha")))

            policy.update({"global": False}, global_default=True)
            core.project_service.set_global_notes_access("first", read=True)
            text = _context_text(_provider(core, "alpha"))
            self.assertIn("Global body", text)
            self.assertNotIn("angelus_note_index", text)


class ProjectNoteIndexPolicyTests(unittest.TestCase):
    """Four-layer index policy resolution and its HTTP projection."""

    def _core(self, root: Path) -> AngelusCore:
        core = AngelusCore(state_root=root / "state")
        core.project_service.create_project("First", "first")
        core.project_service.create_project("Second", "second")
        core.session_service.create("alpha", "Alpha", _workspace(root, "alpha"), "first")
        core.session_service.create("gamma", "Gamma", _workspace(root, "gamma"), "second")
        return core

    def _policy(self, core: AngelusCore, session_id: str = "alpha", agent_name: str = "coordinator") -> NoteIndexPolicy:
        workspace = core.workspaces.get(session_id)
        project_id = workspace.project_id
        return NoteIndexPolicy(
            core.state_root, workspace.state_path, agent_name,
            project_id=project_id, project_root=core.project_service.project_notes_root(project_id),
        )

    def test_effective_resolves_global_project_and_agent_layers(self) -> None:
        """Project override beats the Global default; Agent override beats both."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            policy = self._policy(core)
            self.assertEqual(policy.view()["effective"], {"agent": True, "session": True, "project": True, "global": False})
            self.assertEqual(policy.view()["project_overrides"], _RESOLVED_SCOPES)

            policy.update({"project": False}, global_default=True)
            self.assertFalse(policy.view()["effective"]["project"])
            policy.update({"project": True}, project_default=True)
            self.assertTrue(policy.view()["effective"]["project"])
            self.assertTrue((core.state_root / "projects" / "first" / "notes-index.json").is_file())

            other = self._policy(core, "gamma")
            self.assertFalse(other.view()["effective"]["project"])
            self.assertEqual(other.view()["project_overrides"], _RESOLVED_SCOPES)

            policy.update({"project": False})
            self.assertEqual(policy.view()["overrides"]["project"], False)
            self.assertFalse(policy.view()["effective"]["project"])
            self.assertTrue(self._policy(core, "alpha", "worker").view()["effective"]["project"])
            policy.update({"project": None})
            self.assertTrue(policy.view()["effective"]["project"])

    def test_project_notes_reach_the_agent_index_and_toggle_independently(self) -> None:
        """A Project note is indexed for same-project Agents unless switched off."""
        with tempfile.TemporaryDirectory() as directory:
            core = self._core(Path(directory))
            alpha = _tools(core, "alpha")
            alpha["note_create"].handler(scope="project", title="Shared note", content="Shared body")
            self.assertIn("Shared note", _context_text(_provider(core, "alpha")))
            self.assertNotIn("Shared note", _context_text(_provider(core, "gamma")))

            self._policy(core).update({"project": False}, project_default=True)
            self.assertNotIn("Shared note", _context_text(_provider(core, "alpha")))
            self.assertEqual([note["title"] for note in json.loads(alpha["note_list"].handler(scope="project"))], ["Shared note"])

    def test_policy_write_layers_require_their_owner(self) -> None:
        """Unassigned Project and missing Agent layers are rejected."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            with self.assertRaises(NoteError):
                self._policy(core, "alpha", agent_name=None).update({"project": True})
            with self.assertRaises(NoteError):
                NoteIndexPolicy(core.state_root).update({"project": True}, project_default=True)
            with self.assertRaises(NoteError):
                self._policy(core).update({"project": True}, global_default=True, project_default=True)
            with self.assertRaises(NoteError):
                self._policy(core).update({"unknown": True})
            with self.assertRaises(NoteError):
                self._policy(core).update({"project": "yes"})

    def test_project_note_index_http_routes_and_session_projection(self) -> None:
        """Project policy routes validate input and reflect in Session projections."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                listed = client.get("/api/projects/first/note-index")
                self.assertEqual(listed.status_code,200, listed.text)
                body = listed.json()
                self.assertEqual(body["project_id"], "first")
                self.assertEqual(body["defaults"]["project"], True)
                self.assertTrue(body["effective"]["project"])
                self.assertEqual(body["project_overrides"], _RESOLVED_SCOPES)

                patched = client.patch("/api/projects/first/note-index", json={"project": False})
                self.assertEqual(patched.status_code,200, patched.text)
                self.assertFalse(patched.json()["project_overrides"]["project"])
                self.assertFalse(patched.json()["effective"]["project"])

                session_policy = client.get("/api/sessions/alpha/note-index?agent=coordinator")
                self.assertEqual(session_policy.status_code,200, session_policy.text)
                self.assertEqual(session_policy.json()["project_id"], "first")
                self.assertFalse(session_policy.json()["project_overrides"]["project"])
                self.assertFalse(session_policy.json()["effective"]["project"])

                cleared = client.patch("/api/projects/first/note-index", json={"project": None})
                self.assertEqual(cleared.status_code,200, cleared.text)
                self.assertTrue(cleared.json()["effective"]["project"])

                by_session = client.patch("/api/sessions/alpha/note-index?project_default=true", json={"session": False})
                self.assertEqual(by_session.status_code,200, by_session.text)
                self.assertFalse(by_session.json()["project_overrides"]["session"])
                self.assertFalse(by_session.json()["effective"]["session"])
                self.assertFalse(client.get("/api/projects/first/note-index").json()["effective"]["session"])

                self.assertEqual(client.get("/api/projects/missing/note-index").status_code,404)
                self.assertEqual(client.patch("/api/projects/first/note-index", json={"bogus": True}).status_code,422)
                self.assertEqual(client.patch("/api/projects/first/note-index", json={"project": "yes"}).status_code,422)
                self.assertEqual(client.patch("/api/projects/first/note-index", json=[1]).status_code,422)

                granted = client.patch("/api/projects/first/global-notes-access", json={"read": True})
                self.assertEqual(granted.status_code,200, granted.text)
                self.assertTrue(granted.json()["project"]["global_notes_read"])
                self.assertTrue(core.project_access.can_read_global("alpha"))
                self.assertFalse(core.project_access.can_write_global("alpha"))
