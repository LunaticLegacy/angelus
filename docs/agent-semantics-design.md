# Agent semantics contract — 2026-12-17

## Decisions
Agent is a persistent execution identity. Coordinator is a role. participation is
workflow or task; it is independent of origin (blueprint/runtime/unknown).
A task participant remains reusable across executions, with a retained context;
no automatic conversion to a workflow node. Ordinary existing workflow nodes are
not eligible for revive_task. Nested dispatch remains allowed. Direct conversation
never reclaims an old task. All/Coordinator navigation order is preserved.

A creator, dispatcher and report recipient are separate actor IDs. Host-created
workflow nodes use user as actor; library callers without evidence use null.
Unknown old provenance stays unknown; no old-session migration is introduced.
Missing optional facts are read as unknown, not invented or written at read time.

## Contracts and ownership
- Kernel owns Agent identity facts: origin, created_by, participation; task records
  own dispatched_by, execution_id, recipient, reply_to and plan_task_id.
- TaskBus is the live owner of immutable assignments/reports and lifecycle state.
  Each new task gets a fresh ID. Reports remain correlated to that ID.
- Console owns reusable worker definitions including identity. A separate
  versioned task-history JSON is a durable mirror for TaskBus reconstruction;
  no thread or running operation is restored. During startup queued -> cancelled,
  running -> interrupted; no fabricated success/report. Unsupported history
  versions raise without renaming/deleting source files.
- Host snapshots history on task facts, context checkpoints and execution exit.
  Rebuild restores mailbox/history but never populates the ready queue. Deleted
  Agent records remain audit-only. Current topology is snapshot.nodes, never the
  historical assignment index. Store writes are atomic, serialize through a lock.
- RunGraph owns a read model only: explicit node facts plus task records. Ordinary
  state events cannot overwrite provenance. Live nodes replace current topology;
  removed IDs are not recreated from assignments. Historical executions are
  reduced exclusively from their own snapshot/events, never today's blueprint.
- API owns validation/projection. GET .../agents/{agent}/tasks?execution_id=&limit=
  &before= returns newest-first bounded task summaries; detail returns bounded
  work package/report. Limits 1..200, cursor nonnegative, unknown IDs 404.
- Frontend consumes explicit participation/origin/actors, uses unknown when absent,
  and does not infer from parent/dynamic/task_id. Details offer task history and
  distinguish dependency, dispatch and report relations. No backend state in UI.

## Failure and relation rules
Unknown/routing/self report target is rejected before creating a node/task.
Active reporting cycles are rejected. Missing dispatcher is unknown, never copied
from reply_to. Runtime worker creation rollback retains auditable terminal task
records but no current orphan node/control; history save failures must surface.
Task mutation events contain complete bounded task/identity facts for replay.
New runtime snapshots / RunGraph expose schema_version 2. Existing optional-field
records carry unknown values; no branch conversion, schema migration, or data loss.

## Accepted dependency graph
console tools -> application services -> kernel; application services -> console
history store; execution service -> kernel and history store; API -> application
projection; projection -> kernel snapshot types; frontend -> runtime API -> API.
Kernel never imports host/UI/storage paths. History store does not schedule or infer
roles. Each module can be replaced while retaining its typed/JSON contracts.

## Validation (separate review phase)
PASS. No UI/storage or kernel/host reverse edge. Task history mirror does not own
live state. Agent state and task state are distinct. Removed-node reconstruction,
state-only provenance overwrite, initial run attribution and crash normalization
are explicit acceptance cases. Full history is not embedded in repeated prompts.

## Execution plan
AS02: kernel facts/task metadata/snapshot serialization/validation/history restore.
AS03: blueprint fields + host task-history mirror + tools/fact persistence/rebuild.
AS04: canonical RunGraph tasks/replay + isolated history and bounded API.
AS05: explicit identity and task inspector, navigation and editor preservation.
AS06: unit/contracts/rollback/restart and actual Chromium mocked-provider checks.
AS07: scoped INDEX/TASK/tutorial/reviewable diffs; no automatic commits/push.
Files allowed: swarm_module/tools + corresponding tests; console/application/
run_graph/API; frontend components/runtime/app/CSS/locales; tests/scripts/docs/indexes.
Forbidden: real session data, connector secrets, unrelated provider/accounting code.
