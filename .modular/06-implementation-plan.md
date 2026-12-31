# Implementation plan

1. `nested-plan-domain`: recursive schema-v2 Agent plans, one-shot set/read,
   leaf status updates, old-state and old-permission migration.
2. `agent-scoped-registry`: pass concrete Agent identity through first-party
   materialization while retaining the three-argument caller default.
3. `mcp-runtime`: metadata/secret/binding store, SDK bridge/service/provider,
   mounted routes, invalidation and shutdown.
4. `context-revisions`: immutable revision store and three caller-scoped tools
   for the current SQLite-backed context.
5. `cross-session-memory`: snapshot provider and six allowlist-checked tools.
6. `defaults-ui-migration`: enable restored categories and consume nested plan.
7. `verification-indexes`: focused tests, frontend check and nearest indexes.

8. `request-timeout-contract`: add and validate the future-run profile field;
   files: `profile_store.py`, settings tests; acceptance: old profiles inherit 60,
   invalid/non-finite/out-of-range values fail.
9. `request-timeout-materialization`: pass the resolved timeout to all
   profile-derived backends and include it in coordinator identity; files:
   `session_service.py`, `runtime_provider.py`, tests; depends on task 8.
10. `timeout-classification`: normalize typed/native/causal timeout failures in
    llmfetcher and verify `"timed out"` retries while ordinary errors do not;
    files: `llmfetcher/llm_fetcher.py`, focused tests.
11. `request-timeout-ui`: expose and persist seconds in the current Agent
    settings panel; files: `index.html`, `app.js`; depends on task 8.
12. `request-timeout-verification`: run focused backend/frontend checks and
    synchronize only indexes whose configuration or runtime claims changed.

13. `targeted-turn-domain`: add a validated, one-Agent execution path without
    changing whole-workflow scheduling; files: `llmfetcher/swarm_module/*`,
    `execution_service.py`; acceptance: a concrete target cannot reach any
    other Agent; tests: focused execution/control tests.
14. `lifecycle-sse-adapter`: expose ordered journal events as a followable SSE
    stream; files: `session_console.py`, console tests; acceptance: committed
    stream deltas reach SSE without a manual reload.
15. `targeted-turn-ui`: send the selected concrete Agent on idle submission;
    subscribe lifecycle SSE separately from graph SSE and dispatch it through
    the existing live renderer; files: `frontend/static/app.js`; acceptance:
    selected Agent receives a new turn alone and streaming text appears live.
16. `targeted-turn-verification`: run focused Python tests and frontend syntax
    checks; files allowed: tests and affected indexes only.


## Remote model discovery — 2026-12-16

Model discovery implementation order:
1. LLMFetcher leaf: model_discovery.py and llm_fetcher.py; inputs provider/draft; output normalized list and safe errors. Tests: endpoint resolution, headers, pagination, malformed response, timeout. No Angelus imports.
2. Application service and HTTP: settings_service.py and api/settings.py; resolve stored key, accept unsaved draft, return list. Tests: saved key, explicit replacement key, changed endpoint protection, no mutation, safe errors. No direct credential files.
3. UI: components/model-picker.js, runtime/connector-api.js, app.js, template, locale files and app-loader version; editable suggestions with loading/error/empty states, optional discovery URL and stale result protection. Keep model ID manually editable; never auto-select.
4. Verify targeted Python and frontend regression checks; maintain TASK.md and module indexes. Allowed scope includes tests/test_model_discovery.py and frontend check script. Existing unrelated changes are preserved.


## Connector workspace correction — 2026-12-16

Frontend connector-workspace owns editor identity, unsaved draft, filter, and save/discard/cancel lifecycle. Session connector identity remains in app state. Editing and saving never bind a session; only explicit Use updates its preference. Inference reads saved connector or the session’s explicitly applied temporary snapshot, never an unrelated editor draft. Model-picker owns visible, filterable suggestions; it does not save or activate models. SettingsService owns credential resolution and minimal model connection test, using LLMFetcher.
Contract: workspace.refresh(), choose(id), newDraft(), save(), remove(), canLeave(), discoveryDraft(), markDirty(); callbacks save/remove/reload/use/test, existing REST writes and new POST /api/connectors/test. Tests cover save vs activate, unsaved transitions, temporary snapshot and discovery UI. Allowed files: connector-workspace.js, model-picker.js, app.js, connector-api.js, template/CSS/locales, SettingsService/settings API, targeted tests/check scripts and indexes. No new dependency directions; validate before implementation.

Verification artifacts: tests/test_model_discovery.py, scripts/check-model-picker.mjs, scripts/check_connector_workspace_browser.py. Temporary connector entry remains an unsaved draft and must be saved before assignment; this follows the existing backend connector-ID execution contract.


## 缓存统计 IR v2 设计 — 2026-12-16

实施顺序：IR/统一累加 -> handlers/流式 -> LLMFetcher消费方 -> Angelus持久化/投影 -> 前端/插件 -> 定向测试与发行依赖同步。文件范围和验收矩阵见专项设计。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

先讨论原型，再补配置revision/原子保存，随后实现UI状态机/只读执行视图并替换侧栏入口，最后覆盖单节点、汇合、动态委派及运行锁定验收。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

## Agent workspace implementation — 2026-12-16

Execute approved design. Add `SessionExecutor.idle_edit` as the start/commit serialization boundary;
ConsoleState validates complete candidates without intermediate writes; SwarmGraphService owns
canonical config hashes and atomic replace/rollback. Keep console -> executor lock order.
Frontend uses agent-workspace state/form component, pure graph view and inspector-api transport.
History selection reuses /events/attempts and /graph?execution_id. Historical context must not be
represented by current context. Tests: workflow schema/concurrency/rollback/active states and real
Chromium add/connect/save/reset/conflict/readonly/dirty-close paths. Allowed scope includes these
modules, session_console routes, template/CSS/locales, app wiring, tests, scripts and indexes.


## 缓存统计实施范围调整 — 2026-12-16

用户决定保留现有 TokenUsage，仅补完 AnthropicHandler.normalize_usage：input = uncached + cache_read + cache_creation；cached = cache_read；total = input + output。不改基类、OpenAI、聚合或存储接口；IR v2 扩展设计暂缓。已修正 WIP 方法的包内导入。定向测试 42 项、3 个子用例通过，覆盖 SDK/属性/Mapping 对象、缓存写入、TTL明细、流式快照和 OpenAI 回归。只影响后续调用，旧记录不重算。

## Context reader implementation
1. Add frontend-only context-reader component for ordered message navigation, tool
schemas, search, details and raw/parameter views; preserve scroll on refresh.
2. Wire existing endpoints, default/remembered tab and update notifications in app.js;
change context template/CSS/locales/assets, preserve other inspector tabs.
3. Verify mocked-request Chromium flows including errors, stale responses and narrow
layout; run frontend architecture check and update scoped INDEX maps.
Allowed files: frontend component/app/template/CSS/locales, browser verification and
nearest INDEX files. Forbidden: backend handlers, persisted session data, model calls.

## Durable calls implementation
1. Resolve persisted call-journal sources without modifying SessionExecutor or
starting models; validate directory confinement; retain live attempt behavior.
2. Add optional execution_id to calls route and response identity.
3. Test restart replay, primary/internal/config/tool content equality, repeat reads,
latest and explicit selection, no-execution/unknown-ID handling, path confinement,
window/filter behavior and no file mutation/model execution; update scoped indexes.
Files: projection_service/service.py and types.py, api/session_console.py, focused
tests and INDEX/TASK docs. No UI layout changes or old-data migrations.

## Calls reader implementation
1. Extend runtime getCalls options with executionId/limit using existing backend query.
2. Add localized call-reader component: execution select/refresh, aggregate summary,
kind filters/search, newest-first list, input/output/tools/details panes and config.
3. Replace table template/app renderers with component; reset on close/Agent change,
notify on lifecycle updates and guard stale loads; adapt narrow layout.
4. Verify real Chromium history/filter/detail/empty/error/retry/race/locale/narrow
flows, regress context reader and maintain scoped INDEX/TASK docs.
Files: frontend component/runtime/app/template/CSS/locales, scripts and nearest
indexes. No backend changes, provider calls, persisted writes or new recovery.

## 摘要入库后续实施计划（本轮仅设计）
1. storage typed records/schema/原子事务及 CAS；2. linear/graph 摘要引用保存加载；
3. compaction plan 与 dispatcher 尝试快照；4. checkpoint/journal 关联与故障恢复；
5. 分页 API/UI。限定文件及验收见 context-storage-schema-design.md 第 8 节。
当前不开始上述实施，不改会话数据；一次性转换方案另列范围。

## 摘要存储实施状态
Storage/schema/事务、linear/graph/Agent 保存加载、fetch_stream 请求观察、宿主执行
关联/中断协调以及只读分页/详情 API 已完成。真正的历史压缩 UI 后续单独设计；旧格式
转换/Sage 专属状态不在本轮范围。运行时加载完整活动消息，展示分页继续有界。

## Session Agent navigation (2026-12-16)
Architecture PASS: existing frontend composition -> controller -> presentation
edges remain acyclic; no new domain owner. Scope: session-list/controller, app,
template/CSS, browser regression, TASK and scoped INDEX. Implement active-session
mount/collapse, compact Agent rows/breadcrumb, then verify selection, collapse,
Session switching/no leakage and responsive layout in Chromium. No backend edits.

Verification: architecture PASS; real Chromium navigation and existing workflow /
native pointer / Escape regressions PASS. No backend or persisted Session changes.

## Agent search and Subagent scrolling
Architecture PASS: preserve existing frontend composition/controller/presentation
edges and selection ownership. Scope: session-list, app, CSS/locales/template cache,
browser regression, TASK and scoped indexes. Add stable search outside rebuilt
Agent rows, grouped rendering and view-only filtering; verify few/many Agents,
search focus/selection, collapse preservation, switch reset and independent scroll.
No backend changes or finished-Agent folding.

Agent search verification PASS: Chromium one/43-Agent navigation, 41 Subagents,
name/ID filtering, empty results, pinned ordering, selection and query persistence,
refresh focus retention, desktop/narrow independent scrolling; architecture and
locale parity checks PASS. User acceptance pending.


## Agent semantics: Implementation plan (2026-12-17)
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

## Projects / Pinned实施（PP-01～PP-07，2026-12-17）
PP-01设计+架构检查 → PP-02目录/归属/置顶事务+API → PP-03 ProjectAccess隔离接入 →
PP-04 Project笔记/Global授权/索引 → PP-05项目树/搜索/置顶排序 → PP-06收缩态栏与临时导航面板 →
PP-07故障矩阵/浏览器验收/INDEX/教程。详见 projects-pinned-schema-design.md §9。

## Projects / Pinned四层笔记实施（PP-04，2026-12-17）
note_module store/policy/context_provider/tool_provider、api notes/projects、ProjectAccess.notes_root、
note-index设置界面已按契约接入；PP-05项目树/搜索/置顶排序与 PP-06收缩态栏已实施（待用户验收），真实会话未迁移。

## MCP 授权对象实施

现有 frontend → API → MCPService → MCPStore / Session Console 调用关系不变。MCPService 按解析后的连接集复用桥，隔离不同 Agent 授权集合。先扩展兼容记录及授权匹配，再接入绑定界面与 i18n，最后验证旧 Worker、单 Agent、类型授权、清除权限和双窗格的目标会话捕获。边界检查通过。Console 不依赖 MCP 绑定，客户端不会提交未经服务验证的新 Agent ID。
