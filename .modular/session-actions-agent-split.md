# 会话操作菜单与 Agent 分屏（2026-12-18）

用户确认：会话行的六项操作收进一个 `…` 按钮，点击后在会话旁弹出菜单；Agent 列表需要直接打开指定 Agent 的分屏视图。

## 边界与契约

- `session-list` 继续拥有会话行展示、菜单和原有操作回调。菜单使用原生 auto popover，在顶层显示，支持外部点击、Esc、键盘和焦点回归；删除保持原有确认流程，运行中移动仍禁用。
- `SessionPane` 继续拥有自己的 Agent 过滤和内容，不更改后端运行或任务派发语义。Agent 行新增独立分屏按钮，点击不先改变来源 pane 的 Agent 选择。
- composition root 传递 `(sessionId, agentId)` 分屏意图；pane manager 的 `openSessionInSecondary(sessionId, {agentId = "all"})` 接收目标，等待会话/Agent 加载后选择 Agent。已有只传 Session 的调用继续打开全部视图。
- pane manager 持有每个 pane 的 Session/Agent 导航持久化。两个 pane 可查看同一 Session 的不同 Agent。刷新恢复各自选择；目标已不存在时回到全部，不触发模型请求。
- 展开侧栏和收缩导航面板均提供 Agent 分屏入口。窄屏禁用分屏并说明原因；不以分屏按钮隐式替换当前视图。

## 依赖验证

保持现有方向：组件 → 回调 → composition root → pane manager → SessionPane；不引入组件反向导入 app，不新增后端接口，不共享 pane 的 Agent 过滤状态。校验结果：PASS。

## 实施与验收

1. 在 `session-list`、CSS 和语言表中实现菜单，保留操作授权及确认。
2. 扩展 pane manager 的目标与恢复流程，接入两个 Agent 选择界面的分屏入口。
3. 更新资源引用版本、最近 INDEX 与 TASK。
4. 使用临时数据 Chromium 验证菜单展开/六项操作/键盘/Esc 保留 Inspector，以及同 Session 不同 Agent 的独立视图、刷新恢复、窄屏禁用。运行前端架构检查；不修改真实会话，不调用模型服务。

## 补充：窗格身份与另一屏查看态（2026-12-18）

用户确认执行：身份信息放在各自窗格顶部，不在搜索框旁增加提示。pane manager 根据两个可见 pane 的 Session/Agent/焦点提供 `getPaneViews()` 快照；SessionPane 只渲染该快照及自己的标题，不能修改另一 pane 的 Agent。选中态仍归活动 pane，另一 pane 在同一 Session 查看某 Agent 时增加淡青虚线及“另一屏”标记；同 Agent 显示“双屏”。点击标记只聚焦对应 pane。跨 Session 不污染当前 Agent 列表，各窗格顶部显示自己的完整身份。关闭分屏或窄屏回退后移除标记。

现有 `onSessionChange` / `onAgentChange` 和新增的显示刷新通知均由 pane manager 收敛，快照不是第二份导航状态。收缩导航消费同一快照。依赖方向不变，验证 PASS。实现范围为 pane manager、SessionPane、composition root/共享导航、语言表、样式及现有浏览器回归。按钮布局使用 pane 内 `data-pane-field` 定位 chat/composer，而非依赖被右屏移除的 ID；回归需验证两个窗格的真实矩形、滚动及独立点击行为。

## 验证结果

- `node scripts/check-frontend-architecture.mjs`：通过。
- `node scripts/check-model-picker.mjs`：通过（包含中英文 key 一致性）。
- `.venv/bin/python scripts/check_dual_pane_browser.py`：临时 Chromium 通过；六项菜单、置顶/取消、Esc 保留 Inspector、工作流/Subagent 分屏、左右 Agent 独立恢复、收缩导航、窄屏禁用及既有缓存/草稿回归均通过，严重控制台错误 0。
- 既有 P3b/P3c 并发与 MCP 浏览器完整验收仍是独立待办；本次通过不代表那些矩阵全部闭环。真实会话仅作只读检查。

补充验收已通过：顶部左右屏/焦点标签、另一屏与双屏 Agent 标记、点击标记只聚焦、跨 Session 与窄屏隔离，以及两个聊天区滚动按钮的真实边界和独立点击行为。严重控制台错误 0；用户验收待完成。
