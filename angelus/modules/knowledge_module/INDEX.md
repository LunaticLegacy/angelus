# knowledge_module/ — Session Knowledge Base INDEX

This module owns explicitly supplied, session-local knowledge documents under
`sessions/<id>/knowledge/`. It never reads a project tree, mutates Agent
context, task plans, checkpoints, or execution graphs. Document text reaches a
model only as the bounded result of an authorized Tool call.

| File | Responsibility |
|---|---|
| `knowledge_store.py` | Atomic JSON persistence, input validation and bounded hybrid (BM25 + vector) retrieval. |
| `retrieval.py` | Shared BM25 + vector retrieval engine: tokenizer, `RetrievalIndex`, host `RetrievalService`, plugin `RetrievalScope`. |
| `tool_provider.py` | ToolRegistry registration and Coordinator/Worker Tool materialization. |

## Runtime Boundary

`AngelusCore` registers `knowledge_tool_registration` once. The provider
caches one `KnowledgeStore` per Session state root and exposes nothing unless
both the `knowledge` category and the individual Tool grant are enabled.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [context_provider.py](context_provider.py#L43) | `KnowledgeContextProvider.source_id` | `None` | `str` | Return the stable Composer source identity. |
| [context_provider.py](context_provider.py#L47) | `KnowledgeContextProvider.build_blocks` | `snapshot: ContextSnapshot` | `Sequence[ContextBlock]` | Render one bounded block from the bound corpus and the pin list. |
| [context_provider.py](context_provider.py#L124) | `KnowledgeContextFactory.build` | `request: ContextProviderRequest` | `Sequence[ContextProvider]` | Return the Agent's knowledge source. |
| [context_provider.py](context_provider.py#L142) | `knowledge_context_registration` | `injection: KnowledgeInjectionService` | `ContextProviderRegistration` | Return the knowledge source registration for the process registry. |
| [corpus.py](corpus.py#L24) | `KnowledgeCorpus.directions` | `None` | `dict[str, int]` | Return the visible document counts keyed by direction name. |
| [corpus.py](corpus.py#L28) | `KnowledgeCorpus.read` | `path: str` | `KnowledgeDocument` | Resolve one document. |
| [injection.py](injection.py#L43) | `KnowledgeInjectionService.available` | `None` | `bool` | Whether a corpus is bound, so pins can be validated and rendered. |
| [injection.py](injection.py#L48) | `KnowledgeInjectionService.corpus` | `None` | `KnowledgeCorpus` | Return the bound corpus. |
| [injection.py](injection.py#L61) | `KnowledgeInjectionService._document` | `session_id: str` | `Path` | Return the session's knowledge directory without creating it. |
| [injection.py](injection.py#L66) | `KnowledgeInjectionService._agent` | `value: object` | `str` | Validate one Agent scope name. |
| [injection.py](injection.py#L73) | `KnowledgeInjectionService._targets` | `value: object` | `tuple[str, ...]` | Validate and normalize one complete pin list. |
| [injection.py](injection.py#L97) | `KnowledgeInjectionService.read` | `session_id: str, agent: str` | `tuple[str, ...]` | Return the pinned knowledge paths for one Agent. |
| [injection.py](injection.py#L110) | `KnowledgeInjectionService.set_pins` | `session_id: str, agent: str, pins: Sequence[object]` | `tuple[str, ...]` | Replace one Agent's pin list atomically. |
| [injection.py](injection.py#L144) | `KnowledgeInjectionService.add` | `session_id: str, agent: str, path: str` | `tuple[str, ...]` | Append one path to the Agent's pin list through ``set_pins``. |
| [injection.py](injection.py#L152) | `KnowledgeInjectionService.remove` | `session_id: str, agent: str, path: str` | `tuple[str, ...]` | Remove one path from the Agent's pin list through ``set_pins``. |
| [knowledge_store.py](knowledge_store.py#L66) | `KnowledgeStore._document` | `None` | `dict[str, KnowledgeDocument]` | Decode the knowledge document or reject an unsupported shape. |
| [knowledge_store.py](knowledge_store.py#L75) | `KnowledgeStore._save` | `documents: dict[str, KnowledgeDocument]` | `None` | Atomically publish the complete knowledge document. |
| [knowledge_store.py](knowledge_store.py#L80) | `KnowledgeStore._validate_id` | `value: object` | `str` | Implement `KnowledgeStore._validate_id`. |
| [knowledge_store.py](knowledge_store.py#L87) | `KnowledgeStore._excerpt` | `content: str, query: str, limit: int` | `str` | Implement `KnowledgeStore._excerpt`. |
| [knowledge_store.py](knowledge_store.py#L95) | `KnowledgeStore.upsert` | `identifier: object, content: object, title: object, tags: object` | `dict[str, object]` | Create or replace one explicitly supplied source document. |
| [knowledge_store.py](knowledge_store.py#L119) | `KnowledgeStore._integer` | `value: object, field: str` | `int` | Coerce a tool-supplied scalar to int, preserving the old contract. |
| [knowledge_store.py](knowledge_store.py#L128) | `KnowledgeStore._retrieval_index` | `documents: dict[str, KnowledgeDocument]` | `RetrievalIndex` | Return the hybrid index for one durable document generation. |
| [knowledge_store.py](knowledge_store.py#L149) | `KnowledgeStore.search` | `query: object, limit: object` | `list[dict[str, object]]` | Return bounded ranked excerpts, never the entire corpus. |
| [knowledge_store.py](knowledge_store.py#L181) | `KnowledgeStore.read` | `identifier: object, max_chars: object` | `dict[str, object]` | Read one known document with an explicit output bound. |
| [knowledge_store.py](knowledge_store.py#L198) | `KnowledgeStore.delete` | `identifier: object` | `bool` | Delete one explicitly named document; missing IDs are harmless. |
| [retrieval.py](retrieval.py#L40) | `tokenize` | `value: str` | `list[str]` | Produce robust tokens for mixed Latin/CJK text without dependencies. |
| [retrieval.py](retrieval.py#L59) | `Embedder.embed` | `texts: Sequence[str]` | `list[list[float]]` | Return one vector per input text. |
| [retrieval.py](retrieval.py#L88) | `HashingEmbedder.dimensions` | `None` | `int` | Return the fixed vector width of every produced embedding. |
| [retrieval.py](retrieval.py#L92) | `HashingEmbedder.embed` | `texts: Sequence[str]` | `list[list[float]]` | Return one L2-normalized hashing vector per input text. |
| [retrieval.py](retrieval.py#L168) | `RetrievalIndex.upsert` | `documents: Iterable[tuple[str, str]]` | `int` | Insert or replace documents and return the stored document count. |
| [retrieval.py](retrieval.py#L194) | `RetrievalIndex.replace_all` | `documents: Iterable[tuple[str, str]]` | `int` | Replace every document in one generation and return the stored count. |
| [retrieval.py](retrieval.py#L243) | `RetrievalIndex.delete` | `identifiers: Iterable[str]` | `int` | Remove documents by identifier and return how many existed. |
| [retrieval.py](retrieval.py#L261) | `RetrievalIndex.clear` | `None` | `None` | Drop every document, term statistic, and vector from the index. |
| [retrieval.py](retrieval.py#L271) | `RetrievalIndex.stats` | `None` | `dict[str, object]` | Return a small projection of the current index contents. |
| [retrieval.py](retrieval.py#L286) | `RetrievalIndex.search` | `query: str, limit: int` | `list[RetrievalHit]` | Return ranked hits for one query, highest hybrid score first. |
| [retrieval.py](retrieval.py#L337) | `RetrievalIndex._forget` | `identifier: str` | `None` | Remove one identifier's term statistics without touching its peers. |
| [retrieval.py](retrieval.py#L351) | `RetrievalIndex._bm25` | `query_terms: Counter[str], frequencies: Counter[str], length: int, average_length: float, documents: int` | `float` | Score one document against the query with Okapi BM25. |
| [retrieval.py](retrieval.py#L388) | `RetrievalService.index` | `name: str` | `RetrievalIndex` | Return one named index, creating it on first use. |
| [retrieval.py](retrieval.py#L407) | `RetrievalService.names` | `None` | `tuple[str, ...]` | Return every index name in stable order. |
| [retrieval.py](retrieval.py#L412) | `RetrievalService.drop` | `name: str` | `bool` | Forget one named index and return whether it existed. |
| [retrieval.py](retrieval.py#L424) | `RetrievalService.scoped` | `prefix: str` | `'RetrievalScope'` | Return a prefix-bound view that isolates one owner's indexes. |
| [retrieval.py](retrieval.py#L449) | `RetrievalScope.index` | `name: str` | `RetrievalIndex` | Return one index inside this scope, creating it on first use. |
| [retrieval.py](retrieval.py#L460) | `RetrievalScope.drop` | `name: str` | `bool` | Forget one index inside this scope and return whether it existed. |
| [retrieval.py](retrieval.py#L471) | `RetrievalScope.drop_all` | `None` | `int` | Forget every index inside this scope and return how many existed. |
| [retrieval.py](retrieval.py#L483) | `RetrievalScope.names` | `None` | `tuple[str, ...]` | Return the scoped index names without their shared prefix. |
| [retrieval.py](retrieval.py#L488) | `_identifier` | `value: object` | `str` | Validate one document identifier supplied by a caller. |
| [retrieval.py](retrieval.py#L496) | `_name` | `value: object` | `str` | Validate one index name. |
| [retrieval.py](retrieval.py#L504) | `_prefix` | `value: object` | `str` | Validate one scope prefix that must end in a dot. |
| [retrieval.py](retrieval.py#L512) | `_normalize` | `vector: Sequence[float]` | `list[float]` | Return one L2-normalized copy of a numeric vector. |
| [retrieval.py](retrieval.py#L521) | `_dot` | `left: Sequence[float], right: Sequence[float]` | `float` | Return the inner product of two equally long vectors. |
| [tool_provider.py](tool_provider.py#L21) | `_schema` | `*parameters: ToolParameter` | `ToolSchema` | Implement `_schema`. |
| [tool_provider.py](tool_provider.py#L33) | `KnowledgeToolProvider._store` | `session: 'Session'` | `KnowledgeStore` | Implement `KnowledgeToolProvider._store`. |
| [tool_provider.py](tool_provider.py#L51) | `KnowledgeToolProvider._result` | `value: object` | `str` | Implement `KnowledgeToolProvider._result`. |
| [tool_provider.py](tool_provider.py#L54) | `KnowledgeToolProvider.materialize` | `session: 'Session', policy: ToolPolicy, role: str, agent_name: str \| None` | `list[Tool]` | Implement `KnowledgeToolProvider.materialize`. |
| [tool_provider.py](tool_provider.py#L117) | `knowledge_tool_registration` | `core: 'AngelusCore'` | `ToolProviderRegistration` | Return the knowledge provider registration: session documents and pins. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [context_provider.py](context_provider.py#L26) | `KnowledgeContextProvider` | `session_id: str, agent_name: str, injection: KnowledgeInjectionService` | `object` | Project the corpus directions and the Agent's pinned documents. |
| [context_provider.py](context_provider.py#L118) | `KnowledgeContextFactory` | `injection: KnowledgeInjectionService` | `object` | Materialize the knowledge source for one Agent. |
| [corpus.py](corpus.py#L13) | `KnowledgeDocument` | `path: str, title: str, content: str` | `Protocol` | One document a corpus can resolve by its stable relative path. |
| [corpus.py](corpus.py#L21) | `KnowledgeCorpus` | `None` | `Protocol` | Read-only document source a host binds to the pin service. |
| [injection.py](injection.py#L26) | `KnowledgeInjectionError` | `None` | `ValueError` | Rejected pin set or invalid Agent scope. |
| [injection.py](injection.py#L30) | `KnowledgeInjectionService` | `state_root: Path, corpus: KnowledgeCorpus \| None` | `object` | Own the durable pin set of every (Session, Agent) pair. |
| [knowledge_store.py](knowledge_store.py#L27) | `KnowledgeDocument` | `title: str, content: str, tags: tuple[str, ...], updated_at: float` | `object` | One explicitly supplied source document. |
| [knowledge_store.py](knowledge_store.py#L37) | `KnowledgeBase` | `documents: dict[str, KnowledgeDocument], schema_version: int` | `object` | The complete ``knowledge/documents.json`` document. |
| [knowledge_store.py](knowledge_store.py#L44) | `KnowledgeStore` | `root: Path, embedder: Embedder \| None` | `object` | Own one session's explicit knowledge documents and hybrid retrieval. |
| [retrieval.py](retrieval.py#L56) | `Embedder` | `None` | `Protocol` | Turns text into vectors for the cosine half of a hybrid index. |
| [retrieval.py](retrieval.py#L70) | `HashingEmbedder` | `dimensions: int` | `object` | Deterministic hashing embedder that needs no model download. |
| [retrieval.py](retrieval.py#L119) | `RetrievalHit` | `id: str, score: float, lexical: float, vector: float` | `object` | One ranked hybrid retrieval hit. |
| [retrieval.py](retrieval.py#L135) | `RetrievalIndex` | `embedder: Embedder \| None, lexical_weight: float, vector_weight: float, k1: float, b: float` | `object` | Named hybrid index: BM25 lexical scoring plus optional cosine similarity. |
| [retrieval.py](retrieval.py#L373) | `RetrievalService` | `embedder: Embedder \| None` | `object` | Host-owned registry of named retrieval indexes. |
| [retrieval.py](retrieval.py#L437) | `RetrievalScope` | `service: RetrievalService, prefix: str` | `object` | Prefix-bound view of a :class:`RetrievalService`. |
| [tool_provider.py](tool_provider.py#L25) | `KnowledgeToolProvider` | `core: 'AngelusCore'` | `object` | Materialize only authorized knowledge Tools for their owning Session. |

<!-- END GENERATED SYMBOL MAP -->
