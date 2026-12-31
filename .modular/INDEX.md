# .modular/ — 架构与改动设计索引

本目录记录模块所有权、接口契约、依赖验证与实施计划。设计状态与实现状态分别标注；
需求优先级及用户验收以 [TASK.md](../TASK.md) 为准。

| 文件 | 语义与状态 |
|---|---|
| [五项架构审查](architecture-review-20261223.md) | 并发、恢复、调度、隔离和前端。AR-01 至 AR-10 为待修复或验证项。 |
| [架构复现实验](architecture-probes-20261223.md) | 临时状态、受控交错、SSE 与游标探针及回归范围。 |
| [checkpoint-concurrency-fix.md](checkpoint-concurrency-fix.md) | Console / 检查点锁顺序反转的并发复现、非阻塞快照修复与验证；真实会话未改写，待重启验收。 |
| [inspector-navigation-scroll-fix.md](inspector-navigation-scroll-fix.md) | 动态插件页签统一委托展开/收起，Agents 顶部固定及卡片独立滚动；临时浏览器回归通过。 |
| [settings-integrations-redesign.md](settings-integrations-redesign.md) | MCP/插件设置页布局与子页重排、全局配置/捕获会话授权保存分离，浏览器验证通过，待用户验收。 |
| [trace-recovery-20261218.md](trace-recovery-20261218.md) | dogfood-v2 的 v1 trace 文件头恢复：原库备份、24 字节修复、全部内容校验及 Agent 重放通过；覆盖来源待查。 |
| [i18n-coverage-audit.md](i18n-coverage-audit.md) |前端 i18n覆盖率审计、未完成明细与 P1–P3迁移计划；设置→语言覆盖率卡片与生成脚本已实现，待用户验收。 |
| [sidebar-inline-editors.md](sidebar-inline-editors.md) | 三项导航操作改用侧栏内联表单；保留输入、固定目标、取消/错误及收缩态恢复，临时 Chromium 验证通过，待用户验收。 |
| [session-actions-agent-split.md](session-actions-agent-split.md) | 会话操作弹出菜单、Session/Agent 分屏、独立恢复；含顶部身份、另一屏查看态及聊天区滚动按钮定位；临时 Chromium 回归通过，待用户验收。 |
| [00-problem.md](00-problem.md) | 问题、目标和约束；包含本次模型发现与缓存统计设计。 |
| [01-boundaries.md](01-boundaries.md) | 模块边界和所有权。 |
| [02-semantics.md](02-semantics.md) | 领域语义和状态约束。 |
| [03-contracts.md](03-contracts.md) | 公共接口契约；缓存 IR v2 属于待实现契约。 |
| [04-dependency-graph.md](04-dependency-graph.md) | 允许的依赖方向。 |
| [05-validation.md](05-validation.md) | 设计与实现检查记录；PASS 需结合对应阶段理解。 |
| [06-implementation-plan.md](06-implementation-plan.md) | 实施顺序、文件范围和验收要求。 |
| [session-materialization-fix.md](session-materialization-fix.md) | 新会话首次运行的显式连接器传递、运行图完整性与构建失败重试；已修复，临时 HTTP 冒烟通过，待用户验收。 |
| [projects-pinned-navigation-design.md](projects-pinned-navigation-design.md) | Projects/Pinned、四层笔记与项目隔离、展开/收缩侧栏及分阶段任务；用户确认方向；PP-01～PP-06已实施（含项目树、置顶、会话移动与56px收缩态导航栏/临时导航面板），PP-07待做。 |
| [projects-pinned-schema-design.md](projects-pinned-schema-design.md) | PP-01：Project/唯一会话归属/导航置顶的存储 schema、接口、事务与隔离契约；设计核对与架构检查 PASS；PP-01～PP-06已实施（nullable会话移动与临时导航面板已补浏览器验收），PP-07待做。 |
| [trace-storage-schema-design.md](trace-storage-schema-design.md) | Trace v1：会话级 SQLite、去重内容、有序请求引用、合并流及提交恢复语义；已接入并验证，待用户验收，无旧格式兼容。 |
| [trace-storage-schema.sql](trace-storage-schema.sql) | Trace v1 十一表设计 DDL；运行时副本在 execution_module/trace_schema.sql，非迁移。 |
| [trace-storage-v2-design.md](trace-storage-v2-design.md) | Trace v2：前缀共享请求节点、事件标量元数据内联、fingerprint列与空间目标；已接入运行时并通过定向回归与合成基准，仅新库、显式拒绝 v1，待用户验收。 |
| [trace-storage-v2-schema.sql](trace-storage-v2-schema.sql) | Trace v2 十一表运行时 DDL（与 execution_module/trace_schema.sql 同步）；仅新库、`user_version=2`，显式拒绝 v1。 |
| [execution-storage-slimming-design.md](execution-storage-slimming-design.md) | Execution 存储瘦身方案：收敛 run-graph checkpoint 触发频率、快照去重复 tasks/自包含格式、离线清理旧世代与 tool-results 透明压缩；P1–P3 已实施并通过定向回归，真实 Session 未自动迁移，待用户验收/授权清理。 |
| [context-storage-schema-design.md](context-storage-schema-design.md) | 摘要/压缩历史同库 schema、JSON 入口、事务与故障语义；存储/压缩/只读 API 已实施并验证，待用户验收。 |
| [context-storage-schema.sql](context-storage-schema.sql) | 七表 DDL 参考；运行时静态 schema 在 llmfetcher/context_handlers/durable.py，不是迁移脚本。 |
| [architecture.yaml](architecture.yaml) | 架构依赖约束及设计补充说明。 |
| [agent-workspace-design.md](agent-workspace-design.md) | Agent 执行图面板：配置/执行视图、节点详情、Mapper/Router、草稿、原子保存与并发；设计及首版实现完成，已接入真实工作台，待用户验收。 |
| [cache-accounting-design.md](cache-accounting-design.md) | 缓存统计 IR v2：读写分离、未知值、handler 映射、聚合覆盖率、持久化和展示；设计保留为参考、暂缓实施；当前采用 Anthropic handler 定向修正。 |

连接器工作区、模型发现和模型候选选择行为已实现；临时连接是未保存草稿，必须保存后
才能绑定会话，早期“临时执行快照”措辞已由后续验证记录纠正。
Agent 执行图专用面板及原子保存已接入真实工作台；侧栏工具栏已替换，待用户验收。独立原型保留为设计参考。
旧会话兼容与迁移已取消，历史设计描述不构成当前实施任务。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| — | — | `None` | `None` | 本索引范围不直接拥有可执行函数；沿 Route Map 进入下级索引。 |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| — | — | `None` | `object` | 本索引范围不直接声明类；沿 Route Map 进入下级索引。 |

<!-- END GENERATED SYMBOL MAP -->
