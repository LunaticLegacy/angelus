"""Translate observed execution facts into trace-v2 entities atomically.

TraceStore owns transactions and event commits; this adapter owns the mapping
from typed event fields to invocation/call/attempt/tool state. It never infers
missing identities from Agent names or round numbers. Large canonical bodies
belong to their entities; only event-specific bodies are returned for references.
"""
from __future__ import annotations
import copy
import hashlib
import sqlite3
import time
from typing import Literal, Protocol, TypedDict, cast
from llmfetcher.llm_types.json import JsonObject, JsonValue
from .trace_codec import JSON, TEXT, canonical, request_node_id

LINKS: tuple[str, ...] = ('invocation_id', 'trace_call_id', 'trace_attempt_id')

class TraceWriter(Protocol):
    """Storage operations used inside ingestion's caller-owned transaction.

    TraceStore satisfies this protocol structurally. Keeping the adapter's
    dependency limited to these operations avoids importing its caller back.
    """

    def put(
        self, db: sqlite3.Connection, value: object, media_type: str = JSON
    ) -> str:
        """Store immutable content and return its media-aware hash identity."""
        ...

    def get(self, db: sqlite3.Connection, identity: str | None) -> JsonValue:
        """Decode verified content; a missing identity denotes unknown data."""
        ...

    def seal_stream(
        self, db: sqlite3.Connection, stream_id: str,
        state: Literal['completed', 'interrupted'],
    ) -> str:
        """Seal committed bytes and return the immutable text body identity."""
        ...


class TraceLinks(TypedDict, total=False):
    """Canonical entity identities attached to one durable event row."""
    invocation_id: str
    call_id: str
    attempt_id: str
    tool_id: str
AttemptTerminalState = Literal['succeeded', 'failed', 'cancelled']

def _identity(data: JsonObject, field: str) -> str | None:
    """Read an optional nonempty identity without coercing unknown JSON values."""
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError(f'{field} must be a nonempty string')
    return value

def _object(value: JsonValue, field: str) -> JsonObject:
    """Validate a structured event object before using its keys as trace facts."""
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be a JSON object')
    return value

def _objects(value: JsonValue, field: str) -> list[JsonObject]:
    """Validate an ordered JSON-object array without dropping invalid elements."""
    if not isinstance(value, list) or any((not isinstance(item, dict) for item in value)):
        raise ValueError(f'{field} must contain JSON objects')
    return cast(list[JsonObject], value)

def _short_scalar(value: JsonValue) -> bool:
    """Return whether a JSON scalar fits the 256-byte metadata budget."""
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, (str, int, float)):
        try:
            return len(canonical(value)) <= 256
        except (TypeError, ValueError):
            return False
    return False

def _request_chain(db: sqlite3.Connection, store: TraceWriter, section: str, items: list[JsonObject]) -> tuple[str | None, int]:
    """Persist one prefix-sharing request chain and return its head and length."""
    parent: str | None = None
    depth = 0
    for item in items:
        content_id = store.put(db, item)
        depth += 1
        node_id = request_node_id(section, parent, content_id)
        existing = db.execute(
            'SELECT section,parent_id,content_id,depth FROM request_nodes WHERE node_id=?',
            (node_id,),
        ).fetchone()
        if existing is None:
            db.execute(
                'INSERT INTO request_nodes(node_id,section,parent_id,content_id,depth) VALUES(?,?,?,?,?)',
                (node_id, section, parent, content_id, depth),
            )
        elif (existing['section'], existing['parent_id'], existing['content_id'], existing['depth']) != (section, parent, content_id, depth):
            raise ValueError('trace request node conflict')
        parent = node_id
    return parent, depth

def ingest(store: TraceWriter, db: sqlite3.Connection, execution: str, etype: str, data: JsonObject | None, agent: str, usage: dict[str, int] | None, duration: float | None) -> tuple[TraceLinks, JsonObject, JsonObject]:
    """Apply an observed fact and split its event index from large content.

    Args:
        store: Session-owned content/stream persistence boundary.
        db: Caller-owned write transaction with foreign keys and Row factory.
        execution: Execution identity already registered by the lifecycle owner.
        etype: Observed Agent, tool, compaction or execution event discriminator.
        data: JSON fact payload; absent data means an empty object.
        agent: Emitting Agent identity, not an inferred coordinator/parent.
        usage: Normalized transport usage when absent from the fact payload.
        duration: Optional measured duration in milliseconds.

    Returns:
        Entity links, bounded index candidates, and large event-only fields.
        TraceStore commits these together with the entity mutations. Candidate
        metadata still passes TraceStore's total 8 KiB validation before commit.

    Raises:
        ValueError: An identity is rebound, a required parent is missing, a
            snapshot is invalid, or completed stream bytes disagree with output.
        sqlite3.Error: A foreign-key, state constraint or database write fails.

    This function never commits, publishes events or reads mutable context SQL.
    The caller rolls back all mutations on error. Request arrays retain order;
    entity-owned bodies are not copied into the event body. Wire image payloads
    are replaced by explicit unavailable markers and mark capture partial.
    Execution terminal events seal committed prefixes and settle active rows;
    the execution owner must flush live buffers before invoking that transition.
    """
    data = dict(data or {})
    now = time.time()
    inv = _identity(data, 'invocation_id')
    call = _identity(data, 'trace_call_id')
    attempt = _identity(data, 'trace_attempt_id')
    links: TraceLinks = {}
    bodies: JsonObject = {}
    small: JsonObject = {}
    if inv:
        found = db.execute('SELECT * FROM invocations WHERE invocation_id=?', (inv,)).fetchone()
        if found is None:
            ordinal = db.execute('SELECT COALESCE(MAX(ordinal),0)+1 FROM invocations WHERE execution_id=?', (execution,)).fetchone()[0]
            db.execute('INSERT INTO invocations(invocation_id,execution_id,agent_id,ordinal,task_id,state,started_at) VALUES(?,?,?,?,?,?,?)', (inv, execution, agent, ordinal, data.get('task_id'), 'running', now))
        elif found['execution_id'] != execution or found['agent_id'] != agent:
            raise ValueError('invocation ownership mismatch')
        links['invocation_id'] = inv
    if call:
        if not inv:
            raise ValueError('call requires invocation')
        found = db.execute('SELECT * FROM calls WHERE call_id=?', (call,)).fetchone()
        if found is None:
            ordinal = db.execute('SELECT COALESCE(MAX(ordinal),0)+1 FROM calls WHERE invocation_id=?', (inv,)).fetchone()[0]
            kind = 'internal' if data.get('trace_kind') == 'internal' else 'primary'
            db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,?)', (call, execution, inv, ordinal, kind, data.get('purpose') or ('compaction' if kind == 'internal' else 'response'), data.get('round') if kind == 'primary' else None, data.get('parent_trace_call_id'), data.get('compaction_id'), now))
        elif found['execution_id'] != execution or found['invocation_id'] != inv:
            raise ValueError('call ownership mismatch')
        links['call_id'] = call
    if attempt:
        if not call:
            raise ValueError('attempt requires call')
        found = db.execute('SELECT * FROM call_attempts WHERE attempt_id=?', (attempt,)).fetchone()
        if found is None:
            ordinal = db.execute('SELECT COALESCE(MAX(ordinal),0)+1 FROM call_attempts WHERE call_id=?', (call,)).fetchone()[0]
            backend = _object(data.get('trace_backend') or data.get('backend') or {}, 'backend')
            raw_snapshot = data.get('request_snapshot')
            snapshot: JsonObject | None = _object(raw_snapshot, 'request_snapshot') if raw_snapshot is not None else None
            parameters = None
            digest = None
            completeness = 'unavailable'
            messages_head: str | None = None
            tools_head: str | None = None
            messages_count = 0
            tools_count = 0
            if snapshot is not None:
                if not isinstance(snapshot, dict) or not isinstance(snapshot.get('messages'), list) or (not isinstance(snapshot.get('tools'), list)):
                    raise ValueError('invalid trace request snapshot')
                snapshot = copy.deepcopy(snapshot)
                request_messages = _objects(snapshot['messages'], 'request messages')
                request_tools = _objects(snapshot['tools'], 'request tools')
                completeness = 'complete'
                for message in request_messages:
                    content = message.get('content') if isinstance(message, dict) else None
                    if isinstance(content, list):
                        for index, part in enumerate(content):
                            if isinstance(part, dict) and part.get('type') in ('image_url', 'input_image'):
                                if not part.get('attachment_id'):
                                    content[index] = {'type': 'unavailable_image', 'reason': 'wire image omitted from trace'}
                                    completeness = 'partial'
                digest = hashlib.sha256(canonical(snapshot)).hexdigest()
                parameters = store.put(db, {k: v for k, v in snapshot.items() if k not in ('messages', 'tools')})
                messages_head, messages_count = _request_chain(db, store, 'messages', request_messages)
                tools_head, tools_count = _request_chain(db, store, 'tools', request_tools)
            db.execute(
                'INSERT INTO call_attempts(attempt_id,execution_id,call_id,ordinal,provider,backend_name,'
                'model,request_format,parameters_id,request_sha256,state,started_at,request_completeness,'
                'messages_head_id,tools_head_id,messages_count,tools_count) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (attempt, execution, call, ordinal,
                 _identity(backend, 'provider') or 'unknown',
                 _identity(backend, 'name') or 'unknown',
                 (snapshot or {}).get('model') or backend.get('model', 'unknown'),
                 'llmfetcher.dispatch.v1', parameters, digest, 'inflight', now, completeness,
                 messages_head, tools_head, messages_count, tools_count),
            )
        elif found['execution_id'] != execution or found['call_id'] != call:
            raise ValueError('attempt ownership mismatch')
        links['attempt_id'] = attempt
    if etype == 'agent:retry' and attempt:
        finish_attempt(store, db, attempt, 'failed', {'error': 'retry requested'})
    if etype in ('agent:model_response', 'agent:internal_response') and attempt:
        finish_attempt(store, db, attempt, 'succeeded', data)
    if etype in ('agent:model_failed', 'agent:internal_failed') and attempt:
        finish_attempt(store, db, attempt, 'cancelled' if data.get('cancelled') else 'failed', data)
    if etype in ('agent:usage', 'agent:internal_usage') and attempt:
        db.execute('UPDATE call_attempts SET usage_id=? WHERE attempt_id=?', (store.put(db, data.get('usage') or usage or {}), attempt))
    tool_inputs: list[JsonObject] = []
    if etype in ('agent:tool_call_started', 'agent:tool_call_ready', 'agent:tool_started'):
        tool_inputs = [data]
    elif etype in ('agent:tools_requested', 'agent:tools_completed', 'agent:model_response'):
        tool_inputs = _objects(data.get('tool_calls') or [], 'tool_calls')
    if tool_inputs and attempt:
        for index, item in enumerate(tool_inputs):
            tool_id = _identity(item, 'trace_tool_id')
            if not tool_id:
                raise ValueError('tool fact requires trace_tool_id')
            found = db.execute('SELECT * FROM tool_calls WHERE tool_id=?', (tool_id,)).fetchone()
            if found and found['attempt_id'] != attempt:
                raise ValueError('tool ownership mismatch')
            if found is None:
                ordinal = db.execute('SELECT COALESCE(MAX(ordinal),-1)+1 FROM tool_calls WHERE attempt_id=?', (attempt,)).fetchone()[0]
                db.execute('INSERT INTO tool_calls(tool_id,execution_id,attempt_id,ordinal,state) VALUES(?,?,?,?,?)', (tool_id, execution, attempt, ordinal, 'generating'))
                found = db.execute('SELECT * FROM tool_calls WHERE tool_id=?', (tool_id,)).fetchone()
            if found['state'] in ('succeeded', 'failed', 'cancelled', 'interrupted'):
                continue
            args = item.get('args', item.get('arguments'))
            args_id = store.put(db, args) if args is not None else found['arguments_id']
            state = {'agent:tool_call_started': 'generating', 'agent:tool_call_ready': 'ready', 'agent:tools_requested': 'ready', 'agent:model_response': 'ready', 'agent:tool_started': 'running'}.get(etype, 'succeeded' if item.get('ok', True) else 'failed')
            result_id = store.put(db, item['result'], TEXT if isinstance(item['result'], str) else JSON) if 'result' in item else found['result_id']
            db.execute('UPDATE tool_calls SET provider_call_id=?,tool_name=?,arguments_id=?,result_id=?,state=?,started_at=?,finished_at=?,duration_ms=? WHERE tool_id=?', (item.get('call_id') or found['provider_call_id'], item.get('name') or found['tool_name'], args_id, result_id, state, found['started_at'] or (now if state == 'running' else None), now if state in ('succeeded', 'failed') else None, item.get('duration_ms'), tool_id))
            if len(tool_inputs) == 1:
                links['tool_id'] = tool_id
    if etype == 'agent:round_terminated' and attempt:
        # Retain partial response and per-tool confirmation state in the event
        # body; never discard them through entity_fields below.
        status_map = {
            'completed': 'succeeded',
            'failed': 'failed',
            'unconfirmed': 'interrupted',
            'running': 'interrupted',
            'started': 'interrupted',
            'not_started': 'cancelled',
        }
        for item in _objects(data.get('tool_calls') or [], 'tool_calls'):
            tool_id = _identity(item, 'trace_tool_id')
            if not tool_id:
                continue
            found = db.execute('SELECT * FROM tool_calls WHERE tool_id=?', (tool_id,)).fetchone()
            if found is None:
                continue
            if found['state'] in ('succeeded', 'failed', 'cancelled', 'interrupted'):
                continue
            state = status_map.get(str(item.get('status') or ''), 'interrupted')
            result_id = found['result_id']
            if 'result' in item:
                result_id = store.put(db, item['result'], TEXT if isinstance(item['result'], str) else JSON)
            db.execute(
                'UPDATE tool_calls SET result_id=?,state=?,finished_at=?,duration_ms=COALESCE(?,duration_ms) WHERE tool_id=?',
                (result_id, state, now, item.get('duration_ms'), tool_id),
            )
        if data.get('assistant_content') or data.get('reasoning_content'):
            pass
    if etype in ('agent:complete', 'agent:stopped', 'agent:failed') and inv:
        state = {'agent:complete': 'completed', 'agent:stopped': 'stopped', 'agent:failed': 'failed'}[etype]
        db.execute('UPDATE invocations SET state=?,finished_at=? WHERE invocation_id=? AND finished_at IS NULL', (state, now, inv))
    if etype == 'execution_state_changed':
        state = data.get('state')
        state = 'running' if state == 'running' else 'stopping' if state in ('stopping', 'force_stopping') else 'preparing'
        db.execute('UPDATE executions SET state=? WHERE execution_id=?', (state, execution))
    if etype in ('execution_completed', 'execution_stopped', 'execution_failed', 'execution_interrupted'):
        state = etype.removeprefix('execution_')
        for stream in db.execute("SELECT stream_id FROM streams WHERE execution_id=? AND state='open'", (execution,)).fetchall():
            store.seal_stream(db, stream[0], 'interrupted')
        db.execute("UPDATE call_attempts SET state=?,finished_at=?,response_completeness=CASE WHEN EXISTS(SELECT 1 FROM streams WHERE streams.attempt_id=call_attempts.attempt_id) THEN 'partial' ELSE 'unavailable' END WHERE execution_id=? AND finished_at IS NULL", ('cancelled' if state == 'stopped' else 'interrupted', now, execution))
        db.execute('UPDATE tool_calls SET state=?,finished_at=? WHERE execution_id=? AND finished_at IS NULL', ('cancelled' if state == 'stopped' else 'interrupted', now, execution))
        db.execute('UPDATE invocations SET state=?,finished_at=? WHERE execution_id=? AND finished_at IS NULL', ('stopped' if state == 'stopped' else 'interrupted', now, execution))
        db.execute('UPDATE executions SET state=?,finished_at=?,error_id=? WHERE execution_id=?', (state, now, store.put(db, data['error']) if data.get('error') else None, execution))
    entity_fields = {'request_snapshot', 'tool_calls', 'assistant_content', 'reasoning_content', 'usage', 'round_usage', 'trace_backend'}
    keep_for_event = etype == 'agent:round_terminated'
    for key, value in data.items():
        if call and etype == 'agent:llm_request' and (key in ('system_prompt', 'tools', 'user_message', 'msg', 'message')):
            continue
        if key in LINKS or key in ('trace_tool_id', 'trace_kind', 'purpose', 'parent_trace_call_id'):
            continue
        if key in entity_fields and attempt and not keep_for_event:
            continue
        if key in ('request', 'request_content') and etype == 'agent:remote_request':
            continue
        if key in ('args', 'arguments', 'result') and links.get('tool_id'):
            continue
        if _short_scalar(value):
            small[key] = value
        elif key == 'details' and isinstance(value, dict) and len(canonical(value)) <= 1024:
            # Runtime notices resolve localized titles from small detail fields;
            # keep them in the event index so historical Trace pages have them.
            small[key] = value
        else:
            bodies[key] = value
    if etype == 'agent:remote_request' and isinstance(data.get('request'), dict):
        request = _object(data['request'], 'request index')
        summary = {key: request[key] for key in ('request_id', 'round', 'model', 'stream', 'message_count', 'input_characters', 'estimated_input_tokens', 'input_sha256', 'tool_count', 'temperature', 'max_tokens') if key in request}
        if len(canonical(summary)) <= 1024:
            small['request'] = summary
        else:
            bodies['request'] = summary
    if usage and (not attempt):
        summary = {key: value for key, value in usage.items()}
        if len(canonical(summary)) <= 1024:
            small['usage'] = summary
        else:
            bodies['usage'] = summary
    if duration is not None:
        small['duration_ms'] = duration
    return (links, small, bodies)

def finish_attempt(store: TraceWriter, db: sqlite3.Connection, attempt: str, state: AttemptTerminalState, data: JsonObject) -> None:
    """Settle one dispatch and its streams inside the current write transaction.

    Args:
        store: Session-owned immutable content and stream storage.
        db: Write transaction shared with the event being ingested.
        attempt: Registered dispatch identity, separate from a logical call.
        state: Observed success, failure or cancellation outcome.
        data: Final text, reasoning, normalized usage, error and optional timing.

    A previously terminal attempt is unchanged. Open streams become completed
    on success or interrupted on failure; successful text/reasoning must match
    their committed bytes exactly. Tool argument JSON is separate from raw
    argument-stream text and is not compared as equivalent bytes.

    Raises:
        ValueError: The attempt is unknown or a completed body fails validation.
        sqlite3.Error: Persisting an output, stream seal or state transition fails.

    The caller must flush pending bytes first and commit or roll back the whole
    transaction. No partial stream seal is visible if output validation fails.
    """
    row = db.execute('SELECT * FROM call_attempts WHERE attempt_id=?', (attempt,)).fetchone()
    if row is None:
        raise ValueError('unknown trace attempt')
    if row['finished_at'] is not None:
        return
    now = time.time()
    for stream in db.execute("SELECT * FROM streams WHERE attempt_id=? AND state='open'", (attempt,)).fetchall():
        body = store.seal_stream(db, stream['stream_id'], 'completed' if state == 'succeeded' else 'interrupted')
        if state == 'succeeded' and stream['channel'] in ('content', 'reasoning'):
            field = 'assistant_content' if stream['channel'] == 'content' else 'reasoning_content'
            if store.get(db, body) != data.get(field):
                raise ValueError('stream prefix does not match completed response')
    assistant = store.put(db, data['assistant_content'], TEXT) if isinstance(data.get('assistant_content'), str) else None
    reasoning = store.put(db, data['reasoning_content'], TEXT) if isinstance(data.get('reasoning_content'), str) else None
    db.execute('UPDATE call_attempts SET state=?,finished_at=?,duration_ms=?,assistant_id=?,reasoning_id=?,usage_id=?,error_id=?,response_completeness=? WHERE attempt_id=?', (state, now, data.get('duration_ms', max(0, (now - row['started_at']) * 1000)), assistant, reasoning, store.put(db, data['usage']) if data.get('usage') is not None else row['usage_id'], store.put(db, data['error']) if data.get('error') else None, 'complete' if state == 'succeeded' else 'partial', attempt))
