"""Offline Trace v1 -> v2 conversion for one Session database.

The runtime never migrates old traces automatically. This explicit tool reads
one v1 ``trace.sqlite3`` in read-only mode, builds a fresh v2 database in a
temporary sibling file, preserves immutable content/entities/streams/events,
rebuilds prefix-sharing request nodes, moves event fingerprints out of metadata,
and verifies integrity before optionally replacing the source atomically.

Run from repository root:

    python scripts/compact_trace_v1_to_v2.py SOURCE [--output PATH | --in-place]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
import zlib
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from angelus.modules.execution_module.trace_codec import canonical, request_node_id


TABLES_V1 = {
    "content_blocks",
    "executions",
    "invocations",
    "calls",
    "call_attempts",
    "request_items",
    "tool_calls",
    "events",
    "event_contents",
    "streams",
    "stream_chunks",
}


def _copy_rows(source: sqlite3.Connection, target: sqlite3.Connection, table: str, columns: tuple[str, ...], batch: int = 2000) -> int:
    """Stream rows from one table preserving the supplied column order."""
    sql = f'SELECT {", ".join(columns)} FROM "{table}"'
    placeholders = ",".join("?" for _ in columns)
    insert = f'INSERT INTO "{table}" ({", ".join(columns)}) VALUES ({placeholders})'
    total = 0
    cursor = source.execute(sql)
    while True:
        rows = cursor.fetchmany(batch)
        if not rows:
            break
        target.executemany(insert, rows)
        total += len(rows)
    return total


def _validate_content_block(media_type: str, codec: str, raw_bytes: int, stored_bytes: int, payload: bytes, content_id: str) -> None:
    """Verify one immutable content row before copying it."""
    if len(payload) != stored_bytes:
        raise ValueError(f"content length mismatch for {content_id}")
    if codec == "zlib":
        decoder = zlib.decompressobj()
        raw = decoder.decompress(payload, raw_bytes + 1)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError(f"invalid compressed content for {content_id}")
    elif codec == "identity":
        raw = bytes(payload)
    else:
        raise ValueError(f"unknown content codec {codec!r}")
    if len(raw) != raw_bytes:
        raise ValueError(f"content raw length mismatch for {content_id}")
    digest = hashlib.sha256(media_type.encode("utf-8") + b"\0" + raw).hexdigest()
    if digest != content_id:
        raise ValueError(f"content hash mismatch for {content_id}")


def _build_schema(target: sqlite3.Connection) -> None:
    """Create the v2 schema without the DDL's own transaction wrappers."""
    sql = (ROOT / "angelus/modules/execution_module/trace_schema.sql").read_text(encoding="utf-8")
    statement = ""
    for line in sql.splitlines():
        if line.lstrip().startswith("--"):
            continue
        statement += line + "\n"
        if sqlite3.complete_statement(statement):
            stripped = statement.strip()
            if stripped not in ("BEGIN IMMEDIATE;", "COMMIT;"):
                target.execute(statement)
            statement = ""


def _migrate_request_nodes(source: sqlite3.Connection, target: sqlite3.Connection) -> tuple[int, int]:
    """Rebuild request_nodes and call_attempt head/count columns from v1 items."""
    source.row_factory = sqlite3.Row
    batch: list[tuple[str, str, str | None, str, int]] = []
    node_cache: dict[str, tuple[str, str | None, str, int]] = {}
    heads: dict[tuple[str, str], tuple[str | None, int]] = {}
    current: tuple[str, str] | None = None
    parent: str | None = None
    depth = 0
    total = 0

    def flush() -> None:
        nonlocal batch
        if batch:
            target.executemany(
                "INSERT INTO request_nodes(node_id,section,parent_id,content_id,depth) VALUES(?,?,?,?,?)",
                batch,
            )
            batch = []

    cursor = source.execute(
        "SELECT attempt_id, section, ordinal, content_id FROM request_items "
        "ORDER BY attempt_id, section, ordinal"
    )
    while True:
        rows = cursor.fetchmany(5000)
        if not rows:
            break
        for row in rows:
            key = (row["attempt_id"], row["section"])
            if key != current:
                if current is not None:
                    heads[current] = (parent, depth)
                current = key
                parent = None
                depth = 0
            expected_ordinal = depth
            if row["ordinal"] != expected_ordinal:
                raise ValueError(
                    f"request_items ordinal gap for {row['attempt_id']} {row['section']}: "
                    f"expected {expected_ordinal}, got {row['ordinal']}"
                )
            depth += 1
            node_id = request_node_id(row["section"], parent, row["content_id"])
            expected = (row["section"], parent, row["content_id"], depth)
            existing = node_cache.get(node_id)
            if existing is None:
                node_cache[node_id] = expected
                batch.append((node_id, row["section"], parent, row["content_id"], depth))
            elif existing != expected:
                raise ValueError(f"request node conflict for {node_id}")
            parent = node_id
            total += 1
            if len(batch) >= 5000:
                flush()
    if current is not None:
        heads[current] = (parent, depth)
    flush()
    target.executemany(
        "UPDATE call_attempts SET messages_head_id=?, messages_count=?, "
        "tools_head_id=?, tools_count=? WHERE attempt_id=?",
        [
            (
                heads.get((attempt_id, "messages"), (None, 0))[0],
                heads.get((attempt_id, "messages"), (None, 0))[1],
                heads.get((attempt_id, "tools"), (None, 0))[0],
                heads.get((attempt_id, "tools"), (None, 0))[1],
                attempt_id,
            )
            for attempt_id in (
                row[0] for row in source.execute("SELECT attempt_id FROM call_attempts")
            )
        ],
    )
    return total, len(node_cache)


def _migrate_events(source: sqlite3.Connection, target: sqlite3.Connection) -> int:
    """Copy events, moving the v1 metadata _fingerprint into the v2 BLOB column."""
    columns = (
        "execution_id", "seq", "event_id", "type", "timestamp", "agent_id",
        "invocation_id", "call_id", "attempt_id", "tool_id", "message", "metadata_json",
    )
    cursor = source.execute(f'SELECT {", ".join(columns)} FROM events ORDER BY execution_id, seq')
    count = 0
    while True:
        rows = cursor.fetchmany(2000)
        if not rows:
            break
        converted = []
        for row in rows:
            metadata = json.loads(row[11])
            if not isinstance(metadata, dict):
                raise ValueError(f"event {row[0]}:{row[1]} metadata is not an object")
            fingerprint = metadata.pop("_fingerprint", None)
            if not isinstance(fingerprint, str) or len(fingerprint) != 64:
                raise ValueError(f"event {row[0]}:{row[1]} has no v1 _fingerprint")
            try:
                fingerprint_bytes = bytes.fromhex(fingerprint)
            except ValueError as exc:
                raise ValueError(f"event {row[0]}:{row[1]} has invalid fingerprint") from exc
            metadata_json = canonical(metadata).decode("utf-8")
            converted.append((*row[:11], metadata_json, fingerprint_bytes))
        # The last two values are intentionally appended after the 12 source columns.
        target.executemany(
            "INSERT INTO events(execution_id,seq,event_id,type,timestamp,agent_id,invocation_id,call_id,"
            "attempt_id,tool_id,message,metadata_json,fingerprint) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            converted,
        )
        count += len(converted)
    return count


def _verify_nodes(target: sqlite3.Connection) -> None:
    """Recompute every stored node identity and parent/depth relation."""
    rows = target.execute(
        "SELECT n.node_id,n.section,n.parent_id,n.content_id,n.depth,p.section,p.depth "
        "FROM request_nodes n LEFT JOIN request_nodes p ON p.node_id=n.parent_id"
    )
    for node_id, section, parent_id, content_id, depth, parent_section, parent_depth in rows:
        if request_node_id(section, parent_id, content_id) != node_id:
            raise ValueError(f"request node hash mismatch: {node_id}")
        if parent_id is None:
            if depth != 1:
                raise ValueError(f"request node root depth mismatch: {node_id}")
        elif parent_section != section or parent_depth + 1 != depth:
            raise ValueError(f"request node parent mismatch: {node_id}")
    rows = target.execute(
        "SELECT a.attempt_id,a.messages_head_id,a.messages_count,a.tools_head_id,a.tools_count,"
        "m.section,m.depth,t.section,t.depth FROM call_attempts a "
        "LEFT JOIN request_nodes m ON m.node_id=a.messages_head_id "
        "LEFT JOIN request_nodes t ON t.node_id=a.tools_head_id"
    )
    for attempt_id, messages_head, messages_count, tools_head, tools_count, m_section, m_depth, t_section, t_depth in rows:
        if messages_head is None:
            if messages_count != 0:
                raise ValueError(f"{attempt_id} messages has count without head")
        elif m_section != "messages" or m_depth != messages_count:
            raise ValueError(f"{attempt_id} messages head/count mismatch")
        if tools_head is None:
            if tools_count != 0:
                raise ValueError(f"{attempt_id} tools has count without head")
        elif t_section != "tools" or t_depth != tools_count:
            raise ValueError(f"{attempt_id} tools head/count mismatch")


def _decode_content(payload: bytes, codec: str, media_type: str) -> object:
    raw = zlib.decompress(payload) if codec == "zlib" else bytes(payload)
    text = raw.decode("utf-8")
    return json.loads(text) if media_type == "application/json" else text


def _verify_request_hashes(target: sqlite3.Connection) -> int:
    """Reconstruct every stored request from v2 nodes and verify request_sha256."""
    cache: dict[str, object] = {}

    def content(content_id: str | None) -> object:
        if content_id is None:
            return None
        if content_id in cache:
            return cache[content_id]
        row = target.execute(
            "SELECT media_type, codec, payload FROM content_blocks WHERE content_id=?",
            (content_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"missing content block {content_id}")
        value = _decode_content(bytes(row[2]), row[1], row[0])
        if len(cache) >= 8192:
            cache.clear()
        cache[content_id] = value
        return value

    def chain(head: str | None) -> list[object]:
        if head is None:
            return []
        rows = target.execute(
            "WITH RECURSIVE chain(node_id,parent_id,content_id,depth) AS ("
            "SELECT node_id,parent_id,content_id,depth FROM request_nodes WHERE node_id=? "
            "UNION ALL SELECT n.node_id,n.parent_id,n.content_id,n.depth FROM request_nodes n "
            "JOIN chain c ON n.node_id=c.parent_id"
            ") SELECT content_id FROM chain ORDER BY depth ASC",
            (head,),
        ).fetchall()
        return [content(row[0]) for row in rows]

    attempts = target.execute(
        "SELECT attempt_id, parameters_id, request_sha256, messages_head_id, tools_head_id "
        "FROM call_attempts"
    ).fetchall()
    for attempt_id, parameters_id, request_sha256, messages_head, tools_head in attempts:
        body = content(parameters_id)
        if body is None:
            continue
        if not isinstance(body, dict):
            raise ValueError(f"{attempt_id} request parameters are not an object")
        body["messages"] = chain(messages_head)
        body["tools"] = chain(tools_head)
        digest = hashlib.sha256(canonical(body)).hexdigest()
        if digest != request_sha256:
            raise ValueError(f"{attempt_id} request hash mismatch")
    return len(attempts)


def convert(source_path: Path, output_path: Path, *, verify_requests: bool = True) -> dict[str, object]:
    """Convert one v1 trace database into a verified v2 database."""
    source_path = source_path.resolve()
    output_path = output_path.resolve()
    if not source_path.is_file() or source_path.is_symlink():
        raise ValueError(f"source trace database is missing or unsafe: {source_path}")
    if output_path.exists() and not output_path.is_file():
        raise ValueError(f"output path is not a file: {output_path}")
    if output_path == source_path:
        raise ValueError("convert() requires a separate output path; use --in-place for replacement")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_name(output_path.name + f".tmp-{os.getpid()}")
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = temp_path.with_name(temp_path.name + suffix)
        if candidate.exists():
            candidate.unlink()

    started = time.time()
    stats: dict[str, object] = {}
    source = sqlite3.connect(f"{source_path.as_uri()}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    try:
        tables = {
            row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        missing = TABLES_V1 - tables
        if missing:
            raise ValueError(f"source is not a complete v1 trace database: missing {sorted(missing)}")
        user_version = source.execute("PRAGMA user_version").fetchone()[0]
        if user_version != 1:
            raise ValueError(f"source trace database version must be 1, got {user_version}")
        target = sqlite3.connect(str(temp_path), timeout=30)
        target.row_factory = sqlite3.Row
        try:
            target.execute("PRAGMA journal_mode=OFF")
            target.execute("PRAGMA synchronous=OFF")
            target.execute("PRAGMA foreign_keys=OFF")
            _build_schema(target)
            target.execute("BEGIN IMMEDIATE")

            # Copy immutable content and validate every block before trusting it.
            content_columns = (
                "content_id", "media_type", "codec", "raw_bytes", "stored_bytes", "payload", "created_at",
            )
            content_cursor = source.execute(
                "SELECT content_id, media_type, codec, raw_bytes, stored_bytes, payload, created_at "
                "FROM content_blocks"
            )
            content_batch = []
            content_count = 0
            while True:
                rows = content_cursor.fetchmany(1000)
                if not rows:
                    break
                for row in rows:
                    _validate_content_block(row[1], row[2], row[3], row[4], bytes(row[5]), row[0])
                    content_batch.append(tuple(row))
                target.executemany(
                    "INSERT INTO content_blocks(content_id,media_type,codec,raw_bytes,stored_bytes,payload,created_at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    content_batch,
                )
                content_count += len(content_batch)
                content_batch = []
            stats["content_blocks"] = content_count

            stats["executions"] = _copy_rows(
                source, target, "executions",
                ("execution_id", "attempt_number", "state", "started_at", "finished_at",
                 "last_event_seq", "configuration_id", "error_id"),
            )
            stats["invocations"] = _copy_rows(
                source, target, "invocations",
                ("invocation_id", "execution_id", "agent_id", "ordinal", "task_id",
                 "identity_id", "state", "started_at", "finished_at", "termination_reason"),
            )
            stats["calls"] = _copy_rows(
                source, target, "calls",
                ("call_id", "execution_id", "invocation_id", "ordinal", "kind", "purpose",
                 "round", "parent_call_id", "source_compaction_id", "created_at"),
            )
            stats["call_attempts"] = _copy_rows(
                source, target, "call_attempts",
                ("attempt_id", "execution_id", "call_id", "ordinal", "provider", "backend_name",
                 "model", "request_format", "parameters_id", "request_sha256", "state",
                 "started_at", "finished_at", "duration_ms", "assistant_id", "reasoning_id",
                 "usage_id", "error_id", "request_completeness", "response_completeness"),
            )

            item_count, node_count = _migrate_request_nodes(source, target)
            stats["request_items"] = item_count
            stats["request_nodes"] = node_count

            stats["tool_calls"] = _copy_rows(
                source, target, "tool_calls",
                ("tool_id", "execution_id", "attempt_id", "ordinal", "provider_call_id", "tool_name",
                 "arguments_id", "result_id", "state", "started_at", "finished_at", "duration_ms", "error_id"),
            )
            stats["events"] = _migrate_events(source, target)
            stats["event_contents"] = _copy_rows(
                source, target, "event_contents",
                ("execution_id", "event_seq", "slot", "ordinal", "content_id"),
            )
            stats["streams"] = _copy_rows(
                source, target, "streams",
                ("stream_id", "execution_id", "attempt_id", "tool_id", "channel", "state",
                 "committed_bytes", "revision", "opened_at", "closed_at", "body_id"),
            )
            stats["stream_chunks"] = _copy_rows(
                source, target, "stream_chunks",
                ("stream_id", "byte_start", "byte_end", "payload", "committed_at"),
            )
            target.commit()
            target.execute("PRAGMA journal_mode=DELETE")
            target.execute("PRAGMA foreign_keys=ON")
            checks = target.execute("PRAGMA foreign_key_check").fetchall()
            if checks:
                raise ValueError(f"converted trace has foreign key violations: {len(checks)}")
            quick = target.execute("PRAGMA quick_check").fetchone()
            if not quick or quick[0] != "ok":
                raise ValueError("converted trace failed quick_check")
            if target.execute("PRAGMA user_version").fetchone()[0] != 2:
                raise ValueError("converted trace has wrong user_version")
            _verify_nodes(target)
            if verify_requests:
                stats["verified_requests"] = _verify_request_hashes(target)
            target.commit()
        finally:
            target.close()
    except BaseException:
        for suffix in ("", "-wal", "-shm", "-journal"):
            candidate = temp_path.with_name(temp_path.name + suffix)
            try:
                candidate.unlink()
            except FileNotFoundError:
                pass
        raise
    finally:
        source.close()

    for suffix in ("-wal", "-shm", "-journal"):
        candidate = output_path.with_name(output_path.name + suffix)
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass
    os.replace(temp_path, output_path)
    stats["seconds"] = round(time.time() - started, 2)
    stats["output"] = str(output_path)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="v1 trace.sqlite3 to read")
    parser.add_argument("--output", type=Path, help="new v2 database path (default: SOURCE.v2.sqlite3)")
    parser.add_argument("--in-place", action="store_true", help="atomically replace SOURCE after verification")
    parser.add_argument("--no-verify-requests", action="store_true", help="skip full request hash reconstruction")
    args = parser.parse_args(argv)
    if args.in_place and args.output:
        parser.error("--in-place and --output are mutually exclusive")
    source = args.source.resolve()
    if args.in_place:
        output = source.with_name(source.name + f".v2-{os.getpid()}")
        stats = convert(source, output, verify_requests=not args.no_verify_requests)
        for suffix in ("-wal", "-shm", "-journal"):
            try:
                source.with_name(source.name + suffix).unlink()
            except FileNotFoundError:
                pass
        os.replace(output, source)
        stats["output"] = str(source)
    else:
        output = args.output or source.with_name(source.name + ".v2.sqlite3")
        stats = convert(source, output, verify_requests=not args.no_verify_requests)
    print(json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
