# execution_module/ — Attempt Durability INDEX

| File | Responsibility |
|---|---|
| `execution_attempt.py` | One worker/controller lifecycle and terminal manifest projection. |
| `journal.py` | SQLite-backed immutable lifecycle facts with normalized envelopes and durable seq. |
| `checkpoint_store.py` | Generation payload write then journal commit protocol. |
| `sigint_supervisor.py` | Main-thread signal receipt plus bounded force-stop coordination. |
| `state.py` | Canonical lifecycle enum and immutable snapshot. |
| `notice.py` | Shared runtime warning envelope and severity contract. |

## Lifecycle

```text
SessionExecutor.start → ExecutionAttempt
  → execution_started journal event
  → controller stop/force-stop request
  → execution_completed | execution_stopped | execution_failed
  → manifest projection
```

Host deadline expiry writes `INTERRUPTED`; a late worker must not overwrite it.

## Function Map

| Source | Function / method | Semantics |
|---|---|---|
| `execution_attempt.py` | `start`, `request_stop`, `wait`, `snapshot` | Start, control and observe one attempt. |
| `execution_attempt.py` | `commit_checkpoint`, `mark_interrupted` | Persist safe-point state or deadline interruption. |
| `execution_attempt.py` | `warn` | Append one durable `runtime:warning` without changing attempt state. |
| `checkpoint_store.py` | `CheckpointStore.commit` | Make a full generation payload recoverable. |
| `journal.py` | `append`, `events` | Commit/replay ordered durable facts. |
| `sigint_supervisor.py` | `request_force_stop_all`, `wait_for_stop_all` | Force resource cancellation then boundedly await workers. |

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `execution_attempt.py` | `ExecutionAttempt` | Sole owner of controller, journal, checkpoints and worker for a concrete run. |
| `checkpoint_store.py` | `CheckpointStore` | Journal-backed durable generation writer. |
| `journal.py` | `ExecutionJournal` | Attempt-local fact log. |
| `sigint_supervisor.py` | `SigintSupervisor` | Host signal-to-attempt shutdown bridge. |

A root AgentRunStopped records execution_stopped even when only the Agent-local
controller was stopped. Other exceptions remain failures unless globally stopped.


## Trace v2 存储契约

| 文件 | 职责 |
|---|---|
| trace_store.py | Session trace.json / trace.sqlite3；短事务、去重块、事件 seq、前缀共享请求链和流范围读取。 |
| trace_ingest.py | 事件到 invocation/call/attempt/tool 生命周期的映射，TraceWriter 窄接口；请求节点链与事件元数据/正文拆分；不提交调用者事务。 |
| trace_codec.py | 媒体类型、规范 JSON、请求节点摘要与内容大小契约；独立叶依赖。 |
| trace_schema.sql | 仅新库的 Trace v2 十一表运行时 DDL（`user_version=2`）；随 wheel 打包。 |
| trace_buffer.py | 类型化 StreamHead；250ms/32KiB 合并批次、1MiB 片段边界、错误保留与终态 flush。 |
| journal.py / journal_tail.py | 基于 TraceStore 的领域兼容接口，游标为 SQL seq；不读写 NDJSON。 |

v1 数据库不迁移、不回退并显式报不支持；v2 仅用于新库。缓冲器通过 open_stream/append_chunk 调用存储，无直接 SQL。
SQL/哈希/请求链和失败恢复验证见 test_trace_store.py；字节流并发与定时器见 test_trace_stream_buffer.py。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [checkpoint_store.py](checkpoint_store.py#L17) | `_json_bytes` | `payload: dict[str, Any], compact: bool` | `bytes` | Encode one JSON document with the checkpoint writer's canonical shape. |
| [checkpoint_store.py](checkpoint_store.py#L24) | `_write_json_atomically` | `path: Path, payload: dict[str, Any], compact: bool` | `str` | Durably replace one JSON document and return its SHA-256 digest. |
| [checkpoint_store.py](checkpoint_store.py#L62) | `manifest_lock` | `path: Path` | `PooledLock` | Return the handle for the leaf lock of one manifest's writers. |
| [checkpoint_store.py](checkpoint_store.py#L82) | `_prune_run_graphs` | `attempt_root: Path, keep: set[Path \| None]` | `None` | Delete superseded run-graph generations after a manifest commit. |
| [checkpoint_store.py](checkpoint_store.py#L132) | `CheckpointStore.commit` | `generation: str, reason: str, run_graph: dict[str, Any] \| None, recovery: dict[str, Any] \| None` | `dict[str, Any]` | Write a complete generation and make it recoverable exactly once. |
| [execution_attempt.py](execution_attempt.py#L138) | `ExecutionAttempt.publish_ephemeral` | `event_type: str, data: dict[str, Any], agent: str, message: str, usage: dict[str, Any] \| None, persist: bool` | `None` | Publish one live transport event and optionally its trace copy. |
| [execution_attempt.py](execution_attempt.py#L154) | `ExecutionAttempt.warn` | `code: str, message: str, source: str, details: dict[str, Any] \| None, agent: str, event_id: str \| None` | `dict[str, Any]` | Persist one non-terminal runtime warning without changing run state. |
| [execution_attempt.py](execution_attempt.py#L193) | `ExecutionAttempt.flush_trace` | `None` | `None` | Implement `ExecutionAttempt.flush_trace`. |
| [execution_attempt.py](execution_attempt.py#L196) | `ExecutionAttempt.ephemeral_cursor` | `None` | `int` | Implement `ExecutionAttempt.ephemeral_cursor`. |
| [execution_attempt.py](execution_attempt.py#L200) | `ExecutionAttempt.ephemeral_events` | `after: int` | `list[dict[str, Any]]` | Implement `ExecutionAttempt.ephemeral_events`. |
| [execution_attempt.py](execution_attempt.py#L204) | `ExecutionAttempt.start` | `operation: Callable[[ExecutionController], ResultT], start_data: dict[str, object] \| None` | `None` | Schedule exactly one operation under this attempt's controller. |
| [execution_attempt.py](execution_attempt.py#L227) | `ExecutionAttempt.transition` | `state: ExecutionState, data: dict[str, object] \| None` | `None` | Publish a non-terminal preparation or execution lifecycle state. |
| [execution_attempt.py](execution_attempt.py#L238) | `ExecutionAttempt.request_mcp_approval` | `server: str, agent: str, capability: str, details: dict[str, Any]` | `dict[str, Any]` | Block one MCP capability request until a browser or stop resolves it. |
| [execution_attempt.py](execution_attempt.py#L280) | `ExecutionAttempt.resolve_mcp_approval` | `approval_id: str, response: dict[str, Any]` | `dict[str, Any]` | Resolve one pending MCP approval and optionally remember it. |
| [execution_attempt.py](execution_attempt.py#L328) | `ExecutionAttempt.attach_sse` | `None` | `None` | Register one live browser SSE consumer for approval reachability. |
| [execution_attempt.py](execution_attempt.py#L333) | `ExecutionAttempt.detach_sse` | `None` | `None` | Drop one SSE consumer; reject pending approvals when nobody remains. |
| [execution_attempt.py](execution_attempt.py#L341) | `ExecutionAttempt._reject_pending_approvals` | `reason: str` | `None` | Reject every unresolved MCP approval so blocked tool threads exit. |
| [execution_attempt.py](execution_attempt.py#L352) | `ExecutionAttempt.request_stop` | `force: bool, reason: str` | `ExecutionSnapshot` | Record one stop request and propagate it to every resource owner. |
| [execution_attempt.py](execution_attempt.py#L383) | `ExecutionAttempt.wait` | `timeout: float \| None` | `bool` | Wait for worker terminal cleanup without attempting to join it. |
| [execution_attempt.py](execution_attempt.py#L387) | `ExecutionAttempt.snapshot` | `None` | `ExecutionSnapshot` | Return a consistent process-local state projection. |
| [execution_attempt.py](execution_attempt.py#L393) | `ExecutionAttempt.result` | `None` | `ResultT \| None` | Return a successful result only after the worker has supplied one. |
| [execution_attempt.py](execution_attempt.py#L398) | `ExecutionAttempt.commit_checkpoint` | `generation: str, reason: str, run_graph: dict[str, object] \| None, recovery: dict[str, object] \| None` | `dict[str, object]` | Commit one complete generation through this attempt. |
| [execution_attempt.py](execution_attempt.py#L414) | `ExecutionAttempt._commit_terminal_event` | `event_type: str, payload: dict[str, Any], state_on_failure: ExecutionState \| None` | `bool` | Append the terminal lifecycle fact, keeping it pending on failure. |
| [execution_attempt.py](execution_attempt.py#L452) | `ExecutionAttempt._record_terminal_failure` | `label: str, exc: BaseException` | `None` | Keep one failed terminal persistence step visible without raising. |
| [execution_attempt.py](execution_attempt.py#L464) | `ExecutionAttempt.mark_interrupted` | `reason: str` | `None` | Persist an unconfirmed terminal when host shutdown exceeds deadline. |
| [execution_attempt.py](execution_attempt.py#L500) | `ExecutionAttempt._run` | `operation: Callable[[ExecutionController], ResultT]` | `None` | Run operation and publish one mutually exclusive terminal outcome. |
| [execution_attempt.py](execution_attempt.py#L570) | `ExecutionAttempt._write_manifest` | `None` | `None` | Atomically project current lifecycle and latest checkpoint to manifest. |
| [journal.py](journal.py#L17) | `ExecutionJournal.append` | `event_type: Any, data: Any, agent: Any, message: Any, usage: Any, duration_ms: Any, sync: Any, event_id: Any` | `Any` | Implement `ExecutionJournal.append`. |
| [journal.py](journal.py#L22) | `ExecutionJournal.events` | `after: Any, hydrate: Any` | `Any` | Implement `ExecutionJournal.events`. |
| [journal.py](journal.py#L30) | `ExecutionJournal.cursor` | `None` | `Any` | Implement `ExecutionJournal.cursor`. |
| [journal_tail.py](journal_tail.py#L13) | `read_journal_before` | `path: Path, before: int \| None, limit: int` | `JournalPage` | Seek the execution's seq index; before is exclusive, never a byte offset. |
| [notice.py](notice.py#L40) | `RuntimeNotice.__post_init__` | `None` | `None` | Implement `RuntimeNotice.__post_init__`. |
| [notice.py](notice.py#L54) | `RuntimeNotice.as_data` | `None` | `dict[str, Any]` | Return the durable event payload for this notice. |
| [reconcile.py](reconcile.py#L45) | `_warning` | `subject: str, exc: BaseException` | `None` | Emit a visible per-Session diagnostic without aborting host startup. |
| [reconcile.py](reconcile.py#L56) | `_notice` | `subject: str, exc: BaseException` | `None` | Report one repaired inconsistency without claiming isolation. |
| [reconcile.py](reconcile.py#L67) | `_validate_checkpoint` | `attempt_root: Path, manifest: dict[str, Any]` | `None` | Reject an unusable manifest checkpoint pointer before rewriting it. |
| [reconcile.py](reconcile.py#L110) | `_repair_manifest` | `manifest: dict[str, Any], status: dict[str, Any], previous_state: Any` | `dict[str, Any]` | Project authoritative TraceStore lifecycle facts onto one manifest. |
| [reconcile.py](reconcile.py#L136) | `_reconcile_manifest` | `manifest_path: Path, manifest: dict[str, Any]` | `tuple[str, bool, bool]` | Reconcile one manifest and return ``(execution_id, changed, interrupted)``. |
| [reconcile.py](reconcile.py#L227) | `reconcile_startup_attempts` | `state_root: Path` | `ReconciliationReport` | Reconcile manifests against each Session's authoritative TraceStore. |
| [reconcile.py](reconcile.py#L285) | `reconcile_interrupted_attempts` | `state_root: Path` | `tuple[str, ...]` | Return execution ids whose manifests were reconciled during this pass. |
| [sigint_supervisor.py](sigint_supervisor.py#L37) | `SigintSupervisor.note_sigint` | `None` | `None` | Mark SIGINT pending without performing locks, joins, or disk I/O. |
| [sigint_supervisor.py](sigint_supervisor.py#L41) | `SigintSupervisor.take_pending` | `None` | `bool` | Consume one pending SIGINT receipt outside the signal callback. |
| [sigint_supervisor.py](sigint_supervisor.py#L52) | `SigintSupervisor.request_force_stop_all` | `reason: str` | `tuple[ExecutionAttempt[object], ...]` | Immediately request force-stop on a stable snapshot of live attempts. |
| [sigint_supervisor.py](sigint_supervisor.py#L65) | `SigintSupervisor.wait_for_stop_all` | `attempts: Iterable[ExecutionAttempt[object]], reason: str` | `None` | Wait boundedly and persist interruption for each unfinished worker. |
| [sigint_supervisor.py](sigint_supervisor.py#L76) | `SigintSupervisor.force_stop_all` | `reason: str` | `None` | Request and then boundedly await every live attempt before exit. |
| [state.py](state.py#L54) | `is_active_state` | `state: ExecutionState \| str` | `bool` | Return whether ``state`` still represents live work. |
| [trace_buffer.py](trace_buffer.py#L160) | `TraceBuffer.append` | `record: Mapping[str, object]` | `None` | Accept a delta and annotate its nested data with stream/byte cursors. |
| [trace_buffer.py](trace_buffer.py#L236) | `TraceBuffer._drop_locked` | `key: StreamKey, data: JsonObject, size: int` | `None` | Annotate a delta whose stream the store can no longer accept. |
| [trace_buffer.py](trace_buffer.py#L251) | `TraceBuffer._fits_locked` | `size: int` | `bool` | Report whether ``size`` fits without waiting for a flush to drain. |
| [trace_buffer.py](trace_buffer.py#L265) | `TraceBuffer._reserve_locked` | `size: int` | `None` | Wait for capacity, releasing ``_lock``, before accepting ``size``. |
| [trace_buffer.py](trace_buffer.py#L304) | `TraceBuffer._require_writable_locked` | `None` | `None` | Reject new deltas once the buffer is closing or closed. |
| [trace_buffer.py](trace_buffer.py#L314) | `TraceBuffer._open_stream_once` | `key: StreamKey, attempt: str, channel: str, tool: str \| None` | `None` | Commit this stream's durable header exactly once, outside _lock. |
| [trace_buffer.py](trace_buffer.py#L355) | `TraceBuffer._start_writer` | `None` | `None` | Start the single timer thread outside _lock, at most once. |
| [trace_buffer.py](trace_buffer.py#L373) | `TraceBuffer._flush_pending` | `None` | `None` | Commit pending batches while holding ``_write_lock`` alone. |
| [trace_buffer.py](trace_buffer.py#L405) | `TraceBuffer._commit_pending_locked` | `None` | `None` | Commit every pending batch in revision order. |
| [trace_buffer.py](trace_buffer.py#L442) | `TraceBuffer._discard_rejected` | `key: StreamKey, size: int, exc: BaseException` | `None` | Drop one refused batch, release its bytes and mark the stream dead. |
| [trace_buffer.py](trace_buffer.py#L459) | `TraceBuffer.flush` | `None` | `None` | Commit every pending byte or raise the store write failure. |
| [trace_buffer.py](trace_buffer.py#L469) | `TraceBuffer.close` | `None` | `None` | Flush the tail and stop the timer; repeated successful closes are safe. |
| [trace_buffer.py](trace_buffer.py#L511) | `TraceBuffer._run` | `None` | `None` | Flush on the timer until stopped, retrying after store errors. |
| [trace_codec.py](trace_codec.py#L13) | `request_node_id` | `section: str, parent_id: str \| None, content_id: str` | `str` | Return the content-addressed identity of one request-prefix node. |
| [trace_codec.py](trace_codec.py#L26) | `canonical` | `value: object` | `bytes` | Encode compact UTF-8 JSON with ordered arrays and sorted object keys. |
| [trace_ingest.py](trace_ingest.py#L26) | `TraceWriter.put` | `db: sqlite3.Connection, value: object, media_type: str` | `str` | Store immutable content and return its media-aware hash identity. |
| [trace_ingest.py](trace_ingest.py#L32) | `TraceWriter.get` | `db: sqlite3.Connection, identity: str \| None` | `JsonValue` | Decode verified content; a missing identity denotes unknown data. |
| [trace_ingest.py](trace_ingest.py#L36) | `TraceWriter.seal_stream` | `db: sqlite3.Connection, stream_id: str, state: Literal['completed', 'interrupted']` | `str` | Seal committed bytes and return the immutable text body identity. |
| [trace_ingest.py](trace_ingest.py#L52) | `_identity` | `data: JsonObject, field: str` | `str \| None` | Read an optional nonempty identity without coercing unknown JSON values. |
| [trace_ingest.py](trace_ingest.py#L61) | `_object` | `value: JsonValue, field: str` | `JsonObject` | Validate a structured event object before using its keys as trace facts. |
| [trace_ingest.py](trace_ingest.py#L67) | `_objects` | `value: JsonValue, field: str` | `list[JsonObject]` | Validate an ordered JSON-object array without dropping invalid elements. |
| [trace_ingest.py](trace_ingest.py#L73) | `_short_scalar` | `value: JsonValue` | `bool` | Return whether a JSON scalar fits the 256-byte metadata budget. |
| [trace_ingest.py](trace_ingest.py#L84) | `_request_chain` | `db: sqlite3.Connection, store: TraceWriter, section: str, items: list[JsonObject]` | `tuple[str \| None, int]` | Persist one prefix-sharing request chain and return its head and length. |
| [trace_ingest.py](trace_ingest.py#L106) | `ingest` | `store: TraceWriter, db: sqlite3.Connection, execution: str, etype: str, data: JsonObject \| None, agent: str, usage: dict[str, int] \| None, duration: float \| None` | `tuple[TraceLinks, JsonObject, JsonObject]` | Apply an observed fact and split its event index from large content. |
| [trace_ingest.py](trace_ingest.py#L330) | `finish_attempt` | `store: TraceWriter, db: sqlite3.Connection, attempt: str, state: AttemptTerminalState, data: JsonObject` | `None` | Settle one dispatch and its streams inside the current write transaction. |
| [trace_store.py](trace_store.py#L76) | `TraceStore.connection` | `write: bool` | `Iterator[sqlite3.Connection]` | Open a short read snapshot or serialized write transaction; always close it. |
| [trace_store.py](trace_store.py#L93) | `TraceStore.put` | `db: sqlite3.Connection, value: object, media_type: str` | `str` | Deduplicate canonical content without mutating existing blocks; return its hash. |
| [trace_store.py](trace_store.py#L113) | `TraceStore._raw` | `row: sqlite3.Row` | `bytes` | Decode bounded content and verify codec length and media-aware SHA-256. |
| [trace_store.py](trace_store.py#L129) | `TraceStore.get` | `db: sqlite3.Connection, identity: str \| None` | `JsonValue` | Read verified JSON/text, preserving None as unknown rather than empty text. |
| [trace_store.py](trace_store.py#L139) | `TraceStore.register_execution` | `execution_id: str, attempt_number: int` | `None` | Register a new preparing execution without resetting an existing lifecycle. |
| [trace_store.py](trace_store.py#L145) | `TraceStore.has_execution` | `execution_id: str` | `bool` | Check registration without creating a store or synthesizing missing history. |
| [trace_store.py](trace_store.py#L151) | `TraceStore.execution_status` | `execution_id: str` | `dict[str, Any] \| None` | Read one execution's lifecycle state, timing and terminal reason. |
| [trace_store.py](trace_store.py#L191) | `TraceStore.last_seq` | `execution_id: str` | `int` | Return the committed per-execution sequence; an absent execution has zero facts. |
| [trace_store.py](trace_store.py#L199) | `TraceStore.append` | `execution_id: str, event_type: str, data: dict[str, Any], agent: str, message: str, usage: dict[str, int] \| None, duration_ms: float \| None, event_id: str \| None` | `dict[str, Any]` | Commit mapped entities, content references and one idempotent event atomically. |
| [trace_store.py](trace_store.py#L240) | `TraceStore._event` | `db: sqlite3.Connection, row: sqlite3.Row, hydrate: bool` | `dict[str, Any]` | Rebuild an event envelope; hydrate large fields only when explicitly requested. |
| [trace_store.py](trace_store.py#L275) | `TraceStore.terminated_rounds` | `agent: str \| None, limit: int` | `list[dict[str, Any]]` | List persisted ``agent:round_terminated`` facts, newest first. |
| [trace_store.py](trace_store.py#L302) | `TraceStore.events` | `execution_id: str, after: int, before: int \| None, limit: int, reverse: bool, hydrate: bool, types: tuple[str, ...] \| None` | `list[dict[str, Any]]` | Seek bounded indexed seq ranges in one snapshot; before is exclusive. |
| [trace_store.py](trace_store.py#L317) | `TraceStore.request` | `attempt_id: str` | `dict[str, Any]` | Reconstruct an ordered provider-neutral dispatch and its capture completeness. |
| [trace_store.py](trace_store.py#L322) | `TraceStore._request_section` | `db: sqlite3.Connection, head_id: str \| None, count: int, section: str` | `list[Any]` | Walk one request-node chain from its head and verify every link. |
| [trace_store.py](trace_store.py#L354) | `TraceStore._request` | `db: sqlite3.Connection, attempt_id: str` | `dict[str, Any]` | Reconstruct request sections from prefix chains and verify the request hash. |
| [trace_store.py](trace_store.py#L371) | `TraceStore.call_rows` | `execution_id: str, agent: str \| None, before: tuple[int, int] \| None, limit: int` | `list[dict[str, Any]]` | Read lightweight call pages in stable invocation/call registration order. |
| [trace_store.py](trace_store.py#L398) | `TraceStore.call_detail` | `call_id: str` | `dict[str, Any]` | Load attempts, tools and historical content for one selected logical call. |
| [trace_store.py](trace_store.py#L418) | `TraceStore.open_stream` | `execution_id: str, attempt_id: str, channel: str, tool_id: str \| None` | `str` | Commit a stream header before publishing its first live delta. |
| [trace_store.py](trace_store.py#L449) | `TraceStore.append_chunk` | `stream_id: str, raw: bytes, expected_revision: int` | `None` | Commit one contiguous UTF-8 batch only if the open head revision matches. |
| [trace_store.py](trace_store.py#L461) | `TraceStore.seal_stream` | `db: sqlite3.Connection, stream_id: str, state: str` | `str` | Atomically replace committed chunks with one immutable body; preserve offsets. |
| [trace_store.py](trace_store.py#L476) | `TraceStore.stream` | `stream_id: str, after_byte: int, max_bytes: int` | `dict[str, Any]` | Read a bounded UTF-8 range from open chunks or a sealed body in one snapshot. |
| [trace_store.py](trace_store.py#L501) | `TraceStore.stream_headers` | `execution_id: str` | `list[dict[str, Any]]` | List stream ownership and durable progress without decoding stream bodies. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [checkpoint_store.py](checkpoint_store.py#L110) | `CheckpointStore` | `attempt_root: Path, journal: ExecutionJournal` | `object` | Commit one generation payload through one journal event. |
| [execution_attempt.py](execution_attempt.py#L28) | `ExecutionAttempt` | `session_id: str, attempt: int, root: Path` | `Generic[ResultT]` | Own the complete lifecycle of one concrete execution attempt. |
| [journal.py](journal.py#L6) | `ExecutionJournal` | `path: Path, execution_id: str, store: Any, create: Any` | `object` | Provide `ExecutionJournal` behavior. |
| [journal_tail.py](journal_tail.py#L7) | `JournalPage` | `events: tuple[dict[str, object], ...], next_before: int \| None, has_more: bool` | `object` | Provide `JournalPage` behavior. |
| [notice.py](notice.py#L13) | `RuntimeSeverity` | `None` | `StrEnum` | User-visible severity carried by a runtime notice. |
| [notice.py](notice.py#L21) | `RuntimeNotice` | `severity: RuntimeSeverity, code: str, source: str, message: str, agent: str, details: dict[str, Any]` | `object` | One structured, non-terminal notice persisted in an attempt journal. |
| [reconcile.py](reconcile.py#L31) | `ReconciliationReport` | `reconciled: tuple[str, ...], interrupted: tuple[str, ...]` | `object` | Outcome of one startup reconciliation pass. |
| [sigint_supervisor.py](sigint_supervisor.py#L11) | `SigintSupervisor` | `live_attempts: Callable[[], Iterable[ExecutionAttempt[object]]], deadline_seconds: float` | `object` | Translate Ctrl+C into a bounded forced shutdown of Session attempts. |
| [state.py](state.py#L9) | `ExecutionState` | `None` | `StrEnum` | Canonical lifecycle states written by an execution attempt. |
| [state.py](state.py#L68) | `ExecutionSnapshot` | `session_id: str, execution_id: str \| None, attempt: int, state: ExecutionState, started_at: float \| None, finished_at: float \| None, error: str \| None` | `object` | Immutable process-local projection of one attempt lifecycle. |
| [trace_buffer.py](trace_buffer.py#L29) | `_StreamHead` | `stream_id: str, live_bytes: int, revision: int, rejected: bool` | `object` | Local stream identity, published byte position and committed revision. |
| [trace_buffer.py](trace_buffer.py#L45) | `_StreamOpen` | `None` | `object` | Reservation for one in-flight stream header. |
| [trace_buffer.py](trace_buffer.py#L61) | `TraceBuffer` | `store: TraceStore, execution_id: str, flush_interval: float, flush_at: int, max_pending: int \| None, reserve_timeout: float` | `object` | Serialize per-stream batches with timer flushes and synchronous backpressure. |
| [trace_ingest.py](trace_ingest.py#L19) | `TraceWriter` | `None` | `Protocol` | Storage operations used inside ingestion's caller-owned transaction. |
| [trace_ingest.py](trace_ingest.py#L44) | `TraceLinks` | `invocation_id: str, call_id: str, attempt_id: str, tool_id: str` | `TypedDict` | Canonical entity identities attached to one durable event row. |
| [trace_store.py](trace_store.py#L25) | `TraceStore` | `root: Path, session_id: str \| None, create: bool` | `object` | One Session's trace; opening a reader never creates or migrates data. |

<!-- END GENERATED SYMBOL MAP -->
