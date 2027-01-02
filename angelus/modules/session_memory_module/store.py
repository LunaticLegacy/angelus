"""Immutable snapshots and handoffs for explicit cross-Session retrieval.

Serialization: every document this store publishes is written inside the leaf
writer lock of the document it belongs to
(:func:`angelus.modules.settings_module.json_store.document_write_lock`), so no
store state lock exists and no Angelus state lock ever spans the fsync inside
``write_json``.  ``memory-manifest.json`` is the manifest family's serialization
point: the previous generation is read, the next one is allocated and both
documents are published inside that one lock, which is what gives concurrent
snapshots distinct, monotonically published generations and keeps another
writer of the same pointer document from losing an update.  A handoff is
published under its own document's lock, so the existence check and the write
stay one indivisible step.  Readers stay lock-free because publishing is an
atomic replace.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..settings_module.json_store import document_write_lock, read_json, write_json
from ..session_module import validate_session_id


class SessionMemoryError(ValueError):
    """Safe rejection of an invalid or unauthorized memory operation."""


class SessionMemoryStore:
    """Build immutable evidence manifests from current Angelus state."""

    def __init__(self, state_root: Path, project_root: Callable[[str], Path | None]) -> None:
        self._root = state_root / "sessions"
        self._project_root = project_root

    def snapshot(self, session_id: str) -> dict[str, Any]:
        """Collect current state and publish it as one immutable manifest.

        Collection reads SQLite rows, decompresses tool-result artifacts and
        hashes their bytes, so it runs entirely before any lock is taken.  The
        critical section is the pointer document's writer leaf lock: it owns
        reading the previous generation, allocating the next one and publishing
        both manifest documents, so those steps stay indivisible and concurrent
        snapshots get distinct, monotonically published generations.  No store
        state lock is taken here, so no state lock covers the fsync inside
        ``write_json``.
        """
        root = self._session_root(session_id)
        evidence = self._context_evidence(root)
        artifacts = self._artifacts(root, session_id)
        pointer = root / "memory-manifest.json"
        with document_write_lock(pointer):
            latest = read_json(pointer, {})
            generation = int(latest.get("generation", 0)) + 1 if isinstance(latest, dict) else 1
            manifest = {"schema_version": 1, "session_id": session_id, "generation": generation,
                        "created_at": time.time(), "evidence": evidence, "artifacts": artifacts}
            # The generation document is derived from this very read and is
            # immutable once published, so it is written inside the pointer's
            # lock instead of taking a second writer lock of its own.
            write_json(root / f"memory-manifest.{generation}.json", manifest)
            write_json(pointer, manifest)
        return manifest

    def manifest(self, session_id: str, generation: int | None = None) -> dict[str, Any]:
        """Read one published manifest without blocking snapshot publication.

        Every manifest is published by an atomic replace and each generation
        document is immutable once written, so a plain read already observes a
        complete manifest; falling back to a new snapshot keeps its own short
        critical section.
        """
        root = self._session_root(session_id)
        path = root / (f"memory-manifest.{generation}.json" if generation else "memory-manifest.json")
        value = read_json(path, None)
        if not isinstance(value, dict):
            return self.snapshot(session_id) if generation is None else self._missing()
        return value

    def create_handoff(self, session_id: str, handoff: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(handoff, dict):
            raise SessionMemoryError("handoff must be an object")
        # The source manifest is collected and published by the snapshot path,
        # which owns its own short critical section.
        manifest = self.snapshot(session_id)
        handoff_id = str(handoff.get("handoff_id") or uuid4().hex)
        if not handoff_id.replace("-", "").replace("_", "").isalnum():
            raise SessionMemoryError("invalid handoff id")
        value = {**handoff, "schema_version": 1, "handoff_id": handoff_id,
                 "source": {"session_id": session_id, "generation": manifest["generation"]},
                 "created_at": time.time()}
        path = self._session_root(session_id) / "handoffs" / f"{handoff_id}.json"
        with document_write_lock(path):
            # Handoffs are immutable, so the existence check and the publish
            # stay one indivisible step inside this document's writer leaf
            # lock: a concurrent creator using the same id is rejected instead
            # of overwriting a stored handoff, and no store state lock covers
            # the fsync inside ``write_json``.
            if path.exists():
                raise SessionMemoryError("handoff is immutable and already exists")
            write_json(path, value)
        return value

    def read_handoff(self, session_id: str, handoff_id: str) -> dict[str, Any]:
        """Return one stored handoff without blocking handoff publication.

        A handoff document is immutable and published by an atomic replace, so
        a plain read observes either the complete handoff or no file at all.
        """
        if not handoff_id.replace("-", "").replace("_", "").isalnum():
            raise SessionMemoryError("invalid handoff id")
        value = read_json(self._session_root(session_id) / "handoffs" / f"{handoff_id}.json", None)
        if not isinstance(value, dict):
            raise SessionMemoryError("handoff not found")
        return value

    def copy_artifact(self, source_session: str, artifact_id: str, target_session: str) -> dict[str, Any]:
        manifest = self.manifest(source_session)
        artifact = next((item for item in manifest["artifacts"] if item["artifact_id"] == artifact_id), None)
        if artifact is None:
            raise SessionMemoryError("artifact not found")
        source = self._artifact_source(source_session, artifact)
        digest = artifact.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise SessionMemoryError("artifact digest is invalid")
        target = self._session_root(target_session) / "imported-artifacts" / digest
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = self._artifact_bytes(source, self._artifact_encoding(artifact))
        except OSError as exc:
            raise SessionMemoryError("artifact bytes unavailable") from exc
        if hashlib.sha256(data).hexdigest() != digest:
            raise SessionMemoryError("artifact digest mismatch")
        temporary = target.with_name(f".{digest}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(data)
            temporary.chmod(0o400)
            os.replace(temporary, target)
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        return {**{k: v for k, v in artifact.items() if k != "relative_path"}, "readonly_copy": str(target)}

    @staticmethod
    def _artifact_bytes(path: Path, storage_encoding: str) -> bytes:
        """Return original bytes according to the artifact's storage encoding.

        A file named ``.gz`` is not necessarily Angelus-encoded: user uploads
        may legitimately contain gzip data as their original bytes.  Only the
        explicit internal storage encoding triggers transparent decompression.
        """
        if storage_encoding == "identity":
            return path.read_bytes()
        if storage_encoding == "gzip":
            try:
                return gzip.decompress(path.read_bytes())
            except (OSError, EOFError, gzip.BadGzipFile) as exc:
                raise SessionMemoryError("artifact bytes unavailable") from exc
        raise SessionMemoryError("artifact storage encoding is invalid")

    @staticmethod
    def _internal_gzip_relative(relative: object) -> bool:
        """Return whether a path is an Angelus tool-result gzip artifact."""
        if not isinstance(relative, str):
            return False
        parts = Path(relative).parts
        return (
            len(parts) == 4
            and parts[0] == "executions"
            and parts[2] == "tool-results"
            and re.fullmatch(r"[0-9a-f]{64}\.txt\.gz", parts[3]) is not None
        )

    def _artifact_encoding(self, artifact: dict[str, Any]) -> str:
        encoding = artifact.get("storage_encoding")
        if encoding in {"identity", "gzip"}:
            return encoding
        if encoding is not None:
            raise SessionMemoryError("artifact storage encoding is invalid")
        # Older memory manifests predate the explicit encoding field.  Only
        # Angelus's own tool-result gzip layout may be decoded transparently.
        relative = artifact.get("relative_path")
        return "gzip" if self._internal_gzip_relative(relative) else "identity"

    def _artifact_source(self, source_session: str, artifact: dict[str, Any]) -> Path:
        """Resolve one artifact path confined to its Session-owned roots.

        A project manifest lives in user-editable storage, so ``relative_path`` is
        untrusted input: absolute paths, traversal parts and symlink escapes are
        rejected before any bytes are copied.
        """
        relative = artifact.get("relative_path")
        if not isinstance(relative, str) or not relative.strip():
            raise SessionMemoryError("artifact bytes unavailable")
        candidate = Path(relative)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise SessionMemoryError("artifact path is outside the Session")
        session_root = self._session_root(source_session)
        roots: list[tuple[Path, bool]] = [(session_root, True)]
        project = self._project_root(source_session)
        if project is not None:
            roots.insert(0, (Path(project), False))
        for root, is_session_root in roots:
            try:
                resolved_root = root.resolve()
                candidates = [candidate]
                if (
                    is_session_root
                    and len(candidate.parts) == 4
                    and candidate.parts[0] == "executions"
                    and candidate.parts[2] == "tool-results"
                    and candidate.name.endswith(".txt")
                ):
                    # A legacy snapshot can predate the offline compression
                    # that replaced ``<digest>.txt`` with ``<digest>.txt.gz``.
                    candidates.append(candidate.with_name(candidate.name + ".gz"))
                for item in candidates:
                    source = (resolved_root / item).resolve()
                    if source.is_file() and source.is_relative_to(resolved_root):
                        return source
            except OSError:
                continue
        raise SessionMemoryError("artifact bytes unavailable")

    def _session_root(self, session_id: str) -> Path:
        return self._root / validate_session_id(session_id)

    def _context_evidence(self, root: Path) -> list[dict[str, Any]]:
        evidence: list[dict[str, Any]] = []
        for pointer in sorted((root / "agents").glob("*/context.json")) if (root / "agents").is_dir() else ():
            metadata = read_json(pointer, {})
            database = metadata.get("database") if isinstance(metadata, dict) else None
            if not isinstance(database, str):
                continue
            path = pointer.parent / database
            if not path.is_file():
                continue
            try:
                with closing(sqlite3.connect(path, timeout=30)) as connection:
                    connection.execute("PRAGMA busy_timeout = 30000")
                    rows = connection.execute("SELECT timeline, payload FROM messages ORDER BY timeline").fetchall()
            except (sqlite3.Error, OSError):
                continue
            for timeline, payload in rows:
                try: item = json.loads(payload)
                except (TypeError, json.JSONDecodeError): continue
                content = str(item.get("content", ""))
                digest = hashlib.sha256(f"{pointer.parent.name}:{timeline}:{content}".encode()).hexdigest()[:24]
                evidence.append({"evidence_id": f"message-{digest}", "agent": pointer.parent.name,
                                 "kind": "message", "timeline": timeline, "role": item.get("role", ""),
                                 "summary": content[:400], "body": content[:12000]})
        for path in sorted((root / "handoffs").glob("*.json")) if (root / "handoffs").is_dir() else ():
            value = read_json(path, {})
            text = json.dumps(value, ensure_ascii=False)
            evidence.append({"evidence_id": f"handoff-{path.stem}", "kind": "handoff", "timeline": 0,
                             "summary": str(value.get("title", path.stem))[:400], "body": text[:12000]})
        return evidence

    def _artifacts(self, root: Path, session_id: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        project = self._project_root(session_id)
        if project is not None:
            user_manifest = read_json(project / "attachments" / "manifest.json", {})
            if isinstance(user_manifest, dict):
                for item in user_manifest.values():
                    if isinstance(item, dict) and isinstance(item.get("artifact_id"), str):
                        # Project attachments are user files: their bytes are
                        # always copied verbatim, even when named ``.gz``.
                        # An untrusted manifest cannot assert internal gzip.
                        entry = dict(item)
                        entry["storage_encoding"] = "identity"
                        result.append(entry)
        for path in sorted((root / "executions").glob("*/tool-results/*")) if (root / "executions").is_dir() else ():
            if not path.is_file() or path.name.startswith("."): continue
            relative = path.relative_to(root).as_posix()
            compressed = path.name.endswith(".txt.gz")
            try:
                data = self._artifact_bytes(path, "gzip" if compressed else "identity")
            except OSError as exc:
                raise SessionMemoryError("artifact bytes unavailable") from exc
            digest = hashlib.sha256(data).hexdigest()
            identity_relative = relative[:-3] if compressed else relative
            logical_name = path.name[:-3] if compressed else path.name
            result.append({"artifact_id": hashlib.sha256(f"{session_id}:{identity_relative}".encode()).hexdigest()[:24],
                           "logical_name": logical_name, "sha256": digest, "size": len(data),
                           "storage_encoding": "gzip" if compressed else "identity",
                           "relative_path": relative})
        return result

    @staticmethod
    def _missing() -> dict[str, Any]:
        raise SessionMemoryError("snapshot generation is unavailable")
