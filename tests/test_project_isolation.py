"""Project-boundary enforcement for Session memory, artifacts and handoffs."""

from __future__ import annotations

from dataclasses import replace
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from angelus.core import AngelusCore
from angelus.modules.session_memory_module.store import SessionMemoryError, SessionMemoryStore
from angelus.modules.session_memory_module.tool_provider import SessionMemoryToolProvider
from angelus.modules.tool_module import ToolPolicy

_TOOL_NAMES = frozenset({
    "search_session_memory",
    "read_session_memory",
    "search_session_artifacts",
    "open_session_artifact",
    "create_session_handoff",
    "read_session_handoff",
})
_GRANT_KEYS = (
    "session_memory_search_sessions",
    "session_memory_read_sessions",
    "session_artifact_search_sessions",
    "session_artifact_open_sessions",
)


def _workspace(root: Path, name: str) -> Path:
    """Create one user project directory for a test Session."""
    path = root / "workspaces" / name
    path.mkdir(parents=True)
    return path


def _grant(core: AngelusCore, session_id: str, sources: list[str]) -> None:
    """Persist legacy cross-Session grants for one Session profile."""
    profile = core.run_profiles.effective(session_id)
    for key in _GRANT_KEYS:
        profile[key] = list(sources)
    core.run_profiles.replace_session(session_id, profile)


def _tools(core: AngelusCore, session_id: str) -> dict[str, object]:
    """Materialize Session-memory tools for one Session coordinator."""
    provider = SessionMemoryToolProvider(core)
    policy = ToolPolicy(frozenset({"session_memory"}), _TOOL_NAMES)
    return {tool.name: tool for tool in provider.materialize(core.sessions.get(session_id), policy, "coordinator")}


class SessionMemoryProjectIsolationTests(unittest.TestCase):
    """Old grants and bare Session IDs never cross a project boundary."""

    def _core(self, root: Path) -> AngelusCore:
        core = AngelusCore(state_root=root / "state")
        core.project_service.create_project("First", "first")
        core.project_service.create_project("Second", "second")
        core.session_service.create("alpha", "Alpha", _workspace(root, "alpha"), "first")
        core.session_service.create("beta", "Beta", _workspace(root, "beta"), "first")
        core.session_service.create("gamma", "Gamma", _workspace(root, "gamma"), "second")
        return core

    def test_cross_project_grants_reject_every_session_memory_tool(self) -> None:
        """A grant naming another project's Session cannot read, copy or handoff."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            _grant(core, "alpha", ["beta", "gamma"])
            tools = _tools(core, "alpha")

            with self.assertRaises(SessionMemoryError):
                tools["search_session_memory"].handler(query="x", session_ids=["gamma"])
            with self.assertRaises(SessionMemoryError):
                tools["read_session_memory"].handler(session_id="gamma", evidence_ids=[])
            with self.assertRaises(SessionMemoryError):
                tools["search_session_artifacts"].handler(session_id="gamma", query="x")
            with self.assertRaises(SessionMemoryError):
                tools["open_session_artifact"].handler(session_id="gamma", artifact_id="a" *24)
            with self.assertRaises(SessionMemoryError):
                tools["read_session_handoff"].handler(session_id="gamma", handoff_id="handoff-1")

    def test_default_search_scans_only_same_project_grants(self) -> None:
        """An implicit search skips granted Sessions outside the caller's project."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            _grant(core, "alpha", ["beta", "gamma"])
            tools = _tools(core, "alpha")

            payload = json.loads(tools["search_session_memory"].handler(query="anything"))

            self.assertEqual(payload, {"results": []})
            self.assertTrue((core.state_root / "sessions" / "beta" / "memory-manifest.json").is_file())
            self.assertFalse((core.state_root / "sessions" / "gamma" / "memory-manifest.json").exists())
            json.loads(tools["search_session_memory"].handler(query="anything", session_ids=["beta"]))

    def test_same_project_source_still_needs_its_own_grant(self) -> None:
        """The project boundary adds to the profile grant; it never replaces it."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            _grant(core, "alpha", ["gamma"])
            tools = _tools(core, "alpha")

            with self.assertRaises(SessionMemoryError):
                tools["read_session_memory"].handler(session_id="beta", evidence_ids=[])

    def test_unassigned_session_matches_only_itself(self) -> None:
        """An unassigned legacy Session cannot reach any other Session."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            core.workspaces.replace(replace(core.workspaces.get("alpha"), project_id=None))
            _grant(core, "alpha", ["alpha", "beta"])
            tools = _tools(core, "alpha")

            with self.assertRaises(SessionMemoryError):
                tools["read_session_memory"].handler(session_id="beta", evidence_ids=[])
            payload = json.loads(tools["read_session_memory"].handler(session_id="alpha", evidence_ids=[]))
            self.assertEqual(payload["session_id"], "alpha")


class ArtifactPathConfinementTests(unittest.TestCase):
    """Artifact copies resolve only files under the source Session-owned roots."""

    @staticmethod
    def _core(root: Path) -> AngelusCore:
        core = AngelusCore(state_root=root / "state")
        core.session_service.create("alpha", "Alpha", _workspace(root, "alpha"))
        core.session_service.create("beta", "Beta", _workspace(root, "beta"))
        return core

    @staticmethod
    def _forget_snapshot(core: AngelusCore, session_id: str) -> None:
        for path in (core.state_root / "sessions" / session_id).glob("memory-manifest*.json"):
            path.unlink()

    @staticmethod
    def _store(core: AngelusCore) -> SessionMemoryStore:
        return SessionMemoryStore(
            core.state_root,
            lambda session_id: core.workspaces.get(session_id).project_path,
        )

    def test_manifest_traversal_and_absolute_paths_are_rejected(self) -> None:
        """A user-editable manifest cannot point an artifact copy outside the project."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            project = core.workspaces.get("alpha").project_path
            secret = root / "secret.txt"
            secret.write_text("outside", encoding="utf-8")
            digest = hashlib.sha256(b"outside").hexdigest()
            attachments = project / "attachments"
            attachments.mkdir(parents=True)
            manifest = attachments / "manifest.json"
            store = self._store(core)

            manifest.write_text(json.dumps({"escape": {
                "artifact_id": "escape", "logical_name": "secret.txt", "sha256": digest,
                "size":7, "relative_path": "../secret.txt",
            }}), encoding="utf-8")
            with self.assertRaises(SessionMemoryError):
                store.copy_artifact("alpha", "escape", "alpha")

            self._forget_snapshot(core, "alpha")
            manifest.write_text(json.dumps({"escape": {
                "artifact_id": "escape", "logical_name": "secret.txt", "sha256": digest,
                "size":7, "relative_path": str(secret),
            }}), encoding="utf-8")
            with self.assertRaises(SessionMemoryError):
                store.copy_artifact("alpha", "escape", "alpha")

    def test_symlink_escape_and_invalid_digest_are_rejected(self) -> None:
        """A symlink target outside the project and an unsafe digest never copy."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            project = core.workspaces.get("alpha").project_path
            secret = root / "secret.txt"
            secret.write_text("outside", encoding="utf-8")
            link = project / "link.txt"
            link.symlink_to(secret)
            attachments = project / "attachments"
            attachments.mkdir(parents=True)
            manifest = attachments / "manifest.json"
            store = self._store(core)

            manifest.write_text(json.dumps({"link": {
                "artifact_id": "link", "logical_name": "link.txt",
                "sha256": hashlib.sha256(b"outside").hexdigest(), "size":7, "relative_path": "link.txt",
            }}), encoding="utf-8")
            with self.assertRaises(SessionMemoryError):
                store.copy_artifact("alpha", "link", "alpha")

            self._forget_snapshot(core, "alpha")
            inside = project / "inside.txt"
            inside.write_text("inside", encoding="utf-8")
            manifest.write_text(json.dumps({"bad": {
                "artifact_id": "bad", "logical_name": "inside.txt",
                "sha256": "../../outside-digest", "size":6, "relative_path": "inside.txt",
            }}), encoding="utf-8")
            with self.assertRaises(SessionMemoryError):
                store.copy_artifact("alpha", "bad", "alpha")

    def test_user_gzip_attachment_is_copied_verbatim_and_digest_checked(self) -> None:
        """A user .gz file is original data, never transparently decompressed."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            project = core.workspaces.get("alpha").project_path
            original = gzip.compress(b"example", mtime=0)
            digest = hashlib.sha256(original).hexdigest()
            holder = project / "attachments" / digest
            holder.mkdir(parents=True)
            source = holder / "file.gz"
            source.write_bytes(original)
            (project / "attachments" / "manifest.json").write_text(json.dumps({"gz": {
                "artifact_id": "gz", "logical_name": "file.gz", "sha256": digest,
                "size": len(original), "relative_path": f"attachments/{digest}/file.gz",
            }}), encoding="utf-8")
            store = self._store(core)
            artifact = store.manifest("alpha")["artifacts"][0]
            self.assertEqual("identity", artifact["storage_encoding"])

            result = store.copy_artifact("alpha", "gz", "beta")

            copied = Path(result["readonly_copy"])
            self.assertEqual(original, copied.read_bytes())
            self.assertEqual(digest, hashlib.sha256(copied.read_bytes()).hexdigest())
            self.assertEqual(len(original), result["size"])

            source.write_bytes(b"tampered bytes")
            with self.assertRaisesRegex(SessionMemoryError, "digest mismatch"):
                store.copy_artifact("alpha", "gz", "beta")

    def test_confined_artifact_copies_with_a_valid_digest(self) -> None:
        """A legitimate manifest entry still copies its immutable readonly bytes."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = self._core(root)
            project = core.workspaces.get("alpha").project_path
            data = b"hello artifact"
            digest = hashlib.sha256(data).hexdigest()
            holder = project / "attachments" / "holder"
            holder.mkdir(parents=True)
            (holder / "note.txt").write_bytes(data)
            (project / "attachments" / "manifest.json").write_text(json.dumps({"ok": {
                "artifact_id": "ok", "logical_name": "note.txt", "sha256": digest,
                "size": len(data), "relative_path": "attachments/holder/note.txt",
            }}), encoding="utf-8")
            store = self._store(core)

            result = store.copy_artifact("alpha", "ok", "beta")

            self.assertEqual(result["sha256"], digest)
            self.assertEqual(Path(result["readonly_copy"]).read_bytes(), data)
            self.assertNotIn("relative_path", result)
