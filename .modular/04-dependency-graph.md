

## Remote model discovery — 2026-12-16

Model discovery follows existing edges: frontend -> api -> application_services -> llmfetcher; application_services -> capability_modules (connector store). LLMFetcher -> Python standard library HTTP transport. Forbidden: frontend -> provider network/SDK, API -> credential files, LLMFetcher -> Angelus. No reverse edges or cycles.


## 缓存统计 IR v2 设计 — 2026-12-16

沿用 handler -> IR、Agent -> accounting、Angelus -> LLMFetcher、frontend -> API；无反向依赖。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

app -> workspace -> graph-view；workspace -> inspector-api -> backend -> SwarmGraphService -> ConsoleState / materializer -> LLMFetcher。没有前端直接持久化或执行调度。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

## 摘要存储提案依赖检查
沿用 handler -> storage、Agent -> handler/fetcher、宿主 -> llmfetcher、UI -> API；
无新增运行模块或反向依赖。设计文件：context-storage-schema-design.md。尚未实施。


## Agent semantics: Dependencies (2026-12-17)
Canonical scoped contract: [agent-semantics-design](../docs/agent-semantics-design.md).
Baseline: [agent-semantics-baseline](../docs/agent-semantics-baseline.md).


## Notes scopes 2026-12-17
Agent/Session/Global replace Project at runtime; no data migration/deletion.
NoteStore owns scoped DB paths, NoteIndexPolicy owns live default/override settings.
Tools bind caller identity; API validates explicit UI targets; context reads policy
per request. UI -> API -> notes only; no provider SDK or persistence in UI.
Defaults agent/session true, global false; pins are independent and Agent-local.
Validation PASS: no cycles, each state has one owner, unknown Agent rejected.
Plan: store/policy -> tools/context/API -> frontend -> isolation and browser tests.
Scope: note_module, notes API, notes UI/app/settings, tests/docs/nearest indexes.

## Projects / Pinned依赖（PP-01，2026-12-17）
frontend -> api -> application_module -> workspace_module；application_module -> note_module仅通过
既有 core/策略解析传递路径；能力模块复用 core注入的 ProjectAccess，无反向 import或循环。
WorkspaceCatalog是目录文件唯一写者。详见 projects-pinned-schema-design.md §8。
