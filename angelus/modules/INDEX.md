# angelus/modules/ — Backend Domain INDEX

Each subdirectory has one ownership domain. Do not route around these modules
by storing mutable runtime state in an API adapter.

| Domain | Index | Responsibility |
|---|---|---|
| Session aggregate | [`session_module/INDEX.md`](session_module/INDEX.md) | Session registry, coordinator role, Agent/Swarm ownership. |
| Execution | [`execution_module/INDEX.md`](execution_module/INDEX.md) | Attempt lifecycle, SQLite trace facts/content/streams, checkpoints and interruption evidence. |
| Application | [`application_module/INDEX.md`](application_module/INDEX.md) | Cross-domain Session, execution and settings use cases. |
| Settings | [`settings_module/INDEX.md`](settings_module/INDEX.md) | Atomic JSON and global/session future-run profiles. |
| Connector | [`connector_module/INDEX.md`](connector_module/INDEX.md) | Provider discovery and secret-separated connector persistence. |
| Workspace | [`workspace_module/INDEX.md`](workspace_module/INDEX.md) | Durable Session metadata catalog and legacy import marker. |
| Conversation | [`conversation_module/INDEX.md`](conversation_module/INDEX.md) | Legacy transcript read/delete bridge during migration. |
| Swarm adapter | [`swarm_module/INDEX.md`](swarm_module/INDEX.md) | Session-local execution boundary; no global swarm registry. |
| Plugins | [`plugin_module/INDEX.md`](plugin_module/INDEX.md) | Controlled global package discovery, typed settings, and ToolRegistry-backed loading. |
| Image attachments | [`attachment_module/INDEX.md`](attachment_module/INDEX.md) | Session-owned immutable image blobs, validated metadata, confined project import and provider-neutral byte resolution. |
| Session console | [`console_module/INDEX.md`](console_module/INDEX.md) | Persisted task-plan/topology blueprints and Session projections. |
| Run graph | [`run_graph_module/INDEX.md`](run_graph_module/INDEX.md) | Versioned read-only graph projection from attempt journals, checkpoints and live views. |
| Knowledge | [`knowledge_module/INDEX.md`](knowledge_module/INDEX.md) | Session-isolated durable knowledge documents and explicit Agent retrieval tools. |
| Files | [`file_module/INDEX.md`](file_module/INDEX.md) | Bounded listing, reading, searching and writing inside the bound Session workspace. |
| Unified tools | [`tool_module/INDEX.md`](tool_module/INDEX.md) | Canonical Tool identities, authorization policy and future runtime registry. |
| External Agent Hub | [`external_agent_hub_module/INDEX.md`](external_agent_hub_module/INDEX.md) | Credential-free external Agent definitions and protocol adapter boundary. |
| Platform integration | [`platform_module/INDEX.md`](platform_module/INDEX.md) | Operating-system desktop resource-manager dispatch; no browser or Tauri ownership. |
| Managed MCP | [`mcp_module/INDEX.md`](mcp_module/INDEX.md) | Secret-separated servers, Session bindings, SDK transports and dynamic tools. |
| Context versions | [`context_version_module/INDEX.md`](context_version_module/INDEX.md) | Caller-scoped immutable context revisions, edits and restores. |
| Cross-Session memory | [`session_memory_module/INDEX.md`](session_memory_module/INDEX.md) | Allowlist-checked snapshots, handoffs and read-only artifact copies. |

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [computer_use_module/backend.py](computer_use_module/backend.py#L22) | `ComputerBackend.screenshot` | `None` | `ScreenCapture` | Implement `ComputerBackend.screenshot`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L23) | `ComputerBackend.screen_size` | `None` | `tuple[int, int]` | Implement `ComputerBackend.screen_size`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L24) | `ComputerBackend.click` | `x: int, y: int, button: str` | `None` | Implement `ComputerBackend.click`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L25) | `ComputerBackend.double_click` | `x: int, y: int, button: str` | `None` | Implement `ComputerBackend.double_click`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L26) | `ComputerBackend.type_text` | `text: str` | `None` | Implement `ComputerBackend.type_text`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L27) | `ComputerBackend.press_key` | `key: str` | `None` | Implement `ComputerBackend.press_key`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L28) | `ComputerBackend.scroll` | `dx: int, dy: int` | `None` | Implement `ComputerBackend.scroll`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L31) | `backend_for_host` | `None` | `ComputerBackend` | Implement `backend_for_host`. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L40) | `_UnavailableBackend._raise` | `None` | `None` | Implement `_UnavailableBackend._raise`. |
| [computer_use_module/provider.py](computer_use_module/provider.py#L23) | `ComputerUseProvider.materialize` | `session: 'Session', policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Implement `ComputerUseProvider.materialize`. |
| [computer_use_module/provider.py](computer_use_module/provider.py#L79) | `ComputerUseProvider._validate_point` | `backend: ComputerBackend, x: int, y: int` | `None` | Implement `ComputerUseProvider._validate_point`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L30) | `WindowsComputerBackend.screenshot` | `None` | `ScreenCapture` | Implement `WindowsComputerBackend.screenshot`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L39) | `WindowsComputerBackend.screen_size` | `None` | `tuple[int, int]` | Implement `WindowsComputerBackend.screen_size`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L42) | `WindowsComputerBackend._move` | `x: int, y: int` | `None` | Implement `WindowsComputerBackend._move`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L46) | `WindowsComputerBackend.click` | `x: int, y: int, button: str` | `None` | Implement `WindowsComputerBackend.click`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L55) | `WindowsComputerBackend.double_click` | `x: int, y: int, button: str` | `None` | Implement `WindowsComputerBackend.double_click`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L59) | `WindowsComputerBackend.type_text` | `text: str` | `None` | Implement `WindowsComputerBackend.type_text`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L66) | `WindowsComputerBackend._unicode_key` | `char: str, key_up: bool` | `None` | Implement `WindowsComputerBackend._unicode_key`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L71) | `WindowsComputerBackend.press_key` | `key: str` | `None` | Implement `WindowsComputerBackend.press_key`. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L84) | `WindowsComputerBackend.scroll` | `dx: int, dy: int` | `None` | Implement `WindowsComputerBackend.scroll`. |
| [context_module/registry.py](context_module/registry.py#L52) | `ContextProviderFactory.build` | `request: ContextProviderRequest` | `Sequence[ContextProvider]` | Return this module's sources for the requested Agent. |
| [context_module/registry.py](context_module/registry.py#L88) | `ContextProviderRegistry.register` | `registration: ContextProviderRegistration` | `None` | Register one complete module contribution atomically. |
| [context_module/registry.py](context_module/registry.py#L112) | `ContextProviderRegistry.materialize` | `request: ContextProviderRequest` | `tuple[ContextProvider, ...]` | Build every source authorized for the requested Agent. |
| [context_module/registry.py](context_module/registry.py#L133) | `ContextProviderRegistry.registrations` | `None` | `tuple[ContextProviderRegistration, ...]` | Return every registration in stable registration order. |
| [note_module/context_provider.py](note_module/context_provider.py#L35) | `NoteContextProvider.source_id` | `None` | `str` | Implement `NoteContextProvider.source_id`. |
| [note_module/context_provider.py](note_module/context_provider.py#L38) | `NoteContextProvider.build_blocks` | `snapshot: ContextSnapshot` | `Sequence[ContextBlock]` | Implement `NoteContextProvider.build_blocks`. |
| [note_module/context_provider.py](note_module/context_provider.py#L102) | `NoteContextFactory.build` | `request: ContextProviderRequest` | `Sequence[ContextProvider]` | Return the note source bound to this Agent's Session and Project. |
| [note_module/context_provider.py](note_module/context_provider.py#L117) | `note_context_registration` | `state_root: Path` | `ContextProviderRegistration` | Return the note source registration for the process registry. |
| [note_module/policy.py](note_module/policy.py#L16) | `NoteIndexPolicy._read` | `path: Any` | `Any` | Implement `NoteIndexPolicy._read`. |
| [note_module/policy.py](note_module/policy.py#L22) | `NoteIndexPolicy.view` | `None` | `Any` | Implement `NoteIndexPolicy.view`. |
| [note_module/policy.py](note_module/policy.py#L29) | `NoteIndexPolicy.update` | `values: Any, global_default: Any` | `Any` | Implement `NoteIndexPolicy.update`. |
| [note_module/store.py](note_module/store.py#L65) | `Note.as_dict` | `None` | `dict[str, Any]` | Implement `Note.as_dict`. |
| [note_module/store.py](note_module/store.py#L83) | `NoteStore._path` | `scope: str` | `Path` | Implement `NoteStore._path`. |
| [note_module/store.py](note_module/store.py#L92) | `NoteStore._initialize` | `path: Path` | `None` | Implement `NoteStore._initialize`. |
| [note_module/store.py](note_module/store.py#L108) | `NoteStore._connection` | `path: Path` | `Any` | Implement `NoteStore._connection`. |
| [note_module/store.py](note_module/store.py#L119) | `NoteStore._write_connection` | `path: Path` | `Any` | Hold one read-modify-write span behind SQLite's write lock. |
| [note_module/store.py](note_module/store.py#L147) | `NoteStore._validate_text` | `value: object, field: str` | `str` | Implement `NoteStore._validate_text`. |
| [note_module/store.py](note_module/store.py#L156) | `NoteStore._tags` | `tags: object` | `tuple[str, ...]` | Implement `NoteStore._tags`. |
| [note_module/store.py](note_module/store.py#L164) | `NoteStore._row` | `row: tuple[Any, ...]` | `Note` | Implement `NoteStore._row`. |
| [note_module/store.py](note_module/store.py#L167) | `NoteStore.create` | `scope: str, title: object, content: object, tags: object` | `Note` | Implement `NoteStore.create`. |
| [note_module/store.py](note_module/store.py#L187) | `NoteStore.read` | `scope: str, note_id: str` | `Note` | Implement `NoteStore.read`. |
| [note_module/store.py](note_module/store.py#L196) | `NoteStore.update` | `scope: str, note_id: str, title: object \| None, content: object \| None, tags: object \| None, status: str \| None, revision: int \| None` | `Note` | Replace selected fields of one note inside its write lock. |
| [note_module/store.py](note_module/store.py#L243) | `NoteStore.delete` | `scope: str, note_id: str, revision: int \| None` | `Note` | Implement `NoteStore.delete`. |
| [note_module/store.py](note_module/store.py#L247) | `NoteStore._agent_name` | `agent_name: object` | `str` | Implement `NoteStore._agent_name`. |
| [note_module/store.py](note_module/store.py#L253) | `NoteStore.pinned` | `agent_name: str` | `list[tuple[str, str]]` | Return this Agent's durable ``(scope, note_id)`` pin references. |
| [note_module/store.py](note_module/store.py#L260) | `NoteStore.pin` | `agent_name: str, scope: str, note_id: str` | `list[tuple[str, str]]` | Pin one active note for one Agent, idempotently. |
| [note_module/store.py](note_module/store.py#L276) | `NoteStore.unpin` | `agent_name: str, scope: str, note_id: str` | `list[tuple[str, str]]` | Remove one Agent's pin, idempotently. |
| [note_module/store.py](note_module/store.py#L289) | `NoteStore.list` | `scope: str, include_inactive: bool, limit: int` | `list[Note]` | Implement `NoteStore.list`. |
| [note_module/store.py](note_module/store.py#L298) | `NoteStore.search` | `scope: str, query: str, limit: int` | `list[Note]` | Implement `NoteStore.search`. |
| [note_module/tool_provider.py](note_module/tool_provider.py#L21) | `NoteToolProvider._store` | `session: object, agent: str` | `NoteStore` | Implement `NoteToolProvider._store`. |
| [note_module/tool_provider.py](note_module/tool_provider.py#L26) | `NoteToolProvider.materialize` | `session: object, policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Implement `NoteToolProvider.materialize`. |
| [note_module/tool_provider.py](note_module/tool_provider.py#L61) | `note_tool_registration` | `core: 'AngelusCore'` | `ToolProviderRegistration` | Implement `note_tool_registration`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [computer_use_module/backend.py](computer_use_module/backend.py#L9) | `ComputerUseUnavailable` | `None` | `RuntimeError` | Raised when the host cannot provide desktop interaction. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L14) | `ScreenCapture` | `png_bytes: bytes, width: int, height: int, scale: float` | `object` | Provide `ScreenCapture` behavior. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L21) | `ComputerBackend` | `None` | `Protocol` | Provide `ComputerBackend` behavior. |
| [computer_use_module/backend.py](computer_use_module/backend.py#L39) | `_UnavailableBackend` | `None` | `object` | Provide `_UnavailableBackend` behavior. |
| [computer_use_module/provider.py](computer_use_module/provider.py#L18) | `ComputerUseProvider` | `core: 'AngelusCore', backend: ComputerBackend \| None` | `object` | Provide `ComputerUseProvider` behavior. |
| [computer_use_module/windows_backend.py](computer_use_module/windows_backend.py#L11) | `WindowsComputerBackend` | `None` | `object` | Provide `WindowsComputerBackend` behavior. |
| [context_module/registry.py](context_module/registry.py#L31) | `ContextProviderRequest` | `session: 'Session', workspace: Workspace, policy: ToolPolicy, role: str, agent_name: str` | `object` | Complete host state one module needs to build its sources. |
| [context_module/registry.py](context_module/registry.py#L49) | `ContextProviderFactory` | `None` | `Protocol` | Materialize one module's sources for one Agent. |
| [context_module/registry.py](context_module/registry.py#L65) | `ContextProviderRegistration` | `id: str, factory: ContextProviderFactory, roles: frozenset[str], gates: tuple[tuple[str, str], ...]` | `object` | One module contribution to every Agent's Composer. |
| [context_module/registry.py](context_module/registry.py#L81) | `ContextProviderRegistry` | `None` | `object` | Validate unique registrations and materialize sources per Agent. |
| [note_module/context_provider.py](note_module/context_provider.py#L20) | `NoteContextProvider` | `store: NoteStore, agent_name: str, max_index_notes: int, max_index_characters: int, max_pinned_notes: int, max_pinned_characters: int, policy: NoteIndexPolicy \| None` | `object` | Provide `NoteContextProvider` behavior. |
| [note_module/context_provider.py](note_module/context_provider.py#L91) | `NoteContextFactory` | `state_root: Path` | `object` | Materialize the active-note source for one Agent. |
| [note_module/policy.py](note_module/policy.py#L8) | `NoteIndexPolicy` | `state_root: Any, session_root: Any, agent_name: Any` | `object` | Provide `NoteIndexPolicy` behavior. |
| [note_module/store.py](note_module/store.py#L49) | `NoteError` | `None` | `ValueError` | Safe rejection of an invalid note operation. |
| [note_module/store.py](note_module/store.py#L54) | `Note` | `note_id: str, scope: str, title: str, content: str, tags: tuple[str, ...], status: str, created_at: float, updated_at: float, revision: int` | `object` | Provide `Note` behavior. |
| [note_module/store.py](note_module/store.py#L71) | `NoteStore` | `session_root: Path, global_root: Path \| None, agent_name: str \| None` | `object` | SQLite-backed notes with optimistic revision checks. |
| [note_module/tool_provider.py](note_module/tool_provider.py#L17) | `NoteToolProvider` | `core: 'AngelusCore'` | `object` | Provide `NoteToolProvider` behavior. |

<!-- END GENERATED SYMBOL MAP -->
