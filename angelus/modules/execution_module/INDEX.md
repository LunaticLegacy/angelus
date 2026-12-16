# execution_module/ — Attempt Durability INDEX

| File | Responsibility |
|---|---|
| `execution_attempt.py` | One worker/controller lifecycle and terminal manifest projection. |
| `journal.py` | fsynced append-only NDJSON lifecycle fact log with normalized agent/message/usage envelope. |
| `checkpoint_store.py` | Generation payload write then journal commit protocol. |
| `sigint_supervisor.py` | Main-thread signal receipt plus bounded force-stop coordination. |
| `state.py` | Canonical lifecycle enum and immutable snapshot. |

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

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [checkpoint_store.py](checkpoint_store.py#L16) | `_write_json_atomically` | `path: Path, payload: dict[str, Any]` | `str` | Durably replace one JSON document and return its SHA-256 digest. |
| [checkpoint_store.py](checkpoint_store.py#L69) | `CheckpointStore.commit` | `generation: str, reason: str, run_graph: dict[str, Any] \| None, recovery: dict[str, Any] \| None` | `dict[str, Any]` | Write a complete generation and make it recoverable exactly once. |
| [execution_attempt.py](execution_attempt.py#L109) | `ExecutionAttempt.publish_ephemeral` | `event_type: str, data: dict[str, Any], agent: str, message: str, usage: dict[str, Any] \| None` | `None` | Publish one live transport event and its durable write-behind copy. |
| [execution_attempt.py](execution_attempt.py#L124) | `ExecutionAttempt.ephemeral_cursor` | `None` | `int` | Implement `ExecutionAttempt.ephemeral_cursor`. |
| [execution_attempt.py](execution_attempt.py#L128) | `ExecutionAttempt.ephemeral_events` | `after: int` | `list[dict[str, Any]]` | Implement `ExecutionAttempt.ephemeral_events`. |
| [execution_attempt.py](execution_attempt.py#L132) | `ExecutionAttempt.start` | `operation: Callable[[ExecutionController], ResultT], start_data: dict[str, object] \| None` | `None` | Schedule exactly one operation under this attempt's controller. |
| [execution_attempt.py](execution_attempt.py#L149) | `ExecutionAttempt.transition` | `state: ExecutionState, data: dict[str, object] \| None` | `None` | Publish a non-terminal preparation or execution lifecycle state. |
| [execution_attempt.py](execution_attempt.py#L157) | `ExecutionAttempt.request_stop` | `force: bool, reason: str` | `ExecutionSnapshot` | Record one stop request and propagate it to every resource owner. |
| [execution_attempt.py](execution_attempt.py#L177) | `ExecutionAttempt.wait` | `timeout: float \| None` | `bool` | Wait for worker terminal cleanup without attempting to join it. |
| [execution_attempt.py](execution_attempt.py#L181) | `ExecutionAttempt.snapshot` | `None` | `ExecutionSnapshot` | Return a consistent process-local state projection. |
| [execution_attempt.py](execution_attempt.py#L187) | `ExecutionAttempt.result` | `None` | `ResultT \| None` | Return a successful result only after the worker has supplied one. |
| [execution_attempt.py](execution_attempt.py#L192) | `ExecutionAttempt.commit_checkpoint` | `generation: str, reason: str, run_graph: dict[str, object] \| None, recovery: dict[str, object] \| None` | `dict[str, object]` | Commit one complete generation through this attempt. |
| [execution_attempt.py](execution_attempt.py#L208) | `ExecutionAttempt.mark_interrupted` | `reason: str` | `None` | Persist an unconfirmed terminal when host shutdown exceeds deadline. |
| [execution_attempt.py](execution_attempt.py#L228) | `ExecutionAttempt._run` | `operation: Callable[[ExecutionController], ResultT]` | `None` | Run operation and publish one mutually exclusive terminal outcome. |
| [execution_attempt.py](execution_attempt.py#L266) | `ExecutionAttempt._write_manifest` | `None` | `None` | Atomically project current lifecycle and latest checkpoint to manifest. |
| [journal.py](journal.py#L35) | `ExecutionJournal.append` | `event_type: str, data: dict[str, Any] \| None, agent: str, message: str, usage: dict[str, int] \| None, duration_ms: float \| None, sync: bool` | `dict[str, Any]` | Commit one event before any caller publishes it to observers. |
| [journal.py](journal.py#L74) | `ExecutionJournal.events` | `None` | `Iterator[dict[str, Any]]` | Yield complete valid JSON lines in commit order. |
| [journal_tail.py](journal_tail.py#L34) | `read_journal_before` | `path: Path, before: int \| None, limit: int` | `JournalPage` | Read at most ``limit`` complete records starting before ``before``. |
| [reconcile.py](reconcile.py#L15) | `reconcile_interrupted_attempts` | `state_root: Path` | `tuple[str, ...]` | Mark every attempt the previous host left non-terminal as interrupted. |
| [sigint_supervisor.py](sigint_supervisor.py#L38) | `SigintSupervisor.install` | `None` | `None` | Install minimal receipt handler from host main thread. |
| [sigint_supervisor.py](sigint_supervisor.py#L47) | `SigintSupervisor.restore` | `None` | `None` | Restore prior host handler once, leaving no Angelus signal residue. |
| [sigint_supervisor.py](sigint_supervisor.py#L53) | `SigintSupervisor.drain` | `None` | `bool` | Consume one pending SIGINT and perform its durable shutdown work. |
| [sigint_supervisor.py](sigint_supervisor.py#L65) | `SigintSupervisor.request_force_stop_all` | `reason: str` | `tuple[ExecutionAttempt[object], ...]` | Immediately request force-stop on a stable snapshot of live attempts. |
| [sigint_supervisor.py](sigint_supervisor.py#L78) | `SigintSupervisor.wait_for_stop_all` | `attempts: Iterable[ExecutionAttempt[object]], reason: str` | `None` | Wait boundedly and persist interruption for each unfinished worker. |
| [sigint_supervisor.py](sigint_supervisor.py#L89) | `SigintSupervisor.force_stop_all` | `reason: str` | `None` | Request and then boundedly await every live attempt before exit. |
| [sigint_supervisor.py](sigint_supervisor.py#L99) | `SigintSupervisor._receive` | `_signum: int, _frame: object` | `None` | Mark SIGINT pending without performing locks, joins, or disk I/O. |
| [state.py](state.py#L54) | `is_active_state` | `state: ExecutionState \| str` | `bool` | Return whether ``state`` still represents live work. |
| [trace_buffer.py](trace_buffer.py#L48) | `TraceBuffer.last_committed_sequence` | `None` | `int` | Return the highest sequence already fsynced. |
| [trace_buffer.py](trace_buffer.py#L54) | `TraceBuffer.error` | `None` | `BaseException \| None` | Return the first background flush failure instead of hiding it. |
| [trace_buffer.py](trace_buffer.py#L59) | `TraceBuffer.append` | `record: dict[str, object]` | `None` | Buffer one record, flushing synchronously once the batch is full. |
| [trace_buffer.py](trace_buffer.py#L83) | `TraceBuffer.flush` | `None` | `None` | Write and fsync every buffered record, raising on failure. |
| [trace_buffer.py](trace_buffer.py#L88) | `TraceBuffer.close` | `None` | `None` | Flush the tail, stop the flusher, and surface any write failure. |
| [trace_buffer.py](trace_buffer.py#L102) | `TraceBuffer._run` | `None` | `None` | Flush on a fixed interval until closed. |
| [trace_buffer.py](trace_buffer.py#L111) | `TraceBuffer._flush_locked` | `None` | `None` | Write the pending batch as one NDJSON append and fsync it. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [checkpoint_store.py](checkpoint_store.py#L47) | `CheckpointStore` | `attempt_root: Path, journal: ExecutionJournal` | `object` | Commit one generation payload through one journal event. |
| [execution_attempt.py](execution_attempt.py#L25) | `ExecutionAttempt` | `session_id: str, attempt: int, root: Path` | `Generic[ResultT]` | Own the complete lifecycle of one concrete execution attempt. |
| [journal.py](journal.py#L14) | `ExecutionJournal` | `path: Path, execution_id: str` | `object` | The sole append-only durable fact log for one execution attempt. |
| [journal_tail.py](journal_tail.py#L19) | `JournalPage` | `events: tuple[dict[str, object], ...], next_before: int \| None, has_more: bool` | `object` | One bounded page of journal records, newest first. |
| [sigint_supervisor.py](sigint_supervisor.py#L12) | `SigintSupervisor` | `live_attempts: Callable[[], Iterable[ExecutionAttempt[object]]], deadline_seconds: float` | `object` | Translate Ctrl+C into a bounded forced shutdown of Session attempts. |
| [state.py](state.py#L9) | `ExecutionState` | `None` | `StrEnum` | Canonical lifecycle states written by an execution attempt. |
| [state.py](state.py#L68) | `ExecutionSnapshot` | `session_id: str, execution_id: str \| None, attempt: int, state: ExecutionState, started_at: float \| None, finished_at: float \| None, error: str \| None` | `object` | Immutable process-local projection of one attempt lifecycle. |
| [trace_buffer.py](trace_buffer.py#L19) | `TraceBuffer` | `path: Path, flush_interval: float, flush_at: int` | `object` | Append transport deltas to one NDJSON file with bounded coalescing. |

<!-- END GENERATED SYMBOL MAP -->
