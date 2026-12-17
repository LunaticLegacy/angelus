# 笔记作用域与索引

笔记分为四层：Agent、Session、Project（项目组）与 Global（全局）。

- Agent笔记私有于 Session + Agent身份；
- Session笔记由同会话 Agent共享；
- Project笔记由同一项目组的会话共享，存储位置只由会话归属解析；
- Global笔记是当前 Angelus状态目录的公共库，Agent访问须由所属项目组显式授权。

存储：Session使用 sessions/<session>/notes.sqlite3；Agent使用
sessions/<session>/agents/<agent>/notes.sqlite3；Project使用
projects/<project_id>/notes.sqlite3（按需惰性创建）；Global使用
global/notes.sqlite3。工作目录（Workspace.project_path）与项目组 ID分别建模，
路径相同不视为同组。已有数据不自动迁移、删除或合并，已有会话保持未归属。

## 可见性与归属

- `scope=project`仅在会话已归属项目组时可用；未归属的旧会话返回422，不参与项目共享。
-前端或模型不能提交另一个 project_id切换项目存储：笔记 API由会话归属解析项目，
模型工具只接受 scope参数，按调用者会话归属读取其项目组笔记。
-会话在空闲时可显式跨项目移动；移动前清理该会话的 project作用域正文固定引用。
-同一会话可在置顶区与项目树中同时出现，但导航置顶不授予任何笔记访问权。

## Global公共库的显式授权

Global笔记默认拒绝 Agent访问。项目组通过
`PATCH /api/projects/<project_id>/global-notes-access`分别授予 `global_notes_read`与
`global_notes_write`（默认均为 false）。读权限控制 list/search/read与 pin；
写权限控制 create/update/delete。unpin只清理本地引用，不需要 Global授权。
模型工具每次调用实时判定；撤销授权后已固定的 Global正文也不再注入。

用户通过 HTTP笔记管理界面仍按用户权限操作 Global笔记，不受项目组 Agent授权限制。
进入 Global必须是显式创建操作，不自动晋升或复制项目内容。

## 索引策略

设置 → Agent执行 →笔记上下文：目标选择“全局默认”“项目组”或具体 Agent。

-全局默认：所有项目组共享的默认开关，保存在 global/notes-index.json；
-项目组：项目层覆盖，保存在 projects/<project_id>/notes-index.json，null继承全局默认；
- Agent覆盖：保存在 sessions/<session>/agents/<agent>/notes-index.json，null继承下层。

`effective`解析顺序为全局默认 →项目覆盖 → Agent覆盖。默认 Agent、Session、Project
索引开启，Global索引关闭。新 Subagent不继承派发者的覆盖值。配置按请求实时读取。

索引仅列出 ID、scope、标题和标签，不含正文。索引开关只决定自动注入，不授予或禁止
note_list/read/search/update等工具访问。Global索引注入还须项目组的读授权；
关闭索引不阻止工具读取。编辑已保存笔记时可固定给选中 Agent；固定正文独立于索引开关。
停用/删除笔记后的引用不会注入正文，也不复制正文到 pin表。请求预览使用相同上下文源。

## API与工具

- `GET /api/sessions/<session>/note-index?agent=<agent>`返回 defaults、project_id、
 project_overrides、overrides与 effective。
- `PATCH /api/sessions/<session>/note-index?agent=<agent>`管理 Agent覆盖；
 `?global_default=true`管理全局默认；`?project_default=true`管理项目组覆盖。
- `GET/PATCH /api/projects/<project_id>/note-index`管理项目层覆盖。
-笔记 CRUD的 scope可为 agent/session/project/global；agent私有 scope必须提供具体
 Agent，“全部”不是笔记所有者。pin端点：`POST notes/<scope>/<id>/pin?agent=<agent>&pinned=true/false`。
-模型工具绑定调用者身份与实际 scope；Project存储和 Global授权由后端解析，不接受工具参数。

验证全部使用临时数据与假模型；真实会话及原厂 API未动。
