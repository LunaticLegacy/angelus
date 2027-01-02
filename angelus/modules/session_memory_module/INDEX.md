# session_memory_module/ — Cross-Session Memory INDEX

| File | Responsibility |
|---|---|
| `store.py` | Immutable evidence snapshots, handoffs and read-only artifact copies confined to Session-owned roots. |
| `tool_provider.py` | Six tools enforcing the four run-profile Session allowlists plus the shared `ProjectAccess` boundary. |
| `__init__.py` | Public registration export. |

## Project boundary (PP-03)

Every Session-memory tool call requires both the run-profile allowlist entry and
`ProjectAccess.assert_same_project`: only Sessions with the same non-null `project_id`
(or the caller itself) are reachable. Cross-project grants are filtered from implicit
searches and rejected for explicit targets. Artifact copies resolve `relative_path`
only inside the source project directory or the Session state root, rejecting
traversal, absolute paths and symlink escapes, and require a hex SHA-256 digest.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [store.py](store.py#L46) | `SessionMemoryStore.snapshot` | `session_id: str` | `dict[str, Any]` | Collect current state and publish it as one immutable manifest. |
| [store.py](store.py#L74) | `SessionMemoryStore.manifest` | `session_id: str, generation: int \| None` | `dict[str, Any]` | Read one published manifest without blocking snapshot publication. |
| [store.py](store.py#L89) | `SessionMemoryStore.create_handoff` | `session_id: str, handoff: dict[str, Any]` | `dict[str, Any]` | Implement `SessionMemoryStore.create_handoff`. |
| [store.py](store.py#L113) | `SessionMemoryStore.read_handoff` | `session_id: str, handoff_id: str` | `dict[str, Any]` | Return one stored handoff without blocking handoff publication. |
| [store.py](store.py#L126) | `SessionMemoryStore.copy_artifact` | `source_session: str, artifact_id: str, target_session: str` | `dict[str, Any]` | Implement `SessionMemoryStore.copy_artifact`. |
| [store.py](store.py#L156) | `SessionMemoryStore._artifact_bytes` | `path: Path, storage_encoding: str` | `bytes` | Return original bytes according to the artifact's storage encoding. |
| [store.py](store.py#L173) | `SessionMemoryStore._internal_gzip_relative` | `relative: object` | `bool` | Return whether a path is an Angelus tool-result gzip artifact. |
| [store.py](store.py#L185) | `SessionMemoryStore._artifact_encoding` | `artifact: dict[str, Any]` | `str` | Implement `SessionMemoryStore._artifact_encoding`. |
| [store.py](store.py#L196) | `SessionMemoryStore._artifact_source` | `source_session: str, artifact: dict[str, Any]` | `Path` | Resolve one artifact path confined to its Session-owned roots. |
| [store.py](store.py#L236) | `SessionMemoryStore._session_root` | `session_id: str` | `Path` | Implement `SessionMemoryStore._session_root`. |
| [store.py](store.py#L239) | `SessionMemoryStore._context_evidence` | `root: Path` | `list[dict[str, Any]]` | Implement `SessionMemoryStore._context_evidence`. |
| [store.py](store.py#L270) | `SessionMemoryStore._artifacts` | `root: Path, session_id: str` | `list[dict[str, Any]]` | Implement `SessionMemoryStore._artifacts`. |
| [store.py](store.py#L302) | `SessionMemoryStore._missing` | `None` | `dict[str, Any]` | Implement `SessionMemoryStore._missing`. |
| [tool_provider.py](tool_provider.py#L26) | `SessionMemoryToolProvider.materialize` | `session: object, policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Implement `SessionMemoryToolProvider.materialize`. |
| [tool_provider.py](tool_provider.py#L85) | `session_memory_tool_registration` | `core: 'AngelusCore'` | `ToolProviderRegistration` | Implement `session_memory_tool_registration`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [store.py](store.py#L35) | `SessionMemoryError` | `None` | `ValueError` | Safe rejection of an invalid or unauthorized memory operation. |
| [store.py](store.py#L39) | `SessionMemoryStore` | `state_root: Path, project_root: Callable[[str], Path \| None]` | `object` | Build immutable evidence manifests from current Angelus state. |
| [tool_provider.py](tool_provider.py#L18) | `SessionMemoryToolProvider` | `core: 'AngelusCore'` | `object` | Provide `SessionMemoryToolProvider` behavior. |

<!-- END GENERATED SYMBOL MAP -->
