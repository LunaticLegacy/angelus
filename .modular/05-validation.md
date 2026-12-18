

## Remote model discovery — 2026-12-16

PASS
Design review before implementation: credential state remains owned solely by connector store; UI owns only ephemeral results. Provider details terminate at LLMFetcher. HTTP transport has no business persistence. Deleting the picker or discovery module leaves model input and inference intact. Tests can replace HTTP transport and backend service without booting model inference. Relative endpoints, credentials and errors cannot leak into public discovery records. Bounded calls and failed requests cannot overwrite the current model. No new inter-module edge is needed.

Implementation verification: PASS. Targeted Python suite: 11 passed (mocked upstream); frontend discovery behavior and architecture checks passed. TestClient required execution outside the sandbox due to its blocked event-loop startup. No live provider requests or credential-bearing calls were made. Real browser/provider acceptance remains with the user.

Connector workspace design review: PASS. Editor draft, stored connector and session binding have separate ownership; no inference depends on editor state. Existing frontend -> API -> SettingsService -> LLMFetcher direction retained. Unsaved transitions are explicit and testable.

Connector workspace implementation verification: PASS. Chromium on a temporary backend verified visible suggestions, model selection, save vs binding, unsaved cancel/discard, narrow layout and no uncaught browser errors. Temporary configuration is an unsaved editor draft that must be saved before assignment, matching the current backend execution contract. Earlier snapshot wording is superseded; no new temporary execution API was added.


## 缓存统计 IR v2 设计 — 2026-12-16

缓存统计设计验证：PASS。已检查字段唯一所有权、未知值传播、比率范围、流式和持久化；尚未实现和执行测试。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

Agent面板设计验证PASS：配置/草稿/执行事实拥有者明确，接口缺口显式记录，未把原型当已实现后端。交互细节待用户讨论。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

Agent workspace implementation verification: PASS. ConsoleState validates complete candidates; SwarmGraphService owns content revisions, atomic commit and rollback under SessionExecutor.idle_edit. The workflow API is a durable configuration projection. Historical execution-only snapshots do not overlay current configuration. UI owns draft state and pure graph rendering. Targeted regression: 67 passed, 10 pre-existing obsolete-frontend skips, plus the subsequently added real worker materialization case passed in the 11-case workflow suite. Chromium acceptance covers full add/connect/save/default resets, draft conflict retention, startup lock, save/discard/cancel, history/delegation, branch/merge DAG, dependency removal and narrow layout. Real provider calls were not needed. User acceptance remains pending.


## 缓存统计实施范围调整 — 2026-12-16

用户决定保留现有 TokenUsage，仅补完 AnthropicHandler.normalize_usage：input = uncached + cache_read + cache_creation；cached = cache_read；total = input + output。不改基类、OpenAI、聚合或存储接口；IR v2 扩展设计暂缓。已修正 WIP 方法的包内导入。定向测试 42 项、3 个子用例通过，覆盖 SDK/属性/Mapping 对象、缓存写入、TTL明细、流式快照和 OpenAI 回归。只影响后续调用，旧记录不重算。

## Context reader layout validation
PASS. Existing frontend -> API edge only. Component owns presentation state, not
request composition; transport stays in runtime. Metadata from persisted rows and
preview messages have distinct identities. No inferred association or graph writes.
Acceptance: searchable navigation, readable selected body, preserved refresh position,
manual refresh/error recovery, accessible selection, narrow layout, no remote model calls.

## Durable calls validation
PASS. Uses existing console -> execution journal dependency. Historical read
adapter contains identity and journal only, no live executor lifecycle. Disk
selection is confined to the Session execution directory. No runtime recovery,
provider dispatch, persisted migration or second authoritative state.

## Calls reader validation
PASS. Frontend presentation -> existing runtime APIs only; no new architecture
edge. Durable execution identity is explicit. Selected record IDs are scoped to
execution; filters affect only displayed list. Statistics scope/window/truncation
and missing internal call content remain visible. Historical reads never dispatch.

## 摘要入库 schema 设计验证
PASS（设计阶段）：SQL 单库权威，摘要/归档/当前指针/提交标记在同事务；JSON 可滞后。
内存 SQLite DDL/约束/回滚验证通过。CAS、dispatcher hook、真实崩溃恢复和 UI 查询未实现。
Sage 与旧数据迁移不在本轮授权范围；详见专项设计。

## 摘要存储实施验证
Architecture PASS / Implementation PASS（存储、压缩、查询 API）。233 项、38 个子用例
通过；新 SQL 命名绑定检查通过。测试覆盖 DB/JSON 分离失败、归档回滚、CAS、重启、
取消、幂等、graph、编辑、可观测请求重试与只读查询。未接入历史 UI/自动格式转换。


## Agent semantics: Validation PASS (2026-12-17)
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

## Projects / Pinned设计验证（PP-01，2026-12-17）
PASS（设计阶段）：已核对现有 catalog/session/notes/memory/attachment/context-exchange/API/前端源码；
无新循环依赖，状态单一所有者，权限与归属在后端校验；前端架构检查与 Python编译通过。
未决产品决策（已有会话初始归属、跨项目移动、Global授权粒度）已列出选项与影响。
详见 projects-pinned-schema-design.md §7–§8。

## Projects / Pinned隔离实施验证（PP-03，2026-12-17）
PASS：SessionMemory六个工具在既有 run-profile grant之外统一调用 `ProjectAccess.assert_same_project`；跨项目目标被拒绝，隐式搜索过滤其他项目，同项目仍保留 grant限制，未归属会话只匹配自身。
附件复制把 `relative_path`限定在源项目目录/会话状态根内，拒绝穿越、绝对路径与符号链接并校验 SHA-256 digest；`view_image`继续限制于当前项目目录。上下文交换与附件 API只接受显式会话 ID。
定向回归41项通过（含新增 tests/test_project_isolation.py7项）。

## Projects / Pinned四层笔记实施验证（PP-04，2026-12-17）
PASS：Project笔记仅在会话所属项目内共享并可被同项目 Agent工具/索引读取；跨项目读取被拒绝；未归属 legacy会话不可用。
Global笔记默认拒绝，需项目 global_notes_read/write显式授权；撤销读后索引与固定正文都不再注入。
四层 NoteIndexPolicy继承（Global默认→Project覆盖→Agent覆盖）与 /api/projects/{id}/note-index、/api/sessions/{id}/note-index投影通过。
全量回归436 passed, 10 skipped（含新增 tests/test_project_notes.py 11项与更新 tests/test_note_scopes.py 6项）；
前端语法检查、scripts/check-frontend-architecture.mjs通过；SQL绑定检查新增笔记代码无新违例（既有 trace历史问题不变）。
