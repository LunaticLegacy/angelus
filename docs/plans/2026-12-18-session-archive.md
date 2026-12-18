# Angelus 原生 Session 导入/导出设计与验证记录

状态：已实现并通过临时数据回归与真实 Chromium 验收；用户验收待完成，改动未提交。本记录按已确认的 Session Archive Schema 记录实现与验证结果；真实 Session、密钥和运行实例未改动。

## 目标与契约

- 单文件归档：`.angelus-session`，实际为 ZIP；包含 `manifest.json` 与 `session/` 数据目录。
- 导出内容：会话元数据、`run-profile.json`、会话偏好、Agent 上下文与 SQLite 数据库、Session/Agent 笔记、Console 状态、执行 manifest/run-graph/工具结果、Trace v2、`pics/` 图片，以及仅当工作区位于 Session state 目录内时打包的 `workspace/` 文件。
- SQLite 数据库使用 SQLite backup API 生成一致快照，校验 `PRAGMA quick_check`，归档不包含 `-wal`/`-shm`/`-journal` 文件；manifest 记录每个文件的路径、大小、SHA-256 与数据库 schema 版本。
- 导出前递归剔除 JSON 中的 `api_key`、`token`、`secret`、`Authorization`、`password`、`privatekey` 等凭据字段，并记录 redaction 路径；保留 `max_tokens` 等非凭据数值。
- 运行中、排队中或删除中的 Session 拒绝导出（409），提示先停止执行；已停止的 Session 可导出。
- 外部项目工作区不打包，也不把外部路径写进归档元数据；导入时保留来源信息语义，但导入后的 Session 默认未分组，工作区指向本机 Session state 下的新 `workspace/`，可按需再移动到本机项目组。
- 导入分预览、提交和丢弃三步：先校验 ZIP 路径安全、目录项、符号链接、加密标志、压缩方式、manifest 格式/版本、文件清单、大小与校验和、JSON/SQLite/Trace 状态，再展示摘要；预览不创建正式 Session 或目录记录。
- 来源 Session ID 不冲突时保留原 ID；冲突时创建新 ID，并改写非 Trace 的 SQLite 与 JSON 中 `artifact://angelus/v1/{session}/...` 引用、`trace.json`、运行图及 `execution-manifest.json` 的引用与哈希链；Trace 历史正文与请求内容保持不可变，仅更新事件 metadata 中的 Session 身份。
- 导入后的 Session 为 `idle`，不自动启动模型请求；连接器凭据不从归档恢复，缺失时保持未配置，由用户重新绑定。
- 导入失败回滚已创建的目录、Session 注册表、Workspace 目录记录与会话偏好，不留下半导入会话；下载/上传默认限制为 512 MiB 归档、2 GiB 解压总量和 50,000 文件。

## 后端实现

- `angelus/modules/application_module/session_archive_service.py`：导出/校验/预览/提交/丢弃用例，负责 SQLite 快照、redaction、路径安全检查、ID 冲突重写、run-graph 哈希修复、原子注册与回滚。
- `angelus/core.py`：在组合根挂载 `core.session_archive`。
- `angelus/api/session_archive.py`：

| Route | 行为 |
|---|---|
| `GET /api/sessions/{session_id}/export` | 下载原生 `.angelus-session`；404 未知会话、409 运行中、422 归档错误。 |
| `POST /api/sessions/import/preview` | 接收原始 `application/octet-stream` 归档，暂存到 `state/import-staging/`，返回 `import_id`、目标 ID/冲突、摘要与警告；422 校验失败、413 超限。 |
| `POST /api/sessions/import/{import_id}` | 确认预览并原子创建 `idle`、未分组 Session；可选覆盖名称；404 未知预览、422 导入错误。 |
| `DELETE /api/sessions/import/{import_id}` | 丢弃未提交的暂存归档。 |

- 上传暂存使用 `import-staging/{import_id}.part` 接收后原子改名为 `.angelus-session`；失败清理 `.part`，成功提交或丢弃清理 staged 文件。

## 前端入口与交互

- 侧栏“新建会话”下方新增“导入会话”按钮（upload 图标），打开 `#import-session-dialog`。
- 会话行 `…` 操作菜单新增“导出会话”（download 图标），调用下载 API 并使用服务端文件名触发浏览器下载；文件名优先使用 Session 显示名称并清理非法字符，非 ASCII 名称通过 `filename*=UTF-8''...` 下载。
- 导入对话框选择 `.angelus-session` 后先上传预览：显示来源会话、目标 ID、文件数/大小、Agent、执行、附件与工作区文件、Trace、redaction 数量、外部工作区/冲突/旧格式等提示；可修改导入名称后提交。
- 选择新文件时先丢弃旧暂存；关闭、取消或 Escape 丢弃未提交暂存；提交失败会清空预览状态与文件输入，允许重新选择并反馈错误。
- 导入成功刷新 canonical workspace 状态并切换到新导入的 Session；切换语言时重绘预览摘要。

## 主要变更文件

- 后端：`angelus/modules/application_module/session_archive_service.py`、`angelus/modules/application_module/__init__.py`、`angelus/api/session_archive.py`、`angelus/api/__init__.py`、`angelus/core.py`。
- 前端：`frontend/templates/index.html`、`frontend/static/app.css`、`frontend/static/controllers/app-shell-controller.js`、`frontend/static/controllers/session-controller.js`、`frontend/static/components/session-list.js`、`frontend/static/runtime/session-api.js`、`frontend/static/ui/icons.js`、`frontend/static/locales/zh-CN.json`、`frontend/static/locales/en.json`，以及相关缓存版本引用。
- 测试与验收：`tests/test_session_archive.py`（12 项）、`scripts/check_session_archive_browser.py`、`frontend/static/i18n-coverage.js`。
- 文档：本记录、`TASK.md`、`docs/INDEX.md`、`angelus/api/INDEX.md`、`angelus/modules/application_module/INDEX.md`、`frontend/INDEX.md`、`frontend/static/INDEX.md`、`frontend/templates/INDEX.md`、`tests/INDEX.md`、`scripts/INDEX.md`。

## 验证记录

- `python -m pytest -q tests/test_session_archive.py`：13/13 通过。覆盖导出 manifest/校验和/凭据脱敏/SQLite 快照与无 WAL 文件、导出文件名使用清理后的 Session 显示名与 RFC 5987 UTF-8 下载头、外部工作区省略、预览只读、无冲突保留 ID 往返、ID 冲突引用与 run-graph 哈希链重写、Trace 历史不可变、注册失败回滚、ZIP 篡改/缺失/多余/路径穿越/符号链接/加密/版本校验、运行中导出 409、未知会话 404、HTTP 导出/预览/提交/丢弃与上传限制。
- `python -m unittest discover -s tests -q`：489 项，10 skipped，1 个与本功能无关的既有失败：`tests/test_note_scopes.py::test_api_scopes_project_notes_and_policy` 在未归属 Session 上请求 `scope=project` 仍返回 422，而该测试期望 200。归档路由与实现未触及该语义，按约定未修改该项目笔记基线。
- `node scripts/check-frontend-architecture.mjs`：通过；`node --check` 通过 `session-api.js`、`app-shell-controller.js`、`session-list.js`；`node --test frontend/static/ui/icons.test.js`：3/3 通过。
- `python scripts/check_i18n_coverage.py --check`：通过；当前覆盖率 38.4%（544/1416 个界面文案单元），zh-CN/en 词典对齐。
- `python scripts/check_session_archive_browser.py`：真实 Chromium 验收通过。使用临时 Session 验证导出菜单（`Archive Source.angelus-session` 下载名、非空导出 Blob）、导入按钮与图标、无效归档反馈、有效归档预览摘要与冲突提示、重命名提交、新 Session 为 idle 且未分组、侧栏刷新、取消时暂存清理与表单重置；除预期的无效归档 422 外无严重控制台错误。
- 真实会话副本迁移：对当前 `session_0b50fc76b5f4` 归档快照运行 `scripts/compact_trace_v1_to_v2.py`，将旧 v1 `trace.sqlite3` 转为 v2（47,968 content blocks、48,121 events、3,600 attempts、599,159 request items → 26,314 request_nodes），完整校验 3,600 个请求哈希后重新打包并通过 8766 预览/提交导入；新会话保持原 ID、状态 idle、未分组，源会话未修改。

## 验收中发现并修复的问题

- `session-list.js` 新增导出菜单项时遗漏 `[data-session-export]` 点击绑定，`icons.js` 缺少 `download`/`upload` 图标；已补齐并在真实 Chromium 中验证菜单点击触发下载与图标渲染。
- 导入预览选择替换文件时未丢弃旧 `import_id`；提交失败时未清空预览/文件输入；关闭对话框丢弃暂存失败可能阻塞关闭。已分别清理暂存、重置表单并捕获丢弃失败。
- 新创建的外部/项目 Session 在 state 目录尚不存在时也能导出；导入归档缺少工作区时创建本地 `workspace/`，保证导入后工作目录可用。
- 修正 manifest `contents.workspace_files` 对顶层 `workspace/hello.txt` 的计数；预览摘要改为从已校验的文件清单推导，不单独信任 manifest 中的统计字段。
- 导入注册阶段意外异常统一包装为 `SessionArchiveError`，HTTP 层映射为 422 而不是 500。

## 待用户验收

- 侧栏导入入口与 Session 菜单导出入口的视觉位置、图标和操作手感。
- 真实 `.angelus-session` 文件的预览摘要、冲突提示、名称覆盖、取消/关闭/Escape 丢弃暂存和导入后的自动切换。
- 运行中 Session 导出被拒绝的反馈，以及外部项目工作区省略提示是否符合预期。
- 大归档上传/下载进度、错误提示与窄屏对话框布局（当前仅验证了桌面视口）。
