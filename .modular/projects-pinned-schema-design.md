# Projects / Pinned实现契约与 schema设计（PP-01，2026-12-17）

状态：设计已核对现有源码并通过架构检查，开始按依赖实施；不自动迁移、移动或改写任何真实会话数据。
本文件是 [projects-pinned-navigation-design.md](projects-pinned-navigation-design.md)的下一阶段最小契约；
产品语义以该文为准，本文补齐存储 schema、接口、事务、故障语义与依赖图。

## 1.所有权与边界

- `workspace_module`拥有 `Project`、`NavigationPin`与 `Workspace.project_id`（会话唯一归属），
以及承载三者的单一目录文件 `state_root/workspaces.json`（`schema_version =2`）。
目录文件是这些关系的唯一权威，单次原子替换提交，禁止出现悬空归属或悬空置顶。
- `application_module.ProjectService`协调项目创建/重命名/归档/删除、会话归属分配/移动、
导航置顶与排序、Global笔记授权；`application_module.ProjectAccess`集中执行项目资源访问判定。
其它模块与工具提供者复用同一判定结果，不各自推断项目。
- `note_module`拥有四层笔记（agent/session/project/global）与正文固定；项目笔记存储位置由
 `ProjectService`/会话归属解析后传入，不接受前端或模型提供的另一个 `project_id`。
- `api`校验参数并返回投影；`frontend`只消费 API，不直接读写持久化。
-非目标：不提供操作系统级文件沙箱。Shell/文件工具继续作用于会话的工作目录
 `Workspace.project_path`（用户目录），它和项目组 ID `Workspace.project_id`分别建模，
路径相同不视为同组。

## 2.持久化 schema（`state_root/workspaces.json`，schema_version2）

```jsonc
{
 "schema_version":2,
 "legacy_workspace_imported": false,
 "projects": [
 {
 "project_id": "work", // ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$,稳定
 "name": "工作", //1..200 trim
 "created_at":0.0,
 "updated_at":0.0,
 "archived_at": null, //非空表示已归档
 "global_notes_read": false, // Global笔记读授权，默认拒绝
 "global_notes_write": false // Global笔记写授权，默认拒绝
 }
 ],
 "workspaces": [
 {
 "session_id": "...", "name": "...",
 "project_path": "/abs/user/workspace", //用户工作目录，可为 null
 "state_path": ".../sessions/<session_id>",
 "created_at":0.0, "updated_at":0.0, "last_activity_at": null,
 "project_id": "work" //唯一归属；null表示未分组（legacy未归属也为 null）
 }
 ],
 "navigation_pins": [
 {
 "target_type": "project", // "project" | "session"
 "target_id": "...",
 "position":0, //数组顺序即升序，写入时重排为0..n-1
 "pinned_at":0.0
 }
 ]
}
```

不变量（每次写入前在锁内校验，违反则拒绝且不落盘）：

1.非空 `workspace.project_id`必须指向已存在的 `Project`。
2. `navigation_pins`的 `(target_type, target_id)`唯一；project pin指向已存在的项目，
 session pin指向已存在的 workspace（`session_id`）；`position`唯一且稠密。
3.新会话可未归属（`project_id = null`，显示在虚拟“未分组”），不要求存在默认项目；
非空 `project_id`必须指向活跃项目。
4.读取 v1文档兼容：缺失 `project_id`的 workspace视为 `None`（未归属），`projects`与
 `navigation_pins`视为空；下一次合法写操作输出 `schema_version =2`。不自动分配已有会话。
5.会话目录仍为 `state_root/sessions/<session_id>/`；项目组只拥有元信息、会话归属与项目笔记，
不搬动 context/trace/附件/会话笔记目录。
6.项目笔记与项目索引策略按项目存储位置解析：
 `state_root/projects/<project_id>/notes.sqlite3`与
 `state_root/projects/<project_id>/notes-index.json`（均按需惰性创建）。

## 3.事务与故障语义

所有目录写操作在 `WorkspaceCatalog`的 `RLock`内完成“读文档 →校验 →修改 →临时文件
fsync + `os.replace`”，一次提交全部关系：

|操作 |原子提交 |失败/约束 |
|---|---|---|
|创建项目 |新增 `Project` | ID重复或名称非法422 |
|重命名/归档/取消归档 |更新 `Project` |未知404；重复归档/取消归档幂等 |
|删除项目 |同时移除 `Project`与该项目导航 pin |仍有会话引用（非空）409；错误确认422；提交后尽力删除项目笔记目录 |
|创建会话 |校验非空 `project_id` 并引用活跃项目；省略 `project_id` 或传 `null`时提交为未归属（null） |项目不存在/已归档422；会话注册失败回滚 workspace |
|分配/移动会话 |单一写入更新 `Workspace.project_id` |运行中（queued/preparing/…/stopping/force_stopping）409；目标不存在/已归档422 |
|删除会话 |现有删除流程；目录移除同时清理该会话的导航 pin |运行中沿用既有强制停止与超时约束 |
|置顶/取消置顶 |单次写入增删 pin并重排 `position` |目标不存在404/422；幂等 |
|重排置顶 |单次写入按给定顺序重排；要求提交项与现有 pin集合完全一致 |缺失/多余/重复422，不静默丢数据 |
| Global笔记授权 |单值写入 `global_notes_read/write` |非布尔422 |

跨文件失效顺序（会话移动）：先校验会话空闲 →删除该会话中 `scope = 'project'`的正文固定引用
（`note_pins`，防止旧项目 note_id在新项目意外命中）→目录单次写入切换归属。旧
`session_memory_*` grants不写入新数据：访问时由统一项目边界实时判定，因此移动后自动失效。
项目笔记索引策略随项目目录解析，无需搬动；会话搜索快照、附件副本都位于会话目录内，归属不变。

## 4.公共接口契约

### 4.1项目

- `GET /api/projects` → `{"projects":[{id,name,created_at,updated_at,archived_at,global_notes_read,global_notes_write}]}`
- `POST /api/projects` `{name, project_id?}` →201 `{"project":{...}}`
- `PATCH /api/projects/{project_id}` `{name}` → `{"project":{...}}`
- `POST /api/projects/{project_id}/archive` / `.../unarchive` → `{"project":{...}}`
- `DELETE /api/projects/{project_id}` `{confirmation: project_id}` → `{"status":"deleted","project_id":...}`；
非空409，错误确认422，未知404
- `PATCH /api/projects/{project_id}/global-notes-access` `{read?, write?}` → `{"project":{...}}`
- `GET /api/projects/{project_id}/note-index` →策略投影
- `PATCH /api/projects/{project_id}/note-index` `{scope: bool|null, ...}` →策略投影
 （项目层覆盖；`null`继承全局默认；仅影响自动索引注入，不授予/禁止工具访问）

### 4.2会话

- `GET /api/sessions`增加 `project_id`
- `POST /api/sessions`增加可选 `project_id`；省略或传 `null`时未归属（`project_id: null`）；返回体增加 `project_id`
- `PATCH /api/sessions/{session_id}/project` `{project_id}` → `{"id", "project_id"}`；
运行中409；未知会话404；未知/归档项目422

### 4.3导航置顶

- `GET /api/navigation/pins` → `{"pins":[{target_type,target_id,position,pinned_at}]}`（有序）
- `POST /api/navigation/pins` `{target_type, target_id, pinned}` →有序 `{"pins":[...]}`（幂等）
- `PUT /api/navigation/pins/order` `{items:[{target_type,target_id},...]}` →有序 `{"pins":[...]}`；
必须与当前 pin集合一致（置换）

### 4.4笔记（在现有接口上扩展）

- `scope=project`在会话已归属项目时可用；未归属会话返回422。
- `GET /api/sessions/{id}/note-index`投影增加项目层，并保留既有 `defaults/overrides/effective`语义；
 `effective`解析顺序：全局默认 →项目覆盖 → Agent覆盖（`null`继承）。
- Agent工具的 Global读写按所属项目授权判定；用户 HTTP笔记管理保持用户权限。
-无自动晋升/复制：进入 Global必须是显式创建操作。

## 5.隔离执行点（PP-03）

统一判定位于 `ProjectAccess`（由 `AngelusCore`持有，模块通过现有 core注入消费）：

- `project_of(session_id)`：读取目录归属；未知会话报错。
- `assert_same_project(caller_session_id, target_session_id)`：两者必须拥有相同的非空
 `project_id`；未归属（`null`）会话不匹配任何其它会话。失败抛出安全错误，不返回任何数据。
- `require_project(session_id)`：解析项目笔记存储；未归属时报错。
- `can_read_global(session_id)` / `can_write_global(session_id)`：项目授权布尔，未归属默认拒绝。

消费点：

1. `session_memory`工具：每次 `allowed()`同时要求既有 profile grant与
 `assert_same_project`（历史检索、记忆读取、附件搜索/取用、handoff读取）；附件复制前
校验同组且 `relative_path`必须落在源项目目录内。
2.附件：图像/产物存储本身按会话隔离（`sessions/<sid>`与 `workspace.project_path`），
接口只接受本会话 ID；`view_image`只读取本会话附件或本会话工作目录内文件。
3.上下文交换/External Agent Hub：导出/导入只针对显式会话 ID，不接收跨会话目标；
外部上下文写入不触碰本地会话数据。
4.笔记工具/上下文 provider：项目存储由会话归属解析；Global读写/索引按授权过滤。
5.索引注入：`NoteContextProvider`只注入命中的作用域；Global需读授权且索引开启；
 project需会话归属存在的项目存储；禁用索引不禁止工具读取。

## 6.四层笔记与索引策略

| scope |存储所有者 |默认索引 | Agent访问 |
|---|---|---|---|
| agent |会话内 `<agent>/notes.sqlite3` |开启 |具体 Agent私有 |
| session | `sessions/<sid>/notes.sqlite3` |开启 |当前会话 |
| project | `projects/<pid>/notes.sqlite3` |开启（项目可覆盖） |同项目会话；由归属解析 |
| global | `state_root/global/notes.sqlite3` |关闭 |项目 `global_notes_read/write`显式授权 |

- `NoteIndexPolicy`增加 `project_id`解析（项目文件位于项目目录），`update`支持
 `global_default=True` / `project_default=True` /默认 Agent覆盖；作用域集合扩展到四层。
-正文固定（`note_pins`）仍为 Agent本地引用，独立于导航置顶与索引开关；
 `project`作用域固定引用在会话移动前清理。
-索引开关与资源访问权限独立：关闭索引不阻止 `note_list/read`，授权拒绝才阻止访问/注入。
- “全部 Agent”选择下 Project笔记仍可用；Agent私有笔记需要具体 Agent。

## 7.未分组默认与未决产品决策

已实现基线：新会话默认未归属（`project_id = null`，UI显示虚拟“未分组”），不创建默认 `personal` 项目；已有会话保持 `project_id = null`、不自动分配或搬动。空项目可归档或经确认删除，`personal` 不再有特殊保护。
以下产品决策保留选项与影响，可后续调整（本轮不依赖它们：

1. **已有会话初始归属**
 - A（当前实现）：保持未归属（`null`），UI单独分组，用户显式分配。不触碰真实会话数据；
未归属会话不参与任何项目共享，也不能使用项目笔记。
 - B：首次启动创建“个人”项目并一次性把全部已有会话归属进去。需要用户明确授权；
会改写真实 `workspaces.json`归属。
 - C：创建“未分类”项目并一次性归属全部已有会话。同上，且语义上仍需用户后续整理。
2. **跨项目移动**
 - A（当前实现）：仅空闲会话可显式移动；提交前清理项目级正文固定引用；旧 grants因
实时同组检查自动失效；不搬动会话数据目录。UI暂不暴露入口，仅提供 API。
 - B：首版完全禁止跨项目移动（API也拒绝）。最简单，但用户无法整理已有会话。
 - C：移动时附带重新授权向导（审查旧 grants、项目固定引用、搜索结果）。体验完整，开发量更大。
3. **Global授权粒度**
 - A（当前实现）：项目级读/写布尔，默认全部拒绝，经项目接口/设置显式开启。
 - B：按 Agent或按会话细分配置（继承项目默认）。更细，界面与策略层更复杂。
 - C：用户级全局开关（所有项目共享）。最省事，但无法隔离不同项目的 Agent权限。
4. **项目删除与项目笔记**：非空项目禁止删除（先归档或处理会话）；空项目显式确认删除时
同时删除其项目笔记目录。若希望保留笔记，可改为仅归档。
5. **空项目生命周期**：空项目可归档或经显式确认删除；删除同时移除其导航 pin 与项目笔记目录。历史已有的 `personal` 项目按普通项目处理。

## 8.依赖图与架构检查

新增/调整模块与方向：

```text
frontend -> api -> application_module(ProjectService, ProjectAccess)
application_module -> workspace_module(WorkspaceCatalog/Project/NavigationPin)
application_module -> note_module(仅策略解析路径由 core传入，不反向导入)
tool/context capability modules ->既有 core注入的 ProjectAccess（无反向 import）
workspace_module -> settings_module.json_schema（既有依赖）
```

-无新增跨层反向边或循环；目录文件单一写者 `WorkspaceCatalog`。
- `ProjectAccess`只有一个实现、一个所有者；各能力模块不自行推断项目。
-前端仅调用 API；不直接读写持久化、不持有项目授权。
-架构检查结果：PASS（设计阶段）。
 -已核对源码：`workspace_module/workspace_catalog.py`、`application_module/session_service.py`、
 `note_module/{store,policy,context_provider,tool_provider}.py`、
 `session_memory_module/{store,tool_provider}.py`、`attachment_module/*`、
 `external_agent_hub_module/context_exchange.py`、`api/{sessions,notes,memory,attachments,session_console}.py`、
 `frontend/static/{app.js,ui/shell.js,components/session-list.js}`。
 - `node scripts/check-frontend-architecture.mjs`通过；既有 Python编译通过；
既有 SQL绑定基线存在 trace文件历史问题，本轮新增笔记 SQL不引入新的绑定规则违例。
 -无循环依赖，每类状态单一所有者，未知/伪造 ID均在后端拒绝。

## 9.实施顺序

1. PP-02：`workspace_module`记录与目录事务 + `ProjectService` + API +边界测试（本文件 §2–§4）。
2. PP-03：`ProjectAccess`接入 session_memory/附件/上下文交换/笔记/索引（§5）。
3. PP-04：Project笔记存储、四层策略、Global授权、Agent工具/上下文/设置界面（§6）。
4. PP-05：前端项目树、搜索、置顶排序与原子切换。
5. PP-06：收缩态56px栏与共用临时导航面板。
6. PP-07：故障矩阵、浏览器验收、INDEX/教程与验收记录。
