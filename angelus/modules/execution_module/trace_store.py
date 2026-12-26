"""Session-owned SQLite trace facts, immutable content and ordered stream bytes.

Only this module and trace_ingest may access the trace database. Readers use
short snapshot transactions; writers serialize through SQLite BEGIN IMMEDIATE.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import zlib
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Any, Iterator

from llmfetcher.llm_types.json import JsonValue

from .trace_codec import JSON, TEXT, MAX_CONTENT, canonical, request_node_id

TERMINAL = ('completed', 'stopped', 'failed', 'interrupted')
SCHEMA_VERSION = 2


class TraceStore:
    """One Session's trace; opening a reader never creates or migrates data."""
    def __init__(self, root: Path, session_id: str | None = None, *, create: bool = False) -> None:
        self.root = Path(root).resolve()
        self.path = self.root / 'trace.sqlite3'
        entry = self.root / 'trace.json'
        if entry.is_symlink() or self.path.is_symlink():
            raise ValueError('trace files must not be symbolic links')
        if not entry.exists():
            if not create:
                if self.path.exists():
                    raise ValueError('trace database has no format entry')
                if any((self.root / 'executions').glob('*/execution.events.ndjson')):
                    raise ValueError('unsupported legacy trace schema')
                self.available = False
                return
            self.root.mkdir(parents=True, exist_ok=True)
            # SQLite creates all tables atomically. Concurrent initialization is
            # serialized by BEGIN IMMEDIATE and a schema recheck under that lock.
            with closing(sqlite3.connect(self.path, timeout=10)) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('PRAGMA synchronous=FULL')
                db.execute('BEGIN IMMEDIATE')
                if db.execute('PRAGMA user_version').fetchone()[0] == 0:
                    sql = Path(__file__).with_name('trace_schema.sql').read_text()
                    statement=''
                    for line in sql.splitlines():
                        if line.lstrip().startswith('--'):continue
                        statement += line + '\n'
                        if sqlite3.complete_statement(statement):
                            if statement.strip() not in ('BEGIN IMMEDIATE;','COMMIT;'):
                                db.execute(statement)
                            statement=''
                if db.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION:
                    raise ValueError('unsupported trace database version')
                db.commit()
            from .checkpoint_store import _write_json_atomically
            _write_json_atomically(entry, {'format': 'angelus.trace', 'format_version': 1,
                'storage': 'sqlite', 'database': 'trace.sqlite3', 'session_id': session_id or self.root.name})
        metadata = json.loads(entry.read_text(encoding='utf-8'))
        if (metadata.get('format'), metadata.get('format_version'), metadata.get('storage'), metadata.get('database')) != ('angelus.trace', 1, 'sqlite', 'trace.sqlite3'):
            raise ValueError('unsupported trace schema')
        if session_id is not None and metadata.get('session_id') != session_id:
            raise ValueError('trace belongs to another Session')
        self.session_id = metadata['session_id']
        self.available = True
        with self.connection() as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION:
                raise ValueError('unsupported trace database version')

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        """Open a short read snapshot or serialized write transaction; always close it."""
        mode = 'rw' if write else 'ro'
        db = sqlite3.connect(f'{self.path.as_uri()}?mode={mode}', uri=True, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def put(self, db: sqlite3.Connection, value: object, media_type: str = JSON) -> str:
        """Deduplicate canonical content without mutating existing blocks; return its hash."""
        if media_type == TEXT and not isinstance(value, str):
            raise ValueError('text content requires a string')
        raw = value.encode('utf-8') if isinstance(value, str) and media_type == TEXT else canonical(value)
        if len(raw) > MAX_CONTENT:
            raise ValueError('trace content exceeds 128 MiB limit')
        identity = hashlib.sha256(media_type.encode() + b'\0' + raw).hexdigest()
        existing = db.execute('SELECT * FROM content_blocks WHERE content_id=?', (identity,)).fetchone()
        if existing:
            if existing['media_type'] != media_type or self._raw(existing) != raw:
                raise ValueError('trace content hash collision')
            return identity
        compressed = zlib.compress(raw)
        codec, payload = ('zlib', compressed) if len(compressed) < len(raw) else ('identity', raw)
        db.execute('INSERT INTO content_blocks VALUES(?,?,?,?,?,?,?)',
            (identity, media_type, codec, len(raw), len(payload), payload, time.time()))
        return identity

    @staticmethod
    def _raw(row: sqlite3.Row) -> bytes:
        """Decode bounded content and verify codec length and media-aware SHA-256."""
        if row['raw_bytes'] > MAX_CONTENT or row['stored_bytes'] != len(row['payload']):
            raise ValueError('invalid trace content length')
        if row['codec'] == 'zlib':
            decoder = zlib.decompressobj()
            raw = decoder.decompress(row['payload'], row['raw_bytes'] + 1)
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError('invalid compressed trace content')
        else:
            raw = bytes(row['payload'])
        digest = hashlib.sha256(row['media_type'].encode() + b'\0' + raw).hexdigest()
        if len(raw) != row['raw_bytes'] or digest != row['content_id']:
            raise ValueError('trace content integrity failure')
        return raw

    def get(self, db: sqlite3.Connection, identity: str | None) -> JsonValue:
        """Read verified JSON/text, preserving None as unknown rather than empty text."""
        if identity is None:
            return None
        row = db.execute('SELECT * FROM content_blocks WHERE content_id=?', (identity,)).fetchone()
        if row is None:
            raise ValueError('missing trace content')
        text = self._raw(row).decode('utf-8')
        return json.loads(text) if row['media_type'] == JSON else text

    def register_execution(self, execution_id: str, attempt_number: int = 1) -> None:
        """Register a new preparing execution without resetting an existing lifecycle."""
        with self.connection(write=True) as db:
            db.execute('INSERT OR IGNORE INTO executions(execution_id,attempt_number,state,started_at) VALUES(?,?,?,?)',
                       (execution_id, attempt_number, 'preparing', time.time()))

    def has_execution(self, execution_id: str) -> bool:
        """Check registration without creating a store or synthesizing missing history."""
        if not self.available:return False
        with self.connection() as db:
            return db.execute('SELECT 1 FROM executions WHERE execution_id=?',(execution_id,)).fetchone() is not None

    def execution_status(self, execution_id: str) -> dict[str, Any] | None:
        """Read one execution's lifecycle state, timing and terminal reason.

        Returns ``None`` when this store is unavailable or has no row for the
        identity. Corrupt databases, version/owner failures and missing
        content blocks still raise so callers can isolate the affected
        Session instead of interpreting an error as a missing execution.
        """
        if not self.available:
            return None
        with self.connection() as db:
            row = db.execute(
                'SELECT execution_id,state,started_at,finished_at,error_id '
                'FROM executions WHERE execution_id=?',
                (execution_id,),
            ).fetchone()
            if row is None:
                return None
            reason: str | None = None
            if row['finished_at'] is not None:
                terminal = db.execute(
                    'SELECT metadata_json FROM events WHERE execution_id=? '
                    'AND type IN (?,?,?,?) ORDER BY seq DESC LIMIT 1',
                    (execution_id, 'execution_completed', 'execution_stopped',
                     'execution_failed', 'execution_interrupted'),
                ).fetchone()
                if terminal is not None:
                    metadata = json.loads(terminal['metadata_json'])
                    value = metadata.get('reason') if isinstance(metadata, dict) else None
                    if isinstance(value, str) and value:
                        reason = value
            return {
                'execution_id': row['execution_id'],
                'state': row['state'],
                'started_at': row['started_at'],
                'finished_at': row['finished_at'],
                'error': self.get(db, row['error_id']),
                'reason': reason,
            }

    def last_seq(self, execution_id: str) -> int:
        """Return the committed per-execution sequence; an absent execution has zero facts."""
        if not self.available:
            return 0
        with self.connection() as db:
            row = db.execute('SELECT last_event_seq FROM executions WHERE execution_id=?', (execution_id,)).fetchone()
            return row[0] if row else 0

    def append(self, execution_id: str, event_type: str, data: dict[str, Any], *, agent: str = '', message: str = '', usage: dict[str, int] | None = None, duration_ms: float | None = None, event_id: str | None = None) -> dict[str, Any]:
        """Commit mapped entities, content references and one idempotent event atomically."""
        from .trace_ingest import ingest
        import uuid
        event_id = event_id or uuid.uuid4().hex
        # Canonical payload digest guards idempotent retries, never implicit str.
        fingerprint = hashlib.sha256(canonical([event_type, data, agent, message, usage, duration_ms])).digest()
        with self.connection(write=True) as db:
            prior = db.execute('SELECT * FROM events WHERE event_id=?', (event_id,)).fetchone()
            if prior:
                if prior['execution_id'] != execution_id or bytes(prior['fingerprint']) != fingerprint:
                    raise ValueError('trace event identity conflict')
                return self._event(db, prior, hydrate=True)
            row = db.execute('SELECT * FROM executions WHERE execution_id=?', (execution_id,)).fetchone()
            if row is None:
                raise ValueError('unknown trace execution')
            if row['state'] in TERMINAL:
                raise ValueError('cannot append to terminal trace execution')
            seq = row['last_event_seq'] + 1
            links, small, bodies = ingest(self, db, execution_id, event_type, data, agent, usage, duration_ms)
            encoded = canonical(small)
            if len(encoded) > 8192:
                bodies['_metadata'] = small
                small = {}
            if len(message.encode('utf-8')) > 512:
                bodies['_message'] = message
                message = ''
            db.execute(
                'INSERT INTO events(execution_id,seq,event_id,fingerprint,type,timestamp,agent_id,'
                'invocation_id,call_id,attempt_id,tool_id,message,metadata_json) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (execution_id,seq,event_id,fingerprint,event_type,time.time(),agent or None,
                 links.get('invocation_id'),links.get('call_id'),links.get('attempt_id'),links.get('tool_id'),
                 message,canonical(small).decode()))
            for slot, value in bodies.items():
                content_id = self.put(db, value, TEXT if isinstance(value,str) else JSON)
                db.execute('INSERT INTO event_contents VALUES(?,?,?,?,?)', (execution_id,seq,slot,0,content_id))
            db.execute('UPDATE executions SET last_event_seq=? WHERE execution_id=?', (seq, execution_id))
            row = db.execute('SELECT * FROM events WHERE execution_id=? AND seq=?', (execution_id,seq)).fetchone()
            return self._event(db,row,hydrate=False)

    def _event(self, db: sqlite3.Connection, row: sqlite3.Row, *, hydrate: bool = False) -> dict[str, Any]:
        """Rebuild an event envelope; hydrate large fields only when explicitly requested."""
        data = json.loads(row['metadata_json'])
        data.update({key:row[key] for key in ('invocation_id','call_id','attempt_id','tool_id') if row[key] is not None})
        message = row['message']
        if hydrate:
            for ref in db.execute('SELECT slot,content_id FROM event_contents WHERE execution_id=? AND event_seq=? ORDER BY slot,ordinal', (row['execution_id'],row['seq'])):
                value = self.get(db, ref['content_id'])
                if ref['slot'] == '_metadata':
                    data.update(value)
                elif ref['slot'] == '_message':
                    message = value
                else:
                    data[ref['slot']] = value
        if hydrate and row['attempt_id']:
            attempt=db.execute('SELECT * FROM call_attempts WHERE attempt_id=?',(row['attempt_id'],)).fetchone()
            if row['type']=='agent:round':
                data['assistant_content']=self.get(db,attempt['assistant_id'])
                data['reasoning_content']=self.get(db,attempt['reasoning_id'])
                data['round_usage']=self.get(db,attempt['usage_id'])
            if row['type'] in ('agent:round','agent:tools_requested','agent:tools_completed'):
                data['tool_calls']=[{'trace_tool_id':t['tool_id'],'call_id':t['provider_call_id'],
                    'name':t['tool_name'],'args':self.get(db,t['arguments_id']),
                    'result':self.get(db,t['result_id']),'ok':t['state']=='succeeded',
                    'duration_ms':t['duration_ms']} for t in db.execute('SELECT * FROM tool_calls WHERE attempt_id=? ORDER BY ordinal',(row['attempt_id'],))]
        usage = data.get('usage') or data.get('round_usage') or {}
        if row['attempt_id'] and row['type'] in ('agent:usage','agent:internal_usage'):
            source = db.execute('SELECT usage_id FROM call_attempts WHERE attempt_id=?',(row['attempt_id'],)).fetchone()
            usage = self.get(db,source[0]) or {}
            data['usage'] = usage
        return {'event_id':row['event_id'],'execution_id':row['execution_id'],'type':row['type'],
                'timestamp':row['timestamp'],'agent':row['agent_id'] or '', 'message':message,
                'usage':usage,'duration_ms':data.get('duration_ms'), 'data':data,'seq':row['seq'],'offset':row['seq'],
                **{key:row[key] for key in ('invocation_id','call_id','attempt_id','tool_id') if row[key] is not None}}

    def terminated_rounds(self, *, agent: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        """List persisted ``agent:round_terminated`` facts, newest first.

        This reads only the verified trace store and never synthesizes a
        termination from an unrelated failure. Returned events are hydrated so
        partial content and tool confirmation rows are available to the
        history projection.

        Args:
            agent: Optional Agent identity filter.
            limit: Maximum number of facts to return.

        Returns:
            Hydrated termination events ordered by event sequence descending.
        """
        if not self.available:
            return []
        query = "SELECT * FROM events WHERE type='agent:round_terminated'"
        args: list[Any] = []
        if agent:
            query += " AND agent_id=?"
            args.append(agent)
        query += " ORDER BY timestamp DESC, seq DESC LIMIT ?"
        args.append(max(1, min(int(limit), 1000)))
        with self.connection() as db:
            return [self._event(db, row, hydrate=True) for row in db.execute(query, args)]

    def events(self, execution_id: str, *, after: int = 0, before: int | None = None, limit: int = 500, reverse: bool = False, hydrate: bool = False, types: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        """Seek bounded indexed seq ranges in one snapshot; before is exclusive."""
        if not self.available:
            return []
        query = 'SELECT * FROM events WHERE execution_id=? AND seq>?'
        args = [execution_id, max(0,after)]
        if before is not None:
            query += ' AND seq<?'; args.append(before)
        if types:
            query += ' AND type IN ('+','.join('?' for _ in types)+')'; args.extend(types)
        query += ' ORDER BY seq '+('DESC' if reverse else 'ASC')+' LIMIT ?'
        args.append(max(1,min(int(limit),1000)))
        with self.connection() as db:
            return [self._event(db,row,hydrate=hydrate) for row in db.execute(query,args)]

    def request(self, attempt_id: str) -> dict[str, Any]:
        """Reconstruct an ordered provider-neutral dispatch and its capture completeness."""
        with self.connection() as db:
            return self._request(db, attempt_id)

    def _request_section(self, db: sqlite3.Connection, head_id: str | None, count: int, section: str) -> list[Any]:
        """Walk one request-node chain from its head and verify every link."""
        if head_id is None:
            if count != 0:
                raise ValueError('trace request chain integrity failure')
            return []
        if count <= 0:
            raise ValueError('trace request chain integrity failure')
        rows = db.execute(
            'WITH RECURSIVE chain(node_id,parent_id,section,content_id,depth) AS ('
            ' SELECT node_id,parent_id,section,content_id,depth FROM request_nodes WHERE node_id=?'
            ' UNION ALL'
            ' SELECT n.node_id,n.parent_id,n.section,n.content_id,n.depth FROM request_nodes n'
            ' JOIN chain c ON n.node_id=c.parent_id WHERE n.depth=c.depth-1'
            ') SELECT node_id,parent_id,section,content_id,depth FROM chain ORDER BY depth ASC',
            (head_id,),
        ).fetchall()
        if len(rows) != count or [row['depth'] for row in rows] != list(range(1, count + 1)):
            raise ValueError('trace request chain integrity failure')
        parent: str | None = None
        values: list[Any] = []
        for row in rows:
            if row['section'] != section or row['parent_id'] != parent:
                raise ValueError('trace request chain integrity failure')
            if request_node_id(section, row['parent_id'], row['content_id']) != row['node_id']:
                raise ValueError('trace request chain integrity failure')
            values.append(self.get(db, row['content_id']))
            parent = row['node_id']
        if parent != head_id:
            raise ValueError('trace request chain integrity failure')
        return values

    def _request(self, db: sqlite3.Connection, attempt_id: str) -> dict[str, Any]:
        """Reconstruct request sections from prefix chains and verify the request hash."""
        row = db.execute('SELECT * FROM call_attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
        if row is None:
            raise KeyError('unknown trace attempt')
        body = self.get(db,row['parameters_id'])
        if body is not None:
            if not isinstance(body, dict):
                raise ValueError('trace request parameters must be a JSON object')
            for section in ('messages','tools'):
                body[section] = self._request_section(
                    db, row[f'{section}_head_id'], row[f'{section}_count'], section
                )
            if hashlib.sha256(canonical(body)).hexdigest() != row['request_sha256']:
                raise ValueError('trace request integrity failure')
        return {'attempt_id':attempt_id,'format':row['request_format'], 'completeness':row['request_completeness'],'request':body}

    def call_rows(self, execution_id: str, *, agent: str | None = None, before: tuple[int, int] | None = None, limit: int = 200) -> list[dict[str, Any]]:
        """Read lightweight call pages in stable invocation/call registration order."""
        if not self.available:
            return []
        sql = 'SELECT c.*,i.agent_id,i.ordinal AS invocation_ordinal FROM calls c JOIN invocations i USING(invocation_id) WHERE c.execution_id=?'
        args: list[Any]=[execution_id]
        if agent:
            sql+=' AND i.agent_id=?';args.append(agent)
        if before:
            # created_at is display only. Stable tuple of registration ordinals.
            sql+=' AND (i.ordinal,c.ordinal)<(?,?)';args.extend(before)
        sql+=' ORDER BY i.ordinal DESC,c.ordinal DESC LIMIT ?';args.append(max(1,min(limit,500)))
        with self.connection() as db:
            values=[]
            for row in db.execute(sql,args):
                value=dict(row)
                value['attempts']=[dict(a) for a in db.execute('SELECT * FROM call_attempts WHERE call_id=? ORDER BY ordinal',(row['call_id'],))]
                for attempt in value['attempts']:
                    attempt['usage']=self.get(db,attempt['usage_id'])
                    attempt['parameters']=self.get(db,attempt['parameters_id']) or {}
                    attempt['tool_names']=[t[0] for t in db.execute('SELECT tool_name FROM tool_calls WHERE attempt_id=? ORDER BY ordinal',(attempt['attempt_id'],)) if t[0]]
                    attempt['counts']={section:attempt[f'{section}_count'] for section in ('messages','tools') if attempt[f'{section}_count']}
                    index=db.execute("SELECT metadata_json FROM events WHERE execution_id=? AND attempt_id=? AND type='agent:remote_request' ORDER BY seq LIMIT 1",(execution_id,attempt['attempt_id'])).fetchone()
                    attempt['request_index']=json.loads(index[0]).get('request',{}) if index else {}
                values.append(value)
            return values

    def call_detail(self, call_id: str) -> dict[str, Any]:
        """Load attempts, tools and historical content for one selected logical call."""
        with self.connection() as db:
            row=db.execute('SELECT * FROM calls WHERE call_id=?',(call_id,)).fetchone()
            if row is None:raise KeyError('unknown trace call')
            result=dict(row);result['attempts']=[]
            for attempt in db.execute('SELECT * FROM call_attempts WHERE call_id=? ORDER BY ordinal',(call_id,)):
                value=dict(attempt)
                for field in ('assistant','reasoning','usage','error'):
                    value[field]=self.get(db,attempt[field+'_id'])
                value['request']=self._request(db,attempt['attempt_id'])
                value['streams']=[dict(s) for s in db.execute('SELECT * FROM streams WHERE attempt_id=? ORDER BY opened_at',(attempt['attempt_id'],))]
                value['tools']=[]
                for tool in db.execute('SELECT * FROM tool_calls WHERE attempt_id=? ORDER BY ordinal',(attempt['attempt_id'],)):
                    item=dict(tool)
                    for field in ('arguments','result','error'):item[field]=self.get(db,tool[field+'_id'])
                    value['tools'].append(item)
                result['attempts'].append(value)
            return result

    def open_stream(
        self,
        execution_id: str,
        attempt_id: str,
        channel: str,
        tool_id: str | None = None,
    ) -> str:
        """Commit a stream header before publishing its first live delta.

        The attempt must belong to this execution and remain nonterminal.
        Tool argument streams additionally require the provisional tool identity.
        This method owns the SQL boundary; buffering only retains returned IDs.
        """
        import uuid
        with self.connection(write=True) as db:
            row = db.execute(
                'SELECT finished_at FROM call_attempts WHERE attempt_id=? AND execution_id=?',
                (attempt_id, execution_id),
            ).fetchone()
            if row is None or row['finished_at'] is not None:
                raise ValueError('stream attempt is unavailable or terminal')
            if channel == 'tool_arguments' and not tool_id:
                raise ValueError('tool stream requires trace_tool_id')
            identity = uuid.uuid4().hex
            db.execute(
                'INSERT INTO streams(stream_id,execution_id,attempt_id,tool_id,channel,state,opened_at) '
                'VALUES(?,?,?,?,?,?,?)',
                (identity, execution_id, attempt_id, tool_id, channel, 'open', time.time()),
            )
            return identity

    def append_chunk(self, stream_id: str, raw: bytes, *, expected_revision: int) -> None:
        """Commit one contiguous UTF-8 batch only if the open head revision matches."""
        raw.decode('utf-8')
        if not raw:return
        with self.connection(write=True) as db:
            row=db.execute('SELECT * FROM streams WHERE stream_id=?',(stream_id,)).fetchone()
            if row is None or row['state']!='open' or row['revision']!=expected_revision:
                raise ValueError('stream is closed or revision changed')
            start=row['committed_bytes'];end=start+len(raw)
            db.execute('INSERT INTO stream_chunks VALUES(?,?,?,?,?)',(stream_id,start,end,raw,time.time()))
            db.execute('UPDATE streams SET committed_bytes=?,revision=revision+1 WHERE stream_id=?',(end,stream_id))

    def seal_stream(self, db: sqlite3.Connection, stream_id: str, state: str) -> str:
        """Atomically replace committed chunks with one immutable body; preserve offsets."""
        row=db.execute('SELECT * FROM streams WHERE stream_id=?',(stream_id,)).fetchone()
        if row['state']!='open':return row['body_id']
        chunks=db.execute('SELECT * FROM stream_chunks WHERE stream_id=? ORDER BY byte_start',(stream_id,)).fetchall()
        end=0;parts=[]
        for chunk in chunks:
            if chunk['byte_start']!=end:raise ValueError('non-contiguous stream')
            parts.append(bytes(chunk['payload']));end=chunk['byte_end']
        if end!=row['committed_bytes']:raise ValueError('stream head length mismatch')
        body=self.put(db,b''.join(parts).decode('utf-8'),TEXT)
        db.execute('UPDATE streams SET state=?,closed_at=?,body_id=?,revision=revision+1 WHERE stream_id=?',(state,time.time(),body,stream_id))
        db.execute('DELETE FROM stream_chunks WHERE stream_id=?',(stream_id,))
        return body

    def stream(self, stream_id: str, *, after_byte: int = 0, max_bytes: int = 65536) -> dict[str, Any]:
        """Read a bounded UTF-8 range from open chunks or a sealed body in one snapshot."""
        if after_byte<0:raise ValueError('negative stream cursor')
        maximum=max(4,min(max_bytes,1024*1024))
        with self.connection() as db:
            row=db.execute('SELECT * FROM streams WHERE stream_id=?',(stream_id,)).fetchone()
            if row is None:raise KeyError('unknown trace stream')
            if after_byte>row['committed_bytes']:raise ValueError('cursor exceeds committed stream')
            if row['state']=='open':
                chunks=db.execute('SELECT * FROM stream_chunks WHERE stream_id=? AND byte_end>? AND byte_start<? ORDER BY byte_start',(stream_id,after_byte,after_byte+maximum)).fetchall()
                raw=b''.join(bytes(c['payload']) for c in chunks)
                start=chunks[0]['byte_start'] if chunks else after_byte
                raw=raw[after_byte-start:after_byte-start+maximum]
            else:
                body=self.get(db,row['body_id'])
                if not isinstance(body,str):
                    raise ValueError('sealed stream body must be text')
                raw=body.encode('utf-8')[after_byte:after_byte+maximum]
            try:text=raw.decode('utf-8')
            except UnicodeDecodeError as exc:
                if exc.reason=='unexpected end of data':text=raw[:exc.start].decode('utf-8')
                else:raise ValueError('stream cursor is not a UTF-8 boundary') from exc
            owner=db.execute('SELECT i.agent_id,i.invocation_id,c.round,t.provider_call_id FROM call_attempts a JOIN calls c USING(call_id) JOIN invocations i USING(invocation_id) LEFT JOIN tool_calls t ON t.tool_id=? WHERE a.attempt_id=?',(row['tool_id'],row['attempt_id'])).fetchone()
            return {**dict(row),**dict(owner),'text':text,'byte_start':after_byte,'next_byte':after_byte+len(text.encode('utf-8'))}

    def stream_headers(self, execution_id: str) -> list[dict[str, Any]]:
        """List stream ownership and durable progress without decoding stream bodies."""
        if not self.available:return []
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT s.*,i.agent_id,c.round FROM streams s JOIN call_attempts a USING(attempt_id) JOIN calls c ON c.call_id=a.call_id JOIN invocations i ON i.invocation_id=c.invocation_id WHERE s.execution_id=? ORDER BY s.opened_at,s.stream_id',(execution_id,))]
