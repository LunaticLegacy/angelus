-- Angelus trace schema v2: fresh databases only.
-- No v1 migration, fallback or automatic conversion.
PRAGMA foreign_keys = ON;
PRAGMA user_version = 2;
BEGIN IMMEDIATE;

CREATE TABLE content_blocks (
 content_id TEXT PRIMARY KEY NOT NULL, -- sha256 of media_type + NUL + uncompressed canonical bytes
 media_type TEXT NOT NULL,
 codec TEXT NOT NULL CHECK (codec IN ('identity', 'zlib')),
 raw_bytes INTEGER NOT NULL CHECK (raw_bytes >= 0),
 stored_bytes INTEGER NOT NULL CHECK (stored_bytes >= 0),
 payload BLOB NOT NULL,
 created_at REAL NOT NULL,
 CHECK (length(content_id) = 64),
 CHECK (length(payload) = stored_bytes)
);

CREATE TABLE executions (
 execution_id TEXT PRIMARY KEY NOT NULL,
 attempt_number INTEGER NOT NULL CHECK (attempt_number >= 1),
 state TEXT NOT NULL CHECK (state IN ('preparing','running','stopping','completed','stopped','failed','interrupted')),
 started_at REAL NOT NULL,
 finished_at REAL,
 last_event_seq INTEGER NOT NULL DEFAULT 0 CHECK (last_event_seq >= 0),
 configuration_id TEXT REFERENCES content_blocks(content_id),
 error_id TEXT REFERENCES content_blocks(content_id),
 CHECK ((state IN ('completed','stopped','failed','interrupted')) = (finished_at IS NOT NULL))
);

-- One invocation per actual Agent.run, not one per agent_id per execution.
CREATE TABLE invocations (
 invocation_id TEXT PRIMARY KEY NOT NULL,
 execution_id TEXT NOT NULL REFERENCES executions(execution_id),
 agent_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
 task_id TEXT,
 identity_id TEXT REFERENCES content_blocks(content_id),
 state TEXT NOT NULL CHECK (state IN ('queued','running','completed','stopped','failed','interrupted')),
 started_at REAL,
 finished_at REAL,
 termination_reason TEXT,
 UNIQUE (execution_id, ordinal),
 UNIQUE (execution_id, invocation_id),
 CHECK ((state IN ('completed','stopped','failed','interrupted')) = (finished_at IS NOT NULL))
);
CREATE INDEX invocations_by_agent ON invocations(execution_id, agent_id, ordinal);

-- A logical main round or a hidden/internal call, before retries.
CREATE TABLE calls (
 call_id TEXT PRIMARY KEY NOT NULL,
 execution_id TEXT NOT NULL,
 invocation_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
 kind TEXT NOT NULL CHECK (kind IN ('primary','internal')),
 purpose TEXT NOT NULL,
 round INTEGER CHECK (round >= 1),
 parent_call_id TEXT,
 source_compaction_id TEXT,
 created_at REAL NOT NULL,
 FOREIGN KEY (execution_id, invocation_id) REFERENCES invocations(execution_id, invocation_id),
 FOREIGN KEY (execution_id, parent_call_id) REFERENCES calls(execution_id, call_id),
 UNIQUE (invocation_id, ordinal),
 UNIQUE (execution_id, call_id),
 CHECK (kind != 'primary' OR round IS NOT NULL),
 CHECK (parent_call_id IS NULL OR parent_call_id != call_id)
);
CREATE INDEX calls_by_execution ON calls(execution_id, invocation_id, ordinal);

-- Persistent prefix-sharing sequence nodes for request messages and tools.
-- node_id = hex(sha256("angelus.trace.request-node.v1\0" + section + "\0" +
-- coalesce(parent_id, "") + "\0" + content_id))
-- parent_id/NULL and depth must describe the exact preceding prefix.
CREATE TABLE request_nodes (
 node_id TEXT PRIMARY KEY NOT NULL,
 section TEXT NOT NULL CHECK (section IN ('messages','tools')),
 parent_id TEXT REFERENCES request_nodes(node_id),
 content_id TEXT NOT NULL REFERENCES content_blocks(content_id),
 depth INTEGER NOT NULL CHECK (depth >= 1),
 CHECK (length(node_id) = 64),
 CHECK ((parent_id IS NULL AND depth = 1) OR (parent_id IS NOT NULL AND depth > 1))
);

-- One observable dispatch: initial, retry or fallback. Not hidden SDK retries.
CREATE TABLE call_attempts (
 attempt_id TEXT PRIMARY KEY NOT NULL,
 execution_id TEXT NOT NULL,
 call_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
 provider TEXT NOT NULL,
 backend_name TEXT NOT NULL,
 model TEXT NOT NULL,
 request_format TEXT NOT NULL,
 parameters_id TEXT REFERENCES content_blocks(content_id),
 request_sha256 TEXT,
 messages_head_id TEXT REFERENCES request_nodes(node_id),
 tools_head_id TEXT REFERENCES request_nodes(node_id),
 messages_count INTEGER NOT NULL DEFAULT 0 CHECK (messages_count >= 0),
 tools_count INTEGER NOT NULL DEFAULT 0 CHECK (tools_count >= 0),
 state TEXT NOT NULL CHECK (state IN ('prepared','inflight','succeeded','failed','cancelled','interrupted')),
 started_at REAL NOT NULL,
 finished_at REAL,
 duration_ms REAL CHECK (duration_ms >= 0),
 assistant_id TEXT REFERENCES content_blocks(content_id),
 reasoning_id TEXT REFERENCES content_blocks(content_id),
 usage_id TEXT REFERENCES content_blocks(content_id),
 error_id TEXT REFERENCES content_blocks(content_id),
 request_completeness TEXT NOT NULL CHECK (request_completeness IN ('complete','partial','unavailable')),
 response_completeness TEXT NOT NULL DEFAULT 'unavailable' CHECK (response_completeness IN ('complete','partial','unavailable')),
 FOREIGN KEY (execution_id, call_id) REFERENCES calls(execution_id, call_id),
 UNIQUE (call_id, ordinal),
 UNIQUE (execution_id, attempt_id),
 CHECK ((state IN ('succeeded','failed','cancelled','interrupted')) = (finished_at IS NOT NULL)),
 CHECK (state != 'succeeded' OR response_completeness = 'complete'),
 CHECK ((messages_count = 0) = (messages_head_id IS NULL)),
 CHECK ((tools_count = 0) = (tools_head_id IS NULL))
);

-- Internal identity differs from provider call_id and trace calls.call_id.
CREATE TABLE tool_calls (
 tool_id TEXT PRIMARY KEY NOT NULL,
 execution_id TEXT NOT NULL,
 attempt_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
 provider_call_id TEXT,
 tool_name TEXT,
 arguments_id TEXT REFERENCES content_blocks(content_id),
 result_id TEXT REFERENCES content_blocks(content_id),
 state TEXT NOT NULL CHECK (state IN ('generating','ready','running','succeeded','failed','cancelled','interrupted')),
 started_at REAL,
 finished_at REAL,
 duration_ms REAL CHECK (duration_ms >= 0),
 error_id TEXT REFERENCES content_blocks(content_id),
 FOREIGN KEY (execution_id, attempt_id) REFERENCES call_attempts(execution_id, attempt_id),
 UNIQUE (attempt_id, ordinal),
 UNIQUE (execution_id, tool_id),
 UNIQUE (execution_id, attempt_id, tool_id),
 CHECK ((state IN ('succeeded','failed','cancelled','interrupted')) = (finished_at IS NOT NULL))
);

-- Compact append-only facts. seq is the durable total order for one execution.
-- fingerprint is the 32-byte canonical idempotency digest, not duplicated JSON.
CREATE TABLE events (
 execution_id TEXT NOT NULL REFERENCES executions(execution_id),
 seq INTEGER NOT NULL CHECK (seq >= 1),
 event_id TEXT NOT NULL UNIQUE,
 fingerprint BLOB NOT NULL CHECK (length(fingerprint) = 32),
 type TEXT NOT NULL,
 timestamp REAL NOT NULL,
 agent_id TEXT,
 invocation_id TEXT,
 call_id TEXT,
 attempt_id TEXT,
 tool_id TEXT,
 message TEXT NOT NULL DEFAULT '',
 metadata_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(metadata_json) AND json_type(metadata_json) = 'object'),
 FOREIGN KEY (execution_id, invocation_id) REFERENCES invocations(execution_id, invocation_id),
 FOREIGN KEY (execution_id, call_id) REFERENCES calls(execution_id, call_id),
 FOREIGN KEY (execution_id, attempt_id) REFERENCES call_attempts(execution_id, attempt_id),
 FOREIGN KEY (execution_id, tool_id) REFERENCES tool_calls(execution_id, tool_id),
 PRIMARY KEY (execution_id, seq)
);
CREATE INDEX events_by_type ON events(execution_id, type, seq DESC);

-- Large/structured event-only bodies (task reports, errors, compaction summaries...).
CREATE TABLE event_contents (
 execution_id TEXT NOT NULL,
 event_seq INTEGER NOT NULL,
 slot TEXT NOT NULL,
 ordinal INTEGER NOT NULL DEFAULT 0 CHECK (ordinal >= 0),
 content_id TEXT NOT NULL REFERENCES content_blocks(content_id),
 FOREIGN KEY (execution_id, event_seq) REFERENCES events(execution_id, seq),
 PRIMARY KEY (execution_id, event_seq, slot, ordinal)
);

-- The stream header. A completed/closed stream refers to one shared content block.
CREATE TABLE streams (
 stream_id TEXT PRIMARY KEY NOT NULL,
 execution_id TEXT NOT NULL,
 attempt_id TEXT NOT NULL,
 tool_id TEXT,
 channel TEXT NOT NULL CHECK (channel IN ('content','reasoning','tool_arguments')),
 state TEXT NOT NULL CHECK (state IN ('open','completed','interrupted')),
 committed_bytes INTEGER NOT NULL DEFAULT 0 CHECK (committed_bytes >= 0),
 revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
 opened_at REAL NOT NULL,
 closed_at REAL,
 body_id TEXT REFERENCES content_blocks(content_id),
 FOREIGN KEY (execution_id, attempt_id) REFERENCES call_attempts(execution_id, attempt_id),
 FOREIGN KEY (execution_id, attempt_id, tool_id) REFERENCES tool_calls(execution_id, attempt_id, tool_id),
 CHECK ((channel = 'tool_arguments') = (tool_id IS NOT NULL)),
 CHECK ((state = 'open' AND closed_at IS NULL AND body_id IS NULL)
 OR (state != 'open' AND closed_at IS NOT NULL AND body_id IS NOT NULL))
);
CREATE UNIQUE INDEX one_text_stream ON streams(attempt_id, channel) WHERE tool_id IS NULL;
CREATE UNIQUE INDEX one_tool_stream ON streams(tool_id, channel) WHERE tool_id IS NOT NULL;
CREATE INDEX streams_by_execution ON streams(execution_id, state);

-- Temporary append log for an open stream. One row per coalesced batch, NOT delta.
CREATE TABLE stream_chunks (
 stream_id TEXT NOT NULL REFERENCES streams(stream_id),
 byte_start INTEGER NOT NULL CHECK (byte_start >= 0),
 byte_end INTEGER NOT NULL CHECK (byte_end > byte_start),
 payload BLOB NOT NULL,
 committed_at REAL NOT NULL,
 CHECK (length(payload) = byte_end - byte_start),
 PRIMARY KEY (stream_id, byte_start),
 UNIQUE (stream_id, byte_end)
);
COMMIT;
