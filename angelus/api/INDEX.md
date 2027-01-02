# angelus/api/ — Phase 1 HTTP INDEX

Routes are transport adapters only. They resolve `AngelusCore` from app state,
validate HTTP input, call one service, and map known domain errors to HTTP.
They do not own Session, Agent, execution, persistence or credentials.

| File | Mounted routes | Responsibility |
|---|---|---|
| `__init__.py` | `/`, `/favicon.ico`, `/static/*` | Install mounted routers and SPA shell; call core shutdown hook. |
| `sessions.py` | `/api/sessions` | Create/list/delete Session identities and page legacy transcript projection. |
| `session_archive.py` | `/api/sessions/{id}/export`, `/api/sessions/import/...` | Native `.angelus-session` download, staged upload preview, commit and discard. |
| `projects.py` | `/api/projects…`, `/api/navigation/pins` | Project lifecycle, Session ownership move, Global-note authorization, Project note-index policy and persistent navigation pins. |
| `notes.py` | `/api/sessions/{id}/notes…`, `/api/sessions/{id}/note-index` | Session-owned Agent/Session/Project/Global notes, revision checks and the four-layer index policy projection. |
| `runs.py` | `/api/runs`, `/api/runs/{id}/…` | Start (including optional targeted Agent), inspect, stop/force-stop and event-index cursor-resumable replay/follow of one Session attempt. |
| `attachments.py` | `/api/sessions/{id}/attachments/images` | Session-scoped image upload (bounded raw bytes plus `filename` query) and validated download. Owns no storage; the Session aggregate owns the bytes. |
| `settings.py` | `/api/connectors`, `/api/settings/run-profile`, `/api/sessions/{id}/run-profile` | Connector CRUD and global/Session future-run settings. |
| `providers.py` | `/api/providers` | Read installed LLMFetcher provider capabilities. |
| `workspace_directory.py` | `/api/workspace-directory/pick` | HTTP mapping over the backend system resource-manager adapter. |
| `session_console.py` | `/api/sessions/{id}/agents`, graph, workflow, plan, events, lifecycle SSE, usage and context routes | Session console with graph projection, durable lifecycle follow, editable workflow, and bounded context exchange. |
| `external_agent_hub.py` | `/api/external-agents` | External Agent definition CRUD, explicit local-process discovery, inspection, and capability-gated portable-context reads/writes. |
| `mcp.py` | `/api/mcp/servers`, `/api/sessions/{id}/mcp-bindings` | Managed server CRUD/probe/OAuth and Session role/tool grants through the core MCP service. |
| `plugins.py` | `/api/plugins` | Controlled plugin discovery/lifecycle, persisted settings, static assets, and active declarative panel actions. |

## Not Mounted in Phase 1

`compact.py` and `external_agents.py` are retained historic source
files but are not registered by `include_api_routes`. They must not be used as
backend capabilities or revived route-by-route; their replacement belongs to
the next Session-projection phase. Removed `connectors.py`/`profiles.py` are
replaced solely by `settings.py`.

## Function Map

| Source | Function / method | Semantics |
|---|---|---|
| `__init__.py` | `include_api_routes` | Register Phase-1 routers, static assets and host shutdown callback. |
| `sessions.py` | `list_sessions`, `create_session`, `delete_session` | Session identity lifecycle over `SessionService`. |
| `sessions.py` | `get_session_messages` | Bounded legacy conversation projection for selected Session. |
| `runs.py` | `start_run`, `run_status`, stop endpoints | Execution lifecycle over `ExecutionService`; validates image references and optional targeted Agent before dispatch. |
| `attachments.py` | `upload_image`, `download_image` | Session-scoped image transport over the Session-owned attachment store. |
| `session_console.py` | graph/workflow/plan/events/context endpoints | Console projection over Session execution evidence, the editable workflow and persisted contexts; context export pages durable history and import appends only to idle Agents. |
| `settings.py` | connector/profile endpoints | Settings use cases over `SettingsService`. |
| `providers.py` | `list_providers` | Runtime capability read. |
| `workspace_directory.py` | directory picker endpoint | Delegate desktop-only selection to `platform_module`; never invoke browser/Tauri pickers. |
| `external_agent_hub.py` | External Agent CRUD/discovery/health/capabilities/sessions/contexts | Hub API; discovery is an explicit read-only scan and context exchange is capability-gated with no connector-secret serialization. |
| `plugins.py` | plugin lifecycle/settings/panel action endpoints | Register/load controlled packages; validate persistent settings and transient host-rendered panel input. |

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `runs.py` | `RunImageReference`, `RunRequest`, `StopRequest` | Typed input for starting/cancelling a Session attempt; image refs are validated Session attachment IDs only, never paths or remote URLs. |
| `sessions.py` | `CreateSessionRequest`, `DeleteSessionRequest` | Typed Session registration/deletion input. |
| `settings.py` | `ConnectorPayload`, `ProfilePayload` | Typed connector and future-run profile input. |
| `external_agent_hub.py` | `ExternalAgentInput` | Typed non-secret HTTP definition body for one external Agent runtime. |

## Remote model discovery

`POST /api/connectors/models`: draft fields `{connector_id?, provider, api_url?, api_key?, models_url?}`; returns `{models:[{id,name}],has_more}`. Blank API key may reuse an unchanged saved connector. Errors: 401/403 credentials, 404 unknown connector, 422 invalid/unsupported endpoint, 429 rate limit, 502 upstream, 504 timeout.


## Connector workspace

`POST /api/connectors/test`: connector_id?, name?, provider, model, api_url?, api_key?. Performs an explicit small model request (32 output tokens, dispatcher retries disabled; SDK retry policy remains handler-owned), returning `{ok:true}`; neither saves nor binds. Error text is sanitized.

## Atomic workflow workspace API

- `GET /api/sessions/{id}/workflow`: pure persisted configuration with content-hash `revision`, `editable`, `lock_reason` and current execution identity. No runtime nodes are injected.
- `PUT /api/sessions/{id}/workflow`, `If-Match: "<revision>"`: complete `{nodes,edges,mappers,routers}` replacement. Node ID/instructions and direct-successor routes are validated; missing map entries reset defaults, while an empty router target list remains explicitly empty.
- Missing precondition returns 428; invalid draft returns 422; stale revision or active execution returns 409 with a structured code. Materialization failure returns 500 after restoring previous configuration and instances; drafts remain client-owned.
- `GET /api/sessions/{id}/graph?execution_only=true&execution_id=…`: execution evidence without filling nodes/edges from current configuration. The existing default graph projection remains available to current consumers.
- Existing `/events/attempts` supplies the read-only execution selector. This workspace exposes no historical-context write or replay operation.

## Persisted call ledger

`GET /api/sessions/{id}/agents/{agent}/calls` accepts `limit` and optional
`execution_id`. Omitted identity selects the in-process attempt or the latest
persisted attempt after restart. The additive response `execution_id` identifies
the source (null when none exists); unknown explicit executions return 404 and
invalid/out-of-session identities fail closed. No recovery/model dispatch occurs.

## Durable compaction history

GET `/api/sessions/{id}/agents/{agent}/context/compactions` accepts before/limit
and returns bounded metadata plus available/next_before/has_more. GET the same
path with `/{compaction_id}` returns the frozen plan/boundary, generated summary,
status and request attempts/raw replies/usage. Missing IDs return 404; storage
errors are visible domain failures. Reads neither resume models nor reconcile
unfinished records. No new-format history is reported as available=false.


Trace v1 read routes: /api/sessions/{session_id}/trace/calls/{call_id},
/trace/requests/{attempt_id}, /trace/streams, /trace/streams/{stream_id}.
Stream ranges use UTF-8 after_byte/max_bytes; requests expose capture completeness.
Session ownership is enforced before reading; these routes never create executions or call models.

## Session archive API

- `GET /api/sessions/{session_id}/export` returns a portable `.angelus-session` ZIP with a `manifest.json` envelope, SQLite backup snapshots, SHA-256 file checksums and redacted credential fields. Active Sessions return 409; unknown Sessions return 404.
- `POST /api/sessions/import/preview` accepts the raw archive bytes (not multipart), validates structure, checksums, path safety, SQLite and Trace v2, then returns a staged `import_id`, the source/target identity, conflict flag, summary and warnings. It creates no Session.
- `POST /api/sessions/import/{import_id}` commits one idle, unassigned local Session, optionally overriding its display name; conflict imports choose a new ID and rewrite live references. `DELETE /api/sessions/import/{import_id}` discards an uncommitted staged upload.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [__init__.py](__init__.py#L29) | `include_api_routes` | `app: FastAPI, core: AngelusCore` | `None` | Install API routes and the local workbench assets on one host. |
| [attachments.py](attachments.py#L33) | `_manifest_lock` | `root: Path` | `PooledLock` | Return the handle for the per-artifact-root manifest lock. |
| [attachments.py](attachments.py#L56) | `attachment_capabilities` | `None` | `dict[str, object]` | Publish the attachment limits used by both UI validation and storage. |
| [attachments.py](attachments.py#L76) | `_store` | `request: Request, session_id: str` | `Any` | Implement `_store`. |
| [attachments.py](attachments.py#L87) | `upload_image` | `session_id: str, request: Request, filename: str` | `dict` | Accept bounded raw image bytes without requiring a multipart parser. |
| [attachments.py](attachments.py#L103) | `download_image` | `session_id: str, attachment_id: str, request: Request` | `FileResponse` | Serve an existing validated image only within its owning Session. |
| [attachments.py](attachments.py#L116) | `_artifact_root` | `request: Request, session_id: str, create: bool` | `Path` | Implement `_artifact_root`. |
| [attachments.py](attachments.py#L131) | `_safe_filename` | `value: str` | `str` | Implement `_safe_filename`. |
| [attachments.py](attachments.py#L141) | `_read_manifest` | `path: Path` | `dict` | Implement `_read_manifest`. |
| [attachments.py](attachments.py#L152) | `upload_artifact` | `session_id: str, payload: ArtifactUpload, request: Request` | `dict` | Register a bounded user file for the Session memory/artifact tools. |
| [attachments.py](attachments.py#L189) | `download_artifact` | `session_id: str, artifact_id: str, request: Request` | `FileResponse` | Download one user artifact by its content hash. |
| [compact.py](compact.py#L65) | `_AbstractText.characters` | `None` | `int` | Number of characters already returned by :meth:`feed`. |
| [compact.py](compact.py#L69) | `_AbstractText.feed` | `chunk: str` | `str` | Return the text made displayable by ``chunk`` (empty when nothing yet). |
| [compact.py](compact.py#L107) | `_core` | `request: Request` | `AngelusCore` | Implement `_core`. |
| [compact.py](compact.py#L111) | `_frame` | `stage: str, detail: str, kind: str, **extra: Any` | `str` | Implement `_frame`. |
| [compact.py](compact.py#L116) | `compact_session` | `session_id: str, payload: CompactRequest, request: Request` | `StreamingResponse` | Run compaction through the live Session Agent and stream delta frames. |
| [dependencies.py](dependencies.py#L10) | `get_core` | `request: Request` | `AngelusCore` | Return the installed composition root or fail explicitly. |
| [error_reporting.py](error_reporting.py#L20) | `write_failure` | `state_root: Path, request: Request, exc: Exception` | `Path` | Append one failure and its traceback to the state-root log. |
| [error_reporting.py](error_reporting.py#L44) | `install_error_reporting` | `app: FastAPI, state_root: Path` | `None` | Answer unhandled exceptions with JSON detail and log their traceback. |
| [external_agent_hub.py](external_agent_hub.py#L42) | `_core` | `request: Request` | `AngelusCore` | Resolve the application composition root from FastAPI state. |
| [external_agent_hub.py](external_agent_hub.py#L58) | `list_external_agents` | `request: Request` | `dict[str, object]` | List all durable external Agent definitions. |
| [external_agent_hub.py](external_agent_hub.py#L71) | `discover_external_agent_processes` | `request: Request` | `dict[str, object]` | Read local known Agent processes without attaching or persisting one. |
| [external_agent_hub.py](external_agent_hub.py#L86) | `external_agent_contexts` | `agent_id: str, request: Request, cursor: str \| None, limit: int` | `dict[str, object]` | List one bounded page of readable external context descriptors. |
| [external_agent_hub.py](external_agent_hub.py#L119) | `read_external_agent_context` | `agent_id: str, context_id: str, request: Request` | `dict[str, object]` | Read one external context as a credential-redacted portable package. |
| [external_agent_hub.py](external_agent_hub.py#L145) | `write_external_agent_context` | `agent_id: str, request: Request, payload: object` | `dict[str, object]` | Write a user-selected portable package through an audited adapter. |
| [external_agent_hub.py](external_agent_hub.py#L173) | `get_external_agent` | `agent_id: str, request: Request` | `dict[str, object]` | Read one durable external Agent definition. |
| [external_agent_hub.py](external_agent_hub.py#L195) | `create_external_agent` | `request: Request, payload: object` | `dict[str, object]` | Create one external Agent definition without contacting it. |
| [external_agent_hub.py](external_agent_hub.py#L216) | `replace_external_agent` | `agent_id: str, request: Request, payload: object` | `dict[str, object]` | Replace one external Agent definition without contacting it. |
| [external_agent_hub.py](external_agent_hub.py#L240) | `delete_external_agent` | `agent_id: str, request: Request` | `None` | Remove one configuration definition without deleting its connector. |
| [external_agent_hub.py](external_agent_hub.py#L260) | `external_agent_health` | `agent_id: str, request: Request` | `dict[str, object]` | Perform a non-executing adapter health check. |
| [external_agent_hub.py](external_agent_hub.py#L280) | `external_agent_capabilities` | `agent_id: str, request: Request` | `dict[str, object]` | Read capabilities advertised by an installed adapter without running it. |
| [external_agent_hub.py](external_agent_hub.py#L303) | `external_agent_sessions` | `agent_id: str, request: Request, limit: int` | `dict[str, object]` | List bounded remote session summaries without importing or running them. |
| [external_agent_hub.py](external_agent_hub.py#L328) | `_parse_input` | `payload: object` | `ExternalAgentDefinition` | Decode a strict JSON request object into a typed definition. |
| [external_agent_hub.py](external_agent_hub.py#L375) | `_definition` | `value: ExternalAgentDefinition` | `dict[str, object]` | Serialize a definition without resolving connector credentials. |
| [external_agent_hub.py](external_agent_hub.py#L395) | `_candidate` | `value: ExternalAgentCandidate` | `dict[str, object]` | Serialize one ephemeral process observation without secrets. |
| [external_agent_hub.py](external_agent_hub.py#L417) | `_health` | `value: ExternalAgentHealth` | `dict[str, object]` | Serialize a typed health observation for the HTTP response. |
| [external_agent_hub.py](external_agent_hub.py#L434) | `_capability` | `value: ExternalAgentCapability` | `dict[str, object]` | Serialize one typed capability declaration for the HTTP response. |
| [external_agent_hub.py](external_agent_hub.py#L451) | `_session` | `value: ExternalAgentSession` | `dict[str, object]` | Serialize one remote session without treating references as local paths. |
| [external_agent_hub.py](external_agent_hub.py#L470) | `_context` | `value: ExternalAgentContext` | `dict[str, object]` | Serialize one external context descriptor for an HTTP response. |
| [external_agent_hub.py](external_agent_hub.py#L482) | `_package` | `value: ContextPackage` | `dict[str, object]` | Serialize a credential-redacted portable context package. |
| [external_agent_hub.py](external_agent_hub.py#L502) | `_message` | `value: ContextMessage` | `dict[str, object]` | Serialize one non-executable portable context record. |
| [external_agent_hub.py](external_agent_hub.py#L514) | `_tool` | `value: ContextToolCall` | `dict[str, object]` | Serialize one historical tool call without an executable handle. |
| [external_agent_hub.py](external_agent_hub.py#L526) | `_transfer_result` | `value: ContextTransferResult` | `dict[str, object]` | Serialize a typed context write acknowledgement. |
| [external_agents.py](external_agents.py#L21) | `_require_mapping` | `payload: Any` | `dict[str, Any]` | Validate an untyped JSON body before passing it to the hub service. |
| [external_agents.py](external_agents.py#L29) | `external_agent_hub_page` | `None` | `FileResponse` | Serve the standalone External Agent Hub without altering the main shell. |
| [external_agents.py](external_agents.py#L40) | `list_external_providers` | `None` | `dict[str, Any]` | List built-in provider capabilities and connection status. |
| [external_agents.py](external_agents.py#L46) | `configure_external_provider` | `provider_id: str, payload: dict[str, Any]` | `dict[str, Any]` | Save public provider endpoint metadata without accepting credentials. |
| [external_agents.py](external_agents.py#L52) | `probe_external_provider` | `provider_id: str` | `dict[str, Any]` | Probe a Provider without creating a vendor session or turn. |
| [external_agents.py](external_agents.py#L78) | `auto_detect_external_providers` | `None` | `dict[str, Any]` | Probe all implemented local providers without persisting configuration. |
| [external_agents.py](external_agents.py#L99) | `discover_external_sessions` | `provider_id: str, project_path: str \| None` | `dict[str, Any]` | Discover readable vendor sessions through a registered fixed adapter. |
| [external_agents.py](external_agents.py#L119) | `import_discovered_session` | `provider_id: str, external_session_id: str, payload: dict[str, Any]` | `dict[str, Any]` | Import one readable external session into a new Angelus workspace. |
| [external_agents.py](external_agents.py#L156) | `get_external_session_meta` | `session_id: str` | `dict[str, Any]` | Return additive source metadata for an Angelus session. |
| [external_agents.py](external_agents.py#L163) | `export_session_archive` | `session_id: str` | `Response` | Download a credential-free Angelus Session Archive v1 ZIP. |
| [external_agents.py](external_agents.py#L173) | `import_preview` | `payload: dict[str, Any]` | `dict[str, Any]` | Validate an archive or transcript and report projected import fidelity. |
| [external_agents.py](external_agents.py#L193) | `commit_import` | `payload: dict[str, Any]` | `dict[str, Any]` | Create a new session from a validated archive or transcript source. |
| [external_agents.py](external_agents.py#L212) | `transfer_preview` | `session_id: str, payload: dict[str, Any]` | `dict[str, Any]` | Preview a native-history or handoff transfer without provider side effects. |
| [external_agents.py](external_agents.py#L234) | `create_external_link` | `payload: dict[str, Any]` | `dict[str, Any]` | Create a safe Angelus UUID link to an external provider session. |
| [external_agents.py](external_agents.py#L253) | `list_external_links` | `None` | `dict[str, Any]` | List external links excluding ephemeral control lease tokens. |
| [external_agents.py](external_agents.py#L259) | `heartbeat_external_lease` | `link_id: str, payload: dict[str, Any]` | `dict[str, Any]` | Acquire or renew a tab-scoped exclusive external control lease. |
| [external_agents.py](external_agents.py#L269) | `external_link_action` | `link_id: str, payload: dict[str, Any]` | `dict[str, Any]` | Validate a capability-gated action and require the controller lease. |
| [mcp.py](mcp.py#L22) | `_service` | `request: Request` | `Any` | Implement `_service`. |
| [mcp.py](mcp.py#L23) | `_pending` | `request: Request` | `MCPOAuthPendingDocument` | Read the in-flight OAuth transaction document. |
| [mcp.py](mcp.py#L26) | `_write_pending` | `request: Request, value: MCPOAuthPendingDocument` | `None` | Persist the in-flight OAuth transaction document. |
| [mcp.py](mcp.py#L29) | `_call` | `operation: Any` | `Any` | Implement `_call`. |
| [mcp.py](mcp.py#L36) | `list_servers` | `request: Request` | `Any` | Implement `list_servers`. |
| [mcp.py](mcp.py#L39) | `create_server` | `request: Request, payload: dict[str, Any]` | `Any` | Implement `create_server`. |
| [mcp.py](mcp.py#L42) | `register_server_async` | `request: Request, payload: dict[str, Any]` | `Any` | Implement `register_server_async`. |
| [mcp.py](mcp.py#L46) | `operation_status` | `operation_id: str, request: Request` | `Any` | Implement `operation_status`. |
| [mcp.py](mcp.py#L50) | `replace_server` | `server_id: str, request: Request, payload: dict[str, Any]` | `Any` | Implement `replace_server`. |
| [mcp.py](mcp.py#L53) | `remove_server` | `server_id: str, request: Request` | `Any` | Implement `remove_server`. |
| [mcp.py](mcp.py#L56) | `remove_server_async` | `server_id: str, request: Request` | `Any` | Implement `remove_server_async`. |
| [mcp.py](mcp.py#L60) | `probe_server` | `server_id: str, request: Request` | `Any` | Implement `probe_server`. |
| [mcp.py](mcp.py#L63) | `capabilities` | `server_id: str, request: Request` | `Any` | Implement `capabilities`. |
| [mcp.py](mcp.py#L67) | `get_bindings` | `session_id: str, request: Request` | `Any` | Implement `get_bindings`. |
| [mcp.py](mcp.py#L75) | `put_bindings` | `session_id: str, request: Request, payload: dict[str, Any]` | `Any` | Implement `put_bindings`. |
| [mcp.py](mcp.py#L83) | `oauth_connect` | `server_id: str, request: Request, payload: dict[str, Any]` | `Any` | Implement `oauth_connect`. |
| [mcp.py](mcp.py#L93) | `oauth_callback` | `state: str, code: str, request: Request` | `Any` | Implement `oauth_callback`. |
| [mcp.py](mcp.py#L108) | `oauth_disconnect` | `server_id: str, request: Request` | `Any` | Implement `oauth_disconnect`. |
| [mcp.py](mcp.py#L112) | `oauth_refresh` | `server_id: str, request: Request` | `Any` | Implement `oauth_refresh`. |
| [memory.py](memory.py#L17) | `_store` | `request: Request` | `SessionMemoryStore` | Implement `_store`. |
| [memory.py](memory.py#L23) | `_known` | `request: Request, session_id: str` | `None` | Implement `_known`. |
| [memory.py](memory.py#L30) | `memory_capabilities` | `session_id: str, request: Request` | `dict[str, object]` | Implement `memory_capabilities`. |
| [memory.py](memory.py#L40) | `list_artifacts` | `session_id: str, request: Request` | `dict[str, object]` | Implement `list_artifacts`. |
| [memory.py](memory.py#L47) | `list_handoffs` | `session_id: str, request: Request` | `dict[str, object]` | Implement `list_handoffs`. |
| [memory.py](memory.py#L54) | `get_handoff` | `session_id: str, handoff_id: str, request: Request` | `dict[str, object]` | Implement `get_handoff`. |
| [memory.py](memory.py#L63) | `create_handoff` | `session_id: str, request: Request, payload: dict[str, Any]` | `dict[str, object]` | Implement `create_handoff`. |
| [notes.py](notes.py#L15) | `_store` | `request: Request, session_id: str, agent: str \| None, core: AngelusCore \| None` | `NoteStore` | Bind note storage; Project scope follows server-side Session ownership. |
| [notes.py](notes.py#L40) | `_policy` | `request: Request, session_id: str, agent_name: str \| None, core: AngelusCore \| None` | `NoteIndexPolicy` | Resolve the four-layer index policy for this Session's own project. |
| [notes.py](notes.py#L51) | `_payload` | `payload: object` | `dict[str, Any]` | Implement `_payload`. |
| [notes.py](notes.py#L58) | `list_notes` | `session_id: str, request: Request, scope: str, query: str, include_inactive: bool, agent: str \| None` | `dict[str, object]` | List or search notes in one scope, with current and all Agent pin targets. |
| [notes.py](notes.py#L76) | `create_note` | `session_id: str, request: Request, payload: object, agent: str \| None` | `dict[str, object]` | Create one note in the explicitly requested scope. |
| [notes.py](notes.py#L87) | `update_note` | `session_id: str, scope: str, note_id: str, request: Request, payload: object, agent: str \| None` | `dict[str, object]` | Update selected fields of one note with optimistic revision checking. |
| [notes.py](notes.py#L99) | `delete_note` | `session_id: str, scope: str, note_id: str, request: Request, revision: int \| None, agent: str \| None` | `dict[str, object]` | Mark one note deleted after an optional revision check. |
| [notes.py](notes.py#L109) | `note_index` | `session_id: str, request: Request, agent: str \| None` | `dict[str, object]` | Project Global defaults, Project overrides, Agent overrides and effective values. |
| [notes.py](notes.py#L119) | `update_note_index` | `session_id: str, request: Request, payload: object, agent: str \| None, global_default: bool, project_default: bool` | `dict[str, object]` | Update one index policy layer; index toggles never grant note access. |
| [notes.py](notes.py#L131) | `pin_note` | `session_id: str, scope: str, note_id: str, request: Request, agent: str, pinned: bool` | `dict[str, object]` | Pin or unpin one active note body for the explicitly selected Agent. |
| [plugins.py](plugins.py#L35) | `_core` | `request: Request` | `AngelusCore` | Resolve the host's only plugin manager ownership graph. |
| [plugins.py](plugins.py#L51) | `active_plugins` | `request: Request` | `dict[str, object]` | Return only currently active browser-loadable plugin packages. |
| [plugins.py](plugins.py#L64) | `plugin_status` | `request: Request` | `dict[str, object]` | Return discovered, registered, inactive, and active plugin status. |
| [plugins.py](plugins.py#L77) | `rescan_plugins` | `request: Request` | `dict[str, object]` | Refresh declarative package discovery without executing plugin code. |
| [plugins.py](plugins.py#L91) | `register_plugin` | `name: str, payload: PluginConfirmation, request: Request` | `dict[str, object]` | Register one validated discovered package without importing it. |
| [plugins.py](plugins.py#L111) | `load_plugin` | `plugin_id: str, payload: PluginConfirmation, request: Request` | `dict[str, object]` | Load one registered plugin after confirmation and permission approval. |
| [plugins.py](plugins.py#L135) | `unload_plugin` | `plugin_id: str, payload: PluginConfirmation, request: Request` | `dict[str, object]` | Unload one plugin while retaining its package, grants, and settings. |
| [plugins.py](plugins.py#L169) | `get_plugin_settings` | `plugin_id: str, request: Request` | `dict[str, object]` | Read typed non-secret settings and schema for one plugin. |
| [plugins.py](plugins.py#L186) | `put_plugin_settings` | `plugin_id: str, request: Request, values: object` | `dict[str, object]` | Validate and persist one plugin's non-secret scalar settings. |
| [plugins.py](plugins.py#L208) | `invoke_plugin_panel` | `plugin_id: str, panel_id: str, request: Request, values: object` | `dict[str, object]` | Submit transient user input to one active declarative plugin panel. |
| [plugins.py](plugins.py#L242) | `_action_result_json` | `result: PluginUiActionResult` | `dict[str, str]` | Serialize one typed plugin action result for the browser. |
| [plugins.py](plugins.py#L255) | `plugin_static` | `name: str, asset: str, request: Request` | `FileResponse` | Serve one active plugin's manifest-whitelisted static asset. |
| [projects.py](projects.py#L77) | `_call` | `operation: Callable[[], T]` | `T` | Translate domain failures into stable HTTP status codes. |
| [projects.py](projects.py#L91) | `_project` | `project: Project` | `dict[str, Any]` | Project one durable project record into the public response shape. |
| [projects.py](projects.py#L104) | `_pin` | `pin: NavigationPin` | `dict[str, Any]` | Project one navigation pin reference. |
| [projects.py](projects.py#L114) | `_pins` | `pins: tuple[NavigationPin, ...]` | `dict[str, list[dict[str, Any]]]` | Wrap an ordered pin list in the shared response envelope. |
| [projects.py](projects.py#L120) | `list_projects` | `request: Request, include_archived: bool` | `dict[str, list[dict[str, Any]]]` | List durable project groups, active first. |
| [projects.py](projects.py#L128) | `create_project` | `payload: CreateProjectRequest, request: Request` | `dict[str, object]` | Create one project group. |
| [projects.py](projects.py#L136) | `rename_project` | `project_id: str, payload: RenameProjectRequest, request: Request` | `dict[str, object]` | Rename one project without changing its identity. |
| [projects.py](projects.py#L144) | `archive_project` | `project_id: str, request: Request` | `dict[str, object]` | Archive one project so it accepts no new sessions. |
| [projects.py](projects.py#L152) | `unarchive_project` | `project_id: str, request: Request` | `dict[str, object]` | Restore one archived project. |
| [projects.py](projects.py#L160) | `delete_project` | `project_id: str, payload: DeleteProjectRequest, request: Request` | `dict[str, str]` | Delete one empty confirmed project and remove its navigation pin. |
| [projects.py](projects.py#L168) | `update_global_notes_access` | `project_id: str, payload: GlobalNotesAccessRequest, request: Request` | `dict[str, object]` | Explicitly grant or revoke Agent Global-note access for one project. |
| [projects.py](projects.py#L176) | `list_navigation_pins` | `request: Request` | `dict[str, list[dict[str, Any]]]` | Return all persisted navigation pins in order. |
| [projects.py](projects.py#L182) | `set_navigation_pin` | `payload: PinRequest, request: Request` | `dict[str, list[dict[str, Any]]]` | Pin or unpin one existing project/session idempotently. |
| [projects.py](projects.py#L190) | `reorder_navigation_pins` | `payload: PinOrderRequest, request: Request` | `dict[str, list[dict[str, Any]]]` | Persist a new full ordering of the existing navigation pins. |
| [projects.py](projects.py#L198) | `_project_policy` | `core: Any, project_id: str` | `NoteIndexPolicy` | Bind a policy view to one existing Project's own notes directory. |
| [projects.py](projects.py#L209) | `project_note_index` | `project_id: str, request: Request` | `dict[str, object]` | Return the Project layer over Global note index defaults. |
| [projects.py](projects.py#L216) | `update_project_note_index` | `project_id: str, request: Request, payload: object` | `dict[str, object]` | Write Project note index overrides; null inherits the Global default. |
| [providers.py](providers.py#L18) | `_core` | `request: Request` | `AngelusCore` | Resolve the application-owned core and its provider catalog. |
| [providers.py](providers.py#L24) | `list_providers` | `request: Request` | `dict[str, list[str]]` | Return providers available from the installed LLMFetcher handlers. |
| [runs.py](runs.py#L22) | `_status_wire` | `snapshot: Any` | `dict[str, Any]` | Expose the stable React run projection from the kernel snapshot. |
| [runs.py](runs.py#L55) | `RunRequest.require_input` | `None` | `'RunRequest'` | Implement `RunRequest.require_input`. |
| [runs.py](runs.py#L99) | `_core` | `request: Request` | `AngelusCore` | Resolve the app-owned core without constructing a fallback instance. |
| [runs.py](runs.py#L105) | `start_run` | `payload: RunRequest, request: Request` | `dict[str, Any]` | Start one attempt against the Session's configured coordinator. |
| [runs.py](runs.py#L125) | `run_status` | `session_id: str, request: Request` | `dict[str, Any]` | Return current process state; manifest is the restart source. |
| [runs.py](runs.py#L134) | `_stop` | `session_id: str, payload: StopRequest, request: Request, force: bool` | `dict[str, Any]` | Implement `_stop`. |
| [runs.py](runs.py#L148) | `stop_run` | `session_id: str, payload: StopRequest, request: Request` | `dict[str, Any]` | Request graceful stop through the attempt's only controller. |
| [runs.py](runs.py#L154) | `force_stop_run` | `session_id: str, payload: StopRequest, request: Request` | `dict[str, Any]` | Escalate the same request and close every registered live resource. |
| [runs.py](runs.py#L159) | `_resolve_mcp_approval` | `request: Request, session_id: str, approval_id: str, payload: McpApprovalRequest` | `dict[str, Any]` | Validate and route one MCP approval decision to the live attempt. |
| [runs.py](runs.py#L187) | `resolve_mcp_approval` | `session_id: str, payload: McpApprovalRequest, request: Request` | `dict[str, Any]` | Resolve one pending MCP approval for this Session's live attempt. |
| [runs.py](runs.py#L195) | `resolve_mcp_approval_by_path` | `session_id: str, approval_id: str, payload: McpApprovalRequest, request: Request` | `dict[str, Any]` | Resolve one pending MCP approval addressed by path identifier. |
| [runs.py](runs.py#L206) | `control_run` | `session_id: str, payload: AgentControlRequest, request: Request` | `dict[str, object]` | Apply one control command to every Agent or one selected Agent. |
| [session_archive.py](session_archive.py#L32) | `_archive_content_disposition` | `filename: str` | `str` | Build an ASCII-safe Content-Disposition with an RFC 5987 UTF-8 name. |
| [session_archive.py](session_archive.py#L42) | `_cleanup` | `path: Path` | `None` | Implement `_cleanup`. |
| [session_archive.py](session_archive.py#L50) | `export_session_archive` | `session_id: str, request: Request` | `Response` | Download one portable ``.angelus-session`` archive. |
| [session_archive.py](session_archive.py#L74) | `preview_session_import` | `request: Request` | `dict` | Accept a raw archive upload, validate it, and return import preview. |
| [session_archive.py](session_archive.py#L112) | `commit_session_import` | `import_id: str, request: Request, payload: ImportCommitRequest \| None` | `dict` | Create one idle, unassigned local Session from a previewed archive. |
| [session_archive.py](session_archive.py#L133) | `discard_session_import` | `import_id: str, request: Request` | `dict[str, bool]` | Discard an uncommitted staged archive. |
| [session_console.py](session_console.py#L18) | `_tracked_stream` | `request: Request, session_id: str, generator: Iterator[str]` | `Iterator[str]` | Attach one SSE response to the current attempt for MCP approvals. |
| [session_console.py](session_console.py#L136) | `_service` | `request: Request` | `Any` | Resolve the installed console projection service. |
| [session_console.py](session_console.py#L149) | `_call` | `fn: Any` | `Any` | Map console-domain failures raised by one deferred route action. |
| [session_console.py](session_console.py#L164) | `agents` | `session_id: str, request: Request` | `Any` | Return safe metadata for all Session Agents. |
| [session_console.py](session_console.py#L176) | `agent_tasks` | `session_id: str, agent_id: str, request: Request, execution_id: str \| None, limit: int, before: int` | `Any` | Implement `agent_tasks`. |
| [session_console.py](session_console.py#L189) | `agent_task` | `session_id: str, agent_id: str, task_id: str, request: Request, execution_id: str \| None` | `Any` | Implement `agent_task`. |
| [session_console.py](session_console.py#L198) | `graph` | `session_id: str, request: Request, execution_id: str \| None, execution_only: bool` | `Any` | Return the selected/latest execution graph for this Session. |
| [session_console.py](session_console.py#L210) | `graph_events` | `session_id: str, request: Request, cursor: int, execution_id: str \| None, last_event_id: str \| None` | `StreamingResponse` | Replay and follow standardized RunGraph events for one execution. |
| [session_console.py](session_console.py#L245) | `workflow` | `session_id: str, request: Request` | `Any` | Return the persisted, editable Session workflow blueprint. |
| [session_console.py](session_console.py#L249) | `save_workflow` | `session_id: str, body: WorkflowPayload, request: Request, if_match: str \| None` | `Any` | Replace a complete idle workflow with optimistic concurrency. |
| [session_console.py](session_console.py#L266) | `recover_graph` | `session_id: str, body: RecoveryRequest, request: Request` | `Any` | Create a new guided attempt from a verified RunGraph checkpoint. |
| [session_console.py](session_console.py#L276) | `graph_info` | `session_id: str, request: Request` | `Any` | Return compact graph counts and editability. |
| [session_console.py](session_console.py#L288) | `add_agent` | `session_id: str, body: AgentEdit, request: Request` | `Any` | Persist one worker and rebuild the idle graph. |
| [session_console.py](session_console.py#L301) | `delete_agent` | `session_id: str, name: str, request: Request` | `Any` | Implement `delete_agent`. |
| [session_console.py](session_console.py#L303) | `delete_agent_body` | `session_id: str, body: AgentEdit, request: Request` | `Any` | Implement `delete_agent_body`. |
| [session_console.py](session_console.py#L305) | `add_connection` | `session_id: str, body: ConnectionEdit, request: Request` | `Any` | Implement `add_connection`. |
| [session_console.py](session_console.py#L307) | `delete_connection` | `session_id: str, body: ConnectionEdit, request: Request` | `Any` | Implement `delete_connection`. |
| [session_console.py](session_console.py#L309) | `mapper` | `session_id: str, body: MapperEdit, request: Request` | `Any` | Implement `mapper`. |
| [session_console.py](session_console.py#L311) | `router_edit` | `session_id: str, body: RouterEdit, request: Request` | `Any` | Implement `router_edit`. |
| [session_console.py](session_console.py#L313) | `plan` | `session_id: str, request: Request, agent: str \| None` | `Any` | Implement `plan`. |
| [session_console.py](session_console.py#L317) | `replace_plan` | `session_id: str, body: PlanPayload, request: Request, agent: str` | `Any` | Implement `replace_plan`. |
| [session_console.py](session_console.py#L322) | `update_plan_task` | `session_id: str, task_id: str, body: TaskStatusPayload, request: Request, agent: str` | `Any` | Implement `update_plan_task`. |
| [session_console.py](session_console.py#L325) | `events` | `session_id: str, request: Request, execution_id: str \| None, before: int \| None, limit: int` | `Any` | Implement `events`. |
| [session_console.py](session_console.py#L330) | `event_attempts` | `session_id: str, request: Request` | `Any` | Implement `event_attempts`. |
| [session_console.py](session_console.py#L335) | `steers` | `session_id: str, request: Request, agent: str \| None` | `Any` | Implement `steers`. |
| [session_console.py](session_console.py#L339) | `events_stream` | `session_id: str, request: Request, cursor: int, ephemeral_cursor: int \| None, last_event_id: str \| None` | `StreamingResponse` | Follow durable lifecycle facts so the browser renders live deltas. |
| [session_console.py](session_console.py#L387) | `_combined_event_frame` | `channel: str, cursor: object, event: object` | `str` | Encode one combined-channel SSE frame. |
| [session_console.py](session_console.py#L403) | `events_combined` | `session_id: str, request: Request, graph_cursor: int, event_cursor: int, ephemeral_cursor: int \| None, execution_id: str \| None, last_event_id: str \| None` | `StreamingResponse` | Follow graph and lifecycle events over one SSE connection. |
| [session_console.py](session_console.py#L550) | `usage` | `session_id: str, request: Request` | `Any` | Implement `usage`. |
| [session_console.py](session_console.py#L552) | `usage_series` | `session_id: str, request: Request` | `Any` | Implement `usage_series`. |
| [session_console.py](session_console.py#L554) | `context` | `session_id: str, agent: str, request: Request, before: int \| None, limit: int` | `Any` | Return the newest context page or one older cursor page. |
| [session_console.py](session_console.py#L571) | `archive_context` | `session_id: str, agent: str, request: Request, before: int \| None, limit: int` | `Any` | Return one archive-only page of one Agent's compacted-out context. |
| [session_console.py](session_console.py#L589) | `export_context` | `session_id: str, agent: str, request: Request, before: int \| None, limit: int` | `dict[str, object]` | Export one bounded durable context page without reading all history. |
| [session_console.py](session_console.py#L622) | `import_context` | `session_id: str, agent: str, request: Request, payload: object` | `Any` | Append a selected portable package to one idle Session Agent. |
| [session_console.py](session_console.py#L649) | `context_graph` | `session_id: str, agent: str, request: Request` | `Any` | Implement `context_graph`. |
| [session_console.py](session_console.py#L651) | `request_preview` | `session_id: str, agent: str, body: RequestPreviewInput, request: Request` | `Any` | Compose the next dispatch-ready model request without sending it. |
| [session_console.py](session_console.py#L666) | `context_blocks` | `session_id: str, agent: str, request: Request, context_handler: str, fresh: bool` | `Any` | Return the context block order rows without composing a request body. |
| [session_console.py](session_console.py#L688) | `compaction_input` | `session_id: str, agent: str, request: Request` | `Any` | Implement `compaction_input`. |
| [session_console.py](session_console.py#L691) | `agent_calls` | `session_id: str, agent: str, request: Request, limit: int, execution_id: str \| None` | `Any` | Return the journal-derived LLM call ledger for one Agent. |
| [session_console.py](session_console.py#L710) | `_core_context_exchange` | `request: Request` | `Any` | Resolve the application-owned portable context exchange service. |
| [session_console.py](session_console.py#L725) | `_package` | `value: ContextPackage` | `dict[str, object]` | Serialize one portable package without exposing executable tool data. |
| [session_console.py](session_console.py#L740) | `compaction_history` | `session_id: str, agent: str, request: Request, before: int \| None, limit: int` | `Any` | Implement `compaction_history`. |
| [session_console.py](session_console.py#L745) | `compaction_record` | `session_id: str, agent: str, compaction_id: str, request: Request` | `Any` | Implement `compaction_record`. |
| [session_console.py](session_console.py#L749) | `trace_call` | `session_id: str, call_id: str, request: Request` | `Any` | Implement `trace_call`. |
| [session_console.py](session_console.py#L753) | `trace_request` | `session_id: str, attempt_id: str, request: Request` | `Any` | Implement `trace_request`. |
| [session_console.py](session_console.py#L757) | `trace_streams` | `session_id: str, request: Request, execution_id: str \| None` | `Any` | Implement `trace_streams`. |
| [session_console.py](session_console.py#L761) | `trace_stream` | `session_id: str, stream_id: str, request: Request, after_byte: int, max_bytes: int` | `Any` | Implement `trace_stream`. |
| [sessions.py](sessions.py#L29) | `_session_status` | `snapshot: Any` | `str` | Implement `_session_status`. |
| [sessions.py](sessions.py#L68) | `_core` | `request: Request` | `AngelusCore` | Resolve the app-owned core without manufacturing application state. |
| [sessions.py](sessions.py#L73) | `_open_directory` | `path: Path` | `None` | Ask the host desktop to open an existing directory. |
| [sessions.py](sessions.py#L100) | `list_sessions` | `request: Request` | `dict[str, list[dict[str, Any]]]` | List durable workspace identities, not process-local execution state. |
| [sessions.py](sessions.py#L121) | `list_workspaces` | `request: Request` | `dict[str, list[dict[str, Any]]]` | Compatibility alias during the session/workspace naming migration. |
| [sessions.py](sessions.py#L132) | `create_session` | `payload: CreateSessionRequest, request: Request` | `dict[str, Any]` | Create an empty session; omitted project_id leaves it ungrouped. |
| [sessions.py](sessions.py#L153) | `create_workspace` | `payload: CreateSessionRequest, request: Request` | `dict[str, Any]` | Compatibility alias for clients that still call a workspace a workspace. |
| [sessions.py](sessions.py#L159) | `open_session_folder` | `session_id: str, request: Request` | `dict[str, str]` | Open the session project directory in the host file manager. |
| [sessions.py](sessions.py#L174) | `delete_session` | `session_id: str, payload: DeleteSessionRequest, request: Request` | `dict[str, str]` | Delete one confirmed Session after its active execution has stopped. |
| [sessions.py](sessions.py#L187) | `delete_session_async` | `session_id: str, payload: DeleteSessionRequest, request: Request` | `dict[str, Any]` | Implement `delete_session_async`. |
| [sessions.py](sessions.py#L197) | `delete_operation_status` | `operation_id: str, request: Request` | `dict[str, Any]` | Implement `delete_operation_status`. |
| [sessions.py](sessions.py#L205) | `rename_session` | `session_id: str, payload: RenameSessionRequest, request: Request` | `dict[str, str]` | Rename one Session without changing its state or execution history. |
| [sessions.py](sessions.py#L217) | `move_session_project` | `session_id: str, payload: MoveSessionRequest, request: Request` | `dict[str, object]` | Atomically assign, move or unassign one idle Session. |
| [sessions.py](sessions.py#L232) | `get_session_messages` | `session_id: str, request: Request, before: int \| None, limit: int, agent: str \| None` | `dict[str, Any]` | Return one Agent's durable context as a chronological chat page. |
| [settings.py](settings.py#L74) | `_core` | `request: Request` | `AngelusCore` | Resolve host-owned core without creating a second settings store. |
| [settings.py](settings.py#L84) | `tool_registry` | `request: Request` | `ToolCatalog` | Return categories and tools actually registered by backend providers. |
| [settings.py](settings.py#L97) | `context_handlers` | `None` | `dict[str, Any]` | Return the context strategies available to future Session runs. |
| [settings.py](settings.py#L126) | `version` | `None` | `RuntimeVersions` | Return independent Angelus and llmfetcher runtime versions. |
| [settings.py](settings.py#L136) | `list_connectors` | `request: Request` | `dict[str, list[ConnectorView]]` | List global connectors without serializing credentials in HTTP output. |
| [settings.py](settings.py#L142) | `test_connector` | `payload: ConnectorTestPayload, request: Request` | `Any` | Probe the draft model without saving or binding a connector. |
| [settings.py](settings.py#L156) | `discover_models` | `payload: ModelDiscoveryPayload, request: Request` | `Any` | Return remote model metadata; never save drafts or serialize secrets. |
| [settings.py](settings.py#L170) | `create_connector` | `payload: ConnectorPayload, request: Request` | `ConnectorView` | Create one globally reusable connector and return its public projection. |
| [settings.py](settings.py#L179) | `replace_connector` | `connector_id: str, payload: ConnectorPayload, request: Request` | `ConnectorView` | Replace metadata, retaining a secret when the supplied API key is blank. |
| [settings.py](settings.py#L190) | `delete_connector` | `connector_id: str, request: Request` | `None` | Delete connector metadata and clear optional Session defaults. |
| [settings.py](settings.py#L203) | `get_global_profile` | `request: Request` | `dict[str, Any]` | Return global defaults for future Session attempts, not a live config. |
| [settings.py](settings.py#L209) | `put_global_profile` | `payload: ProfilePayload, request: Request` | `dict[str, Any]` | Validate then atomically replace global defaults for later attempts. |
| [settings.py](settings.py#L218) | `get_session_profile` | `session_id: str, request: Request` | `dict[str, Any]` | Return one Session's effective future-attempt profile and inheritance. |
| [settings.py](settings.py#L227) | `put_session_profile` | `session_id: str, payload: ProfilePayload, request: Request` | `dict[str, Any]` | Validate then atomically replace one Session's future-run override. |
| [settings.py](settings.py#L238) | `delete_session_profile` | `session_id: str, request: Request` | `dict[str, Any]` | Discard a Session override and return its now-inherited effective profile. |
| [settings.py](settings.py#L247) | `get_session_preferences` | `session_id: str, request: Request` | `SessionPreference` | Return optional UI preferences, including the default connector. |
| [settings.py](settings.py#L262) | `put_session_preferences` | `session_id: str, payload: SessionPreferencesPayload, request: Request` | `SessionPreference` | Implement `put_session_preferences`. |
| [workspace_directory.py](workspace_directory.py#L19) | `pick_workspace_directory` | `None` | `dict[str, bool \| str \| None]` | Ask the system resource manager to select one absolute directory. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [attachments.py](attachments.py#L47) | `ArtifactUpload` | `data_base64: str, logical_name: str, mime_type: str` | `BaseModel` | JSON upload contract for non-image Session artifacts. |
| [compact.py](compact.py#L43) | `CompactRequest` | `agent: str` | `BaseModel` | Provide `CompactRequest` behavior. |
| [compact.py](compact.py#L47) | `_AbstractText` | `None` | `object` | Turn the streamed compaction response into clean, incremental text. |
| [external_agent_hub.py](external_agent_hub.py#L20) | `ExternalAgentInput` | `id: str, title: str, adapter_kind: str, endpoint: str, connector_id: str, enabled: bool, description: str` | `object` | Validated HTTP body fields for a complete external Agent definition. |
| [plugins.py](plugins.py#L22) | `PluginConfirmation` | `confirm: bool, grant_permissions: bool` | `BaseModel` | Explicit browser confirmation required for executable plugin actions. |
| [projects.py](projects.py#L24) | `CreateProjectRequest` | `name: str, project_id: str \| None` | `BaseModel` | Input for creating one project group. |
| [projects.py](projects.py#L32) | `RenameProjectRequest` | `name: str` | `BaseModel` | Input for renaming one project group. |
| [projects.py](projects.py#L39) | `DeleteProjectRequest` | `confirmation: str` | `BaseModel` | Explicit confirmation for deleting an empty project. |
| [projects.py](projects.py#L45) | `GlobalNotesAccessRequest` | `read: bool \| None, write: bool \| None` | `BaseModel` | Explicit Agent Global-note authorization toggles. |
| [projects.py](projects.py#L53) | `PinRequest` | `target_type: Literal['project', 'session'], target_id: str, pinned: bool` | `BaseModel` | Input for pinning or unpinning one existing target. |
| [projects.py](projects.py#L62) | `PinItem` | `target_type: Literal['project', 'session'], target_id: str` | `BaseModel` | One navigation pin identity used by a full-order update. |
| [projects.py](projects.py#L70) | `PinOrderRequest` | `items: list[PinItem]` | `BaseModel` | New order for every current navigation pin. |
| [runs.py](runs.py#L36) | `RunImageReference` | `attachment_id: str, media_type: Literal['image/png', 'image/jpeg', 'image/webp', 'image/gif'], detail: Literal['auto', 'low', 'high']` | `BaseModel` | An existing Session image, never arbitrary paths or remote URLs. |
| [runs.py](runs.py#L45) | `RunRequest` | `session_id: str, message: str, images: list[RunImageReference], target_agent: str \| None, connector_id: str \| None` | `BaseModel` | HTTP input for one configured Session execution. |
| [runs.py](runs.py#L61) | `StopRequest` | `reason: str` | `BaseModel` | HTTP input for either graceful or forced stop. |
| [runs.py](runs.py#L67) | `McpApprovalRequest` | `approval_id: str \| None, decision: Literal['allow', 'reject'], remember: bool, content: dict[str, str] \| None` | `BaseModel` | HTTP input resolving one pending MCP sampling/elicitation approval. |
| [runs.py](runs.py#L78) | `AgentControlRequest` | `agent_id: str, action: str, message: str, reason: str, images: list[RunImageReference]` | `object` | Typed input for an all-Agent or targeted runtime command. |
| [session_archive.py](session_archive.py#L26) | `ImportCommitRequest` | `name: str \| None` | `BaseModel` | Optional display-name override when committing a previewed archive. |
| [session_console.py](session_console.py#L38) | `AgentEdit` | `name: str, system_prompt: str` | `object` | Typed input for an idle graph worker edit. |
| [session_console.py](session_console.py#L49) | `ConnectionEdit` | `source: str, target: str` | `object` | Typed input for a directed dependency mutation. |
| [session_console.py](session_console.py#L60) | `MapperEdit` | `agent: str, mode: str` | `object` | Typed input for a declarative input mapper. |
| [session_console.py](session_console.py#L71) | `RouterEdit` | `agent: str, targets: list[str]` | `object` | Typed input for a declarative dynamic router. |
| [session_console.py](session_console.py#L83) | `RequestPreviewInput` | `message: str, context_handler: str \| None` | `object` | Typed input for one no-send next-request composition. |
| [session_console.py](session_console.py#L98) | `RecoveryRequest` | `execution_id: str \| None` | `object` | Optional source execution selected for safe guided recovery. |
| [session_console.py](session_console.py#L104) | `WorkflowNode` | `id: str, system_prompt: str` | `BaseModel` | Stable identity and instructions of one persisted Agent. |
| [session_console.py](session_console.py#L111) | `WorkflowEdge` | `source: str, target: str` | `BaseModel` | One declared dependency, never a runtime delegation. |
| [session_console.py](session_console.py#L118) | `WorkflowPayload` | `nodes: list[WorkflowNode], edges: list[WorkflowEdge], mappers: dict[str, str], routers: dict[str, list[str]]` | `BaseModel` | One complete draft; plans and credentials are not editable here. |
| [session_console.py](session_console.py#L127) | `PlanPayload` | `goal: str, summary: str, tasks: list[dict[str, object]]` | `BaseModel` | Provide `PlanPayload` behavior. |
| [session_console.py](session_console.py#L133) | `TaskStatusPayload` | `status: str` | `BaseModel` | Provide `TaskStatusPayload` behavior. |
| [sessions.py](sessions.py#L34) | `CreateSessionRequest` | `session_id: str \| None, name: str, project_path: str \| None, project_id: str \| None` | `BaseModel` | HTTP input for an empty logical Session and its workspace. |
| [sessions.py](sessions.py#L43) | `DeleteSessionRequest` | `confirmation: str` | `BaseModel` | Explicit confirmation for an irreversible session-data deletion. |
| [sessions.py](sessions.py#L49) | `RenameSessionRequest` | `name: str` | `BaseModel` | HTTP input for changing one Session's display name only. |
| [sessions.py](sessions.py#L55) | `MoveSessionRequest` | `project_id: str \| None` | `BaseModel` | HTTP input for assigning, moving or unassigning one idle Session. |
| [settings.py](settings.py#L26) | `ConnectorPayload` | `name: str, provider: str, model: str, api_url: str, api_key: str` | `BaseModel` | Public connector metadata plus an optional write-only API key. |
| [settings.py](settings.py#L44) | `ModelDiscoveryPayload` | `connector_id: str \| None, provider: str, api_url: str, api_key: str, models_url: str` | `BaseModel` | Unsaved connector fields used only for remote model discovery. |
| [settings.py](settings.py#L53) | `ConnectorTestPayload` | `connector_id: str \| None, provider: str, model: str, api_url: str, api_key: str, name: str` | `BaseModel` | One explicit draft inference probe, independent of saved configuration. |
| [settings.py](settings.py#L63) | `ProfilePayload` | `settings: dict[str, Any]` | `BaseModel` | A complete profile document for global defaults or one Session override. |
| [settings.py](settings.py#L255) | `SessionPreferencesPayload` | `default_connector_id: str \| None` | `BaseModel` | Optional Session convenience settings, independent from run profile. |

<!-- END GENERATED SYMBOL MAP -->
