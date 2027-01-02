# run_graph_module/ — Execution Graph Read Model INDEX

This module owns the versioned, read-only projection of one execution
attempt. It does not schedule Agents, mutate the console blueprint, or restore
threads. The execution journal remains the durable fact source; checkpoints
and a safe live snapshot seed the projection.

| File | Responsibility |
|---|---|
| `models.py` | Public JSON-safe `RunGraph`, node, edge and normalized lifecycle records. |
| `reducer.py` | Deterministically reduces llmfetcher live snapshots and journal facts into the public model. |
| `projection.py` | Resolves a requested/latest attempt, reads committed checkpoint/journal evidence and applies a live overlay. |
| `__init__.py` | Public projector export. |

## Boundary

`/api/sessions/{id}/graph` is the attempt-specific execution graph API.
`/api/sessions/{id}/workflow` is the separately editable static blueprint.


Trace v1 replay seeks SQLite event seq after the checkpoint cursor; no prefix byte scan or NDJSON fallback.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [models.py](models.py#L57) | `RunGraphNode.to_json` | `None` | `dict[str, object]` | Implement `RunGraphNode.to_json`. |
| [models.py](models.py#L77) | `RunGraphEdge.to_json` | `None` | `dict[str, str]` | Implement `RunGraphEdge.to_json`. |
| [models.py](models.py#L100) | `RunGraph.ensure_node` | `node_id: str, **changes: Any` | `RunGraphNode` | Implement `RunGraph.ensure_node`. |
| [models.py](models.py#L110) | `RunGraph.add_edge` | `source: str, target: str, kind: str` | `None` | Implement `RunGraph.add_edge`. |
| [models.py](models.py#L115) | `RunGraph.to_json` | `None` | `dict[str, object]` | Implement `RunGraph.to_json`. |
| [models.py](models.py#L136) | `compact_checkpoint_snapshot` | `payload: Mapping[str, object], omit_tasks: bool` | `dict[str, object]` | Return the self-contained persisted snapshot shape. |
| [projection.py](projection.py#L47) | `_cache_get` | `cache: dict, key: object` | `Any` | Return one cached value under the lock, or the miss sentinel. |
| [projection.py](projection.py#L53) | `_cache_put` | `cache: dict, key: object, value: object` | `None` | Store one value under the lock, dropping the oldest entries past the limit. |
| [projection.py](projection.py#L65) | `RunGraphProjector.project` | `session_id: str, execution_root: Path, execution_id: str \| None, live_snapshot: SwarmViewSnapshot \| None, live_status: Mapping[str, Any] \| None` | `dict[str, object]` | Return one normalized graph, preferring a requested/latest attempt. |
| [projection.py](projection.py#L101) | `RunGraphProjector._replay` | `graph: RunGraph, attempt_root: Path, manifest: Mapping[str, Any]` | `None` | Reduce a checkpoint snapshot plus only the un-checkpointed journal tail. |
| [projection.py](projection.py#L121) | `RunGraphProjector._replay_prefix` | `graph: RunGraph, attempt_root: Path, manifest: Mapping[str, Any]` | `tuple[int, int]` | Seed ``graph`` from the checkpoint and return ``(cursor, skip)``. |
| [projection.py](projection.py#L142) | `RunGraphProjector._trace_tasks` | `attempt_root: Path, execution_id: str, through_seq: int` | `dict[str, dict]` | Rebuild task records up to a snapshot cursor from Trace v2 facts. |
| [projection.py](projection.py#L189) | `RunGraphProjector.recovery_checkpoint` | `execution_root: Path, execution_id: str \| None` | `dict[str, object]` | Read one verified recovery checkpoint without materializing a swarm. |
| [projection.py](projection.py#L233) | `RunGraphProjector.events` | `session_id: str, execution_root: Path, execution_id: str \| None, cursor: int, limit: int` | `dict[str, object]` | Project journal facts into versioned RunGraph events. |
| [projection.py](projection.py#L296) | `RunGraphProjector._attempt_root` | `root: Path, execution_id: str \| None` | `Path \| None` | Implement `RunGraphProjector._attempt_root`. |
| [projection.py](projection.py#L310) | `RunGraphProjector._checkpoint_payload` | `attempt_root: Path, checkpoint: Mapping[str, Any], key: str` | `Mapping[str, Any] \| None` | Implement `RunGraphProjector._checkpoint_payload`. |
| [projection.py](projection.py#L331) | `RunGraphProjector._read_checkpoint_payload` | `candidate: Path, expected_hash: str \| None` | `Mapping[str, Any] \| None` | Verify and parse one checkpoint file; the caller memoizes the result. |
| [projection.py](projection.py#L343) | `RunGraphProjector._events` | `path: Path, skip_lines: int` | `Any` | Seek the durable sequence after a checkpoint; never scan its prefix. |
| [projection.py](projection.py#L349) | `RunGraphProjector._json` | `path: Path` | `dict[str, Any]` | Implement `RunGraphProjector._json`. |
| [projection.py](projection.py#L357) | `_file_identity` | `path: Path, expected_hash: str \| None` | `tuple[str, int, int, str] \| None` | Return the stat identity a cached checkpoint parse is valid for. |
| [projection.py](projection.py#L366) | `_mapping` | `value: object` | `Mapping[str, Any]` | Implement `_mapping`. |
| [projection.py](projection.py#L370) | `_string` | `value: object` | `str \| None` | Implement `_string`. |
| [projection.py](projection.py#L374) | `_number` | `value: object` | `float \| None` | Implement `_number`. |
| [projection.py](projection.py#L378) | `_int` | `value: object` | `int` | Implement `_int`. |
| [projection.py](projection.py#L382) | `_run_state` | `value: object` | `RunState` | Implement `_run_state`. |
| [projection.py](projection.py#L389) | `_run_graph_event` | `graph: RunGraph, journal: Mapping[str, Any], sequence: int, previous_run_state: RunState, previous_node_state: object` | `dict[str, object]` | Encode one reduced journal fact as the stable graph-event schema. |
| [reducer.py](reducer.py#L30) | `_text` | `value: object` | `str \| None` | Implement `_text`. |
| [reducer.py](reducer.py#L34) | `apply_task_event` | `tasks: dict[str, dict], event: Mapping[str, Any]` | `None` | Fold one journal fact into the task-record map without touching nodes. |
| [reducer.py](reducer.py#L51) | `apply_live_snapshot` | `graph: RunGraph, snapshot: SwarmViewSnapshot` | `None` | Current topology comes only from nodes; assignment history is audit. |
| [reducer.py](reducer.py#L84) | `apply_run_graph_snapshot` | `graph: RunGraph, snapshot: Mapping[str, Any]` | `None` | Hydrate a graph from a previously committed RunGraph checkpoint. |
| [reducer.py](reducer.py#L119) | `apply_journal_event` | `graph: RunGraph, event: Mapping[str, Any], cursor: int` | `None` | Apply one durable execution-journal record without side effects. |
| [reducer.py](reducer.py#L237) | `_run_state` | `value: object, fallback: RunState` | `RunState` | Implement `_run_state`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [models.py](models.py#L11) | `RunNodeState` | `None` | `StrEnum` | Normalized state exposed by the run-graph API. |
| [models.py](models.py#L24) | `RunState` | `None` | `StrEnum` | Attempt-wide state exposed by the run-graph API. |
| [models.py](models.py#L38) | `RunGraphNode` | `id: str, kind: str, origin: str, created_by: str \| None, participation: str, dispatched_by: str \| None, reply_to: str \| None, parent_id: str \| None, state: RunNodeState, task_id: str \| None, plan_task_id: str \| None, message: str, error: str \| None, reason: str \| None, updated_at: float \| None` | `object` | One concrete node as it participated in a single attempt. |
| [models.py](models.py#L70) | `RunGraphEdge` | `source: str, target: str, kind: str` | `object` | A relation between two graph nodes in one attempt. |
| [models.py](models.py#L82) | `RunGraph` | `session_id: str, execution_id: str \| None, attempt: int, state: RunState, nodes: dict[str, RunGraphNode], edges: dict[tuple[str, str, str], RunGraphEdge], tasks: dict[str, dict], removed_nodes: set[str], event_cursor: int, started_at: float \| None, finished_at: float \| None, error: str \| None, stop_reason: str \| None, checkpoint: dict[str, object] \| None` | `object` | The versioned, transport-safe execution graph read model. |
| [projection.py](projection.py#L37) | `_Projection` | `graph: RunGraph, sequence: int` | `object` | Last reduced graph one projector returned, with the sequence it is at. |
| [projection.py](projection.py#L62) | `RunGraphProjector` | `None` | `object` | Read-only projector; it never restores a scheduler or writes state. |

<!-- END GENERATED SYMBOL MAP -->
