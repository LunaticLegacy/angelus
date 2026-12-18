

## Remote model discovery — 2026-12-16

Discovery is an explicit read operation, not connector save or model inference. Empty submitted key retains a saved key only for the unchanged saved provider and API origin/configuration. An edited endpoint must not silently receive a previously saved key. Model availability is reported by the upstream, not proof of successful inference. No auto-selection, no mutation of saved connector or active sessions. Requests are bounded; stale frontend results are discarded. Failures keep manual model editing enabled.


## 缓存统计 IR v2 设计 — 2026-12-16

缓存读取/写入是完整 Input 的子集；写入不是命中；未知不等于0。比率必须使用相同统计范围和完整覆盖。

完整设计：[cache-accounting-design.md](cache-accounting-design.md)。


## Agent 执行图面板设计 — 2026-12-16

依赖和委派是不同关系；工作流与执行记录分离；Mapper组织上游输入，Router只提供固定后继选择，缺省与空集合不同。

详见 [agent-workspace-design.md](agent-workspace-design.md)。

## 摘要与压缩提交提案
摘要实体不可变；generated 不等于已应用。context_state 指向当前摘要，DB commit 后
镜像 JSON/通知日志；revision 不是历史快照。此为设计，尚未改变运行时语义。


## Agent semantics: Semantics (2026-12-17)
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
Project稳定 ID/名称/归档/Global笔记读写授权；Workspace唯 project_id（legacy未归属为 null）；
NavigationPin指向 project/session并持久化排序；新会话默认未分组（project_id=null），不创建或保护默认 personal 项目；空项目可归档/删除。
删除非空项目或运行中跨项目移动被拒绝；悬空归属与悬空置顶不可提交。
详见 projects-pinned-schema-design.md。

## 四层笔记与 Global授权（PP-04，2026-12-17）
scope=project在会话已归属时可用；同一项目的会话共享项目组笔记，其他项目与会话笔记仍不可见；未归属会话不可用。
Global笔记对 Agent的读写由所属项目 global_notes_read/global_notes_write显式授权，默认拒绝；与索引开关、正文固定三者独立。
索引 effective解析顺序：Global默认→Project覆盖→Agent覆盖（null继承）；关闭索引不阻止工具读取。
