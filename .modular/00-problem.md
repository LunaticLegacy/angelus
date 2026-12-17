

## Remote model discovery — 2026-12-16

Goal: discover models from the current connector draft without saving it. Keep manual model IDs available. No live API calls using user credentials during development. Existing connector persistence and conversation data are protected. Support OpenAI-compatible and Anthropic discovery, including DeepSeek’s separate discovery endpoint. Bound latency, pagination and response size; do not expose credentials or raw upstream errors.


## 缓存统计 IR v2 设计 — 2026-12-16

目标：修复缓存统计语义，不支持旧会话迁移；本阶段只设计。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

Agent 执行图面板首版设计：替换六按钮区为入口，提供图/详情工作区；本阶段只设计和内存原型。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

## 上下文摘要入库 schema 设计
用户已确认摘要进入原 context.json.sqlite3，同一 JSON 入口；本轮只设计，不实施。
目标是完整压缩历史与摘要/归档的原子提交；详见 context-storage-schema-design.md。


## Agent semantics: Problem and constraints (2026-12-17)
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

## Projects / Pinned schema设计（PP-01，2026-12-17）
项目组是会话归属与 Angelus数据访问边界；导航置顶独立于笔记正文固定。
先落盘 schema/接口/事务/依赖契约并通过架构检查，再按依赖实施；不自动分配或搬动真实会话。
完整契约：[projects-pinned-schema-design.md](projects-pinned-schema-design.md)。
