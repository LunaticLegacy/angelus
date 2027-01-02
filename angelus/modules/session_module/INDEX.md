# session_module/ — Session Aggregate INDEX

| File | Responsibility |
|---|---|
| `session_handler.py` | `Session` aggregate and thread-safe `SessionHandler` registry. |
| `agent_handler.py` | Sole factory that turns LLMFetcher configuration and tools into a concrete `Agent`. |
| `__init__.py` | Public Session/factory exports. |

`Session.coordinator_name` is always `"coordinator"`. A concrete coordinator
is materialized only after a saved connector supplies usable credentials;
`Session.set_coordinator` keeps it at `agents[0]` without discarding workers.
`Session.console` is the durable console blueprint owner; it is configured
alongside the Session execution root and never stores connector secrets.
`create_agent` forwards the independently profiled compaction output budget
into the graph-backed context handler; it does not reuse reply `max_tokens`.

## Function Map

| Source | Function / method | Semantics |
|---|---|---|
| `session_handler.py` | `Session.configure_execution` | Attach one durable SessionExecutor exactly once. |
| `session_handler.py` | `Session.set_coordinator` | Replace coordinator while retaining non-coordinator Agents. |
| `session_handler.py` | `SessionHandler.create` | Precheck, construct and atomically publish one Session aggregate. |
| `session_handler.py` | `validate_session_id` | Reject identifiers unsafe for durable Session-directory components. |
| `session_handler.py` | `SessionHandler.live_attempts` | Snapshot live Session-owned attempts for shutdown. |
| `agent_handler.py` | `create_agent` | Construct configured llmfetcher Agent, create the persistent context parent, and register supplied tools. |

## Class Map

| Source | Class | Semantics |
|---|---|---|
| `session_handler.py` | `Session` | Owns agents, llmfetcher swarm, coordinator role and execution boundary. |
| `session_handler.py` | `SessionHandler` | Process-local, lock-protected map of complete Session aggregates. |

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [agent_handler.py](agent_handler.py#L15) | `create_agent` | `configs: List[LLMBackendConfig], tools: List[Tool], system_prompt: str, max_concurrency: int, max_context_threshold: int, compaction_output_max_tokens: int, context_keep_recent: int, context_path: Optional[str \| Path], context_handler: Optional[ContextHandler], context_providers: tuple[ContextProvider, ...], context_handler_name: str, context_handler_settings: dict[str, Any] \| None, context_block_order: dict[str, int] \| None, default_max_rounds: int, default_max_tokens: int, default_temperature: float, enable_stop_turn: bool, default_stream: bool, output_reasoning: bool, thinking_mode: str, reasoning_effort: str, tool_result_context_limit: int, tool_result_transformer: Callable[[str, str, str], str] \| None, image_resolver: ImageResolver \| None` | `Agent` | Build one configured Agent without assigning it to a session or run. |
| [artifact_store.py](artifact_store.py#L43) | `SessionArtifactStore.transform_tool_result` | `tool_name: str, call_id: str, raw_result: str` | `str` | Inline small results, or replace a large result with a stable ref. |
| [artifact_store.py](artifact_store.py#L80) | `SessionArtifactStore._resolve` | `ref: object` | `tuple[Path, str] \| tuple[None, str]` | Implement `SessionArtifactStore._resolve`. |
| [artifact_store.py](artifact_store.py#L97) | `SessionArtifactStore._read_bytes` | `path: Path, digest: str` | `bytes` | Return original artifact bytes from gzip or legacy plain storage. |
| [artifact_store.py](artifact_store.py#L118) | `SessionArtifactStore.info` | `**kwargs: object` | `str` | Return immutable metadata for a stored artifact. |
| [artifact_store.py](artifact_store.py#L131) | `SessionArtifactStore.read` | `**kwargs: object` | `str` | Read one explicit inclusive line range without implicit clipping. |
| [artifact_store.py](artifact_store.py#L152) | `SessionArtifactStore.search` | `**kwargs: object` | `str` | Search lines and return explicitly bounded surrounding context. |
| [artifact_store.py](artifact_store.py#L189) | `SessionArtifactStore.tools` | `None` | `list[Tool]` | Create the model-visible artifact inspection tools for this Session. |
| [session_handler.py](session_handler.py#L26) | `validate_session_id` | `session_id: str` | `str` | Validate and return one filesystem-safe durable Session identity. |
| [session_handler.py](session_handler.py#L92) | `Session.add_agent` | `agent: Agent` | `None` | Append one fully configured Agent to this session. |
| [session_handler.py](session_handler.py#L100) | `Session.configure_execution` | `session_id: str, root: Path` | `None` | Attach this Session's single durable execution boundary exactly once. |
| [session_handler.py](session_handler.py#L117) | `Session.set_coordinator` | `agent: Agent, fingerprint: tuple[object, ...]` | `None` | Install the required coordinator and retain it as ``agents[0]``. |
| [session_handler.py](session_handler.py#L135) | `Session.coordinator_matches` | `fingerprint: tuple[object, ...]` | `bool` | Return whether this Session already has coordinator for ``fingerprint``. |
| [session_handler.py](session_handler.py#L155) | `SessionHandler.create` | `session_id: str, agents: Iterable[Agent], execution_root: Path \| None` | `Session` | Create one session with an optional initial Agent collection. |
| [session_handler.py](session_handler.py#L193) | `SessionHandler.add_agent` | `session_id: str, agent: Agent` | `None` | Attach one Agent definition to an existing session. |
| [session_handler.py](session_handler.py#L206) | `SessionHandler.agents` | `session_id: str` | `tuple[Agent, ...]` | Return an immutable snapshot of a session's Agent definitions. |
| [session_handler.py](session_handler.py#L218) | `SessionHandler.get` | `session_id: str` | `Session` | Return the Session aggregate owned by ``session_id``. |
| [session_handler.py](session_handler.py#L230) | `SessionHandler.remove` | `session_id: str` | `Session` | Delete one session aggregate from this registry. |
| [session_handler.py](session_handler.py#L245) | `SessionHandler.exists` | `session_id: str` | `bool` | Return whether a session is registered without mutating state. |
| [session_handler.py](session_handler.py#L254) | `SessionHandler.live_attempts` | `None` | `tuple[ExecutionAttempt[Any], ...]` | Return live attempts owned by Sessions for coordinated shutdown. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [artifact_store.py](artifact_store.py#L30) | `SessionArtifactStore` | `session_id: str, root: Path, execution: 'SessionExecutor[object]'` | `object` | Persist complete large tool results below one Session's state root. |
| [session_handler.py](session_handler.py#L43) | `Session` | `None` | `object` | One logical session and all state that has Session ownership. |
| [session_handler.py](session_handler.py#L139) | `SessionHandler` | `None` | `object` | Register and retrieve ``Session`` aggregates. |

<!-- END GENERATED SYMBOL MAP -->
