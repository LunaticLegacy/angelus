# Angelus 任务

本文只保留尚未完成、部分完成、待验收及明确暂缓的任务。已全部完成的条目移除，历史实现与验证记录可查 Git、专项设计及审查文档。`[ ]` 表示该条目仍需处理；完成代码不自动代表通过用户验收。讨论建议不自动视为已确认需求，排序不代表立即实施授权。取消的需求保留取消原因，避免重新安排。

## 架构审查后续（2026-12-23）

见[审查报告](.modular/architecture-review-20261223.md)和[隔离实验](.modular/architecture-probes-20261223.md)。按下列顺序推进，验收条件见对应编号。

- [ ] P0 AR-01 修复重启对账，覆盖四种终态、二次中断与坏会话隔离。
- [ ] P0 AR-02 保证首次安全恢复点不因锁竞争丢失，验证尾部重放。
- [ ] P0 AR-03 缩小历史投影共享锁，验证慢会话不阻塞其他会话打开。
- [ ] P1 AR-04/05 隔离停止回调，测试派发、回报、回滚与取消交错。
- [ ] P1 AR-06 统一项目移动与执行准入，活动时间改为字段级更新。
- [ ] P1 AR-07 验证插件和 MCP 慢回调隔离及活跃调用清理。
- [ ] P1 AR-08/09 固定回放执行身份，验证游标单调、切换和加载失败反馈。
- [ ] P2 AR-10 校验模块依赖和前端缓存版本传播。

## Subagent 派发与检查点并发卡死（2026-12-23）

- [ ] 重启后验收 saturn-reviewer 打开、Subagent 派发及并发检查点。已在临时会话复现 Console / checkpoint_lock 锁顺序反转，改为事件落盘后非阻塞竞争快照锁；43 项回归及 7 个 subtest 通过。真实数据未改写，未自动续跑。见[修复记录](.modular/checkpoint-concurrency-fix.md)。

## Inspector 动态页签与 Agents 滚动（2026-12-23）

- [ ] 用户验收右栏收起时点击插件页签展开，以及 Agents 标题/说明/执行图入口固定、仅卡片列表滚动。已统一导航监听、限制滚动范围，临时动态页签和 40 卡片浏览器回归通过。见[修复记录](.modular/inspector-navigation-scroll-fix.md)。

## MCP / 插件设置页重做（2026-12-23）

- [ ] 用户验收插件长设置表单滚动：字段区独立滚动、标题/标签/保存栏固定。21 字段临时 Chromium 检查及设置保存/窄屏回归通过。

- [ ] 用户验收窄列表/宽详情、MCP 连接与会话授权独立保存、插件设置与信息/权限子页、高级配置折叠及窄屏返回。临时 Chromium 验证保存隔离、捕获会话、子页草稿、插件设置和搜索，控制台无严重错误；前端架构及 i18n 检查通过。见[设计与验证](.modular/settings-integrations-redesign.md)。

## Trace 文件头覆盖来源（2026-12-18）

- [ ] 追查 angelus-dogfood-v2 的 trace.sqlite3 文件头偏移 5～28 被覆盖的来源，区分应用、依赖及其他进程写入。用户停服并授权后已备份原库、恢复 24 字节并完成全部内容校验；Agent 投影返回 13 个 Agent。数据恢复不代表根因闭环，不自动重跑失败的收费请求。见[恢复记录](.modular/trace-recovery-20261218.md)。

## Execution 存储瘦身（P1–P3 已实现，待用户验收）

- [x] 收敛 run-graph checkpoint 触发并由运行时保留当前+上一代；快照改为紧凑自包含格式，省略重复 tasks 并由 Trace v2 重建；tool-results ≥64 KiB 透明 gzip 压缩，Session memory/归档兼容；新增默认 dry-run 的 `scripts/compact_execution_storage.py`。定向回归通过，真实 Session 未自动迁移。见[设计与实施记录](.modular/execution-storage-slimming-design.md)。
- [ ] 用户验收 projection/recovery/任务 API 与归档读取行为，并决定是否对真实 Session 执行离线清理（`--apply` 需明确授权）。

## Session 原生导入/导出（2026-12-18）

- [x] 实现 Angelus 原生 `.angelus-session` 归档导出、预览、导入与丢弃：SQLite backup 快照、manifest 校验和、凭据字段脱敏、ZIP 路径/符号链接/加密/超限校验、ID 冲突引用与 run-graph 哈希链重写、失败回滚；接入侧栏导入入口、Session 菜单导出与预览对话框。临时数据回归（12 项）与真实 Chromium 验收通过，未修改真实会话。
- [ ] 用户验收导入/导出入口、预览摘要与冲突提示、运行中导出拒绝反馈、取消/Escape 丢弃暂存，以及窄屏对话框体验。见[设计与验证](docs/plans/2026-12-18-session-archive.md)。

## 前端 i18n覆盖率审计与设置页显示（2026-12-18）

- [x] 完成主工作台 i18n覆盖率审计：新增 `scripts/check_i18n_coverage.py`与生成报告 `frontend/static/i18n-coverage.js`；当前覆盖率 **37.3%**（512/1371条界面文案），词典 zh-CN/en均为523/523（100%），无缺失 key或空值；未接入硬编码859处（模板191、JS668）。详细说明见 [i18n覆盖率审计与后续计划](.modular/i18n-coverage-audit.md)。
- [x] 设置 →语言页面新增覆盖率卡片：显示当前语言词典完整度、界面文案 i18n覆盖率及进度条、未完成总数与按区域明细，并说明未接入部分切换 English后仍显示中文。
- [ ] 用户验收设置 →语言页面的覆盖率卡片（中文/English切换、设置对话框滚动与窄屏布局、显示数字与生成报告一致）。
- [ ] 按[计划](.modular/i18n-coverage-audit.md)迁移剩余硬编码文案（当前859处：模板191、JS668）。
 - [ ] P1：主工作台模板（设置页、笔记编辑器、MCP/插件表单、上下文弹窗）、`slash.js`、`chat-view`/输入/任务/trace组件、`session-pane-controller`高频状态与空态。
 - [ ] P2：外壳/对话框/动态控件（`app-shell-controller`、`session-dialogs-controller`、`pane-manager-controller`、`agent-state-controller`、run/stream controllers、navigation-panel）、`plugin-mcp-settings-controller`、笔记/索引设置。
 - [ ] P3：External Agent Hub双入口（含旧版 `external_agents.html`）、`plugins.js`/`settings-shell-controller`/runtime兜底错误、11个未使用词典 key清理。
 - [ ] 将 `python3 scripts/check_i18n_coverage.py --check`纳入前端检查，并以当前37.3%为基线防止覆盖率回退。

## 侧栏内联新建与移动（2026-12-18）

- [ ] 用户验收新建会话、新建项目组、移动会话三个侧栏内联表单：已移除相应浮窗，支持同位反馈、错误保留、防重复提交、Esc 取消及临时展开后恢复收缩。目录取消保留输入，移动目标固定到打开时的会话。临时 Chromium 创建/移动/故障/导航回归及分屏回归通过。见[设计与验证](.modular/sidebar-inline-editors.md)。

## 会话操作菜单与 Agent 分屏（2026-12-18）

- [x] 用户验收窗格顶部左右屏/当前操作标识、侧栏另一屏与双屏查看态，以及右屏滚动到底部按钮定位。已实现，临时 Chromium 验证焦点切换、跨会话/窄屏隔离、刷新恢复及两屏按钮真实位置与独立滚动，控制台无严重错误。

- [x] 用户验收会话旁的 `…` 菜单：六项操作折叠，键盘/焦点及 Esc 保留 Inspector，置顶与取消置顶通过临时 Chromium 回归。
- [x] 用户验收工作流 Agent/Subagent 分屏：展开及收缩导航均有独立入口，右侧定位指定 Session/Agent，左侧视图保持，刷新恢复各自选择；窄屏禁用并说明原因。仅修改前端，未调用模型或修改真实会话。见[设计与验收](.modular/session-actions-agent-split.md)。

## 前端刷新启动修复（2026-12-17）

- [ ] 用户验收刷新后的会话列表和内容区：已补齐项目渲染的 `statusFor` 回调传递，启动错误显示在状态栏及控制台；同步更新 API/控制器/CSS/图标缓存版本并修正重命名图标路径。临时 Chromium 回归覆盖旧 API 缓存、双 pane 刷新恢复及窄屏，控制台无严重错误；真实会话未修改。另已修复旧 `file-composer.js` 缓存缺少 `setSession` 的启动故障，更新 pane 附件/组件/运行传输依赖版本；浏览器回归保留旧组件缓存并验证附件草稿隔离。

## 新会话首次运行冒烟（2026-12-17）

- [x] 验收 angelus-dogfood-v2 的首次运行及失败后重试：修复 per-run connector 在运行图构建时丢失、失败后指纹缓存保留空图的问题；新增临时 HTTP 冒烟，覆盖 coordinator / 全部选择，不自动重跑真实模型请求。见[修复记录](.modular/session-materialization-fix.md)。

## 当前修复（2026-12-16）

- [ ] 修复工作台中英文混用：补齐输入区、连接器菜单及空会话提示的翻译；语言切换后更新动态控件。完成代码修改，待浏览器验收。
    - [ ] 部分地区尚未具有 i18n，需要做未来进一步补齐。

## 已取消：旧会话兼容

用户于 2026-12-16 决定不再支持旧会话，不再安排旧上下文迁移、迁移脚本升级或多版本兼容。现有会话数据及备份保留。

## Agent 执行图专用操作面板（2026-12-16）

已确认方向：为整个 Agent 执行图设计独立操作面板。将 Agents 侧栏中现有的图编辑工具栏（`＋ Agent`、`＋ 连接`、`－ Agent`、`－ 连接`、`Mapper`、`Router`，即用户截图 2）移除，并在原位置替换为专用面板入口。已根据[首版设计](.modular/agent-workspace-design.md)接入真实面板和整图保存接口；侧栏工具栏已替换为面板入口，待用户验收。[独立交互原型](docs/redesign/mockups/agent-workspace.html)保留为设计参考。

- [ ] 用户验收真实 Agent 执行图面板。
    - [ ] 验收无依赖连线的普通工作流 Agent 单独位于右侧；已调整布局，Subagent 不按此规则移动，不新增执行依赖。
    - [ ] 用户验收创建关系树：已按显式 `created_by` 将 Subagent 排在创建者下方并连线，支持嵌套；未知创建者不推断，创建线只读且不增加依赖。

完成条件：执行图面板正确显示 Subagent 创建关系，同时保留工作流依赖、任务派发与报告流向各自的语义。

## 摘要与压缩历史存储 schema（2026-12-16）

- [ ] 用户验收新格式上下文及压缩记录。现有文件未自动转换，旧格式迁移与 Sage 分支适配保持本轮范围之外。
    - [ ] 修复再次进入会话后，摘要块未在合适位置渲染的问题。
- [ ] 历史压缩 UI 的具体交互另行设计；当前“压缩输入”仍为未来请求预览。

## 用量统计：Anthropic handler 定向修正（2026-12-16）

- [ ] `Reasoning` 现在一直是 0，需要检查 Anthropic SDK 的实现方式。

[缓存统计 IR v2 设计](.modular/cache-accounting-design.md)保留为参考，暂缓实施；本轮不新增缓存写入字段或重构下游聚合/持久化。已有用量记录不自动重算，不安排旧会话迁移。

## Agent / Subagent 语义及执行图交互

跨层主体实现与用户验收已有记录；本节保留尚未单独确认完成的关系展示及交互事项，阶段性缺口见下方 AS 清单。

- [ ] 分别展示依赖、任务归属 task_id、汇报对象 reply_to；创建者需独立记录，不能由 reply_to 或依赖边推断。
- [ ] 完整表达后端路由节点、实际路由选择、多次派发/转派及任务/计划关联；与既有依赖 DAG 分层展示。
- [ ] 用户验收选中后删除节点的实际操作体验。
- [ ] 用户验收当前身份/关系 UI 的展示与操作。

## 会话栏内选择 Agent（2026-12-16）

- [x] 用户验收会话栏内的 Agent 选择交互。
- [x] 用户验收搜索与 Subagent 独立滚动布局。

## Agent / Subagent 跨层语义重构（AS，2026-12-16）

主体实现及接手后的集成验收已完成；以下仅保留原清单中尚未确认完成的细项，保留 AS 编号便于追踪，不因主体通过验收就自动清除完整故障矩阵等缺口。

交接入口：[Angelus 协调者系统提示词及启动任务](docs/agent-semantics-system-prompt.md)。后续工作沿用既定语义契约；不自动调用收费 API。

目标：Agent 实体、工作流定义、执行参与及任务委派分别建模；创建来源、创建者、派发者和报告接收方各自有明确来源。前端消费后端契约，不再通过 `dynamic`、`parent_id`、`task_id` 拼凑完整身份。Subagent 是 Agent 在委派任务中的参与方式；既定语义见 [契约文档](docs/agent-semantics-design.md)。

已发现的核查入口：`llmfetcher/swarm_module/execution_graph/graph.py` 的 `view_snapshot` / `dispatch_task` / `redispatch_task`；`angelus/modules/run_graph_module/reducer.py` 的 origin/parent 投影；`swarm_graph_service.dispatch_agent` 持久化 Worker 的路径；`session_service.rebuild_swarm`；`projection_service/service.py` 的 agents；前端 `components/agent-identity.js`。这些是当前证据入口，实施者须重新核对实时源码。

### AS-00：建立工作树与行为基线

- [x] 用临时数据和假模型记录现有普通 DAG、动态新增、委派、复用、直接向 Agent 发消息及重启后的行为；列出实际运行路径和未挂载代码。

### AS-01：锁定语义、状态机和契约（依赖 AS-00）

- [x] 设计定义/事件/运行快照/API schema 版本、JSON 样例、错误响应和中断状态机；来源事实缺失返回 unknown，不能伪造历史事实。

### AS-02：llmfetcher 调度与任务事实（依赖 AS-01）

- [x] 完整保留任务包输入、结构化报告、等待、复用、直接对话和停止语义；普通 DAG 的 Mapper/Router 与任务派发不互相冒充。

### AS-03：Angelus 定义与持久化（依赖 AS-02）

- [x] 测试创建/派发/保存失败、跨执行复用及重启重放。完成条件：创建来源与任务历史不会因保存、重建或状态事件覆盖而改变含义。派发失败回滚与重启恢复已有定向测试，创建失败/跨执行复用/完整保存失败矩阵待补。

### AS-04：投影与 API 契约（依赖 AS-03）

- [ ] 明确当前执行与指定历史执行的身份/关系范围；历史视图不能混入当前工作流修改，静态配置不能冒充历史执行事实。
- [ ] 契约/重放测试覆盖刷新、重启、重复或迟到事件、再派发后查看旧任务，确保实时与持久化投影一致。已覆盖迟到事件、再派发旧任务和历史分页；刷新/重启一致性待补。

### AS-05：前端身份、导航与执行图（依赖 AS-04）

- [ ] 真实浏览器验收少量/大量 Agent、搜索、分组、切换执行、复用前后、空/未知/错误及过期响应。

### AS-06：跨层集成与故障验收（依赖 AS-02～AS-05）

- [ ] 普通 DAG：前驱输入/Mapper/Router 行为不变；运行时新增但未派发的节点来源正确。
- [ ] 委派：创建者/派发者/报告接收方不同，嵌套任务按既定策略处理；结构化报告交付对象正确。
- [ ] 复用：同一 Agent 两次任务可分别检查，旧报告不会关闭新任务；直接发消息不会重放已完成任务。
- [ ] 恢复：刷新浏览器、结束后重启、执行中断后重启，身份与任务关系一致且不产生隐式执行。
- [ ] 失败：派发/落盘/报告失败及无效目标有明确结果；回滚、幂等和并发行为符合契约。
- [ ] 使用临时目录、假模型/传输与真实浏览器验证；记录命令、通过/失败/跳过及原因。真实原厂 API 冒烟属于可选独立步骤，未经用户明确授权不发收费测试请求。

已完成的回归见 `tests/test_agent_semantics.py`、`tests/test_agent_semantics_invariants.py` 和浏览器验收脚本；本节保留尚未逐项闭环的完整矩阵要求。

### AS-07：文档、提交与交接（依赖 AS-06）

- [ ] 更新 TASK、各层最近 INDEX、schema/接口/状态机说明及可实际操作的工作流/委派教程，删除或标注失效推断说明。
- [ ] 按 llmfetcher、Angelus 持久化/API、前端、文档等可审查类别准备提交；实际提交须符合用户当轮授权，子模块引用必须对应可取得的提交。
- [ ] 提供修改清单、测试证据、剩余风险、升级/回退限制和验收步骤；代码完成与用户验收分别打勾。

范围约束：旧会话兼容仍已取消；不修改真实会话、密钥和用户运行实例。

## 2026-12-17 进度审查及单 Agent 停止 Issue

- [ ] 用户验收选中特定 Agent 后的普通/强制停止。当前已修正可复现的终态分类问题；实际报告若是按钮禁用或 Agent 持续执行，仍需根据具体表现继续定位。

## 2026-12-17 工作树收尾

- [x] 真实浏览器验收 AS-05/AS-06 场景；补齐创建失败/跨执行复用/完整重启矩阵；更新剩余 INDEX/教程并准备可审查提交。

## Trace 存储重做（2026-12-17）

已确认取消旧 trace schema 兼容。[新版设计](.modular/trace-storage-schema-design.md)及[十一表 DDL](.modular/trace-storage-schema.sql)已形成，运行时已接入并完成本地回归；真实会话未改动。

- [x] 完成 Trace v1 用户验收：新执行、多 Agent、重试/停止、刷新恢复、请求复制和调用面板。自动回归、空间基准、trace_buffer/trace_ingest 类型注解及 docstring 已完成。
- [x] 完成 Trace v2 设计与实现：前缀共享 `request_nodes`、短标量 metadata、`events.fingerprint` 列及 schema 清理；仅新库生效、`user_version=2`，显式拒绝 v1。使用临时目录通过定向回归、相关回归和合成基准；真实会话未改动，未提交。
    - [ ] 用户验收 Trace v2（[设计稿](.modular/trace-storage-v2-design.md)）及 worktree 提交；真实会话副本空间收益待独立验证。
- [ ] 但当前 Trace 占用磁盘空间仍旧极大，需要进一步设计。

## Projects（项目组）/ Pinned（置顶）与侧栏重做（2026-12-17）

用户已确认[专项计划](.modular/projects-pinned-navigation-design.md)。项目组是会话归属与数据访问边界；置顶是项目组/会话的导航引用，和“固定给 Agent”的笔记注入分开。PP-01～PP-06已实施，PP-07待做；仅使用临时数据验证，未迁移真实会话。

- [x] PP-01：设计项目组/会话归属/导航置顶的 schema 与事务契约；明确新会话未分组、已有会话初始归属及工作目录语义，完成架构验证。
- [x] PP-02：后端持久化项目元信息与唯一会话归属；原子创建、归档及删除约束，拒绝运行中跨项目移动。
- [x] PP-03：统一项目隔离校验，覆盖历史检索、附件取用、handoff、上下文交换、Agent 工具与索引注入；旧 grants 不能绕过项目边界。
- [x] PP-04：新增 Project 笔记，形成 Agent/Session/Project/Global 四层；分别控制资源访问、索引注入和正文固定，明确 Global 公共库的显式授权。
- [x] PP-05：实现项目树、分组搜索、项目/会话置顶及排序；跨项目选择原子切换，保留只在当前会话展示 Agent 的规则。
- [x] PP-06：将收缩态重做为约 56px 纵向导航栏，共用临时导航面板；补齐新建/置顶/项目/会话/Agent 入口、焦点与 Esc、窄屏及禁用原因。（已实施并通过临时数据 Chromium 验收，待用户验收）
- [x] PP-07：回归项目隔离与故障矩阵、临时数据浏览器验收、INDEX/教程，完成用户验收。

本计划不提供操作系统级文件沙箱；如要求 Shell 无法访问其他项目磁盘目录，另行设计。现有 context、trace、笔记和会话目录不随计划落盘自动迁移或删除。

## 前端模块缓存热修复（2026-12-17）

- [x] 验收普通刷新后前端可启动：moveSessionProject 已存在，但 workspace-controller 引用了旧缓存的无版本 session-api.js。已统一 app/controller 的 API 模块版本，更新控制器及 loader 入口版本；预热旧模块缓存的真实浏览器回归通过，含项目归属移动及刷新持久化。
