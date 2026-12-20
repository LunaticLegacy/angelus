# docs/ — Documentation INDEX

架构、设计决策、安全、插件契约与研究材料。代码结构的权威语义参考是 `semantic-map.md`，而非根目录中不存在的 `CODEMAP.md`。

## Route Map — Leaf Files

| File | Purpose |
|---|---|
| `agent-semantics-system-prompt.md` | Agent/Subagent 跨层语义重构的 Angelus coordinator 系统提示词、工具使用边界与首次只读设计任务；对应 TASK.md 的 AS-00～AS-07，重构进行中。 |
| `agent-semantics-design.md` | Agent/Subagent 语义契约：身份与任务所有权、关系与失败规则、分阶段实施计划。 |
| `agent-semantics-baseline.md` | 2026-12-17 调用链、持久化、投影与验证基线，含可运行检查命令。 |
| `agent-semantics-progress-review.md` | 2026-12-17 工作树与改造进度核查、局部停止终态修复、删除节点投影残留复现及后续收尾验证记录。 |
| `semantic-map.md` | 架构、模块 API、类层级与函数职责的代码语义参考。 |
| `current-code-architecture-mermaid.md` | 基于当前工作树的 Mermaid 架构、依赖、类/方法/字段、函数和全局变量语义图；明确现行与未挂载路径。 |
| `session-console-backend-design.md` | 右侧任务控制台的后端优先设计、Session 所有权边界与 API 契约。 |
| `tui.md` | 终端工作台（TUI）：可选依赖安装、`angelus tui` 的 `--attach` 与内嵌宿主启动、Vim modal 交互（Normal/Insert/Visual/Command/Search/Overlay）、Chat 主视图 + Activity 事件时间线、`:approvals` / `:approve` / `:reject` 与 MCP approval overlay、布局键位、9 个命令组、`angelus/tui/*` 架构边界与 M2–M7 路线图。 |
| `post-persistence-render-gaps.md` | 持久化结束后「新增信息渲染」的分层定位说明（durable offset 未落盘、前端结束路径不一致、`_pending_resume` 被 load 清掉）；仅定位，未改码。 |
| `context-stats-unification-spec.md` | 上下文长度统计统一口径、字段契约与迁移验收规格。 |
| `context-stats-change-notes.md` | 上下文统计统一工作的实现变更与验证记录。 |
| `graph_context_design.md` | 线性上下文、压缩归档、图检索与持久化设计。 |
| `decisions.md` | 架构与插件系统的设计决策记录。 |
| `security.md` | 连接器、Shell、运行控制、插件与数据边界的安全设计。 |
| `plugin-api.md` | 插件 manifest、运行时注册、权限与 REST 契约。 |
| `plugin-guide.md` | 插件开发、安装、启用与示例使用指南。 |
| `plugin-panel-manifest.md` | 当前 v1 声明式插件功能面板、受控输入和 action handler 契约。 |
| `plugin-swarm-execution.md` | 插件系统分阶段执行规格与验收标准。 |
| `v0.5.0-adr.md` | v0.5.0 架构决策记录（Q1 外部产品接入、Q2 前端性能修复范围）。 |
| `product-adapter.md` | 插件 v2 扩展点 `register_external_product(adapter)` 契约（Spike 已验证）。 |
| `v0.5.0-spec.md` | v0.5.0 分阶段规格（Phase 0 观察 / Phase 1 控制 / Phase 2 上下文历史 + 性能修复）。 |
| `mnavrag-arxiv-draft.md` | MNavRAG：层级知识检索方法的学术论文草稿。 |
| `assets/angelus-hero.png` | README 使用的多 Agent 执行图横幅；标题图标复用 `src-tauri/icons/icon.png`。 |

## Intent Routing

- **代码架构与职责** → `semantic-map.md`
- **当前可运行控制面架构（Mermaid）** → `current-code-architecture-mermaid.md`
- **任务控制台后端迁移** → `session-console-backend-design.md`
- **终端工作台（TUI）安装、启动、键位与命令面板** → `tui.md`
- **持久化后渲染 / 事件流对账** → `post-persistence-render-gaps.md`
- **图记忆与归档上下文** → `graph_context_design.md`
- **设计取舍** → `decisions.md`
- **安全边界** → `security.md`
- **开发或审核插件** → `plugin-guide.md`、`plugin-api.md`、`plugin-panel-manifest.md`、`plugin-swarm-execution.md`
- **RAG 研究材料** → `mnavrag-arxiv-draft.md`
- **原生识图（native vision）实现与官方来源** → `.modular/vision-design.md` 与下方「官方来源注记」

## 官方来源注记 — Native vision input（2026-09-17）

本仓库的原生识图输入按 `../.modular/vision-design.md` 的 5 步蓝图实现；provider wire
格式严格遵循官方文档，且**不依赖任何付费实网请求**即可验证传输契约（测试以
`MagicMock` SDK / 假传输核对请求 payload，见 `../tests/test_native_vision_payload.py`）。

| Provider | 官方来源 | 本仓库 wire 形态 |
|---|---|---|
| OpenAI Chat Completions | https://developers.openai.com/api/docs/guides/images-vision | `{"type":"image_url","image_url":{"url":"data:<mime>;base64,…","detail":"auto\|low\|high"}}`，纯文本块在前 |
| Anthropic Messages | https://platform.claude.com/docs/en/build-with-claude/vision | `{"type":"image","source":{"type":"base64","media_type":"<mime>","data":…}}` |

实现落点：`llmfetcher/multimodal.py`（引用校验 / marker / wire block）、
`llmfetcher/fetcher_handlers/{openai,anthropic}.py`（wire 转换与不支持后端拒绝）、
`angelus/modules/attachment_module` 与 `angelus/api/attachments.py`（图片字节唯一所有者）、
`frontend/static/components/image-composer.js`（前端 composer / renderer）。

契约要点：仅 `openai`/`anthropic` 接受原生图片，其余 provider 抛
`ValueError("... does not support native image inputs")`；图片字节只存在于 provider
请求边界，journal/checkpoint/preview/snapshot/summary 仅保留持久引用与
`[image: <attachment_id> (<mime>)]` marker。

## Agent 执行图面板首版设计（2026-12-16）

- [交互、模块边界与拟议后端契约](../.modular/agent-workspace-design.md)：设计和首版实现完成；整图原子保存接口已接入，待用户验收。
- [独立可点击原型](redesign/mockups/agent-workspace.html)：直接用浏览器打开，只有内存示例，不连接真实会话。
- [任务与验收进度](../TASK.md)：Agents 六按钮工具栏已替换为面板入口。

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

- [Agent 工作流与任务委派教程](agent-workflow-and-task-guide.md)：执行范围、Mapper/Router、委派、历史、停止和恢复。

- [笔记作用域与索引配置](note-scopes.md)：Agent/Session/Project/Global四层存储、项目组隔离、Global显式授权、实时索引配置及 pin规则。

- [项目组会话归属移动设计与验证](plans/2026-12-17-project-membership-move.md)：nullable move契约、workspace状态所有权重构、移动会话对话框、浏览器验收与回归记录。

- [56px收缩态导航栏与临时导航面板设计与验证](plans/2026-12-17-sidebar-navigation.md)：PP-06导航rail、共用面板、焦点/Esc、窄屏、禁用原因与临时数据浏览器验收。

- [Angelus 原生 Session 导入/导出设计与验证](plans/2026-12-18-session-archive.md)：`.angelus-session` 归档契约、SQLite 快照、凭据脱敏、预览/提交/丢弃、ID 冲突重写、失败回滚、Chromium 验收与回归记录。
