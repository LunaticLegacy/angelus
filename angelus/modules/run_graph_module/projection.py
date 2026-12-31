"""Build a run graph from live state and the attempt's durable evidence."""

from __future__ import annotations

import copy
import json
import hashlib
import threading
from pathlib import Path
from typing import Any, Mapping

from llmfetcher.swarm_module.snapshots import SwarmViewSnapshot

from .models import RunGraph, RunState
from .reducer import (
    TASK_FACT_EVENT_TYPES,
    apply_journal_event,
    apply_live_snapshot,
    apply_run_graph_snapshot,
    apply_task_event,
)


# Live readers poll the same attempt several times per second and each SSE
# connection owns its own projector, so both memoized derivations are module
# level.  Neither cache changes semantics: the checkpoint entry is keyed on the
# file's stat identity (a rewrite invalidates it), the reduced graph on the
# exact sequence it was handed out at (any other cursor replays instead).
# The lock guards dictionary access only; all file and store I/O stays outside.
_CACHE_LIMIT = 32
_cache_lock = threading.Lock()
_MISSING = object()
_CHECKPOINT_PAYLOADS: dict[tuple[str, int, int, str], Mapping[str, Any] | None] = {}
_PROJECTIONS: dict[tuple[str, str, str, int], "_Projection"] = {}


class _Projection:
    """Last reduced graph one projector returned, with the sequence it is at."""

    __slots__ = ("graph", "sequence")

    def __init__(self, graph: RunGraph, sequence: int) -> None:
        self.graph = graph
        self.sequence = sequence


def _cache_get(cache: dict, key: object) -> Any:
    """Return one cached value under the lock, or the miss sentinel."""
    with _cache_lock:
        return cache.get(key, _MISSING)


def _cache_put(cache: dict, key: object, value: object) -> None:
    """Store one value under the lock, dropping the oldest entries past the limit."""
    with _cache_lock:
        cache.pop(key, None)
        cache[key] = value
        while len(cache) > _CACHE_LIMIT:
            cache.pop(next(iter(cache)))


class RunGraphProjector:
    """Read-only projector; it never restores a scheduler or writes state."""

    def project(
        self,
        session_id: str,
        execution_root: Path,
        *,
        execution_id: str | None = None,
        live_snapshot: SwarmViewSnapshot | None = None,
        live_status: Mapping[str, Any] | None = None,
    ) -> dict[str, object]:
        """Return one normalized graph, preferring a requested/latest attempt."""
        attempt_root = self._attempt_root(execution_root, execution_id)
        manifest = self._json(attempt_root / "execution-manifest.json") if attempt_root else {}
        resolved_id = _string(manifest.get("execution_id")) if manifest else execution_id
        graph = RunGraph(
            session_id=session_id,
            execution_id=resolved_id,
            attempt=_int(manifest.get("attempt")),
            state=_run_state(manifest.get("state")),
            started_at=_number(manifest.get("started_at")),
            finished_at=_number(manifest.get("finished_at")),
            error=_string(manifest.get("error")),
            stop_reason=_string(_mapping(manifest.get("stop_request")).get("reason")),
        )
        if attempt_root:
            self._replay(graph, attempt_root, manifest)
        if live_snapshot is not None:
            apply_live_snapshot(graph, live_snapshot)
        if live_status is not None:
            graph.state = _run_state(live_status.get("state"))
            graph.started_at = _number(live_status.get("started_at")) or graph.started_at
            graph.finished_at = _number(live_status.get("finished_at")) or graph.finished_at
            graph.error = _string(live_status.get("error")) or graph.error
            graph.execution_id = _string(live_status.get("execution_id")) or graph.execution_id
            graph.attempt = _int(live_status.get("attempt")) or graph.attempt
        return graph.to_json()

    def _replay(self, graph: RunGraph, attempt_root: Path, manifest: Mapping[str, Any]) -> None:
        """Reduce a checkpoint snapshot plus only the un-checkpointed journal tail.

        A committed ``run_graph`` checkpoint carries the ``event_cursor`` of the
        last journal fact folded into the snapshot.  We seed the graph from that
        snapshot, then skip exactly that many valid journal lines and reduce
        only the tail, so replay is bounded by the facts written since the last
        checkpoint instead of the whole journal.  The checkpoint's byte
        ``event_offset`` is deliberately not used for seeking: events appended
        between the snapshot cursor and the commit line would otherwise be
        silently skipped, under-counting the cursor and missing node activity.
        """
        checkpoint = _mapping(manifest.get("checkpoint"))
        if checkpoint:
            graph.checkpoint = dict(checkpoint)
        cursor, skip = self._replay_prefix(graph, attempt_root, manifest)
        for event in self._events(attempt_root / "execution.events.ndjson", skip_lines=skip):
            cursor += 1
            apply_journal_event(graph, event, cursor=cursor)

    def _replay_prefix(self, graph: RunGraph, attempt_root: Path, manifest: Mapping[str, Any]) -> tuple[int, int]:
        """Seed ``graph`` from the checkpoint and return ``(cursor, skip)``.

        ``skip`` is the number of valid journal lines already folded into the
        checkpoint snapshot; the caller must skip exactly this many leading
        events before reducing the tail so every fact is applied exactly once.
        Both values are zero when the manifest has no usable checkpoint.
        """
        checkpoint = _mapping(manifest.get("checkpoint"))
        payload = self._checkpoint_payload(attempt_root, checkpoint, "run_graph") if checkpoint else None
        if not payload:
            return 0, 0
        apply_run_graph_snapshot(graph, payload)
        resume_cursor = graph.event_cursor
        if payload.get("tasks_omitted"):
            execution_id = _string(graph.execution_id) or _string(payload.get("execution_id")) or attempt_root.name
            hydrated = self._trace_tasks(attempt_root, execution_id, resume_cursor)
            graph.tasks.clear()
            graph.tasks.update(hydrated)
        return resume_cursor, resume_cursor

    def _trace_tasks(self, attempt_root: Path, execution_id: str, through_seq: int) -> dict[str, dict]:
        """Rebuild task records up to a snapshot cursor from Trace v2 facts.

        ``tasks_omitted`` snapshots intentionally drop reports and task payloads;
        the Trace store remains their single durable authority.  Failure to read
        that evidence is a hard error rather than a silently empty task list.
        """
        from ..execution_module.journal import ExecutionJournal

        if through_seq <= 0:
            return {}
        try:
            journal = ExecutionJournal(attempt_root / "execution.events.ndjson", attempt_root.name, create=False)
        except (OSError, ValueError) as exc:
            raise ValueError("cannot reconstruct omitted run-graph tasks from Trace v2") from exc
        store = journal.store
        if not getattr(store, "available", False) or not store.has_execution(execution_id):
            raise ValueError("cannot reconstruct omitted run-graph tasks from Trace v2")
        try:
            if store.last_seq(execution_id) < through_seq:
                raise ValueError("cannot reconstruct omitted run-graph tasks from Trace v2")
        except (OSError, ValueError) as exc:
            raise ValueError("cannot reconstruct omitted run-graph tasks from Trace v2") from exc
        tasks: dict[str, dict] = {}
        after = 0
        try:
            while after < through_seq:
                page = store.events(
                    execution_id,
                    after=after,
                    before=through_seq + 1,
                    limit=1000,
                    hydrate=True,
                    types=TASK_FACT_EVENT_TYPES,
                )
                if not page:
                    break
                for event in page:
                    apply_task_event(tasks, event)
                next_after = int(page[-1].get("seq", after))
                if next_after <= after:
                    break
                after = next_after
        except (OSError, ValueError) as exc:
            raise ValueError("cannot reconstruct omitted run-graph tasks from Trace v2") from exc
        return tasks

    def recovery_checkpoint(self, execution_root: Path, execution_id: str | None = None) -> dict[str, object]:
        """Read one verified recovery checkpoint without materializing a swarm.

        A recovery checkpoint is evidence for a *new* attempt. It never
        deserializes an old scheduler, Agent, thread, or provider request.
        """
        attempt_root = self._attempt_root(execution_root, execution_id)
        if attempt_root is None:
            raise ValueError("No execution attempt is available for recovery")
        manifest = self._json(attempt_root / "execution-manifest.json")
        checkpoint = _mapping(manifest.get("checkpoint"))
        payload = self._checkpoint_payload(attempt_root, checkpoint, "run_graph")
        if payload is None or payload.get("kind") != "angelus.run-graph":
            raise ValueError("Execution has no recoverable RunGraph checkpoint")
        recovery = _mapping(checkpoint.get("recovery"))
        if recovery.get("strategy") != "new_attempt":
            raise ValueError("Execution checkpoint does not declare a safe recovery strategy")
        message = ""
        images: list[dict[str, object]] = []
        for event in self._events(attempt_root / "execution.events.ndjson"):
            if event.get("type") == "execution_started":
                message = _string(_mapping(event.get("data")).get("message")) or ""
                raw_images = _mapping(event.get("data")).get("images", [])
                if isinstance(raw_images, list):
                    images = [dict(item) for item in raw_images if isinstance(item, Mapping)]
                break
        if not message and not images:
            raise ValueError("Execution checkpoint has no recoverable initial message")
        run_graph = dict(payload)
        if run_graph.get("tasks_omitted"):
            execution_id = _string(manifest.get("execution_id")) or _string(run_graph.get("execution_id")) or attempt_root.name
            cursor = _int(run_graph.get("event_cursor"))
            run_graph["tasks"] = list(self._trace_tasks(attempt_root, execution_id, cursor).values())
            run_graph.pop("tasks_omitted", None)
        return {
            "source_execution_id": _string(manifest.get("execution_id")) or attempt_root.name,
            "source_attempt": _int(manifest.get("attempt")),
            "source_state": _string(manifest.get("state")) or "unknown",
            "checkpoint": dict(checkpoint),
            "run_graph": run_graph,
            "initial_message": message,
            "initial_images": images,
        }

    def events(
        self,
        session_id: str,
        execution_root: Path,
        *,
        execution_id: str | None = None,
        cursor: int = 0,
        limit: int = 500,
    ) -> dict[str, object]:
        """Project journal facts into versioned RunGraph events."""
        attempt_root = self._attempt_root(execution_root, execution_id)
        if attempt_root is None:
            raise LookupError("Session has no execution attempt")
        manifest = self._json(attempt_root / "execution-manifest.json")
        execution = _string(manifest.get("execution_id")) or attempt_root.name
        attempt = _int(manifest.get("attempt"))
        start = max(0, cursor)
        page: list[dict[str, object]] = []
        maximum = max(1, min(limit, 500))
        # A live stream polls with the cursor this projector last returned.  When
        # that cursor is exactly the state already reduced, continue from it
        # instead of re-reading the checkpoint and replaying every consumed fact.
        # Any other cursor falls back to the full replay below.
        identity = (str(attempt_root), session_id, execution, attempt)
        resumed = _cache_get(_PROJECTIONS, identity)
        if resumed is not _MISSING and resumed.sequence == start:
            graph = copy.deepcopy(resumed.graph)
            cursor_at, skip = start, start
        else:
            graph = RunGraph(session_id=session_id, execution_id=execution, attempt=attempt)
            # Only resume from the checkpoint when the caller already consumed every
            # fact up to it; otherwise the page must replay from the file start so
            # early events stay observable.
            cursor_at, skip = self._replay_prefix(graph, attempt_root, manifest)
            if cursor_at and start < cursor_at:
                # The caller still needs facts from before the checkpoint, so replay
                # the whole file rather than resuming mid-stream.
                graph = RunGraph(session_id=session_id, execution_id=execution, attempt=attempt)
                cursor_at, skip = 0, 0
        sequence = cursor_at
        has_more = False
        for event in self._events(attempt_root / "execution.events.ndjson", skip_lines=skip):
            if len(page) >= maximum:
                has_more = True
                break
            previous_run_state = graph.state
            agent = _string(event.get("agent")) or _string(_mapping(event.get("data")).get("agent"))
            previous_node_state = graph.nodes.get(agent).state if agent and agent in graph.nodes else None
            sequence += 1
            apply_journal_event(graph, event, cursor=sequence)
            if sequence <= start:
                continue
            page.append(_run_graph_event(graph, event, sequence, previous_run_state, previous_node_state))
        # The reduced graph stands at exactly ``sequence``, so a later poll that
        # resumes there can continue from it instead of replaying.
        _cache_put(_PROJECTIONS, identity, _Projection(graph, sequence))
        return {
            "events": page,
            "next_cursor": start + len(page),
            "has_more": has_more,
            "execution_id": execution,
        }

    def _attempt_root(self, root: Path, execution_id: str | None) -> Path | None:
        executions = root / "executions"
        if execution_id:
            if execution_id in {'.','..'} or '/' in execution_id or '\\' in execution_id:
                raise ValueError('invalid execution id')
            candidate = executions / execution_id
            if candidate.is_symlink() or candidate.resolve().parent != executions.resolve():
                raise ValueError('execution is outside this Session')
            return candidate if candidate.is_dir() else None
        candidates = [path for path in executions.iterdir() if path.is_dir() and not path.is_symlink()] if executions.is_dir() else []
        if not candidates:
            return None
        return max(candidates, key=lambda path: (_number(self._json(path / "execution-manifest.json").get("started_at")) or 0, path.name))

    def _checkpoint_payload(self, attempt_root: Path, checkpoint: Mapping[str, Any], key: str) -> Mapping[str, Any] | None:
        reference = _mapping(checkpoint.get(key))
        relative = _string(reference.get("path"))
        if not relative:
            return None
        candidate = (attempt_root / relative).resolve()
        if attempt_root.resolve() not in candidate.parents:
            return None
        expected_hash = _string(reference.get("sha256"))
        # The verified parse is a pure function of the file bytes, so it is keyed
        # on the stat identity instead of being re-read and re-hashed per poll.
        identity = _file_identity(candidate, expected_hash)
        if identity is not None:
            cached = _cache_get(_CHECKPOINT_PAYLOADS, identity)
            if cached is not _MISSING:
                return cached
        payload = self._read_checkpoint_payload(candidate, expected_hash)
        if identity is not None:
            _cache_put(_CHECKPOINT_PAYLOADS, identity, payload)
        return payload

    def _read_checkpoint_payload(self, candidate: Path, expected_hash: str | None) -> Mapping[str, Any] | None:
        """Verify and parse one checkpoint file; the caller memoizes the result."""
        if expected_hash:
            try:
                if hashlib.sha256(candidate.read_bytes()).hexdigest() != expected_hash:
                    return None
            except OSError:
                return None
        value = self._json(candidate)
        return value if isinstance(value, Mapping) else None

    @staticmethod
    def _events(path: Path, skip_lines: int = 0):
        """Seek the durable sequence after a checkpoint; never scan its prefix."""
        from ..execution_module.journal import ExecutionJournal
        yield from ExecutionJournal(path,path.parent.name,create=False).events(after=skip_lines)

    @staticmethod
    def _json(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return dict(value) if isinstance(value, Mapping) else {}


def _file_identity(path: Path, expected_hash: str | None) -> tuple[str, int, int, str] | None:
    """Return the stat identity a cached checkpoint parse is valid for."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return (str(path), stat.st_size, stat.st_mtime_ns, expected_hash or "")


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _string(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _int(value: object) -> int:
    return value if isinstance(value, int) and value >= 0 else 0


def _run_state(value: object) -> RunState:
    try:
        return RunState(str(value))
    except ValueError:
        return RunState.IDLE


def _run_graph_event(
    graph: RunGraph,
    journal: Mapping[str, Any],
    sequence: int,
    previous_run_state: RunState,
    previous_node_state: object,
) -> dict[str, object]:
    """Encode one reduced journal fact as the stable graph-event schema."""
    data = _mapping(journal.get("data"))
    agent = _string(journal.get("agent")) or _string(data.get("agent"))
    journal_type = str(journal.get("type", ""))
    if journal_type == "runtime:warning":
        # Warnings are lifecycle notices; keep them off node activity events.
        agent = None
    node = graph.nodes.get(agent) if agent else None
    payload: dict[str, object] = {"journal_type": journal_type}
    # Carry delegation facts on every event so SSE consumers can build the
    # collaboration topology without waiting for a full graph refetch.
    if node is not None:
        parent_id = (
            node.parent_id
            or _string(data.get("parent_id"))
            or _string(data.get("parent"))
            or _string(data.get("reply_to"))
        )
        if parent_id:
            payload["parent_id"] = parent_id
        if node.origin:
            payload["origin"] = node.origin
        if node.task_id:
            payload["task_id"] = node.task_id
        if node.plan_task_id:
            payload["plan_task_id"] = node.plan_task_id
    if node is not None and node.state != previous_node_state:
        kind = "node.state_changed"
        payload.update({"from": previous_node_state, "to": node.state, "reason": node.reason, "error": node.error})
    elif graph.state != previous_run_state:
        kind = "run.state_changed"
        payload.update({"from": previous_run_state, "to": graph.state, "reason": graph.stop_reason, "error": graph.error})
    elif journal_type == "checkpoint_committed":
        kind = "checkpoint.committed"
        payload["generation"] = data.get("generation")
    else:
        kind = "node.activity" if node is not None else "run.activity"
    if journal.get("message"):
        payload["message"] = str(journal["message"])
    return {
        "schema_version": 1,
        "kind": "angelus.run-graph-event",
        "execution_id": graph.execution_id,
        "sequence": sequence,
        "type": kind,
        "node_id": agent,
        "occurred_at": _number(journal.get("timestamp")),
        "data": payload,
    }
