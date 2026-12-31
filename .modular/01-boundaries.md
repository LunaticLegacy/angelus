# Angelus capability migration boundaries

## `console_module`

- Owns one complete, recursively nested task plan per Agent.
- Accepts atomic replacement and leaf-only status transitions.
- Migrates schema-v1 flat plan items without discarding them.

## `mcp_module`

- Owns server metadata, separately stored credentials, Session bindings,
  official-SDK connections, discovery, invocation, invalidation and shutdown.
- Exposes dynamic `mcp.<server>.<tool>` tools only through ToolRegistry.
- Degrades failed server connections to warnings so other tools and the Agent
  remain executable.

## `context_version_module`

- Owns immutable Agent-context revisions, optimistic checks, edits, forward-only
  restore and audit records.
- Mutates only the calling Agent's active persisted context.

## `session_memory_module`

- Owns immutable cross-Session snapshots, evidence lookup, handoffs and
  read-only artifact copies.
- Derives access only from the calling Session's four explicit allowlists.

## `tool_module` and adapters

- ToolRegistry remains the sole capability catalog/materialization boundary and
  passes concrete Agent identity to providers.
- HTTP validates/projects requests; frontend edits public configuration only.
- Browser/Tauri code never owns MCP transports, revisions, or authorization.

## Request timeout configuration

- `settings_module` owns the durable, provider-neutral
  `request_timeout_seconds` future-run value and its numeric validation.
- `application_module.SessionService` freezes that value into every coordinator,
  worker, preview Agent, and retrieval backend created from the profile.
- `frontend` edits the value only through the existing run-profile HTTP contract.
- `llmfetcher` owns provider request timeout enforcement and normalization of
  native timeout exceptions; Angelus must not depend on provider SDK exceptions.

## Targeted turn delivery and live lifecycle projection

- `execution_service` owns the choice between a whole-workflow turn and a
  one-Agent turn.  A concrete target is validated against the Session swarm
  and is never expanded to other Agents.
- `api.runs` owns validation and transport of the optional `target_agent`
  command field; it does not choose routing policy.
- `console_module` owns ordered, durable lifecycle-event pages.  Its SSE
  adapter follows that projection; it does not derive chat content from the
  RunGraph projection.
- `frontend` owns the selected-Agent UI state and opens two read-only streams:
  graph state for topology and lifecycle events for chat, trace, and deltas.


## Remote model discovery — 2026-12-16

Model discovery extension: LLMFetcher owns endpoint resolution, authenticated HTTP, pagination and normalized model descriptions. SettingsService owns connector credential resolution and draft policy. HTTP settings adapter validates the request and maps errors. Frontend model picker owns transient list, search and request invalidation; it owns no credentials persisted separately from the existing editor. Removing discovery disables only model suggestions; manual input remains. Each boundary can be mocked or replaced independently.


## Connector workspace correction — 2026-12-16

Frontend connector-workspace owns editor identity, unsaved draft, filter, and save/discard/cancel lifecycle. Session connector identity remains in app state. Editing and saving never bind a session; only explicit Use updates its preference. Inference reads saved connector or the session’s explicitly applied temporary snapshot, never an unrelated editor draft. Model-picker owns visible, filterable suggestions; it does not save or activate models. SettingsService owns credential resolution and minimal model connection test, using LLMFetcher.
Contract: workspace.refresh(), choose(id), newDraft(), save(), remove(), canLeave(), discoveryDraft(), markDirty(); callbacks save/remove/reload/use/test, existing REST writes and new POST /api/connectors/test. Tests cover save vs activate, unsaved transitions, temporary snapshot and discovery UI. Allowed files: connector-workspace.js, model-picker.js, app.js, connector-api.js, template/CSS/locales, SettingsService/settings API, targeted tests/check scripts and indexes. No new dependency directions; validate before implementation.


## 缓存统计 IR v2 设计 — 2026-12-16

TokenUsage/accounting 统一语义与聚合；handler 处理厂商响应；Agent/Angelus 选择调用事实；前端只展示。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

UI workspace拥有草稿/选中态；graph-view只渲染；ConsoleState拥有配置，SwarmGraphService拥有原子提交和物化；执行记录保持独立。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

## Context reader layout
The frontend context-reader component owns request navigation, text search, selected
content and reading positions. app.js owns selected Session/Agent and API loading.
It consumes the existing credential-free request preview; no backend or persistence changes.

## Durable call-ledger reads
ConsoleProjectionService resolves a read-only journal source for the live/latest
in-process attempt or a persisted attempt directory. SessionExecutor remains the
sole runtime owner; historical reads never install attempts or start recovery.

## Calls reader presentation
The frontend call-reader owns selected execution, call-kind/search filters, selected
record/detail pane and reading position. app.js supplies Session/Agent-bound data
through runtime API clients. Existing durable calls and attempt listing are reused.

## 上下文存储 schema 提案（未实施）
Storage 拥有 summaries/compactions/compaction_attempts/context_state 事务；handler
拥有边界与摘要语义；dispatcher 提供可观测请求快照；JSON 和 journal 不再是当前摘要权威。
保留现有依赖方向；详见 context-storage-schema-design.md。

## 摘要存储实施完成
新事务所有者 DurableContextStore 与 row storage 同属 context_handlers；无 API/Agent
反向依赖。宿主仅关联执行身份及确认已死执行，详见专项设计第 10 节。

## Session-owned Agent navigation
Session-list owns active-session expansion markup only; session-controller notifies
composition after rendering. app owns selected Agent and current-session Agent data.
Identity labels remain owned by agent-identity. No transport or scheduling changes.

## Always-visible Agent search and Subagent scroll
Session-list owns the current expanded navigation's search input and preserves its
value on same-session list replacement. app filters rendered navigation only;
selection/currentAgents remain unfiltered. Subagent scroll belongs to presentation.


## Agent semantics: Boundaries (2026-12-17)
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

## Projects / Pinned schema（PP-01，2026-12-17）
workspace_module拥有 Project、NavigationPin与唯一会话归属（单一目录文件原子提交）；
application_module拥有 ProjectService事务编排与 ProjectAccess统一项目边界判定；
note_module拥有四层笔记与策略，项目存储位置由会话归属解析；API只校验并投影；前端不持久化。
非目标：操作系统级文件沙箱（工作目录与项目组 ID分别建模）。详见 projects-pinned-schema-design.md。

## Projects / Pinned四层笔记边界（PP-04，2026-12-17）
note_module拥有 Agent/Session/Project/Global四层笔记与正文固定；Project存储位置
（state_root/projects/<project_id>/notes.sqlite3与 notes-index.json）只由 ProjectAccess从会话归属解析，
不接受前端或模型提供的 project_id。NoteIndexPolicy拥有 Global默认→Project覆盖→Agent覆盖的索引策略；
Global读写授权由项目级布尔显式控制，HTTP用户管理保持用户权限。

## MCP 会话授权对象

MCPStore 持有绑定。MCPService 从 Session 的 Console 配置取得实际 Agent ID 与参与方式，并把授权结果用于工具装配。申请使用工具仍走 ToolRegistry。浏览器通过绑定 API 获取可选对象，不直接读 Console、Trace 或文件。
