# 前端 i18n覆盖率审计与后续计划

日期：2026-12-18

状态：审计脚本、设置页“语言”覆盖率展示和本文档已实现；剩余硬编码文案迁移列入 [TASK.md](../TASK.md)后续计划。

相关文件：
 - 审计脚本：[scripts/check_i18n_coverage.py](../scripts/check_i18n_coverage.py)
- 生成的覆盖率数据：[frontend/static/i18n-coverage.js](../frontend/static/i18n-coverage.js)
- 语言设置页渲染：[frontend/static/components/language-settings.js](../frontend/static/components/language-settings.js)
- 设置页入口：[frontend/templates/index.html](../frontend/templates/index.html)的 `data-settings-panel="language"`
- 词典：[frontend/static/locales/zh-CN.json](../frontend/static/locales/zh-CN.json)、[frontend/static/locales/en.json](../frontend/static/locales/en.json)

## 结论
 - **当前主工作台界面文案 i18n覆盖率：37.3%**（512/1371条；设置页约显示 **37%**）。
- **词典完整度：zh-CN523/523（100%），en523/523（100%）**；两种语言 key完全对齐，无缺失 key、无空 value；模板与运行期 JS中引用的 key均存在于词典。
- **尚未接入 i18n的硬编码文案共859处**：
 - 模板静态文案：191处（`frontend/templates/index.html`）
 - JS组件/控制器/入口：668处（`frontend/static/**/*.js`）
- 主要影响：
1. 切换到 English后，未接入部分仍显示中文，出现中英文混用；
2. 切换语言时，由 JS动态拼接的标签、状态、空态和错误提示不会随 locale刷新；
3. 新增界面如果直接写中文，会继续扩大与词典的差距。

## 统计口径

为让覆盖率可复现、可逐轮对比，`scripts/check_i18n_coverage.py`采用以下口径：

1. **已覆盖（512）**：当前界面实际引用到的词典 key，包括：
 - 模板中的 `data-i18n`、`data-i18n-placeholder`、`data-i18n-title`、`data-i18n-aria-label`属性；
 - JS中通过 `t("key")`或 `t('key')`直接引用的字面量 key；
 - JS中只以字面量形式出现、且与词典 key同名的字符串（覆盖 `t(cond ? "a" : "b")`等写法）；
 - 动态 key前缀族：`agentEditor.*`、`callReader.*`、`contextReader.*`、`agentIdentity.*`、`agentTasks.*`、`models.*`、`context.*`、`settings.contextHandlers.*`；
 - `i18n.js`中通过 `setText` / `textBindings`绑定、由运行期替换的模板 id（共20处模板静态文案按已覆盖处理）。
2. **未覆盖（859）**：
 - 模板静态文本节点和 `placeholder` / `title` / `aria-label`属性中的中文，且没有对应的 `data-i18n*`且不属于 i18n.js运行期绑定 id；
 - JS源码中字符串或模板字面量里的中文；已排除注释、`*.test.js`、`vendor/`、`i18n.js`中用于把后端中文状态映射到 key的 `runtimeAliases`，以及生成的 `i18n-coverage.js`自身。
3. **统计范围**：主工作台模板 `index.html`与 `frontend/static`运行期 JS。历史外部导入页 `frontend/templates/external_agents.html`（索引标注后端路由未挂载）仍全部硬编码，未计入主工作台覆盖率；旧版 `frontend/static/external-agents.js`已计入 External Agent Hub区域，单列在后续计划中处理。
4. **口径限制**：
 - 模板中的 `<option value="zh-CN">简体中文</option>` / `English`作为语言名称保留原语言，不计为未翻译；
 - JS中用于 `trace` /状态栏的中文也按用户可见文案统计，因此是偏保守的覆盖率；
 - 一个模板字面量内的多段 HTML文案按一个源码字符串计数；
 - 覆盖率不衡量翻译质量，只衡量文案是否接入 i18n词典并可随语言切换。

复现命令：

```bash
python3 scripts/check_i18n_coverage.py #重新生成 frontend/static/i18n-coverage.js
python3 scripts/check_i18n_coverage.py --check #检查词典对齐、缺失 key与生成结果是否过期
```

## 已完成的部分
 - 词典已覆盖523个 key，`zh-CN`与 `en`对齐完整；`scripts/check_i18n_coverage.py --check`当前通过。
- 主工作台的 Agent执行图面板（`agentEditor.*`，124项）、调用/上下文读取弹窗（`callReader.*`56项、`contextReader.*`31项）、连接器工作区（`connectors.*`42项）、输入区与连接器菜单（`composer.*`33项）、会话分栏（`pane.*`10项）、侧栏内联编辑（`sidebarEditor.*`12项）、模型发现（`models.*`11项）等已有完整词典。
- 设置 →语言页面现在显示：
 - 当前语言词典完整度；
 - 当前语言界面文案 i18n覆盖率百分比与进度条；
 - 尚未接入的硬编码文案总数（模板 / JS分项）；
 - 按区域统计的未完成数量；
 - 说明“未接入部分切换 English后仍显示中文”，并指向本文档与 TASK.md。

## 尚未完成明细（按区域）

|区域 |未接入数 |主要文件与数量 |典型未翻译内容 |
|---|---:|---|---|
|会话/工作区外壳控制器 |282 | `controllers/session-pane-controller.js`153；`controllers/app-shell-controller.js`47；`controllers/session-dialogs-controller.js`45；`controllers/agent-state-controller.js`21；`controllers/pane-manager-controller.js`6；`controllers/run-stream-controller.js`5；`components/navigation-panel.js`3；`controllers/run-controller.js`1；`controllers/stream-controller.js`1 |运行状态（待机/运行中/错误/已完成）、Agent选择器、空态与历史加载提示、停止按钮 title、Inspector空态、上下文/任务规划/用量提示、MCP审批与错误提示、会话/工作区操作反馈、分屏与窄屏提示 |
|模板静态文案 |191 | `templates/index.html`191 |笔记编辑器（编辑/预览/标题/placeholder/aria-label）、设置页各分区字段与说明、MCP表单标签/按钮、插件设置页、上下文弹窗标签/空态、External Agent Hub弹窗、侧栏与工具栏 title/aria-label |
|聊天与输入组件 |91 | `slash.js`39；`components/chat-view.js`25；`components/image-composer.js`11；`components/task-plan-view.js`7；`components/trace-view.js`6；`components/file-composer.js`2；`components/slash-palette.js`1 |斜杠指令描述与参数说明、流式生成/工具执行/重试/压缩/失败状态、token与缓存统计、任务计划状态、trace标签、图片/文件附件提示 |
| External Agent Hub |89 | `components/external-agent-hub-view.js`56；`external-agents.js`33 | Hub连接器卡片、健康检查/能力/上下文弹窗、导入表单与反馈、对话框按钮与空态；旧版外部导入页（`external_agents.html`另计，未纳入主指标） |
|插件与 MCP设置台 |82 | `controllers/plugin-mcp-settings-controller.js`82 |插件生命周期说明、manifest校验失败提示、插件设置表单标签与按钮、MCP服务器探测/授权/删除提示、MCP表单字段与状态 |
|笔记与索引设置 |74 | `components/notes-view.js`50；`components/note-index-settings.js`24 |笔记编辑器 HTML模板、范围选项（当前 Agent /全局默认）、空态、搜索与保存提示、Global索引说明与设置按钮 |
|运行时与入口 |49 | `plugins.js`18；`controllers/settings-shell-controller.js`16；`app.js`6；`app-loader.js`2；`runtime/session-api.js`2；`ui/shell.js`2；`controllers/connector-controller.js`1；`runtime/mcp-api.js`1；`runtime/inspector-api.js`1 |插件动态按钮/提示、设置保存失败/上下文提示、主题切换与启动错误、API兜底错误、Shell标签 |
|其他组件与工具 |1 | `components/language-settings.js`1 |原生语言名“简体中文”（语言名称，按设计保留原语言） |
| **合计** | **859** |模板191 + JS668 | |

### 独立外部导入页（未计入主工作台覆盖率）
 - `frontend/static/external-agents.js`：33处硬编码中文（来源检测、会话发现、transcript导入、错误与反馈），已计入 External Agent Hub区域。
- `frontend/templates/external_agents.html`：整页静态中文（标题、步骤、按钮、说明、表单 placeholder、aria-label），当前没有 `data-i18n*`；模板索引标注其历史后端路由未挂载，迁移时应与 Hub弹窗统一处理。

### 未使用词典 key（11项）

`chat.loadEarlier`、`inspector.heading`、`navPanel.label`、`runtime.noMessages`、`runtime.noSession`、`runtime.steerApplied`、`session.bindProject`、`session.projectHint`、`session.recent`、`session.switch`、`session.workspaces`。它们不是缺失翻译，但应在后续清理或重新接入，避免继续维护失效词条。

## 未来开发计划

### 阶段 P1：用户高频界面优先（建议下一轮）

1. 清理 `templates/index.html`中主工作台可见部分：笔记编辑器、设置页各分区、MCP/插件表单、上下文弹窗；新增 key到 `zh-CN.json`与 `en.json`。
2. 清理 `slash.js`（斜杠指令描述/参数）与 `chat-view.js`（流式/工具/重试/压缩/失败状态、token与缓存标签）。
3. 清理 `session-pane-controller.js`中的运行状态、Agent选择器、空态、历史/按钮文案和常见错误提示。
4. 验收：English模式下完成“新建会话 →选择 Agent →发送 →工具/停止/重试 →切换历史/空态”主流程，不出现中文硬编码混用。

### 阶段 P2：外壳、弹窗与动态控件

1. 迁移 `app-shell-controller.js`、`session-dialogs-controller.js`、`pane-manager-controller.js`、`agent-state-controller.js`、`run-stream-controller.js`、`navigation-panel.js`的标签、状态和错误。
2. 迁移 `plugin-mcp-settings-controller.js`、`notes-view.js`、`note-index-settings.js`、`image-composer.js`、`task-plan-view.js`、`trace-view.js`剩余模板字面量与动态反馈。
3. 审核所有 `localeChanged()`：确保动态文案、title、aria-label、空态在切换语言后立即刷新；新代码禁止在 `innerHTML`模板中拼接中文常量。
4. 验收：切换语言后不刷新页面，设置页、会话栏、Inspector、弹窗与提示同步更新；双 pane场景下两个 pane的文案跟随同一 locale。

### 阶段 P3：辅助页面、运行时与长尾

1. 迁移 `external-agent-hub-view.js`、旧版 `external-agents.js`与 `external_agents.html`，统一 External Agent Hub两个入口的文案。
2. 处理 `plugins.js`、`settings-shell-controller.js`、`app.js`、`app-loader.js`、`runtime/*`、`ui/shell.js`等剩余错误/兜底文本；把纯开发者日志与用户可见文案分开，避免误计入或遗漏。
3. 清理11个未使用词典 key；决定保留的补齐接入，废弃的删除。
4. 将 `python3 scripts/check_i18n_coverage.py --check`纳入前端检查；后续每轮至少保证 key对齐、无缺失引用，并以当前37.3%为基线防止覆盖率回退（目标逐步提升至100%）。
5. 验收：`zh-CN`与 `en`词典完整、主工作台与外部导入页切换后无硬编码中文；覆盖率报告与设置页数字一致。

## 维护约定
 - 新增界面文案必须使用 `t("...")`或模板 `data-i18n*`；同一 key必须同时加入 `zh-CN.json`和 `en.json`。
- 修改文案或新增 key后运行 `python3 scripts/check_i18n_coverage.py`更新 `frontend/static/i18n-coverage.js`，并运行 `--check`。
- 动态 key前缀（如 `agentEditor.*`、`callReader.*`）若新增前缀，应同步更新审计脚本的 `DYNAMIC_PREFIXES`，否则会被误报为未覆盖。
- 覆盖率卡片数据来自生成文件，不在运行期扫描源码；因此每次提交涉及文案变更时都应重新生成报告。
