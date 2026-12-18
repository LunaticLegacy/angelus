-- PROPOSAL ONLY. Not an automatic migration; validate in an empty database.
-- Database format version, independent of the context.json pointer format.
PRAGMA foreign_keys = ON;
PRAGMA user_version = 1;

-- Existing row shapes retained. A successful compaction moves, not copies,
-- its selected active rows from messages to archive in the commit transaction.
CREATE TABLE messages (
    timeline INTEGER PRIMARY KEY,
    payload TEXT NOT NULL CHECK (json_valid(payload))
);
CREATE TABLE archive (
    timeline INTEGER PRIMARY KEY,
    payload TEXT NOT NULL CHECK (json_valid(payload))
);
CREATE TABLE tool_results (
    result_id TEXT PRIMARY KEY NOT NULL,
    payload TEXT NOT NULL CHECK (json_valid(payload))
);

-- summary_id is exactly ContextSummaryItem.item_id, not a second identity.
-- Generated summaries may exist without being the active summary.
CREATE TABLE summaries (
    summary_id TEXT PRIMARY KEY NOT NULL,
    timeline INTEGER NOT NULL CHECK (timeline >= 0),
    abstract TEXT NOT NULL CHECK (length(trim(abstract)) > 0),
    source_item_ids_json TEXT NOT NULL CHECK (json_valid(source_item_ids_json) AND json_type(source_item_ids_json) = 'array'),
    source_timelines_json TEXT NOT NULL CHECK (json_valid(source_timelines_json) AND json_type(source_timelines_json) = 'array'),
    source_result_ids_json TEXT NOT NULL CHECK (json_valid(source_result_ids_json) AND json_type(source_result_ids_json) = 'array'),
    origin TEXT NOT NULL CHECK (origin IN ('compaction', 'context_edit')),
    created_at REAL NOT NULL
);

CREATE TABLE compactions (
    compaction_id TEXT PRIMARY KEY NOT NULL,
    execution_id TEXT,
    handler_id TEXT NOT NULL CHECK (handler_id IN ('linear', 'graph')),
    trigger_kind TEXT NOT NULL CHECK (trigger_kind IN ('threshold', 'manual', 'image_budget')),
    round INTEGER NOT NULL CHECK (round >= 0),
    status TEXT NOT NULL CHECK (status IN ('started', 'generated', 'committed', 'failed', 'cancelled', 'interrupted', 'superseded')),
    base_revision INTEGER NOT NULL CHECK (base_revision >= 0),
    base_checkpoint_generation TEXT NOT NULL,
    base_summary_id TEXT REFERENCES summaries(summary_id),
    -- Exact logical plan: text, system_prompt, temperature, max_tokens,
    -- messages, omitted, threshold, round. Never reconstruct this after the call.
    plan_json TEXT NOT NULL CHECK (json_valid(plan_json) AND json_type(plan_json) = 'object'),
    -- Explicit archive/retain item IDs + timelines. This is NOT the same as
    -- input inclusion: the compactor may omit or partially truncate input.
    boundary_json TEXT NOT NULL CHECK (json_valid(boundary_json) AND json_type(boundary_json) = 'object'),
    output_summary_id TEXT UNIQUE REFERENCES summaries(summary_id),
    output_attempt_id TEXT REFERENCES compaction_attempts(attempt_id),
    committed_checkpoint_generation TEXT UNIQUE,
    started_at REAL NOT NULL,
    generated_at REAL,
    committed_at REAL,
    finished_at REAL,
    error_json TEXT CHECK (error_json IS NULL OR (json_valid(error_json) AND json_type(error_json) = 'object')),
    CHECK (status NOT IN ('generated', 'committed') OR (output_summary_id IS NOT NULL AND output_attempt_id IS NOT NULL AND generated_at IS NOT NULL)),
    CHECK (status != 'committed' OR (committed_checkpoint_generation IS NOT NULL AND committed_at IS NOT NULL)),
    CHECK (status = 'committed' OR (committed_checkpoint_generation IS NULL AND committed_at IS NULL)),
    CHECK (status IN ('started', 'generated') OR finished_at IS NOT NULL)
);
CREATE INDEX compactions_by_time ON compactions(started_at DESC, compaction_id);
CREATE INDEX compactions_by_execution ON compactions(execution_id, started_at DESC);
-- One mutable compactor per Agent database; normal context commits may still
-- advance revision and cause a generated compaction to become superseded.
CREATE UNIQUE INDEX one_open_compaction ON compactions((1))
    WHERE status IN ('started', 'generated');

-- One row for each observable LLMFetcher dispatch, including its retry/fallback.
-- Hidden SDK retries require transport instrumentation and are not implied here.
CREATE TABLE compaction_attempts (
    attempt_id TEXT PRIMARY KEY NOT NULL,
    compaction_id TEXT NOT NULL REFERENCES compactions(compaction_id),
    ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
    status TEXT NOT NULL CHECK (status IN ('started', 'succeeded', 'failed', 'cancelled', 'interrupted')),
    provider TEXT NOT NULL,
    backend_name TEXT NOT NULL,
    model TEXT NOT NULL,
    -- Provider-neutral RemoteRequestSnapshot captured at dispatch; images
    -- must be encoded as durable references. No API key or endpoint fields.
    request_json TEXT NOT NULL CHECK (json_valid(request_json) AND json_type(request_json) = 'object'),
    raw_response TEXT,
    -- Existing TokenUsage serialization, without introducing a new usage IR.
    usage_json TEXT CHECK (usage_json IS NULL OR (json_valid(usage_json) AND json_type(usage_json) = 'object')),
    started_at REAL NOT NULL,
    finished_at REAL,
    duration_ms REAL CHECK (duration_ms IS NULL OR duration_ms >= 0),
    error_json TEXT CHECK (error_json IS NULL OR (json_valid(error_json) AND json_type(error_json) = 'object')),
    UNIQUE(compaction_id, ordinal),
    CHECK (status = 'started' OR finished_at IS NOT NULL)
);

-- Singleton canonical head; metadata changes with transcript/summary commits.
-- revision/generation identify commits, NOT historical transcript snapshots.
CREATE TABLE context_state (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    context_id TEXT NOT NULL UNIQUE,
    revision INTEGER NOT NULL CHECK (revision >= 0),
    checkpoint_generation TEXT NOT NULL,
    handler_id TEXT NOT NULL CHECK (handler_id IN ('linear', 'graph')),
    round INTEGER NOT NULL CHECK (round >= 0),
    compress_threshold INTEGER NOT NULL CHECK (compress_threshold > 0),
    current_summary_id TEXT REFERENCES summaries(summary_id),
    last_compaction_id TEXT REFERENCES compactions(compaction_id),
    handler_state_json TEXT NOT NULL CHECK (json_valid(handler_state_json) AND json_type(handler_state_json) = 'object'),
    updated_at REAL NOT NULL
);

CREATE TRIGGER compaction_status_transition BEFORE UPDATE OF status ON compactions
WHEN NEW.status != OLD.status AND NOT (
    (OLD.status = 'started' AND NEW.status IN ('generated', 'failed', 'cancelled', 'interrupted')) OR
    (OLD.status = 'generated' AND NEW.status IN ('committed', 'failed', 'cancelled', 'interrupted', 'superseded'))
)
BEGIN
    SELECT RAISE(ABORT, 'invalid compaction status transition');
END;

CREATE TRIGGER attempt_status_transition BEFORE UPDATE OF status ON compaction_attempts
WHEN NEW.status != OLD.status AND NOT (
    OLD.status = 'started' AND NEW.status IN ('succeeded', 'failed', 'cancelled', 'interrupted')
)
BEGIN
    SELECT RAISE(ABORT, 'invalid compaction attempt status transition');
END;

CREATE TRIGGER current_compaction_must_be_committed BEFORE UPDATE OF last_compaction_id ON context_state
WHEN NEW.last_compaction_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM compactions WHERE compaction_id = NEW.last_compaction_id AND status = 'committed'
)
BEGIN
    SELECT RAISE(ABORT, 'current compaction must be committed');
END;

CREATE TRIGGER inserted_current_compaction_must_be_committed BEFORE INSERT ON context_state
WHEN NEW.last_compaction_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM compactions WHERE compaction_id = NEW.last_compaction_id AND status = 'committed'
)
BEGIN
    SELECT RAISE(ABORT, 'current compaction must be committed');
END;
