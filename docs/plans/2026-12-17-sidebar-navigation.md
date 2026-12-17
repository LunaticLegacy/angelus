# 56px收缩态导航栏与共用临时导航面板（PP-06）设计与验证记录

状态：已实现并通过临时数据 Chromium 验收；用户验收待完成。对应 TASK 的 PP-06，以及 `projects-pinned-navigation-design.md` 的收缩态栏与临时导航面板要求。

## 目标与约束

-收缩态侧栏保持为约56px的导航栏，只保留纵向入口（窄屏为横向入口），展开态原有侧栏内容与布局不变。
-置顶、项目组、会话、Agent视图共用同一个临时导航面板；面板覆盖主内容区，不改变 `main.main-panel`的几何位置。
-面板不改变 canonical workspace状态；项目组、会话、Agent选择都委托既有状态所有权与切换逻辑。
-收缩状态保存在 `localStorage`的 `angelus.sidebarCollapsed`；打开/关闭临时面板不改变收缩状态。
-临时面板拥有最上层 Escape：打开面板时 Escape关闭面板并恢复触发按钮焦点，不关闭后方 Inspector；原生 dialog仍由 dialog自己处理取消。
-没有当前会话时 Agent入口禁用，并向 title、aria-label与 `disabledReason`暴露同一原因。
-窄屏时侧栏变为56px横向栏，面板成为近全宽浮层，并锁定 body滚动。

## 行为契约

- `#sidebar-rail`按顺序提供：折叠/展开按钮、新建会话、置顶、项目组、会话、Agent、External Agent Hub、设置、主题。
-折叠状态下隐藏 `.brand`、`.side-block`、`.side-footer`；每个 rail按钮保持40×40，焦点显示 tooltip；鼠标悬停不扩张侧栏。
-临时面板 `#navigation-panel`在桌面位于左侧56px，宽280–320px；打开时聚焦搜索框，保留各视图的查询与滚动位置，关闭后焦点返回触发 rail按钮。
-置顶视图呈现置顶会话与置顶项目组；项目视图可切换当前项目组；会话视图默认当前项目组并支持“当前项目/全部项目”范围；Agent视图先展示 All、Coordinator，再展示角色分组。
-新建会话、设置等 rail操作会先关闭面板再打开对应浮层；关闭浮层后面板保持关闭，侧栏保持收缩。
-窄屏（≤700px）面板定位为 `left:8px; top:64px; right:8px`，打开时 body带 `navigation-panel-open`且 overflow隐藏；Escape关闭后移除。

## 主要变更文件

-前端展示与状态：
 - `frontend/templates/index.html`：收缩导航 rail、临时面板与遮罩挂载；恢复折叠侧栏结构所需入口。
 - `frontend/static/app.css`：PP-0656px rail、临时面板、窄屏横向 rail与面板样式。
 - `frontend/static/components/navigation-panel.js`：共用临时面板的四个视图、搜索、范围、滚动记忆、焦点归还、Escape所有权与禁用原因。
 - `frontend/static/ui/shell.js`：折叠状态持久化、toggle图标/标签、rail tooltip、Inspector Escape在面板打开时退让。
 - `frontend/static/ui/icons.js`：新增 `star`、`expand`、`folder`、`sessions`、`move`图标；`hydrateIcons(root)`包含 root自身，确保 `setIcon`换图标后仍保留字形。
 - `frontend/static/app.js`、`frontend/static/app-loader.js`、`frontend/static/plugins.js`、`frontend/static/components/session-list.js`、`frontend/static/controllers/session-controller.js`、`frontend/static/runtime/session-api.js`、`frontend/static/runtime/navigation-api.js`、`frontend/static/state/workspace-model.js`、`frontend/static/controllers/workspace-controller.js`：组合根接线、canonical workspace状态、项目树/置顶/移动会话与缓存版本同步。
 - `frontend/static/locales/zh-CN.json`、`frontend/static/locales/en.json`：PP-06导航文案与中文间距补齐。
-验证与文档：
 -新增 `scripts/check_sidebar_navigation_browser.py`：临时数据与真实 Chromium 验收。
 -更新 `frontend/ARCHITECTURE.md`、`frontend/static/INDEX.md`、`frontend/templates/INDEX.md`、`scripts/INDEX.md`、`docs/INDEX.md`、`.modular/`相关状态与生成索引。

## 验收中发现并修复的问题

- `ui/icons.js`的 `hydrateIcons(root)`原先只查询 root的后代，不包含传入的 root自身；`setIcon`删除旧 SVG后无法重新插入新图标，导致折叠按钮和主题按钮切换后图标消失。现在将匹配 `[data-icon]`的 root纳入 hosts，并补充新图标集合；相关 import版本同步到 `icon-7`。
-临时面板打开时，即使 Escape事件在合成场景下先到达 shell的 Inspector监听器，也应保持面板优先：`ui/shell.js`的 Inspector Escape监听器在 body含 `navigation-panel-open`时直接返回；面板自身捕获阶段监听器仍负责关闭面板并阻止继续传播。
-修复 `app.css` PP-06块中一度丢失的 CSS空格与宽度计算，确保 rail与面板尺寸验收稳定。

## 验证记录

- `node --check`通过所有改动 JavaScript（app、app-loader、plugins、导航面板、session-list、session/workspace controller、navigation/session API、workspace-model、icons、shell）。
- `npm run check:frontend`通过。
- `node --test frontend/static/ui/icons.test.js`：3/3通过。
-本地化键一致性：`zh-CN.json`与 `en.json`均为473个键，集合一致。
- `python3 -m pytest tests/test_projects_persistence.py tests/test_project_notes.py tests/test_session_console.py -q`：55 passed，10 skipped。
- `python3 scripts/check_sidebar_navigation_browser.py`：临时数据 Chromium 验收通过，覆盖56px纵向/窄屏横向 rail、40×40入口与顺序、折叠状态持久化与悬停不扩张、tooltip、面板定位与正文不跳动、置顶/搜索/滚动保持、焦点归还、Inspector的 Escape所有权、项目/会话/Agent选择与 canonical状态、新建会话默认项目与取消、设置互斥、窄屏浮层及滚动锁、空状态 Agent禁用原因，且无严重控制台错误。
- `python3 scripts/check_project_membership_browser.py`：通过（warm legacy module cache、前端启动、归属移动与刷新持久化）。
- `python3 scripts/check_agent_workspace_browser.py`：通过（Session-owned Agent导航、笔记作用域、Agent执行图与窄屏布局）。

## 待用户验收

-56px收缩态导航 rail与共用临时面板的实际操作手感与视觉细节。
-项目/会话跨项目选择、置顶项与 Agent视图切换是否符合预期。
-窄屏横向 rail与浮层交互、空会话 Agent禁用提示的用户体验。
