# angelus/modules/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/` 子树（主仓 HEAD `608688c`，分支 `feat/ui-redesign`），状态 **updated**（第 4 版：整篇复核，行号按当前 HEAD 重锚）。上一版的基线是 `2d7a8ca` + 未提交改动；`d7cf992..608688c` 之间触及的提交已逐条重锚（见下）。
- 本轮漂移面（observed，`git diff --stat d7cf992 608688c -- angelus`）：`lock_pool.py`、`application_module/{execution_service,session_archive_service,swarm_graph_service}.py`、`console_module/{console_state,task_history}.py`、`execution_module/trace_buffer.py`、`mcp_module/{runtime,service}.py`、`plugin_module/{manager,store}.py`、`run_graph_module/projection.py`。本文件引用的行号在这批文件内**全部重新核定**；其余文件自 `d7cf992` 起未改动，抽查一致。`trace_buffer.py` / `mcp_module/runtime.py` / `projection.py` 的锁家族在本文件中没有行号引用（归属各自子文档）。
- 本文件同时是 **跨子模块边** 的权威位置（application / console / execution / mcp / swarm 之间），也是共享叶子写锁家族 `angelus.jsonStore.writer` 与 `angelus.toolRegistry` 的定义处。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；不含耗时、实例数或竞争频率测量，不声明死锁自由。
- 池机制（`LockPool` / `PooledLock` / `SharedObjectPool` / `pool_limit`）与池守卫 lock ID `angelus.lockPool` 归属父文档 [../LOCK_RELATION.md](../LOCK_RELATION.md)；本文件只登记各家族如何借用它。

## 子域

| 子目录 | 文档 | 锁家族摘要 |
|---|---|---|
| `application_module/` | [application_module/LOCK_RELATION.md](application_module/LOCK_RELATION.md) | 检查点门 + 检查点认领锁（新）、会话删除锁与删除池、Agent 控制视图/会话锁、归档两阶段作业锁 |
| `console_module/` | [console_module/LOCK_RELATION.md](console_module/LOCK_RELATION.md) | 每 Session Console RLock 池 + `_ConsoleWriter`（独立 fsync 边界）、任务历史共享状态、投影缓存三把锁 |
| `execution_module/` | [execution_module/LOCK_RELATION.md](execution_module/LOCK_RELATION.md) | attempt 的 `_lifecycle_lock` + RLock + 审批条件变量、Trace 缓冲锁与写线程、SIGINT 挂起事件、manifest 写锁池 |
| `mcp_module/` | [mcp_module/LOCK_RELATION.md](mcp_module/LOCK_RELATION.md) | MCP 桥（线程 + 事件循环）、runtime 条件变量、service 锁与操作池、per-server 单飞槽位 |
| `swarm_module/` | [swarm_module/LOCK_RELATION.md](swarm_module/LOCK_RELATION.md) | `angelus.admission.sessionExecutor`：执行准入（`idle_edit` + `_starting` 预约）与 `start` 内建 attempt/启动线程 |
| `tool_module/` | 无独立文档（同步责任仅一把叶子锁） | `angelus.toolRegistry`（本文件定义） |

## 本地清单（其余模块的状态守卫）

共享叶子写锁 `angelus.jsonStore.writer` 取代上一轮删除的 10 个 per-store 状态锁。所有「按 key 一把锁」的动态池本轮统一改用 `angelus/lock_pool.py`：`LockPool` 的 `borrow` 返回 `PooledLock` 句柄（不取锁、不加 pin），`with` 时才解析并 pin 池条目再取互斥锁。6 个模块级守卫符号（4 个 `*_GUARD` + 2 个 `_guard`，清单见「已删除的守卫符号」）**全部删除**，守卫唯一来源是池内的 `angelus.lockPool`。当前 `angelus.store.*` 之间观察到的嵌套是 `angelus.store.pluginManager → angelus.jsonStore.writer`（登记例外，见下）与 `angelus.store.pluginManager → angelus.toolRegistry`（本轮新增，见下）；跨模块（console / admission / mcp / attempt）的嵌套见下一节「跨子模块关系（权威）」。

| Lock ID | 定义 | 原语 | 实例范围 | 证据 |
|---|---|---|---|---|
| `angelus.admission.sessionExecutor` | `angelus/modules/swarm_module/session_executor.py:46`，`idle_edit()`（108-114，`with self._lock:` 111）；另有预约状态 `_starting`（50）、`_start_ready`（59） | RLock + Event | 每 SessionExecutor（每 Session 一个） | observed |
| `angelus.jsonStore.writer` | `angelus/modules/settings_module/json_store.py::document_write_lock`（249-282）：`_WRITER_LOCKS = LockPool("json_store.document_write_lock")`（246）；`publish_json`（320-330） | 池化 RLock 句柄（`PooledLock`）+ 池守卫 `angelus.lockPool` | 键 = `os.path.normcase(str(path.resolve()))`（282），进程本地**有界**池（默认上限 256，`ANGELUS_LOCK_POOL_LIMIT`，构造时读一次 `angelus/lock_pool.py:117`） | observed |
| `angelus.store.contextVersion` | `angelus/modules/context_version_module/store.py:173`（`self._lock = _context_lock(self.path)`），池 `_CONTEXT_LOCKS`（649，`LockPool`），`_context_lock`（652-668，`borrow` 于 668） | 池化 RLock 句柄 | 按 checkpoint 路径 `path.resolve()`（668），**不再**是进程单锁 | observed |
| `angelus.store.fileService` | `angelus/modules/file_module/file_service.py:18-32`（`_FILE_LOCKS` 18，`_lock_for` 21-32，`borrow` 于 32） | 池化 RLock 句柄 | 按已解析的 workspace 目标 Path（32） | observed |
| `angelus.store.knowledgeTools` | `angelus/modules/knowledge_module/tool_provider.py:31` | RLock | 每 provider | observed |
| `angelus.store.knowledgeRetrieval` | `angelus/modules/knowledge_module/retrieval.py:155`（`RetrievalIndex._lock`，类定义 135）、`384`（`RetrievalService._lock`，类定义 373） | RLock | 每 index / 每 service | observed（**本轮新增**） |
| `angelus.store.platformDialog` | `angelus/modules/platform_module/system_resource_manager.py:40`（`_dialog_lock`） | Lock（非重入） | 进程单例 | observed |
| `angelus.store.sessionHandler` | `angelus/modules/session_module/session_handler.py:153` | RLock | 每 handler | observed |
| `angelus.store.pluginManager` | `angelus/modules/plugin_module/manager.py:176`（+ 作业表 `_pending` 177、`_PluginJob` 123-136、`_await_pending` 196-212） | RLock + 每插件作业槽位 | 每 manager | observed |
| `angelus.toolRegistry` | `angelus/modules/tool_module/tool_registry.py:72`（`self._lock`，注释 68-71 声明为叶子锁） | RLock | 进程单例（`angelus/core.py:168` 构造一次，169-178 注册 9 个内建 provider） | observed |
| `angelus.store.consoleTaskHistory` | `angelus/modules/console_module/task_history.py:26`（`_FileState.lock`）+ 同一共享对象上的 `gate`（25，家族 `angelus.console.taskHistoryGate`，见 [../LOCK_RELATION.md](../LOCK_RELATION.md)）+ `_states`（34，`SharedObjectPool`），构造于 48 | RLock（共享对象内的两个成员 → 两把不同的锁） | 按 `task-history.json` 归一化路径（47） | observed（详见 [console_module/LOCK_RELATION.md](console_module/LOCK_RELATION.md)） |

## 本轮变更摘要

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| 新增 `angelus/lock_pool.py`（`LockPool` 99-209 / `PooledLock` 212-373 / `SharedObjectPool` 376-435 / `pool_limit` 62-80 / `_MISSING` 哨兵 86，默认上限 256，env `ANGELUS_LOCK_POOL_LIMIT`） | 上一版「`_WRITER_LOCKS` / `_CONTEXT_LOCKS` / `_FILE_LOCKS` / `_SESSION_LOCKS` / `_CONSOLE_LOCKS` 均无淘汰、只增不减」的结论**全部失效**；守卫统一为池内 `angelus.lockPool`，本文件不再有独立的 guard lock ID | `angelus/lock_pool.py:54-80,86,99-209,212-373,376-435` |
| 8 个 angelus 侧锁池迁移（分布在 7 个文件）：`json_store._WRITER_LOCKS`（246）、`console_state._CONSOLE_LOCKS`（78）与 `_CONSOLE_WRITERS`（129，弱引用共享池）、`task_history._states`（34，弱引用共享池）、`context_version_module._CONTEXT_LOCKS`（649）、`checkpoint_store._MANIFEST_LOCKS`（59）、`file_service._FILE_LOCKS`（18）、`api/attachments._MANIFEST_LOCKS`（30） | 上表与粒度总表的定义行、获取点、键归一化表述整体重写；`*_GUARD` 符号在 `angelus/` 子树内已消失（observed 静态） | 见「锁池迁移对照」 |
| `tool_registry.py` 新增内部叶子锁 | 上一版「`ToolRegistry` **自身无锁**（该文件无 `threading` 导入）」与「unload 路径覆盖不对称 ⇒ 无互斥保护」的结论**失效**；新增 `angelus.store.pluginManager → angelus.toolRegistry` 边 | `angelus/modules/tool_module/tool_registry.py:7,72,86,118,143,162,171,180,189` |
| `mcp_module/store.py` 全量改为 writer 叶子锁；`context_version_module/store.py` 的 `_snapshot` 移出状态锁并改用 `publish_json` | 上一版「`MCPStore` **完全无锁**，`write_json` 直写（304/348/389/410）」与「`contextVersion` 在状态锁内 `write_json`（490）」**失效**；`angelus.jsonStore.writer` 覆盖从 33 处升到 50 处（R5-5 之后），并新增 2 条跨子模块嵌套边与 1 条家族内有序对 | `angelus/modules/mcp_module/store.py:79-80,103,124,127,170,175,184,199,228,231,335,404,479,506`；`angelus/modules/context_version_module/store.py:525` |
| `session_executor.py` 改为「预约 + `_start_ready` Event」两段式 | 准入锁不再横跨 `ExecutionAttempt` 构造与 `attempt.start`；跨子模块表与粒度表相关行号重写 | `angelus/modules/swarm_module/session_executor.py:50-60,62-96,108-114,125-177` |

### 锁池迁移对照（本轮，observed）

| 池对象 | 位置 | 类型 | 键归一化 | 守卫 |
|---|---|---|---|---|
| `_WRITER_LOCKS` | `angelus/modules/settings_module/json_store.py:246` | `LockPool` | `os.path.normcase(str(path.resolve()))`（282） | 池内 |
| `_CONSOLE_LOCKS` | `angelus/modules/console_module/console_state.py:78` | `LockPool` | `path.resolve()`（92） | 池内 |
| `_CONSOLE_WRITERS` | `angelus/modules/console_module/console_state.py:129` | `SharedObjectPool` | `path.resolve()`（142） | 池内 |
| `_states` | `angelus/modules/console_module/task_history.py:34` | `SharedObjectPool` | `str(self.path.resolve())`（47） | 池内 |
| `_CONTEXT_LOCKS` | `angelus/modules/context_version_module/store.py:649` | `LockPool` | `path.resolve()`（668） | 池内 |
| `_MANIFEST_LOCKS` | `angelus/modules/execution_module/checkpoint_store.py:59` | `LockPool` | `os.path.normcase(str(Path(path).resolve()))`（79） | 池内 |
| `_FILE_LOCKS` | `angelus/modules/file_module/file_service.py:18` | `LockPool` | 调用方传入的已解析 Path（32） | 池内 |
| `_MANIFEST_LOCKS`（api） | `angelus/api/attachments.py:30` | `LockPool` | `root.resolve()`（44） | 池内（详见 [../LOCK_RELATION.md](../LOCK_RELATION.md)） |

### 已删除的 lock ID（上一轮删除，本轮复核仍在源码中不存在）

这 10 个 ID **已不存在于源码**，不得再被引用。它们的写路径由 `angelus.jsonStore.writer` 序列化（键为该 store 的 JSON 文档路径或根目录），读路径无锁（`write_json` 是 `mkstemp` + `fsync` + `os.replace`，`angelus/modules/settings_module/json_store.py:285-318`）。本轮复核：这 10 个文件内已无任何锁构造（无 `RLock`/`Lock(`，observed 静态），只剩 writer 句柄。

| 已删除的 lock ID | 原定义 | 现行写入点（`angelus.jsonStore.writer` 键） | 证据 |
|---|---|---|---|
| `angelus.store.attachment` | `attachment_module/store.py` 旧 `_lock` | `angelus/modules/attachment_module/store.py:112`（键 = store root 目录） | observed |
| `angelus.store.connector` | `connector_module/connector_store.py` 旧 `_lock` | `angelus/modules/connector_module/connector_store.py:101`（116、140、160 取锁，键 = `connectors.json`） | observed |
| `angelus.store.externalHub` | `external_agent_hub_module/store.py` 旧 `_lock` | `angelus/modules/external_agent_hub_module/store.py:27`（58、73 取锁，键 = `agents.json`） | observed |
| `angelus.store.knowledgeInjection` | `knowledge_module/injection.py` 旧 `_locks`/`_guard` 池 | 直接调 `document_write_lock(document)`：129、149、155 | observed |
| `angelus.store.knowledgeStore` | `knowledge_module/knowledge_store.py` 旧 `_lock` | `angelus/modules/knowledge_module/knowledge_store.py:57`（107、201 取锁） | observed |
| `angelus.store.notePolicy` | `note_module/policy.py` 旧类级 `lock` | `angelus/modules/note_module/policy.py:122`（键 = 被写的那一层策略文件） | observed |
| `angelus.store.settingsProfile` | `settings_module/profile_store.py` 旧 `_lock` | `publish_json`（`angelus/modules/settings_module/profile_store.py:97,124`，块内 202 同键重入）与 `document_write_lock`（159、213） | observed |
| `angelus.store.sessionPreferences` | `settings_module/session_preferences.py` 旧 `_lock` | `angelus/modules/settings_module/session_preferences.py:104`（115、126 取锁） | observed |
| `angelus.store.workspaceCatalog` | `workspace_module/workspace_catalog.py` 旧 `_lock` | `angelus/modules/workspace_module/workspace_catalog.py:48`（16 处取锁：62、77、100、111、142、159、192、212、224、238、252、277、303、331、365、411） | observed |
| `angelus.store.pluginStore` | `plugin_module/store.py` 旧 `_lock` | `angelus/modules/plugin_module/store.py:37`（68 取锁） | observed |

### 已删除的守卫符号（本轮）

按 `87b5fc8` 的删除行，真正被删掉的模块级守卫是 6 个：`api/attachments.py::_MANIFEST_LOCKS_GUARD`、`console_module/console_state.py::_CONSOLE_LOCKS_GUARD`、`file_module/file_service.py::_FILE_LOCKS_GUARD`、`session_memory_module/store.py::_SESSION_LOCKS_GUARD`、`context_version_module/store.py::_guard`（连同单例 `_CONTEXT_LOCK`）、`console_module/task_history.py::_guard`（连同 `_locks` dict）。**上一版清单里有四个不存在的名字**（`_WRITER_LOCKS_GUARD`、`_CONTEXT_LOCKS_GUARD`、`checkpoint_store._MANIFEST_LOCKS_GUARD`、`console_state._CONSOLE_WRITERS` 的建池 guard）：`json_store` 与 `checkpoint_store` 是 87b5fc8 才**新增**自己的池（`json_store.py:246`、`checkpoint_store.py:59`），`_CONSOLE_WRITERS` 也是本轮才改共享池（`console_state.py:129`），三者此前没有守卫。`angelus/` 子树内 `_guard` 只剩 `angelus/lock_pool.py:120`（`LockPool._guard`）与 `angelus/lock_pool.py:397`（`SharedObjectPool._guard`），即父文档定义的 `angelus.lockPool`（observed，全子树文本扫描：定义 120、397，`with self._guard` 于 136、141、158、172、184、414、426、431，无 `*_GUARD` 符号）。

## 跨子模块关系（权威）

| From | Relation | To | 模式 / 实例约束 | 条件 / 持有区间 | 源码 | 等级 |
|---|---|---|---|---|---|---|
| `angelus.console.state` | acquire-while-held | `angelus.admission.sessionExecutor` | 互斥；同一 Session | 两条路径：①`replace_workflow`：`with console.transaction():`（269）→ 只读准备（270-283）→ `guard = idle_edit()`（284）→ `with guard:`（286）；②`replace_bindings`：`console_guard`（299）→ `with console_guard:`（302）→ `guard = idle_edit()`（303）→ `with guard:`（305） | `angelus/modules/application_module/swarm_graph_service.py:269,284,286`；`angelus/modules/mcp_module/service.py:299,302,303,305` | observed |
| `angelus.console.state` | acquire-while-held | `angelus.mcp.service` | 互斥 | `replace_bindings`：console 事务（299/302）→ 准入（305）→ `_detach_bridges`（317，其内 705-738 取服务锁）与 `_revision += 1`（318-319，取同一把锁） | `angelus/modules/mcp_module/service.py:299,302,317,318-319,705` | observed |
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.mcp.service` | 互斥；同一 Session | `with guard:`（305-319）内 317 调 `_detach_bridges`（其内 705 取服务锁）；318-319 直接取服务锁 | `angelus/modules/mcp_module/service.py:305,317,318-319,705` | observed |
| `angelus.console.state` | acquire-while-held | `angelus.exec.attempt` | 互斥；同一 Session / 同一 attempt | 两条路径：①`topology()` 的 `with console.transaction():`（235-242）内 238 调 `session.execution.snapshot()`，经 `angelus.admission.sessionExecutor`（`_settled` 91 + 209-210）转发到 `attempt.snapshot()`（`_lock` 389）；②同步钩子路径：console 事务内派发 worker → TaskBus → 图 `_emit` → `_journal_hook`（`execution_service.py:245`）在 267 调 `attempt.publish_ephemeral`（`_lock` 140） | `angelus/modules/application_module/swarm_graph_service.py:235-238`；`angelus/modules/application_module/execution_service.py:245,267`；`angelus/modules/execution_module/execution_attempt.py:140,389` | observed |
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.exec.attempt` | 互斥；同一 Session | `idle_edit` 的 `with self._lock:`（111-114）内 112 调 `self.snapshot()` → `_settled`（209-210）→ `attempt.snapshot()`（389）；`start` 阶段 1（125-141）内 126 `self._attempt.snapshot()` 与 135 读 `self._attempt`；`request_stop`（188-189，经 `_settled` 91 的 `_lock`）→ `attempt.request_stop`（`execution_attempt.py:352-381`，含 `_lifecycle_lock` 365、`_lock` 366、`journal.append` 376、`_write_manifest` 377）；`snapshot`（209-210）、`result`（218-219）同理。**`wait` 不再在锁内阻塞**（200-205：`_settled` 只取 attempt 引用，205 的 `attempt.wait` 在锁外） | `angelus/modules/swarm_module/session_executor.py:91-96,111-112,126,135,188-189,200-205,209-210,218-219` | observed |
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.console.taskHistory` | 互斥；同一 Session | 持准入锁期间 `materialize` 内调 `restore_task_history` → `TaskHistoryStore(root)`（构造 45-49，其中 48 取共享池条目）→ `load()` 在 51-58 的 `with self._lock:`（52）内读整份 `task-history.json` | `angelus/modules/application_module/session_service.py:437` → `angelus/modules/console_module/task_history.py:45-58` | observed |
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.lockPool` | 共享池守卫（叶子） | 同上路径内 `TaskHistoryStore.__init__`（45-49）在 48 调 `_states.shared(...)`，其内 `angelus/lock_pool.py:414` 取守卫；任何持 Angelus 锁时构造 `ConsoleState`（`console_state.py:278` 的 `_console_lock`（92 → `_CONSOLE_LOCKS` 池）与 280 的 `_console_writer`（132 → 142 → 414））同理 | `angelus/modules/console_module/task_history.py:48`；`angelus/modules/console_module/console_state.py:278,280,132,142`；`angelus/lock_pool.py:414-422` | observed（守卫内只有字典操作 → 无环；权威记录见 [../LOCK_RELATION.md](../LOCK_RELATION.md)） |
| `angelus.console.state` | acquire-while-held | `angelus.jsonStore.writer` | 键 = `sessions/<id>/mcp-bindings.json` | `replace_bindings`：console 事务（302）内 315 调 `store.write_bindings` → `angelus/modules/mcp_module/store.py:335` 取该文档的 writer 锁（**新增**：上一版此路径只写 `MCPStore` 自己的无锁 `write_json`） | `angelus/modules/mcp_module/service.py:302,315` → `angelus/modules/mcp_module/store.py:335` | observed（**已登记例外**（T-CONC-10），见「风险 / 覆盖」） |
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.jsonStore.writer` | 同上键 | 同上路径内 `with guard:`（305-319）覆盖 315 | `angelus/modules/mcp_module/service.py:305,315` → `angelus/modules/mcp_module/store.py:335` | observed（同上，已登记例外） |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.store.sessionHandler` | 互斥；同一 Session | `_commit_import` 发布段 1203（`sessions.create`）与回滚段 1258（`sessions.remove`）；`_session_exists` 的 1102（`sessions.exists`）；发布/回滚都在 `with self._lock:`（1179 / 1245）内 | `angelus/modules/application_module/session_archive_service.py:1102,1179,1203,1245,1258` → `angelus/modules/session_module/session_handler.py:176,184,242,251` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.jsonStore.writer` | 按归一化路径；`sessions.json` 与 `session-preferences.json` 是两个不同键 | 发布段 1205（`workspaces.add_session`）与 1220（`session_preferences.set_default_connector`）；回滚段 1248 与 1253。这两处调用内部走 `document_write_lock` 句柄（允许方向：状态锁 → writer 锁） | `angelus/modules/application_module/session_archive_service.py:1205,1220,1248,1253` | observed |
| `angelus.store.pluginManager` | acquire-while-held | `angelus.jsonStore.writer` | 按归一化路径（`registry.json`） | `load` 阶段 1 的 `with self._lock:`（347-366）内 357 `store.put`；`unload` 阶段 3（425-436）内 436 `store.update(plugin_id, _disabled_record)`（投影在 writer 锁内执行，见 `store.py:93-100`）；`_refresh_record_path`（661 `store.put`，被 351 与 401 在锁内调用） | `angelus/modules/plugin_module/manager.py:347,357,401,436,661` → `angelus/modules/plugin_module/store.py:68,93` | observed（**已登记例外**，见「风险 / 覆盖」） |
| `angelus.store.pluginManager` | acquire-while-held | `angelus.toolRegistry` | 叶子；进程单例 | `load` 阶段 3 的 `with self._lock:`（375-379）内 376 调 `_publish_prepared`（728，其内 746 调 762 的 `_publish`）→ 790 `register`；失败回滚 802 `unregister`（同一临界区）。**反向未见**：`tool_registry.py` 不引用 manager，也不取任何其它 Angelus 锁 | `angelus/modules/plugin_module/manager.py:375-379,376,728,746,790,802` → `angelus/modules/tool_module/tool_registry.py:86,143` | observed（**本轮新增**） |
| `angelus.jsonStore.writer` | acquire-while-held（**家族内不同键**） | `angelus.jsonStore.writer` | 键 A = `settings/mcp-servers.json`，键 B = `secrets/mcp/<id>.json`，方向恒为 A → B | `replace`：124（A，块 124-165）→ 127（B，块 127-165）；`update_credentials`：228（A，块 228-266）→ 231（B，块 231-266）。`create`（103-107）、`remove`（170-173、175-177、184-190 三段互不嵌套）、`set_probe`（199-209）、`write_bindings`（335-360）、`write_pending`（404-411）都是单层。模块 docstring 14-21 自述「唯一嵌套是 catalog 锁包住 secret 锁，且只有这个方向」 | `angelus/modules/mcp_module/store.py:124,127,228,231` | observed |
| `angelus.app.sessionDelete` | wait-for → 删除池线程 | `angelus.mcp.service` / `angelus.store.sessionHandler` / `angelus.jsonStore.writer` | 每 session 删除；`_delete_pool` 有界 2 线程 | `_delete_pool.submit(self._run_delete, ...)`（104）后由池线程执行 `delete`（690-718）：711 `mcp_service.invalidate`（本体 751-770：`_detach_bridges` 670-734 + `_release_bridges` 736-749，两者都在其它锁之外）、715 `workspaces.remove_legacy_session`（`workspace_catalog.py:411` 的独立键）、716 `workspaces.remove`、717 `sessions.remove`。删除锁（`angelus.app.sessionDelete`）只保护操作表（102-103、108-136），不在锁内等待 | `angelus/modules/application_module/session_service.py:104,122-136,690-718` | observed |
| `angelus.app.execution.checkpoint` | （无跨子模块嵌套） | — | — | 上一版的 `checkpoint → console.state` / `→ exec.attempt` / `→ llmfetcher.swarm.graph.topology` 三条边已随临界区收缩消失：`live_view`（344）、`attempt.snapshot()`（351）、`console.blueprint()`（358）、`commit_checkpoint`（360）都在 333 释放之后 | `angelus/modules/application_module/execution_service.py:331,333,344,351,358,360` | observed |

### 本轮从本表移除的行（说明去向，避免断链与误读）

「原」列的行号是**上一版文档的引用**，只作历史对照；「现状（observed）」列的行号按当前 HEAD 核定。

| 原行 | 处置 | 现状（observed） |
|---|---|---|
| `angelus.exec.attempt` → acquire-while-held → `angelus.exec.traceBuffer`（原 `execution_attempt.py:381,413-438`） | **已失效**，且两端同属 execution_module → 权威记录下移到 [execution_module/LOCK_RELATION.md](execution_module/LOCK_RELATION.md) | `mark_interrupted` 的内存提交在 `with self._lock:`（416-424），`_stream.flush()` 在 426（锁外），`journal.append` 在 431-433（`_lifecycle_lock` 内、`_lock` 外），`_write_manifest()` 在 434；`_run` 的终态块（454-485）同样只在 455-473 的 `_lock` 内提交内存字段（注释 456-458），`_stream.close()` 在 487、`_write_manifest()` 在 494 都在锁外 |
| `angelus.exec.attempt` → wait-for → `traceBuffer` 写线程 join（原 `execution_attempt.py:433`） | **已失效**（关闭不在 attempt 锁内），归属同上 | `self._stream.close()` 现在是 487，位于 454-485 的临界区之外 |
| `angelus.exec.attempt` → wait-for（条件变量）→ 浏览器审批（原 `execution_attempt.py:223-244,289,321`） | 两端同属 execution_module → 下移 | 条件块现在是 246-259、266-272、289-320、324-325、329-331、337-344（同一把 `_mcp_approval_condition`，其底层 mutex 就是 `_lock`），权威记录见 [execution_module/LOCK_RELATION.md](execution_module/LOCK_RELATION.md) |
| `angelus.app.execution.checkpoint` → wait-for（非阻塞）→ 自身（原 `execution_service.py:286-287`） | 同属 application_module → 下移 | 现在 `checkpoint_lock.acquire(blocking=False)` 是 `angelus/modules/application_module/execution_service.py:313`，见 [application_module/LOCK_RELATION.md](application_module/LOCK_RELATION.md) |
| `angelus.app.sessionArchive` 旧行「整包导出/校验/导入全程串行」 | **已失效** | 见本文件「本轮变更摘要」与 [application_module/LOCK_RELATION.md](application_module/LOCK_RELATION.md) |

### 已记录的历史倒置（保留证据，不抹除）

`.modular/checkpoint-concurrency-fix.md`（2026-12-23）记录了真实事故：某会话在第 21 轮后全部接口超时。根因是**同步事件回调中的锁顺序反转**：

- `执行检查点快照线程`：`checkpoint_lock → Console（blueprint/live_view）`
- `dispatch_agent`：`Console.transaction → 同步触发事件回调 → checkpoint_lock`（阻塞等待）

第一轮修复（HEAD `2d7a8ca`）把获取改为非阻塞（`acquire(blocking=False)`，抢不到就跳过本次检查点），因此 `console → checkpoint` 的阻塞边当时已不存在。后续修复进一步把 Console 与 attempt 的读取整体移出检查点临界区：现在 `checkpoint_lock` 只在 313-333 之间持有，块内只有认领动作，`live_view`/`project`/`blueprint`/`commit_checkpoint` 都在锁外（observed，`angelus/modules/application_module/execution_service.py:313-333,344-365`）。历史倒置的**两条边都不再存在**，保留本节作为「必须保持非阻塞获取 + 临界区不得再扩张」的依据。

## 顺序约束

| 等级 | 规则 | 依据 |
|---|---|---|
| observed | `console.state → admission.sessionExecutor`（先 Console 后执行准入） | 两处源码注释：`angelus/modules/application_module/swarm_graph_service.py:268`、`angelus/modules/mcp_module/service.py:298` |
| observed | `console.state → admission.sessionExecutor → angelus.mcp.service` 是 `replace_bindings` 的唯一三层嵌套 | `angelus/modules/mcp_module/service.py:299,302,305,317-319` |
| observed | `angelus.app.execution.checkpoint → angelus.app.execution.checkpointClaim`（本模块内部，见 [application_module/LOCK_RELATION.md](application_module/LOCK_RELATION.md)）；反向只发生在门释放之后 | `angelus/modules/application_module/execution_service.py:313,314,331,333,370` |
| observed | 流式传输 / 桥接类关闭（`_release_bridges`、`bridge.close()`、runtime `drain`）不得在 console 或准入临界区内执行 | `angelus/modules/mcp_module/service.py:298-300,663-667,736-749` |
| observed（本轮更正） | `angelus.jsonStore.writer` 是**叶子锁**：「持它时不得再取任何其它 Angelus 锁，调用方必须先释放自己的状态锁」 | `angelus/modules/settings_module/json_store.py:12-16`（模块 docstring）与 189-193（`document_write_lock` 的 Ordering rule） |
| observed（**已登记例外**） | 存在 `angelus.store.pluginManager → angelus.jsonStore.writer` 的嵌套；方向恒为 状态锁 → writer 锁，未见反向 | `angelus/modules/settings_module/json_store.py:26-28`；`angelus/modules/plugin_module/manager.py:347,357,401,436` |
| observed（**已登记例外，本轮新增**（T-CONC-10）） | 存在 `console.state` / `admission.sessionExecutor → writer` 的嵌套（写入 `sessions/<id>/mcp-bindings.json`）：方向是允许的（状态锁 → 叶子），违反「store 必须在取 writer 锁前释放自己的状态锁」这半条约定；按 T-CONC-10 选择**登记**而非移出锁：校验（306-314）与写盘（315）必须与执行启动互斥（`service.py:288-295` 自述），已登记在 `json_store.py:14-16`（与 `PluginManager` 并列） | `angelus/modules/mcp_module/service.py:302,305,315` → `angelus/modules/mcp_module/store.py:335` |
| observed（本轮新增） | `angelus.jsonStore.writer` 家族内存在一对**有序键**：`writer(mcp-servers.json) → writer(secrets/mcp/<id>.json)`，仅 `mcp_module/store.py:119,216` 两处，未见反向 | `angelus/modules/mcp_module/store.py:14-21,119,216` |
| observed（本轮新增） | `angelus.store.pluginManager → angelus.toolRegistry`（仅 load 路径）；`unload` 路径的 `unregister`（410）在 manager 锁**外**取值，不构成嵌套 | `angelus/modules/plugin_module/manager.py:368-372,369,410,716,734,778,790` |
| observed | `angelus.exec.attempt` 的嵌套方向：进入它的是 session / admission / console / SIGINT 路径；未见它向外取 console / 准入 / writer（`_lock` 与 `_lifecycle_lock` 的块全部列在 [execution_module/LOCK_RELATION.md](execution_module/LOCK_RELATION.md)） | `angelus/modules/execution_module/execution_attempt.py:134,359-360,383,455,507-512` |
| observed | `angelus.toolRegistry` 是叶子：`with self._lock:` 的 7 个块（86-105、118-119、143-151、162-163、171-172、180-181、189-192）只读写内存登记表，不调 provider、不做 I/O、不取其它锁；`materialize` 在 118-119 快照后于 122-129 在锁外调 provider（注释 55-59） | `angelus/modules/tool_module/tool_registry.py:55-59,86-105,118-129,189-192` |
| observed（本轮新增） | `angelus.console.taskHistoryGate` 与 `angelus.store.consoleTaskHistory`（同一 `_FileState` 上的两把不同锁）**不嵌套**：`gate` 块（69-71）只包「取序号 + `supplier()`」，文件锁块（73-80）在 `gate` 释放之后；跨仓库边 `gate → llmfetcher.swarm.taskBus`（`TaskBus._condition`）的权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md) | `angelus/modules/console_module/task_history.py:60-80` |
| unresolved | 是否存在「持 writer 锁再取状态锁」的反向路径：本轮只核对了 `angelus/modules/` 子树内的 50 个取锁点与其直接调用方，未对全部 HTTP 路径做闭包分析 | — |

## 风险 / 覆盖

| 风险 | 说明 | 等级 |
|---|---|---|
| `pluginManager → jsonStore.writer`（已登记例外，仍横跨一次 fsync） | `load`（347-366，357 的 `store.put`）、`unload`（425-436，436 的 `store.update`）、`_refresh_record_path`（661，由锁内的 351 / 401 调用）在持 manager `_lock` 时取 writer 锁 → manager 状态锁横跨一次 fsync，正是 `angelus/modules/settings_module/json_store.py:12-16` 要求禁止的形态。当前未见反向（持 writer 锁取 manager 锁）→ 无已观察到的环；但约定与实现不一致 | observed（冲突）+ unresolved（是否需要修） |
| `console.state` / `admission → jsonStore.writer`（**本轮新增，已登记例外**（T-CONC-10）） | `replace_bindings`（`angelus/modules/mcp_module/service.py:302,305,315`）在持 console 事务与执行准入时调 `store.write_bindings` → `angelus/modules/mcp_module/store.py:335` 取 `mcp-bindings.json` 的 writer 锁并做一次 fsync。方向安全（状态锁 → 叶子），代价是一次 fsync 落在 console/准入临界区内。**处置**：登记为例外（`json_store.py:12-16` 的例外清单 + 本文件）——校验（306-314）与写盘（315）必须与执行启动互斥（`service.py:288-295`），把 `write_bindings` 移出两层 guard 会失去该原子性 | observed（冲突，已登记例外） |
| writer 家族内的 `catalog → secret` 有序对 | `angelus/modules/mcp_module/store.py:127,231` 在同一家族内跨两个键嵌套。键不同 → RLocks 不同 → 真实顺序约束；反向未见（静态）。新写者若先取 secret 锁再取 catalog 锁即成环 | observed（无环，但需保持） |
| `angelus.toolRegistry` 加锁后仍存在的嵌套与不对称 | `load` 阶段 3（`angelus/modules/plugin_module/manager.py:375-379`）在 manager 锁内调 `_tool_registry.register`（790）→ 嵌套 `pluginManager → toolRegistry`（方向安全：toolRegistry 是叶子，不回调 manager）。`unload` 阶段 2 的 `unregister` 在 manager 锁**外**（417）→ 同一注册表在 load 时受 manager 锁保护、在 unload 时不受，但注册表**自带** `angelus.toolRegistry` 叶子锁，因此两条路径彼此互斥、也不再与其它线程的读取竞争（上一版「无锁 ⇒ 无互斥」的结论失效） | observed（对称性仍有差异）+ 已缓解 |
| 动态锁池现在有界（上一版「无淘汰 / 只增不减」已失效） | 8 个池（R5-5 删除 sessionMemory 池后）统一用 `LockPool`（默认上限 256，`ANGELUS_LOCK_POOL_LIMIT`，构造时读一次）与 `SharedObjectPool`（弱引用，随最后持有者释放）。**被持有/等待的条目（pinned）不淘汰**，`_prune`（`angelus/lock_pool.py:194-209`）在全部 pinned 时直接返回（206-207）→ 上限只约束空闲条目，同时活跃 key 数仍是实际锁数的来源（未知）。`shared()` 的 `factory()` 在守卫内执行（420），叶子性依赖契约。`_prune` 的「无可淘汰条目」答案用私有 `_MISSING` 哨兵（86）而不是 `None`，因为 `None` 是合法可哈希键（72a2bdc 修复） | observed（本轮更正） |
| `write_json` 已被 writer 锁全量覆盖（**R5-5 修正，上一版结论作废**） | 上一版「仍有一处直接调 `write_json` 而不取 `document_write_lock`：`session_memory_module/store.py:74,75,112`（都在 `angelus.store.sessionMemory` 状态锁内）」**已失效**：R5-5 把这三处直写改走文档级 `document_write_lock` 并整体删除 `angelus.store.sessionMemory` 状态锁（含 `_SESSION_LOCKS` 池、`_lock_for_path`、`_lock_for`）——`with document_write_lock(pointer):` 于 `angelus/modules/session_memory_module/store.py:62`（块 62-71：63 `read_json(pointer, {})`、64 generation、70 与 71 两次 `write_json`）、`with document_write_lock(path):` 于 102（块 102-110：108 `path.exists()`、110 `write_json`）。更早两处同样已修：`angelus/modules/context_version_module/store.py` 的 `_snapshot` 改为 `publish_json`（525，在状态锁外）、`angelus/modules/mcp_module/store.py` 的直写改为 writer 叶子锁（`with document_write_lock(path):` 335，以及 `_write` 479 与 `_write_secret` 506 的 `with self._catalog_lock:` / `with self._secret_lock(...)`）。**现状：`angelus/modules/` 子树内已无绕过 writer 锁的 `write_json`**。另有 `_write_json_atomically` 家族走自己的原子写（定义 `angelus/modules/execution_module/checkpoint_store.py:24`，调用点 `angelus/modules/execution_module/checkpoint_store.py:173,191`、`angelus/modules/console_module/console_state.py:122`、`angelus/modules/console_module/task_history.py:79`、`angelus/modules/note_module/policy.py:125`、`angelus/modules/execution_module/execution_attempt.py:608`、`angelus/modules/execution_module/reconcile.py:220`（启动期，依据注释 213-219）、`angelus/modules/execution_module/trace_store.py:62`）→ **不要**把 `angelus.jsonStore.writer` 读成「所有 JSON 写都有序」 | observed |
| Console 的 fsync 边界 | 上一版「`ConsoleState.save()` 持 RLock 做原子写 + fsync」已失效：现在由 `_ConsoleWriter.commit`（`angelus/modules/console_module/console_state.py:117-123`，锁 119、写 122）拥有独立的 fsync 边界，文档见 [console_module/LOCK_RELATION.md](console_module/LOCK_RELATION.md)。**本轮补充**：`8c7c890` 之后显式 `console.commit()` 出现在调用方事务内（`swarm_graph_service.py:300,422,476`），这一次 fsync 因此落在 console 状态锁的跨度内（`_ConsoleWriter` 自己的 `threading.Lock`（108/119）仍是独立的一把）；`commit` 会丢弃序号已被磁盘上更新快照超过的那次写（120-121） | observed |
| `sessionMemory` 无状态锁：采集在锁外、写入在文档 leaf writer 锁内（R5-5） | `_context_evidence(root)`（59）与 `_artifacts(root, session_id)`（60）在锁外；`with document_write_lock(pointer):`（62，块 62-71）内只剩「读上一代 generation（63 `read_json`、64）→ 两次 `write_json`（70、71）」；`create_handoff` 在 `with document_write_lock(path):`（102，块 102-110）内做 108 的 `path.exists()` + 110 的 `write_json`。同一 ID 下仍有 30s 级 SQLite 等待，但发生在锁外 | observed |
| `MCPStore` 的锁粒度改由 writer 家族承担 | `MCPStore.__init__` 缓存两个 writer 句柄（`mcp_module/store.py:79-80`），`_secret_lock`（523-525）与 `write_bindings`（335）按需 `borrow` 句柄；句柄不 pin，所以持有 `MCPStore` 不会让池条目常驻。删改 `remove`（168-190，170-173 catalog、175-177 secret、184-190 bindings）在锁内做整份 bindings 的读-改-写 | observed（详见 [mcp_module/LOCK_RELATION.md](mcp_module/LOCK_RELATION.md)） |
| 存储守卫覆盖面 | 除本轮逐行核对的家族外，其余 `angelus.store.*` 只确认到构造点与 `with` 形态 | unresolved |

## 临界区与锁粒度

- 审计范围（主仓 HEAD `608688c`；行号本轮按当前 HEAD 重核）：`settings_module/json_store.py`、`context_version_module/store.py`、`plugin_module/{manager.py,store.py}`、`tool_module/tool_registry.py`、`mcp_module/store.py`、`knowledge_module/{tool_provider.py,knowledge_store.py,injection.py}`、`attachment_module/store.py`、`connector_module/connector_store.py`、`external_agent_hub_module/store.py`、`note_module/policy.py`、`settings_module/{profile_store.py,session_preferences.py}`、`workspace_module/workspace_catalog.py`、`session_memory_module/store.py`、`session_module/session_handler.py`、`platform_module/system_resource_manager.py`。**未执行**运行时测量：无耗时、无实例数、无竞争频率结论。
- 本节登记 C 区 store 类锁、共享写锁家族与新加的 `angelus.toolRegistry`；`angelus.admission.sessionExecutor` 仅作为被引用的外层守卫出现，归属文档是 [swarm_module/LOCK_RELATION.md](swarm_module/LOCK_RELATION.md)。
- 临界区跨度按源码缩进判定：`with` 行到同缩进的下一行之前；池化锁的「获取点」指 `with <handle>:` 的行号（`borrow` 只是建句柄，不取锁、不加 pin）。
- **共同事实（observed）**：`write_json`（`angelus/modules/settings_module/json_store.py:285-318`）不是纯内存写入——294 `mkdir`、295 `mkstemp`、300-301 `flush`/`os.fsync`、302 `_replace_published`（其内 71-92 的 `os.replace` + Windows 重试）、303-311 POSIX 目录 `fsync`；`read_json`（223-244）整文件读取。`angelus.jsonStore.writer` 的存在意义正是「把这个 fsync 边界收进一把叶子锁，使 store 状态锁不再横跨它」（模块 docstring 8-28、`document_write_lock` 的 Ordering rule 273-280）。R5-2 起 `write_json`/`read_json` 还会对 Windows 的瞬时共享冲突做有界重试（`_replace_published` 71-92、`_read_document_text` 94-116、`_RETRY_ATTEMPTS = 20` 53）。
- **结论摘要（本轮更正）**：10 个 per-store 状态锁已删除并改为 `angelus.jsonStore.writer`（**按设计**锁内跨 fsync，即该锁的职责）；其余家族里 `knowledgeTools` 与 `sessionHandler` 紧凑；`contextVersion` 的读改写-提交仍在状态锁内，但其 revision 落盘已移出状态锁（`_snapshot` → `publish_json`）；`sessionMemory` **已无状态锁**（R5-5 整体删除，写路径落在文档级 leaf writer 锁内：62 与 102）；`pluginManager` 的插件代码执行已移出锁，但 `_publish`（含 `toolRegistry` 注册）与 `store.put` 仍在锁内；`platformDialog` 在锁内 `subprocess.run` 且**无 timeout**（原判不变）；本轮新增的 `angelus.toolRegistry` 紧凑且是叶子。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.jsonStore.writer` | 文档的「读-改-写 → fsync → replace」整段；池登记表由 `angelus.lockPool`（`angelus/lock_pool.py:158-180`）保护 | 50 处 `with`（49 处直接 + 1 处 `publish_json` 入口），**逐点列在下一小节** | 逐点跨度见下一小节 | **有**：每个块内一次整文件读 + 一次 `write_json`（fsync + replace + POSIX 目录 fsync）；`attachment` 的 112-131 还含 `mkdir`、`mkdtemp`、两次文件写与 `rmtree` | 「按设计偏大」（锁即 fsync 边界） | observed |
| `angelus.store.contextVersion` | 单 Agent 活上下文指针 `context_editing`、`context-revisions/*.json`、SQLite `messages`/`archive`/`tool_results` | 187（`inspect`）、301（`apply` 决策）、340（`restore` 决策）、539（`_activate_if_current`） | 187-190、301-317、340-341、539-543 | 有：`_messages()`/`_metadata()`（459-463 → 452-457 → `read_context_metadata`：`llmfetcher/context_handlers/durable.py:461-468`，含 463 的 `read_text` 与 307-314 的只读 SQLite `BEGIN`）；539-543 的激活段含 `_activate`（582-642）：`activate_edit`（600）或裸 `sqlite3.connect(..., timeout=30)` + DELETE/INSERT/`commit()`（606-633）与 `linear.save`（642）。**已移出锁**：`_persist()`（186、300、339）、`_archive_projection()`（191）、`_revision_history()`（200/203-228）、`_snapshot`（324、326、351 → 525 的 `publish_json`）、`_decode_revision`（346）、`_discard_revision`（334、358）、`_withdraw_revision_documents`（331、355） | 偏大（读-判定-提交必须整体串行：`apply`/`restore` 的 `expected_revision_id` 乐观检查在 305 与 540 复检）。但**不再是进程单锁**，且 fsync 已不在状态锁内 | observed |
| `angelus.store.pluginManager` | `_loaded: dict[str, LoadedPlugin]`（175）、`_revision`（178）、`_pending: dict[str, _PluginJob]`（177） | 193（`_bump`）、224（`_release`）、340（`load` 阶段 1）、368（阶段 3）、390（`unload` 阶段 1）、418（阶段 3）、442（`materialize_context_providers`） | 193-194、224-227、340-359、368-372、390-403、418-429、442-443 | 有：`store.get`（341、391）、`store.put`（350）、`store.update`（429，其内投影 `_disabled_record` 在 writer 锁内执行）、`load_manifest`（345、395）、`_registration`（369 → 716 → 734 → 778/790 的 `toolRegistry` 锁，内存操作）。**已移出锁**：`_prepare_load`（365 → 702 `exec_module`、705 `mkdir`、706 `setup`）、`unload` 阶段 2（408-417：410 `unregister`、413 `teardown()`、417 `_remove_plugin_modules`）；`_await_pending`（196-212）的 `done.wait()`（212）在锁外 | 中等：锁内仍有 fsync（`store.put` / `store.update`），但不再执行插件 `setup`/`teardown` | observed |
| `angelus.toolRegistry` | `_providers`（64）、`_categories`（65）、`_definitions`（66）、`_revision`（67） | 86、118、143、162、171、180、189 | 86-105（`register`）、118-119（`materialize` 只取快照）、143-151（`unregister`）、162-163（`revision`）、171-172（`definitions`）、180-181（`categories`）、189-192（`catalog` 只取快照） | 无（纯内存字典读写；provider 调用在 122-129 的锁外，`ToolCatalog` 构造在 193-201 的锁外） | 紧凑（叶子） | observed |
| `angelus.store.knowledgeTools` | `_stores: dict[Path, KnowledgeStore]`（30） | 42、47 | 42-43、47-48 | 无（`get` 与 `setdefault`，`root.resolve()` 36 与 `KnowledgeStore(root)` 46 都在锁外） | 紧凑 | observed |
| `angelus.store.platformDialog` | 无共享字段，锁本身就是「同时只允许一个系统对话框」的互斥（40） | 45 | 45-58 | 有：`subprocess.run`（47-54）**未传 `timeout`**，等用户操作，可无限期阻塞 | 偏大且必须偏大（串行化即语义），缺超时上界 | observed |
| `angelus.store.sessionHandler` | `_sessions: dict[str, Session]`（151） | 176、184、203、215、227、242、251、260 | 176-178、184-190、203-204、215-216、227-228、242-243、251-252、260-262 | 无 | 紧凑 | observed |
| `angelus.store.consoleTaskHistory` | 共享 `_FileState`（10-27，含 `gate` 25、`lock` 26 与 `written` 27） | `load` 52（块 52-58）、`capture` 的 `gate` 块 69-71 与 `lock` 块 73-80 | 52-58、69-71、73-80 | 有：`load` 内 `read_text`（55）；`capture` 内 `mkdir`（78）+ `_write_json_atomically`（79，含 fsync）。`supplier()`（71）在 **`gate` 内、文件锁外**：`gate` 只排序「取序号 + 读实时状态」且自身无 I/O，文件锁只包住写盘；`written` 序号比较（74）丢弃被更新快照超过的写 | 见 [console_module/LOCK_RELATION.md](console_module/LOCK_RELATION.md)；家族 `angelus.console.taskHistoryGate` 见 [../LOCK_RELATION.md](../LOCK_RELATION.md) | observed |

### `angelus.jsonStore.writer` 的 50 个获取点（逐点核定）

- **直接取锁（49 处，`with <handle>`；句柄来自各 store 缓存字段或 `document_write_lock(...)`）**：
  - `angelus/modules/attachment_module/store.py:112`（跨度 112-131；键 = store root 目录）
  - `angelus/modules/connector_module/connector_store.py:116`（116-128）、`140`（140-154）、`160`（160-169）；键 = `connectors.json`（句柄 101）
  - `angelus/modules/external_agent_hub_module/store.py:58`（58-61）、`73`（73-79）；键 = `agents.json`（句柄 27）
  - `angelus/modules/knowledge_module/injection.py:129`（129-141）、`149`（149-150）、`155`（155-159）
  - `angelus/modules/knowledge_module/knowledge_store.py:107`（107-115）、`201`（201-205）；句柄 57
  - `angelus/modules/note_module/policy.py:122`（122-125）
  - `angelus/modules/plugin_module/store.py:68`（68-71）、`93`（93-100，`update` 的投影在 writer 锁内执行）；句柄 37
  - `angelus/modules/settings_module/profile_store.py:159`（159-203，块内 202 的 `publish_json` 同键重入）、`213`（213-217）
  - `angelus/modules/settings_module/session_preferences.py:115`（115-122）、`126`（126-137）；句柄 104
  - `angelus/modules/workspace_module/workspace_catalog.py:62`（62-69）、`77`（77-86）、`100`（100-107）、`111`（111-123）、`142`（142-149）、`159`（159-168）、`192`（192-207）、`212`（212-220）、`224`（224-234）、`238`（238-248）、`252`（252-269）、`277`（277-290）、`303`（303-327）、`331`（331-344）、`365`（365-391）、`411`（411-412）；句柄 48，411 用独立键
  - `angelus/modules/mcp_module/store.py:103`（103-107）、`124`（124-165）、`127`（127-165，家族内嵌套的 secret 锁）、`170`（170-173）、`175`（175-177）、`184`（184-190）、`199`（199-209）、`228`（228-266）、`231`（231-266，家族内嵌套的 secret 锁）、`335`（335-360）、`404`（404-411）、`479`（479-482）、`506`（506-513）；句柄 79-80、525
  - `angelus/modules/session_memory_module/store.py:62`（62-71；键 = `sessions/<id>/memory-manifest.json`，句柄就地构造）、`102`（102-110；键 = `sessions/<id>/handoffs/<handoff_id>.json`）——**R5-5 新增**
- **经 `publish_json`（4 处调用 + 1 处入口）**：`angelus/modules/settings_module/profile_store.py:97`、`124`、`202`、`angelus/modules/context_version_module/store.py:525`，统一进入 `angelus/modules/settings_module/json_store.py:329`（跨度 329-330）。
- 合计 49 + 1 = **50 个 `with` 取锁点**（静态计数，不等于运行时锁数量；同一时刻活跃 key 数未知）。
- 键的两类语义：**文档路径**（绝大多数，如 `registry.json`、`connectors.json`、`mcp-servers.json`、`context-revisions/<id>.json`）与**存储根目录**（`angelus/modules/attachment_module/store.py:112` 用 `self.root`，其 `_ensure_root` 的 docstring 明确「调用方持有 per-root 叶子写锁，故此处不再取任何锁」）。两类不同键不可互认。

### `angelus.jsonStore.writer`

- **受保护状态与不变量**（observed）：不保护内存字段，而是「同一文档（或同一存储根）的读-改-写整段」——`document_write_lock`（`angelus/modules/settings_module/json_store.py:249-282`）按 `os.path.normcase(str(path.resolve()))`（282）向 `_WRITER_LOCKS`（246）`borrow` 一个句柄。不变量：写者必须先取本锁再读盘，因此「后算出的旧内容」不可能在锁外覆盖新一代（源码 docstring 266-271）。
- **池**（本轮变更，observed）：`_WRITER_LOCKS = LockPool("json_store.document_write_lock")`（246）；键的解析在 `with` 时完成；空闲条目按 LRU 淘汰（默认上限 256）；`borrow` 不 pin，因此 `self._write_lock` 这类缓存字段（`angelus/modules/connector_module/connector_store.py:101`、`angelus/modules/external_agent_hub_module/store.py:27`、`angelus/modules/knowledge_module/knowledge_store.py:57`、`angelus/modules/plugin_module/store.py:37`、`angelus/modules/settings_module/session_preferences.py:104`、`angelus/modules/workspace_module/workspace_catalog.py:48`、`angelus/modules/mcp_module/store.py:79-80`）不会让池条目常驻。上一版「池无淘汰」的分池守卫已不存在（守卫是 `angelus.lockPool`）。
- **锁内 I/O 或阻塞**（observed）：每块一次 `read_json`（整文件）+ 一次 `write_json`（285-318：`mkstemp` + `fsync` + `os.replace` + POSIX 目录 `fsync`）。`attachment` 的 112-131 还含 `mkdir`、`mkdtemp`、两次文件写与 `rmtree`。无网络、无 `join`、无 `sleep`、无 `Condition.wait`。
- **异常与取消路径**（observed）：全部 `with`。`write_json` 自身在 312-317 用 `except BaseException` 删除临时文件后重抛，故失败不会留下半截文档，锁由 `with` 释放。
- **自嵌套（重入）**（observed）：`publish_json`（320，`with` 于 329-330）内调 `write_json` 不再取锁；`injection.py` 的 `add`（149）与 `remove`（155）在持锁时调 `set_pins`（129 重入同一 RLock）与不取锁的读 → 同键重入，允许（RLock 的存在理由，见 `document_write_lock` 的 Returns 段 257-271）。`mcp_module/store.py` 的 `_write`（479）与 `_write_secret`（506）也被外层同名键的块重入（`replace` 的 124/127、`update_credentials` 的 228/231）。
- **嵌套获取**（observed）：
  - `angelus.store.pluginManager` 在持自己 `_lock` 时调 `store.put`（`angelus/modules/plugin_module/manager.py:357`（`with` 347-366））与 `store.update`（436（`with` 425-436）），以及经 661 的 `_refresh_record_path` 由 351 / 401 触发 → **已登记例外**。
  - **本轮新增，已登记例外（T-CONC-10）**：`angelus.console.state` / `angelus.admission.sessionExecutor` 在 `replace_bindings` 持锁期间调 `store.write_bindings`（`angelus/modules/mcp_module/service.py:302,305,315` → `angelus/modules/mcp_module/store.py:335`）。
  - **本轮新增，家族内**：`writer(mcp-servers.json) → writer(secrets/mcp/<id>.json)`（`mcp_module/store.py:127,231`）。
  - 其余取锁点（含本轮新增的 `context_version_module/store.py:525`，它在状态锁之外）未见外层 Angelus 状态锁（observed 静态，未做全调用图闭包）。
- **未覆盖的写路径**（observed）：**无**（R5-5 之后）。`angelus/modules/` 子树内所有 `write_json` 都在本族锁内（`session_memory_module/store.py` 的 62 与 102 是最后两处）；剩下的 `_write_json_atomically` 家族不属于本族，见「风险 / 覆盖」。
- **粒度评估**：「按设计偏大」——锁的职责就是包住一次 fsync。评估重点不在缩短，而在于「是否所有写者都取同一键」以及「是否有状态锁横跨它」。
- **建议（proposed，不改码）**：
  1. **已实施（T-CONC-10）**：`json_store.py:14-16` 的例外清单已补齐，登记 `console.state` / `admission → writer`（mcp bindings）；不采用「移出锁」方案（写盘须与校验同处两层 guard 内）。
  2. `attachment` 用**存储根目录**而其余用**文档路径**作键：若将来有 store 既写根目录下的子文档又写根目录键，两者是不同键 → 需在注释里固定「谁用哪类键」。
  3. 家族内 `catalog → secret` 的顺序必须保持（或改成一个键），否则新增写者先取 secret 再取 catalog 即成环。

### `angelus.store.contextVersion`

- **受保护状态与不变量**（observed）：单 Agent 的 `context_editing.revision_id` 指针、`context-revisions/*.json` 与 SQLite `messages` / `archive` / `tool_results`。`self._lock = _context_lock(self.path)`（`angelus/modules/context_version_module/store.py:173`）；不变量：`apply`/`restore` 以 `expected_revision_id != current` 做乐观并发检查（305、342），并在激活前的同一临界区内**复检**（`_activate_if_current` 539-543 的 540）。
- **锁池**（observed）：`_CONTEXT_LOCKS = LockPool("context_version_module.context_locks")`（649），`_context_lock(path)`（652-668）按 `path.resolve()`（668）`borrow` 句柄；注释 663-667 说明「同一 Agent 的多个 store 共享一把锁，不同 Agent 互不争用；池进程本地且有界，空闲条目可淘汰」。
- **获取点与临界区跨度**（observed）：187-190（`inspect`：`_messages()` + `_metadata()` 配对）、301-317（`apply` 的决策段）、340-341（`restore` 的决策段）、539-543（`_activate_if_current`）。
- **锁内 I/O 或阻塞**（observed）：`_metadata()`（459-463）→ `_pointer()`（452-457）→ `read_context_metadata`（`llmfetcher/context_handlers/durable.py:461-468`：463 的 `read_text` + 307-314 的只读 SQLite `BEGIN`），因此 187-190 / 301-317 / 340-341 都含一次 durability 读；539-543 的 `_activate`（582-642）含 `activate_edit`（600）或裸 `sqlite3.connect(..., timeout=30)` + DELETE/INSERT/`commit()`（606-633），以及 642 的 `linear.save(self.path)`。阻塞上界（静态，未测量）来自 `timeout=30`（606）。
- **已移出锁**（observed，本轮变更）：`_persist()`（186、300、339）在取锁前；`_archive_projection()`（191）与 `_revision_history()`（200/203-228）在锁外；`_snapshot` 的落盘（324、326、351 → 525 `publish_json`）在状态锁之外并改用自己的叶子 writer 锁——**上一版「`_snapshot` 在状态锁内 `write_json`（490）」与建议「把落盘移出状态锁」均已失效/已实施**；`restore` 的 `_decode_revision`（346）与 stale 判断第一段（341-342）在锁外，随后 539-543 复检；`_discard_revision`（334、358 → 545-557）与 `_withdraw_revision_documents`（331、355 → 559-580）都在锁外。
- **未覆盖该锁的读路径**（observed）：`search_archive`（230-266）与 `read_archive`（268-291）不取锁（依赖「revision 文档不可变 + 原子替换」）；`_revision_history`（203-228）同样无锁。因此它们可在 `_activate` 改写 SQLite 期间读取 archive/tool_results，分页跨多个语句、无显式事务，可能观察到跨提交时刻的混合视图（inferred，需运行时验证）。
- **异常与取消路径**（observed）：`_activate` 的 `sqlite3.Error/OSError/ValueError` 转成 `ContextVersionError`（601-602）；裸连接分支用 `closing(...)` 保证关闭（606）；异常时锁由 `with` 释放；`apply`/`restore` 的 `except BaseException` 会 `_withdraw_revision_documents`（330-332、354-356），但已落盘且被指针引用的 revision 仍可能没有对应激活（「悬空 revision」，inferred）。
- **粒度评估**：**偏大**（决策 + 激活串行，且激活段含 SQLite 与 `linear.save`），但已按 Agent 分池、fsync 已移出。
- **建议（proposed，不改码）**：`_activate` 的动作（606-633 的 DELETE/INSERT 与 642 的 save）是决策的结果，无法简单移出；若要缩短，可把 582-642 的「读指针 → 计算」移到 539 的临界区之外（当前 `_pointer()` 在 589 也在锁内），锁内只保留 540 的复检与一次提交。

### `angelus.store.sessionMemory`（**R5-5：状态锁已整体删除 ⇒ 本小节无 store 状态锁**）

- **无 store 状态锁**（observed）：`_SESSION_LOCKS` 池、`_lock_for_path`（旧 32-43）、`_lock_for`（旧 53-55）与 `lock_pool` import 已全部删除；`angelus/modules/session_memory_module/store.py` 现在只剩 `SessionMemoryStore`，模块 docstring 1-15 自述「每个文档的写入都落在它自己的叶子 writer 锁内，故不存在 store 状态锁，也没有任何 Angelus 状态锁跨越 `write_json` 内的 fsync」。
- **写入落在文档级 leaf writer lock 内**（observed）：`snapshot` 的 `with document_write_lock(pointer):`（62，块 62-71）包住 「63 `read_json(pointer, {})` → 64 generation → 70 `write_json(memory-manifest.<n>.json)`、71 `write_json(pointer)`」；`create_handoff` 的 `with document_write_lock(path):`（102，块 102-110）包住 108 `path.exists()` 与 110 `write_json`。键 = `os.path.normcase(str(path.resolve()))`（`angelus/modules/settings_module/json_store.py:282`），因此本 store 与任何其它写同一指针文档的写者（例如直接调 `document_write_lock` 的测试）天然互斥。
- **不变量**（observed）：manifest 的 `generation` 单调（63-64 读上一代 +1；上一代与下一代文档在同一把指针锁内发布，故并发 `snapshot` 得到不同且单调的代）；handoff 不可变（108-109 存在即抛 `SessionMemoryError`，检查与发布同临界区）。
- **无锁读**（observed）：`manifest()`（74-87）与 `read_handoff()`（113-124）不取任何锁（注释 75-80、114-117）——依赖原子 rename 发布的完整文档 + 文档一旦发布即不可变；`manifest` 未命中且未指定 generation 时回落到 `self.snapshot(...)`（86），该回落自带自己的短临界区。
- **采集在锁外**（observed）：`_context_evidence(root)`（59）与 `_artifacts(root, session_id)`（60）都在取锁之前；`create_handoff` 先在 94 调 `snapshot(session_id)`（不持锁）再自行取锁（102）→ 两个临界区互不嵌套。
- **异常与取消路径**（observed）：`sqlite3.Error/OSError` 在 `_context_evidence` 内被吞掉并跳过该 agent（253-254）；`write_json` 抛错时锁由 `with` 释放（指针与 generation 文档可能只发布了一部分，inferred）。
- **粒度评估**：按设计偏大——锁即 fsync 边界（指针文档一把锁承担「读上一代 + 两次发布」）；不再有状态锁横跨它。
- **建议（proposed，不改码）**：无进一步缩小方向（两次 `write_json` 必须同临界区，否则并发 snapshot 会丢更新）；另注意 66-69 的注释说明 generation 文档「派生自同一次读且发布后不可变」，故它不再额外取自己的 writer 锁。

### `angelus.store.pluginManager`

- **受保护状态与不变量**（observed）：`_lock`（`angelus/modules/plugin_module/manager.py:180`，RLock）保护 `_loaded: dict[str, LoadedPlugin]`（179）、`_revision`（182）与作业表 `_pending: dict[str, _PluginJob]`（181）；`_bump`（198-201）是 `_revision` 的唯一自增点。
- **两阶段作业机（observed）**：类文档（`PluginManager` 类 docstring）明确「锁只认领与释放 per-plugin 生命周期槽位并改持久/宿主状态，插件导入、`setup`、`teardown` 与模块清理都在锁外」。
  - 认领：`load` 的 347-366（`pending is None` → 364-365 写入 `_PluginJob("loading", get_ident())`）与 `unload` 的 397-410（407-409 写入 `_PluginJob("unloading", ...)` 并 `pop` 出 `_loaded`）。
  - 串行化：`pending` 非空时 `_await_pending`（203-219）在**锁外** `done.wait()`；若 `pending.owner == get_ident()` 则 210-211 抛 `RuntimeError`（避免等自己）——使「同线程重入生命周期调用」快速失败而不是自锁（observed）。
  - 释放：`_release`（221-233）在锁内摘 `_pending`（232-233）并 `job.done.set()` 唤醒等待者。
  - 每插件私有字段：`_PluginJob`（125-137）只有 `state`、`owner`（线程 ident）与 `done`（`Event`）。
- **获取点与临界区跨度**（observed）：200-201（`_bump`）、231-233（`_release`）、347-366（`load` 阶段 1）、375-379（阶段 3）、397-410（`unload` 阶段 1）、425-436（阶段 3）、449-450（`materialize_context_providers` 只复制元组）。
- **锁内 I/O 或阻塞**（observed）：`store.get`（348、398）、`store.put`（357）、`store.update`（436）、`_refresh_record_path`（351、401，可能触发 661 的 `store.put`）、`_publish_prepared`（376 → 728 → 746 `_publish` → 790 的 `_tool_registry.register`，失败时 802 `unregister`）。
- **已移出锁**（observed）：`_prepare_load`（372，本体 676-727）——`spec.loader.exec_module(module)`、`mkdir`、`entrypoint.setup(runtime)`；`unload` 阶段 2（415-424）——417 的 `_tool_registry.unregister`、420 的 `teardown()`、424 的 `_remove_plugin_modules`。
- **自嵌套（重入）**（observed）：`load` 阶段 3 内 379 调 `_bump`（198-201）→ 两层重入同一 RLock；`unload` 阶段 3 内 429 调 `_bump` 同理。
- **异常与取消路径**（observed）：阶段 2 抛错时 `finally`（380、437-438）释放槽位并 `done.set()`，故失败不会卡住后来者；`_publish_prepared` 失败时 738 清理 `sys.modules` 并抛 `RuntimeError`。**unresolved**：`load` 阶段 1 已在 357 落盘「enabled=True」，若阶段 2/3 失败，记录与 `_loaded` 不一致的中间态仍存在。
- **未覆盖该锁的读路径**（observed）：`revision`（188-196）直接返回 `_revision` 不加锁；`statuses`（263-279）、`active`（281-287）读 `_loaded` 不取锁；`invoke_panel` 的动作处理器在锁外执行。
- **粒度评估**：中等。锁内仍有 fsync（348/357/398/436 的 store 调用）与工具注册（376→790），但不再运行插件代码。`436` 的 `store.update` 把「重读 + 投影 + 重写」整体放进 writer 锁（`angelus/modules/plugin_module/store.py:93-100`，投影必须是不取锁的纯字段改写），因此 teardown 期间别的写者保存的 settings/权限不会被锁外的整条快照覆盖（`8062327` 修复；上一版此路径是整条 `store.put`）。
- **建议（proposed，不改码）**：①把 357 的 `store.put` 与 436 的 `store.update` 移到锁外（与叶子锁约定对齐）；等价性风险见 `angelus.jsonStore.writer` 小节的第 1 条建议——注意 `update` 的「重读 + 投影 + 重写」必须整体原子，搬到锁外会把丢失更新的窗口重新打开。②`_publish`（762-804）里的 `_tool_registry.register`/`unregister` 搬到锁外可进一步缩短临界区——**上一版「为 `ToolRegistry` 自身加锁」的建议已在本轮实施**（`angelus.toolRegistry`），因此搬出的安全性只会更好。

### `angelus.toolRegistry`

- **受保护状态与不变量**（observed）：`_lock`（`angelus/modules/tool_module/tool_registry.py:72`，RLock）保护 `_providers`（64）、`_categories`（65）、`_definitions`（66）与 `_revision`（67）。不变量：ID 唯一（87-101）、类别与定义归属一致（99-101）、`_revision` 随每次增删单调递增（105、151），因此 Agent 工厂的指纹能感知插件生命周期变化（注释 158-161）。源码注释 68-71 把它声明为叶子锁，并写明「观察到的顺序恒为 pluginManager 锁 → 本锁」。
- **获取点与临界区跨度**（observed）：86-105（`register`）、118-119（`materialize` 只复制 provider 元组）、143-151（`unregister`）、162-163（`revision`）、171-172（`definitions`）、180-181（`categories`）、189-192（`catalog` 只取值）。
- **锁内 I/O 或阻塞**：无（observed）。provider 的 `materialize` 调用在 122-129 的锁外（注释 56-59 明确「Provider code is never invoked while the lock is held」），`ToolCatalog` 的组装在 193-201 的锁外。
- **未覆盖该锁**：无内存写路径绕过（`register`/`unregister` 是唯一写者，均在锁内）。`unregister` 缺省即返回（144-146），因此插件 teardown 幂等（注释 140-141）。
- **自嵌套（重入）**：`_getattr__`？——本文件无嵌套取锁点（7 个块互不嵌套，observed）。
- **粒度评估**：**紧凑（叶子）**。
- **建议（proposed，不改码）**：无缩小必要。若要彻底消除 `pluginManager → toolRegistry` 的嵌套，可把 `manager.py:369` 的发布移到阶段 3 的锁外（需要与 370-371 的 `_loaded` 发布设计成同一原子步骤，风险中等）。

### `angelus.store.knowledgeTools`

- **受保护状态与不变量**（observed）：`_lock`（`angelus/modules/knowledge_module/tool_provider.py:31`，RLock）只保护 `_stores: dict[Path, KnowledgeStore]`（30）的查询与登记。
- **获取点与临界区跨度**（observed）：42-43（`get`）与 47-48（`setdefault`）——**两段**，因为 `root.resolve()`（36）与 `KnowledgeStore(root)`（46）在锁外（源码注释 37-41）。
- **锁内 I/O 或阻塞**：无（observed）。
- **未覆盖该锁**：竞态首调可能各构造一个 `KnowledgeStore` 实例，败者在 `setdefault` 被丢弃；两个实例会对同一路径取同一把 `angelus.jsonStore.writer` 键（`KnowledgeStore.__init__` 于 `angelus/modules/knowledge_module/knowledge_store.py:57`），因此持久文档仍按代串行（源码注释 39-41，observed）。
- **粒度评估**：紧凑。
- **建议（proposed，不改码）**：无缩小必要。键随 Session 路径增长，但 `_stores` 本身是进程内字典（未淘汰，与本文件的池讨论无关；**unresolved**：该字典无淘汰）。

### `angelus.store.knowledgeRetrieval`（本轮新增）

- **受保护状态与不变量**（observed）：`RetrievalIndex._lock`（`angelus/modules/knowledge_module/retrieval.py:155`，RLock；类定义 135）保护 `_texts` / `_frequencies` / `_lengths` / `_vectors` / `_document_frequency` / `_total_length`；`RetrievalService._lock`（同文件 384，RLock；类定义 373）只保护 `_indexes: dict[str, RetrievalIndex]`。不变量：`_document_frequency[term]` 等于持有该词的文档数、`_total_length` 等于全部文档词数之和，两者只在 `upsert`/`replace_all`/`delete`/`clear` 内成对更新（`_forget` 337-349 先减后删；`replace_all` 整代替换，不经过 `_forget`）。
- **获取点与临界区跨度**（observed）：`RetrievalIndex`：180（`upsert` 写循环，块 180-192）、234（`replace_all` 换代提交，块 234-241）、253（`delete`，块 253-258）、263（`clear`，块 263-269）、278（`stats`，块 278-284）、312（`search` 打分循环，块 312-333）；`RetrievalService`：399（`index`）、409（`names`）、421（`drop`）。`upsert` 的向量化（`self._embedder.embed`，179）与 `replace_all` 的整代向量化与计数（207-233，`embed` 于 216）都在锁**外**，持锁期间不调用插件或模型。
- **索引重建的串行点**（observed）：`RetrievalIndex.replace_all`（194-241）在锁外算好新代后，只在 234 的块内整体换掉六份状态字典（235-240），所以并发 `search` 只可能看到完整旧代或完整新代，不会看到 `clear` + `upsert` 之间的半截索引（docstring 197-201）。所以重建的代换是原子的，但「谁先谁后」仍由调用方顺序决定；仓内唯一调用点是 `plugins/kb-search/main.py:91`。
- **锁内 I/O 或阻塞**：无（observed）。`search` 的排序（334）在锁外，持锁时只做内存遍历与 BM25 算术。
- **嵌套获取**：无（observed）。两个类都不调用宿主其它服务；`RetrievalScope`（437-486）不持锁，只拼前缀后转调 `RetrievalService.index`。反向未见：`KnowledgeStore._retrieval_index`（128-147）在无锁状态下调用 `RetrievalIndex.upsert`，`plugin_module` 也不在持 `angelus.store.pluginManager` 时取这两个锁（`manager.py:715` 的 `scoped(...)` 不取锁）。
- **粒度评估**：紧凑（叶子）。
- **未覆盖该锁**：`RetrievalIndex` 实例由 `RetrievalService.index` 按名字缓存（`_indexes` 无淘汰），跨 Session 共享；插件经 `PluginRuntime.retrieval`（`angelus/modules/plugin_module/models.py:375`，由 `angelus/modules/plugin_module/manager.py:715` 注入 `scoped(f"plugin.{manifest.name}.")`）拿到的是同一批实例的受限视图。**unresolved**：插件可在 `setup` 之后继续持有 `RetrievalIndex` 引用（`plugins/` 目前未这样用），那时宿主不再有生命周期约束。

### `angelus.store.platformDialog`

- **受保护状态与不变量**（observed）：`_dialog_lock`（`angelus/modules/platform_module/system_resource_manager.py:40`，**非重入 `Lock`**）不保护字段，只保证「同时只有一个 OS 目录选择对话框」（意图由 36-39 的注释说明）。
- **获取点与临界区跨度**（observed）：45-58——`_picker_command`（44）在锁外，`subprocess.run`（47-54）整段在锁内，结果判定（60-）在锁外。
- **锁内 I/O 或阻塞**（observed）：`subprocess.run`（47-54）启动 PowerShell / osascript / zenity / kdialog 并等待退出；**未传 `timeout`**（47-54，observed）⇒ 用户把对话框留在屏幕上就会无限期持锁；同进程内其它 `select_directory` 调用全部排队。
- **异常与取消路径**：`OSError` 转 `SystemResourceManagerUnavailable`（55-58），锁由 `with` 释放；子进程非零退出在锁外判定。
- **嵌套获取**：无非重入锁的重入路径（observed 静态）。源码注释 38-39 自述「本锁不与其它锁组合，因此在此等待不会成环」——这是**注释声明**，本轮未发现反例（observed），但注释不能替代全局核对。
- **粒度评估**：偏大是**必要的**（串行化对话框即语义），**缺超时上界**是实际阻塞风险。
- **建议（proposed，不改码）**：给 `subprocess.run` 增加 `timeout=`（并在超时后终止子进程）。等价性：正常路径（用户选择或取消）不变；风险：超时后对话框进程被终止，用户原本还想选 → 变成报错；需产品确认最长等待，并决定是否 kill 子进程树。

### 未纳入本节的相邻守卫（避免误读）

- `angelus.admission.sessionExecutor`（`angelus/modules/swarm_module/session_executor.py:46`）及其 `idle_edit()`（108-114）的临界区跨度由调用方决定；当前两处取值（`angelus/modules/application_module/swarm_graph_service.py:286-308` 与 `angelus/modules/mcp_module/service.py:305-319`）与粒度记录见 [swarm_module/LOCK_RELATION.md](swarm_module/LOCK_RELATION.md) 与 [mcp_module/LOCK_RELATION.md](mcp_module/LOCK_RELATION.md)。
- `angelus.store.fileService`（`angelus/modules/file_module/file_service.py:18-32`，取锁点 139）不在本节审计范围（唯一临界区 139-163 含 `mkstemp`/`fsync`/`os.replace`，按池化 RLock 串行，observed）。
- `angelus.lockPool`（池守卫）与 `angelus.console.taskHistoryGate`（`console_module/task_history.py:25`）都归属 [../LOCK_RELATION.md](../LOCK_RELATION.md)；本文件只登记 `angelus.lockPool` 作为被嵌套方出现的位置。
