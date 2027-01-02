# context_version_module/ — Context Revisions INDEX

| File | Responsibility |
|---|---|
| `store.py` | Immutable snapshots, optimistic edits and forward-only restores over the active SQLite checkpoint. |
| `tool_provider.py` | Three tools scoped to the concrete calling Agent. |
| `__init__.py` | Public registration export. |

New-format context metadata is read from the canonical SQLite head. Activation
uses the linear handler's single transaction for messages/results/summary/head,
with immutable edited-summary identities and revision conflict protection. The
existing explicit current-format row path remains separate; format conversion is
not implicit. Storage failures retain the ContextVersionError boundary.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [messages.py](messages.py#L46) | `ContextImage.from_reference` | `value: ImageReference` | `'ContextImage'` | Decode one ``ImageReference`` TypedDict. |
| [messages.py](messages.py#L57) | `ContextImage.to_reference` | `None` | `ImageReference` | Encode the record back to the llmfetcher TypedDict. |
| [messages.py](messages.py#L79) | `ContextToolCall.from_call` | `value: LLMToolCall` | `'ContextToolCall'` | Decode one ``LLMToolCall``. |
| [messages.py](messages.py#L88) | `ContextToolCall.to_call` | `None` | `LLMToolCall` | Encode the record back to ``LLMToolCall``. |
| [messages.py](messages.py#L107) | `ContextToolInfo.from_tool_info` | `value: ToolInfo` | `'ContextToolInfo'` | Decode one ``ToolInfo``. |
| [messages.py](messages.py#L115) | `ContextToolInfo.to_tool_info` | `None` | `ToolInfo` | Encode the record back to ``ToolInfo``. |
| [messages.py](messages.py#L141) | `ContextMessage.from_context` | `value: LLMContext` | `'ContextMessage'` | Decode one ``LLMContext`` into the revision record. |
| [messages.py](messages.py#L161) | `ContextMessage.to_context` | `None` | `LLMContext` | Encode the record back to ``LLMContext``. |
| [messages.py](messages.py#L178) | `ContextMessage.from_item` | `value: ContextItem, results: Mapping[str, ToolResultRecord]` | `'ContextEntry'` | Decode one v2 context item into the revision projection. |
| [messages.py](messages.py#L236) | `ContextMessage.to_item_with_results` | `None` | `tuple[ContextItem, list[ToolResultRecord]]` | Rebuild one v2 item plus the result rows its calls reference. |
| [messages.py](messages.py#L301) | `ContextCompactedMessage.from_context` | `value: LLMContextCompacted` | `'ContextCompactedMessage'` | Decode one ``LLMContextCompacted``. |
| [messages.py](messages.py#L310) | `ContextCompactedMessage.to_context` | `None` | `LLMContextCompacted` | Encode the record back to ``LLMContextCompacted``. |
| [messages.py](messages.py#L320) | `ContextCompactedMessage.from_summary` | `value: ContextSummaryItem` | `'ContextCompactedMessage'` | Decode one v2 summary item into the revision projection. |
| [messages.py](messages.py#L328) | `ContextCompactedMessage.to_summary` | `None` | `ContextSummaryItem` | Encode the revision summary back to a v2 context item. |
| [store.py](store.py#L51) | `_ArchiveToolResultStore.resolve_tool_result` | `result_id: Any` | `ToolResultRecord` | Implement `_ArchiveToolResultStore.resolve_tool_result`. |
| [store.py](store.py#L117) | `_normalize_revision` | `value: JsonValue` | `JsonValue` | Migrate legacy revision fields before the strict decoder runs. |
| [store.py](store.py#L152) | `_normalize_images` | `value: JsonValue` | `None` | Fill the optional image detail default omitted by older revisions. |
| [store.py](store.py#L175) | `ContextVersionStore.inspect` | `None` | `dict[str, object]` | Return the active records, revision identity and stored history. |
| [store.py](store.py#L203) | `ContextVersionStore._revision_history` | `None` | `list[dict[str, object]]` | Decode every stored revision document as read-only history. |
| [store.py](store.py#L230) | `ContextVersionStore.search_archive` | `query: str, limit: int` | `ArchiveSearchResult` | Search this Agent's compacted-out raw records without mutation. |
| [store.py](store.py#L268) | `ContextVersionStore.read_archive` | `timeline: int` | `ArchiveRecordResult` | Return one compacted-out raw record by its timeline identity. |
| [store.py](store.py#L293) | `ContextVersionStore.apply` | `expected_revision_id: str \| None, operations: list[ContextEditOperation], reason: str` | `dict[str, object]` | Implement `ContextVersionStore.apply`. |
| [store.py](store.py#L338) | `ContextVersionStore.restore` | `expected_revision_id: str \| None, revision_id: str, reason: str` | `dict[str, object]` | Implement `ContextVersionStore.restore`. |
| [store.py](store.py#L362) | `ContextVersionStore._decode_revision` | `revision_id: str` | `ContextRevisionDocument` | Decode one immutable stored revision document. |
| [store.py](store.py#L383) | `ContextVersionStore._persist` | `None` | `None` | Implement `ContextVersionStore._persist`. |
| [store.py](store.py#L387) | `ContextVersionStore._linear` | `None` | `Any` | Implement `ContextVersionStore._linear`. |
| [store.py](store.py#L390) | `ContextVersionStore._archive_projection` | `None` | `tuple[list[ContextItem], dict[str, ToolResultRecord]]` | Read the archive and its tool results from the durable checkpoint. |
| [store.py](store.py#L452) | `ContextVersionStore._pointer` | `None` | `dict[str, object]` | Implement `ContextVersionStore._pointer`. |
| [store.py](store.py#L459) | `ContextVersionStore._metadata` | `None` | `dict[str, object]` | Implement `ContextVersionStore._metadata`. |
| [store.py](store.py#L465) | `ContextVersionStore._current_revision_id` | `None` | `str \| None` | Implement `ContextVersionStore._current_revision_id`. |
| [store.py](store.py#L469) | `ContextVersionStore._messages` | `None` | `list[ContextEntry]` | Implement `ContextVersionStore._messages`. |
| [store.py](store.py#L480) | `ContextVersionStore._record` | `item: ContextMessage, ordinal: int` | `JsonObject` | Implement `ContextVersionStore._record`. |
| [store.py](store.py#L494) | `ContextVersionStore._snapshot` | `messages: list[ContextEntry], parent: str \| None, actor: str, reason: str, operations: Sequence[ContextEditOperation], restored_from: str \| None` | `str` | Build and durably publish one immutable revision document. |
| [store.py](store.py#L528) | `ContextVersionStore._activate_if_current` | `messages: list[ContextEntry], revision_id: str, expected_revision_id: str \| None` | `bool` | Activate one published revision only if its decision is still current. |
| [store.py](store.py#L545) | `ContextVersionStore._discard_revision` | `revision_id: str` | `None` | Withdraw one revision document published by a superseded decision. |
| [store.py](store.py#L559) | `ContextVersionStore._withdraw_revision_documents` | `published: Sequence[str], revision_id: str` | `None` | Withdraw documents a rejected activation never made current. |
| [store.py](store.py#L582) | `ContextVersionStore._activate` | `messages: list[ContextEntry], revision_id: str` | `None` | Implement `ContextVersionStore._activate`. |
| [store.py](store.py#L652) | `_context_lock` | `path: Path` | `PooledLock` | Return the handle for the process-local lock shared by one Agent context. |
| [tool_provider.py](tool_provider.py#L20) | `ContextVersionToolProvider.materialize` | `session: Any, policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Implement `ContextVersionToolProvider.materialize`. |
| [tool_provider.py](tool_provider.py#L51) | `context_version_tool_registration` | `core: 'AngelusCore'` | `ToolProviderRegistration` | Implement `context_version_tool_registration`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [messages.py](messages.py#L38) | `ContextImage` | `attachment_id: str, media_type: str, detail: Literal['auto', 'low', 'high']` | `object` | One durable image reference attached to a message or tool result. |
| [messages.py](messages.py#L70) | `ContextToolCall` | `name: str, arguments: JsonObject, call_id: str \| None, source: str \| None` | `object` | One tool invocation emitted by the model. |
| [messages.py](messages.py#L99) | `ContextToolInfo` | `call: ContextToolCall, result: str \| None, images: tuple[ContextImage, ...]` | `object` | A tool call paired with its execution result and image outputs. |
| [messages.py](messages.py#L125) | `ContextMessage` | `role: str, timeline: int, content: str, content_reasoning: str, tool_calls: tuple[ContextToolInfo, ...], tags: tuple[str, ...], usage: dict[str, int], model_duration_ms: int \| None, round_duration_ms: int \| None, created_at: float \| None, images: tuple[ContextImage, ...]` | `object` | One active transcript message, mirroring ``LLMContext``. |
| [messages.py](messages.py#L292) | `ContextCompactedMessage` | `abstract_msg: str, source_timeline: tuple[int, ...], source_uuid: tuple[str, ...], tags: tuple[str, ...]` | `object` | One compacted summary, mirroring ``LLMContextCompacted``. |
| [store.py](store.py#L41) | `ContextVersionError` | `None` | `ValueError` | Safe context revision or edit rejection. |
| [store.py](store.py#L45) | `_ArchiveToolResultStore` | `tool_results: dict[str, ToolResultRecord]` | `object` | Resolve tool references from a read-only archive projection. |
| [store.py](store.py#L61) | `ContextEditOperation` | `kind: str, target_record_id: str, content: str, role: str` | `object` | Provide `ContextEditOperation` behavior. |
| [store.py](store.py#L69) | `ContextRevision` | `revision_id: str, parent_revision_id: str \| None, agent: str, created_at: float, actor: str, reason: str, operations: tuple[ContextEditOperation, ...], restored_from: str \| None, snapshot_sha256: str` | `object` | Immutable metadata describing one context snapshot. |
| [store.py](store.py#L84) | `ContextRevisionDocument` | `revision: ContextRevision, messages: tuple[ContextEntry, ...]` | `object` | The complete ``context-revisions/<revision_id>.json`` document. |
| [store.py](store.py#L99) | `ArchiveSearchResult` | `agent: str, query: str, archive_records: int, scanned_records: int, evidence: tuple[ArchiveEvidence, ...]` | `object` | Ranked lexical evidence from one Agent's compacted-out archive. |
| [store.py](store.py#L110) | `ArchiveRecordResult` | `agent: str, record: LLMContext` | `object` | One full archived context record resolved by timeline identity. |
| [store.py](store.py#L161) | `ContextVersionStore` | `agent: Any, agent_name: str` | `object` | Version and rewrite only one live Agent's active linear context. |
| [tool_provider.py](tool_provider.py#L17) | `ContextVersionToolProvider` | `core: 'AngelusCore'` | `object` | Provide `ContextVersionToolProvider` behavior. |

<!-- END GENERATED SYMBOL MAP -->
