"""Portable Angelus Session archive export, validation, preview and import.

The archive is a single ZIP file with a ``manifest.json`` envelope and a
``session/`` tree mirroring the durable Session state directory.  Export uses
SQLite's backup API so every database is a transactionally consistent snapshot
without ``-wal``/``-shm`` sidecars.  Import validates the complete archive
before creating any durable Session, and rolls back every created directory or
catalog entry if registration fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import hashlib
import io
import json
import math
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import threading
import time
import uuid
import zipfile
from typing import TYPE_CHECKING, Any

from ..execution_module.state import is_active_state
from ..execution_module.trace_store import TraceStore
from ..workspace_module import Workspace

if TYPE_CHECKING:
    from ...core import AngelusCore


ARCHIVE_FORMAT = "angelus.session-archive"
ARCHIVE_VERSION = 1
ARCHIVE_MEDIA_TYPE = "application/vnd.angelus.session+zip"
ARCHIVE_SUFFIX = ".angelus-session"

MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
MAX_FILES = 50_000
_MAX_MANIFEST_BYTES = 32 * 1024 * 1024
_MAX_JSON_METADATA_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class ArchiveValidationPolicy:
    """Shared limits used by both export and import validation."""

    max_archive_bytes: int
    max_uncompressed_bytes: int
    max_files: int
    max_manifest_bytes: int
    max_json_metadata_bytes: int


def _archive_policy() -> ArchiveValidationPolicy:
    """Read current module limits so tests and operators can override them."""
    return ArchiveValidationPolicy(
        max_archive_bytes=MAX_ARCHIVE_BYTES,
        max_uncompressed_bytes=MAX_UNCOMPRESSED_BYTES,
        max_files=MAX_FILES,
        max_manifest_bytes=_MAX_MANIFEST_BYTES,
        max_json_metadata_bytes=_MAX_JSON_METADATA_BYTES,
    )


_IMPORT_ID = re.compile(r"^[0-9a-f]{32}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_FILENAME_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]+')
_WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul", *(f"com{index}" for index in range(1, 10)),
     *(f"lpt{index}" for index in range(1, 10))}
)

_TOP_LEVEL_FILES = {
    "metadata.json",
    "run-profile.json",
    "preferences.json",
    "notes.sqlite3",
    "trace.json",
    "trace.sqlite3",
}
_TOP_LEVEL_DIRS = {"agents", "console", "executions", "pics", "workspace"}
_SQLITE_SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
_SENSITIVE_KEYS = {
    "apikey",
    "authorization",
    "accesstoken",
    "refreshtoken",
    "token",
    "bearertoken",
    "secret",
    "clientsecret",
    "oauthclientsecret",
    "oauthtoken",
    "oauthrefreshtoken",
    "password",
    "passwd",
    "privatekey",
    "credential",
    "credentials",
    "cookie",
    "cookies",
}


class SessionArchiveError(ValueError):
    """A Session archive is malformed, unsupported, unsafe or corrupt."""


class SessionArchiveConflict(RuntimeError):
    """The requested Session cannot be exported while it is active."""


@dataclass(frozen=True)
class ExportedSessionArchive:
    """One completed export ready to be streamed to a client."""

    filename: str
    media_type: str
    data: bytes
    manifest: dict[str, Any]


@dataclass(frozen=True)
class _ArchiveJob:
    """One in-flight archive job that owns a resource key.

    Attributes:
        state: Lifecycle state held while the heavy work runs
            (``archiving``, ``previewing`` or ``importing``).
        token: Opaque per-attempt token so only the owner can release the key.
    """

    state: str
    token: str


@dataclass(frozen=True)
class _InspectedArchive:
    """Validated archive facts shared by preview and commit."""

    path: Path
    archive_size: int
    manifest: dict[str, Any]
    metadata: dict[str, Any]
    preferences: dict[str, Any] | None
    total_uncompressed: int
    warnings: tuple[str, ...]


def _archive_filename(name: object, session_id: str) -> str:
    """Build a browser-safe archive filename from the Session display name."""
    raw = str(name or "").strip() or session_id
    cleaned = _FILENAME_INVALID.sub("_", raw).strip(" .")
    if not cleaned:
        cleaned = session_id
    if cleaned.split(".", 1)[0].casefold() in _WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"
    while len(cleaned.encode("utf-8")) > 180:
        cleaned = cleaned[:-1]
    cleaned = cleaned.rstrip(" .") or session_id
    return f"{cleaned}{ARCHIVE_SUFFIX}"


def _safe_timestamp(value: object, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return float(fallback)


def _normalized_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _is_sensitive_key(key: str) -> bool:
    normalized = _normalized_key(key)
    if normalized in _SENSITIVE_KEYS:
        return True
    return any(
        normalized.endswith(suffix)
        for suffix in ("apikey", "accesstoken", "refreshtoken", "secret", "password", "privatekey")
    ) and normalized not in {"maxtokens", "mintokens", "totaltokens", "inputtokens", "outputtokens"}


def _redact_value(value: Any, prefix: str, redactions: list[dict[str, str]]) -> Any:
    """Recursively remove credential-like object keys and record their paths."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if _is_sensitive_key(str(key)):
                redactions.append({"path": prefix or "$", "field": str(key)})
                continue
            result[key] = _redact_value(item, path, redactions)
        return result
    if isinstance(value, list):
        return [_redact_value(item, f"{prefix}[{index}]", redactions) for index, item in enumerate(value)]
    return value


def _redact_document(value: Any, path: str, redactions: list[dict[str, str]]) -> tuple[Any, bool]:
    before = len(redactions)
    redacted = _redact_value(value, "", redactions)
    changed = len(redactions) > before
    if changed:
        for item in redactions[before:]:
            item["path"] = path
    return redacted, changed


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")


def _is_safe_member_name(name: object) -> bool:
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name or ":" in name:
        return False
    if name.startswith("/") or name.endswith("/"):
        return False
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return False
    return True


def _is_allowed_session_path(relative: str) -> bool:
    """Return whether a path below ``session/`` is part of the archive schema."""
    if not relative.startswith("session/"):
        return False
    parts = relative.split("/")
    if len(parts) < 2:
        return False
    if parts[1] in _TOP_LEVEL_FILES:
        return len(parts) == 2
    if parts[1] in _TOP_LEVEL_DIRS:
        return len(parts) >= 3
    return False


def _sqlite_sidecar(path: Path) -> bool:
    name = path.name.lower()
    return any(name.endswith(suffix) for suffix in _SQLITE_SIDECAR_SUFFIXES)


def _backup_sqlite(source: Path, destination: Path) -> tuple[int, str]:
    """Create a consistent standalone SQLite snapshot and verify it."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        source_uri = f"{source.resolve().as_uri()}?mode=ro"
        try:
            src = sqlite3.connect(source_uri, uri=True, timeout=30)
            src.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        except sqlite3.Error:
            try:
                src.close()
            except Exception:
                pass
            src = sqlite3.connect(str(source), timeout=30)
        dst = sqlite3.connect(str(destination), timeout=30)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
            check = dst.execute("PRAGMA quick_check").fetchone()
            if not check or check[0] != "ok":
                raise SessionArchiveError(f"SQLite quick_check failed for {source.name}")
            version = int(dst.execute("PRAGMA user_version").fetchone()[0])
        finally:
            dst.close()
            src.close()
    except sqlite3.Error as exc:
        raise SessionArchiveError(f"Unable to snapshot SQLite database {source.name}: {exc}") from exc
    for suffix in _SQLITE_SIDECAR_SUFFIXES:
        sidecar = destination.with_name(destination.name + suffix)
        try:
            sidecar.unlink()
        except FileNotFoundError:
            pass
    return version, "ok"


def _quick_check_sqlite(path: Path) -> int:
    try:
        connection = sqlite3.connect(str(path), timeout=10)
        try:
            row = connection.execute("PRAGMA quick_check").fetchone()
            if not row or row[0] != "ok":
                raise SessionArchiveError(f"SQLite quick_check failed for {path.name}")
            return int(connection.execute("PRAGMA user_version").fetchone()[0])
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise SessionArchiveError(f"Invalid SQLite database {path.name}: {exc}") from exc


def _iter_regular_files(root: Path) -> tuple[list[tuple[Path, str]], list[str]]:
    """Walk a tree without following symlinks and return safe relative files."""
    files: list[tuple[Path, str]] = []
    skipped: list[str] = []
    if not root.is_dir() or root.is_symlink():
        return files, skipped
    for directory, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(directory)
        dirnames[:] = sorted(name for name in dirnames if not (current / name).is_symlink())
        for dirname in dirnames:
            candidate = current / dirname
            if candidate.is_symlink():
                skipped.append(candidate.relative_to(root).as_posix())
        for filename in sorted(filenames):
            path = current / filename
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                skipped.append(relative)
                continue
            if not path.is_file():
                skipped.append(relative)
                continue
            if _sqlite_sidecar(path):
                continue
            if not _is_safe_member_name(relative):
                skipped.append(relative)
                continue
            files.append((path, relative))
    return files, skipped


def _replace_artifact_prefix(value: Any, old_prefix: str, new_prefix: str) -> tuple[Any, bool]:
    """Recursively replace one artifact URI prefix in JSON string values."""
    if isinstance(value, str):
        if old_prefix in value:
            return value.replace(old_prefix, new_prefix), True
        return value, False
    if isinstance(value, list):
        changed = False
        result = []
        for item in value:
            replacement, item_changed = _replace_artifact_prefix(item, old_prefix, new_prefix)
            result.append(replacement)
            changed = changed or item_changed
        return result, changed
    if isinstance(value, dict):
        changed = False
        result = {}
        for key, item in value.items():
            replacement, item_changed = _replace_artifact_prefix(item, old_prefix, new_prefix)
            result[key] = replacement
            changed = changed or item_changed
        return result, changed
    return value, False


# Explicit allowlists for Angelus-owned databases and the text columns that can
# contain artifact references. User workspace files are never rewritten.
_NOTE_SQLITE_COLUMNS: dict[str, tuple[str, ...]] = {
    "notes": ("title", "content", "tags"),
}
_CONTEXT_SQLITE_COLUMNS: dict[str, tuple[str, ...]] = {
    "messages": ("payload",),
    "archive": ("payload",),
    "tool_results": ("payload",),
    "summaries": ("abstract",),
    "compactions": ("plan_json", "boundary_json", "error_json"),
    "compaction_attempts": ("request_json", "raw_response", "error_json"),
    "context_state": ("handler_state_json",),
}


def _internal_sqlite_targets(session_root: Path) -> list[tuple[Path, dict[str, tuple[str, ...]]]]:
    """Return Angelus-managed SQLite databases and their allowed text columns."""
    targets: list[tuple[Path, dict[str, tuple[str, ...]]]] = []
    root_notes = session_root / "notes.sqlite3"
    if root_notes.is_file() and not root_notes.is_symlink():
        targets.append((root_notes, _NOTE_SQLITE_COLUMNS))
    agents_root = session_root / "agents"
    if agents_root.is_dir() and not agents_root.is_symlink():
        for agent_dir in sorted(agents_root.iterdir()):
            if not agent_dir.is_dir() or agent_dir.is_symlink():
                continue
            agent_notes = agent_dir / "notes.sqlite3"
            if agent_notes.is_file() and not agent_notes.is_symlink():
                targets.append((agent_notes, _NOTE_SQLITE_COLUMNS))
            context_db = agent_dir / "context.json.sqlite3"
            if context_db.is_file() and not context_db.is_symlink():
                targets.append((context_db, _CONTEXT_SQLITE_COLUMNS))
    return targets


def _rewrite_sqlite_artifact_refs(
    path: Path,
    old_prefix: str,
    new_prefix: str,
    columns_by_table: dict[str, tuple[str, ...]],
) -> None:
    """Rewrite artifact references only in explicitly allowed internal columns."""
    try:
        connection = sqlite3.connect(str(path), timeout=30)
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            for table, allowed_columns in columns_by_table.items():
                if table not in tables:
                    continue
                actual_columns = {
                    row[1] for row in connection.execute(f'PRAGMA table_info("{table}")').fetchall()
                }
                for column in allowed_columns:
                    if column not in actual_columns:
                        continue
                    connection.execute(
                        f'UPDATE "{table}" SET "{column}" = replace("{column}", ?, ?) '
                        f'WHERE typeof("{column}")=\'text\' AND instr("{column}", ?) > 0',
                        (old_prefix, new_prefix, old_prefix),
                    )
            connection.commit()
            check = connection.execute("PRAGMA quick_check").fetchone()
            if not check or check[0] != "ok":
                raise SessionArchiveError(f"SQLite quick_check failed after rewriting {path.name}")
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise SessionArchiveError(f"Unable to rewrite Session references in {path.name}: {exc}") from exc


def _rewrite_trace_metadata(path: Path, old_id: str, new_id: str) -> None:
    """Update session_id metadata fields without touching hashed trace content."""
    try:
        connection = sqlite3.connect(str(path), timeout=30)
        try:
            rows = connection.execute(
                "SELECT execution_id, seq, metadata_json FROM events"
            ).fetchall()
            for execution_id, seq, metadata_json in rows:
                try:
                    data = json.loads(metadata_json)
                except (TypeError, json.JSONDecodeError) as exc:
                    raise SessionArchiveError("Trace event metadata is not valid JSON") from exc
                changed = False

                def visit(value: Any) -> Any:
                    nonlocal changed
                    if isinstance(value, dict):
                        result = {}
                        for key, item in value.items():
                            if key == "session_id" and item == old_id:
                                result[key] = new_id
                                changed = True
                            else:
                                result[key] = visit(item)
                        return result
                    if isinstance(value, list):
                        return [visit(item) for item in value]
                    return value

                updated = visit(data)
                if changed:
                    connection.execute(
                        "UPDATE events SET metadata_json=? WHERE execution_id=? AND seq=?",
                        (json.dumps(updated, ensure_ascii=False, sort_keys=True, separators=(",", ":")), execution_id, seq),
                    )
            connection.commit()
            check = connection.execute("PRAGMA quick_check").fetchone()
            if not check or check[0] != "ok":
                raise SessionArchiveError("Trace database failed quick_check after metadata rewrite")
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise SessionArchiveError(f"Unable to rewrite trace metadata: {exc}") from exc


def _rewrite_run_graphs(session_root: Path, old_id: str, new_id: str, old_prefix: str, new_prefix: str) -> dict[str, str]:
    """Rewrite run-graph session IDs and repair the checkpoint SHA-256 chain."""
    hashes: dict[str, str] = {}
    for execution_root in sorted((session_root / "executions").glob("*")):
        graph_dir = execution_root / "run-graph"
        if not graph_dir.is_dir():
            continue
        files: dict[str, Path] = {
            path.name: path for path in sorted(graph_dir.glob("*.json")) if path.is_file() and not path.is_symlink()
        }
        loaded: dict[str, dict[str, Any]] = {}
        for name, path in files.items():
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise SessionArchiveError(f"Invalid run-graph checkpoint {name}") from exc
            if not isinstance(value, dict):
                raise SessionArchiveError(f"Invalid run-graph checkpoint {name}")
            if value.get("session_id") == old_id:
                value["session_id"] = new_id
            value, _ = _replace_artifact_prefix(value, old_prefix, new_prefix)
            loaded[name] = value

        cache: dict[str, str] = {}
        visiting: set[str] = set()

        def resolve(name: str) -> str:
            if name in cache:
                return cache[name]
            if name in visiting:
                raise SessionArchiveError("run-graph checkpoint chain contains a cycle")
            visiting.add(name)
            document = loaded[name]
            checkpoint = document.get("checkpoint")
            reference = checkpoint.get("run_graph") if isinstance(checkpoint, dict) else None
            if isinstance(reference, dict):
                relative = reference.get("path")
                if isinstance(relative, str) and relative:
                    candidate = (execution_root / relative).resolve()
                    try:
                        resolved_root = graph_dir.resolve()
                        if candidate.parent == resolved_root and candidate.name in loaded:
                            reference["sha256"] = resolve(candidate.name)
                    except OSError:
                        pass
            data = _json_bytes(document)
            path = files[name]
            path.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            cache[name] = digest
            visiting.discard(name)
            relative_path = path.relative_to(session_root).as_posix()
            hashes[relative_path] = digest
            return digest

        for name in loaded:
            resolve(name)

        manifest_path = execution_root / "execution-manifest.json"
        if manifest_path.is_file() and not manifest_path.is_symlink():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                manifest = None
            if isinstance(manifest, dict):
                if manifest.get("session_id") == old_id:
                    manifest["session_id"] = new_id
                checkpoint = manifest.get("checkpoint")
                reference = checkpoint.get("run_graph") if isinstance(checkpoint, dict) else None
                if isinstance(reference, dict):
                    relative = reference.get("path")
                    if isinstance(relative, str) and relative:
                        candidate = (execution_root / relative).resolve()
                        try:
                            if candidate.parent == graph_dir.resolve():
                                relative_path = candidate.relative_to(session_root).as_posix()
                                if relative_path in hashes:
                                    reference["sha256"] = hashes[relative_path]
                        except OSError:
                            pass
                manifest_path.write_bytes(_json_bytes(manifest))
    return hashes


def _rewrite_generic_json_artifact_refs(session_root: Path, old_prefix: str, new_prefix: str) -> None:
    """Rewrite artifact references in non-workspace, non-hashed JSON records."""
    policy = _archive_policy()
    excluded_roots = {
        session_root / "workspace",
        session_root / "executions",
    }
    for path in sorted(session_root.rglob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        if any(path == root or root in path.parents for root in excluded_roots):
            continue
        if path.name in {"trace.json", "metadata.json", "preferences.json"}:
            continue
        try:
            if path.stat().st_size > policy.max_json_metadata_bytes:
                continue
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        updated, changed = _replace_artifact_prefix(value, old_prefix, new_prefix)
        if changed:
            path.write_bytes(_json_bytes(updated))


def _rewrite_session_references(session_root: Path, old_id: str, new_id: str) -> None:
    """Correct live Session-ID-dependent references after an ID conflict."""
    if old_id == new_id:
        return
    old_prefix = f"artifact://angelus/v1/{old_id}/"
    new_prefix = f"artifact://angelus/v1/{new_id}/"
    for path, columns_by_table in _internal_sqlite_targets(session_root):
        _rewrite_sqlite_artifact_refs(path, old_prefix, new_prefix, columns_by_table)
    trace_json = session_root / "trace.json"
    trace_db = session_root / "trace.sqlite3"
    if trace_json.is_file():
        try:
            entry = json.loads(trace_json.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SessionArchiveError("trace.json is not valid JSON") from exc
        if isinstance(entry, dict) and entry.get("session_id") == old_id:
            entry["session_id"] = new_id
            trace_json.write_bytes(_json_bytes(entry))
    if trace_db.is_file():
        _rewrite_trace_metadata(trace_db, old_id, new_id)
    _rewrite_generic_json_artifact_refs(session_root, old_prefix, new_prefix)
    _rewrite_run_graphs(session_root, old_id, new_id, old_prefix, new_prefix)


def _session_id_from_manifest(manifest: dict[str, Any]) -> str:
    source = manifest.get("source")
    if isinstance(source, dict) and isinstance(source.get("session_id"), str):
        return source["session_id"]
    if isinstance(manifest.get("session_id"), str):
        return manifest["session_id"]
    return ""


class SessionArchiveService:
    """Export and import Angelus-native Session archives.

    Every entry point is a two-phase job: the lock only claims and releases a
    resource key (``archiving``/``previewing``/``importing``) and touches
    durable Session state, while ZIP inspection, SQLite backup, hashing and
    file copies run outside it.
    """

    def __init__(self, core: "AngelusCore") -> None:
        self._core = core
        self._lock = threading.RLock()
        self._jobs: dict[tuple[str, str], _ArchiveJob] = {}

    @property
    def staging_root(self) -> Path:
        root = (self._core.state_root / "import-staging").resolve()
        if root.exists() and (root.is_symlink() or not root.is_dir()):
            raise SessionArchiveError("Session import staging path is not a directory")
        root.mkdir(parents=True, exist_ok=True)
        return root

    def new_import_id(self) -> str:
        return uuid.uuid4().hex

    def pending_upload_path(self, import_id: str) -> Path:
        self._validate_import_id(import_id)
        return self.staging_root / f"{import_id}.part"

    def _staged_path(self, import_id: str) -> Path:
        self._validate_import_id(import_id)
        return self.staging_root / f"{import_id}{ARCHIVE_SUFFIX}"

    @staticmethod
    def _validate_import_id(import_id: str) -> str:
        if not isinstance(import_id, str) or not _IMPORT_ID.fullmatch(import_id):
            raise KeyError(import_id)
        return import_id

    @staticmethod
    def _session_key(session_id: str) -> tuple[str, str]:
        """Build the job key guarding one durable Session state directory."""
        return ("session", session_id)

    @staticmethod
    def _import_key(import_id: str) -> tuple[str, str]:
        """Build the job key guarding one staged archive upload."""
        return ("import", import_id)

    def _begin_job(self, key: tuple[str, str], state: str, error: Exception) -> str:
        """Claim one resource key before leaving the lock for heavy work.

        Args:
            key: Resource identity that must not be touched concurrently.
            state: Lifecycle state recorded while the job runs.
            error: Exception instance raised when another job owns the key.

        Returns:
            Opaque attempt token required to release the key.

        Raises:
            Exception: The supplied ``error`` when the key is already claimed.
        """
        with self._lock:
            if key in self._jobs:
                raise error
            token = uuid.uuid4().hex
            self._jobs[key] = _ArchiveJob(state, token)
            return token

    def _end_job(self, key: tuple[str, str], token: str) -> bool:
        """Release one resource key after commit or rollback.

        Args:
            key: Resource identity claimed by ``_begin_job``.
            token: Attempt token returned by that call.

        Returns:
            ``True`` when this call released the key, ``False`` when a foreign
            attempt already owns or removed it.
        """
        with self._lock:
            job = self._jobs.get(key)
            if job is None or job.token != token:
                return False
            del self._jobs[key]
            return True

    def _active(self, session_id: str) -> bool:
        if self._core.session_service.is_deleting(session_id):
            return True
        try:
            snapshot = self._core.execution_service.status(session_id)
        except Exception:
            return False
        return is_active_state(snapshot.state)

    def export_session(self, session_id: str) -> ExportedSessionArchive:
        """Build one portable archive, refusing active Sessions."""
        try:
            workspace = self._core.workspaces.get(session_id)
        except KeyError:
            raise KeyError(session_id) from None
        if self._active(session_id):
            raise SessionArchiveConflict("Running sessions must be stopped before export")
        state_path = workspace.state_path.resolve()
        sessions_root = (self._core.state_root / "sessions").resolve()
        if state_path.parent != sessions_root:
            raise SessionArchiveError("Session state path is outside the Angelus sessions root")
        if state_path.is_symlink() or (state_path.exists() and not state_path.is_dir()):
            raise SessionArchiveError("Session state path is invalid")
        if not self._core.sessions.exists(session_id):
            raise KeyError(session_id)
        # Two-phase export: the lock only claims the Session archive slot, the
        # ZIP/SQLite backup work in ``_build_export`` runs while it is free.
        key = self._session_key(session_id)
        token = self._begin_job(
            key, "archiving", SessionArchiveConflict("Session export is already in progress")
        )
        try:
            return self._build_export(session_id, workspace, state_path)
        finally:
            self._end_job(key, token)

    def _build_export(self, session_id: str, workspace: Workspace, state_path: Path) -> ExportedSessionArchive:
        now = time.time()
        created_at = _safe_timestamp(workspace.created_at, now)
        updated_at = _safe_timestamp(workspace.updated_at, created_at)
        last_activity_at = _safe_timestamp(workspace.last_activity_at, updated_at)
        name = str(workspace.name or session_id).strip() or session_id

        project_path = workspace.project_path.resolve() if workspace.project_path is not None else None
        local_workspace = state_path / "workspace"
        workspace_included = bool(project_path is not None and project_path == local_workspace.resolve())
        warnings: list[str] = []
        if not workspace_included:
            warnings.append("external_workspace_omitted")
        elif not (local_workspace.is_dir() and not local_workspace.is_symlink()):
            workspace_included = False
            warnings.append("workspace_directory_missing")

        metadata: dict[str, Any] = {
            "schema_version": 1,
            "session_id": session_id,
            "name": name,
            "created_at": created_at,
            "updated_at": updated_at,
            "last_activity_at": last_activity_at,
            "workspace_included": workspace_included,
        }

        redactions: list[dict[str, str]] = []
        sqlite_records: list[dict[str, Any]] = []
        file_records: list[dict[str, Any]] = []
        agents: set[str] = set()
        executions: set[str] = set()
        image_dirs: set[str] = set()
        workspace_files = 0
        uncompressed_total = 0
        policy = _archive_policy()
        archive_buffer = io.BytesIO()
        scratch = tempfile.TemporaryDirectory(prefix="angelus-export-", dir=str(self.staging_root))
        try:
            def reserve_entry(relative: str, size: int) -> None:
                nonlocal uncompressed_total
                if len(file_records) + 1 >= policy.max_files:
                    raise SessionArchiveError(
                        f"Session export contains too many files; the limit is {policy.max_files}"
                    )
                if uncompressed_total + size > policy.max_uncompressed_bytes:
                    raise SessionArchiveError("Session export exceeds the uncompressed size limit")
                uncompressed_total += size

            with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                def add_bytes(arcname: str, data: bytes) -> None:
                    if not _is_safe_member_name(arcname) or not _is_allowed_session_path(arcname):
                        warnings.append(f"unsafe_path_omitted:{arcname}")
                        return
                    reserve_entry(arcname, len(data))
                    archive.writestr(arcname, data)
                    file_records.append({
                        "path": arcname,
                        "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    })

                def add_file(path: Path, relative: str) -> None:
                    nonlocal workspace_files
                    arcname = f"session/{relative}"
                    if not _is_safe_member_name(arcname) or not _is_allowed_session_path(arcname):
                        warnings.append(f"unsafe_path_omitted:{arcname}")
                        return
                    try:
                        size = path.stat().st_size
                    except OSError:
                        warnings.append(f"unreadable_file_omitted:{arcname}")
                        return
                    if size > policy.max_uncompressed_bytes:
                        raise SessionArchiveError(f"Session file exceeds the archive limit: {relative}")
                    parts = relative.split("/")
                    if len(parts) >= 3 and parts[0] == "agents":
                        agents.add(parts[1])
                    if len(parts) >= 3 and parts[0] == "executions":
                        executions.add(parts[1])
                    if len(parts) >= 3 and parts[0] == "pics":
                        image_dirs.add(parts[1])
                    if len(parts) >= 2 and parts[0] == "workspace":
                        workspace_files += 1

                    if path.name.endswith(".sqlite3") and not relative.startswith("workspace/"):
                        backup_path = Path(scratch.name) / relative
                        version, check = _backup_sqlite(path, backup_path)
                        data = backup_path.read_bytes()
                        add_bytes(arcname, data)
                        sqlite_records.append({"path": arcname, "schema_version": version, "quick_check": check})
                        return

                    if relative.endswith(".json") and not relative.startswith(("executions/", "workspace/")):
                        if size > policy.max_json_metadata_bytes:
                            raise SessionArchiveError(
                                f"Session JSON metadata exceeds the archive metadata limit: {relative}"
                            )
                        try:
                            original = json.loads(path.read_text(encoding="utf-8"))
                        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                            raise SessionArchiveError(
                                f"Session JSON metadata is not valid UTF-8 JSON: {relative}"
                            ) from exc
                        redacted, changed = _redact_document(original, arcname, redactions)
                        if changed:
                            add_bytes(arcname, _json_bytes(redacted))
                            return

                    reserve_entry(relative, size)
                    archive.write(path, arcname)
                    digest = hashlib.sha256()
                    with path.open("rb") as handle:
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            digest.update(chunk)
                    file_records.append({"path": arcname, "size": size, "sha256": digest.hexdigest()})

                add_bytes("session/metadata.json", _json_bytes(metadata))

                profile_path = state_path / "run-profile.json"
                if profile_path.is_file() and not profile_path.is_symlink():
                    add_file(profile_path, "run-profile.json")

                preferences_payload: dict[str, Any] | None = None
                try:
                    preference = self._core.session_preferences.get(session_id)
                    if preference.default_connector_id is not None:
                        preferences_payload = {
                            "schema_version": 1,
                            "default_connector_id": preference.default_connector_id,
                        }
                except Exception:
                    # Preferences are optional UI convenience; a corrupt local
                    # preference record must not make the Session unexportable.
                    warnings.append("session_preferences_unreadable")
                if preferences_payload is not None:
                    preferences_redactions: list[dict[str, str]] = []
                    preferences_payload, _ = _redact_document(
                        preferences_payload, "session/preferences.json", preferences_redactions
                    )
                    for item in preferences_redactions:
                        item["path"] = "session/preferences.json"
                    redactions.extend(preferences_redactions)
                    add_bytes("session/preferences.json", _json_bytes(preferences_payload))

                top_files = ["notes.sqlite3", "trace.json", "trace.sqlite3"]
                for filename in top_files:
                    candidate = state_path / filename
                    if candidate.is_symlink():
                        warnings.append(f"symlink_omitted:session/{filename}")
                    elif candidate.is_file():
                        add_file(candidate, filename)

                if (state_path / "trace.json").exists() != (state_path / "trace.sqlite3").exists():
                    raise SessionArchiveError("Session trace entry and database must both exist")

                directory_specs = [("agents", state_path / "agents"), ("console", state_path / "console"),
                                   ("executions", state_path / "executions"), ("pics", state_path / "pics")]
                if workspace_included:
                    directory_specs.append(("workspace", local_workspace))
                for name_part, root in directory_specs:
                    if root.is_symlink():
                        warnings.append(f"symlink_omitted:session/{name_part}")
                        continue
                    files, skipped = _iter_regular_files(root)
                    for item in skipped:
                        warnings.append(f"symlink_or_unsupported_omitted:session/{name_part}/{item}")
                    for path, relative in files:
                        add_file(path, f"{name_part}/{relative}")

                contents = {
                    "workspace_included": workspace_included,
                    "agents": sorted(agents),
                    "executions": sorted(executions),
                    "images": len(image_dirs),
                    "workspace_files": workspace_files,
                    "has_trace": (state_path / "trace.json").is_file(),
                    "sqlite_databases": len(sqlite_records),
                }
                manifest: dict[str, Any] = {
                    "format": ARCHIVE_FORMAT,
                    "version": ARCHIVE_VERSION,
                    "exported_at": now,
                    "session_id": session_id,
                    "name": name,
                    "created_at": created_at,
                    "updated_at": updated_at,
                    "last_activity_at": last_activity_at,
                    "workspace_included": workspace_included,
                    "source": {
                        "session_id": session_id,
                        "name": name,
                        "created_at": created_at,
                        "updated_at": updated_at,
                        "last_activity_at": last_activity_at,
                    },
                    "contents": contents,
                    "sqlite": sorted(sqlite_records, key=lambda item: item["path"]),
                    "redactions": redactions,
                    "warnings": sorted(set(warnings)),
                    "files": sorted(file_records, key=lambda item: item["path"]),
                }
                manifest_bytes = json.dumps(
                    manifest, ensure_ascii=False, indent=2, sort_keys=True
                ).encode("utf-8")
                if len(manifest_bytes) > policy.max_manifest_bytes:
                    raise SessionArchiveError("Session archive manifest exceeds the size limit")
                archive.writestr("manifest.json", manifest_bytes)
            data = archive_buffer.getvalue()
        finally:
            scratch.cleanup()
        if len(data) > policy.max_archive_bytes:
            raise SessionArchiveError("Session archive exceeds the 512 MiB limit")
        return ExportedSessionArchive(
            filename=_archive_filename(name, session_id),
            media_type=ARCHIVE_MEDIA_TYPE,
            data=data,
            manifest=manifest,
        )

    def stage_upload(self, import_id: str, pending_path: Path) -> dict[str, Any]:
        """Publish one uploaded staging file and return its sanitized preview."""
        pending = Path(pending_path)
        staged = self._staged_path(import_id)
        if pending.resolve().parent != self.staging_root:
            raise SessionArchiveError("Upload staging path is invalid")
        if staged.is_symlink() or pending.is_symlink():
            raise SessionArchiveError("Upload staging path must not be a symlink")
        try:
            os.replace(pending, staged)
        except OSError as exc:
            raise SessionArchiveError(f"Unable to stage uploaded archive: {exc}") from exc
        try:
            return self.preview_staged(import_id)
        except BaseException:
            try:
                staged.unlink()
            except FileNotFoundError:
                pass
            raise

    def preview_staged(self, import_id: str) -> dict[str, Any]:
        """Validate one staged archive and report what import would create."""
        staged = self._staged_path(import_id)
        if not staged.is_file() or staged.is_symlink():
            raise KeyError(import_id)
        # Two-phase preview: claim the staged upload, validate the archive
        # outside the lock, then compute the payload against the locked view.
        key = self._import_key(import_id)
        token = self._begin_job(
            key, "previewing", SessionArchiveError("Session import is already in progress")
        )
        try:
            inspected = self._inspect_archive(staged)
            with self._lock:
                return self._preview_payload(import_id, inspected)
        finally:
            self._end_job(key, token)

    def discard_staged(self, import_id: str) -> None:
        """Remove one uncommitted staged archive."""
        staged = self._staged_path(import_id)
        if not staged.is_file() or staged.is_symlink():
            raise KeyError(import_id)
        key = self._import_key(import_id)
        with self._lock:
            if key in self._jobs:
                # An in-flight preview or commit owns this staging file and
                # consumes it itself, so the preview is no longer discardable.
                raise KeyError(import_id)
            staged.unlink()

    def _preview_payload(self, import_id: str, inspected: _InspectedArchive) -> dict[str, Any]:
        metadata = inspected.metadata
        manifest = inspected.manifest
        source_id = str(metadata["session_id"])
        conflict = self._session_exists(source_id)
        target_id = self._candidate_session_id(source_id) if conflict else source_id
        file_paths = [
            str(entry.get("path"))
            for entry in manifest.get("files", [])
            if isinstance(entry, dict) and isinstance(entry.get("path"), str)
        ]
        agents = sorted({parts[2] for path in file_paths if (parts := path.split("/")) and len(parts) >= 3 and parts[1] == "agents"})
        executions = sorted({parts[2] for path in file_paths if (parts := path.split("/")) and len(parts) >= 3 and parts[1] == "executions"})
        images = len({parts[2] for path in file_paths if (parts := path.split("/")) and len(parts) >= 3 and parts[1] == "pics"})
        workspace_files = sum(1 for path in file_paths if path.startswith("session/workspace/"))
        has_trace = "session/trace.json" in file_paths
        sqlite_databases = sum(1 for path in file_paths if path.endswith(".sqlite3"))
        summary = {
            "files": len(file_paths),
            "uncompressed_bytes": inspected.total_uncompressed,
            "archive_bytes": inspected.archive_size,
            "agents": agents,
            "executions": executions,
            "images": images,
            "workspace_files": workspace_files,
            "has_trace": has_trace,
            "sqlite_databases": sqlite_databases,
            "redactions": len(manifest.get("redactions", [])),
            "workspace_included": bool(metadata.get("workspace_included", False)),
        }
        target = {
            "session_id": target_id,
            "source_session_id": source_id,
            "conflict": conflict,
            "reuses_source_id": not conflict,
        }
        return {
            "import_id": import_id,
            "manifest": {
                "format": manifest.get("format"),
                "version": manifest.get("version"),
                "exported_at": manifest.get("exported_at"),
                "session_id": source_id,
                "name": metadata["name"],
                "created_at": metadata.get("created_at"),
                "updated_at": metadata.get("updated_at"),
                "last_activity_at": metadata.get("last_activity_at"),
                "workspace_included": metadata.get("workspace_included", False),
                "redactions": manifest.get("redactions", []),
                "warnings": manifest.get("warnings", []),
                "sqlite": manifest.get("sqlite", []),
            },
            "source": metadata,
            "source_session_id": source_id,
            "name": metadata["name"],
            "created_at": metadata.get("created_at"),
            "updated_at": metadata.get("updated_at"),
            "last_activity_at": metadata.get("last_activity_at"),
            "summary": summary,
            "counts": summary,
            "target": target,
            "target_session_id": target_id,
            "conflict": conflict,
            "warnings": sorted(set(list(inspected.warnings) + list(manifest.get("warnings", [])))),
        }

    def _session_exists(self, session_id: str) -> bool:
        with self._lock:
            # A Session identity already reserved by an in-flight import job is
            # not yet visible on disk or in the catalogs; treat it as taken so
            # candidate IDs never collide with it.
            if self._session_key(session_id) in self._jobs:
                return True
            state_path = (self._core.state_root / "sessions" / session_id).resolve()
            sessions_root = (self._core.state_root / "sessions").resolve()
            if state_path.parent != sessions_root:
                return True
            if state_path.exists() or state_path.is_symlink():
                return True
            try:
                self._core.workspaces.get(session_id)
                return True
            except KeyError:
                pass
            return self._core.sessions.exists(session_id)

    def _candidate_session_id(self, source_id: str) -> str:
        candidate = source_id
        if self._session_exists(candidate):
            while True:
                candidate = f"session_{uuid.uuid4().hex[:12]}"
                if not self._session_exists(candidate):
                    break
        return candidate

    def import_staged(self, import_id: str, *, name: str | None = None) -> dict[str, Any]:
        """Extract, rewrite references if needed, and register one staged archive."""
        staged = self._staged_path(import_id)
        if not staged.is_file() or staged.is_symlink():
            raise KeyError(import_id)
        key = self._import_key(import_id)
        token = self._begin_job(
            key, "importing", SessionArchiveConflict("Session import is already in progress")
        )
        try:
            # Validation of the staged archive is read-only and runs unlocked.
            inspected = self._inspect_archive(staged)
            return self._commit_import(inspected, name=name, import_id=import_id)
        finally:
            try:
                staged.unlink()
            except FileNotFoundError:
                pass
            self._end_job(key, token)

    def _commit_import(self, inspected: _InspectedArchive, *, name: str | None = None, import_id: str = "") -> dict[str, Any]:
        metadata = inspected.metadata
        source_id = str(metadata["session_id"])
        display_name = metadata["name"]
        if name is not None:
            candidate_name = str(name).strip()
            if not candidate_name or len(candidate_name) > 200:
                raise SessionArchiveError("Session name must contain 1 to 200 characters")
            display_name = candidate_name

        # Phase 1 (locked): reserve the durable target Session identity so a
        # concurrent import or export cannot claim the same ID while the heavy
        # extraction below runs unlocked.
        with self._lock:
            target_id = self._candidate_session_id(source_id)
            session_key = self._session_key(target_id)
            token = self._begin_job(
                session_key,
                "importing",
                SessionArchiveConflict("Session import is already in progress"),
            )
        reuse_source_id = target_id == source_id
        sessions_root = (self._core.state_root / "sessions").resolve()
        target_state_path = sessions_root / target_id
        extraction_root: Path | None = None
        session_registered = False
        workspace_registered = False
        moved = False
        preferences_applied = False
        previous_preference: str | None = None
        try:
            # Directory creation belongs to the guarded phase as well, so a
            # failure here still releases the reserved Session key below.
            sessions_root.mkdir(parents=True, exist_ok=True)
            extraction_root = Path(tempfile.mkdtemp(prefix=".import-", dir=str(self.staging_root)))
            extracted_session = extraction_root / "session"
            # Heavy phase outside the lock: extraction, ID rewriting and
            # validation only touch the private staging directory.
            self._extract_validated_session(inspected, extracted_session)
            if not reuse_source_id:
                _rewrite_session_references(extracted_session, source_id, target_id)
            self._validate_extracted_session(extracted_session, target_id)

            # Phase 2 (locked): publish the directory and register the Session.
            # Everything durable happens here so a failure rolls back as one
            # unit under the same lock.
            with self._lock:
                if target_state_path.exists() or target_state_path.is_symlink():
                    raise SessionArchiveError(f"Target session path already exists: {target_id}")
                try:
                    os.replace(extracted_session, target_state_path)
                except OSError as exc:
                    raise SessionArchiveError(f"Unable to publish imported session directory: {exc}") from exc
                moved = True
                imported_workspace = target_state_path / "workspace"
                if not imported_workspace.exists():
                    imported_workspace.mkdir(parents=True, exist_ok=True)

                now = time.time()
                created_at = _safe_timestamp(metadata.get("created_at"), now)
                workspace = Workspace(
                    session_id=target_id,
                    name=display_name,
                    project_path=(target_state_path / "workspace").resolve(),
                    state_path=target_state_path.resolve(),
                    created_at=created_at,
                    updated_at=now,
                    last_activity_at=now,
                    project_id=None,
                )
                self._core.sessions.create(target_id, execution_root=target_state_path.resolve())
                session_registered = True
                self._core.workspaces.add_session(workspace)
                workspace_registered = True

                preference_value = None
                if inspected.preferences is not None:
                    raw_preference = inspected.preferences.get("default_connector_id")
                    if isinstance(raw_preference, str) and raw_preference:
                        preference_value = raw_preference
                if preference_value:
                    try:
                        self._core.connectors.api_key(preference_value)
                    except (KeyError, ValueError):
                        pass
                    else:
                        previous_preference = self._core.session_preferences.get(target_id).default_connector_id
                        self._core.session_preferences.set_default_connector(target_id, preference_value)
                        preferences_applied = True

                return {
                    "import_id": import_id,
                    "source_session_id": source_id,
                    "reused_source_id": reuse_source_id,
                    "id": target_id,
                    "name": display_name,
                    "project_id": None,
                    "project_path": str(workspace.project_path),
                    "session": {
                        "id": target_id,
                        "name": display_name,
                        "project_id": None,
                        "project_path": str(workspace.project_path),
                        "created_at": workspace.created_at,
                        "updated_at": workspace.updated_at,
                        "last_activity_at": workspace.last_activity_at,
                        "status": "idle",
                    },
                }
        except BaseException as exc:
            # Rollback stays inside the lock: observers must never see a
            # half-registered Session, after either phase.
            with self._lock:
                if preferences_applied:
                    try:
                        self._core.session_preferences.set_default_connector(target_id, previous_preference)
                    except Exception:
                        pass
                if workspace_registered:
                    try:
                        self._core.workspaces.remove(target_id)
                    except Exception:
                        pass
                if session_registered:
                    try:
                        self._core.sessions.remove(target_id)
                    except Exception:
                        pass
                if moved and target_state_path.exists():
                    shutil.rmtree(target_state_path, ignore_errors=True)
            if isinstance(exc, (SessionArchiveError, KeyboardInterrupt, SystemExit)):
                raise
            if isinstance(exc, Exception):
                raise SessionArchiveError(f"Unable to import session: {exc}") from exc
            raise
        finally:
            if extraction_root is not None:
                shutil.rmtree(extraction_root, ignore_errors=True)
            self._end_job(session_key, token)

    def _inspect_archive(self, path: Path) -> _InspectedArchive:
        if path.is_symlink() or not path.is_file():
            raise SessionArchiveError("Archive file is missing")
        policy = _archive_policy()
        archive_size = path.stat().st_size
        if archive_size > policy.max_archive_bytes:
            raise SessionArchiveError("Session archive exceeds the 512 MiB limit")
        try:
            archive = zipfile.ZipFile(path, "r")
        except (OSError, zipfile.BadZipFile) as exc:
            raise SessionArchiveError("Archive is not a valid ZIP file") from exc
        warnings: list[str] = []
        try:
            with archive:
                infos = archive.infolist()
                if len(infos) > policy.max_files:
                    raise SessionArchiveError("Archive contains too many files")
                if not infos:
                    raise SessionArchiveError("Archive is empty")
                names: dict[str, zipfile.ZipInfo] = {}
                for info in infos:
                    name = info.filename
                    if not _is_safe_member_name(name):
                        raise SessionArchiveError(f"Unsafe archive path: {name!r}")
                    if name in names:
                        raise SessionArchiveError(f"Duplicate archive path: {name}")
                    names[name] = info
                    if info.flag_bits & 0x1:
                        raise SessionArchiveError("Encrypted archive entries are unsupported")
                    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                        raise SessionArchiveError(f"Unsupported compression method for {name}")
                    mode = (info.external_attr >> 16) & 0xFFFF
                    if mode and stat.S_ISLNK(mode):
                        raise SessionArchiveError(f"Symbolic links are not allowed in archives: {name}")
                    if name.endswith("/"):
                        raise SessionArchiveError(f"Unexpected directory entry: {name}")
                if "manifest.json" not in names:
                    raise SessionArchiveError("Archive is missing manifest.json")
                manifest_info = names["manifest.json"]
                if manifest_info.file_size > policy.max_manifest_bytes:
                    raise SessionArchiveError("Archive manifest is too large")
                try:
                    with archive.open(manifest_info) as handle:
                        manifest_bytes = handle.read(policy.max_manifest_bytes + 1)
                except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                    raise SessionArchiveError("Unable to read archive manifest") from exc
                if len(manifest_bytes) > policy.max_manifest_bytes:
                    raise SessionArchiveError("Archive manifest is too large")
                try:
                    manifest = json.loads(manifest_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise SessionArchiveError("Archive manifest is not valid JSON") from exc
                if not isinstance(manifest, dict):
                    raise SessionArchiveError("Archive manifest must be an object")
                if manifest.get("format") != ARCHIVE_FORMAT:
                    raise SessionArchiveError("Unsupported archive format")
                if manifest.get("version") != ARCHIVE_VERSION:
                    raise SessionArchiveError("Unsupported archive version")
                manifest_files = manifest.get("files")
                if not isinstance(manifest_files, list) or not manifest_files:
                    raise SessionArchiveError("Archive manifest has no file list")
                expected: dict[str, dict[str, Any]] = {}
                declared_bytes = 0
                for entry in manifest_files:
                    if not isinstance(entry, dict):
                        raise SessionArchiveError("Invalid manifest file entry")
                    rel = entry.get("path")
                    size = entry.get("size")
                    digest = entry.get("sha256")
                    if not _is_safe_member_name(rel) or not rel.startswith("session/"):
                        raise SessionArchiveError(f"Invalid manifest path: {rel!r}")
                    if not _is_allowed_session_path(rel):
                        raise SessionArchiveError(f"Unexpected session path in manifest: {rel}")
                    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                        raise SessionArchiveError(f"Invalid manifest size for {rel}")
                    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
                        raise SessionArchiveError(f"Invalid manifest checksum for {rel}")
                    if rel in expected:
                        raise SessionArchiveError(f"Duplicate manifest path: {rel}")
                    if _sqlite_sidecar(Path(rel)):
                        raise SessionArchiveError(f"SQLite sidecar files are not allowed: {rel}")
                    expected[rel] = {"size": size, "sha256": digest}
                    declared_bytes += size
                if declared_bytes > policy.max_uncompressed_bytes:
                    raise SessionArchiveError("Archive exceeds the 2 GiB uncompressed limit")
                actual_names = set(names) - {"manifest.json"}
                if actual_names != set(expected):
                    missing = sorted(set(expected) - actual_names)
                    extra = sorted(actual_names - set(expected))
                    if missing:
                        raise SessionArchiveError(f"Archive is missing files: {', '.join(missing[:5])}")
                    if extra:
                        raise SessionArchiveError(f"Archive contains unexpected files: {', '.join(extra[:5])}")
                if "session/metadata.json" not in expected:
                    raise SessionArchiveError("Archive is missing session metadata")

                total = 0
                metadata_bytes: bytes | None = None
                preferences_bytes: bytes | None = None
                sqlite_members: dict[str, bytes] = {}
                for rel, facts in expected.items():
                    info = names[rel]
                    digest = hashlib.sha256()
                    chunks: list[bytes] | None = [] if rel in {"session/metadata.json", "session/preferences.json"} else None
                    read_total = 0
                    try:
                        with archive.open(info) as handle:
                            while True:
                                chunk = handle.read(1024 * 1024)
                                if not chunk:
                                    break
                                read_total += len(chunk)
                                total += len(chunk)
                                if read_total > facts["size"] or read_total > policy.max_uncompressed_bytes:
                                    raise SessionArchiveError(f"Archive entry is larger than declared: {rel}")
                                if total > policy.max_uncompressed_bytes:
                                    raise SessionArchiveError("Archive exceeds the 2 GiB uncompressed limit")
                                digest.update(chunk)
                                if chunks is not None:
                                    chunks.append(chunk)
                    except SessionArchiveError:
                        raise
                    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                        raise SessionArchiveError(f"Unable to read archive entry {rel}") from exc
                    if read_total != facts["size"]:
                        raise SessionArchiveError(f"Archive entry size mismatch: {rel}")
                    if digest.hexdigest() != facts["sha256"]:
                        raise SessionArchiveError(f"Archive checksum mismatch: {rel}")
                    if rel == "session/metadata.json":
                        metadata_bytes = b"".join(chunks or [])
                    elif rel == "session/preferences.json":
                        preferences_bytes = b"".join(chunks or [])
                    elif rel.endswith(".sqlite3"):
                        # Keep only the current SQLite file for validation; the
                        # archive can have many databases, so validate one at a
                        # time below instead of retaining every blob in memory.
                        pass

                assert metadata_bytes is not None
                try:
                    metadata = json.loads(metadata_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise SessionArchiveError("Session metadata is not valid JSON") from exc
                metadata = self._validate_metadata(metadata)
                source_id = metadata["session_id"]
                manifest_source = _session_id_from_manifest(manifest)
                if manifest_source != source_id:
                    raise SessionArchiveError("Manifest source Session ID does not match session metadata")
                if "workspace_included" in manifest and manifest.get("workspace_included") != metadata.get("workspace_included"):
                    raise SessionArchiveError("Workspace inclusion flags do not match between manifest and metadata")
                if metadata.get("workspace_included") and not any(
                    rel.startswith("session/workspace/") for rel in expected
                ):
                    # An empty state-local workspace is valid; no files is fine.
                    pass
                if not metadata.get("workspace_included") and any(
                    rel.startswith("session/workspace/") for rel in expected
                ):
                    raise SessionArchiveError("Archive contains workspace files that metadata marks as omitted")

                preferences: dict[str, Any] | None = None
                if preferences_bytes is not None:
                    try:
                        raw_preferences = json.loads(preferences_bytes.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise SessionArchiveError("Session preferences are not valid JSON") from exc
                    if not isinstance(raw_preferences, dict):
                        raise SessionArchiveError("Session preferences must be an object")
                    preferences_redactions: list[dict[str, str]] = []
                    preferences, _ = _redact_document(
                        raw_preferences, "session/preferences.json", preferences_redactions
                    )
                    if preferences_redactions:
                        warnings.append("preferences_credentials_redacted")
                    connector = preferences.get("default_connector_id")
                    if connector is not None and not isinstance(connector, str):
                        raise SessionArchiveError("Session preference default_connector_id must be a string or null")

                has_trace_entry = "session/trace.json" in expected
                has_trace_db = "session/trace.sqlite3" in expected
                if has_trace_entry != has_trace_db:
                    raise SessionArchiveError("Trace entry and trace database must both be present")
                if "session/run-profile.json" in expected:
                    profile = self._read_json_member(archive, names["session/run-profile.json"], "session/run-profile.json")
                    if not isinstance(profile, dict) or profile.get("schema_version") not in {1, 2} or not isinstance(profile.get("settings"), dict):
                        raise SessionArchiveError("Invalid run-profile.json")
                for rel in expected:
                    if rel.endswith(".json") and rel not in {"session/metadata.json", "session/preferences.json"} and not rel.startswith("session/workspace/"):
                        if rel == "session/trace.json":
                            continue
                        self._read_json_member(archive, names[rel], rel)
                if has_trace_entry:
                    trace_entry = self._read_json_member(archive, names["session/trace.json"], "session/trace.json")
                    if not isinstance(trace_entry, dict):
                        raise SessionArchiveError("trace.json must be an object")
                    if trace_entry.get("session_id") != source_id:
                        raise SessionArchiveError("Trace belongs to another Session")
                legacy_trace = any(
                    rel.startswith("session/executions/") and rel.endswith("/execution.events.ndjson")
                    for rel in expected
                )
                if not has_trace_entry and legacy_trace:
                    warnings.append("legacy_trace_layout")

                with tempfile.TemporaryDirectory(prefix="angelus-validate-", dir=str(self.staging_root)) as temp_dir:
                    temp_root = Path(temp_dir)
                    for rel in expected:
                        if not rel.endswith(".sqlite3") or rel.startswith("session/workspace/"):
                            continue
                        extracted = temp_root / rel
                        extracted.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(names[rel]) as source_handle, extracted.open("wb") as target_handle:
                            shutil.copyfileobj(source_handle, target_handle, length=1024 * 1024)
                        _quick_check_sqlite(extracted)
                    if has_trace_entry:
                        trace_root = temp_root / "trace"
                        trace_root.mkdir(parents=True, exist_ok=True)
                        (trace_root / "trace.json").write_bytes(self._read_member(archive, names["session/trace.json"], "session/trace.json", policy.max_json_metadata_bytes))
                        (trace_root / "trace.sqlite3").write_bytes(self._read_member(archive, names["session/trace.sqlite3"], "session/trace.sqlite3", policy.max_uncompressed_bytes))
                        try:
                            TraceStore(trace_root, source_id, create=False)
                        except (ValueError, OSError, sqlite3.Error) as exc:
                            raise SessionArchiveError(f"Invalid or unsupported trace database: {exc}") from exc
                return _InspectedArchive(
                    path=path,
                    archive_size=archive_size,
                    manifest=manifest,
                    metadata=metadata,
                    preferences=preferences,
                    total_uncompressed=total,
                    warnings=tuple(warnings),
                )
        finally:
            pass

    @staticmethod
    def _read_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, rel: str, limit: int) -> bytes:
        if info.file_size > limit:
            raise SessionArchiveError(f"Archive member is too large: {rel}")
        try:
            with archive.open(info) as handle:
                data = handle.read(limit + 1)
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            raise SessionArchiveError(f"Unable to read archive member {rel}") from exc
        if len(data) > limit:
            raise SessionArchiveError(f"Archive member is too large: {rel}")
        return data

    def _read_json_member(self, archive: zipfile.ZipFile, info: zipfile.ZipInfo, rel: str) -> Any:
        policy = _archive_policy()
        data = self._read_member(archive, info, rel, policy.max_json_metadata_bytes)
        try:
            return json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SessionArchiveError(f"Archive member is not valid JSON: {rel}") from exc

    @staticmethod
    def _validate_metadata(value: object) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise SessionArchiveError("Session metadata must be an object")
        if value.get("schema_version", 1) != 1:
            raise SessionArchiveError("Unsupported session metadata version")
        session_id = value.get("session_id")
        if not isinstance(session_id, str):
            raise SessionArchiveError("Session metadata is missing session_id")
        try:
            from ..session_module import validate_session_id

            validate_session_id(session_id)
        except (ValueError, TypeError) as exc:
            raise SessionArchiveError(f"Invalid source Session ID: {exc}") from exc
        name = value.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
            raise SessionArchiveError("Session metadata name is invalid")
        now = time.time()
        result = dict(value)
        result["name"] = name.strip()
        for field in ("created_at", "updated_at", "last_activity_at"):
            raw = value.get(field)
            if not isinstance(raw, (int, float)) or isinstance(raw, bool) or not math.isfinite(raw):
                result[field] = now
            else:
                result[field] = float(raw)
        if "workspace_included" not in result:
            result["workspace_included"] = False
        elif not isinstance(result.get("workspace_included"), bool):
            raise SessionArchiveError("Session metadata workspace_included must be boolean")
        return result

    def _extract_validated_session(self, inspected: _InspectedArchive, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=False)
        with zipfile.ZipFile(inspected.path, "r") as archive:
            for rel in inspected.manifest["files"]:
                path = rel["path"] if isinstance(rel, dict) else rel
                if path in {"session/metadata.json", "session/preferences.json"}:
                    continue
                target = destination / path[len("session/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(path) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                # Re-apply credential redaction on import to sanitize archives
                # produced by hand or by an older exporter.
                if target.suffix == ".json" and not path.startswith("session/workspace/") and not path.startswith("session/executions/"):
                    try:
                        raw = json.loads(target.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    redactions: list[dict[str, str]] = []
                    redacted, changed = _redact_document(raw, path, redactions)
                    if changed:
                        target.write_bytes(_json_bytes(redacted))

    def _validate_extracted_session(self, session_root: Path, session_id: str) -> None:
        trace_json = session_root / "trace.json"
        trace_db = session_root / "trace.sqlite3"
        if trace_json.exists() != trace_db.exists():
            raise SessionArchiveError("Trace entry and trace database must both exist")
        if trace_json.is_file():
            try:
                entry = json.loads(trace_json.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise SessionArchiveError("Trace metadata is not valid JSON") from exc
            if not isinstance(entry, dict) or entry.get("session_id") != session_id:
                raise SessionArchiveError("Trace metadata does not match imported Session")
            try:
                TraceStore(session_root, session_id, create=False)
            except (ValueError, OSError, sqlite3.Error) as exc:
                raise SessionArchiveError(f"Imported trace is invalid: {exc}") from exc
        workspace_root = session_root / "workspace"
        for path in sorted(session_root.rglob("*.sqlite3")):
            if path.name == "trace.sqlite3":
                continue
            if path.is_symlink() or not path.is_file():
                continue
            if workspace_root == path or workspace_root in path.parents:
                continue
            _quick_check_sqlite(path)


__all__ = [
    "ARCHIVE_FORMAT",
    "ARCHIVE_MEDIA_TYPE",
    "ARCHIVE_SUFFIX",
    "ARCHIVE_VERSION",
    "ExportedSessionArchive",
    "SessionArchiveConflict",
    "SessionArchiveError",
    "SessionArchiveService",
]
