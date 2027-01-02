# console_module/ — Session Console State and Projections INDEX

This module owns the durable, non-secret console projection for one `Session`.
It never creates a second AgentSwarm, executor, or credential store.

| File | Responsibility |
|---|---|
| `console_state.py` | Typed schema-v2 Agent-keyed recursive plans and idle graph blueprint at `console/state.json`; reads schema-v1 flat plans. |
| `projection_service.py` | Projects Session swarm, execution journal, usage, GraphContextHandler state, and durable context cursor pages for APIs; applies idle-only graph edits. |
| `console_tools.py` | Controlled Agent plan and dynamic connection/mapper/router tools that write the same Session state and attempt journal; `ToolPermissionPolicy` omits disabled tools before Agent registration. |
| `tool_provider.py` | Console's single registration and runtime materializer for the unified `ToolRegistry`. |
| `__init__.py` | Public console domain exports. |

## Invariants

- `set_task_plan` atomically replaces a complete recursive tree; only leaves accept direct status changes and every parent status is derived.
- `ConsoleBlueprint` contains Worker identity/instructions and declarative topology only; it contains no API key or connector endpoint.
- A static graph edit is rejected while the owning Session has a live attempt.
- Journal order remains the Trace authority; console endpoints only project it.
- Context is read from the Agent checkpoint even after a process restart. Schema 3 checkpoints query the newest 200 entries then move backward with an exclusive timeline cursor; no projection requires the full transcript.

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `console_state.py` | `ConsoleState` | Atomic owner of one Session's typed console blueprint. |
| `console_state.py` | `ConsoleBlueprint`, `WorkerBlueprint`, `ConnectionBlueprint`, `PlanItem` | Explicit durable domain records. |
| `projection_service.py` | `ConsoleProjectionService` | Session-only read/edit boundary for the HTTP adapter. |
| `console_tools.py` | `SessionConsoleTools`, `ToolPermissionPolicy` | Tool factory scoped to one Session aggregate plus the typed category-and-tool allowlist that controls model exposure. |

## Complete workflow candidate

`ConsoleState.workflow_candidate` builds and validates a complete replacement
without intermediate writes: reserved coordinator, unique worker IDs, required
worker instructions, acyclic/unique dependencies, supported Mapper modes and
Router targets restricted to direct successors. It preserves surviving plans and
removes plans owned by deleted workers. GraphService owns commit/materialization;
`replace` remains the atomic persistence primitive. Context/history files are retained.

## Durable call-ledger reads

`ConsoleProjectionService.calls` uses the live/latest in-process attempt when
present, otherwise resolves the newest persisted execution manifest and folds its
journal. Optional `execution_id` selects a specific Session-confined directory.
A private identity/journal adapter does not install a live attempt, invoke recovery
or write files. The response includes the resolved execution ID; stats cover the
selected Agent's whole execution while calls obey the existing newest-record limit.
Unknown explicit IDs fail rather than silently selecting another execution.

## Compaction history and canonical metadata

New-format context and graph metadata resolve the SQLite canonical head even
when JSON hints are stale. `compaction_history` exposes bounded read-only records;
`compaction_record` supplies a selected plan, summary and attempts. Records retain
generated/committed/failed/interrupted distinctions rather than reconstructing
past inputs from the current preview. Existing Calls and future compaction-input
preview semantics are unchanged; no history reader changes runtime status.

All-Agent chat history now reads at most 20 newest context/archive entries per
persisted Agent, including dynamic workers, and preserves each message agent ID.
The overview has no shared pagination cursor; concrete-Agent history remains
200-entry paging. Cross-Agent order uses recorded wall time where available;
untimed entries use per-Agent neighboring time/deterministic fallback and are
marked order_inferred rather than inventing timestamps.

Agent metadata additionally exposes task_id, plan_task_id and reply_to (the
recorded reporting parent). These are reporting/task facts, not creator identity.


Trace v1 projections read Session TraceStore through public contracts. Calls use normalized IDs
and lightweight entity pages; trace_calls.py loads selected request/output/tool content.
Trace/usage/RunGraph no longer scan NDJSON; event pagination uses exclusive durable seq.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [console_state.py](console_state.py#L41) | `_validate_mapper` | `name: str, mode: str, names: set[str]` | `None` | Reject one mapper that names an unknown Agent or an unsupported mode. |
| [console_state.py](console_state.py#L56) | `_validate_router_targets` | `name: str, targets: list[str], names: set[str], adjacency: Mapping[str, set[str]]` | `None` | Reject one router whose targets are not unique direct successors. |
| [console_state.py](console_state.py#L81) | `_console_lock` | `path: Path` | `PooledLock` | Return the handle for the process-local lock of one console state path. |
| [console_state.py](console_state.py#L112) | `_ConsoleWriter.next_sequence` | `None` | `int` | Return the next snapshot ordinal; callers hold the state lock. |
| [console_state.py](console_state.py#L117) | `_ConsoleWriter.commit` | `sequence: int, payload: dict[str, object]` | `None` | Durably write one snapshot unless a newer one is already on disk. |
| [console_state.py](console_state.py#L132) | `_console_writer` | `path: Path` | `_ConsoleWriter` | Return the process-local fsync boundary shared by every owner of a path. |
| [console_state.py](console_state.py#L192) | `TaskPlan.__getitem__` | `index: int` | `PlanItem` | Retain read compatibility with the former flat plan list. |
| [console_state.py](console_state.py#L196) | `TaskPlan.__iter__` | `None` | `Any` | Iterate root tasks for compatibility with legacy callers. |
| [console_state.py](console_state.py#L211) | `ConsoleBlueprint.to_json` | `None` | `dict[str, object]` | Encode the typed blueprint without secrets or runtime objects. |
| [console_state.py](console_state.py#L220) | `ConsoleBlueprint.from_json` | `value: object` | `'ConsoleBlueprint'` | Decode exactly one documented on-disk schema, or fail. |
| [console_state.py](console_state.py#L287) | `ConsoleState._load` | `None` | `ConsoleBlueprint` | Load prior state or initialize an empty blueprint. |
| [console_state.py](console_state.py#L317) | `ConsoleState.transaction` | `None` | `Iterator['ConsoleState']` | Hold one per-Session write transaction across read-modify-write. |
| [console_state.py](console_state.py#L350) | `ConsoleState.commit` | `None` | `None` | Write the snapshot deferred by :meth:`transaction`. |
| [console_state.py](console_state.py#L373) | `ConsoleState.save` | `None` | `None` | Atomically commit the current secret-free blueprint. |
| [console_state.py](console_state.py#L394) | `ConsoleState.blueprint` | `None` | `ConsoleBlueprint` | Return an isolated typed snapshot for projection or swarm rebuild. |
| [console_state.py](console_state.py#L402) | `ConsoleState.replace` | `blueprint: ConsoleBlueprint` | `None` | Restore a previously captured blueprint after a failed mutation. |
| [console_state.py](console_state.py#L415) | `ConsoleState.workflow_candidate` | `nodes: list[dict], edges: list[dict], mappers: dict[str, str], routers: dict[str, list[str]]` | `ConsoleBlueprint` | Validate a complete replacement without writing intermediate state. |
| [console_state.py](console_state.py#L472) | `ConsoleState.add_worker` | `name: str, system_prompt: str, origin: Any, created_by: Any, participation: Any` | `None` | Add a worker after validating its stable identity. |
| [console_state.py](console_state.py#L487) | `ConsoleState.remove_worker` | `name: str` | `None` | Remove a worker and every persisted setting that references it. |
| [console_state.py](console_state.py#L506) | `ConsoleState._nodes` | `None` | `set[str]` | Implement `ConsoleState._nodes`. |
| [console_state.py](console_state.py#L508) | `ConsoleState._successor_map` | `names: set[str]` | `dict[str, set[str]]` | Return every admitted Agent's direct successors in the current topology. |
| [console_state.py](console_state.py#L522) | `ConsoleState._prune_router_targets` | `target: str, source: str \| None` | `None` | Drop one Agent from router targets that can no longer be direct successors. |
| [console_state.py](console_state.py#L536) | `ConsoleState.add_connection` | `source: str, target: str` | `None` | Add a dependency, rejecting duplicates, self-links, and cycles. |
| [console_state.py](console_state.py#L560) | `ConsoleState.remove_connection` | `source: str, target: str` | `None` | Remove one existing dependency edge. |
| [console_state.py](console_state.py#L580) | `ConsoleState.mapper` | `agent: str, mode: str` | `None` | Store one supported declarative predecessor-output mapper. |
| [console_state.py](console_state.py#L594) | `ConsoleState.router` | `agent: str, targets: list[str]` | `None` | Store a fixed safe router target set for an Agent. |
| [console_state.py](console_state.py#L617) | `ConsoleState.plan` | `agent: str` | `TaskPlan` | Return one Agent's complete typed plan snapshot. |
| [console_state.py](console_state.py#L630) | `ConsoleState.set_plan` | `agent: str, goal: str, summary: str, tasks: list[dict[str, object]]` | `TaskPlan` | Validate and atomically replace one complete recursive plan. |
| [console_state.py](console_state.py#L655) | `ConsoleState.update_task_status` | `agent: str, task_id: str, status: str` | `TaskPlan` | Update one leaf and reconcile all ancestor states. |
| [console_state.py](console_state.py#L690) | `ConsoleState.has_task` | `task_id: str` | `bool` | Return whether any Agent plan contains a task identity. |
| [console_state.py](console_state.py#L695) | `ConsoleState.is_bindable_leaf` | `task_id: str` | `bool` | Return whether an existing task is a leaf in any Agent plan. |
| [console_state.py](console_state.py#L700) | `ConsoleState.bind_execution` | `task_id: str, assignment_id: str` | `None` | Bind a TaskBus assignment to a plan leaf and mark it in progress. |
| [console_state.py](console_state.py#L717) | `ConsoleState.update_assignment_status` | `assignment_id: str, status: str` | `None` | Update only the leaf whose active assignment matches the report. |
| [console_state.py](console_state.py#L757) | `_schema_version` | `document: Mapping[str, object]` | `int` | Return the declared schema version; absence means the v1 layout. |
| [console_state.py](console_state.py#L769) | `_decode_workers` | `value: object` | `dict[str, WorkerBlueprint]` | Decode the worker map, including the role the old decoder dropped. |
| [console_state.py](console_state.py#L798) | `_decode_connections` | `value: object` | `list[ConnectionBlueprint]` | Decode the directed topology edges. |
| [console_state.py](console_state.py#L815) | `_decode_plans` | `value: object` | `dict[str, TaskPlan]` | Decode one task plan per owning Agent. |
| [console_state.py](console_state.py#L824) | `_decode_legacy_plan` | `value: object` | `dict[str, TaskPlan]` | Decode the schema-v1 flat list, preserving each item's owner. |
| [console_state.py](console_state.py#L842) | `_decode_plan` | `value: object, where: str` | `TaskPlan` | Decode one complete per-Agent plan. |
| [console_state.py](console_state.py#L859) | `_decode_item` | `value: object, where: str, legacy: bool` | `PlanItem` | Decode one recursively nested task, validating write-side invariants. |
| [console_state.py](console_state.py#L895) | `_decode_execution` | `value: object, where: str` | `PlanExecution \| None` | Decode the optional TaskBus correlation attached to one task. |
| [console_state.py](console_state.py#L914) | `_normalize_item` | `value: object, seen: set[str]` | `PlanItem` | Implement `_normalize_item`. |
| [console_state.py](console_state.py#L941) | `_derive_status` | `item: PlanItem` | `PlanItem` | Implement `_derive_status`. |
| [console_state.py](console_state.py#L953) | `_find_task` | `items: tuple[PlanItem, ...], task_id: str` | `PlanItem \| None` | Implement `_find_task`. |
| [console_tools.py](console_tools.py#L35) | `_schema` | `*parameters: ToolParameter` | `ToolSchema` | Create a compact first-party tool schema. |
| [console_tools.py](console_tools.py#L60) | `ToolPermissionPolicy.from_profile` | `value: object` | `'ToolPermissionPolicy'` | Decode one persisted profile value without trusting its shape. |
| [console_tools.py](console_tools.py#L83) | `ToolPermissionPolicy.allows` | `category: str, tool: str` | `bool` | Return whether a category and its individual tool are enabled. |
| [console_tools.py](console_tools.py#L95) | `ToolPermissionPolicy.fingerprint` | `None` | `tuple[tuple[str, ...], tuple[str, ...]]` | Return a deterministic value suitable for Agent rebuild identity. |
| [console_tools.py](console_tools.py#L144) | `SessionConsoleTools.build` | `None` | `list[Tool]` | Create the controlled tool set for a coordinator or worker. |
| [console_tools.py](console_tools.py#L233) | `SessionConsoleTools._journal` | `event_type: str, message: str, data: dict[str, object]` | `None` | Append one mutation fact when an execution attempt exists. |
| [console_tools.py](console_tools.py#L245) | `SessionConsoleTools.set_task_plan` | `goal: str, tasks: list[dict[str, object]], summary: str` | `dict[str, object]` | Atomically validate and replace the caller's complete task tree. |
| [console_tools.py](console_tools.py#L251) | `SessionConsoleTools.plan_upsert` | `id: str, status: str, title: str` | `str` | Compatibility adapter used only by pre-registry callers. |
| [console_tools.py](console_tools.py#L260) | `SessionConsoleTools.update_task_status` | `task_id: str, status: str` | `dict[str, object]` | Update one leaf task with optimistic structural invariants. |
| [console_tools.py](console_tools.py#L266) | `SessionConsoleTools.read_task_plan` | `None` | `dict[str, object]` | Return the caller's complete recursive task plan. |
| [console_tools.py](console_tools.py#L270) | `SessionConsoleTools.swarm_connect` | `source: str, target: str` | `str` | Persist and dynamically apply one safe dependency connection. |
| [console_tools.py](console_tools.py#L284) | `SessionConsoleTools.swarm_disconnect` | `source: str, target: str` | `str` | Persist and dynamically remove one dependency connection. |
| [console_tools.py](console_tools.py#L298) | `SessionConsoleTools.swarm_set_mapper` | `agent: str, mode: str` | `str` | Persist and dynamically configure a mapper. |
| [console_tools.py](console_tools.py#L312) | `SessionConsoleTools.swarm_set_router` | `agent: str, targets: list[str]` | `str` | Persist and dynamically configure a fixed router. |
| [console_tools.py](console_tools.py#L326) | `SessionConsoleTools.swarm_add_worker` | `name: str, system_prompt: str` | `str` | Create a profile-inheriting Worker in the live and durable swarm. |
| [console_tools.py](console_tools.py#L344) | `SessionConsoleTools.swarm_remove_worker` | `name: str` | `str` | Remove one Worker from live and durable topology. |
| [console_tools.py](console_tools.py#L360) | `SessionConsoleTools.swarm_stop_worker` | `name: str, mode: str, reason: str` | `str` | Request a cooperative or forceful stop for one live Worker. |
| [console_tools.py](console_tools.py#L408) | `SessionConsoleTools._request_worker_stop` | `name: str, action: str, reason: str` | `tuple[list[str], bool]` | Route one Worker stop through the Session's canonical control path. |
| [console_tools.py](console_tools.py#L453) | `SessionConsoleTools.swarm_info` | `None` | `str` | Return the current live graph and TaskBus state without mutation. |
| [console_tools.py](console_tools.py#L461) | `SessionConsoleTools.dispatch_subagent` | `name: str, system_prompt: str, objective: str, handoff: str, reply_to: str, expected_artifacts: list[str] \| None, plan_task_id: str` | `str` | Create and independently schedule one reporting Worker. |
| [console_tools.py](console_tools.py#L510) | `SessionConsoleTools.dispatch_subagents` | `assignments: list[dict[str, object]]` | `str` | Dispatch a validated independent group of reporting Workers. |
| [console_tools.py](console_tools.py#L539) | `SessionConsoleTools.revive_agent` | `name: str, objective: str, handoff: str, reply_to: str, expected_artifacts: list[str] \| None, plan_task_id: str` | `str` | Assign a new task to one terminal TaskBus Worker. |
| [console_tools.py](console_tools.py#L583) | `SessionConsoleTools.wait_for_reports` | `task_ids: list[str], timeout_seconds: float` | `str` | Wait for bounded structured reports from dispatched Workers. |
| [console_tools.py](console_tools.py#L608) | `SessionConsoleTools._session_id` | `None` | `str` | Return the aggregate's durable execution Session identity. |
| [console_tools.py](console_tools.py#L621) | `SessionConsoleTools._graph` | `None` | `'SwarmGraphService'` | Return the one topology read/write gateway. |
| [console_tools.py](console_tools.py#L634) | `SessionConsoleTools._report_tool` | `name: str, worker: Agent` | `Tool` | Build the terminal structured-report Tool for one dispatched Worker. |
| [console_tools.py](console_tools.py#L686) | `_required_text` | `value: dict[str, object], key: str` | `str` | Read one required non-empty text field from a batch assignment. |
| [console_tools.py](console_tools.py#L705) | `_optional_text` | `value: dict[str, object], key: str` | `str` | Read one optional text field from a batch assignment. |
| [console_tools.py](console_tools.py#L724) | `_string_list` | `value: object` | `list[str]` | Normalize one batch assignment artifact list. |
| [context_provider.py](context_provider.py#L56) | `PlanContextProvider.source_id` | `None` | `str` | Return the stable Composer source identity. |
| [context_provider.py](context_provider.py#L60) | `PlanContextProvider.build_blocks` | `snapshot: ContextSnapshot` | `Sequence[ContextBlock]` | Render the current plan, or nothing while no plan exists. |
| [context_provider.py](context_provider.py#L86) | `PlanContextFactory.build` | `request: ContextProviderRequest` | `Sequence[ContextProvider]` | Return the plan source bound to this Agent's Session. |
| [context_provider.py](context_provider.py#L104) | `plan_context_registration` | `None` | `ContextProviderRegistration` | Return the task-plan source registration for the process registry. |
| [context_provider.py](context_provider.py#L113) | `_render_plan` | `plan: TaskPlan, agent_name: str, limit: int` | `tuple[str, int, bool]` | Render one bounded plan tree as model-readable text. |
| [context_provider.py](context_provider.py#L162) | `_item_line` | `item: PlanItem, depth: int` | `str` | Render one task with its status, identity, hints and bounded description. |
| [context_provider.py](context_provider.py#L176) | `_item_hints` | `item: PlanItem` | `str` | Render the planning hints a task carries past its status. |
| [context_provider.py](context_provider.py#L198) | `_count` | `items: Sequence[PlanItem]` | `int` | Return the number of tasks in a tree, including every subtask. |
| [context_provider.py](context_provider.py#L203) | `_text` | `value: str` | `str` | Escape text that must not be read as markup. |
| [projection_service/service.py](projection_service/service.py#L76) | `_copy_block_payload` | `payload: dict[str, object]` | `dict[str, object]` | Return a cache hit that a caller cannot mutate back into the cache. |
| [projection_service/service.py](projection_service/service.py#L130) | `ConsoleProjectionService._session` | `session_id: str` | `Any` | Resolve a Session or translate its absence into a domain lookup. |
| [projection_service/service.py](projection_service/service.py#L135) | `ConsoleProjectionService._state` | `session_id: str` | `Any` | Return the Session-owned typed console state. |
| [projection_service/service.py](projection_service/service.py#L138) | `ConsoleProjectionService._idle` | `session_id: str` | `None` | Reject static graph edits while an attempt is live. |
| [projection_service/service.py](projection_service/service.py#L144) | `ConsoleProjectionService.workflow` | `session_id: str` | `dict[str, object]` | Project the persisted, editable workflow blueprint. |
| [projection_service/service.py](projection_service/service.py#L155) | `ConsoleProjectionService.graph` | `session_id: str, execution_id: str \| None, execution_only: bool` | `dict[str, object]` | Project one selected/latest execution as the Session execution graph. |
| [projection_service/service.py](projection_service/service.py#L168) | `ConsoleProjectionService.graph_events` | `session_id: str, cursor: int, execution_id: str \| None` | `dict[str, object]` | Return only normalized RunGraph events for one attempt. |
| [projection_service/service.py](projection_service/service.py#L176) | `ConsoleProjectionService.graph_info` | `session_id: str` | `dict[str, object]` | Return compact graph counts and current editability. |
| [projection_service/service.py](projection_service/service.py#L186) | `ConsoleProjectionService._is_idle` | `session_id: str` | `bool` | Return whether static graph changes are currently permitted. |
| [projection_service/service.py](projection_service/service.py#L190) | `ConsoleProjectionService.agents` | `session_id: str` | `dict[str, object]` | Return safe Agent metadata and real context statistics. |
| [projection_service/service.py](projection_service/service.py#L238) | `ConsoleProjectionService._context_stats` | `agent: object` | `dict[str, object]` | Summarize a concrete Agent context without exposing messages. |
| [projection_service/service.py](projection_service/service.py#L247) | `ConsoleProjectionService.usage` | `session_id: str` | `dict[str, object]` | Aggregate five-dimensional token usage across the Session swarm. |
| [projection_service/service.py](projection_service/service.py#L284) | `ConsoleProjectionService._usage_values` | `value: object` | `dict[str, int] \| None` | Normalize one persisted usage mapping without trusting its types. |
| [projection_service/service.py](projection_service/service.py#L298) | `ConsoleProjectionService._add_call_usage` | `target: CallUsage, value: object` | `bool` | Add one normalized usage mapping into a typed accumulator. |
| [projection_service/service.py](projection_service/service.py#L310) | `ConsoleProjectionService._usage_ledger` | `session_id: str` | `SessionUsageLedger \| None` | Rebuild Session usage from durable execution/context state. |
| [projection_service/service.py](projection_service/service.py#L387) | `ConsoleProjectionService.usage_series` | `session_id: str` | `dict[str, object]` | Project per-round usage points, attempts, and compaction markers. |
| [projection_service/service.py](projection_service/service.py#L499) | `ConsoleProjectionService._series_point` | `execution: str, attempt: object, round_idx: int, agent: str, kind: str, timestamp: float \| None` | `dict[str, object]` | Create one empty series point before its journal facts are merged. |
| [projection_service/service.py](projection_service/service.py#L520) | `ConsoleProjectionService._execution_manifest` | `path: Path` | `dict[str, object]` | Read one optional execution manifest without trusting its contents. |
| [projection_service/service.py](projection_service/service.py#L529) | `ConsoleProjectionService._event_timestamp` | `event: dict[str, object]` | `float \| None` | Return one journal event timestamp, rejecting booleans and strings. |
| [projection_service/service.py](projection_service/service.py#L547) | `ConsoleProjectionService._remote_request_index` | `data: dict[str, object]` | `dict[str, object]` | Reduce a remote_request payload to its content-free index. |
| [projection_service/service.py](projection_service/service.py#L570) | `ConsoleProjectionService._llm_request_index` | `data: dict[str, object]` | `dict[str, object]` | Reduce an ``agent:llm_request`` payload to its content-free index. |
| [projection_service/service.py](projection_service/service.py#L596) | `ConsoleProjectionService._event_source` | `event_type: object` | `str` | Classify a journal fact into the frontend's lifecycle source buckets. |
| [projection_service/service.py](projection_service/service.py#L615) | `ConsoleProjectionService.events` | `session_id: str, cursor: int, limit: int` | `dict[str, object]` | Page the live attempt's journal in commit order for the SSE stream. |
| [projection_service/service.py](projection_service/service.py#L636) | `ConsoleProjectionService.event_page` | `session_id: str, execution_id: str \| None, before: int \| None, limit: int` | `dict[str, object]` | Page one durable attempt's journal newest-first, straight from disk. |
| [projection_service/service.py](projection_service/service.py#L667) | `ConsoleProjectionService.event_attempts` | `session_id: str` | `list[dict[str, object]]` | List durable attempts for the Trace selector, newest first. |
| [projection_service/service.py](projection_service/service.py#L691) | `ConsoleProjectionService._event_payload` | `item: dict[str, object]` | `dict[str, object]` | Project one journal record onto the browser event contract. |
| [projection_service/service.py](projection_service/service.py#L722) | `ConsoleProjectionService._execution_root` | `session_id: str` | `Path` | Return the Session's durable execution parent directory. |
| [projection_service/service.py](projection_service/service.py#L726) | `ConsoleProjectionService._attempt_root` | `root: Path, execution_id: str \| None` | `Path \| None` | Resolve one attempt directory, or the newest one when unspecified. |
| [projection_service/service.py](projection_service/service.py#L752) | `ConsoleProjectionService._number` | `value: object` | `float \| None` | Return a float for a JSON number, rejecting booleans and strings. |
| [projection_service/service.py](projection_service/service.py#L756) | `ConsoleProjectionService.ephemeral_cursor` | `session_id: str` | `int` | Implement `ConsoleProjectionService.ephemeral_cursor`. |
| [projection_service/service.py](projection_service/service.py#L761) | `ConsoleProjectionService.ephemeral_events` | `session_id: str, cursor: int` | `dict[str, object]` | Page the active attempt's live transport events. |
| [projection_service/service.py](projection_service/service.py#L777) | `ConsoleProjectionService.trace_streams` | `session_id: Any, execution_id: Any` | `Any` | Implement `ConsoleProjectionService.trace_streams`. |
| [projection_service/service.py](projection_service/service.py#L782) | `ConsoleProjectionService.trace_stream` | `session_id: Any, stream_id: Any, after_byte: Any, max_bytes: Any` | `Any` | Implement `ConsoleProjectionService.trace_stream`. |
| [projection_service/service.py](projection_service/service.py#L786) | `ConsoleProjectionService.trace_call` | `session_id: Any, call_id: Any` | `Any` | Implement `ConsoleProjectionService.trace_call`. |
| [projection_service/service.py](projection_service/service.py#L791) | `ConsoleProjectionService.trace_request` | `session_id: Any, attempt_id: Any` | `Any` | Implement `ConsoleProjectionService.trace_request`. |
| [projection_service/service.py](projection_service/service.py#L795) | `ConsoleProjectionService.add_worker` | `session_id: str, name: str, system_prompt: str` | `dict[str, object]` | Add one worker to an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L809) | `ConsoleProjectionService.remove_worker` | `session_id: str, name: str` | `dict[str, object]` | Remove one worker from an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L822) | `ConsoleProjectionService.add_connection` | `session_id: str, source: str, target: str` | `dict[str, object]` | Add one acyclic dependency edge to an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L836) | `ConsoleProjectionService.remove_connection` | `session_id: str, source: str, target: str` | `dict[str, object]` | Remove one dependency edge from an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L850) | `ConsoleProjectionService.set_mapper` | `session_id: str, agent: str, mode: str` | `dict[str, object]` | Set a declarative mapper on an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L864) | `ConsoleProjectionService.set_router` | `session_id: str, agent: str, targets: list[str]` | `dict[str, object]` | Set fixed router targets on an idle Session graph. |
| [projection_service/service.py](projection_service/service.py#L878) | `ConsoleProjectionService.plan` | `session_id: str, agent: str \| None` | `dict[str, object]` | Project durable plan items into JSON-safe API data. |
| [projection_service/service.py](projection_service/service.py#L892) | `ConsoleProjectionService.replace_plan` | `session_id: str, agent: str, goal: str, summary: str, tasks: list[dict[str, object]]` | `dict[str, object]` | Replace one idle Session Agent's complete task plan. |
| [projection_service/service.py](projection_service/service.py#L898) | `ConsoleProjectionService.update_task_status` | `session_id: str, agent: str, task_id: str, status: str` | `dict[str, object]` | Update one leaf task and return the derived plan snapshot. |
| [projection_service/service.py](projection_service/service.py#L904) | `ConsoleProjectionService.context` | `session_id: str, name: str, before: int \| None, limit: int` | `dict[str, object]` | Return persisted linear-context metadata for one valid Agent role. |
| [projection_service/service.py](projection_service/service.py#L947) | `ConsoleProjectionService.archive` | `session_id: str, name: str, before: int \| None, limit: int` | `dict[str, object]` | Return one archive-only page of one Agent's compacted-out context. |
| [projection_service/service.py](projection_service/service.py#L986) | `ConsoleProjectionService._page_tool_results` | `path: Path, entries: Sequence[ContextItem]` | `dict[str, ToolResultRecord]` | Resolve every tool result one context page references. |
| [projection_service/service.py](projection_service/service.py#L1018) | `ConsoleProjectionService._entry_card` | `session_id: str, entry: ContextItem, results: dict[str, ToolResultRecord]` | `dict[str, object]` | Project one typed context item into a chat message card. |
| [projection_service/service.py](projection_service/service.py#L1092) | `ConsoleProjectionService._terminated_round_cards` | `session_id: str, agent: str \| None` | `list[dict[str, object]]` | Project durable uncommitted round terminations into chat cards. |
| [projection_service/service.py](projection_service/service.py#L1204) | `ConsoleProjectionService._terminated_card_richness` | `card: dict[str, object]` | `tuple[int, int, int, int, int]` | Rank duplicate termination payloads so partial copies never win. |
| [projection_service/service.py](projection_service/service.py#L1216) | `ConsoleProjectionService._merge_terminated_cards` | `committed: list[dict[str, object]], terminated: list[dict[str, object]], agent: str` | `list[dict[str, object]]` | Merge terminated cards into one Agent timeline without duplicates. |
| [projection_service/service.py](projection_service/service.py#L1258) | `ConsoleProjectionService._card_base_timeline` | `card: dict[str, object]` | `int` | Return the committed timeline a projected card belongs to. |
| [projection_service/service.py](projection_service/service.py#L1275) | `ConsoleProjectionService._terminated_before` | `card: dict[str, object], before: int` | `bool` | Return whether a terminated card belongs to an older page. |
| [projection_service/service.py](projection_service/service.py#L1279) | `ConsoleProjectionService.messages` | `session_id: str, name: str \| None, before: int \| None, limit: int` | `dict[str, object]` | Project one Agent's durable context page into chat-message cards. |
| [projection_service/service.py](projection_service/service.py#L1370) | `ConsoleProjectionService._bound_merged_page` | `merged: list[dict[str, object]], bounded: int` | `tuple[list[dict[str, object]], list[dict[str, object]]]` | Take a newest suffix while keeping every card at the cutoff anchor. |
| [projection_service/service.py](projection_service/service.py#L1389) | `ConsoleProjectionService._all_agent_messages` | `session_id: Any` | `Any` | Bounded overview: newest 20 entries per persisted Agent, no shared cursor. |
| [projection_service/service.py](projection_service/service.py#L1439) | `ConsoleProjectionService._image_previews` | `session_id: str, references: list[dict[str, Any]]` | `list[dict[str, Any]]` | Return only Session-local image URLs, keeping missing refs visible. |
| [projection_service/service.py](projection_service/service.py#L1459) | `ConsoleProjectionService.steering` | `session_id: str, name: str \| None` | `list[dict[str, object]]` | Project durable steering deliveries from the latest attempt journal. |
| [projection_service/service.py](projection_service/service.py#L1481) | `ConsoleProjectionService._journal_signature` | `attempt: object` | `tuple[str, int, str] \| None` | Return the (path, committed byte size, execution id) cache key. |
| [projection_service/service.py](projection_service/service.py#L1487) | `ConsoleProjectionService._cached_steering` | `attempt: object` | `list[dict[str, object]]` | Reduce steering records once per journal state, appending only new lines. |
| [projection_service/service.py](projection_service/service.py#L1551) | `ConsoleProjectionService._steering_image_references` | `value: object` | `list[dict[str, object]]` | Keep only byte-free Session image reference fields from journal data. |
| [projection_service/service.py](projection_service/service.py#L1572) | `ConsoleProjectionService._reduce_steering_event` | `records: dict[str, dict[str, object]], event: dict[str, object]` | `None` | Fold one journal fact into the durable steering record map. |
| [projection_service/service.py](projection_service/service.py#L1605) | `ConsoleProjectionService._steering_records` | `records: dict[str, dict[str, object]]` | `list[dict[str, object]]` | Return ordered copies so cached records are never mutated by callers. |
| [projection_service/service.py](projection_service/service.py#L1628) | `ConsoleProjectionService.calls` | `session_id: str, name: str, limit: int, execution_id: str \| None` | `CallsPayload` | Project every real LLM call made by one Agent from the journal. |
| [projection_service/service.py](projection_service/service.py#L1657) | `ConsoleProjectionService._call_journal_source` | `session_id: str, execution_id: str \| None` | `Any` | Resolve live or persisted journal data without mutating the executor. |
| [projection_service/service.py](projection_service/service.py#L1683) | `ConsoleProjectionService._calls_stats` | `records: list[CallRecord]` | `CallsStats` | Aggregate a filtered call ledger without touching raw prompts. |
| [projection_service/service.py](projection_service/service.py#L1704) | `ConsoleProjectionService._cached_calls` | `attempt: object` | `CallsState` | Reduce the call ledger once per journal state, appending only new lines. |
| [projection_service/service.py](projection_service/service.py#L1767) | `ConsoleProjectionService._primary_call` | `agent: str, round_idx: int, sequence: int, timestamp: JsonValue` | `PrimaryCall` | Create the canonical one-row-per-round primary call record. |
| [projection_service/service.py](projection_service/service.py#L1783) | `ConsoleProjectionService._reduce_calls_event` | `state: CallsState, event: object` | `None` | Fold one journal fact into the per-Agent call ledger. |
| [projection_service/service.py](projection_service/service.py#L1945) | `ConsoleProjectionService._request_config` | `data: dict[str, object]` | `RequestConfig` | Build the run-invariant per-Agent request configuration once. |
| [projection_service/service.py](projection_service/service.py#L1966) | `ConsoleProjectionService._backend_info` | `backend: object` | `BackendInfo` | Reduce a backend identity to the three whitelisted provider keys. |
| [projection_service/service.py](projection_service/service.py#L1978) | `ConsoleProjectionService._call_usage` | `value: object` | `CallUsage \| None` | Reduce one raw usage mapping to fixed, always-emitted counters. |
| [projection_service/service.py](projection_service/service.py#L1989) | `ConsoleProjectionService._tool_names` | `tool_calls: object` | `list[str]` | Reduce a committed tool_calls array to unique, ordered tool names. |
| [projection_service/service.py](projection_service/service.py#L2008) | `ConsoleProjectionService._calls_records` | `state: CallsState` | `list[CallRecord]` | Return every Agent's records in global sequence order. |
| [projection_service/service.py](projection_service/service.py#L2022) | `ConsoleProjectionService._request_messages` | `content: object` | `tuple[list[RequestMessage], int]` | Reduce a request-content preview to capped per-message rows. |
| [projection_service/service.py](projection_service/service.py#L2058) | `ConsoleProjectionService._preview` | `value: object, limit: int` | `ContentPreview \| None` | Cap one content value while reporting its true character count. |
| [projection_service/service.py](projection_service/service.py#L2073) | `ConsoleProjectionService._tool_result_preview` | `value: object` | `ContentPreview \| ToolResultPreview \| None` | Cap a tool result, keeping image counts instead of raw image bytes. |
| [projection_service/service.py](projection_service/service.py#L2086) | `ConsoleProjectionService._tool_calls_content` | `tool_calls: object` | `list[ToolCallContent]` | Reduce committed tool calls to name + capped argument previews. |
| [projection_service/service.py](projection_service/service.py#L2102) | `ConsoleProjectionService._merge_tool_results` | `record: PrimaryCall, tool_calls: object` | `None` | Merge completed tool results into a round row, keyed by call id. |
| [projection_service/service.py](projection_service/service.py#L2123) | `ConsoleProjectionService.context_graph` | `session_id: str, name: str` | `dict[str, object]` | Return the actual GraphContextHandler entity graph projection. |
| [projection_service/service.py](projection_service/service.py#L2159) | `ConsoleProjectionService._persisted_graph_projection` | `session_id: str, name: str` | `ContextGraphProjection` | Decode the committed entity graph for a non-materialised role. |
| [projection_service/service.py](projection_service/service.py#L2193) | `ConsoleProjectionService.compaction_history` | `session_id: Any, name: Any, before: Any, limit: Any` | `Any` | Implement `ConsoleProjectionService.compaction_history`. |
| [projection_service/service.py](projection_service/service.py#L2204) | `ConsoleProjectionService.compaction_record` | `session_id: Any, name: Any, compaction_id: Any` | `Any` | Implement `ConsoleProjectionService.compaction_record`. |
| [projection_service/service.py](projection_service/service.py#L2212) | `ConsoleProjectionService.compaction_input` | `session_id: str, name: str` | `dict[str, object]` | Reconstruct the next compaction request without provider I/O. |
| [projection_service/service.py](projection_service/service.py#L2251) | `ConsoleProjectionService.request_preview` | `session_id: str, name: str, message: str, context_handler: str \| None` | `dict[str, object]` | Compose one possible next Agent request without dispatching it. |
| [projection_service/service.py](projection_service/service.py#L2279) | `ConsoleProjectionService.context_blocks` | `session_id: str, name: str, context_handler: str \| None, fresh: bool` | `dict[str, object]` | Return only the block-order rows of one Agent's next request. |
| [projection_service/service.py](projection_service/service.py#L2333) | `ConsoleProjectionService._run_active` | `session_id: str` | `bool` | Return whether one execution attempt is live for this Session. |
| [projection_service/service.py](projection_service/service.py#L2339) | `ConsoleProjectionService._blocks_cache_key` | `session_id: str, name: str, context_handler: str \| None` | `tuple[str, str, str, str]` | Fingerprint every input that can change one Agent's block rows. |
| [projection_service/service.py](projection_service/service.py#L2357) | `ConsoleProjectionService._plugin_revision` | `None` | `str` | Fingerprint plugin state that can add or drop composed block rows. |
| [projection_service/service.py](projection_service/service.py#L2368) | `ConsoleProjectionService._compose_preview` | `session_id: str, name: str, message: str, context_handler: str \| None, include_request: bool` | `dict[str, object]` | Compose one detached request preview, optionally without its body. |
| [projection_service/service.py](projection_service/service.py#L2513) | `ConsoleProjectionService._saved_context_handler` | `session_id: str` | `str` | Return the context handler id saved in one Session profile. |
| [projection_service/service.py](projection_service/service.py#L2525) | `ConsoleProjectionService._latest_agent_input` | `session_id: str, name: str` | `str` | Read the newest live user input for one Agent from its journal. |
| [projection_service/service.py](projection_service/service.py#L2546) | `ConsoleProjectionService._detached_preview_agent` | `session_id: str, name: str, context_handler: str \| None` | `Any` | Create and hydrate an Agent copy that cannot mutate Session state. |
| [projection_service/service.py](projection_service/service.py#L2577) | `ConsoleProjectionService._agent` | `session_id: str, name: str` | `Any` | Resolve a concrete Agent, allowing unmaterialized persisted roles. |
| [projection_service/service.py](projection_service/service.py#L2588) | `ConsoleProjectionService._context_path` | `session_id: str, name: str` | `Path` | Return the single durable checkpoint path for one valid role. |
| [projection_service/trace_calls.py](projection_service/trace_calls.py#L5) | `add` | `target: Any, source: Any` | `Any` | Implement `add`. |
| [projection_service/trace_calls.py](projection_service/trace_calls.py#L11) | `calls_payload` | `service: Any, store: Any, execution: Any, agent: Any, limit: Any, available: Any` | `Any` | Implement `calls_payload`. |
| [projection_service/trace_calls.py](projection_service/trace_calls.py#L49) | `call_detail` | `service: Any, store: Any, call_id: Any` | `Any` | Implement `call_detail`. |
| [projection_service/types.py](projection_service/types.py#L237) | `CallsPayload.as_wire` | `None` | `dict[str, JsonValue]` | Serialize to the frontend wire shape with identical keys and order. |
| [task_history.py](task_history.py#L51) | `TaskHistoryStore.load` | `None` | `Any` | Implement `TaskHistoryStore.load`. |
| [task_history.py](task_history.py#L60) | `TaskHistoryStore.capture` | `supplier: Any` | `Any` | Implement `TaskHistoryStore.capture`. |
| [tool_provider.py](tool_provider.py#L27) | `ConsoleToolProvider.materialize` | `session: object, policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Build Console Tools authorized for the requested Agent role. |
| [tool_provider.py](tool_provider.py#L54) | `console_tool_registration` | `core: 'AngelusCore'` | `ToolProviderRegistration` | Return Console's complete, single registration with the Tool Registry. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [console_state.py](console_state.py#L33) | `ConsoleDomainError` | `None` | `ValueError` | A safe, user-visible failure caused by a console operation. |
| [console_state.py](console_state.py#L95) | `_ConsoleWriter` | `path: Path` | `object` | Serialize durable writes of one console state file. |
| [console_state.py](console_state.py#L146) | `WorkerBlueprint` | `name: str, system_prompt: str, role: str, origin: str, created_by: str \| None, participation: str` | `object` | Secret-free persisted definition of one reusable worker role. |
| [console_state.py](console_state.py#L157) | `ConnectionBlueprint` | `source: str, target: str` | `object` | One directed dependency in the static Session topology. |
| [console_state.py](console_state.py#L164) | `PlanExecution` | `assignment_ids: tuple[str, ...], active_assignment_id: str, updated_at: str` | `object` | Durable correlation between a plan leaf and TaskBus assignments. |
| [console_state.py](console_state.py#L172) | `PlanItem` | `id: str, title: str, description: str, status: str, priority: str, estimated_minutes: float \| None, subtasks: tuple['PlanItem', ...], execution: PlanExecution \| None` | `object` | One recursively nested Agent-authored task. |
| [console_state.py](console_state.py#L185) | `TaskPlan` | `goal: str, summary: str, tasks: tuple[PlanItem, ...], updated_at: str` | `object` | One complete plan owned by a concrete Agent. |
| [console_state.py](console_state.py#L202) | `ConsoleBlueprint` | `workers: dict[str, WorkerBlueprint], connections: list[ConnectionBlueprint], mappers: dict[str, str], routers: dict[str, list[str]], plans: dict[str, TaskPlan], schema_version: int` | `object` | Complete serializable console state owned by one Session. |
| [console_state.py](console_state.py#L268) | `ConsoleState` | `root: Path` | `object` | Atomically persist one Session's typed topology and task plan. |
| [console_tools.py](console_tools.py#L48) | `ToolPermissionPolicy` | `enabled_categories: frozenset[str], enabled_tools: frozenset[str]` | `object` | Validated effective allowlist for the tools this console provides. |
| [console_tools.py](console_tools.py#L104) | `SessionConsoleTools` | `session: 'Session', permissions: ToolPermissionPolicy, worker_factory: WorkerFactory \| None, agent_name: str, swarm_graph: 'SwarmGraphService \| None', control_agent: AgentControlCallback \| None` | `object` | Build safe plan and dynamic-topology tools for a single Session. |
| [context_provider.py](context_provider.py#L26) | `PlanContextProvider` | `console: ConsoleState, agent_name: str, max_characters: int` | `object` | Project one Agent's durable task plan into every model request. |
| [context_provider.py](context_provider.py#L83) | `PlanContextFactory` | `None` | `object` | Materialize the task-plan source for one Agent. |
| [projection_service/service.py](projection_service/service.py#L70) | `_CallJournalSource` | `execution_id: str, journal: ExecutionJournal` | `object` | Read-only identity adapter; never restores a live execution attempt. |
| [projection_service/service.py](projection_service/service.py#L98) | `ConsoleProjectionService` | `core: 'AngelusCore'` | `object` | Provide `ConsoleProjectionService` behavior. |
| [projection_service/types.py](projection_service/types.py#L42) | `ContentPreview` | `text: str, characters: int, truncated: bool` | `object` | One capped content value that still reports its true character count. |
| [projection_service/types.py](projection_service/types.py#L50) | `ToolResultPreview` | `image_count: int` | `ContentPreview` | A tool-result preview that keeps an image count, never image bytes. |
| [projection_service/types.py](projection_service/types.py#L56) | `RequestMessage` | `role: str, text: str, characters: int, truncated: bool` | `object` | One capped planned request message rendered in the ledger. |
| [projection_service/types.py](projection_service/types.py#L65) | `ToolCallContent` | `name: str, args: ContentPreview \| None` | `object` | One tool call's name plus its capped argument preview. |
| [projection_service/types.py](projection_service/types.py#L72) | `ToolResult` | `call_id: str, name: str, ok: JsonValue, duration_ms: JsonValue, result: ContentPreview \| ToolResultPreview \| None` | `object` | One completed tool result keyed by the originating call id. |
| [projection_service/types.py](projection_service/types.py#L82) | `CallUsage` | `input: int, output: int, total: int, cached: int, reasoning: int` | `object` | Token accounting for one call; every key is always emitted. |
| [projection_service/types.py](projection_service/types.py#L92) | `UsageScope` | `all: CallUsage, primary: CallUsage` | `object` | Token totals for one scope: every call, and the request loop alone. |
| [projection_service/types.py](projection_service/types.py#L106) | `SessionUsageLedger` | `lifetime: UsageScope, run: UsageScope \| None, agents: dict[str, CallUsage]` | `object` | Usage rebuilt from journals, split by scope and by call kind. |
| [projection_service/types.py](projection_service/types.py#L120) | `RequestTool` | `name: str, description: ContentPreview \| None` | `object` | One tool schema offered to the model, with a capped description. |
| [projection_service/types.py](projection_service/types.py#L127) | `BackendInfo` | `name: str \| None, provider: str \| None, model: str \| None` | `object` | The provider identity one request was dispatched to. |
| [projection_service/types.py](projection_service/types.py#L135) | `RequestConfig` | `system_prompt: ContentPreview \| None, message: ContentPreview \| None, tools: list[RequestTool], backend: BackendInfo, temperature: JsonValue, max_tokens: JsonValue` | `object` | Run-invariant request material stored once per Agent. |
| [projection_service/types.py](projection_service/types.py#L146) | `PrimaryCall` | `kind: str, agent: str, round: int, request_id: str \| None, model: str, stream: bool, message_count: int, message_roles: dict[str, int], source_ids: list[str], input_characters: int, estimated_input_tokens: int, input_sha256: str, tool_count: int, tool_schema_hashes: list[str], tool_names: list[str], temperature: JsonValue, max_tokens: JsonValue, usage: CallUsage \| None, model_duration_ms: float \| None, round_duration_ms: float \| None, tool_call_count: int \| None, input_message: ContentPreview \| None, request_messages: list[RequestMessage], request_omitted_messages: int, assistant_content: ContentPreview \| None, reasoning_content: ContentPreview \| None, tool_calls: list[ToolCallContent], tool_results: list[ToolResult], retries: int, attempts: int, timestamp: JsonValue, id: str, sequence: int` | `object` | One real, round-based primary LLM call. |
| [projection_service/types.py](projection_service/types.py#L184) | `InternalCall` | `kind: str, agent: str, internal_kind: str, message: str, usage: CallUsage \| None, timestamp: JsonValue, id: str, sequence: int` | `object` | One hidden internal LLM call (for example context compaction). |
| [projection_service/types.py](projection_service/types.py#L200) | `AgentBucket` | `primary: dict[int, PrimaryCall], internal: list[InternalCall], request: RequestConfig \| None` | `object` | Per-Agent accumulator used while folding the durable journal. |
| [projection_service/types.py](projection_service/types.py#L208) | `CallsState` | `agents: dict[str, AgentBucket], sequence: int, cursor: int` | `object` | Incremental fold state keyed by journal byte cursor. |
| [projection_service/types.py](projection_service/types.py#L216) | `CallsStats` | `total: int, primary: int, internal: int, retries: int, input_tokens: int, usage: CallUsage` | `object` | Aggregate counters across one Agent's execution, before the display limit. |
| [projection_service/types.py](projection_service/types.py#L227) | `CallsPayload` | `agent: str, calls: list[CallRecord], available_tools: list[str], request_config: RequestConfig \| None, stats: CallsStats, has_more: bool, execution_id: str \| None` | `object` | Typed ``/calls`` projection; ``as_wire`` restores the JSON contract. |
| [task_history.py](task_history.py#L10) | `_FileState` | `None` | `object` | Per-path state shared by every store instance for one mirror file. |
| [task_history.py](task_history.py#L44) | `TaskHistoryStore` | `root: Any` | `object` | Provide `TaskHistoryStore` behavior. |
| [tool_provider.py](tool_provider.py#L16) | `ConsoleToolProvider` | `core: 'AngelusCore'` | `object` | Materialize the Session-console plan and topology tools. |

<!-- END GENERATED SYMBOL MAP -->
