# 项目组会话归属移动（nullable move与工作台状态所有权）设计与验证记录

状态：已实现并通过临时数据 Chromium验收；用户验收待完成。对应 Task Plan的后端 nullable move契约、前端 workspace状态所有权重构、移动会话 UI、索引同步与回归验证。

## 目标与契约

- `PATCH /api/sessions/{session_id}/project`的 `project_id`必填且可空：字符串归属到活跃项目组，显式 `null`移入未分组；字段缺失、空串或多余字段返回422。
- 目标项目组必须存在且未归档；同目标请求是幂等 no-op；真实归属变化会清理旧项目组 scope的笔记正文 pin。
- 会话存在活跃执行（queued/preparing/materializing/running/stopping等）时返回409，不允许跨项目移动。
- 项目组是会话归属与数据访问边界；移动只改变归属字段，不自动搬迁工作目录、历史上下文或授予新的跨项目访问。

## 前端状态所有权

- `frontend/static/state/workspace-model.js`：纯选择器与常量，含默认项目、未分组、`groupKeyForSession`、`reconcileActiveGroup`、`isSessionMovable`与活跃状态集合。
- `frontend/static/controllers/workspace-controller.js`：唯一拥有 sessions/projects/pins/selectedSessionId/activeGroupId/expandedGroups快照；`refresh()`并发读取三类目录并用 ticket丢弃过期响应；`moveSession()`调用 PATCH后重新读取 canonical状态，移动选中会话时同步切换当前项目组并展开目标组。
- `frontend/static/controllers/session-controller.js`：只从 workspace状态渲染项目树、置顶与会话列表，向 `session-list.js`传递 `expandedProjects`与 `currentProjectId`。
- `frontend/static/app.js`：组合根只接线；创建移动对话框、选择项目组、置顶排序、删除项目组与新建会话归属均委托 workspace controller。
- `frontend/static/components/session-list.js`：项目组标题、展开/收起、项目笔记入口、置顶与排序、会话移动按钮；移动按钮对任何活跃或删除中状态禁用并给出原因。
- `frontend/static/runtime/navigation-api.js`：项目组与导航置顶的 REST客户端；`runtime/session-api.js`增加 `moveSessionProject(sessionId, projectId)`（显式 null表示未分组）。

## 移动会话 UI

- 会话行操作增加 `data-session-move`按钮（folder + arrow图标），运行中/删除中禁用。
- `index.html`新增 `move-session-dialog`：摘要显示会话名与当前项目组；目标下拉包含活跃项目组与未分组（不含归档项目组），默认选中当前组；目标未变化时提交按钮禁用；提交期间显示 pending；失败在对话框与状态栏反馈。
- `zh-CN.json` / `en.json`增加移动相关文案；`app.css`增加禁用操作与对话框说明样式；`app-loader.js`、`app.js`、`icons.js`、`session-list.js`等缓存版本同步递增。
- 移动成功后刷新项目树；若移动的是当前选中会话，当前项目组跟随目标组，笔记作用域同步刷新。

## 主要变更文件

- 后端：`angelus/api/sessions.py`、`angelus/modules/application_module/project_service.py`、`angelus/modules/workspace_module/workspace.py`、`workspace_catalog.py`、`tests/test_projects_persistence.py`、`tests/test_project_notes.py`。
- 前端：`frontend/static/app.js`、`app-loader.js`、`app.css`、`frontend/templates/index.html`、`frontend/static/state/workspace-model.js`、`controllers/workspace-controller.js`、`controllers/session-controller.js`、`runtime/session-api.js`、`runtime/navigation-api.js`、`components/session-list.js`、`ui/icons.js`、`locales/zh-CN.json`、`locales/en.json`。
- 验证与文档：新增 `scripts/check_project_membership_browser.py`；更新 `scripts/check-frontend-architecture.mjs` active列表；同步相关 `INDEX.md`。

## 验证记录

- `node --check`通过全部改动 JS；`npm run check:frontend`通过；`node --test frontend/static/ui/icons.test.js`3项通过。
- `python -m pytest tests/test_projects_persistence.py tests/test_project_notes.py tests/test_session_console.py -q`：55 passed，10 skipped（含运行中移动409、nullable移动、pin清理与项目笔记隔离）。
- `python scripts/check_project_membership_browser.py`：临时数据 Chromium验收通过，覆盖项目树归属、移动按钮图标与运行中禁用、归档项目不出现在目标列表、当前组默认选中且提交禁用、移入默认项目、移动选中会话时当前项目组跟随、未分组移入项目组、取消不改变归属、整页刷新后归属持久化；无严重控制台错误。
- `python scripts/check_agent_workspace_browser.py`与 `python scripts/check_trace_browser.py`通过；`scripts/check_call_reader_browser.py`在干净 HEAD也以相同位置失败，属既有问题，非本次回归。
- `scripts/sync_indexes.py --check`受既有 `angelus/modules/knowledge_module/__init__.py` BOM阻塞；已对受影响索引（`angelus/api`、`application_module`、`workspace_module`、`frontend/static`、`tests`、`scripts`）逐项同步并确认二次检查无变化。

## 待用户验收

- 会话行移动按钮、对话框目标选择与取消/失败反馈的实际操作体验。
- 移动选中会话后当前项目组与项目树展开状态是否符合预期。
- 运行中/排队中会话的移动禁用提示与409冲突处理。
