"""Native Session archive export, preview, validation and import regressions."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sqlite3
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.application_module.session_archive_service import (
    ARCHIVE_FORMAT,
    ARCHIVE_MEDIA_TYPE,
    ARCHIVE_VERSION,
    SessionArchiveConflict,
    SessionArchiveError,
    SessionArchiveService,
)
from angelus.modules.execution_module.state import ExecutionState
from angelus.modules.execution_module.trace_store import TraceStore


def _rewrite_zip(data: bytes, transform):
    """Copy a zip through *transform(name, payload) -> (name, payload) | None*."""
    source = zipfile.ZipFile(io.BytesIO(data), "r")
    output = io.BytesIO()
    with source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            name, payload = transform(info.filename, source.read(info.filename))
            if name is not None:
                target.writestr(name, payload)
    return output.getvalue()


class SessionArchiveTestCase(unittest.TestCase):
    """Build a realistic Session state tree without running model calls."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.core = self._new_core()
        self.session_id = "session_source_01"
        self.execution_id = "e" * 32
        self.workspace = self.core.session_service.create(self.session_id, "Archive Source")
        self.state_path = self.workspace.state_path
        self._seed_session()

    def _new_core(self) -> AngelusCore:
        core = AngelusCore(state_root=self.root / "state")
        self.addCleanup(lambda: core.shutdown())
        return core

    def _artifact_ref(self, session_id: str, digest: str) -> str:
        return f"artifact://angelus/v1/{session_id}/{self.execution_id}/tool-result/{digest}"

    def _seed_session(self) -> None:
        state = self.state_path
        (state / "run-profile.json").write_bytes(json.dumps({
            "schema_version": 2,
            "settings": {
                "system_prompt": "Keep this prompt",
                "api_key": "sk-must-not-leak",
                "context_handler_settings": {
                    "sample": {"token": "secret-token", "max_tokens": 123},
                },
                "connector_id": "connector_local",
            },
        }, ensure_ascii=False).encode("utf-8"))
        (state / "workspace" / "hello.txt").write_text("hello workspace", encoding="utf-8")
        (state / "workspace" / "nested").mkdir()
        (state / "workspace" / "nested" / "data.json").write_text('{"user": true}', encoding="utf-8")

        notes_ref = self._artifact_ref(self.session_id, "a" * 64)
        connection = sqlite3.connect(state / "notes.sqlite3")
        try:
            connection.execute("CREATE TABLE notes(note_id TEXT PRIMARY KEY, content TEXT)")
            connection.execute("INSERT INTO notes VALUES(?,?)", ("n1", f"See {notes_ref}"))
            connection.commit()
        finally:
            connection.close()

        agent_root = state / "agents" / "coordinator"
        agent_root.mkdir(parents=True)
        (agent_root / "context.json").write_text(json.dumps({
            "schema_version": 1, "storage": "sqlite", "database": "context.json.sqlite3",
        }), encoding="utf-8")
        context_ref = self._artifact_ref(self.session_id, "b" * 64)
        connection = sqlite3.connect(agent_root / "context.json.sqlite3")
        try:
            connection.execute("CREATE TABLE messages(timeline INTEGER PRIMARY KEY, payload TEXT)")
            connection.execute("CREATE TABLE tool_results(result_id TEXT PRIMARY KEY, payload TEXT)")
            connection.execute("INSERT INTO messages VALUES(1,?)", (f"context {context_ref}",))
            connection.execute("INSERT INTO tool_results VALUES(?,?)", ("r1", f"result {context_ref}"))
            connection.commit()
        finally:
            connection.close()

        attachment_id = "d" * 64
        image_dir = state / "pics" / attachment_id
        image_dir.mkdir(parents=True)
        (image_dir / "image").write_bytes(b"fake-image-bytes")
        (image_dir / "metadata.json").write_text(json.dumps({
            "attachment_id": attachment_id, "media_type": "image/png", "filename": "x.png",
        }), encoding="utf-8")

        execution_root = state / "executions" / self.execution_id
        (execution_root / "run-graph").mkdir(parents=True)
        first = {"session_id": self.session_id, "schema_version": 2, "kind": "angelus.run-graph", "checkpoint": None}
        first_path = execution_root / "run-graph" / "a.json"
        first_path.write_bytes(json.dumps(first, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"))
        first_hash = hashlib.sha256(first_path.read_bytes()).hexdigest()
        second = {
            "session_id": self.session_id, "schema_version": 2, "kind": "angelus.run-graph",
            "checkpoint": {"run_graph": {"path": "run-graph/a.json", "sha256": first_hash}},
        }
        second_path = execution_root / "run-graph" / "b.json"
        second_path.write_bytes(json.dumps(second, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"))
        second_hash = hashlib.sha256(second_path.read_bytes()).hexdigest()
        (execution_root / "execution-manifest.json").write_text(json.dumps({
            "schema_version": 1,
            "execution_id": self.execution_id,
            "session_id": self.session_id,
            "checkpoint": {"run_graph": {"path": "run-graph/b.json", "sha256": second_hash}},
        }, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        (execution_root / "tool-results").mkdir()
        (execution_root / "tool-results" / f"{'b' * 64}.txt").write_text("full artifact result", encoding="utf-8")

        trace_ref = self._artifact_ref(self.session_id, "c" * 64)
        trace = TraceStore(state, self.session_id, create=True)
        trace.register_execution(self.execution_id)
        ids = {
            "invocation_id": "invocation_1",
            "trace_call_id": "call_1",
            "trace_attempt_id": "attempt_1",
            "round": 1,
        }
        request = {
            "model": "test-model",
            "messages": [{"role": "user", "content": trace_ref}],
            "tools": [],
        }
        trace.append(
            self.execution_id,
            "agent:remote_request",
            {**ids, "request_snapshot": request, "session_id": self.session_id},
            agent="coordinator",
        )

    def _stage(self, data: bytes) -> tuple[str, dict]:
        service = self.core.session_archive
        import_id = service.new_import_id()
        pending = service.pending_upload_path(import_id)
        pending.write_bytes(data)
        return import_id, service.stage_upload(import_id, pending)

    def _archive(self) -> bytes:
        return self.core.session_archive.export_session(self.session_id).data

    def _manifest(self, data: bytes) -> dict:
        with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
            return json.loads(archive.read("manifest.json"))

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def test_export_manifest_checksums_redaction_and_sqlite_snapshots(self) -> None:
        archived = self.core.session_archive.export_session(self.session_id)
        self.assertEqual("Archive Source.angelus-session", archived.filename)
        self.assertEqual(ARCHIVE_MEDIA_TYPE, archived.media_type)
        manifest = self._manifest(archived.data)
        self.assertEqual(ARCHIVE_FORMAT, manifest["format"])
        self.assertEqual(ARCHIVE_VERSION, manifest["version"])
        self.assertEqual(self.session_id, manifest["session_id"])
        self.assertEqual(self.session_id, manifest["source"]["session_id"])
        self.assertEqual("Archive Source", manifest["source"]["name"])
        self.assertTrue(manifest["workspace_included"])
        self.assertEqual(len(manifest["files"]), len({entry["path"] for entry in manifest["files"]}))

        with zipfile.ZipFile(io.BytesIO(archived.data), "r") as archive:
            names = set(archive.namelist())
            self.assertIn("manifest.json", names)
            self.assertIn("session/metadata.json", names)
            self.assertIn("session/workspace/hello.txt", names)
            self.assertIn(f"session/pics/{'d' * 64}/image", names)
            self.assertIn("session/trace.sqlite3", names)
            self.assertIn("session/notes.sqlite3", names)
            self.assertFalse(any(name.endswith(("-wal", "-shm", "-journal")) for name in names))
            for entry in manifest["files"]:
                payload = archive.read(entry["path"])
                self.assertEqual(entry["size"], len(payload))
                self.assertEqual(entry["sha256"], hashlib.sha256(payload).hexdigest())
            profile_text = archive.read("session/run-profile.json").decode("utf-8")
            self.assertNotIn("sk-must-not-leak", profile_text)
            self.assertNotIn("secret-token", profile_text)
            self.assertIn("Keep this prompt", profile_text)
            self.assertIn("max_tokens", profile_text)
            metadata = json.loads(archive.read("session/metadata.json"))
            self.assertEqual(self.session_id, metadata["session_id"])
            self.assertTrue(metadata["workspace_included"])

        redacted_fields = {(item["path"], item["field"]) for item in manifest["redactions"]}
        self.assertIn(("session/run-profile.json", "api_key"), redacted_fields)
        self.assertIn(("session/run-profile.json", "token"), redacted_fields)
        self.assertGreaterEqual(len(manifest["sqlite"]), 3)
        self.assertTrue(all(item["quick_check"] == "ok" for item in manifest["sqlite"]))

    def test_export_filename_uses_sanitized_display_name_and_utf8_header(self) -> None:
        configured = '测试 / 会话: "A"'
        self.core.workspaces.rename(self.session_id, configured)
        archived = self.core.session_archive.export_session(self.session_id)
        self.assertEqual("测试 _ 会话_ _A_.angelus-session", archived.filename)
        self.assertFalse(any(character in archived.filename for character in '<>:"/\\|?*'))
        self.assertEqual(configured, self._manifest(archived.data)["name"])
        with self._client() as client:
            exported = client.get(f"/api/sessions/{self.session_id}/export")
        self.assertEqual(200, exported.status_code)
        disposition = exported.headers["content-disposition"]
        self.assertTrue(disposition.isascii())
        fallback = re.search(r'filename="([^"]+)"', disposition)
        self.assertIsNotNone(fallback)
        assert fallback is not None
        self.assertTrue(fallback.group(1).endswith(".angelus-session"))
        encoded = re.search(r"filename\*=UTF-8''([^;]+)", disposition)
        self.assertIsNotNone(encoded)
        assert encoded is not None
        self.assertEqual(archived.filename, unquote(encoded.group(1)))

    def test_export_omits_external_project_workspace_and_path(self) -> None:
        external = self.root / "external_project"
        external.mkdir()
        (external / "secret.txt").write_text("external only", encoding="utf-8")
        project = self.core.workspaces.create_project("External Project")
        external_id = "session_external_01"
        self.core.session_service.create(external_id, "External", external, project.project_id)
        archived = self.core.session_archive.export_session(external_id)
        manifest = self._manifest(archived.data)
        self.assertFalse(manifest["workspace_included"])
        self.assertIn("external_workspace_omitted", manifest["warnings"])
        with zipfile.ZipFile(io.BytesIO(archived.data), "r") as archive:
            names = archive.namelist()
            self.assertFalse(any(name.startswith("session/workspace/") for name in names))
            metadata = json.loads(archive.read("session/metadata.json"))
            serialized = json.dumps(metadata, ensure_ascii=False)
            self.assertNotIn(str(external), serialized)
            self.assertNotIn("external only", serialized)

        self.core.workspaces.remove(external_id)
        self.core.sessions.remove(external_id)
        import_id, preview = self._stage(archived.data)
        self.assertEqual(1, len(self.core.session_service.list()))
        result = self.core.session_archive.import_staged(import_id)
        self.assertEqual(external_id, result["id"])
        self.assertIsNone(result["project_id"])
        imported = self.core.workspaces.get(external_id)
        self.assertIsNone(imported.project_id)
        self.assertEqual(self.core.state_root / "sessions" / external_id / "workspace", imported.project_path)
        self.assertTrue(imported.project_path.is_dir())
        self.assertEqual([], list(imported.project_path.iterdir()))

    # ------------------------------------------------------------------
    # Preview and import
    # ------------------------------------------------------------------
    def test_preview_is_read_only_and_free_id_roundtrip_restores_session(self) -> None:
        archived = self._archive()
        self.core.workspaces.remove(self.session_id)
        self.core.sessions.remove(self.session_id)
        shutil.rmtree(self.state_path)
        import_id, preview = self._stage(archived)
        self.assertEqual(self.session_id, preview["source_session_id"])
        self.assertEqual(self.session_id, preview["target"]["session_id"])
        self.assertFalse(preview["target"]["conflict"])
        self.assertTrue(preview["target"]["reuses_source_id"])
        self.assertEqual({"coordinator"}, set(preview["summary"]["agents"]))
        self.assertEqual([self.execution_id], preview["summary"]["executions"])
        self.assertEqual(2, preview["summary"]["workspace_files"])
        self.assertEqual(1, preview["summary"]["images"])
        self.assertTrue(preview["summary"]["has_trace"])
        self.assertEqual(0, len(self.core.session_service.list()))

        result = self.core.session_archive.import_staged(import_id, name="Renamed Import")
        self.assertEqual(self.session_id, result["id"])
        self.assertTrue(result["reused_source_id"])
        self.assertEqual("Renamed Import", result["name"])
        self.assertIsNone(result["project_id"])
        self.assertEqual("idle", result["session"]["status"])
        workspace = self.core.workspaces.get(self.session_id)
        self.assertEqual("Renamed Import", workspace.name)
        self.assertEqual(self.state_path, workspace.state_path)
        self.assertIsNone(workspace.project_id)
        self.assertGreater(workspace.last_activity_at, self.workspace.created_at)
        self.assertEqual("hello workspace", (workspace.state_path / "workspace" / "hello.txt").read_text())
        self.assertFalse((workspace.state_path / "metadata.json").exists())
        self.assertFalse((workspace.state_path / "preferences.json").exists())

        profile = json.loads((workspace.state_path / "run-profile.json").read_text())
        self.assertNotIn("api_key", profile["settings"])
        self.assertNotIn("token", profile["settings"]["context_handler_settings"]["sample"])
        self.assertEqual(123, profile["settings"]["context_handler_settings"]["sample"]["max_tokens"])

        trace = TraceStore(workspace.state_path, self.session_id, create=False)
        self.assertEqual(
            self._artifact_ref(self.session_id, "c" * 64),
            trace.request("attempt_1")["request"]["messages"][0]["content"],
        )

    def test_conflict_import_rewrites_context_refs_and_run_graph_hash_chain(self) -> None:
        archived = self._archive()
        original_trace_db = (self.state_path / "trace.sqlite3").read_bytes()
        import_id, preview = self._stage(archived)
        self.assertNotEqual(self.session_id, preview["target"]["session_id"])
        self.assertTrue(preview["target"]["conflict"])

        result = self.core.session_archive.import_staged(import_id)
        new_id = result["id"]
        self.assertNotEqual(self.session_id, new_id)
        self.assertFalse(result["reused_source_id"])
        new_state = self.core.workspaces.get(new_id).state_path
        self.assertTrue(new_state.is_dir())

        old_prefix = f"artifact://angelus/v1/{self.session_id}/"
        new_prefix = f"artifact://angelus/v1/{new_id}/"
        connection = sqlite3.connect(new_state / "notes.sqlite3")
        try:
            note = connection.execute("SELECT content FROM notes").fetchone()[0]
        finally:
            connection.close()
        self.assertIn(new_prefix, note)
        self.assertNotIn(old_prefix, note)

        context_path = new_state / "agents" / "coordinator" / "context.json.sqlite3"
        connection = sqlite3.connect(context_path)
        try:
            message = connection.execute("SELECT payload FROM messages WHERE timeline=1").fetchone()[0]
            result_payload = connection.execute("SELECT payload FROM tool_results WHERE result_id='r1'").fetchone()[0]
        finally:
            connection.close()
        self.assertIn(new_prefix, message)
        self.assertIn(new_prefix, result_payload)

        # Historical trace evidence is immutable: its content blocks, request
        # hashes and request node chain still verify with the original refs.
        trace = TraceStore(new_state, new_id, create=False)
        requested = trace.request("attempt_1")["request"]
        self.assertEqual(old_prefix, requested["messages"][0]["content"][: len(old_prefix)])
        event = trace.events(self.execution_id, limit=10)[0]
        self.assertEqual(new_id, event["data"]["session_id"])
        self.assertEqual((new_state / "trace.json").exists(), True)
        self.assertEqual(new_id, json.loads((new_state / "trace.json").read_text())["session_id"])

        with sqlite3.connect(new_state / "trace.sqlite3") as connection:
            old_blocks = connection.execute("SELECT COUNT(*) FROM content_blocks").fetchone()[0]
        with sqlite3.connect(self.state_path / "trace.sqlite3") as connection:
            source_blocks = connection.execute("SELECT COUNT(*) FROM content_blocks").fetchone()[0]
        self.assertEqual(source_blocks, old_blocks)
        self.assertNotEqual(original_trace_db, (new_state / "trace.sqlite3").read_bytes())

        execution_root = new_state / "executions" / self.execution_id
        first_path = execution_root / "run-graph" / "a.json"
        second_path = execution_root / "run-graph" / "b.json"
        first = json.loads(first_path.read_text())
        second = json.loads(second_path.read_text())
        manifest = json.loads((execution_root / "execution-manifest.json").read_text())
        self.assertEqual(new_id, first["session_id"])
        self.assertEqual(new_id, second["session_id"])
        self.assertEqual(new_id, manifest["session_id"])
        first_hash = hashlib.sha256(first_path.read_bytes()).hexdigest()
        second_hash = hashlib.sha256(second_path.read_bytes()).hexdigest()
        self.assertEqual(first_hash, second["checkpoint"]["run_graph"]["sha256"])
        self.assertEqual(second_hash, manifest["checkpoint"]["run_graph"]["sha256"])

        # The original source Session remains untouched.
        self.assertTrue(self.state_path.is_dir())
        self.assertTrue(self.core.workspaces.get(self.session_id))
        self.assertNotEqual(self.session_id, new_id)

    def test_conflict_import_preserves_user_workspace_database_and_json(self) -> None:
        """Only Angelus-managed databases and JSON are rewritten on ID conflict."""
        workspace = self.state_path / "workspace"
        old_ref = self._artifact_ref(self.session_id, "f" * 64)
        user_json = json.dumps({"ref": old_ref, "keep": "original"}, ensure_ascii=False).encode("utf-8")
        (workspace / "user.json").write_bytes(user_json)
        database = workspace / "history.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.execute("CREATE TABLE history(body TEXT)")
            connection.execute("INSERT INTO history VALUES(?)", (f"history {old_ref}",))
            connection.commit()
        finally:
            connection.close()
        user_database = database.read_bytes()

        archived = self._archive()
        with zipfile.ZipFile(io.BytesIO(archived), "r") as archive:
            self.assertEqual(user_json, archive.read("session/workspace/user.json"))
            self.assertEqual(user_database, archive.read("session/workspace/history.sqlite3"))

        import_id, preview = self._stage(archived)
        self.assertTrue(preview["target"]["conflict"])
        result = self.core.session_archive.import_staged(import_id)
        new_id = result["id"]
        new_workspace = self.core.workspaces.get(new_id).state_path / "workspace"
        self.assertEqual(user_json, (new_workspace / "user.json").read_bytes())
        self.assertEqual(user_database, (new_workspace / "history.sqlite3").read_bytes())
        connection = sqlite3.connect(new_workspace / "history.sqlite3")
        try:
            history = [row[0] for row in connection.execute("SELECT body FROM history")]
        finally:
            connection.close()
        self.assertEqual([f"history {old_ref}"], history)
        self.assertNotIn(f"artifact://angelus/v1/{new_id}/", history[0])

        notes = sqlite3.connect(new_workspace.parent / "notes.sqlite3")
        try:
            note = notes.execute("SELECT content FROM notes").fetchone()[0]
        finally:
            notes.close()
        self.assertIn(f"artifact://angelus/v1/{new_id}/", note)

    def test_non_utf8_workspace_json_roundtrips_without_export_failure(self) -> None:
        """User JSON bytes are opaque even when they are not UTF-8 JSON."""
        workspace = self.state_path / "workspace"
        utf16 = json.dumps({
            "ref": self._artifact_ref(self.session_id, "9" * 64),
            "message": "你好",
        }, ensure_ascii=False).encode("utf-16")
        opaque = b"\xff\xfe\x80not-json"
        (workspace / "utf16.json").write_bytes(utf16)
        (workspace / "opaque.json").write_bytes(opaque)

        archived = self._archive()
        with zipfile.ZipFile(io.BytesIO(archived), "r") as archive:
            self.assertEqual(utf16, archive.read("session/workspace/utf16.json"))
            self.assertEqual(opaque, archive.read("session/workspace/opaque.json"))

        self.core.workspaces.remove(self.session_id)
        self.core.sessions.remove(self.session_id)
        shutil.rmtree(self.state_path)
        import_id, preview = self._stage(archived)
        self.assertFalse(preview["target"]["conflict"])
        result = self.core.session_archive.import_staged(import_id)
        state = self.core.workspaces.get(result["id"]).state_path
        self.assertEqual(utf16, (state / "workspace" / "utf16.json").read_bytes())
        self.assertEqual(opaque, (state / "workspace" / "opaque.json").read_bytes())

    def test_export_and_import_apply_the_same_archive_limits(self) -> None:
        """Export enforces the same policy that import later validates."""
        archived = self._archive()
        with zipfile.ZipFile(io.BytesIO(archived), "r") as archive:
            infos = archive.infolist()
            entry_count = len(infos)
            uncompressed_total = sum(
                info.file_size for info in infos if info.filename != "manifest.json"
            )
        prefix = "angelus.modules.application_module.session_archive_service"

        def reject_export(limit_name: str, limit: int, message: str) -> None:
            with patch(f"{prefix}.{limit_name}", limit):
                with self.assertRaisesRegex(SessionArchiveError, message):
                    self._archive()

        def reject_import(limit_name: str, limit: int, message: str) -> None:
            service = self.core.session_archive
            import_id = service.new_import_id()
            pending = service.pending_upload_path(import_id)
            pending.write_bytes(archived)
            with patch(f"{prefix}.{limit_name}", limit):
                with self.assertRaisesRegex(SessionArchiveError, message):
                    service.stage_upload(import_id, pending)

        with patch(f"{prefix}.MAX_FILES", entry_count):
            exported = self._archive()
            import_id, _ = self._stage(exported)
            self.core.session_archive.discard_staged(import_id)
        reject_export("MAX_FILES", entry_count - 1, "too many files")
        reject_import("MAX_FILES", entry_count - 1, "too many files")

        with patch(f"{prefix}.MAX_UNCOMPRESSED_BYTES", uncompressed_total):
            exported = self._archive()
            import_id, _ = self._stage(exported)
            self.core.session_archive.discard_staged(import_id)
        reject_export("MAX_UNCOMPRESSED_BYTES", uncompressed_total - 1, "uncompressed size limit")
        reject_import("MAX_UNCOMPRESSED_BYTES", uncompressed_total - 1, "2 GiB uncompressed limit")

        reject_export("_MAX_MANIFEST_BYTES", 10, "manifest")
        reject_import("_MAX_MANIFEST_BYTES", 10, "manifest is too large")
        reject_export("MAX_ARCHIVE_BYTES", 10, "512 MiB limit")
        reject_import("MAX_ARCHIVE_BYTES", 10, "512 MiB limit")

    def test_import_rollback_removes_directory_registry_and_catalog(self) -> None:
        archived = self._archive()
        self.core.workspaces.remove(self.session_id)
        self.core.sessions.remove(self.session_id)
        shutil.rmtree(self.state_path)
        import_id, preview = self._stage(archived)
        # Import with a new ID by keeping the source; force catalog registration
        # to fail after the directory has already been published.
        with patch.object(self.core.workspaces, "add_session", side_effect=ValueError("catalog write failed")):
            with self.assertRaises(SessionArchiveError):
                self.core.session_archive.import_staged(import_id)
        with self.assertRaises(KeyError):
            self.core.workspaces.get(self.session_id)
        self.assertFalse(self.core.sessions.exists(self.session_id))
        self.assertFalse((self.core.state_root / "sessions" / self.session_id).exists())
        self.assertEqual([], list((self.core.state_root / "import-staging").glob("*.angelus-session")))

    def test_import_can_keep_source_when_catalog_is_missing_but_registry_is_not(self) -> None:
        archived = self._archive()
        # Simulate a stale in-memory registry entry (ID conflict) without a
        # catalog row; import must choose another ID.
        self.core.workspaces.remove(self.session_id)
        import_id, preview = self._stage(archived)
        self.assertTrue(preview["target"]["conflict"])
        result = self.core.session_archive.import_staged(import_id)
        self.assertNotEqual(self.session_id, result["id"])
        self.assertIsNone(result["project_id"])

    def test_import_staging_failure_releases_reserved_session_key(self) -> None:
        """A-07: a staging failure must not leak the reserved Session key."""
        archived = self._archive()
        service = self.core.session_archive
        import_id, preview = self._stage(archived)
        # The source Session still exists, so the import reserves a fresh ID.
        target_id = preview["target"]["session_id"]
        self.assertNotEqual(self.session_id, target_id)
        # A foreign reservation must survive the failing import untouched.
        foreign_key = service._import_key("f" * 32)
        foreign_token = service._begin_job(
            foreign_key,
            "previewing",
            SessionArchiveError("Session import is already in progress"),
        )
        self.addCleanup(service._end_job, foreign_key, foreign_token)
        real_mkdtemp = tempfile.mkdtemp

        def fail_import_staging(*args, **kwargs):
            # Only the reservation-phase staging directory fails; archive
            # validation keeps using its own temporary directory.
            prefix = kwargs.get("prefix", args[1] if len(args) > 1 else None)
            if prefix == ".import-":
                raise OSError("staging unavailable")
            return real_mkdtemp(*args, **kwargs)

        with patch.object(tempfile, "mkdtemp", side_effect=fail_import_staging):
            with self.assertRaises(SessionArchiveError):
                service.import_staged(import_id)
        # A leaked ("session", target_id) reservation would keep the key alive
        # after the failure, so _session_exists() would report that ID forever.
        self.assertEqual({foreign_key}, set(service._jobs))
        self.assertFalse(service._session_exists(target_id))
        self.assertTrue(service._end_job(foreign_key, foreign_token))

        # The Session stays importable and the result exportable afterwards.
        retry_id, _ = self._stage(archived)
        result = service.import_staged(retry_id)
        self.assertNotEqual(self.session_id, result["id"])
        exported = service.export_session(result["id"])
        self.assertEqual(result["id"], exported.manifest["session_id"])

    # ------------------------------------------------------------------
    # Validation and conflict/error mapping
    # ------------------------------------------------------------------
    def test_validation_rejects_tampered_missing_unexpected_and_traversal_entries(self) -> None:
        archived = self._archive()
        tampered = _rewrite_zip(archived, lambda name, data: (
            (name, b"tampered") if name == "session/workspace/hello.txt" else (name, data)
        ))
        with self.assertRaisesRegex(SessionArchiveError, "checksum|size"):
            self._stage(tampered)

        missing = _rewrite_zip(archived, lambda name, data: (
            (None, b"") if name == "session/workspace/hello.txt" else (name, data)
        ))
        with self.assertRaisesRegex(SessionArchiveError, "missing files"):
            self._stage(missing)

        extra = _rewrite_zip(archived, lambda name, data: (
            (name, data)
        ))
        buffer = io.BytesIO(extra)
        with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("session/evil.txt", "no")
        with self.assertRaisesRegex(SessionArchiveError, "unexpected files"):
            self._stage(buffer.getvalue())

        traversal = io.BytesIO()
        with zipfile.ZipFile(traversal, "w") as archive:
            archive.writestr("../outside", "bad")
            archive.writestr("manifest.json", "{}")
        with self.assertRaisesRegex(SessionArchiveError, "Unsafe archive path"):
            self._stage(traversal.getvalue())

    def test_validation_rejects_symlinks_encrypted_entries_and_bad_version(self) -> None:
        archived = self._archive()
        symlink = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(archived), "r") as source, zipfile.ZipFile(symlink, "w") as target:
            for info in source.infolist():
                target.writestr(info, source.read(info.filename))
            link = zipfile.ZipInfo("session/workspace/link")
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            target.writestr(link, "hello.txt")
        with self.assertRaisesRegex(SessionArchiveError, "Symbolic links"):
            self._stage(symlink.getvalue())

        encrypted = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(archived), "r") as source, zipfile.ZipFile(encrypted, "w") as target:
            for info in source.infolist():
                target.writestr(info, source.read(info.filename))
        encrypted_bytes = bytearray(encrypted.getvalue())
        # Set the encryption bit in every local and central header so the
        # archive validator rejects it before attempting decryption.
        central = encrypted_bytes.find(b"PK\x01\x02")
        while central >= 0:
            encrypted_bytes[central + 8] |= 0x01
            central = encrypted_bytes.find(b"PK\x01\x02", central + 4)
        with self.assertRaisesRegex(SessionArchiveError, "Encrypted"):
            self._stage(bytes(encrypted_bytes))

        bad_version = _rewrite_zip(archived, lambda name, data: (
            (name, json.dumps({**json.loads(data), "version": 99}).encode("utf-8"))
            if name == "manifest.json" else (name, data)
        ))
        with self.assertRaisesRegex(SessionArchiveError, "version"):
            self._stage(bad_version)

    def test_running_session_export_conflict(self) -> None:
        core = self.core
        with patch.object(core.execution_service, "status", return_value=SimpleNamespace(state=ExecutionState.RUNNING)):
            with self.assertRaises(SessionArchiveConflict):
                core.session_archive.export_session(self.session_id)

    def test_service_rejects_unknown_session_and_oversized_archive_metadata(self) -> None:
        service = self.core.session_archive
        with self.assertRaises(KeyError):
            service.export_session("session_missing")
        archived = self._archive()
        big_manifest = _rewrite_zip(archived, lambda name, data: (
            (name, json.dumps({**json.loads(data), "files": [
                {**entry, "size": 10**12} for entry in json.loads(data)["files"]
            ]}).encode("utf-8")) if name == "manifest.json" else (name, data)
        ))
        with self.assertRaisesRegex(SessionArchiveError, "2 GiB|limit|mismatch"):
            self._stage(big_manifest)

    # ------------------------------------------------------------------
    # HTTP contract
    # ------------------------------------------------------------------
    def _client(self) -> TestClient:
        app = FastAPI()
        include_api_routes(app, self.core)
        return TestClient(app)

    def test_http_export_preview_commit_and_discard(self) -> None:
        with self._client() as client:
            exported = client.get(f"/api/sessions/{self.session_id}/export")
            self.assertEqual(200, exported.status_code)
            self.assertEqual(ARCHIVE_MEDIA_TYPE, exported.headers["content-type"])
            self.assertIn('filename="Archive Source.angelus-session"', exported.headers["content-disposition"])
            self.assertIn("filename*=UTF-8''Archive%20Source.angelus-session", exported.headers["content-disposition"])
            self.assertIn("sensitive", exported.headers["x-angelus-sensitive-content"].lower())
            payload = exported.content

            previewed = client.post(
                "/api/sessions/import/preview",
                content=payload,
                headers={"Content-Type": "application/octet-stream"},
            )
            self.assertEqual(200, previewed.status_code, previewed.text)
            data = previewed.json()
            import_id = data["import_id"]
            self.assertEqual(self.session_id, data["source_session_id"])
            self.assertTrue(data["target"]["conflict"])
            staged = self.core.state_root / "import-staging" / f"{import_id}.angelus-session"
            self.assertTrue(staged.is_file())

            committed = client.post(f"/api/sessions/import/{import_id}", json={"name": "HTTP Copy"})
            self.assertEqual(201, committed.status_code, committed.text)
            created = committed.json()
            self.assertEqual("HTTP Copy", created["name"])
            self.assertIsNone(created["project_id"])
            self.assertEqual("idle", created["session"]["status"])
            self.assertFalse(staged.exists())

            missing = client.post(f"/api/sessions/import/{'f' * 32}")
            self.assertEqual(404, missing.status_code)

            # Preview then discard removes the staged upload.
            second = client.post("/api/sessions/import/preview", content=payload)
            self.assertEqual(200, second.status_code)
            second_id = second.json()["import_id"]
            discarded = client.delete(f"/api/sessions/import/{second_id}")
            self.assertEqual(200, discarded.status_code)
            self.assertFalse((self.core.state_root / "import-staging" / f"{second_id}.angelus-session").exists())

    def test_http_error_statuses_and_upload_limit(self) -> None:
        with self._client() as client:
            with patch.object(self.core.execution_service, "status", return_value=SimpleNamespace(state=ExecutionState.RUNNING)):
                running = client.get(f"/api/sessions/{self.session_id}/export")
            self.assertEqual(409, running.status_code)

            invalid = client.post("/api/sessions/import/preview", content=b"not a zip")
            self.assertEqual(422, invalid.status_code)

            with patch(
                "angelus.api.session_archive.MAX_ARCHIVE_BYTES", 10
            ):
                oversized = client.post(
                    "/api/sessions/import/preview", content=b"x" * 32,
                    headers={"Content-Length": "32"},
                )
            self.assertEqual(413, oversized.status_code)

            unknown = client.get("/api/sessions/session_missing/export")
            self.assertEqual(404, unknown.status_code)


if __name__ == "__main__":
    unittest.main()
