# application_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)（跨模块边以父文档为准）
- 范围：`angelus/modules/application_module/`；状态 **updated**（上一轮同步 P0+P1 重构；本轮复核确认源码未再变动，锁 ID / 边 / 顺序约束均不改）。
- 证据基线：工作树 HEAD `2d7a8ca` + 未提交改动。
- **本轮（复核轮）结论：本模块源码相对本文件上一版没有新增改动，因此本文件除本段基线说明外无内容变更（observed）。** 核验方式与结果：
  - 三个并发相关文件的 mtime 都早于本文件上一版的写入时间：`angelus/modules/application_module/execution_service.py`（12-29 23:46:08）、`angelus/modules/application_module/session_archive_service.py`（12-29 23:59:06）、`angelus/modules/application_module/swarm_graph_service.py`（12-29 23:48:42）。
  - `agent_control.py`（12-29 12:29:55）与 `session_service.py`（12-29 12:29:55）自上一轮起未被修改，`git status --porcelain` 也未把它们列为已修改文件 → 上一版「本轮未改动」的判断仍然成立。
  - 逐条重核了本文件引用的行号：`angelus/modules/application_module/execution_service.py:234,238,305-331,314,370-385`；`angelus/modules/application_module/session_archive_service.py:633,634,685,703,1000,1011,1085,1146,1176,1242`；`angelus/modules/application_module/agent_control.py:98,251,449-453,452`；`angelus/modules/application_module/session_service.py:92-94,102-136`；`angelus/modules/application_module/swarm_graph_service.py:266-308`：全部命中所述语句，临界区跨度不变（observed）。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；下文不含耗时、吞吐、锁实例数或竞争频率测量，也不声明死锁自由。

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

本轮（复核轮）源码未再改动，下表记录的是**上一轮**的变更，其结论经本轮重核后依然有效（observed）；本轮只重新核定行号，未新增、未删除任何 lock ID、边或顺序约束。

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| 检查点：`should_commit` 判定移到取锁之前，锁内只做「复判 + 认领 sequence + 置 `checkpoint_in_flight`」 | `angelus.app.execution.checkpoint` 的临界区从「含阻塞风险」收缩为「紧凑」；新增 `angelus.app.execution.checkpointClaim` | `angelus/modules/application_module/execution_service.py:305-331` |
| 检查点：`live_view` / `RunGraphProjector().project` / `console.blueprint` / `attempt.commit_checkpoint` 移出 `checkpoint_lock` | 上一版记录的 `checkpoint → angelus.console.state`、`checkpoint → angelus.exec.attempt`、`checkpoint → llmfetcher.swarm.graph.topology` 三条嵌套边**不再成立**（现在这些调用发生在释放之后，见「移出锁之后的锁外段」） | `angelus/modules/application_module/execution_service.py:332-385` |
| `swarm_graph_service.replace_workflow`：只读准备（console.blueprint() + revision 哈希 + draft 校验）移出 `idle_edit` | 跨模块边 `console → 准入` 的**起点行**由 266 改为 283；`angelus.admission.sessionExecutor` 的临界区不再覆盖 271-280 | `angelus/modules/application_module/swarm_graph_service.py:266-308` |
| `session_archive_service`：改为两阶段作业状态机 | `angelus.app.sessionArchive` 的获取点由 3 处变为 8 处，临界区全部变短；上一版「持锁做重活」「整包导出/校验/导入全程串行」的结论**失效** | `angelus/modules/application_module/session_archive_service.py:631-634,671-708` |

## 各家族细节

### `angelus.app.execution.checkpoint`

- 受保护状态（字段）：**不是**共享数据容器，而是「同一 attempt 只有一个 emitter 可以认领本代检查点」的**认领互斥门**——每次 `start()` 建一把局部 `checkpoint_lock`（`angelus/modules/application_module/execution_service.py:234`）。被它在临界区内读取的共享状态（`claimed_checkpoints`、`checkpoint_in_flight`、`cadence.*`）由 `angelus.app.execution.checkpointClaim` 保护。
- 获取点：311（`if not checkpoint_lock.acquire(blocking=False): return`）；释放点 331（`finally: checkpoint_lock.release()`，与 313 的 `try` 配对）。
- 临界区跨度：311-331；`try` 体 313-329，其中只有一次嵌套获取（314 的 `checkpoint_state_lock`）。
- 锁内 I/O 或阻塞：**无**（observed）。块内只有内存操作——`checkpoint_in_flight` 与 `claimed_checkpoints` 的读写、`cadence.should_commit(...)`（85-95，纯字段判定）、`cadence.committed(...)`（97-101，纯字段写入）、`previous_cadence` 元组赋值（326）。块内无文件、无 SQLite、无网络、无 `await` / `join` / `sleep` / `future.result()`。
- 移出锁之后的锁外段（observed，332-385；**不持本锁**）：`reason` 组装（336-341）、`live_view(session_id)`（342）、`RunGraphProjector().project(...)`（344-350，含 `attempt.snapshot()` 于 349）、`session.console.blueprint()`（356）、`attempt.commit_checkpoint(...)`（358-363）、`attempt.journal.cursor`（367）、`time.monotonic()`（368），以及 369-385 的收尾段（取 `checkpoint_state_lock`，见下一小节）。
- 异常与取消：313 的 `try` + 330-331 的 `finally` 保证释放；314 块内的两条提前 `return`（318-319、320-321）也在 `try` 内，仍走 331。`journal_hook` 包装（386-391）把非 `TracePersistenceError` 异常改抛，不改变锁状态。
- 嵌套获取：唯一嵌套是 `angelus.app.execution.checkpoint → angelus.app.execution.checkpointClaim`（314）。反向为空：`checkpointClaim` 的两个块内均不取其它锁。
- 重入：本锁是不可重入 `Lock`，但获取是 `acquire(blocking=False)`，同线程重入在 311 得到 `False` 并在 312 直接返回——不会自锁，只是本次检查点被跳过。**约束：保持非阻塞获取**；改回 `blocking=True` 会立即重现 `.modular/checkpoint-concurrency-fix.md` 记录的顺序倒置事故。
- 语义：检查点是重放优化。事件已在 278 落盘，抢不到门时直接跳过；`RunGraphProjector` 后续按 `event_cursor` 重放尾部。
- 持有上下文（观察到的调用路径）：本锁只在 `journal_hook` 内出现，钩子在 442 通过 `session.swarm.add_hook(journal_hook)` 注册、在 496 由 `_remove_journal_hook`（151-181）摘除。钩子由图的 `_emit` 同步调用，因此在「钩子体持图锁进入」的路径上（`llmfetcher/swarm_module/execution_graph/graph.py:1397` 位于 `with self._topology_lock:` 内，权威记录见 [../../../LOCK_RELATION.md](../../../LOCK_RELATION.md)），本锁是**持拓扑锁的情况下**被非阻塞获取的；因获取非阻塞且块内不取其它锁，该路径不产生阻塞等待边。
- 粒度评估：**紧凑**（本轮由「含阻塞风险」收缩）。互斥意图（311）与临界区（313-329）现在一致。

### `angelus.app.execution.checkpointClaim`

- 受保护状态（字段）：`claimed_checkpoints: set[int]`（242，已认领的 journal `seq`；上限常量 `_MAX_CLAIMED_CHECKPOINTS = 512`，67）、`checkpoint_in_flight: bool`（243，闭包 `nonlocal`，255）、以及 `_GraphCheckpointCadence` 的三个字段 `context_safe` / `last_seq` / `last_at`（81-83；写入点 329、373、375、383）。
- 获取点：314（认领段）、370（收尾段）。
- 临界区跨度：314-329（16 行，含两条提前 `return`）、370-385。
- 锁内 I/O 或阻塞：**无**（observed）。块内只有集合/标量读写与两个纯内存判定；376-378 的超限裁剪对 ≤512 个整数排序（源码可见的操作量级，未测量）。
- 为何需要第二把锁（observed，源码注释 235-237）：314 段必须在「门是非阻塞的」前提下做认领，而 370 段发生在门已释放（331）之后，仍须与其它 emitter 的 314 段互斥。分工即「门 = `angelus.app.execution.checkpoint`」/「认领状态 = 本 ID」。
- 异常与取消：两段都是 `with`。370 段位于 369 的 `finally` 内，所以 335-368 抛错也会执行收尾（`committed` 为 `False` → 383-384 回滚 cadence 并放弃认领）。**unresolved**：若 370 段自身抛错，`checkpoint_in_flight`（385）可能停在 `True`，使该 attempt 之后所有检查点在 318 被跳过；静态可见，未复现、未加保护。
- 嵌套获取：**无**。`angelus.app.execution.checkpoint` 在 314 取本锁；370 段在门释放之后，不构成嵌套。
- 一致性不变量（observed）：认领成功即把 cadence 当成「已提交」推进（329），使并发 emitter 在 305 的锁外判定上得到与「写就在门内完成」时相同的结论；未落盘则由 383 恢复 `previous_cadence`（326 保存）并 `discard` 认领。
- 粒度评估：**紧凑**。
- 建议（proposed，不改码）：无缩小必要。可选加固：给 370-385 加一层 `try/finally` 保证 `checkpoint_in_flight` 归零（代价：收尾段本身的异常被吞）。

### `angelus.app.sessionDelete`

- 保护：删除操作表 `_delete_ops`（`angelus/modules/application_module/session_service.py:93`）及其中每个 `SessionDeleteOperation` 的 `state` / `error`（72-77）。`_delete_pool`（94）是执行器，不由本锁保护。
- 获取点：102、108、115、123、127、131、135。临界区跨度：102-103、108-112、115-120、123-125、127-128、131-133、135-136（7 段，最长 6 行）。
- 锁内 I/O 或阻塞：无（observed）。`self.delete(...)`（129）与 `_delete_pool.submit`（104）都在锁外。
- 等待关系：`_delete_pool` 有界 2 线程；未见持 `_delete_lock` 时 `future.result()`。`delete` 内的 `executor.wait(wait_timeout)`（705）在锁外。
- 嵌套获取：无。删除路径触达的 store 锁在锁外。
- 粒度评估：**紧凑**。唯一观察：`is_deleting`（115-120）在锁内线性扫描整张操作表，而 `_delete_ops` 只有写入（103）、未见删除或清空 → 成本随历史删除次数增长；调用点在 `angelus/api/sessions.py` 的会话列表与 `angelus/modules/application_module/session_archive_service.py:711`（`_active` 前置检查）。

### `angelus.app.agentControl.view` / `.session`

- `AgentControlView._lock`（98）保护 `_local`、`_queued_locals`、`_active`；获取点 110、123、131、138、143、206、223（跨度 110-113、123-127、131-134、138-139、143-145、206-207、223-224）。块内为纯字段读写与 `deque` 操作。
- `SessionRunControl._lock`（251）保护 agent→view 视图表 `_agents`（252）、`_invoker`（256）、`_reset_epoch`（260）；获取点 271、284、297、311、316、348、361、378、419、447、449。
- **已确认（observed）**：session 锁内会再取 view 锁——方向恒为 session → view，共 6 处：288（经 `reset_for_new_invocation` → 123）、301、365、424、428、452。反向（view → session）静态未见。
- 阻塞风险（observed）：`stop` 的 per-agent 分支在 449-453 持 session 锁调用 452 的 `view.request_stop(...)` → `llmfetcher.execution.control`（`llmfetcher/execution/control.py:94`）→ 随后**仍在 session 锁内**执行全部 force canceller 回调（`llmfetcher/execution/control.py:109-114`，负责关闭 provider HTTP 流/子进程；回调体是否阻塞属 inferred，依据该处注释）。`steer`（419-429）只做 `queue.Queue.put`，不取 control 锁。
- 对照（observed，不一致）：`agent_id == "all"` 分支在 446 于锁外请求全局停止，447 才进锁。
- 建议（proposed，不改码）：把 per-agent `stop` 改成与 `all` 分支一致的两段式（锁内只取 view 引用，锁外 `request_stop`）。等价性：`view.request_stop` 自己已在 206-207 用 view 锁保护它读的字段。风险：`forget_agent`（378-379）可能在「取出 view」与「锁外调用」之间摘表，于是对一个已摘表的视图发出停止（行为差异仅为「已摘表也会被停」）；需并发 `forget_agent` + `stop` 的测试。

### `angelus.app.agentControl.forceWait`

- 非互斥：`_CombinedForceEvent.wait`（`angelus/modules/application_module/agent_control.py:62-83`）每次调用新建一个 `threading.Event`（73）与一个 `threading.Timer`（74，`daemon=True`），仅用于让等待准时结束。
- 锁内 I/O 或阻塞：不持任何锁等待；78 的 `awakened.wait(0.025)` 是有界等待。每轮 `is_set()`（51-60）会间接进 `angelus.app.agentControl.view`（110）→ 本地边 `forceWait → agentControl.view`（poll-acquire）。
- 粒度评估：**不适用（无锁）**。源码形态观察：74 的 `max(0.0, timeout or 0.0)` 使 `timeout=None/0` 时 Timer 立即触发，`wait` 退化为最多一次 25ms 轮询（后果 inferred；当前唯一调用方传 1..8 秒）。

### `angelus.app.sessionArchive`

- 受保护状态（字段）：不是单个字段，而是两阶段作业状态机——`_lock`（`angelus/modules/application_module/session_archive_service.py:633`，RLock）保护作业登记表 `_jobs: dict[tuple[str, str], _ArchiveJob]`（634）；`_ArchiveJob`（131-142）只有 `state`（`archiving` / `previewing` / `importing`）与每次尝试唯一的 `token`。键由 `_session_key`（662-664，`("session", session_id)`）与 `_import_key`（667-669，`("import", import_id)`）归一化。
- 语义（源码注释 625-628 + 类文档）：**锁只做资源键的认领与释放**；ZIP 解析、SQLite 备份、拷贝、哈希、解压与引用重写全部在锁外。
- 获取点（8 处，observed）：685（`_begin_job`）、703（`_end_job`）、1000（`preview_staged`）、1011（`discard_staged`）、1085（`_session_exists`）、1146（`_commit_import` 阶段 1）、1176（`_commit_import` 阶段 2）、1242（`_commit_import` 回滚）。
- 临界区跨度（observed）：685-690、703-708、1000-1001、1011-1016、1085-1102、1146-1153、1176-1238、1242-1259。
- 两个作业原语：
  - `_begin_job`（671-690）：锁内「键已存在则抛调用方给定的异常，否则写入 `_ArchiveJob(state, token)`」——即 CAS 式认领；键冲突的异常类型由调用方给（`SessionArchiveConflict` 或 `SessionArchiveError`）。
  - `_end_job`（692-708）：锁内比对 `token` 后删除条目，token 不匹配则返回 `False`（幂等，只有拥有者能释放）。
- 锁内 I/O 或阻塞（逐点，observed）：
  - 1011-1016（`discard_staged`）：唯一含文件系统修改的小块——1016 的 `staged.unlink()` 在锁内（删除暂存 zip）；键在 `_jobs` 中的存在性检查（1012）与之同块，注释 1013-1014 说明「在飞的 preview/commit 自己会消费该文件」。
  - 1085-1102（`_session_exists`）：`resolve()` + `exists()` / `is_symlink()` 探测 + `workspaces.get`（1098，锁外读，见下文）；`_candidate_session_id`（1104-1111）在 1106/1109 重入本锁（RLock）。
  - 1146-1153（阶段 1）：纯内存判定 + 认领 Session 键（1149 的 `_begin_job` 重入本锁）+ `mkdtemp` 之前的准备；**不含**解压。
  - 1176-1238（阶段 2，发布）：`os.replace(extracted_session, target_state_path)`（1180，目录改名）、`mkdir`（1186）、`sessions.create`（1200）、`workspaces.add_session`（1202）、`connectors.api_key`（1212，读 secret 文件）、`session_preferences.get` / `set_default_connector`（1216-1217）。这是**必要的**「一次提交、一次回滚」区间（注释 1173-1175）。
  - 1242-1259（回滚）：按 `preferences_applied` / `workspace_registered` / `session_registered` / `moved` 逆序撤销，含 `shutil.rmtree`（1259）。
  - 685-690、703-708、1000-1001：无 I/O。1000-1001 只调 `_preview_payload`（1018-1082），该函数除 1022 的 `_session_exists` 外全是纯计算与对已解析 manifest 的投影。
- **不在锁内**（observed）：`_inspect_archive`（`preview_staged` 的 999、`import_staged` 的 1124）、ZIP 成员读取与 `shutil.copyfileobj`、`_backup_sqlite`（252-）、`_iter_regular_files`（302-）、`_validate_extracted_session`（`_commit_import` 的 1171）、`_extract_validated_session`（1168）、`_rewrite_session_references`（1170）、`shutil.rmtree(extraction_root)`（1266，位于 1265 的 `finally`、锁外）以及 1127-1130 的 `staged.unlink()`。上一版「归档磁盘拷贝与 SQLite 打开是否在锁内 = unresolved」与「整包导出/校验/导入全程串行」两条结论**本轮已失效**。
- 嵌套获取（observed，本轮新增）：`angelus.app.sessionArchive` 在 1176-1238 与 1242-1259 内会取 `angelus.store.sessionHandler`（`sessions.create`/`remove`，`angelus/modules/session_module/session_handler.py:176,184,242`）与 `angelus.jsonStore.writer`（`workspaces.add_session`/`remove`，`angelus/modules/workspace_module/workspace_catalog.py:77,111`；`session_preferences.set_default_connector`，`angelus/modules/settings_module/session_preferences.py:115`）。读侧的 `workspaces.get`（1098）与 `connector_store.api_key`（1212）现为锁外读，不再取 store 锁（observed）。权威跨子模块记录见 [../LOCK_RELATION.md](../LOCK_RELATION.md)。
- 自嵌套（observed，RLock 重入）：1146-1153 内 1147 的 `_candidate_session_id` → 1106/1109 的 `_session_exists` → 1085；同块 1149 的 `_begin_job` → 685。1000-1001 内 1022 同样重入 1085。
- 未覆盖该锁的读路径（observed）：`staging_root`（637-642）、`new_import_id`（644-645）、`pending_upload_path`（647-649）、`_staged_path`（651-653）不取锁；`stage_upload`（966-985）只在 979 调用 `preview_staged` 时才进入锁。
- 异常与取消（observed）：全部 `with`。作业释放都走 `finally`（`export_session` 743-744、`preview_staged` 1002-1003、`import_staged` 1126-1131、`_commit_import` 1265-1267），所以异常路径不会留下卡住的键。**unresolved**：`_commit_import` 的 1267 `_end_job(session_key, token)` 依赖 1149 的 `token`；若 1146-1153 块内 `_begin_job` 抛错（并发 import 抢同一 Session 键），`session_key`/`token` 尚未绑定，1267 会以 `UnboundLocalError` 掩盖原始异常——静态可见，未复现。
- 粒度评估：**阶段 2（1176-1238）与回滚（1242-1259）仍含阻塞 I/O（目录改名、注册表写、`rmtree`）**，但这是「提交/回滚必须是同一单位」的语义所需；其余 6 段紧凑。整包级别的重活（解压、重写、校验、ZIP 解析）已全部在锁外。
- 建议（proposed，只建议不改码）：
  1. `discard_staged` 的 1016 `staged.unlink()` 可移出锁：锁内只做 `key in self._jobs` 的存在性判定并占位（例如写入一个 `discarding` 作业），锁外 `unlink`，再 `_end_job`。等价性：删除的是 `import_id` 私有的暂存文件，`_jobs` 的占用语义才是并发契约；风险：占位期间该 `import_id` 的 `preview_staged` 会得到「already in progress」而非 404，需与 API 层错误映射对齐。
  2. 阶段 2 的 1212 `connectors.api_key(preference_value)` 与 1216 的 `session_preferences.get` 是只读探测，可在阶段 1 之前完成（现在位于发布临界区内）；等价性：两者只影响是否写入偏好；风险：探测结果可能比发布时刻旧一个代。
  3. 不建议把发布与回滚拆开：两者必须在同一临界区内，否则观察者会看到「半注册」的 Session（源码注释 1240-1241 明确该意图）。

## 本地边

| From | Relation | To | 模式 / 实例约束 | 条件 / 持有区间 | 源码 | 等级 |
|---|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | acquire-while-held | `angelus.app.execution.checkpointClaim` | 互斥；同一 attempt 的同一实例 | 认领段：持门时进入 314 的 `with`（313-329） | `angelus/modules/application_module/execution_service.py:311,314` | observed |
| `angelus.app.execution.checkpoint` | wait-for（**非阻塞**） | 自身 | 同一 attempt | `acquire(blocking=False)`（311）；抢不到在 312 返回，不等待 | `angelus/modules/application_module/execution_service.py:311-312` | observed |
| `angelus.app.execution.checkpointClaim` | reentrant acquire | 自身 | 同一 attempt | 无：两个块（314、370）互不嵌套 | `angelus/modules/application_module/execution_service.py:314,370` | observed |
| `angelus.app.sessionArchive` | reentrant acquire | 自身 | 同一 service | 1146-1153 内 1147/1149 重入 1085/685；1000-1001 内 1022 重入 1085 | `angelus/modules/application_module/session_archive_service.py:685,1000,1085,1146` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.store.sessionHandler` | 互斥；同一 Session | 发布段 1200 / 回滚段 1255 | `angelus/modules/application_module/session_archive_service.py:1200,1255` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.jsonStore.writer` | 按归一化路径；`sessions.json` 与 `session-preferences.json` 两把不同键 | 发布段 1202、1217；回滚段 1245、1250 | `angelus/modules/application_module/session_archive_service.py:1202,1217,1245,1250` | observed |
| `angelus.app.agentControl.forceWait` | poll-acquire | `angelus.app.agentControl.view` | 同一 (session, agent) 视图 | 每 25ms 一轮 `is_set()`（51-60 → 110） | `angelus/modules/application_module/agent_control.py:61-83,110` | observed |
| `angelus.app.agentControl.session` | acquire-while-held | `angelus.app.agentControl.view` | 同一 Session | 6 处：288、301、365、424、428、452 | `angelus/modules/application_module/agent_control.py:288,301,365,424,428,452` | observed |
| `angelus.app.agentControl.session` | acquire-while-held | `llmfetcher.execution.control` | 同一 Session | 452 `view.request_stop` → `control.request_stop`；其 canceller 回调仍在 session 锁内（`llmfetcher/execution/control.py:94,109-114`） | `angelus/modules/application_module/agent_control.py:452` | observed（回调是否阻塞：inferred） |

**本轮删除的边（保留说明，不再登记）**：上一版记录的三条 `angelus.app.execution.checkpoint → X` 嵌套（X = `angelus.console.state`、`angelus.exec.attempt`、`llmfetcher.swarm.graph.topology`）来自那时的 292 / 307 / 314 / 316 都在锁内。现在 `live_view`（342）、`attempt.snapshot()`（349）、`console.blueprint()`（356）、`attempt.commit_checkpoint`（358）都在 331 释放之后，故三条边**均不再成立**（observed，见本文件「移出锁之后的锁外段」）。`angelus.app.sessionArchive → angelus.app.sessionDelete` 的旧结论（唯一调用点在取锁之前）依然成立：`_active`（710-717）在 719 的 `export_session` 里于 738 的 `_begin_job` 之前被调用。

## 顺序约束

| 等级 | 规则 | 依据 |
|---|---|---|
| observed | `angelus.app.execution.checkpoint → angelus.app.execution.checkpointClaim`（门在认领锁之前） | `angelus/modules/application_module/execution_service.py:311,314` |
| observed | 反向只发生在门已释放之后（370-385），不构成嵌套 | `angelus/modules/application_module/execution_service.py:331,370` |
| observed | `angelus.app.agentControl.session → angelus.app.agentControl.view`（方向固定） | `angelus/modules/application_module/agent_control.py` 6 处 |
| observed | `angelus.app.sessionArchive` 的两个作业原语必须在同一次调用里成对出现（`_begin_job` 的 token 交给 `_end_job`） | `angelus/modules/application_module/session_archive_service.py:671-708` |
| proposed | 禁止把 311 改成 `blocking=True` | `.modular/checkpoint-concurrency-fix.md` 记录的历史循环等待 |
| proposed | `per-agent stop` 不应在持 `angelus.app.agentControl.session` 时执行资源关闭回调 | 见上文 `angelus.app.agentControl.view` / `.session` 的「阻塞风险」条目与 `all` 分支（446 于锁外请求）的既有写法 |

## 风险 / 覆盖

| 风险 | 说明 | 等级 |
|---|---|---|
| `sessionArchive` 的 `token` 绑定时机 | 若 1149 的 `_begin_job` 抛错，1267 的 `_end_job(session_key, token)` 会因局部变量未绑定而抛 `UnboundLocalError`，掩盖原始的 `SessionArchiveConflict` | unresolved（静态可见，未复现） |
| `checkpointClaim` 的 `checkpoint_in_flight` 复位 | 若 370-385 段自身抛错，标志可能停在 `True`，该 attempt 后续检查点全部在 318 被跳过 | unresolved（静态可见，未复现） |
| `sessionArchive` 阶段 2 仍在锁内 | 目录改名、`sessions.create`、`workspaces.add_session`、`rmtree` 都在 1176-1238 / 1242-1259 内 → 持 session 级 RLock 做持久化写 | observed（语义所需，见粒度小节） |
| `sessionArchive` 临界区内的会话键冲突 | `_begin_job` 的键只覆盖「正在 import 的 Session」；与 `export_session`（同为 `("session", id)` 键）之间的互斥是同一张表，observed | observed |
| `agentControl.session` 持锁执行 canceller | per-agent `stop`（449-453）在 session 锁内执行 provider/子进程关闭回调 | observed |
| `sessionDelete` 的 `is_deleting` 成本 | 锁内线性扫描只增不减的操作表 | observed（静态） |
| 上一版 `sessionArchive`「锁内 SQLite timeout=30 / 512 MiB zip」结论 | 已失效：`_backup_sqlite`（`angelus/modules/application_module/session_archive_service.py:252`）与整包组装都不再位于任何临界区内 | observed（本轮更正） |

## 临界区与锁粒度

- 审计对象：本文件「清单」中 7 个 lock ID；静态阅读工作树（HEAD `2d7a8ca` + 未提交改动）的源码，未运行线程转储、压力测试或死锁复现。
- 行号来源文件：`angelus/modules/application_module/execution_service.py`、`angelus/modules/application_module/session_service.py`、`angelus/modules/application_module/agent_control.py`、`angelus/modules/application_module/session_archive_service.py`；跨文件引用一律带完整路径前缀。
- 「获取点」列出该 ID 的全部获取行；「临界区跨度」= 最外层获取点到对应释放点（`with` 块末行，或 `finally: release()` 行），按源码缩进判定（observed）。同一 ID 的多个跨度按出现顺序排列。
- 粒度基准：**紧凑** = 块内仅内存字段读写，无 I/O、无等待；**偏大** = 块内有可移出的读操作或 CPU 重活；**含阻塞风险** = 块内有文件/SQLite/网络/子进程 I/O 或等待。评估为静态判断，不含耗时、吞吐或并发度测量。

### 粒度总表

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | 每 attempt「同一代检查点只被认领一次」的门（非数据容器） | 311 | 311-331（`try` 体 313-329） | 无 | 紧凑（本轮由「含阻塞风险」收缩） | observed |
| `angelus.app.execution.checkpointClaim` | `claimed_checkpoints`、`checkpoint_in_flight`、`cadence.context_safe` / `last_seq` / `last_at` | 314, 370 | 314-329, 370-385 | 无 | 紧凑 | observed |
| `angelus.app.sessionDelete` | `_delete_ops` 表及其中 `SessionDeleteOperation.state` / `error` | 102, 108, 115, 123, 127, 131, 135 | 102-103, 108-112, 115-120, 123-125, 127-128, 131-133, 135-136 | 无 | 紧凑 | observed |
| `angelus.app.agentControl.view` | `_local`、`_queued_locals`、`_active` | 110, 123, 131, 138, 143, 206, 223 | 110-113, 123-127, 131-134, 138-139, 143-145, 206-207, 223-224 | 无 | 紧凑 | observed |
| `angelus.app.agentControl.session` | `_agents` 视图表、`_invoker`、`_reset_epoch` | 271, 284, 297, 311, 316, 348, 361, 378, 419, 447, 449 | 271-276, 284-289, 297-301, 311-312, 316-317, 348-352, 361-366, 378-379, 419-429, 447-448, 449-453 | 449-453 在块内经过 `view.request_stop` 执行 canceller 回调 | 部分含阻塞风险 | observed |
| `angelus.app.agentControl.forceWait` | 无互斥状态；每次 `wait()` 的 `awakened` 事件与 `threading.Timer` | 无锁获取（`is_set()` 间接进 110） | 无锁区间（等待区间 77-83） | 不持锁；78 的 `awakened.wait(0.025)` | 不适用（无锁） | observed |
| `angelus.app.sessionArchive` | 作业登记表 `_jobs`（资源键见 662-669） | 685, 703, 1000, 1011, 1085, 1146, 1176, 1242 | 685-690, 703-708, 1000-1001, 1011-1016, 1085-1102, 1146-1153, 1176-1238, 1242-1259 | 1011-1016 有 `unlink`；1085-1102 有文件系统探测；1176-1238 有目录改名/注册表写/secret 读；1242-1259 有 `rmtree` 与注册表撤销 | 阶段 2 与回滚「含阻塞风险」（语义所需），其余 6 段紧凑 | observed |

### 本节新增的 observed 事实（供汇总）

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.app.execution.checkpoint` | acquire-while-held | `angelus.app.execution.checkpointClaim` | 314，认领段 | `angelus/modules/application_module/execution_service.py:311,314` | observed |
| `angelus.app.execution.checkpoint` | （不再嵌套） | `angelus.console.state` / `angelus.exec.attempt` / `llmfetcher.swarm.graph.topology` | 342、349、356、358 均在 331 释放之后 | `angelus/modules/application_module/execution_service.py:331,342,349,356,358` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.store.sessionHandler` | 1200、1255 | `angelus/modules/application_module/session_archive_service.py:1200,1255` | observed |
| `angelus.app.sessionArchive` | acquire-while-held | `angelus.jsonStore.writer` | 1202、1217、1245、1250 | `angelus/modules/application_module/session_archive_service.py:1202,1217,1245,1250` | observed |
| `angelus.app.sessionArchive` | reentrant acquire | 自身 | 1146-1153、1000-1001 内的重入 | `angelus/modules/application_module/session_archive_service.py:685,1000,1085,1146` | observed |
