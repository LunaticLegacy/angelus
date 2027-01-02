# mcp_module/ — Managed MCP INDEX

| File | Responsibility |
|---|---|
| `store.py` | Secret-separated server catalog and Session role/tool bindings. |
| `bridge.py` | Official MCP SDK connections, discovery, invocation and cancellation. |
| `service.py` | Process lifecycle, cache invalidation, runtime warnings and dynamic ToolRegistry provider. |
| `__init__.py` | Public exports. |

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [bridge.py](bridge.py#L48) | `_connection_error` | `exc: BaseException` | `str` | Flatten AnyIO/TaskGroup wrappers into one bounded warning detail. |
| [bridge.py](bridge.py#L56) | `_safe_name_part` | `value: str` | `str` | Implement `_safe_name_part`. |
| [bridge.py](bridge.py#L61) | `_model_dump` | `value: Any` | `Any` | Return SDK Pydantic models as JSON-compatible values. |
| [bridge.py](bridge.py#L82) | `MCPServer.from_record` | `record: MCPServerRecord, secrets: MCPSecrets` | `'MCPServer'` | Validate one decrypted server record into a connectable definition. |
| [bridge.py](bridge.py#L201) | `MCPToolBridge.set_approval_handler` | `handler: Any \| None` | `None` | Install or replace the blocking browser approval callback. |
| [bridge.py](bridge.py#L205) | `MCPToolBridge.set_sampling_handler` | `handler: Any \| None` | `None` | Install or replace the approved stateless sampling callback. |
| [bridge.py](bridge.py#L210) | `MCPToolBridge.warnings` | `None` | `tuple[MCPBridgeWarning, ...]` | Return non-fatal server startup failures observed by this bridge. |
| [bridge.py](bridge.py#L215) | `MCPToolBridge._approval_agent` | `server: str` | `str` | Return the sole active caller for a server, or coordinator fallback. |
| [bridge.py](bridge.py#L221) | `MCPToolBridge._emit` | `kind: str, server: str, data: Any` | `None` | Forward credential-free MCP runtime metadata to the host Trace. |
| [bridge.py](bridge.py#L229) | `MCPToolBridge._run_loop` | `None` | `None` | Own the asyncio loop used by all run-scoped MCP transports. |
| [bridge.py](bridge.py#L234) | `MCPToolBridge.start` | `None` | `list[Tool]` | Discover remote MCP tools and return native synchronous wrappers. |
| [bridge.py](bridge.py#L249) | `MCPToolBridge.tools_for` | `agent: str, allowed: set[str] \| None` | `list[Tool]` | Create wrappers attributed to one Agent and optional allowlist. |
| [bridge.py](bridge.py#L268) | `MCPToolBridge.close` | `timeout: float` | `None` | Close every persistent transport and stop the owning event loop. |
| [bridge.py](bridge.py#L290) | `MCPToolBridge.cancel_agent` | `agent: str` | `int` | Cancel in-flight MCP calls attributed to one Agent. |
| [bridge.py](bridge.py#L305) | `MCPToolBridge._handler` | `server_name: str, tool_name: str, agent: str` | `Any` | Build a synchronous tool handler attributed to ``agent``. |
| [bridge.py](bridge.py#L323) | `MCPToolBridge._open_client` | `server: MCPServer` | `Any` | Open and retain one SDK client inside the run cleanup stack. |
| [bridge.py](bridge.py#L454) | `MCPToolBridge._ensure_client` | `server: MCPServer` | `Any` | Return a live client, asking the stack-owning task to reconnect. |
| [bridge.py](bridge.py#L467) | `MCPToolBridge._own_connections` | `None` | `None` | Open and close task-bound SDK transports in the same asyncio task. |
| [bridge.py](bridge.py#L509) | `MCPToolBridge._discard_server` | `server: MCPServer` | `None` | Close and forget one failed server without affecting healthy peers. |
| [bridge.py](bridge.py#L519) | `MCPToolBridge._discover_all` | `None` | `None` | Open each configured server independently, skipping failed peers. |
| [bridge.py](bridge.py#L550) | `MCPToolBridge._discover_tools` | `server: MCPServer, client: Any` | `None` | Page through one live client's tools into the public-name cache. |
| [bridge.py](bridge.py#L584) | `MCPToolBridge.capability_snapshot` | `None` | `MCPCapabilities` | Discover tools, resources, templates, and prompts on live clients. |
| [bridge.py](bridge.py#L592) | `MCPToolBridge.read_resource` | `server_name: str, uri: str` | `Any` | Read one MCP resource through the persistent server connection. |
| [bridge.py](bridge.py#L596) | `MCPToolBridge.subscribe_resource` | `server_name: str, uri: str` | `Any` | Subscribe to one resource; later notifications enter Trace. |
| [bridge.py](bridge.py#L600) | `MCPToolBridge.get_prompt` | `server_name: str, name: str, arguments: dict[str, str] \| None` | `Any` | Get one MCP prompt using the persistent server connection. |
| [bridge.py](bridge.py#L604) | `MCPToolBridge.complete` | `server_name: str, reference: Any, argument: dict[str, str], context_arguments: dict[str, str] \| None` | `Any` | Request MCP completion for a prompt or resource template reference. |
| [bridge.py](bridge.py#L611) | `MCPToolBridge._submit_client_method` | `server_name: str, method: str, *args: Any` | `Any` | Run one non-tool MCP capability call on the owning event loop. |
| [bridge.py](bridge.py#L618) | `MCPToolBridge._client_method` | `server_name: str, method: str, *args: Any` | `Any` | Invoke a named SDK client method without automatic replay. |
| [bridge.py](bridge.py#L637) | `MCPToolBridge._capability_snapshot_async` | `None` | `MCPCapabilities` | Collect JSON-safe full discovery data from every live server. |
| [bridge.py](bridge.py#L679) | `MCPToolBridge._call` | `server_name: str, tool_name: str, arguments: dict[str, Any], agent: str` | `dict[str, Any]` | Invoke one tool once, discarding a stale client after failure. |
| [bridge.py](bridge.py#L723) | `create_mcp_tools` | `servers: list[dict[str, Any]], approval_handler: Any \| None, sampling_handler: Any \| None, event_handler: Any \| None` | `tuple[MCPToolBridge, list[Tool]]` | Connect configured servers and expose remote tools natively. |
| [records.py](records.py#L32) | `MCPProbe.from_snapshot` | `value: JsonObject` | `'MCPProbe'` | Decode a probe payload written by an older store version. |
| [records.py](records.py#L56) | `MCPCapabilities.from_snapshot` | `value: JsonObject` | `'MCPCapabilities'` | Decode the SDK discovery snapshot produced by the bridge. |
| [records.py](records.py#L71) | `_json_objects` | `value: object, field: str` | `tuple[JsonObject, ...]` | Return an array of JSON objects, rejecting non-object entries. |
| [records.py](records.py#L138) | `MCPBinding.allows` | `role: str, agent_id: str \| None, participation: str \| None` | `bool` | Match a concrete target, retaining the legacy Worker grant. |
| [records.py](records.py#L150) | `MCPBinding.from_mapping` | `value: object` | `'MCPBinding'` | Decode one HTTP-supplied binding, rejecting malformed members. |
| [runtime.py](runtime.py#L65) | `MCPRuntime.state` | `None` | `MCPRuntimeState` | Implement `MCPRuntime.state`. |
| [runtime.py](runtime.py#L70) | `MCPRuntime.error` | `None` | `str \| None` | Implement `MCPRuntime.error`. |
| [runtime.py](runtime.py#L74) | `MCPRuntime.start` | `None` | `None` | Implement `MCPRuntime.start`. |
| [runtime.py](runtime.py#L98) | `MCPRuntime.lease` | `None` | `Iterator[MCPToolBridge]` | Implement `MCPRuntime.lease`. |
| [runtime.py](runtime.py#L111) | `MCPRuntime.drain` | `timeout: float` | `None` | Implement `MCPRuntime.drain`. |
| [runtime.py](runtime.py#L136) | `MCPRuntimeManager.ensure_ready` | `key: MCPRuntimeKey, servers: Sequence[MCPResolvedServer]` | `MCPRuntime` | Implement `MCPRuntimeManager.ensure_ready`. |
| [runtime.py](runtime.py#L153) | `MCPRuntimeManager._reclaim` | `key: MCPRuntimeKey, runtime: MCPRuntime` | `None` | Drop an owned runtime, never masking the caller's own failure. |
| [runtime.py](runtime.py#L162) | `MCPRuntimeManager.detach` | `key: MCPRuntimeKey, expected: MCPRuntime \| None` | `MCPRuntime \| None` | Remove one key's cached runtime without draining it. |
| [runtime.py](runtime.py#L192) | `MCPRuntimeManager.drop` | `key: MCPRuntimeKey, expected: MCPRuntime \| None, timeout: float` | `bool` | Detach one key's runtime and drain exactly that instance outside the lock. |
| [runtime.py](runtime.py#L212) | `MCPRuntimeManager.detach_matching` | `server_id: str \| None, revision: str \| None, uses_server: str \| None` | `tuple[MCPRuntime, ...]` | Remove every matching runtime and return exactly the detached instances. |
| [runtime.py](runtime.py#L253) | `MCPRuntimeManager.drain` | `server_id: str \| None, revision: str \| None, uses_server: str \| None, timeout: float` | `None` | Detach matching runtimes and drain exactly those instances outside the lock. |
| [runtime.py](runtime.py#L267) | `MCPRuntimeManager.close` | `timeout: float` | `None` | Implement `MCPRuntimeManager.close`. |
| [runtime.py](runtime.py#L270) | `MCPRuntimeManager.lookup` | `key: MCPRuntimeKey` | `MCPRuntime \| None` | Return the cached runtime for one key without creating or starting it. |
| [service.py](service.py#L92) | `_probe_error` | `exc: BaseException` | `str` | Flatten AnyIO/TaskGroup wrappers into an actionable probe error. |
| [service.py](service.py#L110) | `_resolved_fingerprint` | `servers: Sequence[MCPResolvedServer]` | `str` | Hash the non-secret identity of the resolved servers. |
| [service.py](service.py#L155) | `MCPService.revision` | `None` | `int` | Return the in-process catalog revision used by new attempts. |
| [service.py](service.py#L160) | `MCPService.operation` | `operation_id: str` | `MCPOperation` | Implement `MCPService.operation`. |
| [service.py](service.py#L167) | `MCPService.register_async` | `payload: Mapping[str, JsonValue]` | `MCPOperation` | Implement `MCPService.register_async`. |
| [service.py](service.py#L172) | `MCPService.remove_async` | `server_id: str` | `MCPOperation` | Implement `MCPService.remove_async`. |
| [service.py](service.py#L177) | `MCPService._new_operation` | `kind: str` | `MCPOperation` | Implement `MCPService._new_operation`. |
| [service.py](service.py#L183) | `MCPService._run_operation` | `operation_id: str, action: Callable[[], object]` | `None` | Implement `MCPService._run_operation`. |
| [service.py](service.py#L198) | `MCPService.snapshot` | `session_id: str, role: str` | `MCPRegistrySnapshot` | Return a secret-free, revisioned MCP view for an attempt. |
| [service.py](service.py#L214) | `MCPService.list_servers` | `None` | `tuple[MCPPublicServer, ...]` | Return every configured server without credentials. |
| [service.py](service.py#L218) | `MCPService.create_server` | `payload: Mapping[str, JsonValue]` | `MCPPublicServer` | Create one server and bump the catalog revision. |
| [service.py](service.py#L230) | `MCPService.replace_server` | `server_id: str, payload: Mapping[str, JsonValue]` | `MCPPublicServer` | Replace one server and revoke the bridges that resolved it. |
| [service.py](service.py#L242) | `MCPService.remove_server` | `server_id: str` | `None` | Delete one server and revoke the bridges that resolved it. |
| [service.py](service.py#L251) | `MCPService.bindings` | `session_id: str` | `tuple[MCPBinding, ...]` | Return one Session's server bindings. |
| [service.py](service.py#L257) | `MCPService._agent_participation` | `session: 'Session'` | `dict[str, str]` | Implement `MCPService._agent_participation`. |
| [service.py](service.py#L262) | `MCPService.binding_targets` | `session_id: str` | `list[dict[str, str]]` | Expose the current Session's grantable Agent identities. |
| [service.py](service.py#L274) | `MCPService.fingerprint` | `session_id: str, role: str` | `str` | Return a secret-free identity that forces future Agent rebuilding. |
| [service.py](service.py#L283) | `MCPService.replace_bindings` | `session_id: str, bindings: Sequence[MCPBinding]` | `tuple[MCPBinding, ...]` | Commit changes while the Session is idle and rebuild its tools. |
| [service.py](service.py#L329) | `MCPService.probe` | `server_id: str` | `MCPPublicServer` | Connect once, persist the discovery snapshot, and disconnect. |
| [service.py](service.py#L361) | `MCPService._prepare_servers` | `servers: Sequence[MCPResolvedServer]` | `tuple[list[MCPResolvedServer], list[MCPBridgeWarning]]` | Split resolved servers into connectable entries and non-fatal warnings. |
| [service.py](service.py#L394) | `MCPService._report_warning` | `session: 'Session', agent_name: str, warning: MCPBridgeWarning` | `None` | Persist one MCP warning through the shared runtime notice contract. |
| [service.py](service.py#L429) | `MCPService.tools` | `session: 'Session', role: str, agent_name: str` | `list[Tool]` | Return the Session's MCP tools allowed for one Agent. |
| [service.py](service.py#L536) | `MCPService.report_warnings` | `session: 'Session', role: str, agent_name: str` | `None` | Re-emit cached MCP warnings for a later attempt using the same bridge. |
| [service.py](service.py#L556) | `MCPService._runtime_failed_warning` | `valid_servers: Sequence[MCPResolvedServer], message: str` | `MCPBridgeWarning` | Build the non-fatal notice for a runtime that could not be started. |
| [service.py](service.py#L567) | `MCPService._obtain_bridge` | `key: tuple[str, str], valid_servers: Sequence[MCPResolvedServer], warnings: list[MCPBridgeWarning]` | `MCPToolBridge \| None` | Return the bridge for one resolved server set, starting it single-flight. |
| [service.py](service.py#L609) | `MCPService._start_bridge` | `key: tuple[str, str], start: _BridgeStart, valid_servers: Sequence[MCPResolvedServer]` | `tuple[MCPToolBridge \| None, str \| None]` | Connect one runtime as the single flight and publish its outcome. |
| [service.py](service.py#L683) | `MCPService._detach_bridges` | `session_id: str \| None, server_id: str \| None` | `_DetachedTransports` | Remove cached bridges, pending starts and their runtimes, without closing. |
| [service.py](service.py#L749) | `MCPService._release_bridges` | `detached: _DetachedTransports, timeout: float` | `None` | Drain detached runtimes, then close detached transports, outside every lock. |
| [service.py](service.py#L771) | `MCPService.invalidate` | `session_id: str \| None, server_id: str \| None, timeout: float` | `None` | Revoke cached bridges for one Session, one server, or everything. |
| [service.py](service.py#L792) | `MCPService.close` | `timeout: float` | `None` | Close every cached bridge. |
| [service.py](service.py#L804) | `MCPToolProvider.materialize` | `session: 'Session', policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Return the MCP tools bound to this Session and Agent. |
| [service.py](service.py#L831) | `mcp_tool_registration` | `service: MCPService` | `ToolProviderRegistration` | Register the Session-scoped MCP tool provider. |
| [store.py](store.py#L86) | `MCPStore.list` | `None` | `tuple[MCPPublicServer, ...]` | Return every server without credentials or header/env values. |
| [store.py](store.py#L92) | `MCPStore.internal` | `None` | `tuple[MCPServerWithSecrets, ...]` | Return every server merged with its decrypted secrets. |
| [store.py](store.py#L96) | `MCPStore.create` | `payload: Mapping[str, JsonValue]` | `MCPPublicServer` | Create one server and persist its secrets separately. |
| [store.py](store.py#L111) | `MCPStore.replace` | `server_id: str, payload: Mapping[str, JsonValue]` | `MCPPublicServer` | Replace one server, retaining omitted credentials and header values. |
| [store.py](store.py#L168) | `MCPStore.remove` | `server_id: str` | `None` | Delete one server, its secrets, and every Session binding to it. |
| [store.py](store.py#L192) | `MCPStore.set_probe` | `server_id: str, probe: MCPProbe, capabilities: MCPCapabilities` | `MCPPublicServer` | Persist the latest connection probe and discovery snapshot. |
| [store.py](store.py#L212) | `MCPStore.get_internal` | `server_id: str` | `MCPServerWithSecrets` | Return one server with its decrypted secrets. |
| [store.py](store.py#L217) | `MCPStore.update_credentials` | `server_id: str, bearer_token: str \| None, oauth_client_secret: str \| None, oauth_token: str \| None, oauth_refresh_token: str \| None, oauth_expires_at: float \| None` | `MCPPublicServer` | Replace selected private credential fields without exposing them. |
| [store.py](store.py#L269) | `MCPStore.public` | `item: MCPServerWithSecrets` | `MCPPublicServer` | Project one stored server for API consumers without secret values. |
| [store.py](store.py#L305) | `MCPStore.read_bindings` | `session_id: str` | `tuple[MCPBinding, ...]` | Return one Session's authorized servers, or none yet. |
| [store.py](store.py#L326) | `MCPStore.write_bindings` | `session_id: str, bindings: Sequence[MCPBinding]` | `tuple[MCPBinding, ...]` | Validate and persist one Session's complete binding set. |
| [store.py](store.py#L363) | `MCPStore.resolve` | `session_id: str, project_root: Path, role: str, agent_id: str \| None, participation: str \| None` | `tuple[MCPResolvedServer, ...]` | Return the servers a Session may use for one Agent role. |
| [store.py](store.py#L388) | `MCPStore.read_pending` | `None` | `MCPOAuthPendingDocument` | Return in-flight OAuth transactions, or an empty document. |
| [store.py](store.py#L401) | `MCPStore.write_pending` | `document: MCPOAuthPendingDocument` | `None` | Persist the complete in-flight OAuth transaction map. |
| [store.py](store.py#L417) | `MCPStore._records` | `None` | `tuple[MCPServerRecord, ...]` | Decode the catalog, migrating legacy entries before validation. |
| [store.py](store.py#L472) | `MCPStore._write` | `records: Sequence[MCPServerRecord]` | `None` | Publish the complete catalog generation. |
| [store.py](store.py#L484) | `MCPStore._secret` | `server_id: str` | `MCPSecrets` | Decode one server's secrets, defaulting a never-written document. |
| [store.py](store.py#L498) | `MCPStore._write_secret` | `server_id: str, value: MCPSecrets` | `None` | Persist one server's private credential document. |
| [store.py](store.py#L515) | `MCPStore._with_secrets` | `record: MCPServerRecord` | `MCPServerWithSecrets` | Merge one catalog entry with its private document. |
| [store.py](store.py#L519) | `MCPStore._binding_path` | `session_id: str` | `Path` | Return the binding document path for an already validated Session. |
| [store.py](store.py#L523) | `MCPStore._secret_lock` | `server_id: str` | `threading.RLock` | Return the leaf write lock of one server's credential document. |
| [store.py](store.py#L528) | `MCPStore._ensure_unique_name` | `records: Sequence[MCPServerRecord], record: MCPServerRecord, exclude: str \| None` | `None` | Reject a record whose name another catalog entry already owns. |
| [store.py](store.py#L550) | `MCPStore._index` | `records: Sequence[MCPServerRecord], server_id: str` | `int` | Return the position of one server, raising ``KeyError`` if absent. |
| [store.py](store.py#L557) | `MCPStore._normalize` | `payload: Mapping[str, JsonValue], server_id: str` | `tuple[MCPServerRecord, MCPSecrets]` | Validate one submitted server definition into record plus secrets. |
| [store.py](store.py#L628) | `_require_object` | `value: JsonValue, where: str` | `JsonObject` | Return one decoded JSON object or fail with the document name. |
| [store.py](store.py#L635) | `_probe` | `value: JsonValue` | `MCPProbe` | Decode an optional stored probe payload. |
| [store.py](store.py#L652) | `_capabilities` | `value: JsonValue` | `MCPCapabilities` | Decode an optional discovery snapshot. |
| [store.py](store.py#L662) | `_migrate_record` | `raw: JsonObject` | `JsonObject` | Fill fields added after the first catalog generation wrote its entries. |
| [store.py](store.py#L682) | `_migrate_env` | `value: JsonValue` | `dict[str, str]` | Accept the legacy ``env`` list of host variable names. |
| [store.py](store.py#L695) | `new_oauth_transaction` | `server_id: str, verifier: str, redirect_uri: str` | `MCPOAuthTransaction` | Build one pending OAuth transaction stamped with the current time. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [bridge.py](bridge.py#L31) | `MCPToolError` | `None` | `RuntimeError` | Raised when MCP configuration, discovery, or invocation fails. |
| [bridge.py](bridge.py#L36) | `MCPBridgeWarning` | `server: str, transport: str, code: str, message: str` | `object` | One non-fatal server startup failure retained by a live bridge. |
| [bridge.py](bridge.py#L69) | `MCPServer` | `name: str, transport: str, command: str, args: tuple[str, ...], url: str, env: tuple[tuple[str, str], ...], cwd: str, headers: tuple[tuple[str, str], ...]` | `object` | One validated user-selected MCP server definition. |
| [bridge.py](bridge.py#L142) | `MCPToolBridge` | `servers: Sequence[MCPResolvedServer], approval_handler: Any \| None, sampling_handler: Any \| None, event_handler: Any \| None` | `object` | Keep one official SDK connection per server for the lifetime of a run. |
| [records.py](records.py#L24) | `MCPProbe` | `ok: bool, checked_at: float, error: str` | `object` | Outcome of the last connection probe for one server. |
| [records.py](records.py#L47) | `MCPCapabilities` | `tools: tuple[str, ...], resources: tuple[JsonObject, ...], resource_templates: tuple[JsonObject, ...], prompts: tuple[JsonObject, ...]` | `object` | Last discovered capability snapshot for one server. |
| [records.py](records.py#L84) | `MCPServerRecord` | `id: str, name: str, transport: str, command: str, args: tuple[str, ...], cwd: str, url: str, auth_type: str, oauth_authorize_url: str, oauth_token_url: str, oauth_client_id: str, oauth_scopes: str, oauth_expires_at: float, capabilities: MCPCapabilities, probe: MCPProbe, updated_at: float` | `object` | One catalog entry in ``settings/mcp-servers.json``. |
| [records.py](records.py#L106) | `MCPCatalog` | `servers: tuple[MCPServerRecord, ...], schema_version: int` | `object` | The complete ``settings/mcp-servers.json`` document. |
| [records.py](records.py#L114) | `MCPSecrets` | `bearer_token: str, oauth_client_secret: str, oauth_token: str, oauth_refresh_token: str, headers: dict[str, str], env: dict[str, str], schema_version: int` | `object` | The private ``secrets/mcp/<id>.json`` document. |
| [records.py](records.py#L130) | `MCPBinding` | `server_id: str, roles: tuple[str, ...], tools: tuple[str, ...], agent_ids: tuple[str, ...]` | `object` | One Session's authorization by Agent type or explicit Agent ID. |
| [records.py](records.py#L181) | `MCPBindingsDocument` | `bindings: tuple[MCPBinding, ...], schema_version: int` | `object` | The complete ``sessions/<id>/mcp-bindings.json`` document. |
| [records.py](records.py#L189) | `MCPOAuthTransaction` | `server_id: str, verifier: str, redirect_uri: str, created_at: float` | `object` | One in-flight OAuth authorization keyed by its state value. |
| [records.py](records.py#L199) | `MCPOAuthPendingDocument` | `pending: dict[str, MCPOAuthTransaction], schema_version: int` | `object` | The complete ``secrets/mcp-oauth-pending.json`` document. |
| [records.py](records.py#L207) | `MCPPublicServer` | `id: str, name: str, transport: str, command: str, args: tuple[str, ...], cwd: str, url: str, auth_type: str, oauth_authorize_url: str, oauth_token_url: str, oauth_client_id: str, oauth_scopes: str, oauth_expires_at: float, capabilities: MCPCapabilities, probe: MCPProbe, updated_at: float, headers: tuple[str, ...], env: tuple[str, ...], has_bearer_token: bool, oauth_connected: bool, credentials_configured: bool` | `object` | Secret-free projection returned to the settings surface. |
| [records.py](records.py#L234) | `MCPServerWithSecrets` | `record: MCPServerRecord, secrets: MCPSecrets` | `object` | One catalog entry merged with its private credential document. |
| [records.py](records.py#L242) | `MCPResolvedServer` | `record: MCPServerRecord, secrets: MCPSecrets, tool_allowlist: tuple[str, ...], project_root: str` | `object` | One server merged with its decrypted secrets for a live Agent. |
| [runtime.py](runtime.py#L24) | `MCPRuntimeState` | `None` | `StrEnum` | Provide `MCPRuntimeState` behavior. |
| [runtime.py](runtime.py#L32) | `MCPServerSnapshot` | `server_id: str, server_revision: float, name: str, transport: str, tool_allowlist: tuple[str, ...]` | `object` | Provide `MCPServerSnapshot` behavior. |
| [runtime.py](runtime.py#L40) | `MCPRegistrySnapshot` | `revision: int, servers: tuple[MCPServerSnapshot, ...]` | `object` | Provide `MCPRegistrySnapshot` behavior. |
| [runtime.py](runtime.py#L46) | `MCPRuntimeKey` | `server_id: str, server_revision: str` | `object` | Provide `MCPRuntimeKey` behavior. |
| [runtime.py](runtime.py#L51) | `MCPRuntime` | `key: MCPRuntimeKey, servers: Sequence[MCPResolvedServer]` | `object` | Own one revision-scoped bridge and its active call leases. |
| [runtime.py](runtime.py#L129) | `MCPRuntimeManager` | `None` | `object` | Revision-scoped runtime cache with lock-free slow cleanup. |
| [service.py](service.py#L52) | `MCPOperation` | `id: str, kind: str, state: str, result: object \| None, error: str \| None` | `object` | Provide `MCPOperation` behavior. |
| [service.py](service.py#L61) | `_BridgeStart` | `future: 'Future[tuple[MCPToolBridge \| None, str \| None]]', cancelled: bool, servers: tuple[MCPResolvedServer, ...]` | `object` | One in-flight bridge start that concurrent callers wait on. |
| [service.py](service.py#L79) | `_DetachedTransports` | `bridges: tuple[MCPToolBridge, ...], runtimes: tuple[MCPRuntime, ...]` | `object` | Transports and runtimes one detach removed from the caches. |
| [service.py](service.py#L137) | `MCPService` | `core: 'AngelusCore'` | `object` | Own Session MCP bridges and expose the tools authorized for each Agent. |
| [service.py](service.py#L798) | `MCPToolProvider` | `service: MCPService` | `object` | Materialize MCP tools for one Agent within an Agent role. |
| [store.py](store.py#L67) | `MCPStore` | `state_root: Path` | `object` | Own the MCP catalog, secrets, bindings and pending OAuth transactions. |

<!-- END GENERATED SYMBOL MAP -->
