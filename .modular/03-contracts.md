# Migration contracts

## Nested task plan

`set_task_plan(goal, summary, tasks)` replaces one Agent's entire recursive
plan in one atomic write. IDs are tree-wide unique. Parent status is derived
from descendants; `update_task_status` updates leaves only.

Schema-v1 `{plan: [...]}` is read as a coordinator plan.

## Runtime notices

Warnings are durable, non-terminal journal facts. `ExecutionAttempt.warn`
writes a `runtime:warning` event whose data carries `severity`, stable `code`,
`source`, `message` and optional `details`; callers never invent a new warning
event type. Warnings do not change run or node state and are replayed from the
journal with the same identity.

Terminal failures remain `execution_failed` / `agent:failed` and still drive
the failed state. Python `logging.warning` is a server diagnostic and is not a
user-visible runtime notice. The browser classifies `runtime:warning` by its
severity field, localizes known `source.code` values, and deduplicates by
`event_id`.

## MCP

Metadata and credentials are separate. Session bindings grant roles and
optional tool names. Materialization resolves bound servers, creates
`mcp.<server>.<tool>` wrappers, attributes calls to the concrete Agent, and
closes transports on invalidation or shutdown.

A server that cannot connect is skipped through the shared runtime warning
contract (`source: mcp`, `code: connection_failed`); healthy servers keep their
tools, and an all-failed MCP set leaves the Agent running with its non-MCP
tools. Connection and probe failures are warnings; validation, persistence and
run failures remain errors.

## Versioned context

Inspection returns stable record IDs and the current revision. Edits accept
`replace_content`, `delete`, and `insert_after` with optimistic revision checks.
Restore activates an immutable snapshot as a new forward revision.

## Cross-Session memory

Six tools cover memory search/read, artifact search/open, and handoff
create/read. Each operation checks its matching persisted Session allowlist;
no source content is injected automatically.

## Request timeout and retry classification

`RunProfile.settings.request_timeout_seconds` is a finite number of seconds in
the inclusive range 1..3600. It defaults to 60 and affects future attempts only.
Every profile-derived `LLMBackendConfig.timeout` receives the resolved value.

`LLMFetcher` classifies a timeout by walking the exception and its causal chain:
typed timeout exceptions and provider/transport timeout class names win; known
timeout wording is a compatibility fallback. Only a typed `LLMTimeoutError` is
retryable, and streamed calls retry only before the first response delta.

## Targeted turn and lifecycle stream

`POST /api/runs` accepts `target_agent: string | null`.  `null` (and `all` at
the browser boundary) keeps the existing whole-workflow behavior.  A concrete
Agent ID executes only that Agent for the submitted turn; unknown IDs fail
before an attempt begins.  The returned execution receipt echoes
`target_agent`.

`GET /api/sessions/{session_id}/events/stream?cursor=N` is SSE.  Every
committed journal record after `N` is emitted exactly once as a JSON event with
an increasing `id`; while the selected attempt is active it follows the file
and sends SSE keep-alives.  The endpoint ends once the attempt is terminal.
The RunGraph SSE contract remains topology-only.


## Remote model discovery — 2026-12-16

LLMFetcher.list_models(provider, api_key, api_url="", models_url="", timeout=10) -> ModelList(models: tuple[ModelInfo(id,name)], has_more: bool). ModelDiscoveryError carries safe message and status_code. POST /api/connectors/models accepts connector_id?, provider, api_url?, api_key?, models_url? and returns {models:[{id,name}],has_more}. No secret in responses. Supported discovery families: openai, anthropic, compatible litellm/kimi-code/codex with appropriate endpoint. Unsupported runtimes return 422. UI fetchModels(payload) uses backend only. Explicit URL override lives in the editor; no persistence schema change.


## Connector workspace correction — 2026-12-16

Frontend connector-workspace owns editor identity, unsaved draft, filter, and save/discard/cancel lifecycle. Session connector identity remains in app state. Editing and saving never bind a session; only explicit Use updates its preference. Inference reads saved connector or the session’s explicitly applied temporary snapshot, never an unrelated editor draft. Model-picker owns visible, filterable suggestions; it does not save or activate models. SettingsService owns credential resolution and minimal model connection test, using LLMFetcher.
Contract: workspace.refresh(), choose(id), newDraft(), save(), remove(), canLeave(), discoveryDraft(), markDirty(); callbacks save/remove/reload/use/test, existing REST writes and new POST /api/connectors/test. Tests cover save vs activate, unsaved transitions, temporary snapshot and discovery UI. Allowed files: connector-workspace.js, model-picker.js, app.js, connector-api.js, template/CSS/locales, SettingsService/settings API, targeted tests/check scripts and indexes. No new dependency directions; validate before implementation.


## 缓存统计 IR v2 设计 — 2026-12-16

TokenUsage v2 增加 cache_read_tokens/cache_write_tokens，移除 cached_tokens；可空计数保留未知。聚合包含已知值与覆盖数；序列化和HTTP契约详见专项设计。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

拟议GET/PUT workflow加真实revision/If-Match及原子保存；现有schema_version不能当配置revision；接口尚未实现。

详见 [agent-workspace-design.md](agent-workspace-design.md)。


## 缓存统计实施范围调整 — 2026-12-16

用户决定保留现有 TokenUsage，仅补完 AnthropicHandler.normalize_usage：input = uncached + cache_read + cache_creation；cached = cache_read；total = input + output。不改基类、OpenAI、聚合或存储接口；IR v2 扩展设计暂缓。已修正 WIP 方法的包内导入。定向测试 42 项、3 个子用例通过，覆盖 SDK/属性/Mapping 对象、缓存写入、TTL明细、流式快照和 OpenAI 回归。只影响后续调用，旧记录不重算。

## Context reader contract
createContextReader({root, load}) exposes reset(), refresh(), markUpdated(),
localeChanged(). load() returns {request, stats, metadata, message_metadata?}.
Only explicit initial/manual refresh replaces content; stale responses after reset
are ignored. Search and selection never mutate the request. Durable timeline metadata
is displayed separately and never joined by array index to request messages.

## Durable calls contract
GET /api/sessions/{id}/agents/{agent}/calls accepts optional execution_id and
existing limit. Default: in-process attempt when present, otherwise newest durable
attempt. Response adds execution_id (null if no attempt exists). Explicit unknown
IDs return 404; invalid/escaping IDs fail closed. Stats/filter/window semantics
remain unchanged. Read-only replay reuses the existing journal reducer and cache.

## Calls reader interface
createCallReader({root, load}) exposes reset(), refresh(), markUpdated(),
localeChanged(). load(executionId) returns {ledger, attempts}; empty ID selects
backend current/latest semantics. Execution changes invalidate pending responses;
filter/search never alter aggregate stats. Content remains capped journal previews
and internal records never imply unavailable per-call input/output was recorded.

## 摘要与压缩历史 schema 提案
七表同库，JSON 仅入口/镜像；新入口 format_version 与数据库 user_version 独立。
接口和状态机、DDL 见 context-storage-schema-design.md / context-storage-schema.sql。
输入计划/替代边界/真实可观测尝试分开；保持现有 TokenUsage，不引入缓存 IR。

## 摘要存储已接入契约
新入口 format_version=1，SQLite user_version=1，DB head 为权威；既有当前格式不自动
转换。压缩历史列表/详情 API 已挂载，available=false 区分未建立新格式历史。
实现/限制及 API 路径见 context-storage-schema-design.md 第 10 节。

## Session navigation
Active Session renders one #agent-row inside its collapsible navigation; inactive
Sessions expose no Agent metadata. onListRendered() runs after list identity/DOM
commit. Collapse retains selection; Session change clears Agent/graph presentation.

## Navigation filtering
An expanded Session always exposes #agent-search regardless of Agent count.
Search matches Agent name/ID, keeps All/Coordinator selectable and never changes
selection. Collapse preserves query; Session switch clears it. Only the Subagent
group has a bounded inner scroll; fixed entries and workflow Agents stay outside.


## Agent semantics: Contracts (2026-12-17)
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

## Projects / Pinned契约（PP-01，2026-12-17）
GET/POST/PATCH/DELETE /api/projects、归档/取消归档、global-notes-access、note-index；
GET/POST /api/sessions增加 project_id，PATCH /api/sessions/{id}/project空闲移动；
GET/POST /api/navigation/pins与 PUT /api/navigation/pins/order；
笔记 scope=project与四层 NoteIndexPolicy投影。完整字段与错误码见 projects-pinned-schema-design.md §4。

## Projects / Pinned隔离契约（PP-03，2026-12-17）
`ProjectAccess.assert_same_project(caller, target)`：同一会话自身允许；不同会话必须同属一个非空 `project_id`，否则拒绝且不返回数据。
SessionMemory六个工具：每次调用同时要求 profile grant与 `assert_same_project`；隐式搜索按同项目过滤 grant列表。
附件复制：`relative_path`不得为绝对路径或含 `..`，解析后须落在源项目目录或会话状态根内；`sha256`必须为64位十六进制。

## 四层笔记契约（PP-04，2026-12-17）
GET/PATCH /api/projects/{project_id}/note-index读写项目层覆盖（null继承全局默认）；
GET /api/sessions/{id}/note-index增加 project_id与 project_overrides，保留 defaults/overrides/effective；
PATCH /api/sessions/{id}/note-index新增 project_default=true。笔记 scope=project未归属会话422。
Agent note工具新增 project scope：Global读写按项目授权判定（读含 list/search/read/pin，写含 create/update/delete），
unpin仅为本地引用清理；工具不接受 project_id参数。NoteStore(project_root=...)由会话归属解析后传入。

## MCP 授权对象契约

绑定增添可省略的 agent_ids。roles 支持 coordinator、workflow、subagent，旧 worker 匹配所有原 Worker。类型选择与指定 Agent 取并集，工具白名单仍适用于整个服务器绑定。两者皆空时移除绑定。GET 绑定附带该会话的 Agent ID 与类型。Agent ID 沿用 Session 的持久节点 ID。活动运行中的绑定保存会被拒绝，以免撤销后旧工具仍可调用或中途关闭共享连接。
