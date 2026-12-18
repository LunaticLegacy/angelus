"""Durable project ownership, navigation pins and their HTTP contract."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.note_module.store import NoteStore
from angelus.modules.workspace_module import (
    ProjectAccessError,
    ProjectConflictError,
    ProjectError,
)


def _core(root: Path) -> AngelusCore:
    """Build one fresh host over a shared state root."""
    return AngelusCore(state_root=root / "state")


def _catalog(root: Path) -> dict[str, object]:
    """Read the committed catalog JSON document."""
    return json.loads((root / "state" / "workspaces.json").read_text(encoding="utf-8"))


def _note_pin_scopes(state_path: Path) -> list[str]:
    """Return stored NoteStore pin scopes for one session database."""
    with sqlite3.connect(state_path / "notes.sqlite3") as db:
        return [row[0] for row in db.execute("SELECT scope FROM note_pins ORDER BY scope")]


class ProjectCatalogTests(unittest.TestCase):
    """Backend project metadata, single ownership and navigation pins."""

    def test_new_session_defaults_to_unassigned_in_the_same_commit(self) -> None:
        """A session without project_id commits as unassigned without creating a project."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            workspace = core.session_service.create("alpha", "Alpha")

            self.assertIsNone(workspace.project_id)
            self.assertEqual(core.project_service.list_projects(), ())
            document = _catalog(root)
            self.assertEqual(document["schema_version"],2)
            self.assertEqual(document["projects"], [])
            self.assertEqual([item["project_id"] for item in document["workspaces"]], [None])
            self.assertIsNone(_core(root).workspaces.get("alpha").project_id)

    def test_explicit_project_must_exist_and_be_active(self) -> None:
        """Unknown or archived project IDs never receive a new Session."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            with self.assertRaises(ProjectError):
                core.session_service.create("beta", "Beta", None, "missing")
            self.assertFalse(core.sessions.exists("beta"))
            with self.assertRaises(KeyError):
                core.workspaces.get("beta")

            core.project_service.create_project("Work", "work")
            core.project_service.archive_project("work")
            with self.assertRaises(ProjectError):
                core.session_service.create("beta", "Beta", None, "work")

            core.project_service.unarchive_project("work")
            created = core.session_service.create("beta", "Beta", None, "work")
            self.assertEqual(created.project_id, "work")

    def test_project_lifecycle_persists_across_restart(self) -> None:
        """Create, rename, archive and unarchive are durable catalog commits."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            self.assertEqual(core.project_service.create_project("工作", "work").name, "工作")
            self.assertEqual(core.project_service.rename_project("work", "项目 A ").name, "项目 A")
            self.assertIsNotNone(core.project_service.archive_project("work").archived_at)

            restored = _core(root)
            self.assertEqual(restored.workspaces.get_project("work").name, "项目 A")
            self.assertIsNotNone(restored.workspaces.get_project("work").archived_at)
            self.assertIsNone(restored.project_service.unarchive_project("work").archived_at)
            self.assertEqual([item.project_id for item in restored.project_service.list_projects()], ["work"])
            self.assertEqual([item.project_id for item in restored.project_service.list_projects(include_archived=False)], ["work"])

            with self.assertRaises(ProjectConflictError):
                core.project_service.create_project("Again", "work")
            with self.assertRaises(ValueError):
                core.project_service.create_project("Bad", "bad id!")
            with self.assertRaises(ValueError):
                core.project_service.rename_project("work", " ")
            with self.assertRaises(KeyError):
                core.project_service.rename_project("missing", "x")

    def test_empty_projects_can_be_deleted_but_non_empty_projects_cannot(self) -> None:
        """Deletion is limited to empty, explicitly confirmed projects."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("Personal", "personal")
            core.project_service.archive_project("personal")
            core.project_service.delete_project("personal", confirmation="personal")
            with self.assertRaises(KeyError):
                core.workspaces.get_project("personal")

            core.project_service.create_project("Work", "work")
            core.session_service.create("beta", "Beta", None, "work")

            with self.assertRaises(ProjectConflictError):
                core.project_service.delete_project("work", confirmation="work")
            with self.assertRaises(ProjectError):
                core.project_service.delete_project("work", confirmation="wrong")

            marker = root / "state" / "projects" / "work"
            marker.mkdir(parents=True)
            (marker / "notes.sqlite3").write_bytes(b"")
            core.session_service.delete("beta", confirmation="beta")
            core.project_service.delete_project("work", confirmation="work")

            self.assertFalse(marker.exists())
            with self.assertRaises(KeyError):
                core.workspaces.get_project("work")

    def test_move_rejects_running_session_and_clears_project_note_pins(self) -> None:
        """Ownership moves only idle sessions and drop stale project note pins."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("Work", "work")
            state_path = core.workspaces.get("alpha").state_path
            NoteStore(state_path)
            with sqlite3.connect(state_path / "notes.sqlite3") as db:
                db.execute("INSERT INTO note_pins(agent_name, scope, note_id, pinned_at) VALUES ('coordinator','project','note-1',0)")
                db.execute("INSERT INTO note_pins(agent_name, scope, note_id, pinned_at) VALUES ('coordinator','session','note-2',0)")
                db.commit()

            gate = threading.Event()
            session = core.sessions.get("alpha")
            session.execution.start(lambda _control: gate.wait(5))
            try:
                with self.assertRaises(ProjectConflictError):
                    core.project_service.move_session("alpha", "work")
            finally:
                gate.set()
                session.execution.wait(5)
            self.assertIsNone(core.workspaces.get("alpha").project_id)

            moved = core.project_service.move_session("alpha", "work")
            self.assertEqual(moved.project_id, "work")
            self.assertEqual(_note_pin_scopes(state_path), ["session"])

            with self.assertRaises(ProjectError):
                core.project_service.move_session("alpha", "missing")
            with self.assertRaises(KeyError):
                core.project_service.move_session("ghost", "work")

    def test_move_session_supports_unassign_reassign_and_is_idempotent(self) -> None:
        """An idle Session can leave and rejoin projects without losing pins."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("First", "first")
            core.project_service.move_session("alpha", "first")
            core.project_service.create_project("Work", "work")
            core.project_service.set_pin("session", "alpha")
            before = core.workspaces.get("alpha")
            state_path = before.state_path
            NoteStore(state_path)
            with sqlite3.connect(state_path / "notes.sqlite3") as db:
                db.execute("INSERT INTO note_pins(agent_name, scope, note_id, pinned_at) VALUES ('coordinator','project','note-1',0)")
                db.execute("INSERT INTO note_pins(agent_name, scope, note_id, pinned_at) VALUES ('coordinator','session','note-2',0)")
                db.commit()

            unassigned = core.project_service.move_session("alpha", None)
            self.assertIsNone(unassigned.project_id)
            self.assertIsNone(core.project_service.access.project_of("alpha"))
            self.assertEqual(unassigned.last_activity_at, before.last_activity_at)
            self.assertGreaterEqual(unassigned.updated_at, before.updated_at)
            self.assertEqual(_note_pin_scopes(state_path), ["session"])
            self.assertEqual([pin.target_id for pin in core.project_service.list_pins()], ["alpha"])
            with self.assertRaises(ProjectAccessError):
                core.project_service.project_for_session("alpha")
            self.assertIsNone(core.project_service.move_session("alpha", None).project_id)

            restored = core.project_service.move_session("alpha", "work")
            self.assertEqual(restored.project_id, "work")
            gate = threading.Event()
            session = core.sessions.get("alpha")
            session.execution.start(lambda _control: gate.wait(5))
            try:
                self.assertEqual(core.project_service.move_session("alpha", "work").project_id, "work")
                with self.assertRaises(ProjectConflictError):
                    core.project_service.move_session("alpha", None)
            finally:
                gate.set()
                session.execution.wait(5)

            core.project_service.move_session("alpha", "first")
            core.project_service.delete_project("work", confirmation="work")
            with self.assertRaises(KeyError):
                core.workspaces.get_project("work")

    def test_move_session_validates_targets(self) -> None:
        """Unknown or archived targets are rejected and unassigned sessions can rejoin."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("Work", "work")
            core.project_service.archive_project("work")
            with self.assertRaises(ProjectError):
                core.project_service.move_session("alpha", "work")
            with self.assertRaises(ProjectError):
                core.project_service.move_session("alpha", "missing")
            with self.assertRaises(KeyError):
                core.project_service.move_session("ghost", "work")
            self.assertIsNone(core.workspaces.get("alpha").project_id)
            core.project_service.unarchive_project("work")
            self.assertEqual(core.project_service.move_session("alpha", "work").project_id, "work")

    def test_navigation_pins_are_ordered_idempotent_and_cleaned_with_targets(self) -> None:
        """Pins reference existing targets only and dense positions are preserved."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("Work", "work")

            first = core.project_service.set_pin("project", "work")
            self.assertEqual([(pin.target_type, pin.target_id, pin.position) for pin in first], [("project", "work",0)])
            self.assertEqual(core.project_service.set_pin("project", "work"), first)

            second = core.project_service.set_pin("session", "alpha")
            self.assertEqual([pin.target_id for pin in second], ["work", "alpha"])

            reordered = core.project_service.reorder_pins((("session", "alpha"), ("project", "work")))
            self.assertEqual([(pin.target_id, pin.position) for pin in reordered], [("alpha",0), ("work",1)])
            self.assertEqual([pin.target_id for pin in _core(root).project_service.list_pins()], ["alpha", "work"])

            with self.assertRaises(ProjectError):
                core.project_service.reorder_pins((("session", "alpha"),))
            with self.assertRaises(ProjectError):
                core.project_service.reorder_pins((("session", "alpha"), ("session", "alpha")))
            with self.assertRaises(KeyError):
                core.project_service.set_pin("session", "ghost")
            with self.assertRaises(ProjectError):
                core.project_service.set_pin("note", "alpha")

            remaining = core.project_service.set_pin("session", "alpha", False)
            self.assertEqual([(pin.target_id, pin.position) for pin in remaining], [("work",0)])

            core.project_service.set_pin("session", "alpha")
            core.session_service.delete("alpha", confirmation="alpha")
            self.assertEqual([pin.target_id for pin in core.project_service.list_pins()], ["work"])
            core.project_service.delete_project("work", confirmation="work")
            self.assertEqual(core.project_service.list_pins(), ())

    def test_v1_catalog_reads_legacy_sessions_as_unassigned(self) -> None:
        """Old records stay unassigned and upgrade to schema2 on the next write."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state"
            state.mkdir(parents=True)
            (state / "workspaces.json").write_text(json.dumps({
                "schema_version":1,
                "legacy_workspace_imported": True,
                "workspaces": [{
                    "session_id": "legacy",
                    "name": "Legacy",
                    "project_path": None,
                    "state_path": str(state / "sessions" / "legacy"),
                    "created_at":1.0,
                    "updated_at":1.0,
                    "last_activity_at":1.0,
                }],
            }), encoding="utf-8")

            core = _core(root)
            self.assertIsNone(core.workspaces.get("legacy").project_id)
            self.assertEqual(core.project_service.list_projects(), ())
            self.assertEqual(core.project_service.list_pins(), ())

            core.project_service.create_project("Work", "work")
            document = _catalog(root)
            self.assertEqual(document["schema_version"],2)
            self.assertIsNone(document["workspaces"][0]["project_id"])
            moved = core.project_service.move_session("legacy", "work")
            self.assertEqual(moved.project_id, "work")
            self.assertEqual(_catalog(root)["workspaces"][0]["project_id"], "work")


class ProjectApiTests(unittest.TestCase):
    """HTTP projection of projects, ownership and navigation pins."""

    def test_project_session_and_pin_routes(self) -> None:
        """Routes validate targets and return the documented projections."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                created = client.post("/api/projects", json={"name": "Work", "project_id": "work"})
                self.assertEqual(created.status_code,201, created.text)
                body = created.json()["project"]
                self.assertEqual(body["id"], "work")
                self.assertEqual(body["name"], "Work")
                self.assertIsNone(body["archived_at"])
                self.assertFalse(body["global_notes_read"])
                self.assertFalse(body["global_notes_write"])

                duplicate = client.post("/api/projects", json={"name": "Work", "project_id": "work"})
                self.assertEqual(duplicate.status_code,409, duplicate.text)
                invalid = client.post("/api/projects", json={"name": " ", "project_id": "work"})
                self.assertEqual(invalid.status_code,422, invalid.text)

                session = client.post("/api/sessions", json={"session_id": "alpha", "name": "Alpha", "project_id": "work"})
                self.assertEqual(session.status_code,201, session.text)
                self.assertEqual(session.json()["project_id"], "work")
                listed = client.get("/api/sessions")
                self.assertEqual(listed.json()["sessions"][0]["project_id"], "work")

                default_session = client.post("/api/sessions", json={"session_id": "beta", "name": "Beta"})
                self.assertEqual(default_session.status_code,201, default_session.text)
                self.assertIsNone(default_session.json()["project_id"])

                client.post("/api/projects", json={"name": "Other", "project_id": "other"})
                moved = client.patch("/api/sessions/alpha/project", json={"project_id": "other"})
                self.assertEqual(moved.status_code,200, moved.text)
                self.assertEqual(moved.json()["project_id"], "other")
                unassigned = client.patch("/api/sessions/alpha/project", json={"project_id": None})
                self.assertEqual(unassigned.status_code,200, unassigned.text)
                self.assertIsNone(unassigned.json()["project_id"])
                listed_unassigned = client.get("/api/sessions").json()["sessions"]
                self.assertIsNone([item for item in listed_unassigned if item["id"] == "alpha"][0]["project_id"])
                restored = client.patch("/api/sessions/alpha/project", json={"project_id": "other"})
                self.assertEqual(restored.status_code,200, restored.text)
                missing_field = client.patch("/api/sessions/alpha/project", json={})
                self.assertEqual(missing_field.status_code,422, missing_field.text)
                blank_target = client.patch("/api/sessions/alpha/project", json={"project_id": ""})
                self.assertEqual(blank_target.status_code,422, blank_target.text)
                extra_field = client.patch("/api/sessions/alpha/project", json={"project_id": "other", "extra":1})
                self.assertEqual(extra_field.status_code,422, extra_field.text)
                client.post("/api/projects", json={"name": "Archived", "project_id": "archived"})
                client.post("/api/projects/archived/archive", json={})
                archived_target = client.patch("/api/sessions/alpha/project", json={"project_id": "archived"})
                self.assertEqual(archived_target.status_code,422, archived_target.text)
                missing = client.patch("/api/sessions/missing/project", json={"project_id": "other"})
                self.assertEqual(missing.status_code,404, missing.text)
                unknown_project = client.patch("/api/sessions/alpha/project", json={"project_id": "nope"})
                self.assertEqual(unknown_project.status_code,422, unknown_project.text)

                deleted = client.request("DELETE", "/api/projects/work", json={"confirmation": "work"})
                self.assertEqual(deleted.status_code,200, deleted.text)

                pin = client.post("/api/navigation/pins", json={"target_type": "project", "target_id": "other", "pinned": True})
                self.assertEqual(pin.status_code,200, pin.text)
                self.assertEqual([item["target_id"] for item in pin.json()["pins"]], ["other"])
                session_pin = client.post("/api/navigation/pins", json={"target_type": "session", "target_id": "alpha", "pinned": True})
                self.assertEqual([item["target_id"] for item in session_pin.json()["pins"]], ["other", "alpha"])

                reordered = client.put("/api/navigation/pins/order", json={"items": [
                    {"target_type": "session", "target_id": "alpha"},
                    {"target_type": "project", "target_id": "other"},
                ]})
                self.assertEqual(reordered.status_code,200, reordered.text)
                self.assertEqual([item["position"] for item in reordered.json()["pins"]], [0,1])
                bad_order = client.put("/api/navigation/pins/order", json={"items": [{"target_type": "session", "target_id": "alpha"}]})
                self.assertEqual(bad_order.status_code,422, bad_order.text)

                unknown_pin = client.post("/api/navigation/pins", json={"target_type": "session", "target_id": "ghost", "pinned": True})
                self.assertEqual(unknown_pin.status_code,404, unknown_pin.text)

    def test_running_session_move_returns_conflict(self) -> None:
        """A live execution blocks the cross-project move with HTTP409."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = _core(root)
            core.session_service.create("alpha", "Alpha")
            core.project_service.create_project("Work", "work")
            app = FastAPI()
            include_api_routes(app, core)
            gate = threading.Event()
            session = core.sessions.get("alpha")
            session.execution.start(lambda _control: gate.wait(5))
            try:
                with TestClient(app) as client:
                    blocked = client.patch("/api/sessions/alpha/project", json={"project_id": "work"})
                    self.assertEqual(blocked.status_code,409, blocked.text)
            finally:
                gate.set()
                session.execution.wait(5)
