# tests/ — Phase 1 Regression INDEX

Tests deliberately construct isolated temporary state roots. They never require
real API credentials or mutate the repository's `.angelus-state` directory.

| File | Coverage |
|---|---|
| `test_agent_semantics.py` | Explicit Agent identity/participation, task actors, report-target validation, task-history restore, removal projection, dispatch rollback, bounded task API and blueprint identity schema. |
| `test_execution_attempt.py` | Controller stop/force-stop, journal/checkpoint retention, SIGINT and Session-owned executor shutdown. |
| `test_execution_service.py` | Root failure vs local cancellation, isolated selected-Agent stop, durable stopped manifest/journal, and attempt-scoped hook cleanup. |
| `test_workspace_service.py` | Durable workspace creation, restart rehydration, legacy migration and confirmed deletion. |
| `test_system_resource_manager.py` | Windows/macOS/Linux system folder-picker dispatch, cancellation, availability, and path validation. |
| `test_conversation_store.py` | Legacy transcript pagination/projection and root-confined deletion. |
| `test_settings_service.py` | Secret separation, global/Session profile inheritance and coordinator materialization from saved connector state. |
| `test_llm_timeout_retry.py` | Provider-neutral timeout classification, causal-chain recognition, configured retries, and streamed partial-output safety. |
| `test_session_console.py` | Typed console persistence, cycle rejection, controlled plan/topology tools, permission filtering, journal mutation evidence, secret exclusion, and restart-safe persisted Agent context chat projection. |
| `test_lifecycle_event_stream.py` | Lifecycle SSE ordering: a round's live deltas precede the durable record that closes that round, and live frames never carry a durable replay id. |
| `test_paged_context_storage.py` | SQLite context pointer save/load, newest-200 recovery and older-page cursor semantics. |
| `test_external_agent_hub.py` | External Agent definition persistence, protocol adapter base, process-candidate discovery boundaries, and Hub route projections. |
| `test_external_agent_hub_read_only_adapters.py` | Coze, OpenCode, and WorkBuddy typed read-only facade adapter tests. |
| `test_codex_app_server_adapter.py` | Constrained Codex App Server stdio handshake and bounded thread discovery. |
| `test_claude_sdk_adapter.py` | Lazy Claude SDK availability and bounded local session discovery. |
| `test_context_package.py` | Strict portable context-package decoding and historical tool-call containment. |
| `test_capability_migrations.py` | Nested-plan migration, MCP secret/binding isolation, context revisions and cross-Session snapshots. |
| `test_image_attachments.py` | Image store decode/MIME/dimension/animation bounds, symlink-safe confined import, content-integrity and Session HTTP upload/download isolation. |
| `test_image_tool_provider.py` | `view_image` authorization/roles, native `ImageToolResult` reference, confined project import and byte isolation. |
| `test_native_vision_payload.py` | End-to-end native vision payload: real Session attachment store resolver drives real OpenAI/Anthropic handlers into a fake SDK transport, proving wire bytes exist only at dispatch and request snapshots/text-only turns stay byte-free. |
| `test_plugin_manager.py` | Strict plugin manifest discovery, settings/theme lifecycle, namespaced POFP/GZCTF tool publication, and declarative transient-panel action dispatch. |
| `test_tui_state.py` | TUI seam: contract model parsing, `events/combined` frame normalization (kinds, hidden plumbing, ephemeral/graph cursors, control close), message-card expansion, and `AppStore` buffers/LRU/filters/toasts. |
| `test_tui_client.py` | TUI HTTP/SSE transport: `HttpBackendClient` paths/params/bodies against `httpx.MockTransport`, SSE multi-line parsing and closed control frames, error mapping and client ownership. |
| `test_tui_mode.py` | Framework-free Vim modal controller: Normal/Insert/Visual/Command/Search/Overlay transitions, counts, `gg`/`G`, `[`/`]` tab navigation, `Ctrl+w`, search next/prev, prefix cancellation and no-leader/Space handling. |
| `test_tui_approval_state.py` | MCP approval protocol/state seam: `mcp_approval_requested` / `resolved` normalization, queue scoping per execution, stale-event handling, session switching, duplicate suppression and removal. |
| `test_tui_approval_widget.py` | Approval overlay and helpers: remaining-time calculation, sampling/elicitation field rendering, decision payloads, queue navigation, allow/remember/reject actions, failure retry, Chinese/IME field editing and Esc behavior. |
| `test_tui_cli.py` | `angelus tui` CLI: parser flags, attach vs nonblocking embedded host (`startup_hint` + fatal host error), lazy `AngelusCore`, missing-extra hint, cleanup, and `tui` optional dependency metadata. |
| `test_tui_app.py` | TUI Textual workbench driven through `run_test`: command registry/groups, persistent bottom command line (completion/history/IME/focus restore), modal insert/escape and Visual/yank, layout, session rail, async bootstrap/retry/status, stale-switch guards, chat hydration/filter/follow and Activity toggles (`[`/`]`, `:events`/`:chat`), live chat notices vs. Activity-only tool events, composer send/steer and multiline input, Ctrl+C stop and `:force-stop` confirmation, help/new-session modals, approval event auto-open and HTTP resolution, responsive classes and status polling. |
| `test_session_archive.py` | Native `.angelus-session` export manifest/checksums/redaction/SQLite snapshots, external-workspace omission, preview read-only, free/conflicting ID import with reference and run-graph hash rewriting, rollback, ZIP safety/limits and HTTP status contract. |

Run from repository root:

```bash
python -m pytest tests -v          # canonical CI runner (unittest- and pytest-style)
python -m unittest discover -s tests
node --check frontend/static/app.js
```

> 测试约定：`tests/` 同时接受 unittest 风格（`unittest.TestCase`，被 `unittest discover` 与
> `pytest` 共同收集）与 pytest 风格（模块级 `def test_*` + fixture）。注意 **pytest 风格文件
> 不会被 `unittest discover` 收集**，因此 CI 以 `python -m pytest tests -v` 为准；若只跑
> `unittest discover` 会出现静默漏测。新增测试优先使用 `unittest.TestCase`，以便两种入口都能执行。

## Model discovery and connection probes

[test_model_discovery.py](test_model_discovery.py) covers endpoint resolution,
OpenAI/Anthropic/DeepSeek authentication, cursor pagination, model normalization,
empty/malformed responses, safe HTTP errors and timeouts. HTTP tests verify saved
key reuse, explicit credentials for changed origins, draft non-persistence,
connection probes and upstream error redaction. All provider I/O is mocked.

Targeted backend checks:

```bash
python -m pytest -q tests/test_model_discovery.py tests/test_connector_api.py
```

Frontend model/Chromium acceptance checks are indexed under
[scripts/INDEX.md](../scripts/INDEX.md). Cache IR v2 is not implemented; its
[acceptance matrix](../.modular/cache-accounting-design.md) describes planned tests,
not already passing coverage.

## Workflow editor regression

[test_workflow_editor.py](test_workflow_editor.py) covers durable configuration
reads, content-hash revisions, If-Match conflicts, complete-draft validation,
Mapper/Router default vs empty reset, all active lifecycle locks, rollback,
context retention, historical graph isolation, start/commit exclusion and actual
worker construction using fake endpoint configuration without model requests.
Related swarm graph concurrency, single-gateway, console and executor suites
remain part of the regression scope. Ten obsolete frontend tests in
`test_session_console.py` retain their existing skip marker; the new UI has a real
Chromium check instead.

## Durable call-ledger regression

`test_call_ledger_replay.py` covers identical primary/internal/config/content replay
before and after restart; real completed attempt replay; read-only repeat queries;
live-attempt precedence and explicit historical reads; newest manifest selection;
empty/missing journals, Agent filtering and display-window stats; incremental
journal updates; path/symlink confinement and mounted API identity/error behavior.
It uses temporary state only and guards against model-start/recovery calls.

## Canonical SQLite compaction regression

`test_durable_compaction.py` verifies same-database summary/archive/head commits,
multiple summary histories, failed parsing/raw replies, observable dispatcher
retries, required-observation failure before I/O, rollback and CAS conflicts,
stale JSON and initial publication failures, Graph restoration, mounted history
API after restart, owner-only interruption coordination, idempotent notifications
and cancellation. All use temporary state and scripted model handlers.

`test_paged_context_storage.py` now distinguishes complete runtime active-context
restoration from the unchanged maximum-200-record projection page. Full active
messages are recovered for model continuity; archive history still stays out of
the runtime prompt.

test_all_agent_history.py verifies 20-per-Agent overview, dynamic persisted workers,
message identity and the independent 200-entry single-Agent history cursor.


Trace v2: test_trace_store.py covers dedup, stable IDs, request-prefix nodes and counts, scalar metadata,
transactional errors, stream byte/CAS/seal invariants, restart prefixes, real-Agent fake-model tools and failed commits.
trace_fixtures.py builds fresh SQLite facts; obsolete file-rotation/per-delta NDJSON assertions
were replaced by normalized call/detail, sequence pagination and isolated batch tests.

test_session_materialization.py：新会话无默认连接器的显式启动、静态 worker 连接器一致性、缓存空图修复、构建失败重试，以及通过 HTTP 对 coordinator/全部执行的真实 Agent/Swarm＋假模型冒烟；要求存在调用正文和 trace 证据。

test_projects_persistence.py覆盖项目创建/重命名/归档/删除约束、新会话默认未分组与唯一会话归属、运行中会话拒绝移动并清理项目笔记固定、导航置顶幂等/排序/删除清理、v1目录兼容读取，以及项目/会话/置顶 HTTP路由与404/409/422映射。

test_project_isolation.py：旧跨会话 grants不能越项目读取记忆/附件/handoff；隐式搜索只扫同项目；同项目仍需 grant；未归属会话只匹配自身；附件 relative_path穿越、绝对路径、符号链接与非法 SHA-256 digest被拒绝，合法附件仍可复制。

test_project_notes.py：Project笔记 scope在同项目会话间共享、跨项目读取被拒绝；未归属 legacy会话不可用；note工具不接受调用方 project_id；Global笔记需项目组 read/write显式授权且与索引开关、正文固定独立；四层 NoteIndexPolicy继承、/api/projects/{id}/note-index与 /api/sessions/{id}/note-index投影。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [test_agent_control.py](test_agent_control.py#L13) | `AgentControlTests.test_targeted_steer_and_stop_do_not_affect_other_agents` | `None` | `None` | Deliver commands only to the selected Agent control view. |
| [test_agent_control.py](test_agent_control.py#L30) | `AgentControlTests.test_all_scope_broadcasts_and_stops_every_agent` | `None` | `None` | Broadcast steering and global stop to every active Agent view. |
| [test_agent_control.py](test_agent_control.py#L44) | `AgentControlTests.test_all_scope_steer_does_not_reach_agents_created_later` | `None` | `None` | An ALL steer snapshots live Agent views at submission time. |
| [test_agent_control.py](test_agent_control.py#L57) | `AgentControlTests.test_targeted_force_stop_cancels_only_target_resources` | `None` | `None` | Invoke only the selected Agent's registered resource canceller. |
| [test_agent_control.py](test_agent_control.py#L75) | `AgentControlTests.test_effective_stop_request_prefers_force_across_scopes` | `None` | `None` | Expose the force request required by LLMFetcher cancellation checks. |
| [test_agent_control.py](test_agent_control.py#L88) | `AgentControlTests.test_local_stop_terminates_worker_without_cancelling_running_sibling` | `None` | `None` | Exercise actual graph scheduling with two concurrent control views. |
| [test_agent_defaults.py](test_agent_defaults.py#L16) | `AgentDefaultTests.test_agents_stream_by_default` | `None` | `None` | The factory opts every Session-created Agent into streaming. |
| [test_agent_semantics.py](test_agent_semantics.py#L36) | `_Agent.add_hook` | `hook: object` | `None` | Implement `_Agent.add_hook`. |
| [test_agent_semantics.py](test_agent_semantics.py#L47) | `_Execution.snapshot` | `None` | `SimpleNamespace` | Implement `_Execution.snapshot`. |
| [test_agent_semantics.py](test_agent_semantics.py#L52) | `AgentIdentityAndTaskFactsTests._graph` | `None` | `tuple[ExecutionGraph, _Agent]` | Implement `AgentIdentityAndTaskFactsTests._graph`. |
| [test_agent_semantics.py](test_agent_semantics.py#L62) | `AgentIdentityAndTaskFactsTests.test_dispatch_records_separate_identity_and_task_actors` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_dispatch_records_separate_identity_and_task_actors`. |
| [test_agent_semantics.py](test_agent_semantics.py#L86) | `AgentIdentityAndTaskFactsTests.test_dynamic_add_without_task_keeps_workflow_participation` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_dynamic_add_without_task_keeps_workflow_participation`. |
| [test_agent_semantics.py](test_agent_semantics.py#L96) | `AgentIdentityAndTaskFactsTests.test_dispatcher_and_report_recipient_are_independent_actors` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_dispatcher_and_report_recipient_are_independent_actors`. |
| [test_agent_semantics.py](test_agent_semantics.py#L117) | `AgentIdentityAndTaskFactsTests.test_redispatch_keeps_history_and_rejects_active_report_cycles` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_redispatch_keeps_history_and_rejects_active_report_cycles`. |
| [test_agent_semantics.py](test_agent_semantics.py#L175) | `AgentIdentityAndTaskFactsTests.test_report_target_rejects_unknown_self_and_routing_targets` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_report_target_rejects_unknown_self_and_routing_targets`. |
| [test_agent_semantics.py](test_agent_semantics.py#L189) | `AgentIdentityAndTaskFactsTests.test_rollback_task_closes_queued_task_without_report` | `None` | `None` | Implement `AgentIdentityAndTaskFactsTests.test_rollback_task_closes_queued_task_without_report`. |
| [test_agent_semantics.py](test_agent_semantics.py#L207) | `TaskHistoryRestoreTests.test_store_round_trip_and_version_rejection_preserves_file` | `None` | `None` | Implement `TaskHistoryRestoreTests.test_store_round_trip_and_version_rejection_preserves_file`. |
| [test_agent_semantics.py](test_agent_semantics.py#L223) | `TaskHistoryRestoreTests.test_restore_normalizes_unfinished_tasks_and_does_not_schedule` | `None` | `None` | Implement `TaskHistoryRestoreTests.test_restore_normalizes_unfinished_tasks_and_does_not_schedule`. |
| [test_agent_semantics.py](test_agent_semantics.py#L268) | `ProjectionRemovalTests.test_live_snapshot_removal_is_audit_only_and_late_event_stays_gone` | `None` | `None` | Implement `ProjectionRemovalTests.test_live_snapshot_removal_is_audit_only_and_late_event_stays_gone`. |
| [test_agent_semantics.py](test_agent_semantics.py#L305) | `ProjectionRemovalTests.test_live_snapshot_reappearance_clears_removed_marker` | `None` | `None` | Implement `ProjectionRemovalTests.test_live_snapshot_reappearance_clears_removed_marker`. |
| [test_agent_semantics.py](test_agent_semantics.py#L324) | `IdentityJournalRestartTests.test_identity_event_restores_workflow_and_task_facts` | `None` | `None` | Implement `IdentityJournalRestartTests.test_identity_event_restores_workflow_and_task_facts`. |
| [test_agent_semantics.py](test_agent_semantics.py#L359) | `IdentityJournalRestartTests.test_execution_start_journals_identity_and_restart_projection_keeps_it` | `None` | `None` | Implement `IdentityJournalRestartTests.test_execution_start_journals_identity_and_restart_projection_keeps_it`. |
| [test_agent_semantics.py](test_agent_semantics.py#L427) | `DispatchRollbackAndApiTests._core` | `root: Path` | `tuple[AngelusCore, AgentSwarm]` | Implement `DispatchRollbackAndApiTests._core`. |
| [test_agent_semantics.py](test_agent_semantics.py#L441) | `DispatchRollbackAndApiTests.test_dispatch_failure_marks_task_terminal_and_removes_orphan` | `None` | `None` | Implement `DispatchRollbackAndApiTests.test_dispatch_failure_marks_task_terminal_and_removes_orphan`. |
| [test_agent_semantics.py](test_agent_semantics.py#L479) | `DispatchRollbackAndApiTests.test_task_api_lists_history_bounds_detail_and_rejects_unknown_agent` | `None` | `None` | Implement `DispatchRollbackAndApiTests.test_task_api_lists_history_bounds_detail_and_rejects_unknown_agent`. |
| [test_agent_semantics.py](test_agent_semantics.py#L528) | `DispatchRollbackAndApiTests.test_bounded_task_record_preserves_small_values` | `None` | `None` | Implement `DispatchRollbackAndApiTests.test_bounded_task_record_preserves_small_values`. |
| [test_agent_semantics.py](test_agent_semantics.py#L537) | `DispatchRollbackAndApiTests.test_blueprint_round_trip_and_invalid_identity_fields` | `None` | `None` | Implement `DispatchRollbackAndApiTests.test_blueprint_round_trip_and_invalid_identity_fields`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L12) | `Agent.add_hook` | `hook: Any` | `Any` | Implement `Agent.add_hook`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L15) | `AgentSemanticsTests.graph` | `None` | `Any` | Implement `AgentSemanticsTests.graph`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L21) | `AgentSemanticsTests.test_creation_dispatch_report_are_independent_and_state_cannot_overwrite` | `None` | `Any` | Implement `AgentSemanticsTests.test_creation_dispatch_report_are_independent_and_state_cannot_overwrite`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L35) | `AgentSemanticsTests.test_deleted_node_not_resurrected_by_task_audit` | `None` | `Any` | Implement `AgentSemanticsTests.test_deleted_node_not_resurrected_by_task_audit`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L44) | `AgentSemanticsTests.test_atomic_history_restore_never_queues_old_work_and_retains_origin` | `None` | `Any` | Implement `AgentSemanticsTests.test_atomic_history_restore_never_queues_old_work_and_retains_origin`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L62) | `AgentSemanticsTests.test_runtime_workflow_node_is_not_task_participant` | `None` | `Any` | Implement `AgentSemanticsTests.test_runtime_workflow_node_is_not_task_participant`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L70) | `AgentSemanticsTests.test_invalid_targets_leave_no_node_or_assignment` | `None` | `Any` | Implement `AgentSemanticsTests.test_invalid_targets_leave_no_node_or_assignment`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L79) | `AgentSemanticsTests.test_task_api_pages_details_and_restores_without_running` | `None` | `Any` | Implement `AgentSemanticsTests.test_task_api_pages_details_and_restores_without_running`. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L115) | `AgentSemanticsTests.test_fresh_core_rebuild_restores_task_identity_and_history_without_running` | `None` | `Any` | Implement `AgentSemanticsTests.test_fresh_core_rebuild_restores_task_identity_and_history_without_running`. |
| [test_all_agent_history.py](test_all_agent_history.py#L9) | `AllAgentHistoryTests.test_overview_keeps_twenty_per_agent_and_single_view_keeps_two_hundred` | `None` | `Any` | Implement `AllAgentHistoryTests.test_overview_keeps_twenty_per_agent_and_single_view_keeps_two_hundred`. |
| [test_api_error_reporting.py](test_api_error_reporting.py#L22) | `ApiErrorReportingTests.test_unhandled_exception_returns_json_detail_and_logs_traceback` | `None` | `None` | The answer names the exception; the state root keeps the traceback. |
| [test_api_error_reporting.py](test_api_error_reporting.py#L42) | `ApiErrorReportingTests.test_a_successful_response_is_untouched` | `None` | `None` | The handler must not disturb ordinary routes. |
| [test_attachment_locations.py](test_attachment_locations.py#L22) | `image_bytes` | `None` | `bytes` | Implement `image_bytes`. |
| [test_attachment_locations.py](test_attachment_locations.py#L28) | `client_for` | `workspace: SimpleNamespace` | `tuple[TestClient, SimpleNamespace]` | Implement `client_for`. |
| [test_attachment_locations.py](test_attachment_locations.py#L39) | `AttachmentLocationTests.test_images_are_stored_under_the_session_pics_directory` | `None` | `None` | Implement `AttachmentLocationTests.test_images_are_stored_under_the_session_pics_directory`. |
| [test_attachment_locations.py](test_attachment_locations.py#L54) | `AttachmentLocationTests.test_artifacts_are_stored_inside_the_project_workspace` | `None` | `None` | Implement `AttachmentLocationTests.test_artifacts_are_stored_inside_the_project_workspace`. |
| [test_attachment_locations.py](test_attachment_locations.py#L78) | `AttachmentLocationTests.test_upload_rejects_a_session_without_a_project_directory` | `None` | `None` | Implement `AttachmentLocationTests.test_upload_rejects_a_session_without_a_project_directory`. |
| [test_attachment_locations.py](test_attachment_locations.py#L90) | `AttachmentLocationTests.test_artifact_names_cannot_escape_their_hash_directory` | `None` | `None` | Implement `AttachmentLocationTests.test_artifact_names_cannot_escape_their_hash_directory`. |
| [test_attachments_concurrency.py](test_attachments_concurrency.py#L27) | `ArtifactManifestConcurrencyTests.test_concurrent_uploads_keep_every_manifest_entry` | `None` | `None` | Eight parallel uploads leave eight entries and eight blobs. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L22) | `CallLedgerReplayTests.setUp` | `None` | `Any` | Implement `CallLedgerReplayTests.setUp`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L31) | `CallLedgerReplayTests.tearDown` | `None` | `Any` | Implement `CallLedgerReplayTests.tearDown`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L34) | `CallLedgerReplayTests.persisted` | `identity: Any, started: Any, agent: Any` | `Any` | Implement `CallLedgerReplayTests.persisted`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L47) | `CallLedgerReplayTests.fingerprint` | `None` | `Any` | Implement `CallLedgerReplayTests.fingerprint`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L51) | `CallLedgerReplayTests.test_restart_replays_identical_records_and_config_without_writes` | `None` | `Any` | Implement `CallLedgerReplayTests.test_restart_replays_identical_records_and_config_without_writes`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L72) | `CallLedgerReplayTests.test_actual_live_attempt_survives_repeat_reads_then_replays_after_restart` | `None` | `Any` | Implement `CallLedgerReplayTests.test_actual_live_attempt_survives_repeat_reads_then_replays_after_restart`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L86) | `CallLedgerReplayTests.test_newest_manifest_not_directory_name_selects_default` | `None` | `Any` | Implement `CallLedgerReplayTests.test_newest_manifest_not_directory_name_selects_default`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L92) | `CallLedgerReplayTests.test_live_attempt_takes_precedence_and_explicit_history_does_not_replace_it` | `None` | `Any` | Implement `CallLedgerReplayTests.test_live_attempt_takes_precedence_and_explicit_history_does_not_replace_it`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L101) | `CallLedgerReplayTests.test_missing_execution_is_empty_without_creating_files` | `None` | `Any` | Implement `CallLedgerReplayTests.test_missing_execution_is_empty_without_creating_files`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L108) | `CallLedgerReplayTests.test_selected_attempt_without_journal_is_honest_empty` | `None` | `Any` | Implement `CallLedgerReplayTests.test_selected_attempt_without_journal_is_honest_empty`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L116) | `CallLedgerReplayTests.test_agent_filter_and_window_stats_remain_intact` | `None` | `Any` | Implement `CallLedgerReplayTests.test_agent_filter_and_window_stats_remain_intact`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L129) | `CallLedgerReplayTests.test_replayed_cache_observes_appended_events` | `None` | `Any` | Implement `CallLedgerReplayTests.test_replayed_cache_observes_appended_events`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L135) | `CallLedgerReplayTests.test_invalid_and_cross_directory_execution_ids_are_rejected` | `None` | `Any` | Implement `CallLedgerReplayTests.test_invalid_and_cross_directory_execution_ids_are_rejected`. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L149) | `CallLedgerReplayTests.test_api_defaults_replays_and_honors_execution_query` | `None` | `Any` | Implement `CallLedgerReplayTests.test_api_defaults_replays_and_honors_execution_query`. |
| [test_capability_migrations.py](test_capability_migrations.py#L21) | `CapabilityMigrationTests.test_nested_plan_is_atomic_and_derives_parent_status` | `None` | `None` | Implement `CapabilityMigrationTests.test_nested_plan_is_atomic_and_derives_parent_status`. |
| [test_capability_migrations.py](test_capability_migrations.py#L42) | `CapabilityMigrationTests.test_flat_schema_one_plan_is_migrated_to_coordinator` | `None` | `None` | Implement `CapabilityMigrationTests.test_flat_schema_one_plan_is_migrated_to_coordinator`. |
| [test_capability_migrations.py](test_capability_migrations.py#L48) | `CapabilityMigrationTests.test_context_edit_requires_revision_and_restore_is_forward_only` | `None` | `None` | Implement `CapabilityMigrationTests.test_context_edit_requires_revision_and_restore_is_forward_only`. |
| [test_capability_migrations.py](test_capability_migrations.py#L63) | `CapabilityMigrationTests.test_mcp_secrets_are_not_in_catalog_and_bindings_resolve_by_role` | `None` | `None` | Implement `CapabilityMigrationTests.test_mcp_secrets_are_not_in_catalog_and_bindings_resolve_by_role`. |
| [test_capability_migrations.py](test_capability_migrations.py#L74) | `CapabilityMigrationTests.test_restored_tools_are_registered_and_enabled_by_default` | `None` | `None` | Implement `CapabilityMigrationTests.test_restored_tools_are_registered_and_enabled_by_default`. |
| [test_capability_migrations.py](test_capability_migrations.py#L85) | `CapabilityMigrationTests.test_session_snapshot_reads_current_sqlite_context` | `None` | `None` | Implement `CapabilityMigrationTests.test_session_snapshot_reads_current_sqlite_context`. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L30) | `FakeClaudeDiscovery.availability` | `None` | `ClaudeSdkAvailability` | Report configured local SDK availability. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L38) | `FakeClaudeDiscovery.list_sessions` | `limit: int` | `tuple[ClaudeSdkSessionRecord, ...]` | Return bounded fake session records without executing an Agent. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L53) | `ClaudeSdkAdapterTests.test_unavailable_sdk_reports_safe_health_and_no_sessions` | `None` | `None` | Missing SDK state returns unavailable without any dispatch attempt. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L64) | `ClaudeSdkAdapterTests.test_available_sdk_maps_bounded_session_summaries` | `None` | `None` | Available facade maps SDK records into external session summaries. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L86) | `ClaudeSdkAdapterTests.test_capability_is_read_only_session_discovery` | `None` | `None` | Capability list contains no run, resume, or dispatch declaration. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L98) | `ClaudeSdkAdapterTests.test_context_operations_report_explicit_unsupported_boundary` | `None` | `None` | Transcript operations fail instead of pretending Claude data is empty. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L62) | `FakeCodexTransport.request` | `method: str, params: Mapping[str, object]` | `Mapping[str, object]` | Capture a request and return the configured deterministic result. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L84) | `FakeCodexTransport.notify` | `method: str, params: Mapping[str, object]` | `None` | Capture one notification. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L96) | `FakeCodexTransport.close` | `None` | `None` | Record that the adapter released the fake connection. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L108) | `CodexAppServerAdapterTests.test_health_performs_required_handshake_and_closes_connection` | `None` | `None` | Health sends initialize then initialized without starting a thread. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L125) | `CodexAppServerAdapterTests.test_capabilities_are_hidden_when_handshake_is_unavailable` | `None` | `None` | Unavailable Codex does not advertise inspection capabilities. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L136) | `CodexAppServerAdapterTests.test_discover_sessions_maps_thread_list_without_resuming_threads` | `None` | `None` | Thread summaries map to Hub sessions after the required handshake. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L160) | `CodexAppServerAdapterTests.test_non_stdio_endpoint_is_explicitly_unavailable` | `None` | `None` | The first adapter release does not open experimental remote transports. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L174) | `CodexAppServerAdapterTests.test_read_context_uses_thread_read_without_resuming` | `None` | `None` | Read text items through the documented non-resuming thread endpoint. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L187) | `_definition` | `None` | `ExternalAgentDefinition` | Create the supported local Codex declaration shared by tests. |
| [test_compaction_stream.py](test_compaction_stream.py#L32) | `_NoopCompactor.fetch_stream` | `**_kwargs: object` | `Any` | Yield nothing; a real compactor call must not happen here. |
| [test_compaction_stream.py](test_compaction_stream.py#L37) | `_collect` | `response: object` | `str` | Drain a streaming response body into one decoded string. |
| [test_compaction_stream.py](test_compaction_stream.py#L45) | `_frames` | `response: object` | `list[dict]` | Parse a drained NDJSON body into its stage records. |
| [test_compaction_stream.py](test_compaction_stream.py#L51) | `_summary` | `*chunks: str` | `list[str]` | Wrap scripted summary text in the envelope the compaction model emits. |
| [test_compaction_stream.py](test_compaction_stream.py#L69) | `_StubCompactService.compact` | `session_id: str, agent_name: str, on_event: Any, on_delta: Any` | `Any` | Replay the scripted chunks through the caller's hooks. |
| [test_compaction_stream.py](test_compaction_stream.py#L83) | `_request` | `core: object` | `SimpleNamespace` | Build the minimal request façade the route's ``_core`` lookup needs. |
| [test_compaction_stream.py](test_compaction_stream.py#L91) | `CompactionStreamTests._run` | `service: _StubCompactService` | `list[dict]` | Implement `CompactionStreamTests._run`. |
| [test_compaction_stream.py](test_compaction_stream.py#L99) | `CompactionStreamTests.test_streamed_chunks_survive_as_delta_frames` | `None` | `None` | Every compactor chunk reaches the wire in order. |
| [test_compaction_stream.py](test_compaction_stream.py#L112) | `CompactionStreamTests.test_only_delta_events_become_delta_frames` | `None` | `None` | A started/success event must not masquerade as a streamed chunk. |
| [test_compaction_stream.py](test_compaction_stream.py#L120) | `CompactionStreamTests.test_the_terminal_frame_reports_the_summary_accounting` | `None` | `None` | The done frame keeps the archive/abstract counts the card shows. |
| [test_compaction_stream.py](test_compaction_stream.py#L131) | `CompactionStreamTests.test_a_failed_compaction_reports_the_error_frame` | `None` | `None` | A failing compaction ends with the error frame, never a done frame. |
| [test_compaction_stream.py](test_compaction_stream.py#L158) | `_ObservingAgent.compact_context` | `control: object` | `bool` | Publish one streamed chunk to whichever hook is installed. |
| [test_compaction_stream.py](test_compaction_stream.py#L168) | `_session` | `agent: _ObservingAgent` | `SimpleNamespace` | Build the session façade ``SessionService.compact`` reaches into. |
| [test_compaction_stream.py](test_compaction_stream.py#L182) | `CompactionHookBorrowTests._recorder` | `seen: list[tuple[str, str, dict]]` | `Any` | Adapt the hook contract ``(event_type, message, data)`` onto a list. |
| [test_compaction_stream.py](test_compaction_stream.py#L186) | `CompactionHookBorrowTests._compact` | `agent: _ObservingAgent, seen: list[tuple[str, str, dict]]` | `Any` | Run one explicit compaction against a stubbed coordinator factory. |
| [test_compaction_stream.py](test_compaction_stream.py#L202) | `CompactionHookBorrowTests.test_the_hook_receives_the_streamed_chunk` | `None` | `None` | The borrowed hook sees what the compactor published. |
| [test_compaction_stream.py](test_compaction_stream.py#L211) | `CompactionHookBorrowTests.test_the_borrowed_hook_chains_the_installed_hook` | `None` | `None` | An already-installed hook keeps receiving every event. |
| [test_compaction_stream.py](test_compaction_stream.py#L223) | `CompactionHookBorrowTests.test_the_installed_hook_is_restored_afterwards` | `None` | `None` | A borrowed hook cannot outlive the call that asked for it. |
| [test_compaction_stream.py](test_compaction_stream.py#L233) | `CompactionHookBorrowTests.test_a_failing_compaction_still_restores_the_installed_hook` | `None` | `None` | A raised compaction must not leave the borrowed hook attached. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L19) | `FakeBackend.screenshot` | `None` | `Any` | Implement `FakeBackend.screenshot`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L24) | `FakeBackend.screen_size` | `None` | `Any` | Implement `FakeBackend.screen_size`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L27) | `FakeBackend.click` | `x: Any, y: Any, button: Any` | `Any` | Implement `FakeBackend.click`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L28) | `FakeBackend.double_click` | `x: Any, y: Any, button: Any` | `Any` | Implement `FakeBackend.double_click`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L29) | `FakeBackend.type_text` | `text: Any` | `Any` | Implement `FakeBackend.type_text`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L30) | `FakeBackend.press_key` | `key: Any` | `Any` | Implement `FakeBackend.press_key`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L31) | `FakeBackend.scroll` | `dx: Any, dy: Any` | `Any` | Implement `FakeBackend.scroll`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L35) | `ComputerUseProviderTests.setUp` | `None` | `Any` | Implement `ComputerUseProviderTests.setUp`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L45) | `ComputerUseProviderTests.tearDown` | `None` | `Any` | Implement `ComputerUseProviderTests.tearDown`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L48) | `ComputerUseProviderTests.test_requires_explicit_permission` | `None` | `Any` | Implement `ComputerUseProviderTests.test_requires_explicit_permission`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L51) | `ComputerUseProviderTests.test_screenshot_is_stored_as_native_image_result` | `None` | `Any` | Implement `ComputerUseProviderTests.test_screenshot_is_stored_as_native_image_result`. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L57) | `ComputerUseProviderTests.test_actions_are_dispatched_and_coordinates_are_checked` | `None` | `Any` | Implement `ComputerUseProviderTests.test_actions_are_dispatched_and_coordinates_are_checked`. |
| [test_connector_api.py](test_connector_api.py#L17) | `ConnectorApiSchemaTests.test_connector_routes_serialize_the_typed_view_without_secrets` | `None` | `None` | Implement `ConnectorApiSchemaTests.test_connector_routes_serialize_the_typed_view_without_secrets`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L23) | `ConsoleBlueprintRoundTripTests.test_round_trip_preserves_every_written_field` | `None` | `None` | Implement `ConsoleBlueprintRoundTripTests.test_round_trip_preserves_every_written_field`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L64) | `ConsoleBlueprintRoundTripTests.test_role_survives_a_real_disk_round_trip` | `None` | `None` | Implement `ConsoleBlueprintRoundTripTests.test_role_survives_a_real_disk_round_trip`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L80) | `ConsoleBlueprintRoundTripTests.test_legacy_v1_flat_plan_keeps_its_owner` | `None` | `None` | Implement `ConsoleBlueprintRoundTripTests.test_legacy_v1_flat_plan_keeps_its_owner`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L104) | `ConsoleBlueprintRejectionTests.test_unknown_top_level_field_is_rejected` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_unknown_top_level_field_is_rejected`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L108) | `ConsoleBlueprintRejectionTests.test_unsupported_schema_version_is_rejected` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_unsupported_schema_version_is_rejected`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L112) | `ConsoleBlueprintRejectionTests.test_worker_name_must_match_its_key` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_worker_name_must_match_its_key`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L118) | `ConsoleBlueprintRejectionTests.test_unknown_worker_field_is_rejected` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_unknown_worker_field_is_rejected`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L124) | `ConsoleBlueprintRejectionTests.test_unsupported_task_status_is_rejected` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_unsupported_task_status_is_rejected`. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L137) | `ConsoleBlueprintRejectionTests.test_corrupt_document_isolated_before_raising` | `None` | `None` | Implement `ConsoleBlueprintRejectionTests.test_corrupt_document_isolated_before_raising`. |
| [test_console_state_transaction.py](test_console_state_transaction.py#L13) | `ConsoleStateTransactionTests.test_transaction_blocks_a_concurrent_worker_add` | `None` | `None` | Implement `ConsoleStateTransactionTests.test_transaction_blocks_a_concurrent_worker_add`. |
| [test_context_archive_page.py](test_context_archive_page.py#L13) | `ContextArchivePageTests.test_archive_projection_pages_only_archived_rows` | `None` | `None` | Implement `ContextArchivePageTests.test_archive_projection_pages_only_archived_rows`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L30) | `_linear` | `None` | `SimpleNamespace` | Implement `_linear`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L81) | `_agent` | `directory: str, linear: SimpleNamespace \| None` | `SimpleNamespace` | Implement `_agent`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L91) | `ContextArchiveToolsTests.test_search_archive_returns_ranked_dataclass_evidence` | `None` | `None` | Implement `ContextArchiveToolsTests.test_search_archive_returns_ranked_dataclass_evidence`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L104) | `ContextArchiveToolsTests.test_search_archive_rejects_empty_query_and_clamps_limit` | `None` | `None` | Implement `ContextArchiveToolsTests.test_search_archive_rejects_empty_query_and_clamps_limit`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L112) | `ContextArchiveToolsTests.test_read_archive_returns_full_record_by_timeline` | `None` | `None` | Implement `ContextArchiveToolsTests.test_read_archive_returns_full_record_by_timeline`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L121) | `ContextArchiveToolsTests.test_read_archive_rejects_unknown_timeline` | `None` | `None` | Implement `ContextArchiveToolsTests.test_read_archive_rejects_unknown_timeline`. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L126) | `ContextArchiveToolsTests.test_materialized_archive_tools_serialize_dataclass_results` | `None` | `None` | Implement `ContextArchiveToolsTests.test_materialized_archive_tools_serialize_dataclass_results`. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L38) | `_Swarm.get_agent` | `name: str` | `object \| None` | Implement `_Swarm.get_agent`. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L46) | `_Sessions.get` | `session_id: str` | `object` | Implement `_Sessions.get`. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L54) | `_Workspaces.get` | `session_id: str` | `object` | Implement `_Workspaces.get`. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L64) | `_service` | `handler: object \| None, state_path: Path` | `ConsoleProjectionService` | Implement `_service`. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L70) | `ContextGraphProjectionTests.test_linear_handler_reports_an_empty_projection` | `None` | `None` | A handler without an entity graph answers empty instead of raising. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L80) | `ContextGraphProjectionTests.test_console_context_graph_survives_a_linear_agent` | `None` | `None` | The route that used to read ``handler.store`` now projects any handler. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L94) | `ContextGraphProjectionTests.test_graph_handler_projects_nodes_edges_and_staleness` | `None` | `None` | The graph handler maps its store without leaking embeddings. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L113) | `ContextGraphProjectionTests.test_persisted_generation_decodes_into_the_same_projection` | `None` | `None` | A role that cannot be materialised reads the committed companion. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L40) | `_StubFetcher.default_backend_config` | `None` | `LLMBackendConfig` | Report the first configured backend, as the real fetcher would. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L45) | `_backend` | `None` | `LLMBackendConfig` | Return one backend configuration for the stubbed fetcher. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L53) | `ContextHandlerSelectionTests.test_profile_defaults_to_the_registry_default` | `None` | `None` | An unconfigured profile keeps today's handler. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L60) | `ContextHandlerSelectionTests.test_profile_round_trips_a_selected_handler` | `None` | `None` | A saved choice survives a reload of the settings document. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L69) | `ContextHandlerSelectionTests.test_profile_rejects_a_non_string_handler` | `None` | `None` | The key must stay a non-empty string. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L77) | `ContextHandlerSelectionTests._build` | `**kwargs: object` | `Any` | Call ``create_agent`` with the provider client stubbed out. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L84) | `ContextHandlerSelectionTests.test_create_agent_builds_the_selected_handler` | `None` | `None` | Each registered id builds its own implementation. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L97) | `ContextHandlerSelectionTests.test_create_agent_defaults_to_the_registry_default` | `None` | `None` | Omitting the name keeps the standard persistent handler. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L103) | `ContextHandlerSelectionTests.test_explicit_handler_still_wins` | `None` | `None` | A specialised host may inject its own implementation. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L111) | `ContextHandlerSelectionTests.test_unknown_handler_name_is_rejected` | `None` | `None` | A bad profile value fails loudly when the Agent is built. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L119) | `ContextHandlerSelectionTests.test_profile_defaults_to_full_compaction` | `None` | `None` | The retention default preserves the original compaction behaviour. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L126) | `ContextHandlerSelectionTests.test_profile_round_trips_a_retention_count` | `None` | `None` | A saved retention count survives a reload of the document. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L135) | `ContextHandlerSelectionTests.test_profile_rejects_a_negative_retention_count` | `None` | `None` | The retention count is a non-negative integer. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L143) | `ContextHandlerSelectionTests.test_create_agent_forwards_the_retention_count` | `None` | `None` | The profile value reaches the composed context handler. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L159) | `ContextHandlerSelectionUiTests.test_settings_form_ships_the_handler_field` | `None` | `None` | The profile key needs a control carrying exactly this id. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L167) | `ContextHandlerSelectionUiTests.test_settings_form_ships_the_retention_field` | `None` | `None` | The retention setting needs a control carrying exactly this id. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L175) | `ContextHandlerSelectionUiTests.test_every_selectable_handler_has_a_localized_label` | `None` | `None` | A new registry entry must not ship as a raw i18n key. |
| [test_context_package.py](test_context_package.py#L13) | `ContextPackageTests.test_package_decodes_historical_tool_record` | `None` | `None` | Decode a valid package without turning its tool call executable. |
| [test_context_package.py](test_context_package.py#L42) | `ContextPackageTests.test_package_rejects_unknown_or_oversized_message_shape` | `None` | `None` | Reject uncontracted fields instead of forwarding arbitrary JSON. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L20) | `_payload` | `timeline: int, content: str` | `str` | Serialize one v2 active user item the way the linear handler does. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L37) | `ContextStorageInterfaceTests.test_replace_active_rewrites_active_rows_and_keeps_archive` | `None` | `None` | Replacing the active window must not touch archived rows. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L58) | `ContextStorageInterfaceTests.test_read_rows_returns_ascending_raw_pairs` | `None` | `None` | Raw rows expose timeline plus payload in ascending order. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L74) | `ContextStorageInterfaceTests.test_append_rows_moves_archived_timelines_out_of_active` | `None` | `None` | The archive invariant stays enforced inside the port. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L91) | `ContextStorageInterfaceTests.test_pointer_predicate_recognizes_only_v2_sqlite` | `None` | `None` | Format recognition lives in one place and rejects versioned pointers. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L100) | `ContextStorageInterfaceTests.test_linear_replace_active_context_renumbers_above_high_water` | `None` | `None` | The handler keeps in-memory state and durable rows consistent. |
| [test_conversation_store.py](test_conversation_store.py#L16) | `ConversationStoreTests.test_pages_legacy_conversation_in_chronological_order` | `None` | `None` | The first page is newest but remains ordered for chat rendering. |
| [test_durable_compaction.py](test_durable_compaction.py#L27) | `Compactor.fetch_stream` | `**kwargs: Any` | `Any` | Implement `Compactor.fetch_stream`. |
| [test_durable_compaction.py](test_durable_compaction.py#L39) | `StreamHandler.prepare_tools` | `tools: Any` | `Any` | Implement `StreamHandler.prepare_tools`. |
| [test_durable_compaction.py](test_durable_compaction.py#L40) | `StreamHandler.create_completion` | `**kwargs: Any` | `Any` | Implement `StreamHandler.create_completion`. |
| [test_durable_compaction.py](test_durable_compaction.py#L44) | `StreamHandler.iter_stream_text` | `raw: Any, **kwargs: Any` | `Any` | Implement `StreamHandler.iter_stream_text`. |
| [test_durable_compaction.py](test_durable_compaction.py#L47) | `StreamHandler.normalize_usage` | `usage: Any` | `Any` | Implement `StreamHandler.normalize_usage`. |
| [test_durable_compaction.py](test_durable_compaction.py#L48) | `StreamHandler.abort_active_request` | `None` | `Any` | Implement `StreamHandler.abort_active_request`. |
| [test_durable_compaction.py](test_durable_compaction.py#L51) | `fetcher` | `handler: Any` | `Any` | Implement `fetcher`. |
| [test_durable_compaction.py](test_durable_compaction.py#L60) | `DurableCompactionTests.setUp` | `None` | `Any` | Implement `DurableCompactionTests.setUp`. |
| [test_durable_compaction.py](test_durable_compaction.py#L62) | `DurableCompactionTests.tearDown` | `None` | `Any` | Implement `DurableCompactionTests.tearDown`. |
| [test_durable_compaction.py](test_durable_compaction.py#L63) | `DurableCompactionTests.handler` | `compactor: Any` | `Any` | Implement `DurableCompactionTests.handler`. |
| [test_durable_compaction.py](test_durable_compaction.py#L67) | `DurableCompactionTests.history` | `handler: Any` | `Any` | Implement `DurableCompactionTests.history`. |
| [test_durable_compaction.py](test_durable_compaction.py#L69) | `DurableCompactionTests.rows` | `table: Any` | `Any` | Implement `DurableCompactionTests.rows`. |
| [test_durable_compaction.py](test_durable_compaction.py#L73) | `DurableCompactionTests.test_atomic_summary_archive_head_and_roundtrip` | `None` | `Any` | Implement `DurableCompactionTests.test_atomic_summary_archive_head_and_roundtrip`. |
| [test_durable_compaction.py](test_durable_compaction.py#L90) | `DurableCompactionTests.test_two_summaries_keep_history_and_sources` | `None` | `Any` | Implement `DurableCompactionTests.test_two_summaries_keep_history_and_sources`. |
| [test_durable_compaction.py](test_durable_compaction.py#L100) | `DurableCompactionTests.test_invalid_response_preserves_raw_and_active_context` | `None` | `Any` | Implement `DurableCompactionTests.test_invalid_response_preserves_raw_and_active_context`. |
| [test_durable_compaction.py](test_durable_compaction.py#L108) | `DurableCompactionTests.test_network_failure_is_persisted_without_applying_summary` | `None` | `Any` | Implement `DurableCompactionTests.test_network_failure_is_persisted_without_applying_summary`. |
| [test_durable_compaction.py](test_durable_compaction.py#L115) | `DurableCompactionTests.test_real_dispatcher_records_each_retry` | `None` | `Any` | Implement `DurableCompactionTests.test_real_dispatcher_records_each_retry`. |
| [test_durable_compaction.py](test_durable_compaction.py#L125) | `DurableCompactionTests.test_observation_failure_does_not_send_provider_request` | `None` | `Any` | Implement `DurableCompactionTests.test_observation_failure_does_not_send_provider_request`. |
| [test_durable_compaction.py](test_durable_compaction.py#L131) | `DurableCompactionTests.test_commit_failure_rolls_back_archive_and_current_summary` | `None` | `Any` | Implement `DurableCompactionTests.test_commit_failure_rolls_back_archive_and_current_summary`. |
| [test_durable_compaction.py](test_durable_compaction.py#L141) | `DurableCompactionTests.test_concurrent_revision_cannot_be_overwritten` | `None` | `Any` | Implement `DurableCompactionTests.test_concurrent_revision_cannot_be_overwritten`. |
| [test_durable_compaction.py](test_durable_compaction.py#L152) | `DurableCompactionTests.test_stale_json_does_not_roll_back_committed_database` | `None` | `Any` | Implement `DurableCompactionTests.test_stale_json_does_not_roll_back_committed_database`. |
| [test_durable_compaction.py](test_durable_compaction.py#L162) | `DurableCompactionTests.test_first_json_publish_failure_keeps_recoverable_database` | `None` | `Any` | Implement `DurableCompactionTests.test_first_json_publish_failure_keeps_recoverable_database`. |
| [test_durable_compaction.py](test_durable_compaction.py#L170) | `DurableCompactionTests.test_bad_identity_or_missing_database_does_not_erase_retained_memory` | `None` | `Any` | Implement `DurableCompactionTests.test_bad_identity_or_missing_database_does_not_erase_retained_memory`. |
| [test_durable_compaction.py](test_durable_compaction.py#L178) | `DurableCompactionTests.test_graph_compaction_loads_canonical_graph_reference` | `None` | `Any` | Implement `DurableCompactionTests.test_graph_compaction_loads_canonical_graph_reference`. |
| [test_durable_compaction.py](test_durable_compaction.py#L189) | `DurableCompactionTests.test_api_history_survives_restart_and_reads_do_not_write` | `None` | `Any` | Implement `DurableCompactionTests.test_api_history_survives_restart_and_reads_do_not_write`. |
| [test_durable_compaction.py](test_durable_compaction.py#L206) | `DurableCompactionTests.test_dead_execution_reconciliation_is_owned_by_startup_not_readers` | `None` | `Any` | Implement `DurableCompactionTests.test_dead_execution_reconciliation_is_owned_by_startup_not_readers`. |
| [test_durable_compaction.py](test_durable_compaction.py#L228) | `DurableCompactionTests.test_repeated_generated_and_commit_notifications_are_idempotent` | `None` | `Any` | Implement `DurableCompactionTests.test_repeated_generated_and_commit_notifications_are_idempotent`. |
| [test_durable_compaction.py](test_durable_compaction.py#L238) | `DurableCompactionTests.test_prepare_publish_failure_does_not_leave_open_compaction` | `None` | `Any` | Implement `DurableCompactionTests.test_prepare_publish_failure_does_not_leave_open_compaction`. |
| [test_durable_compaction.py](test_durable_compaction.py#L249) | `DurableCompactionTests.test_force_cancel_records_cancellation_without_archiving` | `None` | `Any` | Implement `DurableCompactionTests.test_force_cancel_records_cancellation_without_archiving`. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L14) | `_RecordingAgent.add_hook` | `hook: object` | `None` | Implement `_RecordingAgent.add_hook`. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L17) | `_RecordingAgent.run` | `message: object, **_kwargs: object` | `str` | Implement `_RecordingAgent.run`. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L23) | `EntryAgentRoutingTests.test_entry_agent_does_not_seed_unconnected_workers` | `None` | `None` | Implement `EntryAgentRoutingTests.test_entry_agent_does_not_seed_unconnected_workers`. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L36) | `EntryAgentRoutingTests.test_entry_agent_still_activates_connected_successors` | `None` | `None` | Implement `EntryAgentRoutingTests.test_entry_agent_still_activates_connected_successors`. |
| [test_execution_attempt.py](test_execution_attempt.py#L19) | `ExecutionAttemptTests.test_force_stop_is_journaled_and_reaches_stopped` | `None` | `None` | A forced request is one event before the cooperative worker exits. |
| [test_execution_attempt.py](test_execution_attempt.py#L39) | `ExecutionAttemptTests.test_checkpoint_is_retained_when_execution_reaches_terminal_state` | `None` | `None` | Terminal manifest updates preserve the last journal-committed generation. |
| [test_execution_attempt.py](test_execution_attempt.py#L58) | `ExecutionAttemptTests.test_checkpoint_without_payload_writes_no_generation_directory` | `None` | `None` | A checkpoint with no payload must not create any generation directory. |
| [test_execution_attempt.py](test_execution_attempt.py#L77) | `ExecutionAttemptTests.test_sigint_drain_force_stops_live_attempt_without_signal_handler_io` | `None` | `None` | The signal receiver only marks pending work; drain performs shutdown. |
| [test_execution_attempt.py](test_execution_attempt.py#L91) | `ExecutionAttemptTests.test_host_shutdown_force_stops_live_attempt` | `None` | `None` | An ASGI shutdown hook can persist termination without owning SIGINT. |
| [test_execution_attempt.py](test_execution_attempt.py#L105) | `ExecutionAttemptTests.test_sigint_announces_and_requests_force_stop_before_host_shutdown` | `None` | `None` | SIGINT requests force-stop even when a worker exits immediately. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L30) | `_CountingAgent.add_hook` | `hook: object` | `None` | Implement `_CountingAgent.add_hook`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L33) | `_CountingAgent.run` | `message: object, **_kwargs: object` | `str` | Implement `_CountingAgent.run`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L46) | `_StopControl.should_stop` | `agent_id: str` | `bool` | Implement `_StopControl.should_stop`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L49) | `_StopControl.drain_steers` | `None` | `list[str]` | Implement `_StopControl.drain_steers`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L56) | `TargetTurnDynamicDispatchTests.test_target_turn_runs_dispatched_worker` | `None` | `None` | Implement `TargetTurnDynamicDispatchTests.test_target_turn_runs_dispatched_worker`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L81) | `TargetTurnDynamicDispatchTests.test_target_turn_runs_revived_worker` | `None` | `None` | Implement `TargetTurnDynamicDispatchTests.test_target_turn_runs_revived_worker`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L116) | `TargetTurnDynamicDispatchTests.test_target_turn_drops_unschedulable_dynamic_entry` | `None` | `None` | An undrainable queue entry must not become a busy-spin loop. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L131) | `TargetTurnDynamicDispatchTests.test_target_turn_does_not_run_worker_after_stop` | `None` | `None` | Implement `TargetTurnDynamicDispatchTests.test_target_turn_does_not_run_worker_after_stop`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L157) | `TargetTurnDynamicDispatchTests.test_target_turn_still_skips_connected_successors` | `None` | `None` | Implement `TargetTurnDynamicDispatchTests.test_target_turn_still_skips_connected_successors`. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L170) | `TargetTurnDynamicDispatchTests.test_entry_agent_turn_keeps_dynamic_dispatch` | `None` | `None` | The non-target dynamic path must stay intact after the refactor. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L192) | `TargetTurnDynamicDispatchTests.test_target_turn_returns_while_stop_arrives_from_other_thread` | `None` | `None` | A stop raised from another thread must not leave the turn spinning. |
| [test_execution_service.py](test_execution_service.py#L34) | `_FailingSwarm.add_hook` | `hook: object` | `None` | Retain a hook supplied by the execution service. |
| [test_execution_service.py](test_execution_service.py#L45) | `_FailingSwarm.remove_hook` | `hook: object` | `bool` | Remove one retained hook. |
| [test_execution_service.py](test_execution_service.py#L59) | `_FailingSwarm.view_snapshot` | `None` | `SwarmViewSnapshot` | Return an empty live graph for failure-path snapshots. |
| [test_execution_service.py](test_execution_service.py#L74) | `_FailingSwarm.run` | `_message: str, control: object, **kwargs: object` | `dict[str, object]` | Return the graph's normal non-fatal root failure marker. |
| [test_execution_service.py](test_execution_service.py#L90) | `ExecutionServiceTests.test_root_agent_failure_marks_attempt_failed_and_removes_hook` | `None` | `None` | A coordinator AgentFailure cannot be recorded as completed output. |
| [test_execution_service.py](test_execution_service.py#L110) | `ExecutionServiceTests.test_recovery_starts_a_new_attempt_from_verified_run_graph_checkpoint` | `None` | `None` | Recovery journals its source and never tries to revive old threads. |
| [test_execution_service.py](test_execution_service.py#L161) | `_RecordingSwarm.add_hook` | `hook: object` | `None` | Retain a hook supplied by the execution service. |
| [test_execution_service.py](test_execution_service.py#L172) | `_RecordingSwarm.remove_hook` | `hook: object` | `bool` | Remove one retained hook. |
| [test_execution_service.py](test_execution_service.py#L186) | `_RecordingSwarm.view_snapshot` | `None` | `dict[str, object]` | Return a minimal live topology for control pre-registration. |
| [test_execution_service.py](test_execution_service.py#L194) | `_RecordingSwarm.run` | `message: object, control: object, **kwargs: object` | `dict[str, object]` | Record the exact initial input handed to the graph. |
| [test_execution_service.py](test_execution_service.py#L211) | `_PreviewHandler.prepare_tools` | `_tools: object` | `list[object]` | Return an empty schema list for the isolated preview test. |
| [test_execution_service.py](test_execution_service.py#L223) | `_png` | `None` | `bytes` | Return one small valid PNG payload. |
| [test_execution_service.py](test_execution_service.py#L237) | `ExecutionImageWiringTests._session` | `directory: str` | `tuple[AngelusCore, object]` | Create a runnable-shaped Session without building a real coordinator. |
| [test_execution_service.py](test_execution_service.py#L255) | `ExecutionImageWiringTests.test_start_validates_store_refs_and_passes_user_message` | `None` | `None` | Validated references reach the swarm as one UserMessage, not a dict. |
| [test_execution_service.py](test_execution_service.py#L286) | `ExecutionImageWiringTests.test_image_only_turn_is_accepted_and_blank_text_is_rejected` | `None` | `None` | An image-only turn runs; blank text without images stays invalid. |
| [test_execution_service.py](test_execution_service.py#L305) | `ExecutionImageWiringTests.test_start_rejects_refs_outside_the_session_store` | `None` | `None` | Unknown, mismatched, and over-budget references fail before dispatch. |
| [test_execution_service.py](test_execution_service.py#L329) | `ExecutionImageWiringTests.test_coordinator_fetcher_resolves_session_attachment` | `None` | `None` | The real Agent factory binds the Session store as its image resolver. |
| [test_execution_service.py](test_execution_service.py#L366) | `ControlImageRejectionTests.test_image_steering_is_rejected_before_execution_lookup` | `None` | `None` | A non-empty images field returns 422 even with no live execution. |
| [test_execution_service.py](test_execution_service.py#L410) | `_BlockingSwarm.add_hook` | `hook: object` | `None` | Retain the attempt journal hook supplied by the service. |
| [test_execution_service.py](test_execution_service.py#L421) | `_BlockingSwarm.remove_hook` | `hook: object` | `bool` | Remove one retained hook. |
| [test_execution_service.py](test_execution_service.py#L435) | `_BlockingSwarm.view_snapshot` | `None` | `dict[str, object]` | Return a minimal live topology for control pre-registration. |
| [test_execution_service.py](test_execution_service.py#L443) | `_BlockingSwarm.run` | `_message: object, control: object, **kwargs: object` | `dict[str, object]` | Signal entry and block until the test releases the attempt. |
| [test_execution_service.py](test_execution_service.py#L461) | `RuntimeAgentDirtyTests._session` | `directory: str` | `tuple[AngelusCore, object]` | Create a runnable-shaped Session without building a real coordinator. |
| [test_execution_service.py](test_execution_service.py#L479) | `RuntimeAgentDirtyTests.test_graceful_stop_keeps_runtime_agents_reusable` | `None` | `None` | A graceful stop leaves the cached coordinator valid for reuse. |
| [test_execution_service.py](test_execution_service.py#L488) | `RuntimeAgentDirtyTests.test_forced_stop_marks_runtime_agents_dirty` | `None` | `None` | A forced stop invalidates cached Agents so clients are rebuilt. |
| [test_execution_service.py](test_execution_service.py#L497) | `RuntimeAgentDirtyTests.test_control_marks_runtime_agents_dirty_only_when_forced` | `None` | `None` | Browser control invalidates Agents only for ``force_stop``. |
| [test_execution_service.py](test_execution_service.py#L521) | `RuntimeAgentDirtyTests.test_ensure_coordinator_rebuilds_dirty_agents_for_same_profile` | `None` | `None` | A dirty flag defeats an unchanged fingerprint and resets on rebuild. |
| [test_execution_service.py](test_execution_service.py#L562) | `SelectedAgentStopTests.test_selected_agent_stop_has_stopped_attempt_and_isolated_scope` | `None` | `None` | Implement `SelectedAgentStopTests.test_selected_agent_stop_has_stopped_attempt_and_isolated_scope`. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L28) | `FakeCodexAdapter.kind` | `None` | `str` | Return the protocol kind owned by this fake adapter. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L36) | `FakeCodexAdapter.health` | `definition: ExternalAgentDefinition` | `ExternalAgentHealth` | Return a deterministic healthy projection. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L47) | `FakeCodexAdapter.discover_capabilities` | `definition: ExternalAgentDefinition` | `tuple[ExternalAgentCapability, ...]` | Return one non-executing capability declaration. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L58) | `FakeCodexAdapter.discover_sessions` | `definition: ExternalAgentDefinition, limit: int` | `tuple[ExternalAgentSession, ...]` | Return one bounded remote thread summary. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L97) | `ExternalAgentHubTests.test_store_persists_definitions_and_service_reports_adapter_state` | `None` | `None` | Definitions survive a store reload and use registered adapters. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L118) | `ExternalAgentHubTests.test_unimplemented_adapter_reports_unsupported_without_network_io` | `None` | `None` | Unregistered protocols have explicit non-success health states. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L131) | `ExternalAgentHubTests.test_core_registers_inert_vendor_adapters_without_dispatching_work` | `None` | `None` | Core exposes vendor adapter health without starting a remote run. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L144) | `ExternalAgentHubTests.test_route_functions_project_crud_and_health_without_connector_secrets` | `None` | `None` | Route functions persist metadata and expose no secret field. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L167) | `ExternalAgentHubTests.test_process_discovery_returns_bounded_non_attachable_candidates` | `None` | `None` | Known procfs commands become safe user-confirmed Hub candidates. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L186) | `ExternalAgentHubTests.test_discovery_route_returns_ephemeral_candidate_projections` | `None` | `None` | The discovery route projects candidates without writing Hub state. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L35) | `FakeReadOnlyFacade.probe` | `definition: ExternalAgentDefinition` | `ExternalAgentProbe` | Return the fixed test probe without performing network I/O. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L46) | `FakeReadOnlyFacade.discover_sessions` | `definition: ExternalAgentDefinition, limit: int` | `tuple[RemoteSessionSummary, ...]` | Return fixed session data or a controlled transport failure. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L72) | `ReadOnlyExternalAgentAdapterTests.test_adapters_normalize_their_session_summaries_and_bound_results` | `None` | `None` | Adapters retain remote fields but always bind sessions to the Hub Agent. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L99) | `ReadOnlyExternalAgentAdapterTests.test_health_is_safe_when_the_injected_transport_is_unavailable` | `None` | `None` | Facade results become unavailable health rather than an adapter crash. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L111) | `ReadOnlyExternalAgentAdapterTests.test_session_discovery_propagates_safe_transport_errors` | `None` | `None` | A failed discovery is not misreported as a successful empty listing. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L123) | `ReadOnlyExternalAgentAdapterTests.test_vendor_capabilities_are_declared_without_facade_network_calls` | `None` | `None` | Capability discovery remains deterministic and does not invoke transport. |
| [test_file_service_concurrency.py](test_file_service_concurrency.py#L14) | `FileServiceConcurrencyTests.test_concurrent_appends_preserve_both_writes` | `None` | `None` | Implement `FileServiceConcurrencyTests.test_concurrent_appends_preserve_both_writes`. |
| [test_image_attachments.py](test_image_attachments.py#L20) | `image_bytes` | `fmt: Any, size: Any` | `Any` | Implement `image_bytes`. |
| [test_image_attachments.py](test_image_attachments.py#L27) | `ImageAttachmentStoreTests.setUp` | `None` | `Any` | Implement `ImageAttachmentStoreTests.setUp`. |
| [test_image_attachments.py](test_image_attachments.py#L30) | `ImageAttachmentStoreTests.tearDown` | `None` | `Any` | Implement `ImageAttachmentStoreTests.tearDown`. |
| [test_image_attachments.py](test_image_attachments.py#L33) | `ImageAttachmentStoreTests.test_actual_format_persisted_and_resolved` | `None` | `Any` | Implement `ImageAttachmentStoreTests.test_actual_format_persisted_and_resolved`. |
| [test_image_attachments.py](test_image_attachments.py#L54) | `ImageAttachmentStoreTests.test_rejects_invalid_oversized_animated_and_unsupported` | `None` | `Any` | Implement `ImageAttachmentStoreTests.test_rejects_invalid_oversized_animated_and_unsupported`. |
| [test_image_attachments.py](test_image_attachments.py#L74) | `ImageAttachmentStoreTests.test_confinement_symlinks_integrity_and_count` | `None` | `Any` | Implement `ImageAttachmentStoreTests.test_confinement_symlinks_integrity_and_count`. |
| [test_image_attachments.py](test_image_attachments.py#L104) | `ImageAttachmentStoreTests.test_http_upload_download_bounds_and_session_isolation` | `None` | `Any` | Implement `ImageAttachmentStoreTests.test_http_upload_download_bounds_and_session_isolation`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L23) | `image_bytes` | `fmt: Any, size: Any` | `Any` | Implement `image_bytes`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L29) | `build` | `tmp_path: Any, project_path: Any` | `Any` | Implement `build`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L44) | `ImageToolProviderTests.setUp` | `None` | `Any` | Implement `ImageToolProviderTests.setUp`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L47) | `ImageToolProviderTests.tearDown` | `None` | `Any` | Implement `ImageToolProviderTests.tearDown`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L50) | `ImageToolProviderTests.test_materialize_requires_grant_and_authorized_role` | `None` | `Any` | Implement `ImageToolProviderTests.test_materialize_requires_grant_and_authorized_role`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L60) | `ImageToolProviderTests.test_materialize_requires_session_storage` | `None` | `Any` | Implement `ImageToolProviderTests.test_materialize_requires_session_storage`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L68) | `ImageToolProviderTests.test_view_image_by_attachment_id_returns_native_reference` | `None` | `Any` | Implement `ImageToolProviderTests.test_view_image_by_attachment_id_returns_native_reference`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L84) | `ImageToolProviderTests.test_view_image_imports_confined_project_file` | `None` | `Any` | Implement `ImageToolProviderTests.test_view_image_imports_confined_project_file`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L100) | `ImageToolProviderTests.test_view_image_requires_exactly_one_source` | `None` | `Any` | Implement `ImageToolProviderTests.test_view_image_requires_exactly_one_source`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L109) | `ImageToolProviderTests.test_view_image_requires_project_for_path` | `None` | `Any` | Implement `ImageToolProviderTests.test_view_image_requires_project_for_path`. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L115) | `ImageToolProviderTests.test_registration_contract_exposes_vision_tool` | `None` | `Any` | Implement `ImageToolProviderTests.test_registration_contract_exposes_vision_tool`. |
| [test_journal_concurrency.py](test_journal_concurrency.py#L20) | `ExecutionJournalConcurrencyTests.test_concurrent_appends_leave_eight_complete_lines` | `None` | `None` | Every concurrent append is readable and attributable. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L46) | `sample` | `None` | `Outer` | Implement `sample`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L62) | `CodecRoundTripTests.test_encode_and_decode_are_inverse` | `None` | `None` | Implement `CodecRoundTripTests.test_encode_and_decode_are_inverse`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L68) | `CodecRoundTripTests.test_encoded_keys_are_the_dataclass_fields` | `None` | `None` | Implement `CodecRoundTripTests.test_encoded_keys_are_the_dataclass_fields`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L76) | `CodecRoundTripTests.test_tuple_becomes_a_json_array_and_decodes_back_to_tuple` | `None` | `None` | Implement `CodecRoundTripTests.test_tuple_becomes_a_json_array_and_decodes_back_to_tuple`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L82) | `CodecRoundTripTests.test_enum_is_persisted_by_value` | `None` | `None` | Implement `CodecRoundTripTests.test_enum_is_persisted_by_value`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L90) | `CodecRejectionTests.test_missing_json_uses_default` | `None` | `None` | Implement `CodecRejectionTests.test_missing_json_uses_default`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L94) | `CodecRejectionTests.test_malformed_existing_json_raises` | `None` | `None` | Implement `CodecRejectionTests.test_malformed_existing_json_raises`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L101) | `CodecRejectionTests.test_unknown_key_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_unknown_key_is_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L108) | `CodecRejectionTests.test_missing_key_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_missing_key_is_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L115) | `CodecRejectionTests.test_wrong_scalar_type_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_wrong_scalar_type_is_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L122) | `CodecRejectionTests.test_boolean_integer_confusion_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_boolean_integer_confusion_is_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L129) | `CodecRejectionTests.test_invalid_enum_and_literal_are_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_invalid_enum_and_literal_are_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L140) | `CodecRejectionTests.test_non_json_passthrough_value_is_rejected_on_write` | `None` | `None` | Implement `CodecRejectionTests.test_non_json_passthrough_value_is_rejected_on_write`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L149) | `CodecRejectionTests.test_any_annotation_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_any_annotation_is_rejected`. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L159) | `CodecRejectionTests.test_init_false_field_is_rejected` | `None` | `None` | Implement `CodecRejectionTests.test_init_false_field_is_rejected`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L28) | `_Corpus.directions` | `None` | `dict[str, int]` | Implement `_Corpus.directions`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L31) | `_Corpus.read` | `path: str` | `_Document` | Implement `_Corpus.read`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L43) | `KnowledgeInjectionTests.test_pins_round_trip_per_agent` | `None` | `None` | Implement `KnowledgeInjectionTests.test_pins_round_trip_per_agent`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L53) | `KnowledgeInjectionTests.test_add_and_remove_compose_the_full_list` | `None` | `None` | Implement `KnowledgeInjectionTests.test_add_and_remove_compose_the_full_list`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L62) | `KnowledgeInjectionTests.test_unknown_or_escaping_paths_are_rejected` | `None` | `None` | Implement `KnowledgeInjectionTests.test_unknown_or_escaping_paths_are_rejected`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L70) | `KnowledgeInjectionTests.test_blank_agent_scope_is_rejected` | `None` | `None` | Implement `KnowledgeInjectionTests.test_blank_agent_scope_is_rejected`. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L76) | `KnowledgeInjectionTests.test_pins_require_a_bound_corpus` | `None` | `None` | Implement `KnowledgeInjectionTests.test_pins_require_a_bound_corpus`. |
| [test_knowledge_tools.py](test_knowledge_tools.py#L16) | `KnowledgeStoreTests.test_upsert_search_read_delete_are_session_local` | `None` | `None` | Implement `KnowledgeStoreTests.test_upsert_search_read_delete_are_session_local`. |
| [test_knowledge_tools.py](test_knowledge_tools.py#L31) | `KnowledgeStoreTests.test_registry_requires_explicit_knowledge_grants` | `None` | `None` | Implement `KnowledgeStoreTests.test_registry_requires_explicit_knowledge_grants`. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L38) | `_StubService.ephemeral_cursor` | `_session_id: str` | `int` | Expose a pending backlog instead of the new-subscriber skip. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L44) | `_StubService.ephemeral_events` | `_session_id: str, cursor: int` | `dict[str, object]` | Return every live frame newer than *cursor*. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L49) | `_StubService.events` | `_session_id: str, cursor: int, limit: int` | `dict[str, object]` | Return the durable page for *cursor*. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L59) | `_frames` | `body: str` | `list[str]` | Split one SSE body into its non-empty frames. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L67) | `LifecycleEventStreamOrderTests._body` | `service: _StubService` | `str` | Open the lifecycle stream once and return its whole SSE body. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L81) | `LifecycleEventStreamOrderTests.test_live_frames_precede_the_durable_record_that_closes_their_round` | `None` | `None` | A round's deltas must arrive before its own ``agent:round`` fact. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L91) | `LifecycleEventStreamOrderTests.test_ephemeral_frames_never_carry_a_replay_id` | `None` | `None` | Live frames must not advance the durable Last-Event-ID cursor. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L16) | `_Handler.prepare_tools` | `tools: object` | `object` | Implement `_Handler.prepare_tools`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L19) | `_Handler.create_completion` | `**_kwargs: object` | `object` | Implement `_Handler.create_completion`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L25) | `_Handler.normalize_completion_response` | `_raw: object` | `LLMOutput` | Implement `_Handler.normalize_completion_response`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L28) | `_Handler.abort_active_request` | `None` | `int` | Implement `_Handler.abort_active_request`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L37) | `_StreamingHandler.create_completion` | `**_kwargs: object` | `object` | Implement `_StreamingHandler.create_completion`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L41) | `_StreamingHandler.iter_stream_text` | `_raw: object, **_kwargs: object` | `Any` | Implement `_StreamingHandler.iter_stream_text`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L49) | `_fetcher` | `handler: _Handler, retries: int` | `LLMFetcher` | Implement `_fetcher`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L61) | `TimeoutRetryTests.test_timed_out_wording_uses_configured_retry_budget` | `None` | `None` | Implement `TimeoutRetryTests.test_timed_out_wording_uses_configured_retry_budget`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L71) | `TimeoutRetryTests.test_timeout_in_causal_chain_is_retryable` | `None` | `None` | Implement `TimeoutRetryTests.test_timeout_in_causal_chain_is_retryable`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L81) | `TimeoutRetryTests.test_ordinary_provider_failure_is_not_retried` | `None` | `None` | Implement `TimeoutRetryTests.test_ordinary_provider_failure_is_not_retried`. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L89) | `TimeoutRetryTests.test_stream_retries_only_before_first_delta` | `None` | `None` | Implement `TimeoutRetryTests.test_stream_retries_only_before_first_delta`. |
| [test_long_context_migration.py](test_long_context_migration.py#L22) | `_Compactor.default_backend_config` | `None` | `LLMBackendConfig` | Describe the single backend this compactor reports as. |
| [test_long_context_migration.py](test_long_context_migration.py#L26) | `_Compactor.fetch_stream` | `**_kwargs: object` | `Any` | Yield the compacted abstract the handler expects. |
| [test_long_context_migration.py](test_long_context_migration.py#L30) | `_Compactor.fetch` | `**_kwargs: object` | `LLMOutput` | Return one provider-neutral successful compaction response. |
| [test_long_context_migration.py](test_long_context_migration.py#L43) | `LongContextMigrationTests.test_compaction_adds_an_ephemeral_resume_turn` | `None` | `None` | A post-compaction request still includes an explicit user turn. |
| [test_long_context_migration.py](test_long_context_migration.py#L65) | `LongContextMigrationTests.test_new_registry_records_are_writable_but_legacy_records_are_not` | `None` | `None` | The new catalog is writable while the old index is import-only. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L27) | `_UsageSwarm.total_usage` | `None` | `dict[str, int]` | Implement `_UsageSwarm.total_usage`. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L30) | `_UsageSwarm.agent_usage` | `None` | `dict[str, dict[str, int]]` | Implement `_UsageSwarm.agent_usage`. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L37) | `_assistant` | `None` | `AssistantTurnInput` | Return one assistant turn with provider-normalised token data. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L59) | `MessageUsageMetadataTests.test_sqlite_page_round_trips_usage_and_timing` | `None` | `None` | SQLite payload rows retain per-reply metrics rather than totals. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L82) | `MessageUsageMetadataTests.test_legacy_context_pointer_is_rejected` | `None` | `None` | A pre-2.0 JSON checkpoint is unsupported, never half-restored. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L94) | `MessageUsageMetadataTests.test_graph_handler_forwards_usage_metadata_to_its_linear_store` | `None` | `None` | The default graph wrapper must not discard message observability. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L111) | `MessageUsageMetadataTests.test_chat_projection_keeps_metadata_across_restart_and_page` | `None` | `None` | History API returns per-message data after Session reconstruction. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L146) | `MessageUsageMetadataTests.test_usage_projection_includes_each_agent_not_only_session_total` | `None` | `None` | Usage inspector can distinguish a cache hit made by each Agent. |
| [test_model_discovery.py](test_model_discovery.py#L19) | `ModelDiscoveryTests.test_endpoints` | `None` | `Any` | Implement `ModelDiscoveryTests.test_endpoints`. |
| [test_model_discovery.py](test_model_discovery.py#L31) | `ModelDiscoveryTests.test_pagination_names_and_auth` | `build: Any` | `Any` | Implement `ModelDiscoveryTests.test_pagination_names_and_auth`. |
| [test_model_discovery.py](test_model_discovery.py#L46) | `ModelDiscoveryTests.test_openai_auth_and_empty_list` | `build: Any` | `Any` | Implement `ModelDiscoveryTests.test_openai_auth_and_empty_list`. |
| [test_model_discovery.py](test_model_discovery.py#L53) | `ModelDiscoveryTests.test_deepseek_discovery_uses_bearer_despite_messages_protocol` | `build: Any` | `Any` | Implement `ModelDiscoveryTests.test_deepseek_discovery_uses_bearer_despite_messages_protocol`. |
| [test_model_discovery.py](test_model_discovery.py#L62) | `ModelDiscoveryTests.test_invalid_results` | `build: Any` | `Any` | Implement `ModelDiscoveryTests.test_invalid_results`. |
| [test_model_discovery.py](test_model_discovery.py#L70) | `ModelDiscoveryTests.test_safe_http_errors_and_timeout` | `build: Any` | `Any` | Implement `ModelDiscoveryTests.test_safe_http_errors_and_timeout`. |
| [test_model_discovery.py](test_model_discovery.py#L84) | `DiscoveryApiTests.setUp` | `None` | `Any` | Implement `DiscoveryApiTests.setUp`. |
| [test_model_discovery.py](test_model_discovery.py#L95) | `DiscoveryApiTests.tearDown` | `None` | `Any` | Implement `DiscoveryApiTests.tearDown`. |
| [test_model_discovery.py](test_model_discovery.py#L100) | `DiscoveryApiTests.test_saved_key_and_no_mutation` | `discovery: Any` | `Any` | Implement `DiscoveryApiTests.test_saved_key_and_no_mutation`. |
| [test_model_discovery.py](test_model_discovery.py#L110) | `DiscoveryApiTests.test_changed_target_requires_explicit_key` | `discovery: Any` | `Any` | Implement `DiscoveryApiTests.test_changed_target_requires_explicit_key`. |
| [test_model_discovery.py](test_model_discovery.py#L119) | `DiscoveryApiTests.test_discovery_override_origin` | `discovery: Any` | `Any` | Implement `DiscoveryApiTests.test_discovery_override_origin`. |
| [test_model_discovery.py](test_model_discovery.py#L126) | `DiscoveryApiTests.test_draft_error` | `discovery: Any` | `Any` | Implement `DiscoveryApiTests.test_draft_error`. |
| [test_model_discovery.py](test_model_discovery.py#L132) | `DiscoveryApiTests.test_connection_probe_uses_draft_and_keeps_binding` | `fetch: Any` | `Any` | Implement `DiscoveryApiTests.test_connection_probe_uses_draft_and_keeps_binding`. |
| [test_model_discovery.py](test_model_discovery.py#L144) | `DiscoveryApiTests.test_connection_probe_does_not_expose_upstream_error` | `fetch: Any` | `Any` | Implement `DiscoveryApiTests.test_connection_probe_does_not_expose_upstream_error`. |
| [test_module_context_registration.py](test_module_context_registration.py#L42) | `_Source.source_id` | `None` | `str` | Implement `_Source.source_id`. |
| [test_module_context_registration.py](test_module_context_registration.py#L45) | `_Source.build_blocks` | `snapshot: ContextSnapshot` | `tuple[ContextBlock, ...]` | Implement `_Source.build_blocks`. |
| [test_module_context_registration.py](test_module_context_registration.py#L55) | `_Factory.build` | `request: ContextProviderRequest` | `tuple[_Source, ...]` | Implement `_Factory.build`. |
| [test_module_context_registration.py](test_module_context_registration.py#L64) | `_HistorySource.build_blocks` | `snapshot: ContextSnapshot` | `tuple[ContextBlock, ...]` | Implement `_HistorySource.build_blocks`. |
| [test_module_context_registration.py](test_module_context_registration.py#L73) | `_session` | `directory: Path` | `Session` | Implement `_session`. |
| [test_module_context_registration.py](test_module_context_registration.py#L77) | `_workspace` | `directory: Path` | `Workspace` | Implement `_workspace`. |
| [test_module_context_registration.py](test_module_context_registration.py#L81) | `_request` | `session: Session, workspace: Workspace, policy: ToolPolicy, role: str` | `ContextProviderRequest` | Implement `_request`. |
| [test_module_context_registration.py](test_module_context_registration.py#L91) | `PlanContextProviderTests.test_empty_plan_injects_nothing` | `None` | `None` | Implement `PlanContextProviderTests.test_empty_plan_injects_nothing`. |
| [test_module_context_registration.py](test_module_context_registration.py#L100) | `PlanContextProviderTests.test_plan_block_renders_tree_at_request_tail` | `None` | `None` | Implement `PlanContextProviderTests.test_plan_block_renders_tree_at_request_tail`. |
| [test_module_context_registration.py](test_module_context_registration.py#L125) | `PlanContextProviderTests.test_plan_update_reaches_the_next_request_without_rebuilding` | `None` | `None` | Implement `PlanContextProviderTests.test_plan_update_reaches_the_next_request_without_rebuilding`. |
| [test_module_context_registration.py](test_module_context_registration.py#L141) | `PlanContextProviderTests.test_truncation_is_declared_in_content_and_metadata` | `None` | `None` | Implement `PlanContextProviderTests.test_truncation_is_declared_in_content_and_metadata`. |
| [test_module_context_registration.py](test_module_context_registration.py#L162) | `ContextProviderRegistryTests.test_duplicate_registration_is_rejected` | `None` | `None` | Implement `ContextProviderRegistryTests.test_duplicate_registration_is_rejected`. |
| [test_module_context_registration.py](test_module_context_registration.py#L171) | `ContextProviderRegistryTests.test_empty_registration_identity_is_rejected` | `None` | `None` | Implement `ContextProviderRegistryTests.test_empty_registration_identity_is_rejected`. |
| [test_module_context_registration.py](test_module_context_registration.py#L177) | `ContextProviderRegistryTests.test_roles_and_tool_gates_filter_registrations` | `None` | `None` | Implement `ContextProviderRegistryTests.test_roles_and_tool_gates_filter_registrations`. |
| [test_module_context_registration.py](test_module_context_registration.py#L212) | `ContextProviderRegistryTests.test_shipped_registrations_follow_the_planning_grant` | `None` | `None` | Implement `ContextProviderRegistryTests.test_shipped_registrations_follow_the_planning_grant`. |
| [test_module_context_registration.py](test_module_context_registration.py#L244) | `ContextProviderRegistryTests.test_plan_sits_after_workspace_and_before_history` | `None` | `None` | Implement `ContextProviderRegistryTests.test_plan_sits_after_workspace_and_before_history`. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L27) | `_png` | `None` | `bytes` | Return one small valid PNG payload. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L41) | `NativeVisionPayloadTests._session` | `directory: str` | `tuple[AngelusCore, object]` | Create a Session owning a real attachment store. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L56) | `NativeVisionPayloadTests._handler` | `provider: str, resolver: Any` | `Any` | Build a real provider handler with a fake SDK client. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L72) | `NativeVisionPayloadTests._messages` | `metadata: dict, text: str` | `tuple[list, dict]` | Assemble one user turn referencing an already-stored attachment. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L87) | `NativeVisionPayloadTests.test_openai_wire_carries_durable_bytes` | `None` | `None` | OpenAI receives a base64 data URL built from the stored bytes. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L111) | `NativeVisionPayloadTests.test_anthropic_wire_carries_durable_bytes` | `None` | `None` | Anthropic receives a native base64 image source block. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L131) | `NativeVisionPayloadTests.test_request_snapshot_stays_byte_free` | `None` | `None` | The prepared request snapshot keeps references and never bytes. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L149) | `NativeVisionPayloadTests.test_text_only_turn_never_resolves_bytes` | `None` | `None` | A text-only turn keeps a plain string content and calls no resolver. |
| [test_note_scopes.py](test_note_scopes.py#L15) | `NoteScopeTests.test_scope_boundaries_and_no_project_creation` | `None` | `Any` | Unassigned Sessions have no Project store and Agent notes never leak. |
| [test_note_scopes.py](test_note_scopes.py#L35) | `NoteScopeTests.test_project_scope_follows_only_the_resolved_project_store` | `None` | `Any` | Two Sessions sharing one Project store read it; another Project never does. |
| [test_note_scopes.py](test_note_scopes.py#L52) | `NoteScopeTests.test_defaults_overrides_live_refresh_and_pins` | `None` | `Any` | Global injection needs an explicit read grant; pins stay independent. |
| [test_note_scopes.py](test_note_scopes.py#L80) | `NoteScopeTests.test_api_scopes_project_notes_and_policy` | `None` | `Any` | HTTP exposes Project notes for an assigned Session and keeps Agent rules. |
| [test_note_scopes.py](test_note_scopes.py#L112) | `NoteScopeTests.test_api_rejects_project_scope_for_unassigned_session` | `None` | `Any` | A legacy Session without project_id cannot use Project notes or policy. |
| [test_note_scopes.py](test_note_scopes.py#L148) | `NoteScopeTests.test_private_owner_cannot_escape_agent_directory` | `None` | `Any` | Agent names that would traverse the Session directory are rejected. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L14) | `NoteConcurrencyTests.test_pins_are_isolated_per_agent_and_scope` | `None` | `None` | Implement `NoteConcurrencyTests.test_pins_are_isolated_per_agent_and_scope`. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L35) | `NoteConcurrencyTests.test_concurrent_updates_of_different_fields_keep_both` | `None` | `None` | Implement `NoteConcurrencyTests.test_concurrent_updates_of_different_fields_keep_both`. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L71) | `NoteConcurrencyTests.test_revision_guard_lets_exactly_one_writer_win` | `None` | `None` | Implement `NoteConcurrencyTests.test_revision_guard_lets_exactly_one_writer_win`. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L107) | `NoteConcurrencyTests.test_delete_is_not_undone_by_a_concurrent_update` | `None` | `None` | Implement `NoteConcurrencyTests.test_delete_is_not_undone_by_a_concurrent_update`. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L137) | `NoteConcurrencyTests.test_rejected_validation_leaves_the_row_untouched` | `None` | `None` | Implement `NoteConcurrencyTests.test_rejected_validation_leaves_the_row_untouched`. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L149) | `NoteConcurrencyTests.test_contended_writers_apply_every_update_once` | `None` | `None` | Implement `NoteConcurrencyTests.test_contended_writers_apply_every_update_once`. |
| [test_paged_context_storage.py](test_paged_context_storage.py#L20) | `PagedContextStorageTests.test_save_load_and_page_without_full_context` | `None` | `None` | Restore all active entries for model continuity, but page at most 200. |
| [test_paged_context_storage.py](test_paged_context_storage.py#L48) | `PagedContextStorageTests.test_history_page_includes_compacted_archive_but_agent_load_does_not` | `None` | `None` | Archived rounds remain pageable without becoming active context. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L49) | `_documents` | `None` | `list[tuple[type, object]]` | Return one maximal fixture per persisted document. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L121) | `DocumentSchemaTests.test_every_document_is_its_own_schema` | `None` | `None` | Encoded keys are exactly the dataclass fields, in both directions. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L132) | `DocumentSchemaTests.test_a_field_the_reader_does_not_know_is_rejected` | `None` | `None` | Implement `DocumentSchemaTests.test_a_field_the_reader_does_not_know_is_rejected`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L143) | `StoreRoundTripTests.test_context_pointer_must_be_an_object` | `None` | `None` | Implement `StoreRoundTripTests.test_context_pointer_must_be_an_object`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L153) | `StoreRoundTripTests.test_context_editing_metadata_must_be_an_object` | `None` | `None` | Implement `StoreRoundTripTests.test_context_editing_metadata_must_be_an_object`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L163) | `StoreRoundTripTests.test_connector_catalog_and_secret_round_trip_through_disk` | `None` | `None` | Implement `StoreRoundTripTests.test_connector_catalog_and_secret_round_trip_through_disk`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L193) | `StoreRoundTripTests.test_connector_catalog_rejects_a_field_the_writer_never_emits` | `None` | `None` | Implement `StoreRoundTripTests.test_connector_catalog_rejects_a_field_the_writer_never_emits`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L207) | `StoreRoundTripTests.test_knowledge_document_round_trips_through_disk` | `None` | `None` | Implement `StoreRoundTripTests.test_knowledge_document_round_trips_through_disk`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L219) | `StoreRoundTripTests.test_session_preference_round_trips_through_disk` | `None` | `None` | Implement `StoreRoundTripTests.test_session_preference_round_trips_through_disk`. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L230) | `StoreRoundTripTests.test_console_blueprint_round_trips_through_disk` | `None` | `None` | Implement `StoreRoundTripTests.test_console_blueprint_round_trips_through_disk`. |
| [test_plugin_manager.py](test_plugin_manager.py#L21) | `PluginManagerTests.test_compiled_sidecar_plugin_root_override_is_used` | `None` | `None` | Packaged sidecars discover plugins from their extracted data root. |
| [test_plugin_manager.py](test_plugin_manager.py#L29) | `PluginManagerTests.test_release_sidecar_does_not_scan_repository_plugins` | `None` | `None` | Implement `PluginManagerTests.test_release_sidecar_does_not_scan_repository_plugins`. |
| [test_plugin_manager.py](test_plugin_manager.py#L33) | `PluginManagerTests.test_stale_onefile_path_is_rebound_to_current_bundle` | `None` | `None` | A registry from an earlier onefile extraction remains loadable. |
| [test_plugin_manager.py](test_plugin_manager.py#L56) | `PluginManagerTests.test_portable_managed_root_contains_all_plugin_state` | `None` | `None` | Portable packages, registry, and runtime data share one state tree. |
| [test_plugin_manager.py](test_plugin_manager.py#L67) | `PluginManagerTests.test_theme_pack_registers_settings_and_serves_only_whitelisted_css` | `None` | `None` | A theme pack exposes multiple skins without executable entry code. |
| [test_plugin_manager.py](test_plugin_manager.py#L105) | `PluginManagerTests.test_tool_plugin_registers_only_namespaced_provider_after_explicit_load` | `None` | `None` | A tool plugin executes only at load and publishes host namespaced tools. |
| [test_plugin_manager.py](test_plugin_manager.py#L139) | `PluginManagerTests.test_plugin_tools_obey_the_session_policy` | `None` | `None` | Revoking a plugin category must remove its Tools from the Agent. |
| [test_plugin_manager.py](test_plugin_manager.py#L181) | `PluginManagerTests.test_settings_schema_exposes_user_parameters_to_runtime` | `None` | `None` | Persist declared user parameters and expose them through runtime access. |
| [test_plugin_manager.py](test_plugin_manager.py#L215) | `PluginManagerTests.test_declarative_panel_validates_inputs_and_invokes_registered_action` | `None` | `None` | Render-safe panel declarations dispatch only matching plugin actions. |
| [test_plugin_manager.py](test_plugin_manager.py#L251) | `PluginManagerTests.test_sensitive_panel_field_is_transient_and_settings_remain_secret_free` | `None` | `None` | Allow a password panel field without permitting persisted secrets. |
| [test_plugin_manager.py](test_plugin_manager.py#L284) | `PluginManagerTests.test_gzctf_migration_loads_provider_and_sensitive_login_panel` | `None` | `None` | Load the migrated bundled GZCTF plugin through the v1 runtime. |
| [test_plugin_manager.py](test_plugin_manager.py#L304) | `PluginManagerTests.test_development_packages_are_discovered_and_can_be_loaded` | `None` | `None` | Repository-style development packages remain inert until enabled. |
| [test_plugin_manager.py](test_plugin_manager.py#L334) | `PluginManagerTests.test_repository_plugin_manifests_match_current_contract` | `None` | `None` | Every bundled source plugin is valid and POFP tools can publish. |
| [test_plugin_manager.py](test_plugin_manager.py#L355) | `_json` | `path: Path, value: object` | `None` | Write a test fixture manifest. |
| [test_project_isolation.py](test_project_isolation.py#L33) | `_workspace` | `root: Path, name: str` | `Path` | Create one user project directory for a test Session. |
| [test_project_isolation.py](test_project_isolation.py#L40) | `_grant` | `core: AngelusCore, session_id: str, sources: list[str]` | `None` | Persist legacy cross-Session grants for one Session profile. |
| [test_project_isolation.py](test_project_isolation.py#L48) | `_tools` | `core: AngelusCore, session_id: str` | `dict[str, object]` | Materialize Session-memory tools for one Session coordinator. |
| [test_project_isolation.py](test_project_isolation.py#L58) | `SessionMemoryProjectIsolationTests._core` | `root: Path` | `AngelusCore` | Implement `SessionMemoryProjectIsolationTests._core`. |
| [test_project_isolation.py](test_project_isolation.py#L67) | `SessionMemoryProjectIsolationTests.test_cross_project_grants_reject_every_session_memory_tool` | `None` | `None` | A grant naming another project's Session cannot read, copy or handoff. |
| [test_project_isolation.py](test_project_isolation.py#L86) | `SessionMemoryProjectIsolationTests.test_default_search_scans_only_same_project_grants` | `None` | `None` | An implicit search skips granted Sessions outside the caller's project. |
| [test_project_isolation.py](test_project_isolation.py#L101) | `SessionMemoryProjectIsolationTests.test_same_project_source_still_needs_its_own_grant` | `None` | `None` | The project boundary adds to the profile grant; it never replaces it. |
| [test_project_isolation.py](test_project_isolation.py#L112) | `SessionMemoryProjectIsolationTests.test_unassigned_session_matches_only_itself` | `None` | `None` | An unassigned legacy Session cannot reach any other Session. |
| [test_project_isolation.py](test_project_isolation.py#L131) | `ArtifactPathConfinementTests._core` | `root: Path` | `AngelusCore` | Implement `ArtifactPathConfinementTests._core`. |
| [test_project_isolation.py](test_project_isolation.py#L138) | `ArtifactPathConfinementTests._forget_snapshot` | `core: AngelusCore, session_id: str` | `None` | Implement `ArtifactPathConfinementTests._forget_snapshot`. |
| [test_project_isolation.py](test_project_isolation.py#L143) | `ArtifactPathConfinementTests._store` | `core: AngelusCore` | `SessionMemoryStore` | Implement `ArtifactPathConfinementTests._store`. |
| [test_project_isolation.py](test_project_isolation.py#L149) | `ArtifactPathConfinementTests.test_manifest_traversal_and_absolute_paths_are_rejected` | `None` | `None` | A user-editable manifest cannot point an artifact copy outside the project. |
| [test_project_isolation.py](test_project_isolation.py#L178) | `ArtifactPathConfinementTests.test_symlink_escape_and_invalid_digest_are_rejected` | `None` | `None` | A symlink target outside the project and an unsafe digest never copy. |
| [test_project_isolation.py](test_project_isolation.py#L210) | `ArtifactPathConfinementTests.test_confined_artifact_copies_with_a_valid_digest` | `None` | `None` | A legitimate manifest entry still copies its immutable readonly bytes. |
| [test_project_notes.py](test_project_notes.py#L31) | `_workspace` | `root: Path, name: str` | `Path` | Create one user project directory for a test Session. |
| [test_project_notes.py](test_project_notes.py#L38) | `_tools` | `core: AngelusCore, session_id: str, agent: str` | `dict[str, object]` | Materialize the note tools for one Session Agent. |
| [test_project_notes.py](test_project_notes.py#L45) | `_provider` | `core: AngelusCore, session_id: str, agent: str` | `Any` | Build the real note context provider bound to one Session Agent. |
| [test_project_notes.py](test_project_notes.py#L55) | `_context_text` | `provider: Any` | `str` | Join the provider's injected blocks into one searchable string. |
| [test_project_notes.py](test_project_notes.py#L63) | `ProjectNoteScopeTests._core` | `root: Path` | `AngelusCore` | Implement `ProjectNoteScopeTests._core`. |
| [test_project_notes.py](test_project_notes.py#L72) | `ProjectNoteScopeTests.test_project_notes_are_shared_inside_one_project_only` | `None` | `None` | Same-project Sessions read Project notes; another project stays empty. |
| [test_project_notes.py](test_project_notes.py#L93) | `ProjectNoteScopeTests.test_note_tools_accept_no_caller_supplied_project_id` | `None` | `None` | Project storage cannot be steered by a model argument. |
| [test_project_notes.py](test_project_notes.py#L102) | `ProjectNoteScopeTests.test_unassigned_legacy_session_has_no_project_notes` | `None` | `None` | A legacy Session without project_id cannot use Project note scope. |
| [test_project_notes.py](test_project_notes.py#L126) | `ProjectNoteScopeTests.test_move_stops_old_project_notes_and_clears_project_pins` | `None` | `None` | Moving a Session follows the new Project store only. |
| [test_project_notes.py](test_project_notes.py#L148) | `GlobalNoteAuthorizationTests._core` | `root: Path` | `AngelusCore` | Implement `GlobalNoteAuthorizationTests._core`. |
| [test_project_notes.py](test_project_notes.py#L156) | `GlobalNoteAuthorizationTests.test_agent_tools_need_explicit_read_and_write_grants` | `None` | `None` | Read and write grants are independent and never cross projects. |
| [test_project_notes.py](test_project_notes.py#L189) | `GlobalNoteAuthorizationTests.test_user_http_management_keeps_user_permission` | `None` | `None` | The user note UI can still manage Global notes without Agent grants. |
| [test_project_notes.py](test_project_notes.py#L204) | `GlobalNoteAuthorizationTests.test_global_injection_requires_read_grant_and_enabled_index` | `None` | `None` | Global index rows need both the project read grant and the index switch. |
| [test_project_notes.py](test_project_notes.py#L238) | `ProjectNoteIndexPolicyTests._core` | `root: Path` | `AngelusCore` | Implement `ProjectNoteIndexPolicyTests._core`. |
| [test_project_notes.py](test_project_notes.py#L246) | `ProjectNoteIndexPolicyTests._policy` | `core: AngelusCore, session_id: str, agent_name: str` | `NoteIndexPolicy` | Implement `ProjectNoteIndexPolicyTests._policy`. |
| [test_project_notes.py](test_project_notes.py#L254) | `ProjectNoteIndexPolicyTests.test_effective_resolves_global_project_and_agent_layers` | `None` | `None` | Project override beats the Global default; Agent override beats both. |
| [test_project_notes.py](test_project_notes.py#L280) | `ProjectNoteIndexPolicyTests.test_project_notes_reach_the_agent_index_and_toggle_independently` | `None` | `None` | A Project note is indexed for same-project Agents unless switched off. |
| [test_project_notes.py](test_project_notes.py#L293) | `ProjectNoteIndexPolicyTests.test_policy_write_layers_require_their_owner` | `None` | `None` | Unassigned Project and missing Agent layers are rejected. |
| [test_project_notes.py](test_project_notes.py#L309) | `ProjectNoteIndexPolicyTests.test_project_note_index_http_routes_and_session_projection` | `None` | `None` | Project policy routes validate input and reflect in Session projections. |
| [test_projects_persistence.py](test_projects_persistence.py#L25) | `_core` | `root: Path` | `AngelusCore` | Build one fresh host over a shared state root. |
| [test_projects_persistence.py](test_projects_persistence.py#L30) | `_catalog` | `root: Path` | `dict[str, object]` | Read the committed catalog JSON document. |
| [test_projects_persistence.py](test_projects_persistence.py#L35) | `_note_pin_scopes` | `state_path: Path` | `list[str]` | Return stored NoteStore pin scopes for one session database. |
| [test_projects_persistence.py](test_projects_persistence.py#L44) | `ProjectCatalogTests.test_new_session_defaults_to_unassigned_in_the_same_commit` | `None` | `None` | A session without project_id commits as unassigned without creating a project. |
| [test_projects_persistence.py](test_projects_persistence.py#L59) | `ProjectCatalogTests.test_explicit_project_must_exist_and_be_active` | `None` | `None` | Unknown or archived project IDs never receive a new Session. |
| [test_projects_persistence.py](test_projects_persistence.py#L79) | `ProjectCatalogTests.test_project_lifecycle_persists_across_restart` | `None` | `None` | Create, rename, archive and unarchive are durable catalog commits. |
| [test_projects_persistence.py](test_projects_persistence.py#L104) | `ProjectCatalogTests.test_empty_projects_can_be_deleted_but_non_empty_projects_cannot` | `None` | `None` | Deletion is limited to empty, explicitly confirmed projects. |
| [test_projects_persistence.py](test_projects_persistence.py#L134) | `ProjectCatalogTests.test_move_rejects_running_session_and_clears_project_note_pins` | `None` | `None` | Ownership moves only idle sessions and drop stale project note pins. |
| [test_projects_persistence.py](test_projects_persistence.py#L168) | `ProjectCatalogTests.test_move_session_supports_unassign_reassign_and_is_idempotent` | `None` | `None` | An idle Session can leave and rejoin projects without losing pins. |
| [test_projects_persistence.py](test_projects_persistence.py#L215) | `ProjectCatalogTests.test_move_session_validates_targets` | `None` | `None` | Unknown or archived targets are rejected and unassigned sessions can rejoin. |
| [test_projects_persistence.py](test_projects_persistence.py#L233) | `ProjectCatalogTests.test_navigation_pins_are_ordered_idempotent_and_cleaned_with_targets` | `None` | `None` | Pins reference existing targets only and dense positions are preserved. |
| [test_projects_persistence.py](test_projects_persistence.py#L270) | `ProjectCatalogTests.test_v1_catalog_reads_legacy_sessions_as_unassigned` | `None` | `None` | Old records stay unassigned and upgrade to schema2 on the next write. |
| [test_projects_persistence.py](test_projects_persistence.py#L307) | `ProjectApiTests.test_project_session_and_pin_routes` | `None` | `None` | Routes validate targets and return the documented projections. |
| [test_projects_persistence.py](test_projects_persistence.py#L386) | `ProjectApiTests.test_running_session_move_returns_conflict` | `None` | `None` | A live execution blocks the cross-project move with HTTP409. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L21) | `RunGraphProjectionTests.test_projects_checkpoint_and_journal_into_normalized_states` | `None` | `None` | Implement `RunGraphProjectionTests.test_projects_checkpoint_and_journal_into_normalized_states`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L56) | `RunGraphProjectionTests.test_live_snapshot_overlays_latest_attempt_without_changing_history_source` | `None` | `None` | Implement `RunGraphProjectionTests.test_live_snapshot_overlays_latest_attempt_without_changing_history_source`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L79) | `RunGraphProjectionTests.test_recovery_requires_verified_run_graph_checkpoint` | `None` | `None` | Implement `RunGraphProjectionTests.test_recovery_requires_verified_run_graph_checkpoint`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L109) | `RunGraphProjectionTests.test_events_are_standardized_without_the_raw_journal_envelope` | `None` | `None` | Implement `RunGraphProjectionTests.test_events_are_standardized_without_the_raw_journal_envelope`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L138) | `RunGraphCheckpointReplayTests._write_attempt` | `root: Path, events: list[dict[str, object]], checkpoint: dict[str, object] \| None, execution_id: str` | `Path` | Implement `RunGraphCheckpointReplayTests._write_attempt`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L152) | `RunGraphCheckpointReplayTests._reference` | `events: list[dict[str, object]], execution_id: str` | `dict[str, object]` | Implement `RunGraphCheckpointReplayTests._reference`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L159) | `RunGraphCheckpointReplayTests._facts` | `None` | `list[dict[str, object]]` | Implement `RunGraphCheckpointReplayTests._facts`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L171) | `RunGraphCheckpointReplayTests.test_project_resumes_tail_from_cursor_without_skipping_interleaved_facts` | `None` | `None` | Implement `RunGraphCheckpointReplayTests.test_project_resumes_tail_from_cursor_without_skipping_interleaved_facts`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L186) | `RunGraphCheckpointReplayTests.test_events_replays_from_start_when_cursor_precedes_checkpoint` | `None` | `None` | Implement `RunGraphCheckpointReplayTests.test_events_replays_from_start_when_cursor_precedes_checkpoint`. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L202) | `RunGraphCheckpointReplayTests.test_journal_reader_seeks_checkpointed_seq_without_decoding_prefix` | `None` | `Any` | Implement `RunGraphCheckpointReplayTests.test_journal_reader_seeks_checkpointed_seq_without_decoding_prefix`. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L27) | `_BlockingSwarm.request_shutdown` | `None` | `None` | Record the legacy scheduler shutdown call that must not be used here. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L31) | `_BlockingSwarm.add_hook` | `hook: object` | `None` | Retain the attempt journal hook supplied by the service. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L35) | `_BlockingSwarm.remove_hook` | `hook: object` | `bool` | Remove one retained hook, reporting whether it was registered. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L42) | `_BlockingSwarm.view_snapshot` | `None` | `dict[str, object]` | Return a minimal live topology so control resolves a target Agent. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L46) | `_BlockingSwarm.run` | `_message: object, control: object, entry_agent: str \| None` | `dict[str, object]` | Signal entry and block until the test releases the attempt. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L53) | `_install_active` | `directory: str` | `tuple[AngelusCore, object, _BlockingSwarm]` | Create one Session with a live, blocking execution attempt. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L76) | `_client` | `core: AngelusCore` | `TestClient` | Build a route client bound to one already-constructed core. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L83) | `test_cooperative_stop_uses_shared_control_without_short_circuiting_graph` | `None` | `None` | Graceful stop routes through the attempt controller and never forces the graph. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L103) | `test_force_stop_uses_control_and_persists_force_stopping` | `None` | `None` | Forced stop sets the cancellation event and persists ``force_stopping``. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L44) | `_stop_polling` | `*_args: object, **_kwargs: object` | `None` | Implement `_stop_polling`. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L48) | `_lifetime` | `response: object` | `str` | Drive one SSE generator until its first poll or its early return. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L70) | `_status` | `state: ExecutionState` | `SimpleNamespace` | Build the minimal snapshot the routes and the wire flag both read. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L78) | `_request` | `service: object, status: object` | `SimpleNamespace` | Wrap a fake projection service in the request shape the routes expect. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L87) | `_graph_lifetime` | `state: ExecutionState` | `str` | Return whether ``/graph/events`` keeps following an attempt in ``state``. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L102) | `_lifecycle_lifetime` | `state: ExecutionState` | `str` | Return whether ``/events/stream`` keeps following an attempt in ``state``. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L120) | `ActiveStateTableTests.test_active_states_are_the_non_terminal_states` | `None` | `None` | Every non-terminal state is active; idle and terminals are not. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L126) | `ActiveStateTableTests.test_active_table_matches_every_declared_state` | `None` | `None` | The table is exhaustive: no state is silently missing or extra. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L132) | `ActiveStateTableTests.test_accepts_wire_strings_and_enum_members` | `None` | `None` | Both the canonical enum and its lowercase wire string are understood. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L138) | `ActiveStateTableTests.test_run_status_wire_flag_uses_the_same_table` | `None` | `None` | ``/api/runs/{id}/status`` reports ``active`` from the same contract. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L154) | `StreamFollowsActiveStatesTests.test_graph_events_follows_exactly_the_active_states` | `None` | `None` | ``/graph/events`` survives every active state and closes on terminals. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L161) | `StreamFollowsActiveStatesTests.test_events_stream_follows_exactly_the_active_states` | `None` | `None` | ``/events/stream`` survives every active state and closes on terminals. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L168) | `StreamFollowsActiveStatesTests.test_swarm_startup_states_do_not_close_either_stream` | `None` | `None` | The preparation phases a swarm passes through keep both streams open. |
| [test_session_artifacts.py](test_session_artifacts.py#L16) | `SessionArtifactStoreTests._store` | `root: Path` | `tuple[SessionArtifactStore, SessionExecutor[object]]` | Implement `SessionArtifactStoreTests._store`. |
| [test_session_artifacts.py](test_session_artifacts.py#L24) | `SessionArtifactStoreTests.test_large_result_is_complete_on_disk_and_history_gets_a_reference` | `None` | `None` | Implement `SessionArtifactStoreTests.test_large_result_is_complete_on_disk_and_history_gets_a_reference`. |
| [test_session_artifacts.py](test_session_artifacts.py#L39) | `SessionArtifactStoreTests.test_read_rejects_oversized_range_instead_of_clipping_it` | `None` | `None` | Implement `SessionArtifactStoreTests.test_read_rejects_oversized_range_instead_of_clipping_it`. |
| [test_session_artifacts.py](test_session_artifacts.py#L50) | `SessionArtifactStoreTests.test_ref_cannot_escape_its_session` | `None` | `None` | Implement `SessionArtifactStoreTests.test_ref_cannot_escape_its_session`. |
| [test_session_console.py](test_session_console.py#L49) | `_Journal.append` | `event_type: str, data: dict[str, object], **_kwargs: object` | `None` | Implement `_Journal.append`. |
| [test_session_console.py](test_session_console.py#L63) | `_Execution.snapshot` | `None` | `SimpleNamespace` | Return an active attempt so topology tools take the live path. |
| [test_session_console.py](test_session_console.py#L70) | `_Swarm.view_snapshot` | `None` | `SwarmViewSnapshot` | Return the topology the gateway expects from a live swarm. |
| [test_session_console.py](test_session_console.py#L83) | `_Swarm.dynamic_add_connection` | `source: str, target: str` | `str` | Implement `_Swarm.dynamic_add_connection`. |
| [test_session_console.py](test_session_console.py#L84) | `_Swarm.dynamic_remove_connection` | `source: str, target: str` | `str` | Implement `_Swarm.dynamic_remove_connection`. |
| [test_session_console.py](test_session_console.py#L85) | `_Swarm.dynamic_set_mapper` | `agent: str, mode: str` | `str` | Implement `_Swarm.dynamic_set_mapper`. |
| [test_session_console.py](test_session_console.py#L86) | `_Swarm.dynamic_set_router` | `agent: str, targets: list[str]` | `str` | Implement `_Swarm.dynamic_set_router`. |
| [test_session_console.py](test_session_console.py#L92) | `_PreviewHandler.prepare_tools` | `_tools: object` | `list[object]` | Return an empty schema list for the isolated preview test. |
| [test_session_console.py](test_session_console.py#L107) | `SessionConsoleTests.test_restart_restores_topology_and_rejects_cycle` | `None` | `None` | The persisted blueprint is recovered without a connector or secret. |
| [test_session_console.py](test_session_console.py#L125) | `SessionConsoleTests.test_worker_removal_cleans_router_targets` | `None` | `None` | Removing a worker leaves no invalid persisted router target behind. |
| [test_session_console.py](test_session_console.py#L138) | `SessionConsoleTests.test_plan_and_dynamic_connection_tools_share_one_state_and_journal` | `None` | `None` | Agent tools persist the plan/topology and append no secret-bearing data. |
| [test_session_console.py](test_session_console.py#L157) | `SessionConsoleTests.test_live_topology_rejection_restores_the_blueprint` | `None` | `None` | A live graph rejection leaves the durable blueprint unchanged. |
| [test_session_console.py](test_session_console.py#L178) | `SessionConsoleTests.test_permissions_omit_disabled_tools_from_agent_registration` | `None` | `None` | A persisted false permission removes its Tool before model exposure. |
| [test_session_console.py](test_session_console.py#L189) | `SessionConsoleTests.test_restart_projects_persisted_agent_context_into_chat_messages` | `None` | `None` | The chat endpoint source survives restart without legacy transcripts. |
| [test_session_console.py](test_session_console.py#L209) | `SessionConsoleTests.test_chat_messages_preserve_per_response_usage_metadata` | `None` | `None` | A saved assistant turn retains its own primary-call observability. |
| [test_session_console.py](test_session_console.py#L244) | `SessionConsoleTests.test_chat_messages_project_full_tool_payloads` | `None` | `None` | The chat view restores each tool call's full arguments and result. |
| [test_session_console.py](test_session_console.py#L297) | `SessionConsoleTests.test_runtime_registry_exposes_and_materializes_project_shell` | `None` | `None` | Shell is both catalog-visible and a real authorized Agent Tool. |
| [test_session_console.py](test_session_console.py#L330) | `SessionConsoleTests.test_steering_projection_rebuilds_recipient_delivery_state` | `None` | `None` | One journaled steering command becomes one durable UI record. |
| [test_session_console.py](test_session_console.py#L361) | `SessionConsoleTests.test_detached_previews_restore_context_without_dispatch_or_writes` | `None` | `None` | Both previews compose from checkpoint state without saving the draft. |
| [test_session_console.py](test_session_console.py#L404) | `SessionConsoleTests.test_request_preview_keeps_handler_slots_that_are_empty` | `None` | `None` | A compacted window emits no current_input block, but keeps its slot. |
| [test_session_console.py](test_session_console.py#L455) | `SessionConsoleTests.test_usage_series_projects_per_round_points_and_compactions` | `None` | `None` | Per-round journal facts become chart points without a runtime Agent. |
| [test_session_console.py](test_session_console.py#L513) | `SessionConsoleTests.test_usage_projection_separates_the_newest_run_from_lifetime` | `None` | `None` | A cache-hit rate divides primary calls of one execution, not history. |
| [test_session_console.py](test_session_console.py#L579) | `_first_stream_chunk` | `response: object` | `str` | Return only the first SSE chunk so a running stream can be inspected. |
| [test_session_console.py](test_session_console.py#L600) | `GraphEventStreamTests._core_with_completed_attempt` | `root: Path` | `AngelusCore` | Build one Session whose terminal attempt has durable journal facts. |
| [test_session_console.py](test_session_console.py#L612) | `GraphEventStreamTests.test_graph_events_sse_frames_use_real_newlines` | `None` | `None` | Raw HTTP bytes are id/data frames separated by real blank lines. |
| [test_session_console.py](test_session_console.py#L635) | `GraphEventStreamTests.test_keep_alive_frame_uses_real_newlines_while_running` | `None` | `None` | An idle poll while the attempt runs emits a real newline keep-alive. |
| [test_session_console.py](test_session_console.py#L652) | `GraphEventStreamTests.test_events_stream_initializes_ephemeral_cursor_before_live_poll` | `None` | `None` | A running stream with no durable events must not raise UnboundLocalError. |
| [test_session_console.py](test_session_console.py#L704) | `JournalProjectionCacheTests._service` | `root: Path` | `tuple[ConsoleProjectionService, ExecutionJournal]` | Implement `JournalProjectionCacheTests._service`. |
| [test_session_console.py](test_session_console.py#L709) | `JournalProjectionCacheTests.test_steering_projection_reads_only_appended_journal_bytes` | `None` | `None` | Implement `JournalProjectionCacheTests.test_steering_projection_reads_only_appended_journal_bytes`. |
| [test_session_console.py](test_session_console.py#L739) | `JournalProjectionCacheTests.test_steering_cache_observes_new_execution_identity` | `None` | `Any` | Implement `JournalProjectionCacheTests.test_steering_cache_observes_new_execution_identity`. |
| [test_session_console.py](test_session_console.py#L749) | `JournalProjectionCacheTests.test_events_page_streams_from_cursor_with_bounded_lookahead` | `None` | `None` | Implement `JournalProjectionCacheTests.test_events_page_streams_from_cursor_with_bounded_lookahead`. |
| [test_session_console.py](test_session_console.py#L775) | `JournalProjectionCacheTests.test_events_strip_legacy_remote_request_bodies` | `None` | `None` | A legacy journal body is reduced to its content-free index on read. |
| [test_session_console.py](test_session_console.py#L809) | `JournalProjectionCacheTests.test_events_leave_non_request_events_intact` | `None` | `None` | Sanitizing remote requests must not rewrite other journal facts. |
| [test_session_console.py](test_session_console.py#L817) | `JournalProjectionCacheTests.test_events_surface_terminal_failure_reason` | `None` | `None` | A failed run must expose its real reason, not one bare phrase. |
| [test_session_console.py](test_session_console.py#L827) | `JournalProjectionCacheTests.test_events_keep_generic_phrase_when_failure_has_no_reason` | `None` | `None` | A reason-less terminal fact still falls back to the generic phrase. |
| [test_session_console.py](test_session_console.py#L835) | `JournalProjectionCacheTests.test_events_classify_plan_and_graph_sources_for_frontend_reloads` | `None` | `None` | Plan mutations must carry source=="plan" so the panel auto-reloads. |
| [test_session_console.py](test_session_console.py#L860) | `JournalProjectionCacheTests.test_events_reduce_llm_request_to_a_content_free_index` | `None` | `None` | A live llm_request keeps only round/sampling/backend/tool names. |
| [test_session_console.py](test_session_console.py#L894) | `JournalProjectionCacheTests.test_events_strip_new_format_request_content` | `None` | `None` | A new-format ``request_content`` sibling never reaches the trace page. |
| [test_session_console.py](test_session_console.py#L944) | `CallLedgerProjectionTests._service` | `root: Any` | `Any` | Implement `CallLedgerProjectionTests._service`. |
| [test_session_console.py](test_session_console.py#L948) | `CallLedgerProjectionTests.test_calls_project_attempts_usage_and_internal_entries` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_calls_project_attempts_usage_and_internal_entries`. |
| [test_session_console.py](test_session_console.py#L962) | `CallLedgerProjectionTests.test_list_does_not_read_request_or_output_bodies` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_list_does_not_read_request_or_output_bodies`. |
| [test_session_console.py](test_session_console.py#L975) | `CallLedgerProjectionTests.test_window_stats_and_clamping` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_window_stats_and_clamping`. |
| [test_session_console.py](test_session_console.py#L983) | `CallLedgerProjectionTests.test_calls_use_entities_without_replaying_journal` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_calls_use_entities_without_replaying_journal`. |
| [test_session_console.py](test_session_console.py#L991) | `CallLedgerProjectionTests.test_caller_mutation_does_not_change_persisted_calls` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_caller_mutation_does_not_change_persisted_calls`. |
| [test_session_console.py](test_session_console.py#L997) | `CallLedgerProjectionTests.test_detail_and_complete_request_are_not_truncated` | `None` | `Any` | Implement `CallLedgerProjectionTests.test_detail_and_complete_request_are_not_truncated`. |
| [test_session_console.py](test_session_console.py#L1014) | `FrontendContextLoadTests._read` | `relative: str` | `str` | Implement `FrontendContextLoadTests._read`. |
| [test_session_console.py](test_session_console.py#L1018) | `FrontendContextLoadTests.test_initial_message_page_is_bounded_below_server_cap` | `None` | `None` | Implement `FrontendContextLoadTests.test_initial_message_page_is_bounded_below_server_cap`. |
| [test_session_console.py](test_session_console.py#L1025) | `FrontendContextLoadTests.test_context_dialog_tabs_hydrate_lazily` | `None` | `None` | Implement `FrontendContextLoadTests.test_context_dialog_tabs_hydrate_lazily`. |
| [test_session_console.py](test_session_console.py#L1036) | `FrontendContextLoadTests.test_per_round_tool_chips_render_in_the_calls_tab_only` | `None` | `None` | Implement `FrontendContextLoadTests.test_per_round_tool_chips_render_in_the_calls_tab_only`. |
| [test_session_console.py](test_session_console.py#L1076) | `FrontendContextLoadTests.test_chat_view_renders_tool_payloads` | `None` | `None` | Implement `FrontendContextLoadTests.test_chat_view_renders_tool_payloads`. |
| [test_session_console.py](test_session_console.py#L1091) | `FrontendContextLoadTests.test_chat_view_cache_buster_is_bumped` | `None` | `None` | Implement `FrontendContextLoadTests.test_chat_view_cache_buster_is_bumped`. |
| [test_session_console.py](test_session_console.py#L1097) | `FrontendContextLoadTests.test_static_cache_buster_is_bumped` | `None` | `None` | Implement `FrontendContextLoadTests.test_static_cache_buster_is_bumped`. |
| [test_session_console.py](test_session_console.py#L1104) | `FrontendContextLoadTests.test_plan_mutations_trigger_a_plan_reload` | `None` | `None` | ``plan:*`` lifecycle facts must schedule the debounced plan reload. |
| [test_session_console.py](test_session_console.py#L1120) | `FrontendContextLoadTests.test_legacy_chat_handler_also_reloads_on_plan_mutations` | `None` | `None` | The legacy chat.js handler must mirror the plan-prefix guard. |
| [test_session_console.py](test_session_console.py#L1131) | `FrontendContextLoadTests.test_round_content_renders_readable_request_messages` | `None` | `None` | The per-round input block renders the literal model:/messages: layout. |
| [test_session_console.py](test_session_console.py#L1148) | `FrontendContextLoadTests.test_calls_tab_is_wired_to_the_journal_ledger` | `None` | `None` | Implement `FrontendContextLoadTests.test_calls_tab_is_wired_to_the_journal_ledger`. |
| [test_session_materialization.py](test_session_materialization.py#L21) | `SessionMaterializationTests.setUp` | `None` | `None` | Create a fresh Session with a catalog connector and no default binding. |
| [test_session_materialization.py](test_session_materialization.py#L33) | `SessionMaterializationTests.tearDown` | `None` | `None` | Remove temporary data; these tests never use the user's state root. |
| [test_session_materialization.py](test_session_materialization.py#L38) | `SessionMaterializationTests.test_explicit_connector_materializes_coordinator_without_default` | `None` | `None` | A per-run selection reaches graph assembly without becoming a saved default. |
| [test_session_materialization.py](test_session_materialization.py#L45) | `SessionMaterializationTests.test_cached_role_with_empty_graph_is_repaired` | `None` | `None` | Recover the inconsistent in-memory state left by the original failure. |
| [test_session_materialization.py](test_session_materialization.py#L53) | `SessionMaterializationTests.test_failed_materialization_is_dirty_and_retry_rebuilds` | `None` | `None` | A graph construction error cannot mark a cached role ready for execution. |
| [test_session_materialization.py](test_session_materialization.py#L65) | `SessionMaterializationTests.test_explicit_connector_overrides_default_for_workers_too` | `None` | `None` | Every node in the prepared graph uses the same selected connector. |
| [test_session_materialization.py](test_session_materialization.py#L80) | `SessionMaterializationTests.test_http_first_selected_coordinator_run_records_a_real_dispatch` | `None` | `None` | Submit the screenshot's flow through HTTP and require model and trace evidence. |
| [test_session_memory_concurrency.py](test_session_memory_concurrency.py#L14) | `SessionMemoryConcurrencyTests.test_concurrent_snapshots_get_distinct_generations` | `None` | `None` | Implement `SessionMemoryConcurrencyTests.test_concurrent_snapshots_get_distinct_generations`. |
| [test_settings_service.py](test_settings_service.py#L17) | `SettingsServiceTests.test_connector_secret_never_appears_in_public_catalog` | `None` | `None` | Connector metadata is readable while its API key stays separate. |
| [test_settings_service.py](test_settings_service.py#L33) | `SettingsServiceTests.test_session_profile_is_session_owned_and_can_restore_inheritance` | `None` | `None` | A full Session override survives global changes until explicitly cleared. |
| [test_settings_service.py](test_settings_service.py#L56) | `SettingsServiceTests.test_saved_connector_materializes_required_coordinator_before_run` | `None` | `None` | Every Session reserves coordinator and builds it from saved profile state. |
| [test_settings_service.py](test_settings_service.py#L105) | `SettingsServiceTests.test_request_timeout_defaults_and_rejects_invalid_values` | `None` | `None` | Implement `SettingsServiceTests.test_request_timeout_defaults_and_rejects_invalid_values`. |
| [test_settings_service.py](test_settings_service.py#L116) | `SettingsServiceTests.test_agent_overrides_are_persisted_and_validated` | `None` | `None` | Implement `SettingsServiceTests.test_agent_overrides_are_persisted_and_validated`. |
| [test_settings_service.py](test_settings_service.py#L132) | `SettingsServiceTests.test_context_block_order_is_persisted_and_accepts_unknown_sources` | `None` | `None` | A saved order survives a provider that is absent on this machine. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L19) | `_Worker.add_hook` | `hook: object` | `None` | Implement `_Worker.add_hook`. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L24) | `SubagentPromptTests.test_instruction_is_appended_at_the_end_once` | `None` | `None` | Implement `SubagentPromptTests.test_instruction_is_appended_at_the_end_once`. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L33) | `SubagentPromptTests.test_blank_prompt_uses_the_instruction` | `None` | `None` | Implement `SubagentPromptTests.test_blank_prompt_uses_the_instruction`. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L39) | `SubagentPromptTests.test_dispatch_task_extends_the_worker_system_prompt` | `None` | `None` | Implement `SubagentPromptTests.test_dispatch_task_extends_the_worker_system_prompt`. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L54) | `SubagentPromptTests.test_render_assignment_labels_handoff_as_coordinator_context` | `None` | `None` | Implement `SubagentPromptTests.test_render_assignment_labels_handoff_as_coordinator_context`. |
| [test_swarm_graph_concurrency.py](test_swarm_graph_concurrency.py#L24) | `SwarmGraphConcurrencyTests._core` | `directory: str` | `AngelusCore` | Build one Session with a coordinator and a connector-backed profile. |
| [test_swarm_graph_concurrency.py](test_swarm_graph_concurrency.py#L50) | `SwarmGraphConcurrencyTests.test_concurrent_add_agent_keeps_every_worker` | `None` | `None` | Six parallel adds must all reach the durable blueprint. |
| [test_swarm_graph_concurrency.py](test_swarm_graph_concurrency.py#L72) | `SwarmGraphConcurrencyTests.test_rejected_add_does_not_erase_a_concurrent_success` | `None` | `None` | A duplicate rejection must not roll back another thread's worker. |
| [test_swarm_graph_concurrency.py](test_swarm_graph_concurrency.py#L95) | `SwarmGraphConcurrencyTests.test_concurrent_connections_keep_both_edges` | `None` | `None` | Two parallel edge additions must both persist. |
| [test_swarm_graph_control_nodes.py](test_swarm_graph_control_nodes.py#L22) | `_Agent.add_hook` | `hook: object` | `None` | Retain hooks installed by graph registration. |
| [test_swarm_graph_control_nodes.py](test_swarm_graph_control_nodes.py#L30) | `SwarmGraphControlNodesTests.test_live_typed_snapshot_preserves_dynamic_worker_over_blueprint` | `None` | `None` | A dispatched live worker must not be hidden by the durable fallback. |
| [test_swarm_graph_control_nodes.py](test_swarm_graph_control_nodes.py#L81) | `SwarmGraphControlNodesTests.test_dynamic_remove_clears_node_state_but_keeps_task_audit` | `None` | `None` | Removing a dynamic worker drops UI state without losing its task. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L30) | `_Execution.snapshot` | `None` | `SimpleNamespace` | Return an active attempt so ``_is_live`` is true. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L45) | `_LiveSwarm.view_snapshot` | `None` | `SwarmViewSnapshot` | Return an empty live view accepted by the gateway. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L56) | `_LiveSwarm.dynamic_add_agent` | `name: str, _agent: object, created_by: str \| None` | `str` | Accept one live node unless the test flips ``reject``. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L63) | `_LiveSwarm.dynamic_remove_agent` | `name: str` | `str` | Record live rollback of a node. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L70) | `SwarmGraphLiveConcurrencyTests._core` | `directory: str` | `AngelusCore` | Build a Session whose attempt is active and whose projector is inert. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L87) | `SwarmGraphLiveConcurrencyTests.test_live_add_persists_the_blueprint_and_the_live_node` | `None` | `None` | An accepted live mutation reaches both the durable and live graphs. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L105) | `SwarmGraphLiveConcurrencyTests.test_live_rejection_removes_the_node_it_added` | `None` | `None` | A live rejection restores the blueprint and rolls back the live node. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L123) | `SwarmGraphLiveConcurrencyTests.test_rejected_live_add_does_not_erase_a_concurrent_success` | `None` | `None` | A duplicate rejection must not roll back another thread's worker. |
| [test_swarm_graph_single_path.py](test_swarm_graph_single_path.py#L12) | `SwarmGraphSinglePathTests.test_adapters_do_not_bypass_the_gateway` | `None` | `None` | Only SwarmGraphService may read or mutate live topology directly. |
| [test_swarm_graph_single_path.py](test_swarm_graph_single_path.py#L41) | `SwarmGraphSinglePathTests.test_rollback_reports_restore_and_cleanup_failures` | `None` | `None` | Implement `SwarmGraphSinglePathTests.test_rollback_reports_restore_and_cleanup_failures`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L20) | `SystemResourceManagerTests.test_linux_dispatches_to_installed_system_picker` | `None` | `None` | Implement `SystemResourceManagerTests.test_linux_dispatches_to_installed_system_picker`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L39) | `SystemResourceManagerTests.test_linux_cancel_is_not_an_error` | `None` | `None` | Implement `SystemResourceManagerTests.test_linux_cancel_is_not_an_error`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L49) | `SystemResourceManagerTests.test_linux_without_system_picker_does_not_fallback_to_web_runtime` | `None` | `None` | Implement `SystemResourceManagerTests.test_linux_without_system_picker_does_not_fallback_to_web_runtime`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L55) | `SystemResourceManagerTests.test_non_directory_result_is_rejected` | `None` | `None` | Implement `SystemResourceManagerTests.test_non_directory_result_is_rejected`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L67) | `SystemResourceManagerTests.test_macos_picker_handles_cancel_inside_system_script` | `None` | `None` | Implement `SystemResourceManagerTests.test_macos_picker_handles_cancel_inside_system_script`. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L78) | `SystemResourceManagerTests.test_windows_uses_explorer_shell_com_picker` | `None` | `None` | Implement `SystemResourceManagerTests.test_windows_uses_explorer_shell_com_picker`. |
| [test_template_workbench.py](test_template_workbench.py#L19) | `TemplateWorkbenchTests.test_root_serves_templates_and_static_assets` | `None` | `None` | ``/`` returns the template shell and ``/static`` serves its scripts. |
| [test_tool_permissions.py](test_tool_permissions.py#L10) | `_tool` | `name: str` | `Tool` | Create one inert native tool for permission-filter assertions. |
| [test_tool_permissions.py](test_tool_permissions.py#L22) | `test_message_policy_requires_category_and_exact_tool` | `None` | `None` | A category alone never exposes an unrelated or disabled native tool. |
| [test_tool_permissions.py](test_tool_permissions.py#L34) | `test_mcp_category_toggle_can_authorize_discovered_tools` | `None` | `None` | The synthetic MCP switch is represented in the policy for discovered names. |
| [test_tool_result_prompt_budget.py](test_tool_result_prompt_budget.py#L18) | `ToolResultPromptBudgetTests.test_tool_results_are_not_truncated_or_rewritten` | `None` | `None` | Context reconstruction preserves a host-supplied result verbatim. |
| [test_trace_events_page.py](test_trace_events_page.py#L17) | `_write_attempt` | `state_path: Path, execution_id: str, count: int` | `Path` | Create one durable attempt with ``count`` journal facts. |
| [test_trace_events_page.py](test_trace_events_page.py#L39) | `JournalTailTests.test_pages_backwards_until_the_file_start` | `None` | `None` | A page holds the newest records and the cursor walks backwards. |
| [test_trace_events_page.py](test_trace_events_page.py#L58) | `JournalTailTests.test_uncommitted_transaction_is_not_observable` | `None` | `Any` | Implement `JournalTailTests.test_uncommitted_transaction_is_not_observable`. |
| [test_trace_events_page.py](test_trace_events_page.py#L73) | `TraceEventsPageTests.test_page_reads_disk_without_a_live_attempt` | `None` | `None` | After a restart there is no in-memory attempt, yet events remain. |
| [test_trace_events_page.py](test_trace_events_page.py#L92) | `TraceEventsPageTests.test_page_can_select_an_older_attempt` | `None` | `None` | The selector addresses any attempt, not only the newest one. |
| [test_trace_events_page.py](test_trace_events_page.py#L115) | `ReconcileTests.test_running_manifest_becomes_interrupted_once` | `None` | `None` | A hard-killed attempt gets a terminal fact and a terminal state. |
| [test_trace_store.py](test_trace_store.py#L19) | `TraceStoreTests.setUp` | `None` | `Any` | Implement `TraceStoreTests.setUp`. |
| [test_trace_store.py](test_trace_store.py#L24) | `TraceStoreTests.tearDown` | `None` | `Any` | Implement `TraceStoreTests.tearDown`. |
| [test_trace_store.py](test_trace_store.py#L25) | `TraceStoreTests.dispatch` | `ids: Any, request: Any` | `Any` | Implement `TraceStoreTests.dispatch`. |
| [test_trace_store.py](test_trace_store.py#L27) | `TraceStoreTests.scalar` | `sql: Any` | `Any` | Implement `TraceStoreTests.scalar`. |
| [test_trace_store.py](test_trace_store.py#L29) | `TraceStoreTests.buffer` | `**options: Any` | `Any` | Implement `TraceStoreTests.buffer`. |
| [test_trace_store.py](test_trace_store.py#L30) | `TraceStoreTests.delta` | `text: Any, **extra: Any` | `Any` | Implement `TraceStoreTests.delta`. |
| [test_trace_store.py](test_trace_store.py#L32) | `TraceStoreTests.test_read_missing_does_not_create_and_legacy_is_explicit` | `None` | `Any` | Implement `TraceStoreTests.test_read_missing_does_not_create_and_legacy_is_explicit`. |
| [test_trace_store.py](test_trace_store.py#L37) | `TraceStoreTests.test_owner_and_version_are_checked` | `None` | `Any` | Implement `TraceStoreTests.test_owner_and_version_are_checked`. |
| [test_trace_store.py](test_trace_store.py#L41) | `TraceStoreTests.test_request_roundtrip_order_and_cross_round_dedup` | `None` | `Any` | Implement `TraceStoreTests.test_request_roundtrip_order_and_cross_round_dedup`. |
| [test_trace_store.py](test_trace_store.py#L49) | `TraceStoreTests.test_same_agent_repeated_invocation_round_one_stays_distinct` | `None` | `Any` | Implement `TraceStoreTests.test_same_agent_repeated_invocation_round_one_stays_distinct`. |
| [test_trace_store.py](test_trace_store.py#L52) | `TraceStoreTests.test_retry_has_separate_attempt_and_stream` | `None` | `Any` | Implement `TraceStoreTests.test_retry_has_separate_attempt_and_stream`. |
| [test_trace_store.py](test_trace_store.py#L58) | `TraceStoreTests.test_stream_coalesces_utf8_seals_and_reuses_final_content` | `None` | `Any` | Implement `TraceStoreTests.test_stream_coalesces_utf8_seals_and_reuses_final_content`. |
| [test_trace_store.py](test_trace_store.py#L70) | `TraceStoreTests.test_stream_cas_and_foreign_keys` | `None` | `Any` | Implement `TraceStoreTests.test_stream_cas_and_foreign_keys`. |
| [test_trace_store.py](test_trace_store.py#L77) | `TraceStoreTests.test_event_seq_concurrent_and_idempotent` | `None` | `Any` | Implement `TraceStoreTests.test_event_seq_concurrent_and_idempotent`. |
| [test_trace_store.py](test_trace_store.py#L86) | `TraceStoreTests.test_invalid_payload_rolls_back_whole_event` | `None` | `Any` | Implement `TraceStoreTests.test_invalid_payload_rolls_back_whole_event`. |
| [test_trace_store.py](test_trace_store.py#L92) | `TraceStoreTests.test_content_integrity_compression_and_media_type_identity` | `None` | `Any` | Implement `TraceStoreTests.test_content_integrity_compression_and_media_type_identity`. |
| [test_trace_store.py](test_trace_store.py#L100) | `TraceStoreTests.test_event_large_body_separate_and_late_terminal_write_rejected` | `None` | `Any` | Implement `TraceStoreTests.test_event_large_body_separate_and_late_terminal_write_rejected`. |
| [test_trace_store.py](test_trace_store.py#L107) | `TraceStoreTests.test_restart_seals_only_committed_prefix_and_marks_attempt` | `None` | `Any` | Implement `TraceStoreTests.test_restart_seals_only_committed_prefix_and_marks_attempt`. |
| [test_trace_store.py](test_trace_store.py#L122) | `TraceStoreTests.test_background_write_error_is_visible_and_execution_becomes_failed` | `None` | `Any` | Implement `TraceStoreTests.test_background_write_error_is_visible_and_execution_becomes_failed`. |
| [test_trace_store.py](test_trace_store.py#L134) | `AgentTraceIntegrationTests.test_real_agent_stream_tools_and_repeated_run_persist_without_ndjson` | `None` | `Any` | Implement `AgentTraceIntegrationTests.test_real_agent_stream_tools_and_repeated_run_persist_without_ndjson`. |
| [test_trace_store.py](test_trace_store.py#L173) | `AgentTraceIntegrationTests.test_required_hook_failure_reaches_caller` | `None` | `Any` | Implement `AgentTraceIntegrationTests.test_required_hook_failure_reaches_caller`. |
| [test_trace_store.py](test_trace_store.py#L186) | `TraceFailureBoundaryTests.test_terminal_commit_failure_is_failed_in_manifest` | `None` | `Any` | Implement `TraceFailureBoundaryTests.test_terminal_commit_failure_is_failed_in_manifest`. |
| [test_trace_store.py](test_trace_store.py#L197) | `TraceFailureBoundaryTests.test_deadline_interruption_survives_background_flush_failure` | `None` | `Any` | Implement `TraceFailureBoundaryTests.test_deadline_interruption_survives_background_flush_failure`. |
| [test_trace_store.py](test_trace_store.py#L205) | `TraceFailureBoundaryTests.test_inline_image_is_partial_and_never_persisted` | `None` | `Any` | Implement `TraceFailureBoundaryTests.test_inline_image_is_partial_and_never_persisted`. |
| [test_trace_store.py](test_trace_store.py#L216) | `TraceFailureBoundaryTests.test_mismatched_final_stream_rolls_back_seal` | `None` | `Any` | Implement `TraceFailureBoundaryTests.test_mismatched_final_stream_rolls_back_seal`. |
| [test_trace_store.py](test_trace_store.py#L227) | `TraceFailureBoundaryTests.test_attempt_cannot_be_rebound_across_agents` | `None` | `Any` | Implement `TraceFailureBoundaryTests.test_attempt_cannot_be_rebound_across_agents`. |
| [test_trace_stream_buffer.py](test_trace_stream_buffer.py#L12) | `TraceBufferTests.test_timer_flushes_without_another_delta` | `None` | `Any` | Implement `TraceBufferTests.test_timer_flushes_without_another_delta`. |
| [test_trace_stream_buffer.py](test_trace_stream_buffer.py#L28) | `TraceBufferTests.test_concurrent_agents_keep_isolated_ordered_bodies` | `None` | `Any` | Implement `TraceBufferTests.test_concurrent_agents_keep_isolated_ordered_bodies`. |
| [test_workflow_editor.py](test_workflow_editor.py#L17) | `body` | `workflow: Any` | `Any` | Implement `body`. |
| [test_workflow_editor.py](test_workflow_editor.py#L24) | `WorkflowEditorTests.setUp` | `None` | `Any` | Implement `WorkflowEditorTests.setUp`. |
| [test_workflow_editor.py](test_workflow_editor.py#L32) | `WorkflowEditorTests.tearDown` | `None` | `Any` | Implement `WorkflowEditorTests.tearDown`. |
| [test_workflow_editor.py](test_workflow_editor.py#L35) | `WorkflowEditorTests.get` | `None` | `Any` | Implement `WorkflowEditorTests.get`. |
| [test_workflow_editor.py](test_workflow_editor.py#L38) | `WorkflowEditorTests.put` | `draft: Any, revision: Any` | `Any` | Implement `WorkflowEditorTests.put`. |
| [test_workflow_editor.py](test_workflow_editor.py#L41) | `WorkflowEditorTests.two_nodes` | `None` | `Any` | Implement `WorkflowEditorTests.two_nodes`. |
| [test_workflow_editor.py](test_workflow_editor.py#L45) | `WorkflowEditorTests.test_read_is_durable_configuration_not_runtime_projection` | `None` | `Any` | Implement `WorkflowEditorTests.test_read_is_durable_configuration_not_runtime_projection`. |
| [test_workflow_editor.py](test_workflow_editor.py#L51) | `WorkflowEditorTests.test_atomic_create_update_reset_and_restart_projection` | `None` | `Any` | Implement `WorkflowEditorTests.test_atomic_create_update_reset_and_restart_projection`. |
| [test_workflow_editor.py](test_workflow_editor.py#L67) | `WorkflowEditorTests.test_missing_precondition_and_conflict_preserve_current` | `None` | `Any` | Implement `WorkflowEditorTests.test_missing_precondition_and_conflict_preserve_current`. |
| [test_workflow_editor.py](test_workflow_editor.py#L76) | `WorkflowEditorTests.test_legacy_single_operation_changes_revision_and_plan_does_not` | `None` | `Any` | Implement `WorkflowEditorTests.test_legacy_single_operation_changes_revision_and_plan_does_not`. |
| [test_workflow_editor.py](test_workflow_editor.py#L83) | `WorkflowEditorTests.test_invalid_complete_drafts_never_partially_write` | `None` | `Any` | Implement `WorkflowEditorTests.test_invalid_complete_drafts_never_partially_write`. |
| [test_workflow_editor.py](test_workflow_editor.py#L99) | `WorkflowEditorTests.test_all_active_execution_phases_lock_commits` | `None` | `Any` | Implement `WorkflowEditorTests.test_all_active_execution_phases_lock_commits`. |
| [test_workflow_editor.py](test_workflow_editor.py#L108) | `WorkflowEditorTests.test_materialization_failure_restores_persistence_and_instances` | `None` | `Any` | Implement `WorkflowEditorTests.test_materialization_failure_restores_persistence_and_instances`. |
| [test_workflow_editor.py](test_workflow_editor.py#L119) | `WorkflowEditorTests.test_delete_keeps_context_and_execution_history` | `None` | `Any` | Implement `WorkflowEditorTests.test_delete_keeps_context_and_execution_history`. |
| [test_workflow_editor.py](test_workflow_editor.py#L125) | `WorkflowEditorTests.test_execution_only_projection_does_not_overlay_current_workflow` | `None` | `Any` | Implement `WorkflowEditorTests.test_execution_only_projection_does_not_overlay_current_workflow`. |
| [test_workflow_editor.py](test_workflow_editor.py#L134) | `WorkflowEditorTests.test_idle_edit_serializes_attempt_start` | `None` | `Any` | Implement `WorkflowEditorTests.test_idle_edit_serializes_attempt_start`. |
| [test_workflow_editor.py](test_workflow_editor.py#L151) | `WorkflowEditorTests.test_commit_materializes_workers_with_saved_instructions` | `None` | `Any` | Implement `WorkflowEditorTests.test_commit_materializes_workers_with_saved_instructions`. |
| [test_workspace_service.py](test_workspace_service.py#L16) | `WorkspaceServiceTests.test_create_is_durable_and_core_rehydrates_empty_session` | `None` | `None` | A subsequent host sees the workspace and can address its session. |
| [test_workspace_service.py](test_workspace_service.py#L31) | `WorkspaceServiceTests.test_rename_updates_only_the_display_name_and_survives_restart` | `None` | `None` | Renaming persists the display name without touching session state. |
| [test_workspace_service.py](test_workspace_service.py#L53) | `WorkspaceServiceTests.test_legacy_session_index_is_imported_without_inventing_project_paths` | `None` | `None` | Old session identities remain selectable after the storage redesign. |
| [test_workspace_service.py](test_workspace_service.py#L82) | `WorkspaceServiceTests.test_delete_removes_session_registry_and_durable_state` | `None` | `None` | A confirmed deletion cannot be rehydrated by a later core instance. |
| [trace_fixtures.py](trace_fixtures.py#L5) | `write_facts` | `path: Any, events: Any` | `Any` | Implement `write_facts`. |
| [trace_fixtures.py](trace_fixtures.py#L15) | `dispatch` | `journal: Any, suffix: Any, agent: Any, invocation: Any, round: Any, request: Any, internal: Any` | `Any` | Implement `dispatch`. |
| [trace_fixtures.py](trace_fixtures.py#L25) | `usage` | `journal: Any, ids: Any, values: Any, agent: Any, internal: Any` | `Any` | Implement `usage`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [test_agent_control.py](test_agent_control.py#L10) | `AgentControlTests` | `None` | `unittest.TestCase` | Verify scope isolation while preserving Session-wide cancellation. |
| [test_agent_defaults.py](test_agent_defaults.py#L13) | `AgentDefaultTests` | `None` | `unittest.TestCase` | Ensure product defaults reach llmfetcher instead of remaining UI-only. |
| [test_agent_semantics.py](test_agent_semantics.py#L28) | `_Agent` | `name: str` | `object` | Minimal Agent accepted by the graph with no provider or schedule. |
| [test_agent_semantics.py](test_agent_semantics.py#L40) | `_Execution` | `root: Path` | `object` | Minimal active-attempt facade for gateway live-path tests. |
| [test_agent_semantics.py](test_agent_semantics.py#L51) | `AgentIdentityAndTaskFactsTests` | `None` | `unittest.TestCase` | Provide `AgentIdentityAndTaskFactsTests` behavior. |
| [test_agent_semantics.py](test_agent_semantics.py#L206) | `TaskHistoryRestoreTests` | `None` | `unittest.TestCase` | Provide `TaskHistoryRestoreTests` behavior. |
| [test_agent_semantics.py](test_agent_semantics.py#L267) | `ProjectionRemovalTests` | `None` | `unittest.TestCase` | Provide `ProjectionRemovalTests` behavior. |
| [test_agent_semantics.py](test_agent_semantics.py#L323) | `IdentityJournalRestartTests` | `None` | `unittest.TestCase` | Provide `IdentityJournalRestartTests` behavior. |
| [test_agent_semantics.py](test_agent_semantics.py#L426) | `DispatchRollbackAndApiTests` | `None` | `unittest.TestCase` | Provide `DispatchRollbackAndApiTests` behavior. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L10) | `Agent` | `None` | `object` | Provide `Agent` behavior. |
| [test_agent_semantics_invariants.py](test_agent_semantics_invariants.py#L14) | `AgentSemanticsTests` | `None` | `unittest.TestCase` | Provide `AgentSemanticsTests` behavior. |
| [test_all_agent_history.py](test_all_agent_history.py#L8) | `AllAgentHistoryTests` | `None` | `unittest.TestCase` | Provide `AllAgentHistoryTests` behavior. |
| [test_api_error_reporting.py](test_api_error_reporting.py#L19) | `ApiErrorReportingTests` | `None` | `unittest.TestCase` | One raising route must produce reportable detail and a log entry. |
| [test_attachment_locations.py](test_attachment_locations.py#L38) | `AttachmentLocationTests` | `None` | `unittest.TestCase` | Provide `AttachmentLocationTests` behavior. |
| [test_attachments_concurrency.py](test_attachments_concurrency.py#L26) | `ArtifactManifestConcurrencyTests` | `None` | `unittest.TestCase` | Provide `ArtifactManifestConcurrencyTests` behavior. |
| [test_call_ledger_replay.py](test_call_ledger_replay.py#L21) | `CallLedgerReplayTests` | `None` | `unittest.TestCase` | Provide `CallLedgerReplayTests` behavior. |
| [test_capability_migrations.py](test_capability_migrations.py#L20) | `CapabilityMigrationTests` | `None` | `unittest.TestCase` | Provide `CapabilityMigrationTests` behavior. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L19) | `FakeClaudeDiscovery` | `ready: bool, records: tuple[ClaudeSdkSessionRecord, ...]` | `object` | Injected Claude facade that records read-only discovery calls. |
| [test_claude_sdk_adapter.py](test_claude_sdk_adapter.py#L50) | `ClaudeSdkAdapterTests` | `None` | `unittest.TestCase` | Verify Claude SDK adapter availability and non-executing discovery. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L18) | `RecordedRequest` | `method: str, params: Mapping[str, object]` | `object` | One JSON-RPC request captured by the deterministic test transport. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L31) | `RecordedNotification` | `method: str, params: Mapping[str, object]` | `object` | One JSON-RPC notification captured by the deterministic transport. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L44) | `FakeCodexTransport` | `thread_result: Mapping[str, object], thread_read_result: Mapping[str, object], fail_initialize: bool, requests: list[RecordedRequest], notifications: list[RecordedNotification], closed: bool` | `CodexAppServerTransport` | In-memory App Server transport which never starts a process. |
| [test_codex_app_server_adapter.py](test_codex_app_server_adapter.py#L105) | `CodexAppServerAdapterTests` | `None` | `unittest.TestCase` | Verify the fixed App Server inspection exchange without a Codex binary. |
| [test_compaction_stream.py](test_compaction_stream.py#L29) | `_NoopCompactor` | `None` | `object` | Minimal compactor placeholder because these tests never summarise. |
| [test_compaction_stream.py](test_compaction_stream.py#L56) | `_StubCompactService` | `deltas: list[str], error: Exception \| None` | `object` | Session service whose compaction publishes a scripted chunk sequence. |
| [test_compaction_stream.py](test_compaction_stream.py#L88) | `CompactionStreamTests` | `None` | `unittest.TestCase` | The explicit-compaction route must relay the compactor's chunks. |
| [test_compaction_stream.py](test_compaction_stream.py#L144) | `_FakeAgentBase` | `None` | `object` | Stand-in for llmfetcher's Agent so the service's isinstance guard passes. |
| [test_compaction_stream.py](test_compaction_stream.py#L148) | `_ObservingAgent` | `handler: ContextHandlerLinear, error: Exception \| None` | `_FakeAgentBase` | Agent façade whose compaction publishes through the handler's hook. |
| [test_compaction_stream.py](test_compaction_stream.py#L178) | `CompactionHookBorrowTests` | `None` | `unittest.TestCase` | Borrowing the hook must add a listener, never replace one. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L15) | `FakeBackend` | `None` | `object` | Provide `FakeBackend` behavior. |
| [test_computer_use_provider.py](test_computer_use_provider.py#L34) | `ComputerUseProviderTests` | `None` | `unittest.TestCase` | Provide `ComputerUseProviderTests` behavior. |
| [test_connector_api.py](test_connector_api.py#L16) | `ConnectorApiSchemaTests` | `None` | `unittest.TestCase` | Provide `ConnectorApiSchemaTests` behavior. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L22) | `ConsoleBlueprintRoundTripTests` | `None` | `unittest.TestCase` | Provide `ConsoleBlueprintRoundTripTests` behavior. |
| [test_console_blueprint_schema.py](test_console_blueprint_schema.py#L103) | `ConsoleBlueprintRejectionTests` | `None` | `unittest.TestCase` | Provide `ConsoleBlueprintRejectionTests` behavior. |
| [test_console_state_transaction.py](test_console_state_transaction.py#L12) | `ConsoleStateTransactionTests` | `None` | `unittest.TestCase` | Provide `ConsoleStateTransactionTests` behavior. |
| [test_context_archive_page.py](test_context_archive_page.py#L12) | `ContextArchivePageTests` | `None` | `unittest.TestCase` | Provide `ContextArchivePageTests` behavior. |
| [test_context_archive_tools.py](test_context_archive_tools.py#L90) | `ContextArchiveToolsTests` | `None` | `unittest.TestCase` | Provide `ContextArchiveToolsTests` behavior. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L34) | `_Swarm` | `agent: object \| None` | `object` | Provide `_Swarm` behavior. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L42) | `_Sessions` | `session: object` | `object` | Provide `_Sessions` behavior. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L50) | `_Workspaces` | `state_path: Path` | `object` | Provide `_Workspaces` behavior. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L58) | `_Core` | `session: object, state_path: Path` | `object` | Provide `_Core` behavior. |
| [test_context_graph_projection.py](test_context_graph_projection.py#L69) | `ContextGraphProjectionTests` | `None` | `unittest.TestCase` | Provide `ContextGraphProjectionTests` behavior. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L27) | `_StubFetcher` | `configs: list[LLMBackendConfig]` | `object` | Minimal fetcher so these tests never build a provider client. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L50) | `ContextHandlerSelectionTests` | `None` | `unittest.TestCase` | The profile picks the handler; the registry supplies the choices. |
| [test_context_handler_selection.py](test_context_handler_selection.py#L154) | `ContextHandlerSelectionUiTests` | `None` | `unittest.TestCase` | The settings form and its labels must cover the selectable set. |
| [test_context_package.py](test_context_package.py#L10) | `ContextPackageTests` | `None` | `unittest.TestCase` | Verify context exchange input stays bounded and non-executable. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L16) | `_NoopCompactor` | `None` | `object` | Minimal compactor placeholder because these tests do not compact. |
| [test_context_storage_interface.py](test_context_storage_interface.py#L34) | `ContextStorageInterfaceTests` | `None` | `unittest.TestCase` | Verify the port owns every SQL read and write callers need. |
| [test_conversation_store.py](test_conversation_store.py#L13) | `ConversationStoreTests` | `None` | `unittest.TestCase` | Ensure session selection can recover its historical messages. |
| [test_durable_compaction.py](test_durable_compaction.py#L23) | `Compactor` | `raw: Any, callback: Any` | `object` | Provide `Compactor` behavior. |
| [test_durable_compaction.py](test_durable_compaction.py#L37) | `StreamHandler` | `failures: Any` | `object` | Provide `StreamHandler` behavior. |
| [test_durable_compaction.py](test_durable_compaction.py#L59) | `DurableCompactionTests` | `None` | `unittest.TestCase` | Provide `DurableCompactionTests` behavior. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L9) | `_RecordingAgent` | `None` | `object` | Provide `_RecordingAgent` behavior. |
| [test_entry_agent_routing.py](test_entry_agent_routing.py#L22) | `EntryAgentRoutingTests` | `None` | `unittest.TestCase` | Provide `EntryAgentRoutingTests` behavior. |
| [test_execution_attempt.py](test_execution_attempt.py#L16) | `ExecutionAttemptTests` | `None` | `unittest.TestCase` | Verify one controller, journal, and committed checkpoint generation. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L20) | `_CountingAgent` | `name: str, work: Any` | `object` | Minimal graph node that records its inputs and can run extra work. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L40) | `_StopControl` | `None` | `object` | Cooperative control whose Session-wide stop can be flipped. |
| [test_execution_graph_target_dynamic.py](test_execution_graph_target_dynamic.py#L53) | `TargetTurnDynamicDispatchTests` | `None` | `unittest.TestCase` | A targeted turn must still run the workers it dispatches or revives. |
| [test_execution_service.py](test_execution_service.py#L27) | `_FailingSwarm` | `None` | `object` | Minimal graph facade that reports an unsuccessful root Agent. |
| [test_execution_service.py](test_execution_service.py#L87) | `ExecutionServiceTests` | `None` | `unittest.TestCase` | Ensure graph-level root failures become terminal attempt failures. |
| [test_execution_service.py](test_execution_service.py#L153) | `_RecordingSwarm` | `None` | `object` | Swarm facade that captures the validated initial user input. |
| [test_execution_service.py](test_execution_service.py#L208) | `_PreviewHandler` | `None` | `object` | Minimal provider facade proving request composition performs no I/O. |
| [test_execution_service.py](test_execution_service.py#L234) | `ExecutionImageWiringTests` | `None` | `unittest.TestCase` | Native image references flow from the Session store into providers. |
| [test_execution_service.py](test_execution_service.py#L363) | `ControlImageRejectionTests` | `None` | `unittest.TestCase` | Steering stays text-only; attached images fail loudly, never silently. |
| [test_execution_service.py](test_execution_service.py#L401) | `_BlockingSwarm` | `None` | `object` | Swarm facade that holds an attempt open until the test releases it. |
| [test_execution_service.py](test_execution_service.py#L458) | `RuntimeAgentDirtyTests` | `None` | `unittest.TestCase` | Forced stops invalidate cached runtime Agents; graceful stops do not. |
| [test_execution_service.py](test_execution_service.py#L559) | `SelectedAgentStopTests` | `None` | `unittest.TestCase` | Selected root cancellation remains stopped instead of provider failure. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L24) | `FakeCodexAdapter` | `None` | `object` | Deterministic adapter used to verify the Hub base contract. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L74) | `CoreState` | `angelus_core: AngelusCore` | `object` | Minimal FastAPI-like state object for direct route contract tests. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L81) | `ApplicationContext` | `state: CoreState` | `object` | Minimal application object exposing the route's required state field. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L88) | `RequestContext` | `app: ApplicationContext` | `object` | Minimal request object exposing the route's required app property. |
| [test_external_agent_hub.py](test_external_agent_hub.py#L94) | `ExternalAgentHubTests` | `None` | `unittest.TestCase` | Assert persistence, adapter isolation, and HTTP response boundaries. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L20) | `FakeReadOnlyFacade` | `probe_result: ExternalAgentProbe, session_records: tuple[RemoteSessionSummary, ...], fail_sessions: bool, requested_limits: list[int]` | `object` | Deterministic injected transport implementation for adapter tests. |
| [test_external_agent_hub_read_only_adapters.py](test_external_agent_hub_read_only_adapters.py#L69) | `ReadOnlyExternalAgentAdapterTests` | `None` | `unittest.TestCase` | Assert typed facade boundaries and session normalization for adapters. |
| [test_file_service_concurrency.py](test_file_service_concurrency.py#L13) | `FileServiceConcurrencyTests` | `None` | `unittest.TestCase` | Provide `FileServiceConcurrencyTests` behavior. |
| [test_image_attachments.py](test_image_attachments.py#L26) | `ImageAttachmentStoreTests` | `None` | `unittest.TestCase` | Provide `ImageAttachmentStoreTests` behavior. |
| [test_image_tool_provider.py](test_image_tool_provider.py#L43) | `ImageToolProviderTests` | `None` | `unittest.TestCase` | Provide `ImageToolProviderTests` behavior. |
| [test_journal_concurrency.py](test_journal_concurrency.py#L19) | `ExecutionJournalConcurrencyTests` | `None` | `unittest.TestCase` | Provide `ExecutionJournalConcurrencyTests` behavior. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L21) | `Mode` | `None` | `Enum` | Provide `Mode` behavior. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L27) | `Inner` | `name: str, tags: tuple[str, ...]` | `object` | Provide `Inner` behavior. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L33) | `Outer` | `id: str, inner: Inner, mode: Mode, ratio: float, enabled: bool, note: str \| None, items: tuple[int, ...], labels: dict[str, str], kind: Literal['a', 'b'], payload: dict[str, object]` | `object` | Provide `Outer` behavior. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L61) | `CodecRoundTripTests` | `None` | `unittest.TestCase` | Provide `CodecRoundTripTests` behavior. |
| [test_json_schema_codec.py](test_json_schema_codec.py#L89) | `CodecRejectionTests` | `None` | `unittest.TestCase` | Provide `CodecRejectionTests` behavior. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L15) | `_Document` | `path: str` | `object` | Provide `_Document` behavior. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L22) | `_Corpus` | `paths: set[str]` | `object` | Minimal host corpus: one direction, explicit path validation. |
| [test_knowledge_injection.py](test_knowledge_injection.py#L42) | `KnowledgeInjectionTests` | `None` | `unittest.TestCase` | Provide `KnowledgeInjectionTests` behavior. |
| [test_knowledge_tools.py](test_knowledge_tools.py#L13) | `KnowledgeStoreTests` | `None` | `unittest.TestCase` | Verify durable retrieval stays outside Agent context and task state. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L21) | `_StubService` | `None` | `object` | Serve one pending live frame and one durable round-closing fact. |
| [test_lifecycle_event_stream.py](test_lifecycle_event_stream.py#L64) | `LifecycleEventStreamOrderTests` | `None` | `unittest.TestCase` | Pin the frame order the browser's live rendering depends on. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L11) | `_Handler` | `failures: list[Exception]` | `object` | Provide `_Handler` behavior. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L32) | `_StreamingHandler` | `failures: list[Exception], fail_after_delta: bool` | `_Handler` | Provide `_StreamingHandler` behavior. |
| [test_llm_timeout_retry.py](test_llm_timeout_retry.py#L60) | `TimeoutRetryTests` | `None` | `unittest.TestCase` | Provide `TimeoutRetryTests` behavior. |
| [test_long_context_migration.py](test_long_context_migration.py#L15) | `_Compactor` | `None` | `object` | Return the valid compacted abstract needed by a linear-handler test. |
| [test_long_context_migration.py](test_long_context_migration.py#L40) | `LongContextMigrationTests` | `None` | `unittest.TestCase` | Ensure POFP retains Angelus checkpoint and legacy-session semantics. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L19) | `_NoopCompactor` | `None` | `object` | Offline placeholder; these tests deliberately never compact. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L24) | `_UsageSwarm` | `None` | `object` | Minimal aggregate exposing distinct Coordinator/Worker accounting. |
| [test_message_usage_metadata.py](test_message_usage_metadata.py#L56) | `MessageUsageMetadataTests` | `None` | `unittest.TestCase` | Ensure message detail cards survive checkpoint, paging, and restart. |
| [test_model_discovery.py](test_model_discovery.py#L18) | `ModelDiscoveryTests` | `None` | `unittest.TestCase` | Provide `ModelDiscoveryTests` behavior. |
| [test_model_discovery.py](test_model_discovery.py#L83) | `DiscoveryApiTests` | `None` | `unittest.TestCase` | Provide `DiscoveryApiTests` behavior. |
| [test_module_context_registration.py](test_module_context_registration.py#L35) | `_Source` | `source_id: str` | `object` | Minimal provider used to observe registry filtering. |
| [test_module_context_registration.py](test_module_context_registration.py#L49) | `_Factory` | `source_id: str` | `object` | Materialize one named source, whatever the request contains. |
| [test_module_context_registration.py](test_module_context_registration.py#L59) | `_HistorySource` | `None` | `object` | Stand-in for the transcript source the Agent registers first. |
| [test_module_context_registration.py](test_module_context_registration.py#L90) | `PlanContextProviderTests` | `None` | `unittest.TestCase` | Provide `PlanContextProviderTests` behavior. |
| [test_module_context_registration.py](test_module_context_registration.py#L161) | `ContextProviderRegistryTests` | `None` | `unittest.TestCase` | Provide `ContextProviderRegistryTests` behavior. |
| [test_native_vision_payload.py](test_native_vision_payload.py#L38) | `NativeVisionPayloadTests` | `None` | `unittest.TestCase` | Provider wire conversion happens from durable references, not history. |
| [test_note_scopes.py](test_note_scopes.py#L12) | `NoteScopeTests` | `None` | `unittest.TestCase` | Agent/Session/Project/Global storage boundaries and index policy. |
| [test_notes_concurrency.py](test_notes_concurrency.py#L13) | `NoteConcurrencyTests` | `None` | `unittest.TestCase` | Provide `NoteConcurrencyTests` behavior. |
| [test_paged_context_storage.py](test_paged_context_storage.py#L13) | `_NoopCompactor` | `None` | `object` | Minimal compactor placeholder because this test does not compact. |
| [test_paged_context_storage.py](test_paged_context_storage.py#L17) | `PagedContextStorageTests` | `None` | `unittest.TestCase` | Verify the durable reader returns bounded newest-first windows. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L120) | `DocumentSchemaTests` | `None` | `unittest.TestCase` | Provide `DocumentSchemaTests` behavior. |
| [test_persistence_symmetry.py](test_persistence_symmetry.py#L142) | `StoreRoundTripTests` | `None` | `unittest.TestCase` | Provide `StoreRoundTripTests` behavior. |
| [test_plugin_manager.py](test_plugin_manager.py#L18) | `PluginManagerTests` | `None` | `unittest.TestCase` | Assert discovery never executes code and loaded packages stay bounded. |
| [test_project_isolation.py](test_project_isolation.py#L55) | `SessionMemoryProjectIsolationTests` | `None` | `unittest.TestCase` | Old grants and bare Session IDs never cross a project boundary. |
| [test_project_isolation.py](test_project_isolation.py#L127) | `ArtifactPathConfinementTests` | `None` | `unittest.TestCase` | Artifact copies resolve only files under the source Session-owned roots. |
| [test_project_notes.py](test_project_notes.py#L60) | `ProjectNoteScopeTests` | `None` | `unittest.TestCase` | Project notes are shared inside one project only and never cross it. |
| [test_project_notes.py](test_project_notes.py#L145) | `GlobalNoteAuthorizationTests` | `None` | `unittest.TestCase` | Global notes stay closed until the owning Project grants read or write. |
| [test_project_notes.py](test_project_notes.py#L235) | `ProjectNoteIndexPolicyTests` | `None` | `unittest.TestCase` | Four-layer index policy resolution and its HTTP projection. |
| [test_projects_persistence.py](test_projects_persistence.py#L41) | `ProjectCatalogTests` | `None` | `unittest.TestCase` | Backend project metadata, single ownership and navigation pins. |
| [test_projects_persistence.py](test_projects_persistence.py#L304) | `ProjectApiTests` | `None` | `unittest.TestCase` | HTTP projection of projects, ownership and navigation pins. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L20) | `RunGraphProjectionTests` | `None` | `unittest.TestCase` | Provide `RunGraphProjectionTests` behavior. |
| [test_run_graph_projection.py](test_run_graph_projection.py#L128) | `RunGraphCheckpointReplayTests` | `None` | `unittest.TestCase` | Bounded replay must resume from the checkpoint cursor exactly. |
| [test_run_stop_routes.py](test_run_stop_routes.py#L17) | `_BlockingSwarm` | `None` | `object` | Swarm facade holding one attempt open while recording legacy shutdown calls. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L40) | `_StillFollowing` | `None` | `Exception` | Raised from the faked ``time.sleep``: the stream kept polling. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L117) | `ActiveStateTableTests` | `None` | `unittest.TestCase` | The shared table must match the literal lifecycle contract exactly. |
| [test_run_stream_active_states.py](test_run_stream_active_states.py#L147) | `StreamFollowsActiveStatesTests` | `None` | `unittest.TestCase` | Neither route may close while the status wire still says active. |
| [test_session_artifacts.py](test_session_artifacts.py#L13) | `SessionArtifactStoreTests` | `None` | `unittest.TestCase` | Ensure artifact refs replace long history without dropping evidence. |
| [test_session_console.py](test_session_console.py#L46) | `_Journal` | `None` | `object` | Capture secret-free console events emitted by a test tool call. |
| [test_session_console.py](test_session_console.py#L52) | `_Attempt` | `None` | `object` | Minimal attempt façade exposing the journal used by console tools. |
| [test_session_console.py](test_session_console.py#L57) | `_Execution` | `None` | `object` | Minimal execution façade retaining the current attempt. |
| [test_session_console.py](test_session_console.py#L68) | `_Swarm` | `None` | `object` | Minimal dynamic swarm façade used to verify direct dynamic calls. |
| [test_session_console.py](test_session_console.py#L89) | `_PreviewHandler` | `None` | `object` | Minimal provider facade proving request composition performs no I/O. |
| [test_session_console.py](test_session_console.py#L104) | `SessionConsoleTests` | `None` | `unittest.TestCase` | Verify state recovery, validation, and Agent-owned mutation writes. |
| [test_session_console.py](test_session_console.py#L593) | `GraphEventStreamTests` | `None` | `unittest.TestCase` | The run-graph SSE route must emit spec-framed real newlines. |
| [test_session_console.py](test_session_console.py#L672) | `_FakeAttempt` | `journal: ExecutionJournal` | `object` | Minimal attempt façade exposing a real append-only journal. |
| [test_session_console.py](test_session_console.py#L680) | `_FakeExecution` | `attempt: _FakeAttempt` | `object` | Minimal execution façade retaining the current attempt. |
| [test_session_console.py](test_session_console.py#L687) | `_FakeSession` | `attempt: _FakeAttempt` | `object` | Minimal session façade exposing only the execution attempt. |
| [test_session_console.py](test_session_console.py#L694) | `_FakeCore` | `session: _FakeSession` | `object` | Minimal composition root whose session lookup returns one fake. |
| [test_session_console.py](test_session_console.py#L701) | `JournalProjectionCacheTests` | `None` | `unittest.TestCase` | Per-request projections must read only the un-consumed journal tail. |
| [test_session_console.py](test_session_console.py#L926) | `_LedgerSession` | `attempt: _FakeAttempt` | `object` | Minimal Session façade carrying one attempt plus persisted role metadata. |
| [test_session_console.py](test_session_console.py#L935) | `_LedgerCore` | `session: _LedgerSession` | `object` | Minimal composition root exposing one durable Session lookup. |
| [test_session_console.py](test_session_console.py#L942) | `CallLedgerProjectionTests` | `None` | `unittest.TestCase` | Normalized lists are light; request/output/tool bodies load on selection. |
| [test_session_console.py](test_session_console.py#L1011) | `FrontendContextLoadTests` | `None` | `unittest.TestCase` | Static guards for the payload and lazy-tab frontend regressions. |
| [test_session_materialization.py](test_session_materialization.py#L18) | `SessionMaterializationTests` | `None` | `unittest.TestCase` | Exercise real factories/graphs with temporary credentials and fake model I/O. |
| [test_session_memory_concurrency.py](test_session_memory_concurrency.py#L13) | `SessionMemoryConcurrencyTests` | `None` | `unittest.TestCase` | Provide `SessionMemoryConcurrencyTests` behavior. |
| [test_settings_service.py](test_settings_service.py#L14) | `SettingsServiceTests` | `None` | `unittest.TestCase` | Verify the new settings path has one durable authority per concern. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L14) | `_Worker` | `system_prompt: str` | `object` | Provide `_Worker` behavior. |
| [test_subagent_prompt.py](test_subagent_prompt.py#L23) | `SubagentPromptTests` | `None` | `unittest.TestCase` | Provide `SubagentPromptTests` behavior. |
| [test_swarm_graph_concurrency.py](test_swarm_graph_concurrency.py#L23) | `SwarmGraphConcurrencyTests` | `None` | `unittest.TestCase` | Provide `SwarmGraphConcurrencyTests` behavior. |
| [test_swarm_graph_control_nodes.py](test_swarm_graph_control_nodes.py#L14) | `_Agent` | `name: str` | `object` | Minimal Agent accepted by ExecutionGraph registration. |
| [test_swarm_graph_control_nodes.py](test_swarm_graph_control_nodes.py#L27) | `SwarmGraphControlNodesTests` | `None` | `unittest.TestCase` | Verify control pre-registration reads typed live graph snapshots. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L24) | `_Execution` | `None` | `object` | Minimal attempt façade that makes the gateway take the live path. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L37) | `_LiveSwarm` | `None` | `object` | Record live mutations without constructing real Agents. |
| [test_swarm_graph_live_concurrency.py](test_swarm_graph_live_concurrency.py#L69) | `SwarmGraphLiveConcurrencyTests` | `None` | `unittest.TestCase` | Provide `SwarmGraphLiveConcurrencyTests` behavior. |
| [test_swarm_graph_single_path.py](test_swarm_graph_single_path.py#L9) | `SwarmGraphSinglePathTests` | `None` | `unittest.TestCase` | Ensure console and execution adapters never bypass the gateway. |
| [test_system_resource_manager.py](test_system_resource_manager.py#L17) | `SystemResourceManagerTests` | `None` | `unittest.TestCase` | Keep folder selection out of browser and Tauri runtimes. |
| [test_template_workbench.py](test_template_workbench.py#L16) | `TemplateWorkbenchTests` | `None` | `unittest.TestCase` | A checkout without a built React bundle still serves its UI. |
| [test_tool_result_prompt_budget.py](test_tool_result_prompt_budget.py#L15) | `ToolResultPromptBudgetTests` | `None` | `unittest.TestCase` | Ensure historical tool output remains cache-stable across rounds. |
| [test_trace_events_page.py](test_trace_events_page.py#L38) | `JournalTailTests` | `None` | `unittest.TestCase` | Provide `JournalTailTests` behavior. |
| [test_trace_events_page.py](test_trace_events_page.py#L72) | `TraceEventsPageTests` | `None` | `unittest.TestCase` | Provide `TraceEventsPageTests` behavior. |
| [test_trace_events_page.py](test_trace_events_page.py#L114) | `ReconcileTests` | `None` | `unittest.TestCase` | Provide `ReconcileTests` behavior. |
| [test_trace_store.py](test_trace_store.py#L18) | `TraceStoreTests` | `None` | `unittest.TestCase` | Provide `TraceStoreTests` behavior. |
| [test_trace_store.py](test_trace_store.py#L133) | `AgentTraceIntegrationTests` | `None` | `unittest.TestCase` | Provide `AgentTraceIntegrationTests` behavior. |
| [test_trace_store.py](test_trace_store.py#L185) | `TraceFailureBoundaryTests` | `None` | `unittest.TestCase` | Provide `TraceFailureBoundaryTests` behavior. |
| [test_trace_stream_buffer.py](test_trace_stream_buffer.py#L11) | `TraceBufferTests` | `None` | `unittest.TestCase` | Provide `TraceBufferTests` behavior. |
| [test_workflow_editor.py](test_workflow_editor.py#L23) | `WorkflowEditorTests` | `None` | `unittest.TestCase` | Provide `WorkflowEditorTests` behavior. |
| [test_workspace_service.py](test_workspace_service.py#L13) | `WorkspaceServiceTests` | `None` | `unittest.TestCase` | Ensure durable workspace records do not create a second session owner. |

<!-- END GENERATED SYMBOL MAP -->
