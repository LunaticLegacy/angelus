# application_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)（跨模块边以父文档为准）
- 范围：`angelus/modules/application_module/`；状态 **updated**（本轮按工作树 HEAD `608688c` 重锚了 `execution_service.py` / `session_archive_service.py` / `swarm_graph_service.py` 的全部行号，并登记"图写入的 fsync 已回到调用方回滚范围"这一新不变量）。
- 证据基线：工作树 HEAD `608688c`（本轮相关提交：`8c7c890` 图写入显式 `console.commit()`、`4ed28e0` 导入暂存失败也释放保留、以及 `execution_service.py:297-299` 的锁内 I/O 注释级改动）。手段：静态逐行阅读 + 缩进判定 + `findstr` 逐点核对调用点。**未运行**线程转储、压力测试或死锁复现；下文不含耗时、吞吐、锁实例数或竞争频率测量，也不声明死锁自由。
- 本轮结论摘要（observed）：
  - 本模块**没有新增、删除或改名任何 lock ID**：7 个家族（`checkpoint`、`checkpointClaim`、`sessionDelete`、`agentControl.view`、`agentControl.session`、`agentControl.forceWait`、`sessionArchive`）与它们之间的边都不变。
  - 新增一条**跨模块不变量**（不是本模块的锁）：`swarm_graph_service.py` 的 6 处显式 `console.commit()`（45、300、422、476、530、693）把 Console 状态文件的 fsync 拉回**调用方的回滚范围**，代价是 fsync 重新落在 `angelus.console.state` 的事务跨度内（权威记录见 [../console_module/LOCK_RELATION.md](../console_module/LOCK_RELATION.md)）。
  - `execution_service.py` 的 `checkpoint_lock` / `checkpoint_state_lock` 相关行号整体 +2（新增两行注释），临界区跨度不变；`journal_hook` 不再在每个事件上额外读一次 SQLite（297-299）。
  - `session_archive_service.py` 的 `angelus.app.sessionArchive` 获取点由 8 处中的两处发生位移（1176→1179、1242→1245），并**关闭**上一版的 `token` 未绑定 unresolved 风险（见「风险 / 覆盖」）。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | `execution_service.py::start()` 内局部 `checkpoint_lock`（234） | Lock（非可重入） | 每次 `start()` 一个，即每次执行尝试 | 与 attempt 同生命周期（闭包持有） | observed |
| `angelus.app.execution.checkpointClaim` | `execution_service.py::start()` 内局部 `checkpoint_state_lock`（238） | Lock（非可重入） | 每次 `start()` 一个 | 与 attempt 同生命周期（闭包持有） | observed |
| `angelus.app.sessionDelete` | `session_service.py::_delete_lock`（92）+ `_delete_pool`（94） | RLock + `ThreadPoolExecutor(max_workers=2)` | 每 SessionService | 进程生命周期 | observed |
| `angelus.app.agentControl.view` | `agent_control.py::AgentControlView._lock`（98） | RLock | 每 (SessionRunControl, agent) 视图 | Session 生命周期 | observed |
| `angelus.app.agentControl.session` | `agent_control.py::SessionRunControl._lock`（251） | RLock | 每 Session | Session 生命周期 | observed |
| `angelus.app.agentControl.forceWait` | `agent_control.py::_CombinedForceEvent.wait`（62-83） | Event + `threading.Timer` | 每次等待临时创建 | 等待结束后 cancel | observed |
| `angelus.app.sessionArchive` | `session_archive_service.py::_lock`（633）+ 作业登记表 `_jobs`（634） | RLock + 两阶段作业状态机（`_ArchiveJob`，131-142） | 每 archive service（进程单例）；作业键为 `("session", session_id)` / `("import", import_id)`（662-669） | 进程生命周期；作业条目由 `_end_job` 删除 | observed |

## 本轮变更摘要（相对上一版文档）

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| 图写入：6 处显式 `console.commit()`（含 `_rollback_failures`） | **新不变量**：Console 延迟落盘的失败已被关进调用方的 `try`/回滚范围（`swarm_graph_service.py:300`、`422`、`476`、`530`、`693`），回滚本身也会落盘（45）；本模块**不持有**任何锁在这 6 处（调用方只持 `angelus.console.state` 的事务锁）。跨模块影响（fsync 回到 console 事务跨度）记在 [../console_module/LOCK_RELATION.md](../console_module/LOCK_RELATION.md) | `angelus/modules/application_module/swarm_graph_service.py:45,300,422,476,530,693` |
| `session_archive_service._commit_import`：`sessions_root.mkdir` / `tempfile.mkdtemp` 从 try 外移进 try（1155-1168），`extraction_root` 预初始化为 `None`（1157）、finally 判空（1269-1270） | `angelus.app.sessionArchive` 的 8 个获取点中 2 处位移（1176→**1179**、1242→**1245**）；阶段 2 跨度 1176-1238→**1179-1241**、回滚 1242-1259→**1245-1262**、finally 1265-1267→**1268-1271**。**新增 observed 事实**：暂存准备失败（mkdir/mkdtemp）现在也会走到 finally 释放已保留的 Session 键（`4ed28e0`）；**关闭**上一版的 `UnboundLocalError` unresolved 风险（phase 1 的 `with self._lock:` 在 try 之外，`_begin_job` 冲突时 finally 尚未安装） | `angelus/modules/application_module/session_archive_service.py:1155-1171,1268-1271` |
| `execution_service.py:297-299`：`sequence` 只在 `journal.append` 未返回 `seq` 时才读 `attempt.journal.cursor`（原 `journaled.get("seq", attempt.journal.cursor)` 会在每个事件上求值默认参数、多开一次 Trace store 读） | 锁内 I/O 描述更新：`journal_hook` 的锁外段不再含"每事件一次 SQLite 读"；`checkpoint_lock`（234）与 `checkpoint_state_lock`（238）之后的所有行号 +2（获取点 311→313、收尾段 370→372 等），临界区跨度与边不变 | `angelus/modules/application_module/execution_service.py:297-299` |
| （承上一轮，仍然有效）检查点：`should_commit` 移到取锁之前、`live_view` / `project` / `console.blueprint` / `commit_checkpoint` 移出 `checkpoint_lock` | `angelus.app.execution.checkpoint` 的临界区是"紧凑"；上一版的 `checkpoint → console/attempt/topology` 三条嵌套边仍不成立 | `angelus/modules/application_module/execution_service.py:307,313-333,337-387` |
| （承上一轮，仍然有效）`swarm_graph_service.replace_workflow`：只读准备移出 `idle_edit` | 跨模块边 `console → 准入` 的起点行 281→**284**，`with guard:` 跨度 286-308 | `angelus/modules/application_module/swarm_graph_service.py:269-315` |
| （承上一轮，仍然有效）`session_archive_service`：两阶段作业状态机 | `angelus.app.sessionArchive` 获取点 8 处、临界区全部变短；上一版"持锁做重活 / 整包导出全程串行"结论仍失效 | `angelus/modules/application_module/session_archive_service.py:631-634,671-708` |

## 各家族细节

### `angelus.app.execution.checkpoint`

- 受保护状态（字段）：**不是**共享数据容器，而是「同一 attempt 只有一个 emitter 可以认领本代检查点」的**认领互斥门**——每次 `start()` 建一把局部 `checkpoint_lock`（`angelus/modules/application_module/execution_service.py:234`）。被它在临界区内读取的共享状态（`claimed_checkpoints`、`checkpoint_in_flight`、`cadence.*`）由 `angelus.app.execution.checkpointClaim` 保护。
- 获取点：313（`if not checkpoint_lock.acquire(blocking=False): return`，314 直接返回）；释放点 333（`finally: checkpoint_lock.release()`，与 315 的 `try` 配对）。
- 临界区跨度：313-333；`try` 体 315-331，其中只有一次嵌套获取（316 的 `checkpoint_state_lock`）。
- 锁内 I/O 或阻塞：**无**（observed）。块内只有内存操作——`checkpoint_in_flight` 与 `claimed_checkpoints` 的读写、`cadence.should_commit(...)`（85-95，纯字段判定）、`cadence.committed(...)`（97-101，纯字段写入）、`previous_cadence` 元组赋值（328）。块内无文件、无 SQLite、无网络、无 `await` / `join` / `sleep` / `future.result()`。
- 移出锁之后的锁外段（observed，337-387；**不持本锁**）：`reason` 组装（338-343）、`live_view(session_id)`（344）、`RunGraphProjector().project(...)`（346-352，含 `attempt.snapshot()` 于 351）、`session.console.blueprint()`（358）、`attempt.commit_checkpoint(...)`（360-365）、`attempt.journal.cursor`（369）、`time.monotonic()`（370），以及 371-387 的收尾段（取 `checkpoint_state_lock`，见下一小节）。
- 异常与取消：315 的 `try` + 332-333 的 `finally` 保证释放；316 块内的两条提前 `return`（320-321、322-323）也在 `try` 内，仍走 333。`journal_hook` 包装（388-393）把非 `TracePersistenceError` 异常改抛，不改变锁状态。
- 嵌套获取：唯一嵌套是 `angelus.app.execution.checkpoint → angelus.app.execution.checkpointClaim`（316）。反向为空：`checkpointClaim` 的两个块内均不取其它锁。
- 重入：本锁是不可重入 `Lock`，但获取是 `acquire(blocking=False)`（313），同线程重入在 313 得到 `False` 并在 314 直接返回——不会自锁，只是本次检查点被跳过。**约束：保持非阻塞获取**；改回 `blocking=True` 会立即重现 `.modular/checkpoint-concurrency-fix.md` 记录的顺序倒置事故。
- 语义：检查点是重放优化。事件已在 278 落盘，抢不到门时直接跳过；`RunGraphProjector` 后续按 `event_cursor` 重放尾部。
- 持有上下文（观察到的调用路径）：本锁只在 `_journal_hook`（245-387）内出现，钩子在 444 通过 `session.swarm.add_hook(journal_hook)` 注册、在 498 由 `_remove_journal_hook`（151-181）摘除。钩子由图的 `_emit`（`llmfetcher/swarm_module/execution_graph/graph.py:634`，定义 634-663）同步调用；**本轮重锚（R4-1 回调出锁）**：`graph.py` 里 `self._emit(` 的 21 个调用点**全部已在 `_topology_lock` 之外**，逐点核对两个曾经在锁内的路径——`dispatch_task`（定义 1057）的 `with self._topology_lock:` 是 **1095-1125**、其 `_emit` 在 **1127**；`dynamic_remove_agent`（定义 1407）的 `with self._topology_lock:` 是 **1412-1432**、其 `_emit` 在 **1435**；另一个钩子入口 `_attach_agent_events().forward`（737-752）只在 744-745 拿拓扑锁读 `task_id`，`_emit` 在 752 锁外。`_emit` 内唯一取拓扑锁的是 `_record_node_state`（665-722，`with self._topology_lock:` 在 710-722），它在 647 先于 655-663 的钩子循环执行、进钩子前锁已释放。因此 `journal_hook` 体（连同 `checkpoint_lock` / `checkpoint_state_lock`）**不再**在持 `_topology_lock` 的情况下执行——上一版「持拓扑锁非阻塞获取」的结论**作废**；图中钩子路径不持任何图锁，也不产生阻塞等待边。权威记录见 [../../../LOCK_RELATION.md](../../../LOCK_RELATION.md)。
- 粒度评估：**紧凑**（上一轮由「含阻塞风险」收缩）。互斥意图（313）与临界区（315-331）现在一致。

### `angelus.app.execution.checkpointClaim`

- 受保护状态（字段）：`claimed_checkpoints: set[int]`（242，已认领的 journal `seq`；上限常量 `_MAX_CLAIMED_CHECKPOINTS = 512`，67）、`checkpoint_in_flight: bool`（243，闭包 `nonlocal`，255）、以及 `_GraphCheckpointCadence` 的三个字段 `context_safe` / `last_seq` / `last_at`（81-83；写入点 331、375、377、385）。
- 获取点：316（认领段）、372（收尾段）。
- 临界区跨度：316-331（含两条提前 `return`）、372-387。
- 锁内 I/O 或阻塞：**无**（observed）。块内只有集合/标量读写与两个纯内存判定；378-380 的超限裁剪对 ≤512 个整数排序（源码可见的操作量级，未测量）。
- 为何需要第二把锁（observed，源码注释 235-237）：316 段必须在「门是非阻塞的」前提下做认领，而 372 段发生在门已释放（333）之后，仍须与其它 emitter 的 316 段互斥。分工即「门 = `angelus.app.execution.checkpoint`」/「认领状态 = 本 ID」。
- 异常与取消：两段都是 `with`。372 段位于 371 的 `finally` 内，所以 337-370 抛错也会执行收尾（`committed` 为 `False` → 385-386 回滚 cadence 并放弃认领）。**unresolved**：若 372 段自身抛错，`checkpoint_in_flight`（387）可能停在 `True`，使该 attempt 之后所有检查点在 320 被跳过；静态可见，未复现、未加保护。
- 嵌套获取：**无**。`angelus.app.execution.checkpoint` 在 316 取本锁；372 段在门释放之后，不构成嵌套。
- 一致性不变量（observed）：认领成功即把 cadence 当成「已提交」推进（331），使并发 emitter 在 307 的锁外判定上得到与「写就在门内完成」时相同的结论；未落盘则由 385 恢复 `previous_cadence`（328 保存）并 `discard` 认领（386）。
- 粒度评估：**紧凑**。
- 建议（proposed，不改码）：无缩小必要。可选加固：给 372-387 加一层 `try/finally` 保证 `checkpoint_in_flight` 归零（代价：收尾段本身的异常被吞）。

### `angelus.app.sessionDelete`

- 保护：删除操作表 `_delete_ops`（`angelus/modules/application_module/session_service.py:93`）及其中每个 `SessionDeleteOperation` 的 `state` / `error`（72-77）。`_delete_pool`（94）是执行器，不由本锁保护。
- 获取点：102、108、115、123、127、131、135。临界区跨度：102-103、108-112、115-120、123-125、127-128、131-133、135-136（7 段，最长 6 行）。
- 锁内 I/O 或阻塞：无（observed）。`self.delete(...)`（129）与 `_delete_pool.submit`（104）都在锁外。
- 等待关系：`_delete_pool` 有界 2 线程；未见持 `_delete_lock` 时 `future.result()`。`delete` 内的 `executor.wait(wait_timeout)`（705）在锁外。
- 嵌套获取：无。删除路径触达的 store 锁在锁外。
- 粒度评估：**紧凑**。唯一观察：`is_deleting`（115-120）在锁内线性扫描整张操作表，而 `_delete_ops` 只有写入（103）、未见删除或清空 → 成本随历史删除次数增长；调用点在 `angelus/api/sessions.py` 的会话列表与 `angelus/modules/application_module/session_archive_service.py:711`（`_active` 前置检查）。本轮 `session_service.py` 未改动，行号经复核仍然命中（observed）。

### `angelus.app.agentControl.view` / `.session`

- `AgentControlView._lock`（98）保护 `_local`、`_queued_locals`、`_active`；获取点 110、123、131、138、143、206、223（跨度 110-113、123-127、131-134、138-139、143-145、206-207、223-224）。块内为纯字段读写与 `deque` 操作。
- `SessionRunControl._lock`（251）保护 agent→view 视图表 `_agents`（252）、`_invoker`（256）、`_reset_epoch`（260）；获取点 271、284、297、311、316、348、361、378、419、447、449。
- **已确认（observed）**：session 锁内会再取 view 锁——方向恒为 session → view，共 6 处：288（经 `reset_for_new_invocation` → 123）、301、365、424、428、452。反向（view → session）静态未见。
- 阻塞风险（observed，本轮补充精度）：`stop` 的 per-agent 分支在 449-453 持 session 锁调用 452 的 `view.request_stop(...)`；`view.request_stop` 只在 206-207 持 view 锁复制目标元组，随后在 view 锁外（211-212）调 `ExecutionController.request_stop`（`llmfetcher/execution/control.py:94` 取控制器锁、105 取 `effective`、106 出锁），**全部 force canceller 回调在控制器锁之外执行**（`llmfetcher/execution/control.py:107-108` 的注释与 109-114 的循环，负责关闭 provider HTTP 流/子进程）——但**仍在 session 锁内**，因为调用方 `agent_control.py:449-453` 尚未释放 session 锁。回调体是否阻塞属 inferred（依据该处注释）；控制器锁本身不再跨回调。
- 对照（observed，不一致）：`agent_id == "all"` 分支在 445-446 于锁外请求全局停止，447 才进锁。
- 建议（proposed，不改码）：把 per-agent `stop` 改成与 `all` 分支一致的两段式（锁内只取 view 引用，锁外 `request_stop`）。等价性：`view.request_stop` 自己已在 206-207 用 view 锁保护它读的字段。风险：`forget_agent`（378-379）可能在「取出 view」与「锁外调用」之间摘表，于是对一个已摘表的视图发出停止（行为差异仅为「已摘表也会被停」）；需并发 `forget_agent` + `stop` 的测试。

### `angelus.app.agentControl.forceWait`

- 非互斥：`_CombinedForceEvent.wait`（`angelus/modules/application_module/agent_control.py:62-83`）每次调用新建一个 `threading.Event`（73）与一个 `threading.Timer`（74，`daemon=True`），仅用于让等待准时结束。
- 锁内 I/O 或阻塞：不持任何锁等待；78 的 `awakened.wait(0.025)` 是有界等待。每轮 `is_set()`（51-60）会间接进 `angelus.app.agentControl.view`（110）→ 本地边 `forceWait → agentControl.view`（poll-acquire）。
- 粒度评估：**不适用（无锁）**。源码形态观察：74 的 `max(0.0, timeout or 0.0)` 使 `timeout=None/0` 时 Timer 立即触发，`wait` 退化为最多一次 25ms 轮询（后果 inferred；当前唯一调用方传 1..8 秒）。

### `angelus.app.sessionArchive`

- 受保护状态（字段）：不是单个字段，而是两阶段作业状态机——`_lock`（`angelus/modules/application_module/session_archive_service.py:633`，RLock）保护作业登记表 `_jobs: dict[tuple[str, str], _ArchiveJob]`（634）；`_ArchiveJob`（131-142）只有 `state`（`archiving` / `previewing` / `importing`）与每次尝试唯一的 `token`。键由 `_session_key`（662-664，`("session", session_id)`）与 `_import_key`（667-669，`("import", import_id)`）归一化。
- 语义（源码注释 625-628 + 类文档）：**锁只做资源键的认领与释放**；ZIP 解析、SQLite 备份、拷贝、哈希、解压与引用重写全部在锁外。
- 获取点（8 处，observed，本轮重核）：685（`_begin_job`）、703（`_end_job`）、1000（`preview_staged`）、1011（`discard_staged`）、1085（`_session_exists`）、1146（`_commit_import` 阶段 1）、**1179**（`_commit_import` 阶段 2）、**1245**（`_commit_import` 回滚）。
- 临界区跨度（observed，本轮重核）：685-690、703-708、1000-1001、1011-1016、1085-1102、1146-1153、**1179-1241**、**1245-1262**。
- 两个作业原语：
  - `_begin_job`（671-690）：锁内「键已存在则抛调用方给定的异常，否则写入 `_ArchiveJob(state, token)`」——即 CAS 式认领；键冲突的异常类型由调用方给（`SessionArchiveConflict` 或 `SessionArchiveError`）。
  - `_end_job`（692-708）：锁内比对 `token` 后删除条目，token 不匹配则返回 `False`（幂等，只有拥有者能释放）。
- 锁内 I/O 或阻塞（逐点，observed，本轮重锚）：
  - 1011-1016（`discard_staged`）：唯一含文件系统修改的小块——1016 的 `staged.unlink()` 在锁内（删除暂存 zip）；键在 `_jobs` 中的存在性检查（1012）与之同块，注释 1013-1014 说明「在飞的 preview/commit 自己会消费该文件」。
  - 1085-1102（`_session_exists`）：`resolve()` + `exists()` / `is_symlink()` 探测 + `workspaces.get`（1098，锁外读，见下文）；`_candidate_session_id`（1104-1111）在 1106/1109 重入本锁（RLock）。
  - 1146-1153（阶段 1）：纯内存判定 + 认领 Session 键（1149 的 `_begin_job` 重入本锁）；**不含**任何文件系统操作。
  - 1179-1241（阶段 2，发布）：`os.replace(extracted_session, target_state_path)`（1183，目录改名）、`mkdir`（1189）、`sessions.create`（1203）、`workspaces.add_session`（1205）、`connectors.api_key`（1215，读 secret 文件）、`session_preferences.get` / `set_default_connector`（1219-1220）。这是**必要的**「一次提交、一次回滚」区间（注释 1176-1178）。
  - 1245-1262（回滚）：按 `preferences_applied`（1246→1248）/ `workspace_registered`（1251→1253）/ `session_registered`（1256→1258）/ `moved`（1261-1262）逆序撤销，含 `shutil.rmtree`（1262）。
  - 685-690、703-708、1000-1001：无 I/O。1000-1001 只调 `_preview_payload`（1018-1082），该函数除 1022 的 `_session_exists` 外全是纯计算与对已解析 manifest 的投影。
- **不在锁内**（observed，本轮重锚）：`_inspect_archive`（`preview_staged` 的 999、`import_staged` 的 1124）、ZIP 成员读取与 `shutil.copyfileobj`、`_backup_sqlite`（252）、`_iter_regular_files`（302）、`_validate_extracted_session`（`_commit_import` 的 1174）、`_extract_validated_session`（1171）、`_rewrite_session_references`（1173）、`shutil.rmtree(extraction_root)`（1270，位于 1268 的 `finally`、锁外）以及 1127-1130 的 `staged.unlink()`。
- **本轮新增 observed 事实（`4ed28e0`）**：`sessions_root.mkdir`（1166）与 `tempfile.mkdtemp`（1167）已从 try 之外移进 try（1163）之内，`extraction_root` 预初始化为 `None`（1157）并在 finally 判空（1269-1270）。因此**暂存准备失败现在也会走到 finally 释放已保留的 Session 键**（1271）；此前这两行在 try 之外抛错会留下卡住的键。
- 嵌套获取（observed）：`angelus.app.sessionArchive` 在 1179-1241 与 1245-1262 内会取 `angelus.store.sessionHandler`（`sessions.create`/`remove`，`angelus/modules/session_module/session_handler.py:176,184,242`）与 `angelus.jsonStore.writer`（`workspaces.add_session`/`remove`，`angelus/modules/workspace_module/workspace_catalog.py:77,111`；`session_preferences.set_default_connector`，`angelus/modules/settings_module/session_preferences.py:115`）。读侧的 `workspaces.get`（1098）与 `connector_store.api_key`（1215）现为锁外读，不再取 store 锁（observed）。权威跨子模块记录见 [../LOCK_RELATION.md](../LOCK_RELATION.md)。
- 自嵌套（observed，RLock 重入）：1146-1153 内 1147 的 `_candidate_session_id` → 1106/1109 的 `_session_exists` → 1085；同块 1149 的 `_begin_job` → 685。1000-1001 内 1022 同样重入 1085。
- 未覆盖该锁的读路径（observed）：`staging_root`（637-642）、`new_import_id`（644-645）、`pending_upload_path`（647-649）、`_staged_path`（651-653）不取锁；`stage_upload`（966-985）只在 979 调用 `preview_staged` 时才进入锁。
- 异常与取消（observed）：全部 `with`。作业释放都走 `finally`（`export_session` 743-744、`preview_staged` 1002-1003、`import_staged` 1126-1131、`_commit_import` 1268-1271），所以异常路径不会留下卡住的键。**本轮更正**：上一版记为 unresolved 的「`_begin_job` 在 1146-1153 抛错 → 1271 的 `_end_job(session_key, token)` 触发 `UnboundLocalError`」**不成立**（observed，静态核对）：phase 1 的 `with self._lock:`（1146-1153）位于 `try:`（1163）**之前**，`_begin_job` 冲突时异常直接向外传播、`finally` 尚未安装，`session_key`/`token` 不会被读取；本轮改动的 `mkdir`/`mkdtemp` 移入 try 之后，try 内首次用到 `extraction_root` 之前它已被赋值（1167），`session_key`/`token` 更是在 try 之前就已绑定（1148-1149）。
- 粒度评估：**阶段 2（1179-1241）与回滚（1245-1262）仍含阻塞 I/O（目录改名、注册表写、`rmtree`）**，但这是「提交/回滚必须是同一单位」的语义所需；其余 6 段紧凑。整包级别的重活（解压、重写、校验、ZIP 解析）已全部在锁外。
- 建议（proposed，只建议不改码）：
  1. `discard_staged` 的 1016 `staged.unlink()` 可移出锁：锁内只做 `key in self._jobs` 的存在性判定并占位（例如写入一个 `discarding` 作业），锁外 `unlink`，再 `_end_job`。等价性：删除的是 `import_id` 私有的暂存文件，`_jobs` 的占用语义才是并发契约；风险：占位期间该 `import_id` 的 `preview_staged` 会得到「already in progress」而非 404，需与 API 层错误映射对齐。
  2. 阶段 2 的 1215 `connectors.api_key(preference_value)` 与 1219 的 `session_preferences.get` 是只读探测，可在阶段 1 之前完成（现在位于发布临界区内）；等价性：两者只影响是否写入偏好；风险：探测结果可能比发布时刻旧一个代。
  3. 不建议把发布与回滚拆开：两者必须在同一临界区内，否则观察者会看到「半注册」的 Session（源码注释 1243-1244 明确该意图）。

### 无锁驱动点：`swarm_graph_service` 的 console 事务与显式 `console.commit()`

本模块的 `swarm_graph_service.py` 自身**不持有任何锁**（`observed`：全文件无 `threading` / 锁构造），但它是 `angelus.console.state` 事务跨度的主要持有者，本轮新增了"在事务内显式提交"的行为：

- 6 处显式 `console.commit()`（observed，`findstr "console.commit()"` 逐点核对）：45（`_rollback_failures`，定义 34-53）、300（`replace_workflow`）、422（`add_agent`）、476（`remove_agent`）、530（`dispatch_agent`）、693（`_mutate`，定义 658-697）。
- 位置约束（observed）：除 45 外，全部位于各自 `try` 块内、且（`replace_workflow`）在 `with guard:`（286）之内——即写盘失败会进入调用方自己的回滚分支，而不是在 `with console.transaction()` 退出时才抛出。
- 新不变量（observed）：**"图写入的持久化失败必须能被调用方回滚"**。候选蓝图、`materialize`（317-338）后的 live swarm 与 `session.agents` 都已在 `commit()` 之前生效，因此 `commit()` 失败必须留在 `try` 内：`add_agent` / `remove_agent` / `dispatch_agent` 走 `_rollback_failures`（45 的 `replace(previous)` + `commit()`，失败收进 `failures` 并以 `BaseExceptionGroup` 抛出），`replace_workflow` 走 303 的 `_rollback_failures`，`_mutate` 走 695 的 `replace(previous)`。回归测试：`tests/test_swarm_graph_write_failure_rollback.py:44-137`（4 个用例，分别覆盖 `replace_workflow`、单次写失败、`add_agent`、`_mutate`）。
- 跨模块代价（observed，权威记录在 [../console_module/LOCK_RELATION.md](../console_module/LOCK_RELATION.md)）：`commit()` 在事务体内调用时，`angelus.console.state` 仍由 `transaction()`（`console_state.py:317`，其 `with self._lock:` 在 336、RLock 可重入）持有，因此 `_ConsoleWriter.commit`（`console_state.py:117-123`，锁 119、写 122）的 fsync 落在 console 状态锁跨度内；`replace_workflow` 的 300 还同时持有 `idle_edit()` 的准入锁（284、286-308）。
- 事务跨度（observed，本轮重锚）：`topology` 235-242、`replace_workflow` 269-315、`add_agent` 406-436、`remove_agent` 455-485、`dispatch_agent` 514-564、`_mutate` 682-697。`transaction()` 的调用点全量核对：`findstr "console.transaction()"` 只命中 `swarm_graph_service.py:235,269,406,455,514,682` 与 `mcp_module/service.py:299`。
- 不持锁但产生跨模块边（observed）：`snapshot()`（97-161）→ `RunGraphProjector.project`（129-137）、`live_view`/`_live_view`（182-219，其中 214 取 `executor.snapshot()`、219 取 `swarm.view_snapshot()`）、`materialize`（317-338）→ `session_service.rebuild_swarm`（397-439）。这些调用都发生在 console 事务跨度内、由调用方持有 console 锁时。

## 本地边

| From | Relation | To | 模式 / 实例约束 | 条件 / 持有区间 | 源码 | 等级 |
|---|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | acquire-while-held | `angelus.app.execution.checkpointClaim` | 互斥；同一 attempt 的同一实例 | 认领段：持门时进入 316 的 `with`（315-331） | `angelus/modules/application_module/execution_service.py:313,316` | observed |
| `angelus.app.execution.checkpoint` | wait-for（**非阻塞**） | 自身 | 同一 attempt | `acquire(blocking=False)`（313）；抢不到在 314 返回，不等待 | `angelus/modules/application_module/execution_service.py:313-314` | observed |
| `angelus.app.execution.checkpointClaim` | reentrant acquire | 自身 | 同一 attempt | 无：两个块（316、372）互不嵌套 | `angelus/modules/application_module/execution_service.py:316,372` | observed |
| `angelus.app.sessionArchive` | reentrant acquire | 自身 | 同一 service | 1146-1153 内 1147/1149 重入 1085/685；1000-1001 内 1022 重入 1085 | `angelus/modules/application_module/session_archive_service.py:685,1000,1085,1146` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.store.sessionHandler` | 互斥；同一 Session | 发布段 1203 / 回滚段 1258 | `angelus/modules/application_module/session_archive_service.py:1203,1258` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.jsonStore.writer` | 按归一化路径；`sessions.json` 与 `session-preferences.json` 两把不同键 | 发布段 1205、1220；回滚段 1248、1253 | `angelus/modules/application_module/session_archive_service.py:1205,1220,1248,1253` | observed |
| `angelus.app.agentControl.forceWait` | poll-acquire | `angelus.app.agentControl.view` | 同一 (session, agent) 视图 | 每 25ms 一轮 `is_set()`（51-60 → 110） | `angelus/modules/application_module/agent_control.py:61-83,110` | observed |
| `angelus.app.agentControl.session` | acquire-while-held | `angelus.app.agentControl.view` | 同一 Session | 6 处：288、301、365、424、428、452 | `angelus/modules/application_module/agent_control.py:288,301,365,424,428,452` | observed |
| `angelus.app.agentControl.session` | acquire-while-held | `llmfetcher.execution.control` | 同一 Session | 452 `view.request_stop` → 206-207 取 view 锁 → 211-212 调 `control.request_stop`（`llmfetcher/execution/control.py:94` 取控制器锁，106 释放）；其 canceller 回调在控制器锁外（107-108）执行，**但仍在 session 锁内**（`llmfetcher/execution/control.py:109-114`） | `angelus/modules/application_module/agent_control.py:449-453` | observed（回调是否阻塞：inferred） |

**本轮删除的边（保留说明，不再登记）**：上一版记录的三条 `angelus.app.execution.checkpoint → X` 嵌套（X = `angelus.console.state`、`angelus.exec.attempt`、`llmfetcher.swarm.graph.topology`）来自那时这些调用都在锁内。现在 `live_view`（344）、`attempt.snapshot()`（351）、`console.blueprint()`（358）、`attempt.commit_checkpoint`（360）都在 333 释放之后，故三条边**均不再成立**（observed，见「移出锁之后的锁外段」）。`angelus.app.sessionArchive → angelus.app.sessionDelete` 的旧结论（唯一调用点在取锁之前）依然成立：`_active`（710-717）在 719 的 `export_session` 里于 738 的 `_begin_job` 之前被调用。

## 顺序约束

| 等级 | 规则 | 依据 |
|---|---|---|
| observed | `angelus.app.execution.checkpoint → angelus.app.execution.checkpointClaim`（门在认领锁之前） | `angelus/modules/application_module/execution_service.py:313,316` |
| observed | 反向只发生在门已释放之后（372-387），不构成嵌套 | `angelus/modules/application_module/execution_service.py:333,372` |
| observed | `angelus.app.agentControl.session → angelus.app.agentControl.view`（方向固定） | `angelus/modules/application_module/agent_control.py` 6 处 |
| observed | `angelus.app.sessionArchive` 的两个作业原语必须在同一次调用里成对出现（`_begin_job` 的 token 交给 `_end_job`） | `angelus/modules/application_module/session_archive_service.py:671-708` |
| observed | 图写入的 `console.commit()` 必须位于调用方自己的 `try` 内（否则写失败逃出回滚范围） | `angelus/modules/application_module/swarm_graph_service.py:300,422,476,530,693`；回归测试 `tests/test_swarm_graph_write_failure_rollback.py` |
| proposed | 禁止把 313 改成 `blocking=True` | `.modular/checkpoint-concurrency-fix.md` 记录的历史循环等待 |
| proposed | `per-agent stop` 不应在持 `angelus.app.agentControl.session` 时执行资源关闭回调 | 见上文 `angelus.app.agentControl.view` / `.session` 的「阻塞风险」条目与 `all` 分支（445-446 于锁外请求）的既有写法 |

## 风险 / 覆盖

| 风险 | 说明 | 等级 |
|---|---|---|
| ~~`sessionArchive` 的 `token` 绑定时机~~ | **本轮关闭**（observed）：phase 1 的 `with self._lock:`（1146-1153）在 `try:`（1163）之前，`_begin_job` 冲突时异常直接传播、`finally` 未安装，`session_key`/`token` 不会被读取，因此不会出现 `UnboundLocalError`。`session_key`（1148）与 `token`（1149）都在 try 之前绑定，try 内也再无可能跳过的绑定 | observed（静态核对，未运行） |
| `sessionArchive` 暂存准备失败（**本轮修复**） | `mkdir`（1166）/ `mkdtemp`（1167）已在 try 内，失败会走 finally 释放 Session 键（1271）；`extraction_root` 预初始化为 `None`（1157）并在 1269-1270 判空，避免 `rmtree(None)` | observed（`4ed28e0`） |
| `checkpointClaim` 的 `checkpoint_in_flight` 复位 | 若 372-387 段自身抛错，标志可能停在 `True`，该 attempt 后续检查点全部在 320 被跳过 | unresolved（静态可见，未复现） |
| `sessionArchive` 阶段 2 仍在锁内 | 目录改名、`sessions.create`、`workspaces.add_session`、`rmtree` 都在 1179-1241 / 1245-1262 内 → 持 session 级 RLock 做持久化写 | observed（语义所需，见粒度小节） |
| `sessionArchive` 临界区内的会话键冲突 | `_begin_job` 的键只覆盖「正在 import 的 Session」；与 `export_session`（同为 `("session", id)` 键）之间的互斥是同一张表，observed | observed |
| `agentControl.session` 持锁执行 canceller | per-agent `stop`（449-453）在 session 锁内执行 provider/子进程关闭回调（控制器锁本身已释放，但 session 锁仍持有） | observed |
| `sessionDelete` 的 `is_deleting` 成本 | 锁内线性扫描只增不减的操作表 | observed（静态） |
| 上一版 `sessionArchive`「锁内 SQLite timeout=30 / 512 MiB zip」结论 | 已失效：`_backup_sqlite`（`angelus/modules/application_module/session_archive_service.py:252`）与整包组装都不再位于任何临界区内 | observed（已更正） |
| 图写入的 fsync 位于 console 事务跨度内（**本轮新增的跨模块取舍**） | 6 处 `console.commit()` 使 `_write_json_atomically` 的 fsync 在 `angelus.console.state` 持有期内执行；`replace_workflow` 的 300 还同时持有准入锁（`idle_edit` 284、`with guard:` 286-308）。这是"写失败可回滚"的代价，权威记录见 [../console_module/LOCK_RELATION.md](../console_module/LOCK_RELATION.md) | observed |

## 临界区与锁粒度

- 审计对象：本文件「清单」中 7 个 lock ID，外加不持锁但驱动 console 锁的 `swarm_graph_service.py` 调用点；静态阅读工作树（HEAD `608688c`）的源码，未运行线程转储、压力测试或死锁复现。
- 行号来源文件：`angelus/modules/application_module/execution_service.py`、`angelus/modules/application_module/session_service.py`、`angelus/modules/application_module/agent_control.py`、`angelus/modules/application_module/session_archive_service.py`、`angelus/modules/application_module/swarm_graph_service.py`；跨文件引用一律带完整路径前缀。
- 「获取点」列出该 ID 的全部获取行；「临界区跨度」= 最外层获取点到对应释放点（`with` 块末行，或 `finally: release()` 行），按源码缩进判定（observed）。同一 ID 的多个跨度按出现顺序排列。
- 粒度基准：**紧凑** = 块内仅内存字段读写，无 I/O、无等待；**偏大** = 块内有可移出的读操作或 CPU 重活；**含阻塞风险** = 块内有文件/SQLite/网络/子进程 I/O 或等待。评估为静态判断，不含耗时、吞吐或并发度测量。

### 粒度总表

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | 每 attempt「同一代检查点只被认领一次」的门（非数据容器） | 313 | 313-333（`try` 体 315-331） | 无 | 紧凑（上一轮由「含阻塞风险」收缩） | observed |
| `angelus.app.execution.checkpointClaim` | `claimed_checkpoints`、`checkpoint_in_flight`、`cadence.context_safe` / `last_seq` / `last_at` | 316, 372 | 316-331, 372-387 | 无 | 紧凑 | observed |
| `angelus.app.sessionDelete` | `_delete_ops` 表及其中 `SessionDeleteOperation.state` / `error` | 102, 108, 115, 123, 127, 131, 135 | 102-103, 108-112, 115-120, 123-125, 127-128, 131-133, 135-136 | 无 | 紧凑 | observed |
| `angelus.app.agentControl.view` | `_local`、`_queued_locals`、`_active` | 110, 123, 131, 138, 143, 206, 223 | 110-113, 123-127, 131-134, 138-139, 143-145, 206-207, 223-224 | 无 | 紧凑 | observed |
| `angelus.app.agentControl.session` | `_agents` 视图表、`_invoker`、`_reset_epoch` | 271, 284, 297, 311, 316, 348, 361, 378, 419, 447, 449 | 271-276, 284-289, 297-301, 311-312, 316-317, 348-352, 361-366, 378-379, 419-429, 447-448, 449-453 | 449-453 在块内经过 `view.request_stop`（452）执行 canceller 回调（控制器锁外、session 锁内） | 部分含阻塞风险 | observed |
| `angelus.app.agentControl.forceWait` | 无互斥状态；每次 `wait()` 的 `awakened` 事件与 `threading.Timer` | 无锁获取（`is_set()` 间接进 110） | 无锁区间（等待区间 77-83） | 不持锁；78 的 `awakened.wait(0.025)` | 不适用（无锁） | observed |
| `angelus.app.sessionArchive` | 作业登记表 `_jobs`（资源键见 662-669） | 685, 703, 1000, 1011, 1085, 1146, 1179, 1245 | 685-690, 703-708, 1000-1001, 1011-1016, 1085-1102, 1146-1153, 1179-1241, 1245-1262 | 1011-1016 有 `unlink`；1085-1102 有文件系统探测；1179-1241 有目录改名/注册表写/secret 读；1245-1262 有 `rmtree` 与注册表撤销 | 阶段 2 与回滚「含阻塞风险」（语义所需），其余 6 段紧凑 | observed |

### 本节新增的 observed 事实（供汇总）

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | acquire-while-held | `angelus.app.execution.checkpointClaim` | 316，认领段 | `angelus/modules/application_module/execution_service.py:313,316` | observed |
| `angelus.app.execution.checkpoint` | （不再嵌套） | `angelus.console.state` / `angelus.exec.attempt` / `llmfetcher.swarm.graph.topology` | 344、351、358、360 均在 333 释放之后 | `angelus/modules/application_module/execution_service.py:333,344,351,358,360` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.store.sessionHandler` | 1203、1258 | `angelus/modules/application_module/session_archive_service.py:1203,1258` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.jsonStore.writer` | 1205、1220、1248、1253 | `angelus/modules/application_module/session_archive_service.py:1205,1220,1248,1253` | observed |
| `angelus.app.sessionArchive` | reentrant acquire | 自身 | 1146-1153、1000-1001 内的重入 | `angelus/modules/application_module/session_archive_service.py:685,1000,1085,1146` | observed |
| （无锁调用方）`swarm_graph_service` | 跨模块不变量：写失败在回滚范围内 | `angelus.console.state`（事务跨度）+ `angelus.console.write`（fsync） | 6 处显式 `console.commit()` 位于各自 `try`（`replace_workflow` 还在 `with guard:`）内 | `angelus/modules/application_module/swarm_graph_service.py:45,300,422,476,530,693` | observed（代价见 console 子文档） |
