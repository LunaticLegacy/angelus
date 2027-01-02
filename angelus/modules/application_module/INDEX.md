# application_module/ — Use-case Service INDEX

Application services coordinate existing owners. They contain no HTTP, browser
or terminal presentation logic.

Checkpoint callbacks persist every event before trying the snapshot lock. If
another callback is already checkpointing, the current callback skips that
optional snapshot instead of waiting while it may own Console. Durable replay
uses the saved graph cursor plus the event tail; lock release is exception-safe.

| File | Responsibility |
|---|---|
| `project_service.py` | Project lifecycle, session ownership assignment/move, Global-note grants, navigation pins and the shared `ProjectAccess` resolver. |
| `session_service.py` | Create/list/delete Session + Workspace pairs and materialize coordinator from saved configuration. |
| `session_archive_service.py` | Portable Session archive export/import: SQLite snapshots, manifest checksums, credential redaction, validation, reference rewriting and rollback. |
| `execution_service.py` | Start/inspect/stop/replay a Session-owned execution attempt and checkpoint a safe live graph view after every persisted Agent round. |
| `settings_service.py` | Validate connector/profile relationships and perform settings use cases. |

## Function Map

| Source | Function / method | Semantics |
|---|---|---|
| `SessionService.create` | Register Session/execution boundary then durable Workspace, with rollback on catalog failure. |
| `SessionService.ensure_coordinator` | Build/update coordinator from effective Profile and write-only connector secret. |
| `SessionService.rebuild_swarm` | Materialize the typed, secret-free console graph blueprint using the effective Session profile. |
| `ToolRegistry.materialize` | Attach only profile-authorized registered Tools to the coordinator and every restored worker. |
| `SessionService.delete` | Force-stop, remove Angelus state/legacy archive/catalog/aggregate in safe order. |
| `ExecutionService.start` | Confirm coordinator, validate optional targeted Agent, subscribe one attempt-scoped journal hook, run the selected Agent or complete AgentSwarm, checkpoint safe graph/context-pointer generations after persisted Agent rounds, and distinguish root cancellation (stopped) from root failure (failed). |
| `ExecutionService.stop` | Apply graceful/forced strategy to same Session controller. |
| `SettingsService.*profile` | Read/replace/clear future-run global or Session profile. |
| `SettingsService.*connector` | CRUD connector and reject deletion while effective profiles reference it. |

Coordinator, workers, and detached request-preview Agents receive the same
effective compaction-output budget, so the inspector displays the exact value
that a future compactor request would use.
They also receive the same effective `request_timeout_seconds`; changing it
changes coordinator identity and therefore applies on the next materialization.

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `project_service.py` | `ProjectService` | Project lifecycle, idle session moves, navigation pins and Global-note grants. |
| `project_service.py` | `ProjectAccess` | Single resolver for session project ownership and Global-note authorization. |
| `session_service.py` | `SessionService` | Session/workspace lifecycle and coordinator materialization. |
| `execution_service.py` | `ExecutionService` | Session execution lifecycle facade. |
| `settings_service.py` | `SettingsService` | Cross-store settings transaction boundary. |
| `execution_service.py` | `UnknownSession` | Uniform missing-Session use-case error. |

## Connector discovery and probe contracts

`SettingsService._connector_key` is the sole shared draft credential resolver for
`discover_models` and `test_connector`. Blank input may reuse a saved key only
with unchanged provider/API configuration; cross-origin discovery overrides
require an explicit key. The methods do not persist drafts or Session preferences.
`test_connector` performs a small LLMFetcher request and sanitizes public failures.
Session assignment remains the independent `set_default_connector` use case.

## Remote model discovery

`SettingsService.discover_models`: resolve draft or stored connector credentials, prevent implicit stored-key reuse after an endpoint/provider change, delegate remote discovery to LLMFetcher without persisting the draft.


## Connector workspace

`SettingsService.test_connector` shares `_connector_key` with discovery, then probes through LLMFetcher using a short prompt without creating an Agent or persisting a context.

## Workflow configuration commits

`SwarmGraphService.topology` projects ConsoleState directly; `_workflow_document`
computes a stable SHA-256 configuration revision independent of task plans and
execution state. `replace_workflow` validates one complete candidate, checks
If-Match and idle execution under console -> executor locks, replaces state,
materializes and restores prior persistence/instances on failure. No context or
execution files are deleted. Other service mutations naturally change the hash.
`snapshot(execution_only=True)` omits the current-blueprint overlay for historical inspection.

At agent:start, execution_service binds the active execution ID to the composed
linear context when supported. This associates durable compactions with their
host execution without putting Session/AgentSwarm ownership into the storage port.


Trace v1: execution_service binds typed Agent/compaction facts to one attempt's TraceStore.
It flushes byte buffers before dispatch outcomes and propagates TracePersistenceError through required hooks.

首次运行准备契约：ensure_coordinator 将本次显式 connector_id 贯穿 materialize/rebuild_swarm，静态 worker 使用同一选择且不修改会话默认值。角色与图就绪后才清除 runtime_agents_dirty；匹配指纹但 coordinator 缺失/错绑时先修复图。构建失败不会将半成品标为可复用。

##项目组与导航置顶（PP-02）

`ProjectService`协调项目创建/重命名/归档/删除、会话唯一归属与空闲移动、导航置顶/排序和 Global笔记授权；`ProjectAccess`是唯一项目资源访问判定（`project_of`/`assert_same_project`/`require_project`/`can_read_global`/`can_write_global`）。目录文件 `workspaces.json`（schema_version2）由 `WorkspaceCatalog`单次原子提交；运行中会话移动返回冲突，移动前清理项目作用域正文固定引用；旧会话保持未归属，不自动迁移。

## Session archive use cases

`SessionArchiveService` owns `.angelus-session` export and staged import. Export uses SQLite backup API snapshots without WAL/SHM files, records manifest checksums/schema versions, redacts credential keys from JSON settings and omits external project workspaces while preserving source metadata. Import inspects manifest version, paths, links, encryption, sizes and checksums before preview; commit validates extracted SQLite/Trace content, rewrites artifact/session references and run-graph hash chains on ID conflicts, registers an idle unassigned Workspace, and rolls back directories/registrations/preferences on failure.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [agent_control.py](agent_control.py#L18) | `SteeringInstruction.__new__` | `message: str, steer_id: str, images: list[dict[str, Any]] \| None` | `'SteeringInstruction'` | Implement `SteeringInstruction.__new__`. |
| [agent_control.py](agent_control.py#L51) | `_CombinedForceEvent.is_set` | `None` | `bool` | Return whether either force-stop source is active. |
| [agent_control.py](agent_control.py#L62) | `_CombinedForceEvent.wait` | `timeout: float \| None` | `bool` | Wait briefly for either force-stop source. |
| [agent_control.py](agent_control.py#L108) | `AgentControlView._effective_local` | `None` | `ExecutionController` | Return the local controller owning the next or active invocation. |
| [agent_control.py](agent_control.py#L115) | `AgentControlView.reset_for_new_invocation` | `None` | `None` | Register fresh local state when a new invocation is accepted. |
| [agent_control.py](agent_control.py#L129) | `AgentControlView.begin_invocation` | `None` | `None` | Activate the local controller selected for the next submitted run. |
| [agent_control.py](agent_control.py#L136) | `AgentControlView.end_invocation` | `None` | `None` | Mark the current invocation as exited without discarding queued state. |
| [agent_control.py](agent_control.py#L141) | `AgentControlView.abandon_queued_invocation` | `None` | `None` | Drop the local controller of a queued invocation skipped by stop. |
| [agent_control.py](agent_control.py#L147) | `AgentControlView.should_stop` | `None` | `bool` | Return whether global or local cooperative stop is requested. |
| [agent_control.py](agent_control.py#L156) | `AgentControlView.stop_request` | `None` | `StopRequest \| None` | Return the effective global-or-local stop request for this Agent. |
| [agent_control.py](agent_control.py#L174) | `AgentControlView.drain_steers` | `None` | `list[str]` | Return pending steering messages in FIFO order. |
| [agent_control.py](agent_control.py#L183) | `AgentControlView.steer` | `message: str, steer_id: str, images: list[dict[str, Any]] \| None` | `None` | Queue one Agent-specific steering message. |
| [agent_control.py](agent_control.py#L199) | `AgentControlView.request_stop` | `force: bool, reason: str` | `None` | Request a local cooperative or forceful stop. |
| [agent_control.py](agent_control.py#L214) | `AgentControlView.register_force_canceller` | `cancel: Callable[[StopRequest], None]` | `Callable[[], None]` | Register a resource canceller with both global and local scope. |
| [agent_control.py](agent_control.py#L262) | `SessionRunControl.for_agent` | `agent_id: str` | `AgentControlView` | Return the persistent local control view for one Agent. |
| [agent_control.py](agent_control.py#L278) | `SessionRunControl.reset_for_new_invocation` | `agent_id: str` | `None` | Give one Agent fresh local stop state for an accepted invocation. |
| [agent_control.py](agent_control.py#L291) | `SessionRunControl.abandon_queued_invocation` | `agent_id: str` | `None` | Consume a queued invocation's local state after a skip by stop. |
| [agent_control.py](agent_control.py#L303) | `SessionRunControl.bind_invoker` | `invoker: Callable[[str, Any], bool] \| None` | `None` | Bind the live scheduler callback used to wake an idle Agent. |
| [agent_control.py](agent_control.py#L314) | `SessionRunControl.unbind_invoker` | `None` | `None` | Detach the live scheduler callback when the attempt finishes. |
| [agent_control.py](agent_control.py#L319) | `SessionRunControl.invoke` | `agent_id: str, message: str, images: list[dict[str, Any]] \| None` | `tuple[str, ...]` | Schedule a fresh user turn for one idle or terminal live Agent. |
| [agent_control.py](agent_control.py#L369) | `SessionRunControl.forget_agent` | `agent_id: str` | `None` | Drop one Agent's control view after it leaves the live graph. |
| [agent_control.py](agent_control.py#L381) | `SessionRunControl.should_stop` | `agent_id: str` | `bool` | Return the stop state used by AgentSwarm scheduling. |
| [agent_control.py](agent_control.py#L394) | `SessionRunControl.steer` | `agent_id: str, message: str, images: list[dict[str, Any]] \| None` | `SteeringSubmission` | Queue steering for all Agents or one existing Agent. |
| [agent_control.py](agent_control.py#L431) | `SessionRunControl.stop` | `agent_id: str, force: bool, reason: str` | `tuple[str, ...]` | Request stop for all Agents or one active Agent. |
| [context_provider.py](context_provider.py#L36) | `WorkspaceContextProvider.source_id` | `None` | `str` | Return the stable Composer source identity. |
| [context_provider.py](context_provider.py#L40) | `WorkspaceContextProvider.build_blocks` | `snapshot: ContextSnapshot` | `Sequence[ContextBlock]` | Build the durable workspace description for the next request. |
| [context_provider.py](context_provider.py#L65) | `WorkspaceContextFactory.build` | `request: ContextProviderRequest` | `Sequence[ContextProvider]` | Return the workspace description bound to this Agent. |
| [context_provider.py](context_provider.py#L81) | `workspace_context_registration` | `None` | `ContextProviderRegistration` | Return the workspace source registration for the process registry. |
| [execution_service.py](execution_service.py#L85) | `_GraphCheckpointCadence.should_commit` | `event_type: str, sequence: int, now: float` | `bool` | Return whether this persisted event warrants a new snapshot. |
| [execution_service.py](execution_service.py#L97) | `_GraphCheckpointCadence.committed` | `sequence: int, now: float, context_safe: bool` | `None` | Record a successful snapshot commit. |
| [execution_service.py](execution_service.py#L104) | `_identity_facts` | `session: object` | `list[dict[str, object]]` | Copy explicit Agent identity facts before the scheduler starts. |
| [execution_service.py](execution_service.py#L151) | `_remove_journal_hook` | `swarm: object, hook: object` | `None` | Best-effort remove an attempt-local hook across supported swarm builds. |
| [execution_service.py](execution_service.py#L201) | `ExecutionService.start` | `session_id: str, message: str, recovery: dict[str, object] \| None, images: list[dict[str, Any]] \| None, target_agent: str \| None, connector_id: str \| None` | `ExecutionSnapshot` | Start the configured Session AgentSwarm under a fresh attempt. |
| [execution_service.py](execution_service.py#L507) | `ExecutionService._validate_images` | `session: Any, images: list[dict[str, Any]]` | `list[dict[str, Any]]` | Resolve ownership and metadata before an execution can start. |
| [execution_service.py](execution_service.py#L539) | `ExecutionService.recover` | `session_id: str, execution_id: str \| None` | `ExecutionSnapshot` | Start a safe, guided continuation from a verified RunGraph checkpoint. |
| [execution_service.py](execution_service.py#L573) | `ExecutionService.status` | `session_id: str` | `ExecutionSnapshot` | Return current in-process execution state, or synthetic idle state. |
| [execution_service.py](execution_service.py#L586) | `ExecutionService.stop` | `session_id: str, force: bool, reason: str` | `ExecutionSnapshot` | Request graceful or forced cancellation through the same controller. |
| [execution_service.py](execution_service.py#L606) | `ExecutionService.control` | `session_id: str, agent_id: str, action: str, message: str, reason: str, images: list[dict[str, Any]] \| None` | `AgentControlReceipt` | Route one typed browser command to all or one active Agent. |
| [execution_service.py](execution_service.py#L684) | `ExecutionService.resolve_mcp_approval` | `session_id: str, approval_id: str, response: dict[str, Any]` | `dict[str, Any]` | Resolve one pending MCP approval and append a redacted audit event. |
| [execution_service.py](execution_service.py#L703) | `ExecutionService.events` | `session_id: str` | `Iterator[dict[str, Any]]` | Yield durable events from the most recent in-process attempt. |
| [execution_service.py](execution_service.py#L717) | `ExecutionService._require_session` | `session_id: str` | `None` | Raise ``UnknownSession`` before an operation reaches Session state. |
| [project_service.py](project_service.py#L49) | `ProjectAccess.project_of` | `session_id: str` | `str \| None` | Return the Session's unique project id, or ``None`` when unassigned. |
| [project_service.py](project_service.py#L53) | `ProjectAccess.assert_same_project` | `caller_session_id: str, target_session_id: str` | `str \| None` | Require both Sessions to share one real project. |
| [project_service.py](project_service.py#L68) | `ProjectAccess.require_project` | `session_id: str` | `Project` | Resolve the owning Project or reject an unassigned Session. |
| [project_service.py](project_service.py#L78) | `ProjectAccess.notes_root` | `session_id: str` | `Path \| None` | Resolve the Project notes directory owned through this Session. |
| [project_service.py](project_service.py#L101) | `ProjectAccess.can_read_global` | `session_id: str` | `bool` | Return whether Agents in this Session's project may read Global notes. |
| [project_service.py](project_service.py#L108) | `ProjectAccess.can_write_global` | `session_id: str` | `bool` | Return whether Agents in this Session's project may write Global notes. |
| [project_service.py](project_service.py#L124) | `ProjectService.project_notes_root` | `project_id: str` | `Path` | Return the validated Angelus-owned notes directory for one Project. |
| [project_service.py](project_service.py#L139) | `ProjectService.list_projects` | `include_archived: bool` | `tuple[Project, ...]` | List project records including archived ones by default. |
| [project_service.py](project_service.py#L143) | `ProjectService.get_project` | `project_id: str` | `Project` | Return one project or raise ``KeyError`` when unknown. |
| [project_service.py](project_service.py#L147) | `ProjectService.create_project` | `name: str, project_id: str \| None` | `Project` | Create one durable project, generating an identity when omitted. |
| [project_service.py](project_service.py#L151) | `ProjectService.rename_project` | `project_id: str, name: str` | `Project` | Rename one existing project. |
| [project_service.py](project_service.py#L155) | `ProjectService.archive_project` | `project_id: str` | `Project` | Archive one project so it accepts no new Sessions. |
| [project_service.py](project_service.py#L159) | `ProjectService.unarchive_project` | `project_id: str` | `Project` | Restore one archived project to active use. |
| [project_service.py](project_service.py#L163) | `ProjectService.set_global_notes_access` | `project_id: str, read: bool \| None, write: bool \| None` | `Project` | Explicitly grant or revoke Agent Global-note read/write access. |
| [project_service.py](project_service.py#L167) | `ProjectService.delete_project` | `project_id: str, confirmation: str \| None` | `Project` | Delete an empty project after confirmation and clean its state dir. |
| [project_service.py](project_service.py#L175) | `ProjectService.move_session` | `session_id: str, project_id: str \| None` | `Workspace` | Move one idle Session to an active Project or to the unassigned state. |
| [project_service.py](project_service.py#L212) | `ProjectService._ensure_session_idle` | `session_id: str` | `None` | Reject cross-project moves while the Session has an active execution. |
| [project_service.py](project_service.py#L224) | `ProjectService._clear_project_note_pins` | `workspace: Workspace` | `None` | Remove project-scope note body pins before leaving the old project. |
| [project_service.py](project_service.py#L232) | `ProjectService._remove_project_directory` | `project_id: str` | `None` | Best-effort removal of one project's Angelus-owned state directory. |
| [project_service.py](project_service.py#L244) | `ProjectService.project_for_session` | `session_id: str` | `Project` | Return the Session's owning project or reject an unassigned Session. |
| [project_service.py](project_service.py#L248) | `ProjectService.list_pins` | `None` | `tuple[NavigationPin, ...]` | Return navigation pins in persisted order. |
| [project_service.py](project_service.py#L252) | `ProjectService.set_pin` | `target_type: str, target_id: str, pinned: bool` | `tuple[NavigationPin, ...]` | Pin or unpin one existing project/session idempotently. |
| [project_service.py](project_service.py#L256) | `ProjectService.reorder_pins` | `items: tuple[tuple[str, str], ...]` | `tuple[NavigationPin, ...]` | Persist a permutation-based ordering of all current pins. |
| [session_archive_service.py](session_archive_service.py#L62) | `_archive_policy` | `None` | `ArchiveValidationPolicy` | Read current module limits so tests and operators can override them. |
| [session_archive_service.py](session_archive_service.py#L158) | `_archive_filename` | `name: object, session_id: str` | `str` | Build a browser-safe archive filename from the Session display name. |
| [session_archive_service.py](session_archive_service.py#L172) | `_safe_timestamp` | `value: object, fallback: float` | `float` | Implement `_safe_timestamp`. |
| [session_archive_service.py](session_archive_service.py#L178) | `_normalized_key` | `key: str` | `str` | Implement `_normalized_key`. |
| [session_archive_service.py](session_archive_service.py#L182) | `_is_sensitive_key` | `key: str` | `bool` | Implement `_is_sensitive_key`. |
| [session_archive_service.py](session_archive_service.py#L192) | `_redact_value` | `value: Any, prefix: str, redactions: list[dict[str, str]]` | `Any` | Recursively remove credential-like object keys and record their paths. |
| [session_archive_service.py](session_archive_service.py#L208) | `_redact_document` | `value: Any, path: str, redactions: list[dict[str, str]]` | `tuple[Any, bool]` | Implement `_redact_document`. |
| [session_archive_service.py](session_archive_service.py#L218) | `_json_bytes` | `value: Any` | `bytes` | Implement `_json_bytes`. |
| [session_archive_service.py](session_archive_service.py#L222) | `_is_safe_member_name` | `name: object` | `bool` | Implement `_is_safe_member_name`. |
| [session_archive_service.py](session_archive_service.py#L233) | `_is_allowed_session_path` | `relative: str` | `bool` | Return whether a path below ``session/`` is part of the archive schema. |
| [session_archive_service.py](session_archive_service.py#L247) | `_sqlite_sidecar` | `path: Path` | `bool` | Implement `_sqlite_sidecar`. |
| [session_archive_service.py](session_archive_service.py#L252) | `_backup_sqlite` | `source: Path, destination: Path` | `tuple[int, str]` | Create a consistent standalone SQLite snapshot and verify it. |
| [session_archive_service.py](session_archive_service.py#L288) | `_quick_check_sqlite` | `path: Path` | `int` | Implement `_quick_check_sqlite`. |
| [session_archive_service.py](session_archive_service.py#L302) | `_iter_regular_files` | `root: Path` | `tuple[list[tuple[Path, str]], list[str]]` | Walk a tree without following symlinks and return safe relative files. |
| [session_archive_service.py](session_archive_service.py#L333) | `_replace_artifact_prefix` | `value: Any, old_prefix: str, new_prefix: str` | `tuple[Any, bool]` | Recursively replace one artifact URI prefix in JSON string values. |
| [session_archive_service.py](session_archive_service.py#L374) | `_internal_sqlite_targets` | `session_root: Path` | `list[tuple[Path, dict[str, tuple[str, ...]]]]` | Return Angelus-managed SQLite databases and their allowed text columns. |
| [session_archive_service.py](session_archive_service.py#L394) | `_rewrite_sqlite_artifact_refs` | `path: Path, old_prefix: str, new_prefix: str, columns_by_table: dict[str, tuple[str, ...]]` | `None` | Rewrite artifact references only in explicitly allowed internal columns. |
| [session_archive_service.py](session_archive_service.py#L434) | `_rewrite_trace_metadata` | `path: Path, old_id: str, new_id: str` | `None` | Update session_id metadata fields without touching hashed trace content. |
| [session_archive_service.py](session_archive_service.py#L480) | `_rewrite_run_graphs` | `session_root: Path, old_id: str, new_id: str, old_prefix: str, new_prefix: str` | `dict[str, str]` | Rewrite run-graph session IDs and repair the checkpoint SHA-256 chain. |
| [session_archive_service.py](session_archive_service.py#L564) | `_rewrite_generic_json_artifact_refs` | `session_root: Path, old_prefix: str, new_prefix: str` | `None` | Rewrite artifact references in non-workspace, non-hashed JSON records. |
| [session_archive_service.py](session_archive_service.py#L589) | `_rewrite_session_references` | `session_root: Path, old_id: str, new_id: str` | `None` | Correct live Session-ID-dependent references after an ID conflict. |
| [session_archive_service.py](session_archive_service.py#L613) | `_session_id_from_manifest` | `manifest: dict[str, Any]` | `str` | Implement `_session_id_from_manifest`. |
| [session_archive_service.py](session_archive_service.py#L637) | `SessionArchiveService.staging_root` | `None` | `Path` | Implement `SessionArchiveService.staging_root`. |
| [session_archive_service.py](session_archive_service.py#L644) | `SessionArchiveService.new_import_id` | `None` | `str` | Implement `SessionArchiveService.new_import_id`. |
| [session_archive_service.py](session_archive_service.py#L647) | `SessionArchiveService.pending_upload_path` | `import_id: str` | `Path` | Implement `SessionArchiveService.pending_upload_path`. |
| [session_archive_service.py](session_archive_service.py#L651) | `SessionArchiveService._staged_path` | `import_id: str` | `Path` | Implement `SessionArchiveService._staged_path`. |
| [session_archive_service.py](session_archive_service.py#L656) | `SessionArchiveService._validate_import_id` | `import_id: str` | `str` | Implement `SessionArchiveService._validate_import_id`. |
| [session_archive_service.py](session_archive_service.py#L662) | `SessionArchiveService._session_key` | `session_id: str` | `tuple[str, str]` | Build the job key guarding one durable Session state directory. |
| [session_archive_service.py](session_archive_service.py#L667) | `SessionArchiveService._import_key` | `import_id: str` | `tuple[str, str]` | Build the job key guarding one staged archive upload. |
| [session_archive_service.py](session_archive_service.py#L671) | `SessionArchiveService._begin_job` | `key: tuple[str, str], state: str, error: Exception` | `str` | Claim one resource key before leaving the lock for heavy work. |
| [session_archive_service.py](session_archive_service.py#L692) | `SessionArchiveService._end_job` | `key: tuple[str, str], token: str` | `bool` | Release one resource key after commit or rollback. |
| [session_archive_service.py](session_archive_service.py#L710) | `SessionArchiveService._active` | `session_id: str` | `bool` | Implement `SessionArchiveService._active`. |
| [session_archive_service.py](session_archive_service.py#L719) | `SessionArchiveService.export_session` | `session_id: str` | `ExportedSessionArchive` | Build one portable archive, refusing active Sessions. |
| [session_archive_service.py](session_archive_service.py#L746) | `SessionArchiveService._build_export` | `session_id: str, workspace: Workspace, state_path: Path` | `ExportedSessionArchive` | Implement `SessionArchiveService._build_export`. |
| [session_archive_service.py](session_archive_service.py#L966) | `SessionArchiveService.stage_upload` | `import_id: str, pending_path: Path` | `dict[str, Any]` | Publish one uploaded staging file and return its sanitized preview. |
| [session_archive_service.py](session_archive_service.py#L987) | `SessionArchiveService.preview_staged` | `import_id: str` | `dict[str, Any]` | Validate one staged archive and report what import would create. |
| [session_archive_service.py](session_archive_service.py#L1005) | `SessionArchiveService.discard_staged` | `import_id: str` | `None` | Remove one uncommitted staged archive. |
| [session_archive_service.py](session_archive_service.py#L1018) | `SessionArchiveService._preview_payload` | `import_id: str, inspected: _InspectedArchive` | `dict[str, Any]` | Implement `SessionArchiveService._preview_payload`. |
| [session_archive_service.py](session_archive_service.py#L1084) | `SessionArchiveService._session_exists` | `session_id: str` | `bool` | Implement `SessionArchiveService._session_exists`. |
| [session_archive_service.py](session_archive_service.py#L1104) | `SessionArchiveService._candidate_session_id` | `source_id: str` | `str` | Implement `SessionArchiveService._candidate_session_id`. |
| [session_archive_service.py](session_archive_service.py#L1113) | `SessionArchiveService.import_staged` | `import_id: str, name: str \| None` | `dict[str, Any]` | Extract, rewrite references if needed, and register one staged archive. |
| [session_archive_service.py](session_archive_service.py#L1133) | `SessionArchiveService._commit_import` | `inspected: _InspectedArchive, name: str \| None, import_id: str` | `dict[str, Any]` | Implement `SessionArchiveService._commit_import`. |
| [session_archive_service.py](session_archive_service.py#L1273) | `SessionArchiveService._inspect_archive` | `path: Path` | `_InspectedArchive` | Implement `SessionArchiveService._inspect_archive`. |
| [session_archive_service.py](session_archive_service.py#L1509) | `SessionArchiveService._read_member` | `archive: zipfile.ZipFile, info: zipfile.ZipInfo, rel: str, limit: int` | `bytes` | Implement `SessionArchiveService._read_member`. |
| [session_archive_service.py](session_archive_service.py#L1521) | `SessionArchiveService._read_json_member` | `archive: zipfile.ZipFile, info: zipfile.ZipInfo, rel: str` | `Any` | Implement `SessionArchiveService._read_json_member`. |
| [session_archive_service.py](session_archive_service.py#L1530) | `SessionArchiveService._validate_metadata` | `value: object` | `dict[str, Any]` | Implement `SessionArchiveService._validate_metadata`. |
| [session_archive_service.py](session_archive_service.py#L1562) | `SessionArchiveService._extract_validated_session` | `inspected: _InspectedArchive, destination: Path` | `None` | Implement `SessionArchiveService._extract_validated_session`. |
| [session_archive_service.py](session_archive_service.py#L1585) | `SessionArchiveService._validate_extracted_session` | `session_root: Path, session_id: str` | `None` | Implement `SessionArchiveService._validate_extracted_session`. |
| [session_service.py](session_service.py#L32) | `_tap_compaction_stream` | `linear: 'ContextHandlerLinear', on_delta: Callable[[str], None]` | `Iterator[None]` | Forward the compaction model output to ``on_delta`` while it streams. |
| [session_service.py](session_service.py#L96) | `SessionService.delete_async` | `session_id: str, confirmation: str` | `'SessionDeleteOperation'` | Implement `SessionService.delete_async`. |
| [session_service.py](session_service.py#L107) | `SessionService.delete_operation` | `operation_id: str` | `'SessionDeleteOperation'` | Implement `SessionService.delete_operation`. |
| [session_service.py](session_service.py#L114) | `SessionService.is_deleting` | `session_id: str` | `bool` | Implement `SessionService.is_deleting`. |
| [session_service.py](session_service.py#L122) | `SessionService._run_delete` | `operation_id: str, confirmation: str` | `None` | Implement `SessionService._run_delete`. |
| [session_service.py](session_service.py#L138) | `SessionService._context_providers` | `session_id: str, session: 'Session', workspace: Workspace, policy: ToolPolicy, role: str, agent_name: str` | `tuple[ContextProvider, ...]` | Materialize every module and plugin source for one Agent. |
| [session_service.py](session_service.py#L169) | `SessionService.create` | `session_id: str, name: str, project_path: Path \| None, project_id: str \| None` | `Workspace` | Register an empty Session and its durable workspace metadata. |
| [session_service.py](session_service.py#L207) | `SessionService.list` | `None` | `tuple[Workspace, ...]` | List durable workspace records, including sessions configured later. |
| [session_service.py](session_service.py#L215) | `SessionService.touch_activity` | `session_id: str` | `None` | Implement `SessionService.touch_activity`. |
| [session_service.py](session_service.py#L220) | `SessionService.ensure_coordinator` | `session_id: str, connector_id: str \| None` | `None` | Build or retain the Session's required coordinator from saved profile. |
| [session_service.py](session_service.py#L327) | `SessionService.compact` | `session_id: str, agent_name: str, on_event: Callable[[str, str, dict], None] \| None, on_delta: Callable[[str], None] \| None` | `Agent` | Compact one existing Session Agent through its configured fetcher. |
| [session_service.py](session_service.py#L397) | `SessionService.rebuild_swarm` | `session_id: str, connector_id: str \| None` | `None` | Materialize the safe console blueprint into the Session's one swarm. |
| [session_service.py](session_service.py#L441) | `SessionService.create_runtime_worker` | `session_id: str, name: str, system_prompt: str, connector_id: str \| None` | `Agent` | Build one worker using the effective Session profile and ToolRegistry. |
| [session_service.py](session_service.py#L500) | `SessionService.preview_agent` | `session_id: str, name: str, connector_id: str \| None, context_handler_name: str \| None` | `Agent` | Build one detached Agent for a no-I/O request preview. |
| [session_service.py](session_service.py#L581) | `SessionService.sample_mcp` | `session_id: str, params: Any, connector_id: str \| None` | `Any` | Execute one approved stateless MCP sampling request with no tools. |
| [session_service.py](session_service.py#L657) | `SessionService._resolved_api_url` | `profile: dict[str, object], connector_id: str` | `str` | Resolve a profile endpoint, falling back to connector metadata. |
| [session_service.py](session_service.py#L665) | `SessionService._agent_budget` | `profile: dict[str, object], name: str` | `tuple[int, int, int]` | Resolve one Agent's optional execution overrides from the profile. |
| [session_service.py](session_service.py#L677) | `SessionService._resolve_connector_id` | `session_id: str, connector_id: str \| None, profile: dict[str, object]` | `str` | Resolve a per-run connector, then optional Session default. |
| [session_service.py](session_service.py#L690) | `SessionService.delete` | `session_id: str, confirmation: str, wait_timeout: float` | `Workspace` | Force-stop, durably remove, and unregister one confirmed Session. |
| [settings_service.py](settings_service.py#L34) | `SettingsService._connector_key` | `provider: str, api_url: str, api_key: str, connector_id: str \| None, models_url: str` | `str` | Resolve a draft key without sending stored credentials to edited origins. |
| [settings_service.py](settings_service.py#L56) | `SettingsService.discover_models` | `provider: str, api_url: str, api_key: str, connector_id: str \| None, models_url: str` | `Any` | Discover models for a draft without persisting it or exposing secrets. |
| [settings_service.py](settings_service.py#L64) | `SettingsService.test_connector` | `provider: str, model: str, api_url: str, api_key: str, connector_id: str \| None` | `dict[str, bool]` | Probe one selected model with a small, explicit inference request. |
| [settings_service.py](settings_service.py#L85) | `SettingsService.global_profile` | `None` | `dict[str, Any]` | Read future-attempt defaults shared by all Sessions. |
| [settings_service.py](settings_service.py#L93) | `SettingsService.replace_global_profile` | `values: Mapping[str, Any]` | `dict[str, Any]` | Atomically replace global Session behavior defaults. |
| [settings_service.py](settings_service.py#L101) | `SettingsService.session_profile` | `session_id: str` | `dict[str, Any]` | Read effective future-attempt settings for an existing Session. |
| [settings_service.py](settings_service.py#L106) | `SettingsService.replace_session_profile` | `session_id: str, values: Mapping[str, Any]` | `dict[str, Any]` | Store a Session behavior override used only by future attempts. |
| [settings_service.py](settings_service.py#L115) | `SettingsService.clear_session_profile` | `session_id: str` | `dict[str, Any]` | Delete a Session override and restore global-default inheritance. |
| [settings_service.py](settings_service.py#L120) | `SettingsService.remove_session_tool_grants` | `session_id: str, prefix: str` | `bool` | Drop one tool namespace from a Session override, keeping inheritance. |
| [settings_service.py](settings_service.py#L130) | `SettingsService.list_connectors` | `None` | `'tuple[ConnectorView, ...]'` | List safe connector projections; secrets never cross this boundary. |
| [settings_service.py](settings_service.py#L134) | `SettingsService.create_connector` | `values: Mapping[str, object]` | `'ConnectorView'` | Create one global connector with its optional API key stored separately. |
| [settings_service.py](settings_service.py#L138) | `SettingsService.replace_connector` | `connector_id: str, values: Mapping[str, object]` | `'ConnectorView'` | Replace metadata without returning or erasing an omitted API key. |
| [settings_service.py](settings_service.py#L144) | `SettingsService.session_preferences` | `session_id: str` | `'SessionPreference'` | Implement `SettingsService.session_preferences`. |
| [settings_service.py](settings_service.py#L148) | `SettingsService.set_default_connector` | `session_id: str, connector_id: str \| None` | `'SessionPreference'` | Implement `SettingsService.set_default_connector`. |
| [settings_service.py](settings_service.py#L157) | `SettingsService.delete_connector` | `connector_id: str` | `None` | Delete metadata and clear optional Session convenience defaults. |
| [settings_service.py](settings_service.py#L162) | `SettingsService._require_session` | `session_id: str` | `None` | Raise ``UnknownSession`` before a Session-scoped settings operation. |
| [swarm_graph_service.py](swarm_graph_service.py#L34) | `_rollback_failures` | `console: ConsoleState, previous: ConsoleBlueprint, cleanup: Callable[[], object] \| None` | `list[BaseException]` | Attempt every rollback action and return failures for aggregation. |
| [swarm_graph_service.py](swarm_graph_service.py#L97) | `SwarmGraphService.snapshot` | `session_id: str, execution_id: str \| None, execution_only: bool` | `dict[str, object]` | Return the one canonical swarm execution graph snapshot. |
| [swarm_graph_service.py](swarm_graph_service.py#L164) | `SwarmGraphService._idle_view` | `session: 'Session'` | `SwarmViewSnapshot \| None` | Read the materialized idle swarm view without changing its state. |
| [swarm_graph_service.py](swarm_graph_service.py#L182) | `SwarmGraphService.live_view` | `session_id: str, execution_id: str \| None` | `SwarmViewSnapshot \| None` | Return the typed live view for an active Session attempt. |
| [swarm_graph_service.py](swarm_graph_service.py#L206) | `SwarmGraphService._live_view` | `session: 'Session', execution_id: str \| None` | `SwarmViewSnapshot \| None` | Read one live snapshot, or ``None`` when the attempt is not live. |
| [swarm_graph_service.py](swarm_graph_service.py#L221) | `SwarmGraphService.topology` | `session_id: str` | `dict[str, object]` | Return the editable static topology derived from :meth:`snapshot`. |
| [swarm_graph_service.py](swarm_graph_service.py#L245) | `SwarmGraphService._workflow_document` | `blueprint: ConsoleBlueprint` | `dict[str, object]` | Project only durable configuration and hash its canonical content. |
| [swarm_graph_service.py](swarm_graph_service.py#L263) | `SwarmGraphService.replace_workflow` | `session_id: str, expected_revision: str, nodes: list[dict], edges: list[dict], mappers: dict[str, str], routers: dict[str, list[str]]` | `dict[str, object]` | Commit a validated workflow atomically against execution start and other editors. |
| [swarm_graph_service.py](swarm_graph_service.py#L317) | `SwarmGraphService.materialize` | `session_id: str, connector_id: str \| None` | `None` | Rebuild the live swarm from the durable blueprint. |
| [swarm_graph_service.py](swarm_graph_service.py#L340) | `SwarmGraphService.control_nodes` | `session_id: str` | `list[dict[str, object]]` | Return agent nodes used to pre-register control views. |
| [swarm_graph_service.py](swarm_graph_service.py#L388) | `SwarmGraphService.add_agent` | `session_id: str, name: str, system_prompt: str, created_by: Any` | `SwarmGraphResult` | Add one worker to the durable and live graph through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L438) | `SwarmGraphService.remove_agent` | `session_id: str, name: str` | `SwarmGraphResult` | Remove one worker from the durable and live graph through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L487) | `SwarmGraphService.dispatch_agent` | `session_id: str, name: str, system_prompt: str, dispatch: Callable[[object], object], created_by: str \| None` | `SwarmGraphResult` | Create one Worker and dispatch its first task through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L566) | `SwarmGraphService.add_connection` | `session_id: str, source: str, target: str` | `SwarmGraphResult` | Add one acyclic dependency edge through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L589) | `SwarmGraphService.remove_connection` | `session_id: str, source: str, target: str` | `SwarmGraphResult` | Remove one dependency edge through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L612) | `SwarmGraphService.set_mapper` | `session_id: str, agent: str, mode: str` | `SwarmGraphResult` | Set one declarative mapper through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L635) | `SwarmGraphService.set_router` | `session_id: str, agent: str, targets: list[str]` | `SwarmGraphResult` | Set one fixed router target list through one path. |
| [swarm_graph_service.py](swarm_graph_service.py#L658) | `SwarmGraphService._mutate` | `session_id: str, mutate: Callable[[ConsoleState], None], apply_live: Callable[[object], str], status: str` | `SwarmGraphResult` | Apply one persisted topology mutation and mirror it to a live swarm. |
| [swarm_graph_service.py](swarm_graph_service.py#L699) | `SwarmGraphService._decorate` | `graph: dict[str, object], blueprint: object, live: bool, overlay_workflow: bool, current_view: SwarmViewSnapshot \| None` | `None` | Attach roles, mappers, routers, revision and the data source. |
| [swarm_graph_service.py](swarm_graph_service.py#L887) | `SwarmGraphService._session` | `session_id: str` | `'Session'` | Resolve one Session without hiding an unknown identity. |
| [swarm_graph_service.py](swarm_graph_service.py#L902) | `SwarmGraphService._is_live` | `session: 'Session'` | `bool` | Return whether the Session has an active execution attempt. |
| [swarm_graph_service.py](swarm_graph_service.py#L915) | `SwarmGraphService._require_console` | `session: 'Session'` | `ConsoleState` | Require the durable console state used by every topology mutation. |
| [swarm_graph_service.py](swarm_graph_service.py#L932) | `SwarmGraphService._require_live_swarm` | `session: 'Session'` | `object` | Require a materialized live swarm for an active mutation. |
| [task_history_service.py](task_history_service.py#L4) | `persist_task_history` | `session: Any` | `Any` | Implement `persist_task_history`. |
| [task_history_service.py](task_history_service.py#L9) | `restore_task_history` | `session: Any, swarm: Any` | `Any` | Implement `restore_task_history`. |
| [task_history_service.py](task_history_service.py#L14) | `session_has_agent` | `core: Any, session_id: Any, agent_id: Any` | `Any` | Return whether the identity belongs to the Session's current roster. |
| [task_history_service.py](task_history_service.py#L25) | `_clip` | `value: Any, limit: Any` | `Any` | Implement `_clip`. |
| [task_history_service.py](task_history_service.py#L30) | `bounded_task_record` | `record: Any` | `Any` | Return a detail payload with bounded work-package fields. |
| [task_history_service.py](task_history_service.py#L41) | `task_records` | `core: Any, session_id: Any, agent_id: Any, execution_id: Any` | `Any` | Read task facts without installing a historical scheduler. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [agent_control.py](agent_control.py#L15) | `SteeringInstruction` | `None` | `str` | A model-visible steering string with a durable delivery identity. |
| [agent_control.py](agent_control.py#L31) | `SteeringSubmission` | `steer_id: str, target_agents: tuple[str, ...]` | `object` | One queued steering command and its fixed recipient snapshot. |
| [agent_control.py](agent_control.py#L38) | `_CombinedForceEvent` | `global_control: ExecutionController, view: 'AgentControlView'` | `object` | Expose the force state of a global and local controller as one event. |
| [agent_control.py](agent_control.py#L86) | `AgentControlView` | `owner: 'SessionRunControl', agent_id: str` | `object` | Duck-typed llmfetcher control view for one concrete Agent. |
| [agent_control.py](agent_control.py#L235) | `SessionRunControl` | `global_control: ExecutionController, approval_handler: Callable[..., dict[str, object]] \| None, connector_id: str \| None` | `object` | Route Session-wide and Agent-local controls to active swarm Agents. |
| [agent_control.py](agent_control.py#L456) | `AgentControlReceipt` | `session_id: str, execution_id: str, agent_id: str, action: str, target_agents: tuple[str, ...], queued: bool, steer_id: str \| None` | `object` | Acknowledgement for one accepted Agent control command. |
| [context_provider.py](context_provider.py#L18) | `WorkspaceContextProvider` | `project_path: Path \| None, state_path: Path, agent_name: str` | `object` | Expose the bound project and Angelus state directories to an Agent. |
| [context_provider.py](context_provider.py#L62) | `WorkspaceContextFactory` | `None` | `object` | Materialize the workspace source for one Agent. |
| [execution_service.py](execution_service.py#L24) | `UnknownSession` | `None` | `LookupError` | Raised when a lifecycle request does not name a registered session. |
| [execution_service.py](execution_service.py#L29) | `_JournalBinding` | `attempt: ExecutionAttempt[object] \| None` | `object` | Attempt-scoped target used by a swarm hook before worker scheduling. |
| [execution_service.py](execution_service.py#L70) | `_GraphCheckpointCadence` | `event_threshold: int, seconds_threshold: float` | `object` | Decide when a RunGraph snapshot is worth committing. |
| [execution_service.py](execution_service.py#L184) | `ExecutionService` | `core: 'AngelusCore'` | `object` | Perform Session execution lifecycle use cases without transport code. |
| [project_service.py](project_service.py#L36) | `ProjectAccess` | `workspaces: Any, state_root: Path \| None` | `object` | Single server-side resolver for Session ownership, notes and Global grants. |
| [project_service.py](project_service.py#L116) | `ProjectService` | `core: 'AngelusCore', access: ProjectAccess \| None` | `object` | Coordinate project lifecycle, session ownership and navigation pins. |
| [session_archive_service.py](session_archive_service.py#L52) | `ArchiveValidationPolicy` | `max_archive_bytes: int, max_uncompressed_bytes: int, max_files: int, max_manifest_bytes: int, max_json_metadata_bytes: int` | `object` | Shared limits used by both export and import validation. |
| [session_archive_service.py](session_archive_service.py#L113) | `SessionArchiveError` | `None` | `ValueError` | A Session archive is malformed, unsupported, unsafe or corrupt. |
| [session_archive_service.py](session_archive_service.py#L117) | `SessionArchiveConflict` | `None` | `RuntimeError` | The requested Session cannot be exported while it is active. |
| [session_archive_service.py](session_archive_service.py#L122) | `ExportedSessionArchive` | `filename: str, media_type: str, data: bytes, manifest: dict[str, Any]` | `object` | One completed export ready to be streamed to a client. |
| [session_archive_service.py](session_archive_service.py#L132) | `_ArchiveJob` | `state: str, token: str` | `object` | One in-flight archive job that owns a resource key. |
| [session_archive_service.py](session_archive_service.py#L146) | `_InspectedArchive` | `path: Path, archive_size: int, manifest: dict[str, Any], metadata: dict[str, Any], preferences: dict[str, Any] \| None, total_uncompressed: int, warnings: tuple[str, ...]` | `object` | Validated archive facts shared by preview and commit. |
| [session_archive_service.py](session_archive_service.py#L622) | `SessionArchiveService` | `core: 'AngelusCore'` | `object` | Export and import Angelus-native Session archives. |
| [session_service.py](session_service.py#L73) | `SessionDeleteOperation` | `operation_id: str, session_id: str, state: str, error: str \| None` | `object` | Provide `SessionDeleteOperation` behavior. |
| [session_service.py](session_service.py#L80) | `SessionService` | `core: 'AngelusCore'` | `object` | Create Sessions and materialize their required coordinator when runnable. |
| [settings_service.py](settings_service.py#L16) | `SettingsService` | `core: 'AngelusCore'` | `object` | Apply settings transactions without letting HTTP handlers own policy. |
| [swarm_graph_service.py](swarm_graph_service.py#L57) | `SwarmGraphResult` | `status: str, snapshot: dict[str, object], payload: object \| None` | `object` | Outcome of one topology mutation plus the canonical graph snapshot. |
| [swarm_graph_service.py](swarm_graph_service.py#L71) | `WorkflowError` | `code: str, message: str, revision: str \| None` | `ConsoleDomainError` | A structured workflow commit failure safe for HTTP presentation. |
| [swarm_graph_service.py](swarm_graph_service.py#L79) | `SwarmGraphService` | `core: 'AngelusCore'` | `object` | Read and mutate one Session's swarm execution graph through one path. |

<!-- END GENERATED SYMBOL MAP -->
