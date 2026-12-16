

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
