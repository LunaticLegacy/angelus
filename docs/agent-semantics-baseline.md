# Agent semantics baseline — 2026-12-17

Authority: Angelus `bfb6355` + preserved local fixes; llmfetcher `92ee7da` + preserved
removal/handoff/identity changes. No real state or provider requests used.

## Actual call chains

- Angelus model-facing entry: `SessionConsoleTools` (`angelus/modules/console_module/console_tools.py`)
  receives `agent_name` as caller → `SwarmGraphService`
  (`angelus/modules/application_module/swarm_graph_service.py`) → `ConsoleState` blueprint
  (`angelus/modules/console_module/console_state.py`, persisted at `session/console/state.json`)
  → `SessionService.create_runtime_worker` (`angelus/modules/application_module/session_service.py`)
  → `AgentSwarm` → `ExecutionGraph` → `TaskBus` (`llmfetcher/swarm_module/`).
- Direct console dispatch/revive: `SessionConsoleTools.dispatch_subagent` /
  `dispatch_subagents` / `revive_agent` → `TaskBus.create_assignment` with explicit
  `dispatched_by` and `execution_id`; worker completion reports through
  `SessionConsoleTools._report_tool` → `ExecutionGraph.report_task` → `TaskBus.submit_report`.
- Rebuild/restart: `SessionService.rebuild_swarm` restores blueprint workers with explicit
  identity (`origin`, `created_by`, `participation`), reattaches report tools to `task`
  participants, then restores `task-history.json` through
  `task_history_service.restore_task_history` → `ExecutionGraph.restore_task_history`
  (queued→cancelled, running→interrupted, no ready queue repopulation).
- Persistence: `session/console/state.json` (reusable worker definitions),
  `session/task-history.json` (atomic TaskBus mirror), and
  `session/executions/<execution_id>/` manifest/journal/checkpoints.
- Projection/API/UI: `ExecutionGraph.view_snapshot` → `RunGraphProjector`
  (`apply_live_snapshot`, `apply_journal_event`, `apply_run_graph_snapshot`) →
  `SwarmGraphService.snapshot` → `angelus/api/session_console.py` (`/graph`, `/agents`,
  `/agents/{agent_id}/tasks`) → `frontend/static/runtime/inspector-api.js` →
  `agent-workspace.js` / `agent-task-history.js` / `agent-identity.js` / `agent-graph-view.js`.
- Independent library entry: `llmfetcher/tools/spawn_tools.py` `create_swarm_tools`
  passes `created_by` / `dispatched_by` into the same kernel semantics. This path is not
  mounted into Angelus.

## Baseline facts and protected behaviors

Dynamic removal keeps TaskBus audit records and removes only current topology/control
state; deleted nodes do not reappear through assignment indexes or late lifecycle
events. `reply_to`, `dispatched_by`, `created_by`, and `participation` are distinct;
missing historical provenance stays `unknown`/`null`. Ordinary workflow nodes are not
eligible for task revival; report targets reject self, unknown, routing, and active
cyclic relationships. Restored history never schedules work or fabricates reports.

Protected: DAG mapping/routing, local stop isolation, direct Agent turns, report
validation, workflow optimistic revision/rollback, canonical context storage,
always-visible navigation search and independent Subagent scrolling, and the
workflow/editor/node-click/Esc interactions.

## Verification commands

```bash
.venv/bin/python -m pytest -q tests/ --disable-warnings --tb=short
node scripts/check-agent-identity.mjs
node scripts/check-frontend-architecture.mjs
cd llmfetcher && ../.venv/bin/python -m pytest -q \
  tests/test_graph_snapshot_roundtrip.py tests/test_graph_save_concurrency.py \
  tests/test_graph_tools.py
```

Latest local results: Angelus full suite 379 passed, 10 skipped, 145 subtests passed;
frontend identity and architecture checks passed; llmfetcher graph subset 7 passed.
Browser acceptance and full crash/rollback matrix remain pending.
