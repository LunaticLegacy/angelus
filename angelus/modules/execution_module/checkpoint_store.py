"""Generation-based checkpoint commit protocol."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from ...lock_pool import LockPool, PooledLock
from .journal import ExecutionJournal


def _json_bytes(payload: dict[str, Any], *, compact: bool = False) -> bytes:
    """Encode one JSON document with the checkpoint writer's canonical shape."""
    if compact:
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")


def _write_json_atomically(path: Path, payload: dict[str, Any], *, compact: bool = False) -> str:
    """Durably replace one JSON document and return its SHA-256 digest.

    The digest is calculated from the exact committed bytes and recorded by a
    checkpoint manifest, allowing a recovery reader to reject torn/corrupt
    generations without consulting process memory.  Run-graph snapshots pass
    ``compact=True``; manifests and other human-facing JSON keep indentation.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = _json_bytes(payload, compact=compact)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
        if os.name == "posix":
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        return hashlib.sha256(encoded).hexdigest()
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


# Bounded pool of per-manifest leaf locks.  An idle manifest path is evicted
# once the pool exceeds its limit; a path whose lock is held or awaited never
# is, so one manifest can never be merged under two different locks.
_MANIFEST_LOCKS = LockPool("checkpoint_store.manifest_locks")


def manifest_lock(path: Path) -> PooledLock:
    """Return the handle for the leaf lock of one manifest's writers.

    ``execution-manifest.json`` is projected both by :meth:`CheckpointStore.commit`
    and by ``ExecutionAttempt._write_manifest``.  Each publisher reads the
    document, merges its own fields and atomically replaces it, so both must
    share one lock or the later writer drops the other's field.  The lock is a
    leaf: no other lock is acquired while it is held.

    Args:
        path: Manifest location; symlinks and relative segments are resolved,
            so every publisher of the same document shares one lock.

    Returns:
        A handle that proxies the underlying ``threading.RLock`` and pins its
        pool entry only while a thread holds or awaits it.
    """
    return _MANIFEST_LOCKS.borrow(os.path.normcase(str(Path(path).resolve())))


def _prune_run_graphs(attempt_root: Path, *, keep: set[Path | None]) -> None:
    """Delete superseded run-graph generations after a manifest commit.

    The current file and the previous manifest's file are retained so a reader
    that loaded the old manifest can still finish opening its snapshot.  Only
    regular ``*.json`` files inside ``run-graph/`` are removed; cleanup errors
    never invalidate the committed manifest.
    """
    graph_dir = attempt_root / "run-graph"
    if not graph_dir.is_dir() or graph_dir.is_symlink():
        return
    retained = {path.resolve() for path in keep if path is not None}
    try:
        candidates = list(graph_dir.glob("*.json"))
    except OSError:
        return
    for candidate in candidates:
        if candidate.is_symlink() or not candidate.is_file():
            continue
        try:
            resolved = candidate.resolve()
            if resolved in retained or resolved.parent != graph_dir.resolve():
                continue
            candidate.unlink()
        except OSError:
            continue


class CheckpointStore:
    """Commit one generation payload through one journal event.

    It owns no execution state.  ``ExecutionAttempt`` supplies a complete
    generation at safe boundaries, then this store writes payload files before
    publishing the one ``checkpoint_committed`` fact that makes them valid.
    """

    def __init__(self, attempt_root: Path, journal: ExecutionJournal) -> None:
        """Bind checkpoint output to exactly one attempt root and journal.

        Args:
            attempt_root: Exclusive durable directory of the owning attempt.
            journal: Its append-only journal used to commit generations.
        """
        # Exclusive directory for generation payloads.
        self.attempt_root = attempt_root
        # The only authority that can make a written generation recoverable.
        self.journal = journal
        # Compact restart/status projection updated after each committed epoch.
        self.manifest_path = attempt_root / "execution-manifest.json"

    def commit(
        self,
        generation: str,
        *,
        reason: str,
        run_graph: dict[str, Any] | None = None,
        recovery: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write a complete generation and make it recoverable exactly once.

        Args:
            generation: Caller-defined, unique generation label for this attempt.
            reason: Boundary cause, retained for recovery and observability.

        Returns:
            Updated manifest containing the journal-committed checkpoint ref.
        """
        with manifest_lock(self.manifest_path):
            try:
                existing = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                previous_manifest = dict(existing) if isinstance(existing, dict) else {}
            except (OSError, json.JSONDecodeError):
                previous_manifest = {}
            previous_graph: Path | None = None
            previous_checkpoint = previous_manifest.get("checkpoint")
            previous_ref = previous_checkpoint.get("run_graph") if isinstance(previous_checkpoint, dict) else None
            previous_relative = previous_ref.get("path") if isinstance(previous_ref, dict) else None
            if isinstance(previous_relative, str) and previous_relative:
                candidate = (self.attempt_root / previous_relative).resolve()
                graph_root = (self.attempt_root / "run-graph").resolve()
                if candidate.parent == graph_root and candidate.is_file() and not candidate.is_symlink():
                    previous_graph = candidate
            run_graph_ref: dict[str, str] | None = None
            graph_path: Path | None = None
            if run_graph is not None:
                graph_path = self.attempt_root / "run-graph" / f"{generation}.json"
                snapshot = dict(run_graph)
                # Snapshots are self-contained; the manifest is the sole pointer.
                snapshot["checkpoint"] = None
                run_graph_ref = {
                    "path": str(graph_path.relative_to(self.attempt_root)),
                    "sha256": _write_json_atomically(graph_path, snapshot, compact=True),
                }
            checkpoint = {
                "generation": generation,
                "reason": reason,
                "committed_at": time.time(),
            }
            if run_graph_ref is not None:
                checkpoint["run_graph"] = run_graph_ref
            if recovery is not None:
                checkpoint["recovery"] = recovery
            committed = self.journal.append("checkpoint_committed", checkpoint)
            manifest = dict(previous_manifest)
            manifest.update({
                "schema_version": 1,
                "execution_id": self.journal.execution_id,
                "checkpoint": {**checkpoint, "committed_event_id": committed["event_id"], "event_offset": committed["offset"]},
            })
            _write_json_atomically(self.manifest_path, manifest)
        if graph_path is not None:
            _prune_run_graphs(self.attempt_root, keep={graph_path, previous_graph})
        return manifest
