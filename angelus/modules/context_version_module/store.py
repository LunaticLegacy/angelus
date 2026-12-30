"""Immutable context revisions over llmfetcher's SQLite checkpoint format."""
from __future__ import annotations

from dataclasses import dataclass, replace
from contextlib import closing
import hashlib
import json
import sqlite3
import time
from collections.abc import Sequence
from pathlib import Path
from llmfetcher.context_handlers.durable import read_context_metadata
from typing import Any, cast
from uuid import uuid4

from llmfetcher.context_handlers.archive_retrieval import (
    ArchiveEvidence,
    ArchiveRetrievalConfig,
    retrieve_archive,
)
from llmfetcher.context_handlers.linear.codec import (
    context_item_from_dict,
    context_item_to_dict,
    tool_result_from_dict,
    tool_result_to_dict,
)
from llmfetcher.llm_types import (
    ContextItem,
    JsonObject,
    JsonValue,
    LLMContext,
    ToolResultRecord,
)

from ...lock_pool import LockPool, PooledLock
from ..settings_module.json_schema import decode_record, encode_record
from ..settings_module.json_store import JsonSchemaError, publish_json, read_json
from .messages import ContextCompactedMessage, ContextEntry, ContextMessage


class ContextVersionError(ValueError):
    """Safe context revision or edit rejection."""


class _ArchiveToolResultStore:
    """Resolve tool references from a read-only archive projection."""

    def __init__(self, tool_results: dict[str, ToolResultRecord]) -> None:
        self._tool_results = tool_results

    def resolve_tool_result(self, result_id: Any) -> ToolResultRecord:
        try:
            return self._tool_results[result_id.value]
        except KeyError:
            raise KeyError(
                f"no stored tool result for {result_id.value!r}"
            ) from None


@dataclass(frozen=True)
class ContextEditOperation:
    kind: str
    target_record_id: str = ""
    content: str = ""
    role: str = "user"


@dataclass(frozen=True)
class ContextRevision:
    """Immutable metadata describing one context snapshot."""

    revision_id: str
    parent_revision_id: str | None
    agent: str
    created_at: float
    actor: str
    reason: str
    operations: tuple[ContextEditOperation, ...]
    restored_from: str | None
    snapshot_sha256: str


@dataclass(frozen=True)
class ContextRevisionDocument:
    """The complete ``context-revisions/<revision_id>.json`` document.

    ``messages`` stays the projection llmfetcher's
    ``context_item_to_dict``/``context_item_from_dict`` pair produces: the
    message schema belongs to the linear context handler, and duplicating it
    here would create a third representation that could drift from the one the
    handler restores.
    """

    revision: ContextRevision
    messages: tuple[ContextEntry, ...]


@dataclass(frozen=True)
class ArchiveSearchResult:
    """Ranked lexical evidence from one Agent's compacted-out archive."""

    agent: str
    query: str
    archive_records: int
    scanned_records: int
    evidence: tuple[ArchiveEvidence, ...]


@dataclass(frozen=True)
class ArchiveRecordResult:
    """One full archived context record resolved by timeline identity."""

    agent: str
    record: LLMContext


def _normalize_revision(value: JsonValue) -> JsonValue:
    """Migrate legacy revision fields before the strict decoder runs.

    Older revision files omitted ``ImageReference.detail`` and used
    ``reasoning`` / ``reasoning_content`` instead of ``content_reasoning``.
    Filling those is a schema migration, not a runtime fallback: any other
    unknown or missing field still fails the strict decoder.
    """
    if not isinstance(value, dict):
        return value
    messages = value.get("messages")
    if not isinstance(messages, list):
        return value
    for message in messages:
        if not isinstance(message, dict):
            continue
        _normalize_images(message.get("images"))
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list):
            for tool in tool_calls:
                if isinstance(tool, dict):
                    _normalize_images(tool.get("images"))
        if "content_reasoning" not in message:
            for alias in ("reasoning_content", "reasoning"):
                candidate = message.get(alias)
                if isinstance(candidate, str):
                    message["content_reasoning"] = candidate
                    break
            else:
                message["content_reasoning"] = ""
        message.pop("reasoning_content", None)
        message.pop("reasoning", None)
    return value


def _normalize_images(value: JsonValue) -> None:
    """Fill the optional image detail default omitted by older revisions."""
    if not isinstance(value, list):
        return
    for image in value:
        if isinstance(image, dict):
            image.setdefault("detail", "auto")


class ContextVersionStore:
    """Version and rewrite only one live Agent's active linear context."""

    def __init__(self, agent: Any, agent_name: str) -> None:
        if agent.context_path is None:
            raise ContextVersionError("Agent context persistence is unavailable")
        self.agent, self.agent_name = agent, agent_name
        self.path = Path(agent.context_path)
        self.revisions = self.path.parent / "context-revisions"
        # One lock per Agent checkpoint: two stores opened on the same Agent
        # still serialize, while independent Agents edit without contending on
        # a process-wide lock.
        self._lock = _context_lock(self.path)

    def inspect(self) -> dict[str, object]:
        """Return the active records, revision identity and stored history.

        Flushing the live handler is a durable write, so it runs before the
        critical section: the durable store serializes concurrent writers of
        one checkpoint itself and rejects a stale revision. The lock is taken
        only to pair the in-memory transcript with the durable revision
        identity, which are the two halves of one consistent view. Archive
        paging, revision-file decoding and record digests are read-only or pure
        computation, so they run after the lock is released.
        """
        self._persist()
        with self._lock:
            entries = self._messages()
            active = [item for item in entries if isinstance(item, ContextMessage)]
            metadata = self._metadata()
        archive, _ = self._archive_projection()
        return {
            "agent": self.agent_name,
            "revision_id": metadata.get("revision_id"),
            "archive_records": len(archive),
            "records": [
                self._record(item, index)
                for index, item in enumerate(active, 1)
            ],
            "revisions": self._revision_history(),
        }

    def _revision_history(self) -> list[dict[str, object]]:
        """Decode every stored revision document as read-only history.

        A revision document is immutable and is published before it can be
        referenced, so this directory scan needs no lock.

        Returns:
            One encoded revision summary per stored document, in file order.

        Raises:
            ContextVersionError: If a stored revision document is unreadable.
        """
        history: list[dict[str, object]] = []
        for path in sorted(self.revisions.glob("*.json")) if self.revisions.is_dir() else ():
            try:
                document = decode_record(
                    ContextRevisionDocument,
                    _normalize_revision(cast("JsonValue", read_json(path, None))),
                    f"context revision {path.name}",
                )
            except (JsonSchemaError, ValueError) as exc:
                raise ContextVersionError(
                    f"invalid context revision: {path.name}"
                ) from exc
            history.append(encode_record(document.revision))
        return history

    def search_archive(self, query: str, limit: int = 5) -> ArchiveSearchResult:
        """Search this Agent's compacted-out raw records without mutation.

        Args:
            query: Lexical query over archived content, reasoning and tools.
            limit: Maximum evidence records, clamped to one through 20.

        Returns:
            Ranked evidence with provenance plus archive and scan counts.

        Raises:
            ContextVersionError: If the query is empty.
        """
        normalized = query.strip()
        if not normalized:
            raise ContextVersionError("archive query is required")
        try:
            bounded = max(1, min(int(limit), 20))
        except (TypeError, ValueError):
            bounded = 5
        records, tool_results = self._archive_projection()
        result = retrieve_archive(
            normalized,
            records,
            store=_ArchiveToolResultStore(tool_results),
            config=ArchiveRetrievalConfig(
                max_results=bounded,
                max_chars_per_record=2_000,
            ),
        )
        return ArchiveSearchResult(
            agent=self.agent_name,
            query=normalized,
            archive_records=len(records),
            scanned_records=result.scanned_records,
            evidence=result.evidence,
        )

    def read_archive(self, timeline: int) -> ArchiveRecordResult:
        """Return one compacted-out raw record by its timeline identity.

        Args:
            timeline: Stable timeline number of the archived record.

        Returns:
            The full archived record, including reasoning and tool evidence.

        Raises:
            ContextVersionError: If the timeline is invalid or absent.
        """
        try:
            wanted = int(timeline)
        except (TypeError, ValueError):
            raise ContextVersionError("timeline must be an integer") from None
        records, tool_results = self._archive_projection()
        for record in records:
            if int(record.timeline) == wanted:
                entry = ContextMessage.from_item(record, tool_results)
                if not isinstance(entry, ContextMessage):
                    break
                return ArchiveRecordResult(agent=self.agent_name, record=entry.to_context())
        raise ContextVersionError("archive record is unavailable")

    def apply(self, expected_revision_id: str | None, operations: list[ContextEditOperation], reason: str) -> dict[str, object]:
        if not operations: raise ContextVersionError("at least one operation is required")
        # The durable flush precedes the critical section and the inspection
        # that reports the new revision follows it: the lock covers only the
        # revision decision.  The immutable revision documents that decision
        # names are published after it, and the decision is then re-validated in
        # the critical section that activates it.
        self._persist()
        with self._lock:
            entries = self._messages(); current = self._current_revision_id()
            active = [item for item in entries if isinstance(item, ContextMessage)]
            compacted = [item for item in entries if isinstance(item, ContextCompactedMessage)]
            if expected_revision_id != current: raise ContextVersionError("context revision is stale; inspect again")
            baseline = [*compacted, *active]
            for operation in operations:
                refs = {cast("str", self._record(item, i)["record_id"]): i - 1 for i, item in enumerate(active, 1)}
                if operation.target_record_id not in refs: raise ContextVersionError("edit target is not active")
                index = refs[operation.target_record_id]
                if operation.kind == "replace_content": active[index] = replace(active[index], content=operation.content)
                elif operation.kind == "delete": active.pop(index)
                elif operation.kind == "insert_after":
                    if operation.role not in {"user", "assistant", "tool"}: raise ContextVersionError("invalid inserted role")
                    active.insert(index + 1, ContextMessage(role=operation.role, timeline=0, content=operation.content))
                else: raise ContextVersionError("unsupported context edit")
            snapshot = [*compacted, *active]
        # Each revision document is unreferenced until the pointer below names
        # it, so publishing it needs only its own leaf writer lock: no fsync runs
        # inside the per-Agent state lock any more.
        published: list[str] = []
        parent = current
        if parent is None:
            parent = self._snapshot(baseline, None, "system", "Automatic baseline", [])
            published.append(parent)
        revision = self._snapshot(snapshot, parent, "tool", reason, operations)
        published.append(revision)
        try:
            activated = self._activate_if_current(snapshot, revision, expected_revision_id)
        except BaseException:
            self._withdraw_revision_documents(published, revision)
            raise
        if not activated:
            for item in published: self._discard_revision(item)
            raise ContextVersionError("context revision is stale; inspect again")
        return self.inspect()

    def restore(self, expected_revision_id: str | None, revision_id: str, reason: str) -> dict[str, object]:
        self._persist()
        with self._lock:
            current = self._current_revision_id()
        if expected_revision_id != current: raise ContextVersionError("context revision is stale; inspect again")
        # The restore source is an immutable revision document, so decoding it
        # happens outside the critical section; the revision decision is then
        # re-validated in the critical section that activates it.
        document = self._decode_revision(revision_id)
        messages = list(document.messages)
        # The new revision document is published outside the state lock; the
        # decision that named it is re-validated in the critical section that
        # activates it, so a superseded restore still fails as stale.
        new_revision = self._snapshot(messages, current, "tool", reason, [], restored_from=revision_id)
        try:
            activated = self._activate_if_current(messages, new_revision, expected_revision_id)
        except BaseException:
            self._withdraw_revision_documents([new_revision], new_revision)
            raise
        if not activated:
            self._discard_revision(new_revision)
            raise ContextVersionError("context revision is stale; inspect again")
        return self.inspect()

    def _decode_revision(self, revision_id: str) -> ContextRevisionDocument:
        """Decode one immutable stored revision document.

        Args:
            revision_id: Stored revision identity to read back.

        Returns:
            The decoded revision document.

        Raises:
            ContextVersionError: If the document is absent or unreadable.
        """
        try:
            return decode_record(
                ContextRevisionDocument,
                _normalize_revision(cast("JsonValue", read_json(self.revisions / f"{revision_id}.json", None))),
                f"context revision {revision_id}",
            )
        except JsonSchemaError as exc:
            raise ContextVersionError("revision is unavailable") from exc

    def _persist(self) -> None:
        if not self.agent.context_handler.save(self.path):
            raise ContextVersionError("could not persist the live Agent context")

    def _linear(self) -> Any:
        return self.agent.context_handler.linear

    def _archive_projection(self) -> tuple[list[ContextItem], dict[str, ToolResultRecord]]:
        """Read the archive and its tool results from the durable checkpoint.

        ``ContextHandlerLinear.load`` intentionally keeps archived rows out of
        its live in-memory window.  The context tools are read-only views, so
        they must page the SQLite archive directly after a process reload.
        In-memory handlers used by older callers remain supported as a
        fallback when no durable storage port is available.
        """
        linear = self._linear()
        storage = getattr(linear, "storage", None)
        if storage is None or not hasattr(storage, "read_archive_page") or not self.path.exists():
            return list(linear.archive), dict(linear.tool_results)

        rows: list[JsonObject] = []
        before_timeline: int | None = None
        while True:
            page = storage.read_archive_page(
                self.path,
                before_timeline=before_timeline,
                limit=200,
            )
            rows.extend(cast(JsonObject, row) for row in page.rows)
            if not page.has_more:
                break
            before_timeline = page.next_before
            if before_timeline is None:
                raise ContextVersionError("archive pagination returned an invalid cursor")

        records_by_timeline = {
            item.timeline: item
            for item in (context_item_from_dict(row) for row in rows)
        }
        # A compaction can complete just before the handler's next save. Keep
        # that in-memory tail visible while treating durable rows as the
        # source of truth after a process reload.
        records_by_timeline.update({item.timeline: item for item in linear.archive})
        records = [
            records_by_timeline[timeline]
            for timeline in sorted(records_by_timeline)
        ]
        tool_results = dict(getattr(linear, "tool_results", {}))
        result_ids = [
            call.result_id.value
            for item in records
            if item.kind == "assistant"
            for call in item.tool_calls
            if call.result_id is not None
        ]
        if result_ids:
            pointer = self._pointer()
            database_name = pointer.get("database")
            if not isinstance(database_name, str):
                raise ContextVersionError("unsupported context checkpoint")
            database = self.path.with_name(database_name)
            for result_id, payload in storage.read_tool_results(database, result_ids):
                decoded = json.loads(payload)
                if not isinstance(decoded, dict):
                    raise ContextVersionError("tool result payload must be an object")
                tool_results[result_id] = tool_result_from_dict(cast(JsonObject, decoded))
        return records, tool_results

    def _pointer(self) -> dict[str, object]:
        try:value = read_context_metadata(self.path) if self.path.exists() else {}
        except (OSError,sqlite3.Error,ValueError) as error:raise ContextVersionError(str(error)) from error
        if not isinstance(value, dict):
            raise ContextVersionError("context checkpoint pointer must be an object")
        return cast("dict[str, object]", value)

    def _metadata(self) -> dict[str, object]:
        value = self._pointer().get("context_editing", {})
        if not isinstance(value, dict):
            raise ContextVersionError("context_editing metadata must be an object")
        return cast("dict[str, object]", value)

    def _current_revision_id(self) -> str | None:
        value = self._metadata().get("revision_id")
        return value if isinstance(value, str) else None

    def _messages(self) -> list[ContextEntry]:
        linear = self._linear()
        entries: list[ContextEntry] = []
        if linear.abstract is not None:
            entries.append(ContextCompactedMessage.from_summary(linear.abstract))
        entries.extend(
            ContextMessage.from_item(item, linear.tool_results)
            for item in linear.messages
        )
        return entries

    def _record(self, item: ContextMessage, ordinal: int) -> JsonObject:
        images = [cast("JsonObject", encode_record(image)) for image in item.images]
        stable = f"{ordinal}:{item.timeline}:{item.role}:{item.content}"
        stable += json.dumps(images, sort_keys=True)
        return cast("JsonObject", {
            "record_id": hashlib.sha256(stable.encode()).hexdigest()[:24],
            "ordinal": ordinal,
            "timeline": item.timeline,
            "role": item.role,
            "content": item.content,
            "images": images,
            "has_tool_calls": bool(item.tool_calls),
        })

    def _snapshot(self, messages: list[ContextEntry], parent: str | None, actor: str, reason: str,
                  operations: Sequence[ContextEditOperation], restored_from: str | None = None) -> str:
        """Build and durably publish one immutable revision document.

        Call this outside the per-Agent state lock: the document is a complete
        replacement of a file nothing references yet, so the per-document leaf
        writer lock inside :func:`publish_json` is the only serialization it
        needs and the fsync never extends a revision decision.

        Returns:
            The identity the caller must activate, or withdraw on a lost race.
        """
        revision_id = uuid4().hex
        encoded_messages = [encode_record(message) for message in messages]
        revision = ContextRevision(
            revision_id=revision_id,
            parent_revision_id=parent,
            agent=self.agent_name,
            created_at=time.time(),
            actor=actor,
            reason=reason[:1000],
            operations=tuple(operations),
            restored_from=restored_from,
            snapshot_sha256=hashlib.sha256(
                json.dumps(encoded_messages, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest(),
        )
        document = ContextRevisionDocument(
            revision=revision,
            messages=tuple(messages),
        )
        publish_json(self.revisions / f"{revision_id}.json", encode_record(document))
        return revision_id

    def _activate_if_current(self, messages: list[ContextEntry], revision_id: str, expected_revision_id: str | None) -> bool:
        """Activate one published revision only if its decision is still current.

        The revision document is durable before the pointer commits, so the
        optimistic check ``apply``/``restore`` started from is re-validated here,
        in the same critical section as the activation it guards.

        Returns:
            ``True`` when this caller activated its revision, ``False`` when a
            concurrent edit advanced the pointer after the decision was taken.
        """
        with self._lock:
            if self._current_revision_id() != expected_revision_id:
                return False
            self._activate(messages, revision_id)
            return True

    def _discard_revision(self, revision_id: str) -> None:
        """Withdraw one revision document published by a superseded decision.

        Runs outside the state lock: the identity was allocated by the losing
        call and nothing else can reference it, so removing the file keeps a
        lost race out of the stored revision history.
        """
        try:
            (self.revisions / f"{revision_id}.json").unlink()
        except OSError:
            # The stale rejection is the answer the caller needs; an unreferenced
            # document left behind is harmless and still decodes as history.
            pass

    def _withdraw_revision_documents(self, published: Sequence[str], revision_id: str) -> None:
        """Withdraw documents a rejected activation never made current.

        ``_activate`` can still refuse a decision the state lock could not see:
        the durable handler re-checks the revision it replaces, and a concurrent
        save may advance it while the revision document is published.  Such a
        refusal commits nothing, so the documents this call published would only
        be unreferenced history.  A document the pointer or the live handler
        already names stays, so a partially committed edit keeps its audit
        document.
        """
        try:
            if self._current_revision_id() == revision_id:
                return
        except ContextVersionError:
            # The pointer is unreadable: keep the documents rather than guess.
            return
        editing = getattr(self._linear(), "context_editing", None)
        if isinstance(editing, dict) and editing.get("revision_id") == revision_id:
            return
        for item in published:
            self._discard_revision(item)

    def _activate(self, messages: list[ContextEntry], revision_id: str) -> None:
        linear = self._linear()
        compacted = next(
            (item for item in messages if isinstance(item, ContextCompactedMessage)),
            None,
        )
        active = [item for item in messages if isinstance(item, ContextMessage)]
        pointer = self._pointer(); database_name = pointer.get("database")
        if not isinstance(database_name, str): raise ContextVersionError("unsupported context checkpoint")
        database = self.path.parent / database_name
        items: list[ContextItem] = []
        records: list[ToolResultRecord] = []
        for entry in active:
            item, entry_results = entry.to_item_with_results()
            items.append(item)
            records.extend(entry_results)
        if getattr(linear,'_durable',None) is not None:
            try:
                linear.activate_edit(items,records,compacted.to_summary() if compacted else None,{'revision_id':revision_id,'graph_stale':True})
            except (OSError,sqlite3.Error,ValueError) as error:
                raise ContextVersionError(str(error)) from error
            reset=getattr(self.agent.context_handler,'_init_session_state',None)
            if reset:reset()
            return
        with closing(sqlite3.connect(database, timeout=30)) as connection:
            connection.execute("PRAGMA busy_timeout = 30000")
            archive_max = connection.execute("SELECT COALESCE(MAX(timeline), 0) FROM archive").fetchone()[0]
            message_max = connection.execute("SELECT COALESCE(MAX(timeline), 0) FROM messages").fetchone()[0]
            start = max(int(archive_max), int(message_max), int(linear._round)) + 1
            normalized = [replace(item, timeline=start + offset) for offset, item in enumerate(items)]
            payloads = [context_item_to_dict(item) for item in normalized]
            connection.execute("DELETE FROM messages")
            connection.executemany(
                "INSERT INTO messages(timeline, payload) VALUES (:timeline, :payload)",
                [
                    {
                        "timeline": int(payload["timeline"]),
                        "payload": json.dumps(payload, ensure_ascii=False),
                    }
                    for payload in payloads
                ],
            )
            for record in records:
                connection.execute(
                    "INSERT OR REPLACE INTO tool_results(result_id, payload) "
                    "VALUES (:result_id, :payload)",
                    {
                        "result_id": record.result_id.value,
                        "payload": json.dumps(tool_result_to_dict(record), ensure_ascii=False),
                    },
                )
            connection.commit()
        linear.abstract = compacted.to_summary() if compacted is not None else None
        linear.messages = list(normalized)
        linear.tool_results.update({record.result_id.value: record for record in records})
        linear._persisted_result_ids.update(record.result_id.value for record in records)
        linear._round = normalized[-1].timeline if normalized else start
        linear._storage_message_high_water = linear._round
        linear.context_editing = {"revision_id": revision_id, "graph_stale": True}
        self.agent.context_handler._init_session_state()
        if not linear.save(self.path): raise ContextVersionError("edited context could not be activated")


# Bounded pool of per-checkpoint editor locks.  An idle key is evicted once the
# pool exceeds its limit, a key whose lock is held or awaited never is; because
# a handle resolves this pool on every ``with``, one Agent context can never be
# serialized by two locks at once.
_CONTEXT_LOCKS = LockPool("context_version_module.context_locks")


def _context_lock(path: Path) -> PooledLock:
    """Return the handle for the process-local lock shared by one Agent context.

    Args:
        path: Durable checkpoint pointer owned by exactly one Agent.

    Returns:
        A handle for the reentrant lock serializing that Agent's context
        revisions.  The handle proxies the underlying ``threading.RLock`` and
        pins its pool entry only while a thread holds or awaits it.
    """
    # Keyed by the resolved checkpoint path so every store opened on the same
    # Agent shares one lock, while other Agents never contend with it.  The
    # pool is process-local and bounded: it evicts a key nobody is using once
    # it holds more than its limit, so a long-lived process that edited many
    # Agent contexts keeps no lock per finished Agent.
    return _CONTEXT_LOCKS.borrow(path.resolve())
