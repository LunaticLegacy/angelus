# Changelog

本文件记录 Angelus 的面向用户发行说明，采用
[Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 的结构。

## [0.7.2-rc.1] - 2026-12-31

这是 `0.7.2` 的发布候选版。Angelus 与 llmfetcher 独立版本化；本版本要求
`llmfetcher >=0.7.2,<0.8.0`。

### Added

- **界面本地化（模板与脚本）**：会话窗格、状态栏、侧栏、设置、Inspector 各面板、对话框、插件与 MCP 页、Chat/Composer 与启动失败页统一改为取 `i18n.js` 的键；`/slash` 命令目录改为携带 `slash.*` 键，译文交给 slash 面板与 `/help` 表；`scripts/check_i18n_coverage.py` 的审计覆盖全部模板（此前漏掉 `external_agents.html`）并在 `title` / `aria-label` 上强制 `data-i18n`；清掉 17 个无引用的旧键（zh-CN / en 各 1320 条，键集合一致）。
- **任务计划面板重做**：计划区改为「页头 + 嵌套任务卡」的单一投影（原先是一条挂在负偏移上的时间轴，被面板滚动框裁掉）；计划读取跟随当前窗格的 Agent，不再是面板自带的全局 Agent；Agent 侧的计划工具现在能读到任务的 `priority` 与 `estimated_minutes`。
- **上下文块顺序延迟应用**：箭头点击只改本地排列，由「应用」一次写入 profile；保存保留编辑器看不见的来源（插件 skills、notes）并按原相对顺序排在可见行之后；顺序行改由控制台缓存投影提供，只回传来源、大小与标志，不再带整份请求体。
- **插件状态单调修订号**：`PluginManager.revision` 只增不减（load / unload / replace_settings / invoke_panel 递增），供组合上下文的缓存投影判断插件贡献是否变化。
- **工作台改版**：会话外壳换成中性石墨表面、发丝边框与单一钢蓝强调色，颜色只留给运行状态；去掉渐变、发光阴影、脉冲动画、大写眉标、药丸圆角与营销式空状态。

### Changed

- **锁与临界区重构**：新增 `angelus/lock_pool.py`（有界锁池 `LockPool`、引用计数 `PooledLock`、`SharedObjectPool`，未 pin 的条目按 LRU 驱逐，可用 `ANGELUS_LOCK_POOL_LIMIT` 限制）；把 JSON 写入、SQLite 与网络 I/O 移出状态锁；执行尝试新增按 attempt 的生命周期锁并固定 `lifecycle -> attempt -> manifest` 顺序；插件管理器与工具注册表用叶锁串行（`pluginManager -> registry`）；控制台投影与存档导入导出改为锁内取快照、锁外做持久化。新增根 `LOCK_RELATION.md` 与各子系统同名文档。
- **分屏的 Agent 选择**：把目标 Agent 并入会话切换本身——窗格在首帧前就播种 Agent，目标不在本 Session 时回退到聚合视图并重载该视图的对话。
- **检查器页头统一**：plan / agents / trace / usage 与 Notes 面板共用同一套 `inspector-heading` + `inspector-action` 行。
- **前端窗格模块化（第 1–2 步）**：新增 `frontend/static/panes/pane-context.js`（窗格 DOM 作用域、`SHARED_FIELDS`、状态与面包屑写入、`ifActive()` 守卫入口）与 `panes/pane-view-model.js`（6 个纯函数 + `node:test` 单测）；`session-pane-controller.js` 删掉 16 个本地定义并改为解构同名局部变量，调用点未变。
- **llmfetcher**：子模块跟进有界锁池与 P1 正确性修复，并导出图片边界类型、让 provider 工具名走无状态编解码。

### Fixed

- **插件记录合并**：`PluginStore.update()` 改为写锁内读改写——卸载不再用旧记录覆盖期间保存的设置，`replace_settings` 不再在卸载后把 `enabled` 复活。
- **MCP 运行时失效**：按精确的运行时代号解除挂接，不再连带关闭期间新建的同 session 桥。
- **async-task 的 PTY 输入**：输入与中断改为持有 `os.dup` 的 fd 租约，避免 worker 已关闭并回收的描述符号被写到别的任务终端。
- **控制台延迟写**：`transaction()` 把待写落盘放回调用方的回滚作用域，fsync 失败不再绕过内存蓝图回滚与空闲编辑守卫。
- **任务历史捕获**：序号与实时状态读取放进同一个按文件的闸门，先开始后读取的捕获不再被误判为过期。
- **Trace 缓冲**：生产者受硬性 pending 字节上限约束，不再因某个写入者卡在 SQLite 上而按并发生产者数超发。
- **存档导入**：暂存目录建立失败时释放会话导入预留，会话不再在本进程里既导不出也重新导不进。
- **锁池哨兵**：两处锁池改用私有哨兵，合法键 `None` 不再被当成「无可驱逐」而永久停止清理。
- **窗格模块语法**：修复 `renderAgentTopology` 多余大括号导致的整模块 `Illegal return statement`；`check:frontend` 的语法检查改为以 `.mjs` 解析每个浏览器模块（此前按 CommonJS 解析，顶层 `return` 合法，提前闭合的工厂查不出来）。
- **流式渲染**：流式 markdown 改为按节流重解析，SSE 帧按动画帧成批派发（原先每帧重解析整段累积回复，长回复是 O(n²)）；Agent 列表行与检查器拓扑不再每帧 `innerHTML` 重建，Trace 面板节点加封顶，`result` 事件不再重读整份转录。
- **图轮询**：从上次投影的序列号续读，不再每 0.25s 把 checkpoint 文件整个读一遍并从头重放。

### Known issues

- 打开分屏后，**非活动窗格**的 Agent 名册不随实时事件刷新（`scheduleGraphPlanReload` 首行 `if (!isActivePane()) return;`），切到右侧时列表可能与左侧不一致，直到下一个图事件或重新切换。
- 新窗格的 SSE 从 `graph_cursor=0&event_cursor=0` 起，会把当前 attempt 的整本 journal 重放一遍（本机实测最大 20,952 条事件），开分屏后内存显著上升（129MB → 328MB）并重复渲染部分消息；`renderedRoundEvents` 的去重键未由历史加载回填。

### Upgrade notes

- **版本号**：本候选版运行时版本为 `0.7.2rc1`（SemVer `0.7.2-rc.1`，WiX `0.7.2.0`）。
- **前端模块**：新增 `frontend/static/panes/` 目录并加入架构白名单；`session-pane-controller.js` 的 import 版本推进到 `pane-module-1`。
- **持久化格式**：本版本未提升 Trace、上下文、工作区或 Agent schema 版本。
- **锁文档**：新增根 `LOCK_RELATION.md` 与各子系统同名文档，记录锁家族、获取顺序、不变量与已知风险。

## [0.7.1] - 2026-12-26

### Added

- **未完成轮次保留**：强停、模型/工具失败或进程中断时，将未提交轮次的停止阶段、原因、已生成的正文与思考、已收到的工具参数片段以及工具结果状态（已完成、失败、未开始、结果未确认）持久化到 Trace；聊天历史与实时流按同一轮次身份合并为一张终止卡，刷新、重启和双屏查看保持一致，重复终止事件不会重复生成；上下文保存失败会显式显示具体错误。
- **停止后的 Agent 可重新唤起**：单 Agent 强停只结算本次调用，旧调用退出后新的 `invoke` / `revive` 使用独立的局部控制状态并沿用已保存上下文；旧调用的终止记录继续保留。模型轮次失败可按连接器 `max_retries` 做有界自动恢复；显式继续或重新唤起时附带续跑说明，列出停止阶段、已完成操作和待核查项。
- **统一运行时警告**：新增持久化的 `runtime:warning` 事件与 `ExecutionAttempt.warn`；MCP 连接失败、配置无效、重复名称和运行失败等非致命问题通过同一契约进入对话区、状态栏与 Trace，显示本地化标题和详情，且不改变运行或节点状态。
- **MCP / 插件设置控制台**：重做 MCP 与插件设置页，采用统一双栏布局、状态标记、搜索、连接探测和配置编辑；MCP 可选择 Agent 目标与工具，插件面板支持图标和条件字段。
- **`async-task` 后台命令插件**：新增后台命令插件，支持命令参数配置、输出查看、任务列表分页以及 `pipe` / `pty` 交互式 stdin。
- **图片随实时调整与调用发送**：`steer` / `invoke` 可携带经 Session 附件校验的图片引用，写入日志与项目预览；实时调整卡显示图片，活动会话草稿可随图片发送。

### Changed

- **执行恢复与对账**：启动时结合 Trace 校验并收敛非终态执行的 manifest 与 checkpoint；checkpoint 路径限制在 attempt 目录内并校验摘要；事件回调不再阻塞等待 checkpoint 锁，避免与 Console 锁互锁。
- **流式渲染**：按轮次作用域更新工具状态并合并实时渲染，减少临时流更新与跨轮工具状态串扰。
- **工作流与检查器**：保存工作流后刷新空闲执行图与工作台投影；检查器动态标签统一导航路径，并约束窄屏 Agent 列表滚动。
- **MCP 警告路径**：旧 `mcp:warning` 路径已移除，MCP 警告统一走 `runtime:warning`；警告同时保存受限详情，历史 Trace 可恢复本地化标题。
- **依赖**：`llmfetcher` 子模块升级到 v0.7.2，包含实时调整图片引用透传、强停/失败轮次保留、续跑说明与有界模型恢复；依赖范围提升为 `llmfetcher >=0.7.2,<0.8.0`。

### Fixed

- **历史滚动**：修复聚合会话在回合结束刷新历史时，阅读位置不在底部却跳回最顶部的问题；刷新后保留原 `scrollTop`。
- **双栏与发送**：修复双栏工作台的消息发送、设置保存落到错误 pane，发送失败重试后输入草稿状态不正确，以及缓存的图片模块版本不匹配问题。
- **MCP 错误呈现**：MCP 工具失败现在显示具体 `MCPToolError` 原因；修复通用错误覆盖具体错误、MCP 探测与绑定状态提示不准确的问题。
- **终止轮次展示**：错误与保存失败对象按可读文本显示，不再出现 `[object Object]`；已确认工具、未开始工具与结果未确认工具分别展示。
- **界面细节**：修正窄屏 Agent 列表滚动位置、检查器动态标签切换与 MCP 目标选择交互。

### Security

- 会话移动后立即失效项目成员缓存；Global 笔记读写授权、Agent 上下文与工具按当前项目归属实时解析，只写授权不会返回已有 Global 笔记正文。
- 会话归档导入仅限 Angelus 管理目录内的数据库与受限路径，区分内部 gzip 编码与用户 `.gz` 产物并校验摘要，保留用户 JSON 并对齐导出/导入大小限制。

### Upgrade notes

- **未完成轮次**：旧轮次保持原样；未完成轮次仅作为执行历史保存，不向模型发送无法配对的工具调用。显式继续或重新唤起时会附加续跑说明；结果未确认的写操作不会自动重放。
- **持久化格式**：本版本未提升 Trace、上下文、工作区或 Agent schema 版本；继续使用现有 Trace v2 与 schema 配置。
- **llmfetcher**：要求升级为 `llmfetcher >=0.7.2,<0.8.0`；从源码运行或安装时请同步子模块到 v0.7.2。

## [0.7.0] - 2026-12-18

### Added

- **项目组与置顶导航**：新增项目组、Session 唯一归属、导航置顶与排序的持久化（workspace catalog schema v2），项目/会话/置顶写入使用原子事务；支持会话空闲时跨项目移动；新会话默认未归属，旧会话保持未归属且不自动迁移。侧栏新增 56px 收缩态导航栏与共用临时导航面板，支持搜索、范围记忆、焦点返回、Esc 和窄屏布局。
- **双栏工作台与会话操作**：支持将 Session 或指定 Agent 打开到第二窗格；两个窗格独立保存 Session/Agent 选择、顶部显示各自身份，并在同 Session 不同 Agent 时显示“另一屏”/“双屏”标记；窄屏禁用并说明原因。会话行操作收进 `…` 菜单；新建会话、移动会话、新建项目组改为侧栏内联表单，不再使用浮窗。
- **Agent 身份与任务历史**：Agent 身份（origin、created_by、participation）与任务历史（派发者、报告接收方、执行与计划关联）持久化并在工作台展示；新增子 Agent 创建树；`revive_agent`、`wait_for_reports`、任务控制等按调用 Agent 身份校验任务所有权，跨 Agent 操作会被拒绝。
- **执行图编辑与执行投影**：Agents 执行图面板分为“工作流配置”和“执行记录”：支持固定 Agent 与依赖编辑、Mapper/Router、草稿/放弃修改、If-Match 原子保存与并发冲突保护；历史执行记录为只读投影，不把历史状态混入当前工作流配置。
- **模型发现与连接器工作区**：新增远程模型发现、连接器显式探测与模型探测；连接器工作区提供搜索、独立草稿/未保存提示、连接测试和可过滤的模型选择器。
- **上下文、调用与 Trace**：接入 canonical context storage 与压缩恢复；Trace v2 以会话级 SQLite 持久化内容去重块、前缀共享的请求节点、调用/工具/事件和流；新增 Calls/Context/Trace 读取视图，Trace 详情懒加载并支持流式字节范围恢复；新增显式离线工具 `scripts/compact_trace_v1_to_v2.py` 将旧 v1 数据库转换为 Trace v2。
- **Session 导入/导出**：新增原生 `.angelus-session` 归档（ZIP、manifest、SHA-256 校验、凭据脱敏和 SQLite 一致快照），支持导入预览、提交、丢弃、ID 冲突重写和本机工作区隔离；侧栏新增导入对话框和会话导出菜单，下载文件名使用显示名并通过 RFC 5987 传递 UTF-8 文件名。
- **Execution 存储瘦身**：收敛 run-graph checkpoint 触发（首次上下文安全点、结构性/生命周期事件与 200 event/60s 兜底），新快照为紧凑自包含格式并可省略 tasks、由 Trace v2 重建；运行时保留当前与上一代快照，≥64 KiB tool-results 透明 gzip 压缩；新增默认 dry-run 的 `scripts/compact_execution_storage.py` 离线工具。
- **四层笔记与索引策略**：笔记扩展为 Agent / Session / Project / Global 四层；Project 依据会话项目组归属解析，Global 默认拒绝 Agent 访问并需项目组显式授予读写权限。新增全局默认 → 项目组 → Agent 的索引覆盖策略、按 Agent 固定笔记正文，以及所有 Agent pin 目标展示。
- **MCP 审批与合并事件流**：新增 `/events/combined` SSE 复用端点，支持多通道逐游标与历史重放闭合；MCP sampling/elicitation 可在浏览器端审批；新增 `swarm_stop_worker` 控制台工具，用于按 Agent 停止 Worker。
- **本地化与覆盖率报告**：新增 `scripts/check_i18n_coverage.py` 和生成的覆盖率数据；设置 → 语言页面显示词典完整度、界面文案覆盖率与未完成区域；扩充中英文词典，并拆分前端组合根为 app shell、pane manager、session pane、dialogs、settings shell 与 plugin/MCP 控制器。
- **DeepSeek Balance Monitor 示例插件**：新增余额监控工具插件，带敏感 API Key 输入面板、余额查询、低余额阈值与刷新周期设置；API Key 仅保存在插件私有目录。

### Changed

- **项目边界隔离**：会话记忆、附件/产物搜索与取用、handoff 与跨会话访问强制校验同一项目组边界；隐式搜索只返回同项目授权内容，产物路径限制在 Session 拥有根目录。
- **Trace 存储**：Trace v2 使用会话级 SQLite、内容哈希去重块、前缀共享的 `request_nodes`、短标量 metadata、事件 fingerprint 列和流合并；运行时仅接受 schema `user_version=2`，显式拒绝 v1，旧数据需通过离线转换工具处理。
- **任务与运行流**：统一活动运行 SSE 生命周期；执行图 materialization 保留当前运行的显式连接器选择，修复缓存角色空图与失败后重建状态；任务/报告从持久执行事实投影。
- **工作台与交互**：Connector、Agent 与 Context 工作台重设计；Agent 选择移入可搜索的 Session 导航；Composer、笔记与模型选择器更新；Escape 关闭覆盖层时保留 Inspector；侧栏折叠按钮改为无边框图标；笔记预览对话框布局收敛。
- **依赖与文档**：`llmfetcher` 子模块升级到 v0.7.1，包含模型发现、持久上下文压缩、按作用域任务所有权、活动 Session 空闲 Agent 唤醒、Anthropic 续写消息与纯空白工具参数片段修正、Trace 事件消息字符串化和纯图片上下文保留；README 重写为双语版本并移除过期 QQ 群二维码，架构索引、设计记录与 Agent 工作流教程同步更新。

### Fixed

- **任务所有权**：修复任务控制与 `revive_agent`/`wait_for_reports` 未校验调用 Agent 身份的问题，跨 Agent 的任务操作现在会被拒绝；任务报告与任务历史在重启后正确恢复。
- **Trace 与会话**：修复执行图中 Agent 失败事件未被持久化覆盖的问题；修复流式 Trace 字节范围恢复与详情懒加载；保留显式连接器，避免图重建后连接器配置丢失。
- **多 Agent 与运行流**：修复活动 Session 内空闲 Agent 无法被 live invoke 唤醒的问题；修复运行开始后聊天区未保持最新消息的问题；统一活动运行流生命周期，避免运行结束后的流状态与重连游标不一致。
- **笔记与界面**：修复笔记预览对话框溢出；补全所有 Agent 的 pin 目标显示；修复 Escape 关闭 overlay 时误关闭 Inspector；修复侧栏与窄屏布局问题。
- **图像输入**：补强纯图片输入回合的上下文保留、Trace 持久化及 OpenAI payload 行为。

### Security

- 项目组边界阻止跨项目的会话记忆、附件/产物与 handoff 访问；Global 笔记默认拒绝 Agent 访问，需项目组显式授予 `global_notes_read` / `global_notes_write`，撤销读授权后已固定的 Global 正文不再注入。
- 任务与 Worker 控制按调用 Agent 身份校验所有权，拒绝跨 Agent 的停止/复活/等待操作。
- MCP sampling/elicitation 必须经浏览器端显式审批；连接器与 MCP 的敏感凭据保持本机受保护存储，MCP 密钥与公开元数据分离且以受限权限保存。

### Upgrade notes

- **Trace v2**：运行时使用会话级 `trace.sqlite3` 的 v2 schema（`PRAGMA user_version = 2`），不读取或自动迁移 v1；旧 v1 Session 需先用 `scripts/compact_trace_v1_to_v2.py` 显式转换。已有 execution 可用 `scripts/compact_execution_storage.py` 离线收敛，默认 dry-run，写入前需显式传 `--apply`。
- **Projects 与 Notes**：workspace catalog 升级到 schema v2，旧会话保持未归属；项目组笔记按项目组 ID 解析，旧笔记数据不自动迁移或合并；Global 笔记默认对 Agent 关闭。
- **Agent 语义**：Agent 身份与任务历史/运行图快照使用 schema_version 2；旧记录缺失的来源字段显示为“未知”，不做自动迁移或推断。
- **任务所有权**：跨 Agent 的任务/Worker 控制现在会被拒绝；调用方需使用实际派发者、所属 Agent 或 Coordinator 身份。
- **llmfetcher**：要求升级为 `llmfetcher >=0.7.1,<0.8.0`；从源码运行请同步子模块到 v0.7.1。

## [0.6.1] - 2026-11-05

### Added

- **持久笔记**：新增 Session 与项目目录（Project）两层的 SQLite 笔记，支持乐观 revision 冲突检查、`/api/sessions/{id}/notes` CRUD、Agent 工具（`note_list`、`note_search`、`note_read`、`note_create`、`note_update`、`note_delete`）、活动笔记自动注入上下文，以及工作台 Notes 浏览/编辑/Markdown 预览。
- **工作区文件工具**：新增目录列表、读取、搜索、写入等受限文件工具，路径强制限定在会话绑定的项目目录内，结果按大小/行数/字符数截断。
- **上下文 Composer 与来源感知**：新增模块化 Context Provider 注册与 Context Composer，汇总工作区、笔记、知识库等上下文块；请求预览显示上下文来源；知识库支持按 Agent 固定文档并注入上下文；接入 Sage/Graph 上下文并注册 GraphContext 工具。
- **Session memory API**：新增 memory capabilities、artifacts 列表、handoff 列表/读取/创建等 HTTP 端点。
- **计划与控制台 API**：支持任务计划整体替换、任务状态更新、按执行查询事件分页、Steer 历史查询；事件流区分持久事件与临时增量游标。
- **执行记录与恢复**：新增流式增量 `TraceBuffer` 合并落盘、日志尾部按页读取，以及启动时对非终态 attempt 的中断对账。
- **文件附件**：Composer 支持通用文件附件选择、预览与发送（单文件 20 MB 上限），文件作为 Session artifact 上传并在消息中写入附件引用。

### Changed

- **连接器成为运行端点唯一所有者**：运行配置（run profile）只保留 `connector_id`；provider、model、API URL 统一由保存的连接器记录提供；编辑连接器会标记未保存状态；Session 的默认连接器单独持久化。
- **前端运行时重构**：工作台拆分为 runtime API、controllers、components 与 ui；新增可重试的启动加载器；Notes 视图、文件/图片 Composer 与会话控制接入；移除旧的单体脚本与过期的 graph/compaction 控件。
- **分发与静态资源**：前端资源随 Python 分发包安装；ES module 使用 JavaScript MIME type，并更新模块版本参数、编码与缓存策略，修复工作台启动问题。
- **Graph/Sage 上下文**：图检索默认改为每轮运行；恢复 Sage 上下文投影并修正 GraphContext 消息顺序。
- **依赖**：`llmfetcher` 要求升级为 `>=0.6.0,<0.7.0`；线性上下文修正已回答用户消息的块顺序，避免后续轮次重复追加旧指令。

### Fixed

- **执行等待与停止**：`SessionExecutor.wait()` 在阻塞等待前释放锁，避免 worker 与等待线程互锁导致超时；`ExecutionAttempt` 在 manifest 写入失败时也保证设置 `_done`，防止等待永久挂起。
- **会话恢复与投影**：修复会话恢复中的检查点/上下文版本 SQL 绑定与写入问题；统一图快照的 `parent_id`/`origin` 字段并补齐空图节点，避免恢复后组织或上下文读取异常；事件流调整为先推送临时增量、再发送持久事实，避免已结束的流式卡片被后续 delta 重新打开。
- **界面与路由**：修复最近会话行的状态字段、文件夹路由和状态探测；修复前端模块引导缓存、编码与 MIME 类型问题（包括 Windows 下 `.mjs` 被当作 `text/plain`）。
- **上下文与工具**：修复图记忆在请求预览中的展示。

### Security

- 连接器记录同时决定 provider、model 与 API URL，避免运行配置指向一个连接器却把其 API Key 发送到另一个端点。
- 工作区文件工具执行目录包含检查与大小限制，路径限制在会话绑定的项目目录内。

### Upgrade notes

- **运行配置**：旧运行配置中的 `provider`、`model`、`api_url` 字段会在读取时忽略、下次保存时移除；请先保存连接器，并在会话中选择该连接器后再运行。
- **依赖**：`llmfetcher >=0.6.0,<0.7.0`；从源码运行或安装时请同步 `llmfetcher` 子模块。

## [0.6.0] - 2026-10-10

### Changed

- “跨对话记忆”工具组获得面向用户的名称与说明：`search_session_memory`（搜索记忆）、`read_session_memory`（读取记忆）、`search_session_artifacts`（搜索附件）、`open_session_artifact`（取用附件）、`create_session_handoff`（创建交接）、`read_session_handoff`（读取交接）现在各自带有独立的标题与用途说明，取代此前共用的通用描述。

## [0.5.0-rc.1] - 2026-09-02

### Fixed

- 修正 SIGINT 竞态回归测试：当工作线程在强制停止请求后立即退出时，测试现在
  校验持久化的停止请求事实，并接受合法的即时 `STOPPED` 终态。

## [0.5.0-rc.0] - 2026-09-02

这是 `0.5.0` 的发布候选版。Angelus 与 llmfetcher 独立版本化；本版本要求
`llmfetcher >=0.4.0,<0.5.0`。

### Added

- Session 作为唯一运行时所有者的控制台 API：任务计划、Agent 图、Trace、用量
  与上下文图均可在重启后恢复。
- 统一的工具注册、权限和 Provider 物化链路；Agent 按有效 Session 策略获得
  当前可用工具。
- 声明式插件功能面板和类型化非敏感插件设置。面板 action 由宿主调用并安全地
  返回文本结果。
- External Agent Hub 的发现、协议适配与外部上下文交换基础设施。
- GZCTF v1 插件迁移：11 个命名空间 Agent 工具、私有 Cookie/下载/批处理状态，
  以及一次性密码登录面板。

### Changed

- 执行、事件流、停止控制、图编辑和右侧控制台统一以 `session_id` 为身份；移除
  workspace-run 兼容执行路径。
- 上下文恢复支持按页读取最近记录，避免恢复窗口时全量读写。
- LLM 输出使用流式 Markdown 渲染，并且只在阅读位置仍处于底部时自动跟随滚动。
- 插件入口以受控 Provider 发布工具；相对模块导入会在插件卸载时一并清理。

### Security

- 密码等敏感字段禁止进入插件持久化设置。声明式面板仅可通过
  `sensitive: true` 与 `format: "password"` 接收一次性密码，且不允许默认值。
- GZCTF Cookie、附件和自动化运行数据均保存在 Angelus 插件私有状态目录，插件
  源码目录不再承载运行时凭据。

### Upgrade notes

- 旧 GZCTF 插件需要在设置中重新扫描并重新加载。保存 `base_url` 与 `username`
  后，再通过“登录 GZCTF”面板建立 Cookie 会话；密码不会迁移或保存。
- 旧的插件 manifest 字段 `entry_type`、`tools`、`commands` 和
  `settings_actions` 不再被 v1 运行时接受，应迁移为 Provider、
  `settings_schema` 与 `frontend.panels`。

[0.5.0-rc.0]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.5.0-rc.0
[0.5.0-rc.1]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.5.0-rc.1
[0.6.0]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.6.0
[0.6.1]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.6.1
[0.7.0]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.7.0
[0.7.1]: https://github.com/LunaticLegacy/Angelus/releases/tag/v0.7.1
