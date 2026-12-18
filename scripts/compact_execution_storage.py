#!/usr/bin/env python3
"""Offline execution-storage compaction and artifact migration.

The tool is dry-run by default.  It operates only on inactive executions with a
valid Trace v2 store, verifies projection/recovery equivalence after every
snapshot rewrite, and restores the original manifest on any mismatch.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Mapping

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from angelus.modules.execution_module.checkpoint_store import _json_bytes, _write_json_atomically
from angelus.modules.execution_module.state import is_active_state
from angelus.modules.execution_module.trace_store import TraceStore
from angelus.modules.run_graph_module import RunGraphProjector, compact_checkpoint_snapshot

_ARTIFACT_THRESHOLD = 64 * 1024
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class _RefuseSession(Exception):
    """Session-level safety refusal."""


class _SkipExecution(Exception):
    """Execution-level validation or verification failure."""


def _write_bytes_atomically(path: Path, data: bytes) -> None:
    """Durably replace one file without exposing a partial write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
        if os.name == "posix":
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_files(graph_dir: Path) -> list[Path]:
    if not graph_dir.is_dir() or graph_dir.is_symlink():
        return []
    return [
        path for path in sorted(graph_dir.glob("*.json"))
        if path.is_file() and not path.is_symlink()
    ]


def _load_session_manifests(session_root: Path) -> tuple[list[Path], dict[Path, tuple[dict[str, Any], bytes]]]:
    executions_dir = session_root / "executions"
    if executions_dir.is_symlink() or not executions_dir.is_dir():
        raise _RefuseSession("session has no regular executions directory")
    executions: list[Path] = []
    for entry in sorted(executions_dir.iterdir(), key=lambda item: item.name):
        if entry.is_symlink():
            raise _RefuseSession(f"execution entry is a symlink: {entry.name}")
        if entry.is_dir():
            executions.append(entry)
    manifests: dict[Path, tuple[dict[str, Any], bytes]] = {}
    for attempt_root in executions:
        manifest_path = attempt_root / "execution-manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise _RefuseSession(f"execution manifest is missing or not regular: {attempt_root.name}")
        try:
            raw = manifest_path.read_bytes()
            value = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _RefuseSession(f"invalid execution manifest {attempt_root.name}") from exc
        if not isinstance(value, dict):
            raise _RefuseSession(f"invalid execution manifest {attempt_root.name}")
        declared = value.get("execution_id")
        if declared is not None and declared != attempt_root.name:
            raise _RefuseSession(f"manifest execution id mismatch for {attempt_root.name}")
        state = value.get("state")
        if not isinstance(state, str) or not state:
            raise _RefuseSession(f"execution manifest state missing for {attempt_root.name}")
        if is_active_state(state):
            raise _RefuseSession(f"execution {attempt_root.name} is active ({state})")
        manifests[attempt_root] = (value, raw)
    return executions, manifests


def _graph_reference(attempt_root: Path, manifest: Mapping[str, Any]) -> tuple[Path, Mapping[str, Any], dict[str, Any]] | None:
    checkpoint = manifest.get("checkpoint")
    if not isinstance(checkpoint, Mapping):
        return None
    reference = checkpoint.get("run_graph")
    if reference is None:
        return None
    if not isinstance(reference, Mapping):
        raise _SkipExecution("run_graph reference is invalid")
    relative = reference.get("path")
    if not isinstance(relative, str) or not relative:
        raise _SkipExecution("run_graph path is missing")
    graph_dir = attempt_root / "run-graph"
    if graph_dir.is_symlink() or not graph_dir.is_dir():
        raise _SkipExecution("run-graph directory is missing or a symlink")
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise _SkipExecution("run_graph path escapes the execution")
    candidate = attempt_root / relative_path
    if candidate.is_symlink() or not candidate.is_file():
        raise _SkipExecution("run_graph file is missing or a symlink")
    try:
        resolved = candidate.resolve()
        graph_root = graph_dir.resolve()
    except OSError as exc:
        raise _SkipExecution("run_graph path cannot be resolved") from exc
    if resolved.parent != graph_root:
        raise _SkipExecution("run_graph path is outside run-graph/")
    try:
        raw = resolved.read_bytes()
    except OSError as exc:
        raise _SkipExecution("run_graph file cannot be read") from exc
    expected = reference.get("sha256")
    if not isinstance(expected, str) or _sha256_bytes(raw) != expected:
        raise _SkipExecution("run_graph sha256 mismatch")
    try:
        snapshot = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _SkipExecution("run_graph JSON is invalid") from exc
    if not isinstance(snapshot, dict) or snapshot.get("kind") != "angelus.run-graph":
        raise _SkipExecution("run_graph snapshot kind is invalid")
    return resolved, reference, snapshot


def _normalize_graph(graph: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(graph)
    checkpoint = normalized.get("checkpoint")
    if isinstance(checkpoint, Mapping):
        value = dict(checkpoint)
        value.pop("run_graph", None)
        normalized["checkpoint"] = value
    tasks = normalized.get("tasks")
    if isinstance(tasks, list):
        normalized["tasks"] = sorted(
            (dict(item) if isinstance(item, Mapping) else item for item in tasks),
            key=lambda item: str(item.get("id", "")) if isinstance(item, Mapping) else "",
        )
    return normalized


def _normalize_recovery(recovery: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(recovery)
    checkpoint = normalized.get("checkpoint")
    if isinstance(checkpoint, Mapping):
        value = dict(checkpoint)
        value.pop("run_graph", None)
        normalized["checkpoint"] = value
    run_graph = normalized.get("run_graph")
    if isinstance(run_graph, Mapping):
        payload = dict(run_graph)
        payload.pop("checkpoint", None)
        payload.pop("tasks_omitted", None)
        tasks = payload.get("tasks")
        if isinstance(tasks, list):
            payload["tasks"] = sorted(
                (dict(item) if isinstance(item, Mapping) else item for item in tasks),
                key=lambda item: str(item.get("id", "")) if isinstance(item, Mapping) else "",
            )
        normalized["run_graph"] = payload
    return normalized


def _recovery_snapshot(projector: RunGraphProjector, session_root: Path, execution_id: str) -> tuple[str, Any]:
    try:
        return "ok", projector.recovery_checkpoint(session_root, execution_id)
    except (ValueError, LookupError) as exc:
        return "error", str(exc)


def _normalize_recovery_result(result: tuple[str, Any]) -> tuple[str, Any]:
    kind, value = result
    if kind == "ok" and isinstance(value, Mapping):
        return kind, _normalize_recovery(value)
    return kind, value


def _verify_candidate(
    projector: RunGraphProjector,
    session_root: Path,
    execution_id: str,
    baseline_graph: Mapping[str, Any],
    baseline_recovery: tuple[str, Any],
) -> tuple[bool, str]:
    try:
        candidate_graph = projector.project(session_root.name, session_root, execution_id=execution_id)
    except Exception as exc:  # noqa: BLE001 - verification failure is reported and skipped
        return False, f"projection failed: {exc}"
    if _normalize_graph(candidate_graph) != _normalize_graph(baseline_graph):
        return False, "projected graph differs from baseline"
    candidate_recovery = _recovery_snapshot(projector, session_root, execution_id)
    if _normalize_recovery_result(candidate_recovery) != _normalize_recovery_result(baseline_recovery):
        return False, "recovery checkpoint differs from baseline"
    return True, ""


def _restore_manifest(manifest_path: Path, original_bytes: bytes, candidate_path: Path | None = None) -> bool:
    """Restore the original manifest and only then discard the new candidate."""
    try:
        _write_bytes_atomically(manifest_path, original_bytes)
    except OSError:
        return False
    if candidate_path is not None:
        try:
            if candidate_path.is_file() and not candidate_path.is_symlink():
                candidate_path.unlink()
        except OSError:
            pass
    return True


def _write_candidate_snapshot(
    attempt_root: Path,
    manifest_path: Path,
    original_manifest_frame: tuple[dict[str, Any], bytes],
    snapshot: Mapping[str, Any],
    *,
    omit_tasks: bool,
    current_path: Path,
) -> Path:
    manifest, original_bytes = original_manifest_frame
    graph_dir = attempt_root / "run-graph"
    desired = compact_checkpoint_snapshot(snapshot, omit_tasks=omit_tasks)
    candidate_path = graph_dir / f"{current_path.stem}-compact-{uuid.uuid4().hex[:12]}.json"
    new_sha = _write_json_atomically(candidate_path, desired, compact=True)
    new_manifest = copy.deepcopy(manifest)
    checkpoint = dict(new_manifest.get("checkpoint") or {})
    reference = dict(checkpoint.get("run_graph") or {})
    reference["path"] = candidate_path.relative_to(attempt_root).as_posix()
    reference["sha256"] = new_sha
    checkpoint["run_graph"] = reference
    new_manifest["checkpoint"] = checkpoint
    try:
        _write_json_atomically(manifest_path, new_manifest)
    except BaseException:
        _restore_manifest(manifest_path, original_bytes, candidate_path)
        raise
    return candidate_path


def _plan_generation_prune(graph_dir: Path, current_path: Path, keep: int) -> tuple[list[Path], list[Path]]:
    files = _json_files(graph_dir)
    current_resolved = current_path.resolve() if current_path.exists() else current_path
    others = [path for path in files if path.resolve() != current_resolved]
    others.sort(key=lambda path: (path.stat().st_mtime, path.name), reverse=True)
    kept_others = others[:max(0, keep - 1)]
    removed = others[len(kept_others):]
    return kept_others, removed


def _compact_execution(
    attempt_root: Path,
    session_root: Path,
    projector: RunGraphProjector,
    manifest_frame: tuple[dict[str, Any], bytes],
    *,
    apply: bool,
    keep: int,
    strip_tasks: bool,
) -> dict[str, Any]:
    manifest, original_manifest_bytes = manifest_frame
    execution_id = attempt_root.name
    graph_info = _graph_reference(attempt_root, manifest)
    if graph_info is None:
        return {
            "execution_id": execution_id,
            "status": "skipped",
            "reason": "no run_graph checkpoint",
            "artifacts_allowed": True,
        }
    current_path, _reference, snapshot = graph_info
    graph_dir = attempt_root / "run-graph"
    before_files = _json_files(graph_dir)
    before_bytes = sum(path.stat().st_size for path in before_files)

    baseline_graph = projector.project(session_root.name, session_root, execution_id=execution_id)
    baseline_recovery = _recovery_snapshot(projector, session_root, execution_id)
    current_bytes = current_path.read_bytes()

    effective_strip = strip_tasks
    dry_run_fallback = ""
    if not apply and strip_tasks and not snapshot.get("tasks_omitted"):
        raw_tasks = snapshot.get("tasks")
        snapshot_tasks = {
            str(item.get("id")): dict(item)
            for item in (raw_tasks if isinstance(raw_tasks, list) else [])
            if isinstance(item, Mapping) and item.get("id") is not None
        }
        cursor_value = snapshot.get("event_cursor")
        cursor = cursor_value if isinstance(cursor_value, int) and cursor_value >= 0 else 0
        try:
            rebuilt_tasks = projector._trace_tasks(attempt_root, execution_id, cursor)
        except ValueError:
            effective_strip = False
            dry_run_fallback = "cannot reconstruct omitted run-graph tasks from Trace v2"
        else:
            if rebuilt_tasks != snapshot_tasks:
                effective_strip = False
                dry_run_fallback = "projected graph differs from baseline"

    desired_strip = compact_checkpoint_snapshot(snapshot, omit_tasks=effective_strip)
    desired_keep = compact_checkpoint_snapshot(snapshot, omit_tasks=False)
    desired_bytes = _json_bytes(desired_strip if (effective_strip if not apply else strip_tasks) else desired_keep, compact=True)
    rewrite_needed = desired_bytes != current_bytes

    rewrote = False
    fallback_reason = dry_run_fallback
    chosen_path = current_path
    chosen_bytes = len(current_bytes)
    chosen_omit_tasks = bool(snapshot.get("tasks_omitted"))
    manifest_path = attempt_root / "execution-manifest.json"

    if rewrite_needed:
        if apply:
            try:
                if manifest_path.read_bytes() != original_manifest_bytes:
                    raise _SkipExecution("manifest changed during cleanup")
            except OSError as exc:
                raise _SkipExecution("manifest cannot be re-read") from exc
        attempts = (
            [True, False]
            if apply and strip_tasks and not snapshot.get("tasks_omitted")
            else [strip_tasks if apply else effective_strip]
        )
        verified = False
        last_reason = ""
        for omit_tasks in attempts:
            candidate_path: Path | None = None
            if apply:
                try:
                    candidate_path = _write_candidate_snapshot(
                        attempt_root,
                        manifest_path,
                        (manifest, original_manifest_bytes),
                        snapshot,
                        omit_tasks=omit_tasks,
                        current_path=current_path,
                    )
                except Exception as exc:  # noqa: BLE001 - report and restore
                    last_reason = f"candidate write failed: {exc}"
                    if not _restore_manifest(manifest_path, original_manifest_bytes, candidate_path):
                        raise _SkipExecution("manifest restore failed after candidate write error") from exc
                    continue
            else:
                # Dry-run uses an in-memory candidate name only for size/file accounting.
                candidate_path = graph_dir / f"{current_path.stem}-compact-{uuid.uuid4().hex[:12]}.json"
            ok, reason = _verify_candidate(
                projector,
                session_root,
                execution_id,
                baseline_graph,
                baseline_recovery,
            ) if apply else (True, "")
            if ok:
                chosen_path = candidate_path
                chosen_bytes = len(_json_bytes(
                    compact_checkpoint_snapshot(snapshot, omit_tasks=omit_tasks), compact=True
                ))
                rewrote = apply
                chosen_omit_tasks = bool(omit_tasks or snapshot.get("tasks_omitted"))
                verified = True
                if apply and omit_tasks is False and strip_tasks:
                    fallback_reason = last_reason
                break
            last_reason = reason
            if apply:
                if not _restore_manifest(manifest_path, original_manifest_bytes, candidate_path):
                    raise _SkipExecution("manifest restore failed; candidate snapshot retained")
        if not verified:
            raise _SkipExecution(last_reason or "candidate verification failed")

    kept_others, removed = _plan_generation_prune(graph_dir, chosen_path, keep)
    removed_bytes = sum(path.stat().st_size for path in removed)
    if apply and removed:
        for path in removed:
            try:
                if path.is_file() and not path.is_symlink():
                    path.unlink()
            except OSError:
                continue
    after_files = _json_files(graph_dir)
    if apply:
        after_count = len(after_files)
        after_bytes = sum(path.stat().st_size for path in after_files)
        status = "compacted" if rewrote else ("pruned" if removed else "unchanged")
    else:
        planned_current_exists = rewrote or current_path.exists()
        after_count = (1 if planned_current_exists else 0) + len(kept_others)
        after_bytes = chosen_bytes + sum(path.stat().st_size for path in kept_others)
        status = "planned" if (rewrite_needed or removed) else "unchanged"

    result: dict[str, Any] = {
        "execution_id": execution_id,
        "status": status,
        "artifacts_allowed": True,
        "run_graph": {
            "before_files": len(before_files),
            "before_bytes": before_bytes,
            "after_files": after_count,
            "after_bytes": after_bytes,
            "removed_files": len(removed),
            "removed_bytes": removed_bytes,
            "rewrote_snapshot": rewrote if apply else rewrite_needed,
            "tasks_omitted": chosen_omit_tasks,
            "fallback_reason": fallback_reason or None,
        },
    }
    return result


def _compress_execution_artifacts(
    attempt_root: Path,
    *,
    apply: bool,
    threshold: int,
) -> dict[str, Any]:
    tool_dir = attempt_root / "tool-results"
    result: dict[str, Any] = {
        "compressed_files": 0,
        "deduplicated_files": 0,
        "reclaimed_bytes": 0,
        "skipped": [],
    }
    if not tool_dir.is_dir() or tool_dir.is_symlink():
        return result
    for path in sorted(tool_dir.glob("*.txt")):
        name = path.name
        if path.is_symlink() or not path.is_file():
            result["skipped"].append({"file": name, "reason": "not a regular file"})
            continue
        digest = name[:-4]
        if not _HEX64.fullmatch(digest):
            result["skipped"].append({"file": name, "reason": "invalid artifact filename"})
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            result["skipped"].append({"file": name, "reason": f"unreadable: {exc}"})
            continue
        if _sha256_bytes(raw) != digest:
            result["skipped"].append({"file": name, "reason": "digest mismatch"})
            continue
        compressed_path = tool_dir / f"{name}.gz"
        if compressed_path.exists():
            if compressed_path.is_symlink() or not compressed_path.is_file():
                result["skipped"].append({"file": name, "reason": "compressed copy is not regular"})
                continue
            try:
                existing = gzip.decompress(compressed_path.read_bytes())
            except (OSError, EOFError, gzip.BadGzipFile):
                result["skipped"].append({"file": name, "reason": "compressed copy unreadable"})
                continue
            if existing != raw:
                result["skipped"].append({"file": name, "reason": "compressed copy differs"})
                continue
            if apply:
                try:
                    path.unlink()
                except OSError as exc:
                    result["skipped"].append({"file": name, "reason": f"cannot remove plain copy: {exc}"})
                    continue
            result["deduplicated_files"] += 1
            result["reclaimed_bytes"] += len(raw)
            continue
        if len(raw) < threshold:
            continue
        compressed = gzip.compress(raw, mtime=0)
        if apply:
            try:
                _write_bytes_atomically(compressed_path, compressed)
                restored = gzip.decompress(compressed_path.read_bytes())
                if restored != raw or _sha256_bytes(restored) != digest:
                    raise ValueError("decompressed digest mismatch")
                path.unlink()
            except Exception as exc:  # noqa: BLE001 - leave legacy file intact
                try:
                    if compressed_path.is_file() and not compressed_path.is_symlink():
                        compressed_path.unlink()
                except OSError:
                    pass
                result["skipped"].append({"file": name, "reason": f"compression failed: {exc}"})
                continue
        result["compressed_files"] += 1
        result["reclaimed_bytes"] += len(raw) - len(compressed)
    return result


def _session_report(session_root: Path, options: argparse.Namespace) -> dict[str, Any]:
    report: dict[str, Any] = {
        "session_id": session_root.name,
        "path": str(session_root),
        "status": "processed",
        "reason": None,
        "executions": [],
        "artifacts": {
            "compressed_files": 0,
            "deduplicated_files": 0,
            "reclaimed_bytes": 0,
            "skipped": [],
        },
    }
    try:
        if session_root.is_symlink() or not session_root.is_dir():
            raise _RefuseSession("session path is missing or a symlink")
        executions, manifests = _load_session_manifests(session_root)
        if not executions:
            raise _RefuseSession("session has no executions")
        try:
            trace = TraceStore(session_root, session_root.name, create=False)
        except (OSError, ValueError, sqlite3.Error) as exc:
            raise _RefuseSession(f"Trace v2 unavailable: {exc}") from exc
        if not trace.available:
            raise _RefuseSession("Trace v2 unavailable")
        projector = RunGraphProjector()
        for attempt_root in executions:
            frame = manifests[attempt_root]
            execution_report: dict[str, Any]
            try:
                execution_report = _compact_execution(
                    attempt_root,
                    session_root,
                    projector,
                    frame,
                    apply=options.apply,
                    keep=options.keep,
                    strip_tasks=not options.no_strip_tasks,
                )
            except _SkipExecution as exc:
                execution_report = {
                    "execution_id": attempt_root.name,
                    "status": "skipped",
                    "reason": str(exc),
                    "artifacts_allowed": False,
                }
            except Exception as exc:  # noqa: BLE001 - never corrupt a partial execution
                execution_report = {
                    "execution_id": attempt_root.name,
                    "status": "skipped",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "artifacts_allowed": False,
                }
            artifacts_allowed = bool(execution_report.pop("artifacts_allowed", False))
            if options.compress_tool_results and artifacts_allowed:
                try:
                    artifact_report = _compress_execution_artifacts(
                        attempt_root,
                        apply=options.apply,
                        threshold=_ARTIFACT_THRESHOLD,
                    )
                except Exception as exc:  # noqa: BLE001
                    artifact_report = {
                        "compressed_files": 0,
                        "deduplicated_files": 0,
                        "reclaimed_bytes": 0,
                        "skipped": [{"file": "*", "reason": f"{type(exc).__name__}: {exc}"}],
                    }
                execution_report["artifacts"] = artifact_report
                report["artifacts"]["compressed_files"] += artifact_report["compressed_files"]
                report["artifacts"]["deduplicated_files"] += artifact_report["deduplicated_files"]
                report["artifacts"]["reclaimed_bytes"] += artifact_report["reclaimed_bytes"]
                report["artifacts"]["skipped"].extend(
                    {**item, "execution_id": attempt_root.name} for item in artifact_report["skipped"]
                )
            report["executions"].append(execution_report)
    except _RefuseSession as exc:
        report["status"] = "refused"
        report["reason"] = str(exc)
    return report


def _resolve_targets(target: Path, session_id: str | None) -> list[Path]:
    if target.is_symlink():
        raise ValueError("target path must not be a symlink")
    resolved = target.resolve()
    if not resolved.is_dir():
        raise ValueError("target path is not a directory")
    if (resolved / "executions").is_dir() and not (resolved / "sessions").is_dir():
        sessions = [resolved]
    elif (resolved / "sessions").is_dir():
        sessions_dir = resolved / "sessions"
        if sessions_dir.is_symlink():
            raise ValueError("sessions directory must not be a symlink")
        sessions = [
            entry for entry in sorted(sessions_dir.iterdir(), key=lambda item: item.name)
            if entry.is_dir() and (entry / "executions").is_dir()
        ]
    else:
        raise ValueError("target is neither a Session root nor a state root with sessions/")
    if session_id is not None:
        if session_id in {".", ".."} or "/" in session_id or "\\" in session_id:
            raise ValueError("invalid session id")
        sessions = [entry for entry in sessions if entry.name == session_id]
        if not sessions:
            raise ValueError(f"session not found: {session_id}")
    return sessions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compact Angelus execution storage offline (dry-run by default).")
    parser.add_argument("path", type=Path, help="Angelus state directory or one Session directory")
    parser.add_argument("--session-id", default=None, help="Limit processing to one Session id")
    parser.add_argument("--apply", action="store_true", help="Write changes; omit for dry-run preview")
    parser.add_argument("--keep", type=int, default=1, help="Run-graph generations to retain (default: 1)")
    parser.add_argument("--no-strip-tasks", action="store_true", help="Keep tasks embedded in snapshots")
    parser.add_argument("--compress-tool-results", action="store_true", help="Migrate large tool-results to gzip")
    args = parser.parse_args(argv)
    if args.keep < 1:
        parser.error("--keep must be at least 1")
    try:
        targets = _resolve_targets(args.path, args.session_id)
    except ValueError as exc:
        parser.error(str(exc))
    sessions = [_session_report(session_root, args) for session_root in targets]
    report = {
        "mode": "apply" if args.apply else "dry-run",
        "target": str(args.path.resolve()),
        "keep": args.keep,
        "strip_tasks": not args.no_strip_tasks,
        "compress_tool_results": args.compress_tool_results,
        "sessions": sessions,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 2 if any(session["status"] == "refused" for session in sessions) else 0


if __name__ == "__main__":
    raise SystemExit(main())
