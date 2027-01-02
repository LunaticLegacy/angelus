# execution_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/execution_module/`，状态 **updated**（本版把上一版的行号按当前工作树逐条重核：`execution_attempt.py` 新增终态 append 补偿、`trace_buffer.py` 新增容量等待上界与逐流永久拒绝、`sigint_supervisor.py` 删除进程信号处理器的安装/恢复）。
- 证据基线：当前工作树（HEAD `8387df0` + 未提交的 `execution_attempt.py` / `trace_buffer.py` / `sigint_supervisor.py` / `reconcile.py` 改动）；**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。等级口径：observed = 源码逐行可见；inferred = 由 observed 结构推论并注明假设；unresolved = 本区范围外或无法静态确认；proposed = 尚未实施的设计建议。
- 本版三条结构改动（observed）：
  1. **终态事实不再因一次 append 失败而丢失**（`execution_attempt.py`）：新增 `_pending_terminal_event`（118，只在 `_lock` 内读写）与 `_commit_terminal_event`（414-450）——append 在 `_lock` 外（440）、`_lifecycle_lock` 内执行；失败时在 `_lock` 内记 pending 并按 `state_on_failure` 投影状态（442-445），再由 `_record_terminal_failure`（452-462）在 `_lock` 内补一条 `_error`（455-456）；成功则在 `_lock` 内清空 pending（448-449）。第二个提交机会在 `_run`（551-552 读 pending、556 重试，仍在同一个 lifecycle 块内）；进程若先退出，由启动期 `reconcile.reconcile_startup_attempts`（`reconcile.py:227`）收敛。回归测试：`tests/test_execution_attempt.py:271-310`、`312-366`。
  2. **trace 容量等待变成有界 + 逐流永久拒绝**（`trace_buffer.py`）：`_reserve_timeout`（126，缺省 `_DEFAULT_RESERVE_TIMEOUT = 30.0`，25）把"无超时等待"变成"带 deadline 的等待"（`deadline` 286、`_cond.wait` 302），到期抛 `RuntimeError("trace buffer capacity wait timed out")`（301）；`_flush_failures`（150）作失败 epoch，等待者遇到新失败立即抛 `RuntimeError("trace flush failed")`（291-294）；`_stop` 已置位时不再接受超额片段而是抛错（295-298）。同时 `_error`（146）**不再是"非空即拒绝"的门**（`_require_writable_locked` 304-312 只看 `_closed`/`_closing`），下一批成功提交会清掉它（399-400）。store 永久拒绝的流改由 `_discard_rejected`（442-457）逐流丢弃并标记 `_StreamHead.rejected`（42），不再拖累其它流。
  3. **SIGINT 家族拆分**：`sigint_supervisor.py`（84 行）只保留"收据 Event + 有界等待"，删除 `install_signal_handlers` / `install` / `restore` 与 `_previous`；宿主侧入口在 `angelus/core.py`（`start_signal_drain` 247-263、`drain_signals` 265-279、`receive_sigint` 281-290、`_apply_sigint_force_stop` 292-307、`shutdown` 309+，`wait_for_stop_all` 在 330）。
- 仍成立的结构（observed）：`ExecutionAttempt` 有**两把**锁（`angelus.exec.attempt` 131 与 `angelus.exec.attempt.lifecycle` 129），锁定顺序恒为 `angelus.exec.attempt.lifecycle → angelus.exec.attempt → angelus.exec.manifest`；`_lock` 的任何块内都不含 `journal.append` 或 `_write_manifest` 的 I/O（`_commit_terminal_event` 的 append 在 440，位于 `_lock` 之外）。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | `execution_attempt.py::ExecutionAttempt._lifecycle_lock`（129） | RLock | 每 attempt | attempt 生命周期（保留至会话归档） | observed |
| `angelus.exec.attempt` | `execution_attempt.py::ExecutionAttempt._lock`（131）+ `_mcp_approval_condition = Condition(self._lock)`（135） | RLock + Condition | 每 attempt | attempt 生命周期（保留至会话归档） | observed |
| `angelus.exec.attempt.done` | `execution_attempt.py::_done`（114） | Event | 每 attempt | attempt 生命周期 | observed |
| `angelus.exec.manifest` | `checkpoint_store.py::manifest_lock`（62-79）→ `_MANIFEST_LOCKS = LockPool(...)`（59） | `PooledLock`（`angelus/lock_pool.py:212-373`），代理底层 `threading.RLock`（`angelus/lock_pool.py:95`） | 按 `os.path.normcase(str(Path(path).resolve()))`（79）的 manifest 文件路径；进程本地**有界**动态池 | 进程生命周期；池条目按 LRU 回收（只回收未被持有/等待的条目） | observed |
| `angelus.exec.traceBuffer` | `trace_buffer.py::TraceBuffer._lock`（127），同时是 `_cond = Condition(self._lock)`（130）的底层锁 | RLock + Condition（**同一把底层锁，无第二把**） | 每 attempt 的 stream（由 attempt 持有，`execution_attempt.py:124`） | attempt 生命周期；`close()` 结束写线程 | observed |
| `angelus.exec.traceBuffer.write` | `trace_buffer.py::TraceBuffer._write_lock`（133） | RLock | 每 attempt 的 stream（与 `angelus.exec.traceBuffer` 同一对象） | 同上 | observed |
| `angelus.exec.traceBuffer.stop` | `trace_buffer.py::TraceBuffer._stop`（142） | Event | 每 attempt 的 stream | 同上 | observed |
| `angelus.exec.sigint` | `sigint_supervisor.py::_pending`（35） | Event | 进程单例（supervisor） | 进程生命周期 | observed |

### `angelus.exec.attempt.lifecycle`

- 保护的不是字段值，而是**生命周期事实的发布顺序**：`execution_started`（222）、`execution_state_changed`（236）、`stop_requested`（376）、`execution_interrupted`（494 → `_commit_terminal_event` 的 append 440）与 worker 终态事件（545-549 → append 440，取自 `execution_completed` / `execution_stopped` / `execution_failed`）互不交错，且不会越过更早的生命周期事实。另有两次 manifest 投影在这把锁下发布：221（`start`）与 377（`request_stop`）。
- 获取点（逐行，共 5 处）：215（`start`）、229（`transition`）、365（`request_stop`）、487（`mark_interrupted`）、518（`_run` 终态段）。
- 临界区真实跨度（`with` 到块体末行，缩进 observed）：215-222、229-236、365-377、487-494、518-556。
- 锁内仍有的阻塞（observed）：221 与 377 → `_write_manifest()`（`execution_attempt.py:570-608`：587 读文件、608 原子写，落 `checkpoint_store.py:24-53` 的 `mkstemp` + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44））；222、236、376 以及 440（由 494 与 545-549 调用）→ `journal.append`（`trace_store.py:199-238`，事务在 `trace_store.py:206`，busy timeout 见 `trace_store.py:79`；236 传 `sync=False`，但 `journal.py:17-20` 声明该参数不再降低持久性，仍为 FULL 事务）；372（`request_stop`）→ `self.controller.request_stop(mode, reason=reason)`（llmfetcher 控制器，不在本区；其 force canceller 回调在控制器锁外执行但**仍在这两把 attempt 锁内**，见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)，unresolved）。锁内**不**等待本模块的任何 Event 或条件变量（observed）。
- 锁外部分（同样是 observed）：`mark_interrupted` 的 `_stream.flush()`（482）与 `_write_manifest()`（496，失败被 497-498 捕获）；`_run` 终态段的 `_stream.close()`（557-558）与 `_write_manifest()`（565）；`request_stop` 的 `_reject_pending_approvals`（380）；`start` 的线程启动（225，`threading.Thread(...).start()`）。
- 嵌套（observed）：持本锁取 `angelus.exec.attempt`（216、230、366、519、551，以及经 `_commit_terminal_event` 的 442、448）与 `angelus.exec.manifest`（221 → 584、377 → 584）。锁内不取 `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write`（`_stream.append` 只出现在 `publish_ephemeral` 的 140-151，不在本锁的任何一个块内）。
- 与 `angelus.exec.attempt` 的方向：`_lock` 的 25 个块（见下）都不取本锁，故不存在反向边（observed）。也就是说本锁是这两族的最外层，族内没有"绕回去"的边；这**不**等于无死锁，因为锁内仍可能被 SQLite busy 或 fsync 阻塞（时长未测量）。

### `angelus.exec.attempt`

- 保护：生命周期字段 `_state`（104）、`_started_at`（106）、`_finished_at`（108）、`_error`（110）、`_result`（112）、终态单赢者门 `_terminal_committed`（116）、终态事实补偿副本 `_pending_terminal_event`（118）、临时事件缓冲 `_ephemeral_events` / `_ephemeral_sequence`（120-121）、审批状态 `_mcp_approvals` / `_mcp_remembered_approvals` / `_sse_subscribers`（133-136），以及 manifest 投影用的字段快照（578-583）。
- 获取点（逐行，共 25 处）：140（`publish_ephemeral`）、197（`ephemeral_cursor`）、201（`ephemeral_events`）、216（`start`）、230（`transition`）、252 与 272（`request_mcp_approval` 两段）、295（`resolve_mcp_approval`）、330（`attach_sse`）、335（`detach_sse`）、343（`_reject_pending_approvals`）、366（`request_stop`）、389（`snapshot`）、395（`result`）、411（`commit_checkpoint`）、442 与 448（`_commit_terminal_event` 的失败记账 / 成功清空）、455（`_record_terminal_failure`）、472 与 485（`mark_interrupted`）、519 / 551 / 560 / 562（`_run`）、578（`_write_manifest` 取快照）。其中 252 / 272 / 295 / 330 / 335 / 343 是经 `_mcp_approval_condition`（135，包裹同一把 `_lock`）取得的。
- 临界区真实跨度（缩进 observed）：140-151、197-198、201-202、216-220、230-233、252-265、272-278、295-326、330-331、335-337、343-350、366-374、389-390、395-396、411-412、442-445、448-449、455-456、472-480、485-486、519-537、551-552、560-561、562-564、578-583。
- 本版行号位移与新增块（observed）：`start` 块 210-214→216-220、`transition` 208/224-227→230-233、`request_stop` 360-368→366-374、`_run` 终态块 455-473→519-537、`mark_interrupted` 416-424→472-480、`_write_manifest` 快照 507-512→578-583；**新增** 442-445、448-449（`_commit_terminal_event`）与 455-456（`_record_terminal_failure`）；`_run` 内的收尾块 483-485 / 489-490 / 491-493 → 551-552 / 560-561 / 562-564。`journal.append`（222、236、376、440）与 `_write_manifest`（221、377、496、565）**全部**落在 `_lock` 之外。
- 条件变量：`_mcp_approval_condition`（135）复用同一把 RLock；`wait_for(...)`（273-276）在等待期间释放锁、上限 300 s（275），返回前重取；`notify_all()` 在 318（`resolve_mcp_approval`）与 350（`_reject_pending_approvals`）。
- 锁内阻塞（逐项，observed；`_lock` 内只剩**两段**真实阻塞 —— 148、412）：
  - 148 → `self._stream.append(record)`（仅当 `persist` 为真，默认真，147-148）：持本锁进入 `TraceBuffer`。`append`（`trace_buffer.py:160-234`）先做校验与片段上限（177-197），再在锁外 `_open_stream_once`（200 → 314-353，其中 324-331 / 343-345 / 348-351 取 trace 的 `_lock`、339-341 做 `store.open_stream`、334 可等同一 key 的 `done`），然后进 `with self._lock`（201-230）：**212 的 `_reserve_locked`（265-302）可在 302 做容量 `_cond.wait(remaining)`（等待时释放 trace 的 `_lock`、但 attempt 锁仍被持有），且有 30 s 缺省上限（286 / 301）**；229 的 `pressure` 与 230 的 `wants_thread` 判定后，231-232 在 trace 锁外调 `_start_writer`（355-371）、233-234 调 `_flush_pending`（373-403，其中 428-430 的 `store.append_chunk` 在 `_write_lock` 内、`_lock` 外）。见 [本地边] 的 wait-for 行与风险 1。
  - 412 → `checkpoint_store.py:132-194` 整段：151 读旧 manifest、173 run-graph 原子写（compact）、184 journal 追加、191 manifest 原子写；192-193 的 `_prune_run_graphs` 已在 `manifest_lock` 之外但仍在 `_lock` 内（**已知残留**，见风险 3）；
  - 273-276 的 `wait_for(timeout=300)` **不是**持锁阻塞：它按条件变量语义释放 `_lock` 并在返回前重取。
- 终态单赢者门与终态补偿（observed，本版重点）：`_terminal_committed`（116）只在 `_lock` 内置位 —— `mark_interrupted`（472-480，早退条件 `_done.is_set() or _terminal_committed` 在 473）与 `_run`（519-537，早退条件在 525）。赢家在**锁外**持久化，两侧的 journal 追加仍由 `angelus.exec.attempt.lifecycle` 串行（487-494、518-549）。**append 失败不再回滚并丢弃**：`_commit_terminal_event`（414-450）在 `_lock` 外 append（440），失败时在 `_lock` 内写 `_pending_terminal_event` 并可选投影 `state_on_failure`（442-445），再经 `_record_terminal_failure`（452-462）留 `_error`（455-456）→ 返回 `False`；成功时在 `_lock` 内清空 pending（448-449）→ 返回 `True`。第二个提交机会：`_run` 的 else 分支（550-556）。进程在重试前退出时由启动期 `reconcile.reconcile_startup_attempts`（`reconcile.py:227`，写点 220）把仍为 active 的 trace 行收敛为 interrupted。
- 不在任何锁内的入口（observed，不构成嵌套边）：`warn`（185-191 的 `journal.append` 全程不取锁）、`flush_trace`（193-194 → `_stream.flush()`）、`_run` 的 `_stream.flush()`（510、514）与 `_stream.close()`（557-558）、`mark_interrupted` 的 `_stream.flush()`（482）与 `_write_manifest()`（496）、`_run` 的 `_write_manifest()`（565）、`_commit_terminal_event` 的 `journal.append`（440）。
- 异常与取消路径：全部用 `with`，异常保证释放（observed）。`_run` 的终态块在 `try:`（517）/`finally:`（566-568）内：终态 append 失败经 `_commit_terminal_event(..., state_on_failure=ExecutionState.FAILED)`（545-549）把 `_state` 降级为 `FAILED` 并保留 pending，不再在 `_lock` 内拼 `TraceCommitError`；`_stream.close()` 失败拼 `TraceFlushError`（560-561）；`finally`（567 `_reject_pending_approvals`、568 `_done.set()`）在 lifecycle 块之外，567 内部只取 `_lock`（343）。`mark_interrupted` 的 flush 失败被就地捕获并写入 `_error`（483-486）；它的 append 失败**不再逃出宿主关闭路径**（487-494 → 414-450）；它的 manifest 写失败也被捕获（495-498 → 452-462 的 `ManifestWriteError`）。**取消路径**：一个停在 `trace_buffer.py:302` 的 producer 会在 `close()`（489、495、500、507）或任何 flush 的 finally（403）被唤醒，并按 `_reserve_locked` 的四个分支之一结束：288 可写校验抛 `RuntimeError("trace buffer is closed")`、291-294 `RuntimeError("trace flush failed")`、295-298 `RuntimeError("trace buffer is stopped above its pending ceiling")`、300-301 `RuntimeError("trace buffer capacity wait timed out")`（回归测试 `tests/test_trace_buffer_backpressure.py:194-220`、`222-247`、`315-334`、`336-367`）。
- 嵌套获取：持本锁时取 `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write`（148 一条路径，observed）与 `angelus.exec.manifest`（411 → `checkpoint_store.py:149`；578-583 → 584）。`_reject_pending_approvals`（343、380、567）与 `_write_manifest`（221 → 578、377 → 578）属同一 RLock 重入，不是跨锁。**未发现**持本锁取 `angelus.exec.attempt.lifecycle` 的路径，也**未发现**持本锁进入 `angelus.exec.attempt.done.wait()` 的路径（`wait()` 383-385 无锁；`_run` 需要同一把锁才能置位 `_done`，持锁等待会自锁，当前无该调用点 —— observed）。
- 粒度评估：**已明显收窄**，收窄的正是 I/O。剩余偏大的两处是 `commit_checkpoint`（411-412，整段 checkpoint 提交）与 `publish_ephemeral`（140-151，含流写入与最多 30 s 的容量等待）。
- 建议（proposed，本版不改码）：
  1. `commit_checkpoint`（411-412）：引入 generation 序号，锁内只固定"代号 + 认领"，锁外写盘。风险：检查点与 journal 提交顺序错乱，需先补恢复侧测试。
  2. `publish_ephemeral`（140-151）：把 `_stream.append`（148）移出 `_lock`，只保留序号分配与列表裁剪（141、142-146、149-151）在锁内。等价性理由：序号与 `_ephemeral_events` 顺序仍由本锁串行，TraceBuffer 自带两把锁。风险：`_ephemeral_events` 的可见顺序与 durable 流顺序可能不再严格一致（record 已在 142-146 固定了 `ephemeral_sequence`）。**本版补充**：容量等待已从"无超时"变成"最多 `_reserve_timeout`（缺省 30 s）"，但仍是持 attempt 锁的等待（风险 1）。
  3. 旧建议 3（"`start` 与 `request_stop` 的 `_write_manifest()` 若要移出 fsync…"）仍然成立，且现在落在 `angelus.exec.attempt.lifecycle` 上（见风险 4）。
  4. ~~`transition` 与 `request_stop` 的 `journal.append`：建议保留在（attempt）锁内~~ —— **本条作废**：实现已把它们移出 `_lock`，改由 `angelus.exec.attempt.lifecycle` 串行（236、376）。保留在此仅作历史记录。

### `angelus.exec.attempt.done`

- 受保护状态与不变量：`_done`（`execution_attempt.py:114`）只在 `_run` 的 `finally`（568）置位，语义是"worker 已到达终态清理"，与 `mark_interrupted`（不置位，docstring 465-471 的 468 明说）严格分离。
- 获取点：`set()` 568；`is_set()` 257（审批前置判定）、274（条件谓词）、473（`mark_interrupted` 早退）；`wait(timeout)` 385。
- 临界区跨度：无 —— Event 不持锁（observed）。
- 锁内阻塞：无。`wait()`（383-385）阻塞调用方但不持锁；`sigint_supervisor.py:73` 正利用这一点在无锁状态等待（observed）。
- 异常与取消路径：`_done.set()` 位于 `finally`（566-568），即使 557-565 抛异常也会置位（observed）。
- 嵌套获取：无（473 是"持 `angelus.exec.attempt` 时读 Event"，不构成获取）。
- 粒度评估：紧凑，无需缩小。
- 建议（proposed）：保持现状；把"禁止持 `angelus.exec.attempt` 时 `_done.wait()`"写成显式约束（当前无该调用点，observed）。

### `angelus.exec.manifest`

- 用途：`execution-manifest.json` 由两个发布者投影 —— `CheckpointStore.commit`（读旧 manifest → 合并 `checkpoint` → 原子写）与 `ExecutionAttempt._write_manifest`（读旧 manifest → 合并生命周期字段 → 原子写）。两者必须在同一把锁里完成"读-改-写"，否则后写者会用旧快照覆盖对方字段（文档 62-79）。
- 结构（observed）：`_MANIFEST_LOCKS = LockPool("checkpoint_store.manifest_locks")`（`checkpoint_store.py:59`）；`manifest_lock`（62-79）返回 `PooledLock` 句柄（79 的 `borrow`）。模块级 guard 已删除，同步改由池自身的 `LockPool._guard`（`angelus/lock_pool.py:120`）承担；该 guard 是叶子（不包裹任何互斥量 acquire，见 `angelus/lock_pool.py:33-37` 的协议说明与 244-252、157-169 的实现）。`checkpoint_store.py` 本轮未改动，行号与上一版一致。
- 池容量与淘汰（observed，`lock_pool.py`）：上限默认 `DEFAULT_POOL_LIMIT = 256`（54），可用环境变量 `ANGELUS_LOCK_POOL_LIMIT`（57）覆盖，解析在 `pool_limit`（62-80）；`_prune`（194-209）按 LRU 淘汰 **pin 计数为 0** 的条目，被持有或被等待的条目永不淘汰（201-208）；"没有空闲条目可淘汰"的哨兵是模块级 `_MISSING`（86）。`borrow`（144-155）只返回句柄，真正的互斥量在首次 `__enter__` 的 `_pin`（157-169）里创建，因此句柄可以长期缓存而不钉住条目。**结论：本池有界且可淘汰空闲条目。**
- 获取点（observed）：`checkpoint_store.py:149-191`（`commit`，含 184 的 journal 追加）与 `execution_attempt.py:584-608`（`_write_manifest`）。
- 嵌套：`_write_manifest` 先在 578-583 取 `angelus.exec.attempt` 快照并**释放**后才在 584 取本锁 → 方向 `angelus.exec.attempt → angelus.exec.manifest`；`commit_checkpoint`（411-412）持 `angelus.exec.attempt` 进入 `checkpoint_store.py:149`，同方向。外层还有一条：`start`（221）与 `request_stop`（377）在 `angelus.exec.attempt.lifecycle` 内调 `_write_manifest`，故 `angelus.exec.attempt.lifecycle → angelus.exec.manifest` 也成立（observed）。三条方向一致。
- 本锁内不再取任何其它锁（叶子，observed）：`checkpoint_store.py:192-193` 的 `_prune_run_graphs` 已在 `with manifest_lock` 之外。
- 本锁修复了旧风险 4（manifest 读-改-写回退窗口）。
- 回归测试：`tests/test_execution_attempt.py:82-108` 的 `test_manifest_projection_keeps_checkpoint_under_concurrent_writes`（并发 `_write_manifest` 循环 + 25 次 `commit_checkpoint`）；终态补偿的恢复侧覆盖见 `271-310` 与 `312-366`。

### `angelus.exec.traceBuffer`

- 保护：`_pending`（每 `StreamKey` 一个 bytearray，134）、`_pending_bytes`（138，已接受但未落盘的字节数；含已认领但未提交的字节，因为前缀只在提交成功后才删除 439-440）、`_heads`（139；`_StreamHead` 28-42 的 `live_bytes`/`revision`/`rejected` 40-42）、`_opening`（141）、`_thread`（143）、`_error`（146）、`_flush_failures`（150）、`_rejected`（153）、`_dropped_bytes`（154）、`_closed`（155）、`_closing`（158）。
- 不变量（类文档 62-85，observed）：`_lock` 只保护内存状态，**不跨** store I/O、不跨写线程 `start()`、不跨写线程 `join`；`_write_lock` 串行化 store 写；两把锁都需要时先取 `_write_lock`，任何持有 `_lock` 的路径都不等待 `_write_lock`。越过硬上限的 producer 在 `_cond`（130，包裹 `_lock`）上等待，因此它的等待释放 `_lock`；释放容量的 flush 在**释放 `_write_lock` 之后**唤醒它，且从不等待 producer（75-84）；**该等待是有界的**（82-84）。
- 硬上限与容量（observed）：`_threshold = flush_at`（124，缺省 32768，93）、`_max_pending`（125，缺省 `flush_at * 4`，115-116）、`_reserve_timeout`（126，缺省 `_DEFAULT_RESERVE_TIMEOUT = 30.0`，25）、`_MAX_FRAGMENT_BYTES = 1024 * 1024`（22，在 196-197 拒绝超限片段）。上界不变量：**`_pending_bytes ≤ max(_max_pending, 1 MiB)`**（`_fits_locked` 251-263 的 261-262 空缓冲例外 + 196-197 的片段上限）。`append` 在 212 先预留容量再发布字节游标（209-211 的注释），所以"多个 producer 排在 `_write_lock` 后面"时聚合字节也不会越过上限（回归测试 `tests/test_trace_buffer_backpressure.py:85-112`）。
- 等待循环（`_reserve_locked` 265-302，observed）：`failures` 取 epoch（285）、`deadline`（286）；循环内 288 重检可写 → 289 `_fits_locked` 放行 → 291-294 epoch 变化则抛 `trace flush failed` → 295-298 `_stop` 已置位则抛 stopped → 299-301 超时则抛 timed out → 302 `_cond.wait(remaining)`。
- 获取点（逐行，`_lock` 共 16 处）：201（`append`）、324（`_open_stream_once` 占位）、343（open 失败回填）、348（open 成功回填）、363 / 370（`_start_writer` 复查与回填）、394 / 399 / 402（`_flush_pending` 失败记账 / 成功清除 / finally 通知）、413（`_commit_pending_locked` 认领）、437（提交后清前缀与计数）、448（`_discard_rejected`）、480 / 493 / 497 / 506（`close`）。
- 临界区真实跨度（缩进 observed）：201-230、324-331、343-345、348-351、363-365、370-371、394-396、399-400、402-403、413-423、437-440、448-457、480-489、493-495、497-500、506-507。
- 锁内 I/O：**无**（observed）。store 调用点有两处且都在锁外：`trace_buffer.py:339-341`（`store.open_stream`，在 324-331 的占位块之后、348-351 的回填块之前，无 `_lock` 也**无** `_write_lock`）与 `trace_buffer.py:428-430`（`store.append_chunk`，在 `_write_lock` 内、`_lock` 外）。`Thread.start()`（369）在 `_write_lock` 内、`_lock` 外。`join(timeout=2)`（509）在两把锁之外。
- 唯一的锁内等待：`_cond.wait(remaining)`（302，在 `_reserve_locked` 265-302 内，由 212 在 `_lock` 内调用）。它按 `Condition` 语义用 RLock 的 `_release_save`/`_acquire_restore` **完全释放** `_lock`（含递归层数）再阻塞，返回前重取（observed：`threading.Condition.wait` 源码）；每个等待者会分配一把 stdlib 私有的 waiter 锁（同一源码），它不是 Angelus 的锁家族、也不被任何其它路径获取，因此不引入排序边（observed 源码 / inferred 无并发影响）。等待的唤醒源：任何一次 `_flush_pending` 的 finally（402-403，**在 391-392 的 `_write_lock` 释放之后**）与 `close()` 的 489 / 495 / 500 / 507。等待本身有 30 s 缺省上限（286 / 301）。
- `append` 的锁边界（observed）：177-197 校验与片段上限 → 200 `_open_stream_once`（占位，可阻塞在同一 key 的 `done.wait()`，334）→ 201-230 `_lock` 块（202 可写校验、203-208 对已拒流的丢弃、212 预留容量（**可能等待**）、214-218 等待后被拒流的再检、219-226 发布游标与入队、229 `pressure` 判定、230 `wants_thread` 判定）→ 231-232 `_start_writer` / 233-234 `_flush_pending`（都在锁外）。
- `close()` 的锁边界（observed）：`try:`（478）→ `with self._write_lock:`（479）→ `with self._lock:`（480-489，判 `_closed` 481-482、置 `_closing` 486、`notify_all` 489）→ `_flush_pending()`（491，内部再取 `_write_lock` 重入）→ 失败回滚 `_closing` 并再 `notify_all`（493-495）→ 成功置 `_closed` 并取 `thread` 引用（497-500，含 `notify_all` 500）→ 退出两个 `with` → `finally: self._stop.set()`（501-502）+ `notify_all`（506-507）→ `if thread is not None: thread.join(timeout=2)`（508-509）。因此 join 处在**完全无锁**状态，且调用方 `_run`（`execution_attempt.py:557-558`）也不持 `angelus.exec.attempt` / `angelus.exec.attempt.lifecycle`（位于 518-556 的 lifecycle 块之后）。
- 逐流永久拒绝（observed，本版新增）：`_commit_pending_locked`（405-440）对每个认领批次调 `store.append_chunk`（428-430）；`ValueError`（`trace_store.py:455-456` 的 sealed / revision 变化）被 431-436 捕获后调 `_discard_rejected`（442-457，在 `_lock` 448-457 内删除该流前缀、置 `head.rejected` 451、扣 `_pending_bytes` 455、记 `_rejected`/`_dropped_bytes` 456-457），循环继续提交其它流；其它异常直接向上传播。`append` 侧对 `rejected` 流只写零长度游标并计入 `_dropped_bytes`（203-208 → `_drop_locked` 236-249），不再占容量、不再移动 `live_bytes`（回归测试 `tests/test_trace_buffer_backpressure.py:288-313`）。
- 失败语义（observed，与上一版结论相反）：`_error`（146）**不再**拦截后续 `append`/`flush`；`_require_writable_locked`（304-312）只看 `_closed`/`_closing`（311）。失败记录在 `_flush_failures`（395）与 `_error`（396），下一次**完全成功**的 flush 在 399-400 清空 `_error`；停在 302 的等待者凭 epoch 变化在 291-294 抛出（回归测试 `tests/test_trace_buffer_backpressure.py:249-268`、`270-286`）。
- 异常与取消路径：全部用 `with`，异常保证释放（observed）。`close()` 的重复调用幂等返回（481-482，注意此时 `finally` 仍会再置一次 `_stop`，502）；`_flush_pending` 抛错时 `_closing` 被清回（494）并 `notify_all`（495），`_stop` 仍被置位（502）——即"关闭失败后写线程已被停掉但 `_closed` 仍为 False、`_closing` 回到 False"，后续 `append` 会再次被接受（311 不再拦），但一旦超过上限就在 295-298 直接抛 `RuntimeError("trace buffer is stopped above its pending ceiling")`（回归测试 `tests/test_trace_buffer_backpressure.py:315-334`）。
- 嵌套获取：同锁重入（`close` 491 → `_flush_pending` 391 是**同一把 `_write_lock`** 的重入）；跨锁方向只有 `_write_lock → _lock`（363、370、394、399、402，以及 391 内 `_commit_pending_locked` 的 413、437 与 `_discard_rejected` 的 448）。`_lock` 内不取 `_write_lock`（231-234 在 201-230 块之外），也不取 attempt / lifecycle 锁（observed）。
- 粒度评估：**紧凑**。`append`（201-230）只做内存更新与阈值判定，随后在锁外启动写线程与触发 flush；容量等待虽然发生在块内，但释放了 `_lock` 且有 30 s 上限。
- 建议（proposed，本版不改码）：
  1. `store.open_stream`（339-341）若要纳入 `_write_lock`，需要评估"不同 key 的流头并发"与"单把写锁的争用"取舍；当前实现允许不同 key 并发打开（observed）。
  2. `close()` 失败路径（493-495）可考虑同时置 `_closed`（或让 `_require_writable_locked` 在 `_stop` 已置位时也拒绝），避免"写线程已停但仍接受 `append` 到撞上限"的窗口（风险 5 的延伸）。
  3. `_opening` 的 `done.wait()`（334）建议加显式超时或断言 owner 必在某锁内，以防将来新增无锁调用者（见风险 7）。
  4. `_reserve_locked` 的等待已有 30 s 上限（286 / 301），但它是"持 attempt 锁等待"（风险 1）；如需进一步压短，可考虑把 `reserve_timeout` 与 `flush_interval` 绑定或暴露为 attempt 级配置。
  5. 类文档 131-132 仍写 `_write_lock` "Serializes store writes (open_stream/append_chunk)"，与代码（`open_stream` 在 339-341、不在 `_write_lock` 内）不一致 —— 旧观察仍然存在（observed，本版不改码）。

### `angelus.exec.traceBuffer.write`

- 受保护状态与不变量：`store.append_chunk` 的提交序列（428-430）与 `_heads[key].revision` 的单调性（437-440 在 `_lock` 内递增，认领值与 `expected_revision` 一起构成乐观校验，见 `trace_store.py:449-459`）；逐流拒绝记账（`_discard_rejected` 442-457，在 `_write_lock` 下、`_lock` 内）；写线程创建/启动握手（362-371，文档 356-360 说明"持 `_write_lock` 时 `close()` 才读 `_thread`，因此不会观察到已占位但未启动的线程"）。
- 获取点（逐行）：362（`_start_writer`）、391（`_flush_pending`）、479（`close`）。全文件仅此三处（observed）。
- 临界区真实跨度：362-371（含 363-365 的 `_lock` 复查、366-369 的线程构造 + `start()`、370-371 的 `_thread` 回填）、391-392（`with self._write_lock:` → 392 `_commit_pending_locked()`；真正的批循环在 405-440）、479-500（close 的 `_write_lock` 部分）。
- 锁内 I/O：**有**。`trace_buffer.py:428-430` 的 `store.append_chunk` → `trace_store.py:453` 的 `with self.connection(write=True)` → `trace_store.py:79` 新建连接 `timeout=5`、`trace_store.py:84` `BEGIN IMMEDIATE`，每批新开连接（observed；busy 等待时长未测量）。`Thread.start()`（369）也在本锁内（开销未测量）。`join(timeout=2)`（509）已在本锁之外（observed）。
- 与容量等待的关系（observed）：`notify_all`（402-403）在 `finally` 里、**在 `with self._write_lock`（391-392）退出之后**执行，因此被唤醒的 producer 不会与刚释放容量的提交抢 `_write_lock`（`tests/test_trace_buffer_backpressure.py:85-112` 覆盖了该顺序下的一致性）。
- 异常与取消路径：`with` 保障释放；`append_chunk` 抛 `ValueError` 时该流被丢弃后继续（431-436），其它异常从 `_commit_pending_locked` 传到 `_flush_pending`（393-397）：在 `_lock` 内 `_flush_failures += 1`（395）并留 `_error`（396），随后向上传播；此前已成功的流其前缀已清（439-440），故重试不会重复提交（与 `_flush_pending` 文档 374-389 一致，observed）；`finally`（402-403）仍会 `notify_all`，等待中的 producer 于是醒来并按 291-294 抛出 `RuntimeError("trace flush failed")`（回归测试 `tests/test_trace_buffer_backpressure.py:222-247`）。**后台路径**：`_run`（511-526）只 `continue`（524-526）继续 tick，**不再**在 `_run` 里记 `_error`、置 `_stop` 或 `notify_all`（上一版的 386-390 已不存在）。
- 嵌套获取：`_write_lock → _lock`（363、370、394、399、402，以及 391 → 413、437、448）；`close` 内 491 的 `_flush_pending` 是同锁重入（`_write_lock` 已是 RLock）。本锁内不取 attempt / lifecycle / manifest 锁（observed）。
- 粒度评估：**偏大但语义必需**——它是 store 写的唯一串行点，且写线程的 `start()` 握手也依赖它。真正可优化的是 `open_stream` 未纳入本锁（见 `angelus.exec.traceBuffer` 建议 1）。
- 建议（proposed）：保持单锁；若要做"锁外提交多流批量"，需在 `trace_store.py` 侧提供跨流单事务 API，否则 `append_chunk` 的 `expected_revision` 校验无法合批。

### `angelus.exec.traceBuffer.stop`

- `_stop`（142）是写线程计时器的停止信号：`set()` **只**在 502（`close()` 的 `finally`，锁外）；`is_set()` 在 230（`append` 的 `wants_thread` 判定）、295（`_reserve_locked`：计时器已停则**抛错**而不是继续等容量）、364（`_start_writer` 复查）；写线程以 `_stop.wait(self._interval)`（520，默认 `flush_interval=0.25`，见 92）轮询。Event 不持锁。
- 注意（observed，与上一版相反）：`_reserve_locked` 的 295-298 把"timer 已停"当成"拒绝这个片段"（旧版是"接受、不再等"），因此 `close()` 失败后（`_closing` 回滚、`_stop` 已置位）缓冲不会再增长到下一个上限，而是让超额 `append` 抛 `RuntimeError("trace buffer is stopped above its pending ceiling")`（回归测试 `tests/test_trace_buffer_backpressure.py:315-334`）。

### `angelus.exec.sigint`

- `_pending`（`angelus/modules/execution_module/sigint_supervisor.py:35`）是"收到 SIGINT"的一次性收据标志；`note_sigint`（37-39）只 `set()`，不做任何锁、join 或 I/O（文档 14-19 明确）；`take_pending`（41-50）在 47 `is_set()`、49 `clear()`；`request_force_stop_all`（52-63）在 60 取稳定快照后逐次 `attempt.request_stop(force=True, reason=reason)`（62）；`wait_for_stop_all`（65-74）逐个 `attempt.wait(self.deadline_seconds)`（73；`deadline_seconds` 33，缺省 5.0 见 21），超时才 `attempt.mark_interrupted`（74）；`force_stop_all`（76-84）串起请求与等待。
- **本版删除**（observed）：`install_signal_handlers` / `install` / `restore` 与 `_previous`（上一版的 36、38-51、99-101）—— 本类不再安装/替换/恢复进程信号处理器，文档 14-19 与 81 明示宿主负责（Uvicorn 的 `handle_exit`）。宿主侧落点在 `angelus/core.py`：`start_signal_drain`（247-263，daemon 线程 `angelus-signal-drain`）、`drain_signals`（265-279，在 `_shutdown_lock` 275 内消费收据并调 `_apply_sigint_force_stop` 278）、`receive_sigint`（281-290，只 `note_sigint` 290）、`_apply_sigint_force_stop`（292-307，298 取 `_shutdown_lock`、301 置 `_sigint_received`、302-306 stderr 公告、307 `request_force_stop_all`）、`shutdown`（309+，330 才 `wait_for_stop_all`）。
- 获取点：`set()` 39；`is_set()` 47；`clear()` 49。
- 临界区跨度：无（Event，不持锁）。
- 锁内阻塞：无。`wait_for_stop_all` 的 `attempt.wait(self.deadline_seconds)`（73）在无锁状态等待，超时才调 `mark_interrupted`（74），而 `mark_interrupted` 只在 472-480 持 `angelus.exec.attempt`、在 487-494 持 `angelus.exec.attempt.lifecycle`（flush 482 与 manifest 496 在锁外），因此这条路径对 attempt 两类锁的占用都很短（observed）。
- 异常与取消路径：无 `with`；`take_pending`（41-50）先判 47 再 `clear()` 49，重复调用返回 `False`（47-48）。
- 嵌套获取：自身无锁；间接进入 attempt 锁的区间是 62 的 `request_stop` 与 74 的 `mark_interrupted` 内部，逐次获取/释放（observed）。
- 粒度评估：紧凑（设计上刻意不在等待时持锁，文档 14-19）。
- 建议（proposed）：保持 Event 模式；若将来需要"关闭中"状态的可查询投影，应新增独立字段而不是引入 supervisor 锁，避免把 5 s 等待包进新锁。
- 回归测试：`tests/test_execution_attempt.py:110-129`、`131-137`、`165-200`、`202-227`、`229-248`、`250-268`。

## 本地边

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | acquire-while-held | `angelus.exec.attempt` | `start` / `transition` / `request_stop` / `mark_interrupted` / `_run` 终态段在 lifecycle 块内取 `_lock`（另经 `_commit_terminal_event` 的 442、448） | `execution_attempt.py:215-222,229-236,365-377,487-494,518-556` | observed |
| `angelus.exec.attempt.lifecycle` | acquire-while-held | `angelus.exec.manifest` | 221 与 377 在 lifecycle 块内调 `_write_manifest` → 584；两条路径都在 578-583 先取一次 `_lock` | `execution_attempt.py:221,377,578-584` | observed |
| `angelus.exec.attempt.lifecycle` | 无嵌套等待 | — | 锁内不取 `angelus.exec.traceBuffer(.write)`，也不等待本模块的 Event / 条件变量；只有 372 进 llmfetcher 控制器（unresolved） | `execution_attempt.py:215-222,229-236,365-377,487-494,518-556` | observed |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.traceBuffer` | 持 attempt 锁调 `_stream.append`（148），其 `with self._lock`（201-230）在 attempt 锁内执行 | `execution_attempt.py:140-151,148` → `trace_buffer.py:201-230` | observed |
| `angelus.exec.attempt` | **wait-for（容量条件，有界）** | `angelus.exec.traceBuffer` 的 `_cond`（130） | `_pending_bytes` 已达硬上限（`_max_pending`，或非空缓冲）时，producer 在 `_reserve_locked` 的 `_cond.wait(remaining)`（302）阻塞：**等待期间释放 trace 的 `_lock`，但 `angelus.exec.attempt` 仍被持有**，最长 `_reserve_timeout`（缺省 30 s，126 / 25），到期抛 RuntimeError（301）；唤醒源为任一 `_flush_pending` 的 finally（402-403）与 `close()` 的 489/495/500/507 | `execution_attempt.py:148` → `trace_buffer.py:212,265-302,402-403` | observed（最坏等待时长未测量，见风险 1） |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.traceBuffer.write` | 同一路径：`append` 在 `_lock` 之外调 `_start_writer`（231-232 → 362）与压力触发 `_flush_pending`（233-234 → 391） | `execution_attempt.py:148` → `trace_buffer.py:231-234,362,391` | observed |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.manifest` | `commit_checkpoint`（411-412）→ `checkpoint_store.py:149`；`_write_manifest` 的快照块 578-583 → 584 | `execution_attempt.py:411-412,578-584`；`checkpoint_store.py:149` | observed |
| `angelus.exec.traceBuffer.write` | acquire-while-held | `angelus.exec.traceBuffer` | `_start_writer`（362→363、370）、`_flush_pending`（391→394、399、402，及 392 → 413、437、448）、`close`（479→480、493、497、506） | `trace_buffer.py:362-371,391-403,405-457,479-500` | observed |
| `angelus.exec.traceBuffer.write` | wait-for（锁外 join） | `angelus.exec.traceBuffer.stop` + 写线程 | `close()` 在 `_write_lock` 内固定 `thread`（499）、退出 `with` 后 `finally` 置 `_stop`（502），再 `join(timeout=2)`（508-509）；写线程收 `_stop` 后退循环（520） | `trace_buffer.py:478-509,520` | observed |
| `angelus.exec.attempt` | wait-for（条件变量） | 浏览器审批（API 线程） | `request_mcp_approval` 在 273-276 等待审批（timeout 300 s），被 `resolve_mcp_approval`（318）、`_reject_pending_approvals`（350，来自 339/380/567）或 `_done` 置位（568）唤醒 | `execution_attempt.py:272-278,318,350,567-568` | observed |
| `angelus.exec.sigint` | wait-for | `angelus.exec.attempt.done` | SIGINT 关闭窗口内等待 attempt 完成，有界（`deadline_seconds` 5.0 s） | `sigint_supervisor.py:65-74`；`execution_attempt.py:383-385` | observed |

- 未发现反向边：本轮核对范围内没有任何"持 `angelus.exec.attempt` 再取 `angelus.exec.attempt.lifecycle`"的路径，也没有"持 `angelus.exec.manifest` / `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write` / `angelus.exec.sigint` 再取 `angelus.exec.attempt` 或 `angelus.exec.attempt.lifecycle`"的路径（observed）。因此本模块的链是单层的：`angelus.exec.attempt.lifecycle → angelus.exec.attempt → {angelus.exec.traceBuffer.write → angelus.exec.traceBuffer}` 且 `angelus.exec.attempt.lifecycle → angelus.exec.manifest`。
- 本版新增的容量等待**不构成环**（observed）：唤醒方（`_flush_pending` 的 finally、`close()`）都不取 `angelus.exec.attempt` 或 `angelus.exec.attempt.lifecycle`；等待者则释放了 trace 的 `_lock`。但"持 attempt 锁等别人 flush"仍是一条**等待依赖**，只是现在有 30 s 缺省上限（见风险 1）。
- 注意：`close()` 的 `join(timeout=2)`（509）**不在任何锁内**（既不在 `_write_lock`，也不在 `_lock`，调用方 `execution_attempt.py:557-558` 也不持 attempt / lifecycle 锁 —— 557 位于 518-556 的 lifecycle 块之后）——这是 observed 事实。
- 注意：`bypass` 型入口（不构成边）见 `angelus.exec.attempt` 小节的"不在任何锁内的入口"。

## 非锁互斥标记与握手

| 标记 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_terminal_committed` | `execution_attempt.py:116` | 终态生命周期事实的"单赢者门"：`mark_interrupted`（472-480，473 判）与 `_run`（519-537，525 判）只有赢家改终态并做持久化 | 普通 bool，**只**在 `angelus.exec.attempt` 内读写 | observed |
| `_pending_terminal_event`（本版新增） | `execution_attempt.py:118` | 终态事实在 `_lock` 外 append 失败后的补偿副本：`_commit_terminal_event` 在 442-445 记入（并可同时投影 `state_on_failure`）、448-449 成功清空；`_run` 在 551-552 读取并在 556 重试；进程先退出时由启动期 `reconcile.reconcile_startup_attempts` 收敛 | 普通 `tuple[str, dict]` / `None`，**只**在 `angelus.exec.attempt` 内读写（442-445、448-449、551-552） | observed |
| `_closing` | `trace_buffer.py:158` | close 期间对 `append` 的临时拒绝：486 置位，498 成功则转 `_closed`，494 在 flush 失败时清回 | 普通 bool，只在 `_lock` 内读写（311 读） | observed |
| `_pending_bytes` / `_max_pending` / `_reserve_timeout` | `trace_buffer.py:138,125,126` | 已接受但未落盘的字节计数、硬上限与容量等待上限；`append` 在 212 预留、226 累加、440 提交后扣减；`_fits_locked` 261-263 用前两者判定是否等待，286 用第三者算 deadline | 普通 int，只在 `_lock` 内读写（测试用 `with buffer._lock` 读取，见 `tests/test_trace_buffer_backpressure.py:62-65`） | observed |
| `_flush_failures` / `_rejected` / `_dropped_bytes`（本版新增） | `trace_buffer.py:150,153,154` | flush 失败 epoch（395 递增，291-294 比对）、永久被拒的流集合与随之丢弃的字节数（448-457 记账、249 累加） | 只在 `_lock` 内读写（395、448-457、249） | observed |
| `_cond`（容量握手） | `trace_buffer.py:130` | 包裹 `_lock` 的条件变量：等待在 302（有界），唤醒在 403 / 489 / 495 / 500 / 507；`wait()` 期间 `_lock` 完全释放 | 与 `_lock` 同一把底层锁（无第二把业务锁）；stdlib 每等待者一把私有 waiter 锁 | observed（`threading.Condition.wait` 源码核对） |
| `_StreamOpen.done` / `.error` | `trace_buffer.py:45-58` | 每个未提交流头的占位；owner 负责 `store.open_stream`（339-341），peer 无锁 `done.wait()`（334）后重读（335-336 抛出同一异常） | Event + 字段，由 `_opening` 表与 `_lock` 交接（324-331、343-345、348-351） | observed |
| `_pending_write` / `_tx_depth` | 见 `../console_module/LOCK_RELATION.md`（跨模块，非本区） | — | — | — |

## 风险

1. **持 `angelus.exec.attempt` 的容量等待（observed 机制 / 有界 30 s）**：`publish_ephemeral`（140-151）持 attempt 锁调 `_stream.append`（148）；当 `_pending_bytes` 已达硬上限时，producer 在 `trace_buffer.py:302` 的 `_cond.wait(remaining)` 上等待，**最长 `_reserve_timeout`（126，缺省 30 s，25）**，到期抛 `RuntimeError("trace buffer capacity wait timed out")`（301）。等待期间 trace 的 `_lock` 被释放（所以不是"持 `_lock` 等 `_write_lock`"），但**attempt 锁一直被持有** —— 该 attempt 的 `snapshot()`（389）、`result()`（395）、审批（252/272）、`_write_manifest` 快照（578）等全部被挡住最多 30 s。**实际最坏延迟未测量**；上界由 `_write_lock` 内单次 SQLite `append_chunk`（`trace_store.py:79` timeout=5、`trace_store.py:84` `BEGIN IMMEDIATE`）与 `_commit_pending_locked`（405-440）遍历的 pending 流数共同决定，且等待会被每一轮 flush 的 `notify_all`（402-403）重新评估（不是"一次性等满 30 s"）。liveness（inferred，非保证）：能走到 302 说明 `_fits_locked` 不成立（289）且 `_stop` 未置位（295），而写入过字节的 `append` 在 231-232 已经（或即将）启动 timer 线程，因此存在一个会在 `flush_interval`（缺省 0.25 s，92）后尝试 flush 的线程；若该线程或任何调用方 flush 失败，等待者会在 291-294 抛出而不是继续等；`close()` 会在 489/495/500/507 广播并让等待者按 288 或 295-298 的路径结束。
2. **持锁做 SQLite 写（observed，仍存在）**：`publish_ephemeral`（140-151）持 `angelus.exec.attempt` 调 `_stream.append`（148），其内部可能落到 `trace_buffer.py:428-430` 的 `store.append_chunk` —— 每次新连接 + `BEGIN IMMEDIATE` + busy timeout 5 s（`trace_store.py:79,84`）。`_commit_pending_locked`（405-440）会遍历全部 pending 流逐个提交，故最坏持锁时间约为"pending 流数 × 单事务 busy 等待"（inferred，未测量）。`append` 路径上的 `store.open_stream`（339-341）同样是持 attempt 锁的 SQLite 写。
3. **`commit_checkpoint` 仍为最长 `_lock` 临界区（observed，已知残留）**：411-412 把 `checkpoint_store.py:132-194` 整段（两次原子写 + fsync + journal 追加 + 清理）包在 `angelus.exec.attempt` 内。
4. **生命周期事实的 fsync（observed）**：`start` / `request_stop` 的 `_write_manifest()` 现在都在 `angelus.exec.attempt.lifecycle` 内（221、377）。fsync 本身仍在最外层锁内：`_write_manifest`（570-608）的 587 读 + 608 原子写（`checkpoint_store.py:39` fsync、`checkpoint_store.py:44` 目录 fsync）会阻塞任何想发布生命周期事实的线程（它们都要在 215 / 229 / 365 / 487 / 518 取同一把 lifecycle 锁）。`mark_interrupted`（496）与 `_run`（565）的同一调用则在 lifecycle 之外（observed）。`transition`（236）在 lifecycle 内做的只有 `journal.append`（`trace_store.py:206` 事务）。
5. **manifest 读-改-写窗口（已修复）**：`_write_manifest` 的"读旧 manifest + 原子写"在 578-583 取快照后、584 起由 `angelus.exec.manifest` 串行，`commit` 同理（`checkpoint_store.py:149-191`）。修复前的推论（`mark_interrupted` 与 `_run` 在无锁状态执行该序列，可能把 `checkpoint` 字段回退）保留备查；**未经运行时验证**。
6. **写线程 join 已锁外，但有界依赖 `_stop`（observed）**：`close()` 在 `_write_lock` 内固定 `thread` 后才释放（499→502），随后 502 置 `_stop`、509 `join(timeout=2)`；写线程循环 `_stop.wait(0.25)`（520）。若写线程正卡在 SQLite busy 等待（`trace_store.py:79` 上限 5 s）内，2 s join 会超时且 `close()` 返回值不反映该超时（`join` 返回值被丢弃，509）→ 后台线程可能仍在提交（inferred：最坏情况下 daemon 线程在解释器退出时被截断）。
7. **`_opening` 的 `done.wait()` 是无超时等待（observed 代码 / inferred 可达性）**：334 处无超时。`_open_stream_once`（314-353）在 `append` 里**每次**调用（200，位于 201 的 `_lock` 之前），但对已存在的 key 在 326-327 立刻返回；而 `append` 的唯一调用点是 `execution_attempt.py:148`（在 `angelus.exec.attempt` 内），故同一 key 的第二个调用者必须先拿到 attempt 锁，wait 分支实际不可达（inferred，依据"单一调用点 + attempt 锁串行"）。**若将来新增不经 attempt 锁的 `append` 调用者**，`publish_ephemeral` 将持 attempt 锁无界等待 334 行。
8. **条件变量 wait_for 释放后重取**：唤醒路径（318、350）在 API 线程上执行，`_reject_pending_approvals`（343-350）在锁内只改字典并发通知，无 I/O（observed）。`_reject_pending_approvals` 也被 `request_stop`（380，lifecycle 之外）与 `_run` 的 `finally`（567，lifecycle 之外）调用，两处的 `_lock` 占用都很短。
9. **`store.open_stream` 不在 `_write_lock` 内**：不同 key 的流头可由不同线程并发打开，彼此只由 SQLite `BEGIN IMMEDIATE` 与 busy timeout 5 s 串行（observed；`_lock` 只在 324-331 与 348-351 短暂持有）。类文档 131-132 的措辞（"`_write_lock` serializes store writes (open_stream/append_chunk)"）与代码不一致（observed，旧观察仍然存在）。
10. **新串行点不覆盖的两类 journal 追加（observed）**：`warn`（185-191，全程无锁）与 `checkpoint_committed`（`checkpoint_store.py:184`，只在 `_lock` 内）都不在 `angelus.exec.attempt.lifecycle` 下，因此"生命周期事实是一个有序前缀"这一不变量不覆盖它们。**本版补充**：终态事实多了一条补偿通道 —— `_pending_terminal_event` 的重试仍在 518-556 的 lifecycle 块内（556），所以重试成功时不会越过更晚的生命周期事实；但若进程在重试前退出，补偿性收敛由启动期的 `reconcile.reconcile_startup_attempts`（`reconcile.py:227`，写点 220，依据注释 213-219）完成，它当时不再持有 `manifest_lock`、也不存在本进程的 attempt（`observed`）。
11. **硬上限只约束"已接受字节"，不约束单片段（observed）**：`_fits_locked` 261-262 在 `_pending_bytes == 0` 时无条件接受一个 fragment（196-197 允许到 1 MiB），所以上界是 `max(_max_pending, 1 MiB)` 而不是 `_max_pending`；对 attempt 的默认流（`_max_pending = 131072`）意味着单次 append 可把缓冲从 0 抬到 1 MiB，但**第二个**片段会被 263 拦住（回归测试 `tests/test_trace_buffer_backpressure.py:114-136`、`138-159`）。这是有意的（避免片段为自己等待），但内存上界应按 1 MiB 记账。
12. **`_error` 不再当门 + 逐流丢弃的新边界（observed，本版新增）**：`_error`（146）只作诊断，下一次成功 flush 会清空（399-400），`_require_writable_locked`（304-312）不再因它拒绝写入 —— 因此重试会真正重发字节，"绝不重复提交"完全依赖 `revision` 校验（`trace_store.py:449-459`）与"提交成功后才删前缀"（439-440）。逐流丢弃（442-457）意味着一个被 store 永久拒绝的流（sealed / revision 前进）**静默丢字节**：字节不落盘、只留 `head.rejected`（451）与 `_rejected`/`_dropped_bytes`（456-457）记账，调用方看到的只是零长度游标（236-249）。是否需要把它暴露给 attempt 的 `_error`（或一条 runtime warning）是未决设计问题（unresolved）。

## 临界区与锁粒度

- 审计范围：`angelus/modules/execution_module/` 的 `execution_attempt.py`、`trace_buffer.py`、`sigint_supervisor.py`，以及 `checkpoint_store.py` 的 `manifest_lock` / `LockPool` 迁移点；只读引用 `trace_store.py`、`journal.py`、`reconcile.py`、`angelus/lock_pool.py`、`angelus/core.py` 作为锁内 I/O、收敛路径与锁池的落地实现（未修改任何源码）。
- 方法：按源码缩进核定每个 `with` 块的起止行（缩进 observed）。**未做运行时测量**，因此不给实例数、耗时、吞吐，也不声称无死锁。
- 本版对上一版的改写（均是缩进 observed）：
  1. `execution_attempt.py` 行号整体位移并新增终态补偿：`_lifecycle_lock` 123→**129**、`_lock` 125→**131**、`_mcp_approval_condition` 129→**135**、`_done` 110→**114**、`_terminal_committed` 112→**116**、`_pending_terminal_event` **118（新增）**；lifecycle 获取点 209/223/359/431/454→**215/229/365/487/518**；`_lock` 获取点 22 处（134/191/195/210/224/246/266/289/324/329/337/360/383/389/405/416/429/455/483/489/491/507）→**25 处**（140/197/201/216/230/252/272/295/330/335/343/366/389/395/411/442/448/455/472/485/519/551/560/562/578）；跨度 360-368→**366-374**、455-473→**519-537**、416-424→**472-480**；`_write_manifest` 499-537→**570-608**（快照 507-512→**578-583**）；`publish_ephemeral` 134-145→**140-151**；`commit_checkpoint` 405-406→**411-412**。
  2. `trace_buffer.py` 行号整体位移并新增上界与逐流拒绝（526 行）：`_lock` 104→**127**、`_cond` 107→**130**、`_write_lock` 110→**133**、`_stop` 119→**142**、`_pending` 111→**134**、`_pending_bytes` 115→**138**、`_heads` 116→**139**、`_opening` 118→**141**、`_thread` 120→**143**、`_error` 121→**146**、`_closed` 122→**155**、`_closing` 125→**158**；`_reserve_locked` 190-213→**265-302**（`_cond.wait` 213→**302**）、`append` 锁块 166-184→**201-230**、`_flush_pending` 286-325→**373-403**、`close` 337-375→**469-509**（`join` 375→**509**）；新增 `_DEFAULT_RESERVE_TIMEOUT`（25）、`_reserve_timeout`（126）、`_flush_failures`（150）、`_rejected`（153）、`_dropped_bytes`（154）、`_commit_pending_locked`（405-440）、`_discard_rejected`（442-457）。
  3. `sigint_supervisor.py` 重写（84 行）：删除 `install_signal_handlers` / `install` / `restore` 与 `_previous`；`_pending` 34→**35**；`note_sigint` **37-39**、`take_pending` **41-50**、`request_force_stop_all` **52-63**、`wait_for_stop_all` **65-74**（`wait` 86→**73**、`mark_interrupted` 87→**74**）、`force_stop_all` **76-84**；宿主侧移到 `angelus/core.py`（247-263、265-279、281-290、292-307、309+）。
  4. **结论改写**：(a) 容量等待由"无超时"改为"缺省 30 s 上限并抛错"（286 / 301）；(b) 后台 flush 失败**不再**在 `_run` 里记 `_error`、置 `_stop` 或 `notify_all`（上一版的 386-390 已不存在），改为 `_flush_pending` 的 393-397 + finally 402-403；(c) `_error` 不再是"非空即拒绝"的门，`require_writable` 只看 `_closed`/`_closing`（311）；(d) 终态 append 失败不再在 `_lock` 内回滚 `_state` 后丢弃，而是 pending + 重试 + 启动期 reconciliation 收敛。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | 生命周期事实的发布顺序（started / state_changed / stop_requested / interrupted / 终态）、start 与 request_stop 的 manifest 投影 | 215, 229, 365, 487, 518 | 215-222, 229-236, 365-377, 487-494, 518-556 | 有：`_write_manifest`（221、377 → 570-608：587 读文件 + 608 原子写，`checkpoint_store.py:39` fsync、`checkpoint_store.py:44` 目录 fsync）；`journal.append`（222、236、376、440 → `trace_store.py:206` 事务、`trace_store.py:79` timeout=5）；372 → llmfetcher 控制器（unresolved） | 偏大（含两次 fsync），但它是把 I/O 从 `_lock` 移出的唯一手段；`mark_interrupted`（496）与 `_run`（565）的 manifest 已在其外 | observed |
| `angelus.exec.attempt` | `_state`(104)/`_started_at`(106)/`_finished_at`(108)/`_error`(110)/`_result`(112)、`_terminal_committed`(116)、`_pending_terminal_event`(118)、`_ephemeral_events`/`_ephemeral_sequence`(120-121)、`_mcp_approvals`/`_mcp_remembered_approvals`/`_sse_subscribers`(133-136)、manifest 快照 | 140, 197, 201, 216, 230, 252, 272, 295, 330, 335, 343, 366, 389, 395, 411, 442, 448, 455, 472, 485, 519, 551, 560, 562, 578 | 140-151, 197-198, 201-202, 216-220, 230-233, 252-265, 272-278, 295-326, 330-331, 335-337, 343-350, 366-374, 389-390, 395-396, 411-412, 442-445, 448-449, 455-456, 472-480, 485-486, 519-537, 551-552, 560-561, 562-564, 578-583 | 有（只剩两段真实阻塞）：`_stream.append`（148 → `trace_buffer.py:200,201-230,302,339-341,362,391,428-430`，**含最多 30 s 的容量等待**）；`checkpoint_store.py:132-194` 整段提交（412）；另 372 → llmfetcher 控制器（unresolved）；`Condition.wait_for(timeout=300)`（273-276，等待期间释放锁） | 偏大（`commit_checkpoint` 与 `publish_ephemeral`），终态段与生命周期 I/O 已全部出锁 | observed |
| `angelus.exec.attempt.done` | 终态信号 `_done`（114） | set 568；查询 257, 274, 473；`wait()` 385 | 无锁临界区（Event 不持锁） | `_done.wait(timeout)`（383-385）阻塞调用方且不持锁 | 紧凑 | observed |
| `angelus.exec.manifest` | manifest 文件的读-改-写窗口（`_write_manifest` 584-608、`commit` `checkpoint_store.py:149-191`） | `execution_attempt.py:584`；`checkpoint_store.py:149` | 584-608；`checkpoint_store.py:149-191` | 有：587 读文件（`json.loads`）；`checkpoint_store.py:173`/`191` 两次原子写（含 fsync 与目录 fsync）；184 的 journal 追加（`trace_store.py:206`） | 紧凑且是叶子（锁内不取其它锁）；有界池，空闲条目可回收 | observed |
| `angelus.exec.traceBuffer` | `_pending`(134)/`_pending_bytes`(138)/`_heads`(139)/`_opening`(141)/`_thread`(143)/`_error`(146)/`_flush_failures`(150)/`_rejected`(153)/`_dropped_bytes`(154)/`_closed`(155)/`_closing`(158)；`_cond`(130) 的底层锁 | 201, 324, 343, 348, 363, 370, 394, 399, 402, 413, 437, 448, 480, 493, 497, 506 | 201-230, 324-331, 343-345, 348-351, 363-365, 370-371, 394-396, 399-400, 402-403, 413-423, 437-440, 448-457, 480-489, 493-495, 497-500, 506-507 | 无 store I/O；**唯一阻塞是 302 的 `_cond.wait(remaining)`（等待时释放本锁，上限 30 s）**；store 调用（339-341, 428-430）、`Thread.start()`（369）、`join`（509）都在本锁之外 | 紧凑；容量等待不违反"无人持 `_lock` 等 `_write_lock`" | observed |
| `angelus.exec.traceBuffer.write` | store 写序列（`append_chunk`，428-430）、`revision` 单调性（437-440）与逐流拒绝记账（448-457）与写线程 start 握手（362-371） | 362, 391, 479 | 362-371, 391-392, 479-500 | 有：`store.append_chunk`（428-430 → `trace_store.py:79` timeout=5、`trace_store.py:84` `BEGIN IMMEDIATE`）；`Thread.start()`（369，开销未测量）；`_commit_pending_locked` 的 `while True` 批量循环（412-440）被 `close()`（491）、`flush()`（467）与写线程周期任务（522）共同调用；notify 在锁外的 `finally`（402-403） | 偏大但不可再缩（它是唯一的 store 写串行点）；`join` 已移出（509） | observed |
| `angelus.exec.traceBuffer.stop` | 写线程停止信号（142） | set 502；`is_set()` 230, 295, 364；`wait()` 520 | 无持锁临界区（Event） | 无：`_stop.wait(0.25)`（520）在无锁状态等待 | 紧凑 | observed |
| `angelus.exec.sigint` | `_pending`（35） | set 39（`note_sigint`）；`is_set()` 47、`clear()` 49（`take_pending`） | 无持锁临界区（Event） | 无：`attempt.wait(self.deadline_seconds)`（73）在无锁状态等待 | 紧凑 | observed |

### `angelus.exec.traceBuffer`

- 受保护状态与不变量（见上文同名小节）：`_pending`（134）、`_pending_bytes`（138）、`_heads`（139）、`_opening`（141）、`_thread`（143）、`_error`（146）、`_flush_failures`（150）、`_rejected`（153）、`_dropped_bytes`（154）、`_closed`（155）、`_closing`（158）。不变量：`revision` 仅在 `store.append_chunk` 成功后 +1（437-440），失败批次保留在内存（`_commit_pending_locked` 的文档 406-411）；`live_bytes` 含 pending 字节（224）；`_closed`/`_closing` 时 `append` 抛 `RuntimeError`（311-312），`_error` 非空**不再**拦截写入（304-312）；**`_pending_bytes ≤ max(_max_pending, 1 MiB)`**（261-263、196-197）。
- 获取点（逐行，16 处）：201（`append`）、324（`_open_stream_once` 占位）、343（占位失败回填）、348（占位成功回填）、363 / 370（`_start_writer` 复查与回填）、394 / 399 / 402（`_flush_pending` 失败记账 / 成功清除 / finally 通知）、413（`_commit_pending_locked` 认领）、437（提交后清空）、448（`_discard_rejected`）、480 / 493 / 497 / 506（`close`）。
- 临界区真实跨度（缩进 observed）：201-230、324-331、343-345、348-351、363-365、370-371、394-396、399-400、402-403、413-423、437-440、448-457、480-489、493-495、497-500、506-507。
- 锁内 I/O：**无**（observed）。`store.open_stream`（339-341）与 `store.append_chunk`（428-430）都在锁外（后者在 `_write_lock` 内）；`Thread.start()`（369）在 `_write_lock` 内、`_lock` 外；`join(timeout=2)`（509）在两把锁之外。
- 唯一的锁内等待是容量等待（302，见上文与风险 1）；它释放 `_lock`，并有 30 s 缺省上限（286 / 301）。
- 异常与取消路径：见上文同名小节（481-482 幂等、493-495 回滚 `_closing`、501-507 finally、`close` 491 的 `_flush_pending`、`_run` 520-526）。
- 嵌套获取：同锁重入与 `_write_lock → _lock`（observed）。
- 粒度评估：**紧凑**。
- 建议（proposed，本版不改码）：见上文同名小节的 5 条。

### `angelus.exec.traceBuffer.write`

- 受保护状态与不变量、获取点（362、391、479）、临界区跨度（362-371、391-392、479-500）、锁内 I/O、异常路径、嵌套获取与粒度评估见上文同名小节；本版变化是行号位移、批循环移入 `_commit_pending_locked`（405-440）、逐流拒绝（442-457），以及"notify 在释放 `_write_lock` 之后"的顺序（402-403，承上一版）。

### `angelus.exec.sigint`

- 受保护状态与不变量：`_pending`（`angelus/modules/execution_module/sigint_supervisor.py:35`）是"收到 SIGINT"的一次性收据；`note_sigint`（37-39）只 `set()`，不做锁、join 或磁盘 I/O（文档 14-19 明确）。本类**不再**持有 `_previous` 或任何进程信号处理器状态（`install`/`restore`/`install_signal_handlers` 已删除）。
- 获取点：`set()` 39；`is_set()` 47；`clear()` 49。
- 临界区跨度：无（Event，不持锁）。
- 锁内阻塞：无。`wait_for_stop_all`（65-74）的 `attempt.wait(self.deadline_seconds)`（73，默认 5.0 s，见 21/33）在无锁状态等待，超时才调 `mark_interrupted`（74）；`mark_interrupted` 的持久化在 attempt 两类锁之外（472-480、487-494，flush 482 与 manifest 496 在外），因此这条路径对锁的占用很短（observed）。
- 异常与取消路径：无 `with`；`take_pending`（41-50）在确认 pending 后先 `clear()`（49）再返回 `True`，重复调用返回 `False`（47-48）。
- 嵌套获取：自身无锁；间接进入 attempt 锁的区间是 `request_force_stop_all`（62）与 `wait_for_stop_all`（74）内部，逐次获取/释放（observed）。
- 粒度评估：紧凑（设计上刻意不在等待时持锁，文档 14-19）。
- 建议（proposed）：保持 Event 模式；若将来需要"关闭中"状态的可查询投影，应新增独立字段而不是引入 supervisor 锁，避免把 5 s 等待包进新锁。

### 覆盖与未决

- 未核对：`ExecutionController.request_stop`（`execution_attempt.py:372` 在 attempt 锁内、也在 lifecycle 锁内调用；其 force canceller 回调在控制器锁外执行但仍在 attempt 两把锁内，llmfetcher 控制器内部细节不在本区）→ unresolved；相关权威记录见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)。
- 未核对：`attach_sse`/`detach_sse`（330、335；`detach_sse` 在 339 调 `_reject_pending_approvals`）的调用方（HTTP 层）是否另有锁 → unresolved（不在本区）。
- 未核对：`angelus/lock_pool.py` 的池本身与 `SharedObjectPool`（376-435）的完整并发契约属锁基础设施，本版只就地确认了 `LockPool._guard`（120）、`_pin`/`_unpin`/`_prune`（157-209）与 `PooledLock.__enter__`/`__exit__`（244-255）对"被持有或被等待的条目不会淘汰"的支撑（observed）。
- 未核对：`reconcile.reconcile_startup_attempts`（`reconcile.py:227`）的完整收敛矩阵属启动期路径，本版只确认写点 220、其依据注释 213-219 与"在 `angelus/core.py` 的 `__init__` 内调用、进程启动期无并发 attempt"这一前提；权威记录见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md) 风险表。
- 未测量：锁内 SQLite busy 等待、fsync、Trace flush 批次、`Thread.start()` 的时长，以及**容量等待（`trace_buffer.py:302`）的实际最坏延迟**（风险 1）；**未运行任何测试**（本版为文档同步，只引用既有测试文件作为证据）。
- 未发现：本版核对范围内没有"持 `angelus.exec.attempt` 再取 `angelus.exec.attempt.lifecycle`"的路径，也没有"持 `angelus.exec.manifest` / `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write` / `angelus.exec.sigint` 再取 attempt 两类锁"的路径（observed，范围限本模块）。
- 引用边界：`../console_module/LOCK_RELATION.md`、`../swarm_module/LOCK_RELATION.md` 属其它并行工人的范围，本文件只作相对链接引用；`angelus/modules/execution_module/checkpoint_store.py` 的 `_write_json_atomically`（24-53）被 console 与 application 两个子模块引用，行号本版复核一致。
