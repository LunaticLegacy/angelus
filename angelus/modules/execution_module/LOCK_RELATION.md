# execution_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/execution_module/`，状态 **initial**（本轮按工作树当前内容重新核定了行号与全部临界区跨度，并新增锁 `angelus.exec.attempt.lifecycle`）。
- 证据基线：静态阅读源码缩进（本环境 `git` 不可用，未能记录 revision）；**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。等级口径：observed = 源码逐行可见；inferred = 由 observed 结构推论并注明假设；unresolved = 本区范围外或无法静态确认；proposed = 尚未实施的设计建议。
- 本轮最重要的一条结构改动：`ExecutionAttempt` 现在有**两把**锁。新增的 `angelus.exec.attempt.lifecycle`（`execution_attempt.py:123`）串行"生命周期事实"（状态迁移 + 记录它的 journal 追加），`angelus.exec.attempt`（`_lock`，125）只保护内存字段；**`_lock` 的任何块内都不再有 `journal.append` 或 `_write_manifest` 的 I/O**（observed）。锁定顺序恒为 `angelus.exec.attempt.lifecycle → angelus.exec.attempt → angelus.exec.manifest`。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | `execution_attempt.py::ExecutionAttempt._lifecycle_lock`（123） | RLock | 每 attempt | attempt 生命周期（保留至会话归档） | observed |
| `angelus.exec.attempt` | `execution_attempt.py::ExecutionAttempt._lock`（125）+ `_mcp_approval_condition = Condition(self._lock)`（129） | RLock + Condition | 每 attempt | attempt 生命周期（保留至会话归档） | observed |
| `angelus.exec.attempt.done` | `execution_attempt.py::_done`（110） | Event | 每 attempt | attempt 生命周期 | observed |
| `angelus.exec.manifest` | `checkpoint_store.py::manifest_lock`（62-79）→ `_MANIFEST_LOCKS = LockPool(...)`（59） | `PooledLock`（`angelus/lock_pool.py:206-367`），代理底层 `threading.RLock`（`angelus/lock_pool.py:89`） | 按 `os.path.normcase(str(Path(path).resolve()))`（79）的 manifest 文件路径；进程本地**有界**动态池 | 进程生命周期；池条目按 LRU 回收（只回收未被持有/等待的条目） | observed |
| `angelus.exec.traceBuffer` | `trace_buffer.py::TraceBuffer._lock`（92） | RLock | 每 attempt 的 stream（由 attempt 持有，`execution_attempt.py:118`） | attempt 生命周期；`close()` 结束写线程 | observed |
| `angelus.exec.traceBuffer.write` | `trace_buffer.py::TraceBuffer._write_lock`（95） | RLock | 每 attempt 的 stream（与 `angelus.exec.traceBuffer` 同一对象） | 同上 | observed |
| `angelus.exec.traceBuffer.stop` | `trace_buffer.py::TraceBuffer._stop`（100） | Event | 每 attempt 的 stream | 同上 | observed |
| `angelus.exec.sigint` | `sigint_supervisor.py::_pending`（34） | Event | 进程单例（supervisor） | 进程生命周期 | observed |

### `angelus.exec.attempt.lifecycle`

- 保护的不是字段值，而是**生命周期事实的发布顺序**：`execution_started`（216）、`execution_state_changed`（230）、`stop_requested`（370）、`execution_interrupted`（433）与 worker 终态事件（479，取自 `execution_completed` / `execution_stopped` / `execution_failed`）互不交错，且不会越过更早的生命周期事实。另有两次 manifest 投影在这把锁下发布：215（`start`）与 371（`request_stop`）。
- 获取点（逐行，共 5 处）：209（`start`）、223（`transition`）、359（`request_stop`）、431（`mark_interrupted`）、454（`_run` 终态段）。
- 临界区真实跨度（`with` 到块体末行，缩进 observed）：209-216、223-230、359-371、431-433、454-485。
- 锁内仍有的阻塞（observed）：215 与 371 → `_write_manifest()`（`execution_attempt.py:499-537`：516 读文件、537 原子写，落 `checkpoint_store.py:24-53` 的 `mkstemp` + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44））；216、230、370、433、479 → `journal.append`（`trace_store.py:199-238`，事务在 `trace_store.py:206`，busy timeout 见 `trace_store.py:79`；230 传 `sync=False`，但 `journal.py:17-20` 声明该参数不再降低持久性，仍为 FULL 事务）；366（`request_stop`）→ `self.controller.request_stop(mode, reason=reason)`（llmfetcher 控制器，不在本区，unresolved）。锁内**不**等待本模块的任何 Event 或条件变量（observed）。
- 锁外部分（同样是 observed）：`mark_interrupted` 的 `_stream.flush()`（426）与 `_write_manifest()`（434）；`_run` 终态段的 `_stream.close()`（487）与 `_write_manifest()`（494）；`start` 的线程启动（219，`threading.Thread(...).start()`）。
- 嵌套（observed）：持本锁取 `angelus.exec.attempt`（210、224、360、455、483）与 `angelus.exec.manifest`（215 → 513、371 → 513）。锁内不取 `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write`（`_stream.append` 只出现在 `publish_ephemeral` 的 134-145，不在本锁的任何一个块内）。
- 与 `angelus.exec.attempt` 的方向：`_lock` 的 22 个块（见下）都不取本锁，故不存在反向边（observed）。也就是说本锁是这两族的最外层，族内没有"绕回去"的边；这**不**等于无死锁，因为锁内仍可能被 SQLite busy 或 fsync 阻塞（时长未测量）。

### `angelus.exec.attempt`

- 保护：生命周期字段 `_state`（100）、`_started_at`（102）、`_finished_at`（104）、`_error`（106）、`_result`（108）、终态单赢者门 `_terminal_committed`（112）、临时事件缓冲 `_ephemeral_events` / `_ephemeral_sequence`（114-115）、审批状态 `_mcp_approvals` / `_mcp_remembered_approvals` / `_sse_subscribers`（127-130），以及 manifest 投影用的字段快照（507-512）。
- 获取点（逐行，共 22 处）：134（`publish_ephemeral`）、191（`ephemeral_cursor`）、195（`ephemeral_events`）、210（`start`）、224（`transition`）、246 与 266（`request_mcp_approval` 两段）、289（`resolve_mcp_approval`）、324（`attach_sse`）、329（`detach_sse`）、337（`_reject_pending_approvals`）、360（`request_stop`）、383（`snapshot`）、389（`result`）、405（`commit_checkpoint`）、416 与 429（`mark_interrupted`）、455 / 483 / 489 / 491（`_run`）、507（`_write_manifest` 取快照）。其中 246 / 266 / 289 / 324 / 329 / 337 是经 `_mcp_approval_condition`（129，包裹同一把 `_lock`）取得的。
- 临界区真实跨度（缩进 observed）：134-145、191-192、195-196、210-214、224-227、246-259、266-272、289-320、324-325、329-331、337-344、360-368、383-384、389-390、405-406、416-424、429-430、455-473、483-485、489-490、491-493、507-512。
- 本轮被收窄的三处（observed）：`start` 由 197-203 收为 210-214；`transition` 由 208-212 收为 224-227；`request_stop` 由 338-347 收为 360-368；`_run` 终态块由 424-442 收为 455-473。`journal.append`（216、230、370、433、479）与 `_write_manifest`（215、371、434、494）**全部**落在 `_lock` 之外。
- 条件变量：`_mcp_approval_condition`（129）复用同一把 RLock；`wait_for(...)`（267-270）在等待期间释放锁、上限 300 s，返回前重取；`notify_all()` 在 312（`resolve_mcp_approval`）与 344（`_reject_pending_approvals`）。
- 锁内阻塞（逐项，observed；`_lock` 内只剩三段真实阻塞 —— 142、366、406）：
  - 142 → `self._stream.append(record)`：持本锁进入 `TraceBuffer`（`trace_buffer.py:146` 先做流头占位，`trace_buffer.py:147-160` 取 `_lock`；阈值触发时 `trace_buffer.py:163-164` → `246` 取 `_write_lock` 并做 SQLite 写，见 `angelus.exec.traceBuffer.write`）；
  - 366 → `self.controller.request_stop(mode, reason=reason)`（llmfetcher 控制器，unresolved）；
  - 406 → `checkpoint_store.py:132-194` 整段：151 读旧 manifest、173 run-graph 原子写（compact）、184 journal 追加、191 manifest 原子写；192-193 的 `_prune_run_graphs` 已在 `manifest_lock` 之外但仍在 `_lock` 内；
  - 267-270 的 `wait_for(timeout=300)` **不是**持锁阻塞：它按条件变量语义释放 `_lock` 并在返回前重取。
- 不在任何锁内的入口（observed，不构成嵌套边）：`warn`（179 的 `journal.append` 全程不取锁）、`flush_trace`（188 → `_stream.flush()`）、`_run` 的 `_stream.flush()`（446、450）与 `_stream.close()`（487）、`mark_interrupted` 的 `_stream.flush()`（426）与 `_write_manifest()`（434）、`_run` 的 `_write_manifest()`（494）。
- 终态单赢者门：`_terminal_committed`（112）只在 `_lock` 内置位 —— `mark_interrupted`（417-421，早退条件 `_done.is_set() or _terminal_committed`）与 `_run`（461-462，早退条件 `_terminal_committed` 或 `_state is INTERRUPTED`）。赢家在**锁外**持久化，但两侧的 journal 追加仍由 `angelus.exec.attempt.lifecycle` 串行（431-433、454-485），因此"中断事实"与"worker 终态事实"不会乱序发布（observed）。
- 异常与取消路径：全部用 `with`，异常保证释放（observed）。`_run` 的终态块在 `try:`（453）/`finally:`（495-497）内：journal 追加失败（479 抛错）在 `_lock` 内把 `_state` 改回 `FAILED` 并拼 `TraceCommitError`（483-485）；`_stream.close()` 失败拼 `TraceFlushError`（487-490）；`finally`（496-497）无论如何都执行 `_reject_pending_approvals` 与 `_done.set()`，均不持锁。`mark_interrupted` 的 flush 失败被就地捕获并写入 `_error`（426-430），不泄漏锁。`_write_manifest` 的读失败被 `(OSError, JSONDecodeError)` 吞掉（516-519），537 的写失败向上抛出。
- 嵌套获取：持本锁时取 `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write`（142 一条路径，observed）与 `angelus.exec.manifest`（405 → `checkpoint_store.py:149`；507 → 513）。`_reject_pending_approvals`（374、496）与 `_write_manifest`（215 → 507）属同一 RLock 重入，不是跨锁。**未发现**持本锁取 `angelus.exec.attempt.lifecycle` 的路径，也**未发现**持本锁进入 `angelus.exec.attempt.done.wait()` 的路径（`wait()` 377-379 无锁；`_run` 需要同一把锁才能置位 `_done`，持锁等待会自锁，当前无该调用点 —— observed）。
- 粒度评估：**已明显收窄**，收窄的正是 I/O。剩余偏大的两处是 `commit_checkpoint`（405-406，整段 checkpoint 提交）与 `publish_ephemeral`（134-145，含流写入）。
- 建议（proposed，本轮不改码）：
  1. `commit_checkpoint`（405-406）：引入 generation 序号，锁内只固定"代号 + 认领"，锁外写盘。风险：检查点与 journal 提交顺序错乱，需先补恢复侧测试。
  2. `publish_ephemeral`（134-145）：把 `_stream.append`（142）移出 `_lock`，只保留序号分配与列表裁剪（135、143-145）在锁内。等价性理由：序号与 `_ephemeral_events` 顺序仍由本锁串行，TraceBuffer 自带两把锁。风险：`_ephemeral_events` 的可见顺序与 durable 流顺序可能不再严格一致（record 已在 136-140 固定了 `ephemeral_sequence`）。
  3. 旧建议 3（"`start` 与 `request_stop` 的 `_write_manifest()` 若要移出 fsync…"）仍然成立，且现在落在 `angelus.exec.attempt.lifecycle` 上（见风险 3）。
  4. ~~`transition` 与 `request_stop` 的 `journal.append`：建议保留在（attempt）锁内~~ —— **本条作废**：本轮实现已把它们移出 `_lock`，改由 `angelus.exec.attempt.lifecycle` 串行（230、370）。保留在此仅作历史记录。

### `angelus.exec.attempt.done`

- 受保护状态与不变量：`_done`（`execution_attempt.py:110`）只在 `_run` 的 `finally`（497）置位，语义是"worker 已到达终态清理"，与 `mark_interrupted`（不置位，docstring 411-414 明说）严格分离。
- 获取点：`set()` 497；`is_set()` 251（审批前置判定）、268（条件谓词）、417（`mark_interrupted` 早退）；`wait(timeout)` 379。
- 临界区跨度：无 —— Event 不持锁（observed）。
- 锁内阻塞：无。`wait()`（377-379）阻塞调用方但不持锁；`sigint_supervisor.py:86` 正利用这一点在无锁状态等待（observed）。
- 异常与取消路径：`_done.set()` 位于 `finally`（495-497），即使 486-494 抛异常也会置位（observed）。
- 嵌套获取：无（417 是"持 `angelus.exec.attempt` 时读 Event"，不构成获取）。
- 粒度评估：紧凑，无需缩小。
- 建议（proposed）：保持现状；把"禁止持 `angelus.exec.attempt` 时 `_done.wait()`"写成显式约束（当前无该调用点，observed）。

### `angelus.exec.manifest`

- 用途：`execution-manifest.json` 由两个发布者投影 —— `CheckpointStore.commit`（读旧 manifest → 合并 `checkpoint` → 原子写）与 `ExecutionAttempt._write_manifest`（读旧 manifest → 合并生命周期字段 → 原子写）。两者必须在同一把锁里完成"读-改-写"，否则后写者会用旧快照覆盖对方字段（文档 62-79）。
- 本轮变化（observed）：原来的 `_MANIFEST_LOCKS` 字典 + `_MANIFEST_LOCKS_GUARD` 已替换为一个 `LockPool("checkpoint_store.manifest_locks")`（`checkpoint_store.py:59`）；`manifest_lock`（62-79）返回 `PooledLock` 句柄（79 的 `borrow`）。**模块级 guard 已删除**，同步改由池自身的 `LockPool._guard`（`angelus/lock_pool.py:114`）承担；该 guard 是叶子（不包裹任何互斥量 acquire，见 `angelus/lock_pool.py:33-37` 的协议说明与 238-246、151-174 的实现）。
- 池容量与淘汰（observed，`lock_pool.py`）：上限默认 `DEFAULT_POOL_LIMIT = 256`（54），可用环境变量 `ANGELUS_LOCK_POOL_LIMIT`（57）覆盖，解析在 `pool_limit`（62-80）；`_prune`（188-203）按 LRU 淘汰 **pin 计数为 0** 的条目，被持有或被等待的条目永不淘汰（195-201）。`borrow`（138-149）只返回句柄，真正的互斥量在首次 `__enter__` 的 `_pin`（151-163）里创建，因此句柄可以长期缓存而不钉住条目。**结论更新：本池不再"无淘汰"。**
- 获取点（observed）：`checkpoint_store.py:149-191`（`commit`，含 184 的 journal 追加）与 `execution_attempt.py:513-537`（`_write_manifest`）。
- 嵌套：`_write_manifest` 先在 507-512 取 `angelus.exec.attempt` 快照并**释放**后才在 513 取本锁 → 方向 `angelus.exec.attempt → angelus.exec.manifest`；`commit_checkpoint`（405-406）持 `angelus.exec.attempt` 进入 `checkpoint_store.py:149`，同方向。外层还有一条：`start`（215）与 `request_stop`（371）在 `angelus.exec.attempt.lifecycle` 内调 `_write_manifest`，故 `angelus.exec.attempt.lifecycle → angelus.exec.manifest` 也成立（observed）。三条方向一致。
- 本锁内不再取任何其它锁（叶子，observed）：`checkpoint_store.py:192-193` 的 `_prune_run_graphs` 已在 `with manifest_lock` 之外。
- 本锁修复了旧风险 4（manifest 读-改-写回退窗口）。
- 回归测试：`tests/test_execution_attempt.py:78` 的 `test_manifest_projection_keeps_checkpoint_under_concurrent_writes`（并发 `_write_manifest` 循环 + 25 次 `commit_checkpoint`）。

### `angelus.exec.traceBuffer`

- 保护：`_pending`（96）、`_heads`（97，`_StreamHead.live_bytes`/`revision`，见类文档 24-34）、`_opening`（99，进行中的流头占位）、`_thread`（101）、`_error`（102）、`_closed`（103）、`_closing`（106）。
- 不变量（类文档 61-64，observed）：`_lock` 只保护内存状态，**不跨** store I/O、不跨写线程 `start()`、不跨写线程 `join`；`_write_lock` 串行化 store 写；两把锁都需要时先取 `_write_lock`，任何持有 `_lock` 的路径都不等待 `_write_lock`。
- 仍存在的一处文档/代码不一致：`store.open_stream`（`trace_buffer.py:203`）**不在** `_write_lock` 内（`_write_lock` 的获取点只有 226、246、287），它由按 key 的 `_opening` 占位串行化（188-201，回填 212-215）。类文档 93-94 的措辞（"`_write_lock` serializes store writes (open_stream/append_chunk)"）与代码不完全一致（observed；本轮不改码，仅记录）。
- 与 `ExecutionAttempt` 的连接（observed）：`append` 的唯一调用点是 `execution_attempt.py:142`（持 `angelus.exec.attempt`）；`flush` 由 `execution_attempt.py:188`（无锁）与 426 / 446 / 450（无锁）调用；`close` 只由 `execution_attempt.py:487`（无锁）调用。

### `angelus.exec.traceBuffer.write`

- 保护：store 写事务序列（`store.append_chunk`，`trace_buffer.py:262`）与写线程创建/启动握手（226-235）。
- 获取点：226（`_start_writer`）、246（`_flush_pending`）、287（`close`）；全文件仅此三处（observed）。
- 与 `angelus.exec.traceBuffer` 的顺序：始终 `_write_lock` → `_lock`（226→227、246→248/265、287→288/299/302），未发现反向嵌套（observed）。

### `angelus.exec.traceBuffer.stop`

- `_stop`（100）是写线程计时器的停止信号：`set()` 在 306（`close()` 的 `finally`，锁外）与 322（`_run` 保留错误后）；`is_set()` 在 160、228；写线程以 `_stop.wait(self._interval)`（316，默认 `flush_interval=0.25`，见 72）轮询。Event 不持锁。

### `angelus.exec.sigint`

- `_pending`（34）与 `attempt.wait(self.deadline_seconds)`（`sigint_supervisor.py:86`，默认 5 s，`sigint_supervisor.py:20`）→ SIGINT 监督线程 wait-for attempt 终态；超时后调 `attempt.mark_interrupted`（`sigint_supervisor.py:87`），而 `mark_interrupted` 现在只在 416-424 持 `angelus.exec.attempt`、在 431-433 持 `angelus.exec.attempt.lifecycle`（持久化 434 在锁外），因此这条路径对 attempt 两类锁的占用都很短（observed）。

## 本地边

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | acquire-while-held | `angelus.exec.attempt` | `start` / `transition` / `request_stop` / `mark_interrupted` / `_run` 终态段在 lifecycle 块内取 `_lock` | `execution_attempt.py:209-214,223-227,359-368,454-455,483-485` | observed |
| `angelus.exec.attempt.lifecycle` | acquire-while-held | `angelus.exec.manifest` | 215 与 371 在 lifecycle 块内调 `_write_manifest` → 513；两条路径都在 507-512 先取一次 `_lock` | `execution_attempt.py:215,371,507-513` | observed |
| `angelus.exec.attempt.lifecycle` | 无嵌套等待 | — | 锁内不取 `angelus.exec.traceBuffer(.write)`，也不等待本模块的 Event / 条件变量；只有 366 进 llmfetcher 控制器（unresolved） | `execution_attempt.py:209-216,223-230,359-371,431-433,454-485` | observed |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.traceBuffer` | 持 attempt 锁调 `_stream.append`（142），其 `with self._lock`（147-160）在 attempt 锁内执行 | `execution_attempt.py:134-145,142` → `trace_buffer.py:147-160` | observed |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.traceBuffer.write` | 同一路径：`append` 在 `_lock` 之外调 `_start_writer`（161-162 → 226）与压力触发 `_flush_pending`（163-164 → 246） | `execution_attempt.py:142` → `trace_buffer.py:161-164,226,246` | observed |
| `angelus.exec.attempt` | acquire-while-held | `angelus.exec.manifest` | `commit_checkpoint`（405-406）→ `checkpoint_store.py:149`；`_write_manifest` 的快照块 507-512 → 513 | `execution_attempt.py:405-406,507-513`；`checkpoint_store.py:149` | observed |
| `angelus.exec.traceBuffer.write` | acquire-while-held | `angelus.exec.traceBuffer` | `_start_writer`（226→227、234）、`_flush_pending`（246→248、265）、`close`（287→288、299、302） | `trace_buffer.py:226-235,246-267,287-304` | observed |
| `angelus.exec.traceBuffer.write` | wait-for（锁外 join） | `angelus.exec.traceBuffer.stop` + 写线程 | `close()` 在 `_write_lock` 内固定 `thread`（304）、退出 `with` 后 `finally` 置 `_stop`（305-306），再 `join(timeout=2)`（307-308）；写线程收 `_stop` 后退循环（316） | `trace_buffer.py:285-308,316` | observed |
| `angelus.exec.attempt` | wait-for（条件变量） | 浏览器审批（API 线程） | `request_mcp_approval` 等待审批，超时或被 `_reject_pending_approvals` / 终态唤醒 | `execution_attempt.py:266-272,312,344,496` | observed |
| `angelus.exec.sigint` | wait-for | `angelus.exec.attempt.done` | SIGINT 关闭窗口内等待 attempt 完成，有界（`deadline_seconds`） | `sigint_supervisor.py:78-87`；`execution_attempt.py:377-379` | observed |

- 未发现反向边：本轮核对范围内没有任何"持 `angelus.exec.attempt` 再取 `angelus.exec.attempt.lifecycle`"的路径，也没有"持 `angelus.exec.manifest` / `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write` / `angelus.exec.sigint` 再取 `angelus.exec.attempt` 或 `angelus.exec.attempt.lifecycle`"的路径（observed）。因此本模块的链是单层的：`angelus.exec.attempt.lifecycle → angelus.exec.attempt → {angelus.exec.traceBuffer.write → angelus.exec.traceBuffer}` 且 `angelus.exec.attempt.lifecycle → angelus.exec.manifest`。
- 注意：`close()` 的 `join(timeout=2)`**不在任何锁内**（既不在 `_write_lock`，也不在 `_lock`，调用方 `execution_attempt.py:487` 也不持 attempt / lifecycle 锁 —— 486 位于 454-485 的 lifecycle 块之后）——这是 observed 事实。
- 注意：`bypass` 型入口（不构成边）见 `angelus.exec.attempt` 小节的"不在任何锁内的入口"。

## 非锁互斥标记与握手

| 标记 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_terminal_committed` | `execution_attempt.py:112` | 终态生命周期事实的"单赢者门"：`mark_interrupted`（417-421）与 `_run`（461-462）只有赢家改终态并做持久化 | 普通 bool，**只**在 `angelus.exec.attempt` 内读写 | observed |
| `_closing` | `trace_buffer.py:106` | close 期间对 `append` 的临时拒绝：295 置位，302-303 成功则转 `_closed`，300 在 flush 失败时清回 | 普通 bool，只在 `_lock` 内读写（168 读） | observed |
| `_StreamOpen.done` / `.error` | `trace_buffer.py:37-50` | 每个未提交流头的占位；owner 负责 `store.open_stream`，peer 无锁 `done.wait()`（198）后重读 | Event + 字段，由 `_opening` 表与 `_lock` 交接（188-216） | observed |
| `_pending_write` / `_tx_depth` | 见 `../console_module/LOCK_RELATION.md`（跨模块，非本区） | — | — | — |

## 风险

1. **持锁做 SQLite 写（observed，仍存在）**：`publish_ephemeral`（134-145）持 `angelus.exec.attempt` 调 `_stream.append`（142），其内部可能落到 `trace_buffer.py:262` 的 `store.append_chunk` —— 每次新连接 + `BEGIN IMMEDIATE` + busy timeout 5 s（`trace_store.py:79,84`）。`_flush_pending`（246-267）会遍历全部 pending 流逐个提交，故最坏持锁时间约为"pending 流数 × 单事务 busy 等待"（inferred，未测量）。
2. **`commit_checkpoint` 仍为最长 `_lock` 临界区（observed）**：405-406 把 `checkpoint_store.py:132-194` 整段（两次原子写 + fsync + journal 追加 + 清理）包在 `angelus.exec.attempt` 内。
3. **生命周期事实的 fsync（observed，结论已改写）**：旧的"`start` / `request_stop` 持 `angelus.exec.attempt` 做 fsync"**不再成立** —— 215 与 371 现在都在 `angelus.exec.attempt.lifecycle` 内，`_lock` 已在 214 / 368 释放。但 fsync 本身仍在最外层锁内：`_write_manifest`（499-537）的 516 读 + 537 原子写（`checkpoint_store.py:39` fsync、`checkpoint_store.py:44` 目录 fsync）会阻塞任何想发布生命周期事实的线程（它们都要在 209 / 223 / 359 / 431 / 454 取同一把 lifecycle 锁）。`mark_interrupted`（434）与 `_run`（494）的同一调用则在 lifecycle 之外（observed）。`transition`（230）在 lifecycle 内做的只有 `journal.append`（`trace_store.py:206` 事务）。
4. **manifest 读-改-写窗口（已修复：见 `angelus.exec.manifest`；以下为修复前的推论，保留备查）**：`_write_manifest` 的"读旧 manifest + 原子写"在 507-512 取快照后、513 起由 `angelus.exec.manifest` 串行，`commit` 同理（`checkpoint_store.py:149-191`）。修复前的推论是：`mark_interrupted`（旧 404）与 `_run`（旧 460）在无锁状态执行该序列，可能把 `checkpoint` 字段回退。**未经运行时验证**。
5. **写线程 join 已锁外，但有界依赖 `_stop`（observed）**：`close()` 在 `_write_lock` 内固定 `thread` 后才释放（304→305），随后 306 置 `_stop`、308 `join(timeout=2)`；写线程循环 `_stop.wait(0.25)`（316）。若写线程正卡在 SQLite busy 等待（`trace_store.py:79` 上限 5 s）内，2 s join 会超时且 `close()` 返回值不反映该超时（`join` 返回值被丢弃，308）→ 后台线程可能仍在提交（inferred：最坏情况下 daemon 线程在解释器退出时被截断）。
6. **`_opening` 的 `done.wait()` 是无超时等待（observed 代码 / inferred 可达性）**：198 处无超时。本轮 `_open_stream_once`（178-217）改为在 `append` 里**每次**调用（146，位于 147 的 `_lock` 之前），但对已存在的 key 在 190-191 立刻返回；而 `append` 的唯一调用点是 `execution_attempt.py:142`（在 `angelus.exec.attempt` 内），故同一 key 的第二个调用者必须先拿到 attempt 锁，wait 分支实际不可达（inferred，依据"单一调用点 + attempt 锁串行"）。**若将来新增不经 attempt 锁的 `append` 调用者**，`publish_ephemeral` 将持 attempt 锁无界等待 198 行。
7. **条件变量 wait_for 释放后重取**：唤醒路径（312、344）在 API 线程上执行，`_reject_pending_approvals` 在锁内只改字典并发通知（337-344），无 I/O（observed）。
8. **`store.open_stream` 不在 `_write_lock` 内**：不同 key 的流头可由不同线程并发打开，彼此只由 SQLite `BEGIN IMMEDIATE` 与 busy timeout 5 s 串行（observed；`_lock` 只在 188-195 与 212-215 短暂持有）。
9. **新串行点不覆盖的两类 journal 追加（observed）**：`warn`（179，全程无锁）与 `checkpoint_committed`（`checkpoint_store.py:184`，只在 `_lock` 内）都不在 `angelus.exec.attempt.lifecycle` 下，因此"生命周期事实是一个有序前缀"这一新不变量不覆盖它们。若恢复侧或回放侧将来依赖这种前缀关系，需要显式决定它们是否纳入同一串行点。

## 临界区与锁粒度

- 审计范围：`angelus/modules/execution_module/` 的 `execution_attempt.py`、`trace_buffer.py`、`sigint_supervisor.py`，以及 `checkpoint_store.py` 的 `manifest_lock` / `LockPool` 迁移点；只读引用 `trace_store.py`、`journal.py`、`angelus/lock_pool.py` 作为锁内 I/O 与锁池的落地实现（未修改任何源码）。
- 方法：按源码缩进核定每个 `with` 块的起止行（缩进 observed）。**未做运行时测量**，因此不给实例数、耗时、吞吐，也不声称无死锁。
- 本轮对旧结论的改写（均是缩进 observed）：
  1. 新增 `angelus.exec.attempt.lifecycle`（123），5 个获取点（209、223、359、431、454）；`_lock` 的 22 个块从此不再包含 `journal.append` / `_write_manifest`。
  2. `TraceBuffer.close()`（`trace_buffer.py:279-308`）的收尾顺序是"`_write_lock`（287-304）→ 锁外 `finally` 置 `_stop`（305-306）→ 锁外 `join(timeout=2)`（307-308）"；join 不在任何 TraceBuffer 锁内，调用点 `execution_attempt.py:487` 也不持 attempt / lifecycle 锁。
  3. 锁内最坏阻塞不再由单一常量决定：残留的锁内 SQLite 写走 `trace_store.py:79` 的 `timeout=5`（旧文档记的是 10）与 `trace_store.py:84` 的 `BEGIN IMMEDIATE`；建库路径 `trace_store.py:44` 仍是 `timeout=10`（只在 `TraceStore.__init__` 的 create 分支使用）。
  4. `manifest_lock` 现在返回 `PooledLock`（`checkpoint_store.py:79`），池有界且按 LRU 回收空闲条目（`angelus/lock_pool.py:54,188-203`）；旧文档"进程本地动态池，无淘汰"的结论作废。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.exec.attempt.lifecycle` | 生命周期事实的发布顺序（started / state_changed / stop_requested / interrupted / 终态）、start 与 request_stop 的 manifest 投影 | 209, 223, 359, 431, 454 | 209-216, 223-230, 359-371, 431-433, 454-485 | 有：`_write_manifest`（215、371 → 499-537：516 读文件 + 537 原子写，`checkpoint_store.py:39` fsync、`checkpoint_store.py:44` 目录 fsync）；`journal.append`（216、230、370、433、479 → `trace_store.py:206` 事务、`trace_store.py:79` timeout=5）；366 → llmfetcher 控制器（unresolved） | 偏大（含两次 fsync），但它是把 I/O 从 `_lock` 移出的唯一手段；`mark_interrupted` / `_run` 的 manifest 已在其外 | observed |
| `angelus.exec.attempt` | `_state`(100)/`_started_at`(102)/`_finished_at`(104)/`_error`(106)/`_result`(108)、`_terminal_committed`(112)、`_ephemeral_events`/`_ephemeral_sequence`(114-115)、`_mcp_approvals`/`_mcp_remembered_approvals`/`_sse_subscribers`(127-130)、manifest 快照 | 134, 191, 195, 210, 224, 246, 266, 289, 324, 329, 337, 360, 383, 389, 405, 416, 429, 455, 483, 489, 491, 507 | 134-145, 191-192, 195-196, 210-214, 224-227, 246-259, 266-272, 289-320, 324-325, 329-331, 337-344, 360-368, 383-384, 389-390, 405-406, 416-424, 429-430, 455-473, 483-485, 489-490, 491-493, 507-512 | 有（只剩两处）：`_stream.append` → `trace_buffer.py:147,246,262`（142）；`checkpoint_store.py:132-194` 整段提交（406）；另 366 → llmfetcher 控制器（unresolved）；`Condition.wait_for(timeout=300)`（267-270，等待期间释放锁） | 偏大（`commit_checkpoint` 与 `publish_ephemeral`），终态段与生命周期 I/O 已全部出锁 | observed |
| `angelus.exec.attempt.done` | 终态信号 `_done`（110） | set 497；查询 251, 268, 417；`wait()` 379 | 无锁临界区（Event 不持锁） | `_done.wait(timeout)`（379）阻塞调用方且不持锁 | 紧凑 | observed |
| `angelus.exec.manifest` | manifest 文件的读-改-写窗口（`_write_manifest` 513-537、`commit` `checkpoint_store.py:149-191`） | `execution_attempt.py:513`；`checkpoint_store.py:149` | 513-537；`checkpoint_store.py:149-191` | 有：516 读文件（`json.loads`）；`checkpoint_store.py:173`/`191` 两次原子写（含 fsync 与目录 fsync）；184 的 journal 追加（`trace_store.py:206`） | 紧凑且是叶子（锁内不取其它锁）；有界池，空闲条目可回收 | observed |
| `angelus.exec.traceBuffer` | `_pending`(96)/`_heads`(97)/`_opening`(99)/`_thread`(101)/`_error`(102)/`_closed`(103)/`_closing`(106) | 147, 188, 207, 212, 227, 234, 248, 265, 275, 288, 299, 302, 320 | 147-160, 188-195, 207-209, 212-215, 227-229, 234-235, 248-258, 265-267, 275-276, 288-295, 299-300, 302-304, 320-321 | 无：全部为内存字典/列表操作与标志读写；store 调用（203, 262）、`Thread.start()`（233）、`join`（308）都在本锁之外 | 紧凑 | observed |
| `angelus.exec.traceBuffer.write` | store 写序列（`append_chunk`，262）与写线程 start 握手（226-235） | 226, 246, 287 | 226-235, 246-267, 287-304 | 有：`store.append_chunk`（262 → `trace_store.py:79` timeout=5、`trace_store.py:84` `BEGIN IMMEDIATE`）；`Thread.start()`（233，开销未测量）；`_flush_pending` 的 `while True` 批量循环（247-267）被 `close()`（297）、`flush()`（277）与写线程周期任务（318）共同调用 | 偏大但不可再缩（它是唯一的 store 写串行点）；`join` 已移出（307-308） | observed |
| `angelus.exec.traceBuffer.stop` | 写线程停止信号（100） | set 306, 322；`is_set()` 160, 228；`wait()` 316 | 无持锁临界区（Event） | 无：`_stop.wait(0.25)`（316）在无锁状态等待 | 紧凑 | observed |
| `angelus.exec.sigint` | `_pending`（34） | set 101（信号处理器）；`is_set()` 59、`clear()` 61 | 无持锁临界区（Event） | 无：`attempt.wait(self.deadline_seconds)`（86）在无锁状态等待 | 紧凑 | observed |

### `angelus.exec.traceBuffer`

- 受保护状态与不变量：`_pending`（每 `StreamKey` 一个 bytearray，96）、`_heads`（`_StreamHead.live_bytes`/`revision`，`angelus/modules/execution_module/trace_buffer.py:24-34`、97）、`_opening`（进行中的流头占位，99）、`_thread`（101）、`_error`（首个后台写失败，102）、`_closed`（103）、`_closing`（106）。不变量：`revision` 仅在 `store.append_chunk` 成功后 +1（265-267），失败批次保留在内存（`_flush_pending` 文档 237-245）；`live_bytes` 含 pending 字节（155）；`_closed`/`_closing` 时 `append` 抛 `RuntimeError`（168-169），`_error` 非空时 `append`/`flush` 抛 `RuntimeError`（170-171、175-176）。
- 获取点（逐行）：147（`append`）、188（`_open_stream_once`）、207、212（占位失败/成功回填）、227、234（`_start_writer` 二次检查与回填）、248、265（`_flush_pending` 认领与提交后清空）、275（`flush` 前置校验）、288、299、302（`close`）、320（`_run` 保留后台错误）。
- 临界区真实跨度（缩进 observed）：147-160、188-195、207-209、212-215、227-229、234-235、248-258、265-267、275-276、288-295、299-300、302-304、320-321。
- 锁内 I/O：**无**（observed）。store 调用点有两处且都在锁外：`trace_buffer.py:203`（`store.open_stream`，在 188-195 的占位块之后、212-215 的回填块之前，无 `_lock` 也**无** `_write_lock`）与 `trace_buffer.py:262`（`store.append_chunk`，在 `_write_lock` 内、`_lock` 外）。`Thread.start()`（233）在 `_write_lock` 内、`_lock` 外。`join(timeout=2)`（308）在两把锁之外。
- `append` 的锁边界（observed）：146 `_open_stream_once`（占位，可阻塞在同一 key 的 `done.wait()`，198）→ 147-160 `_lock` 块（148 校验可写、150-155 注解 byte 区间、156 追加 pending、159 压力判定、160 是否启动写线程）→ 161-162 `_start_writer` / 163-164 `_flush_pending`（都在锁外）。
- `close()` 的锁边界（observed）：`try:`（286）→ `with self._write_lock:`（287）→ `with self._lock:`（288-295，判 `_closed`、校验可 flush、置 `_closing`）→ `_flush_pending()`（297，内部再取 `_write_lock` 重入）→ 失败回滚 `_closing`（298-301）→ 成功置 `_closed` 并取 `thread` 引用（302-304）→ 退出两个 `with` → `finally: self._stop.set()`（305-306）→ `if thread is not None: thread.join(timeout=2)`（307-308）。因此 join 处在**完全无锁**状态，且调用方 `_run`（`execution_attempt.py:487`）也不持 `angelus.exec.attempt` / `angelus.exec.attempt.lifecycle`。
- 异常与取消路径：全部用 `with`，异常保证释放（observed）。`close()` 的重复调用幂等返回（289-290，注意此时 `finally` 仍会再置一次 `_stop`，306）；`_flush_pending` 抛错时 `_closing` 被清回（300）并向上传播，`_stop` 仍被置位（306）——即"关闭失败后写线程已被停掉但 `_closed` 仍为 False、`_closing` 回到 False"，后续 `append` 会再次被接受（168 不再拦），这是 observed 的边界行为。
- 嵌套获取：同锁重入（`close` 297 → `_flush_pending` 246 是**另一把锁**的重入；`_start_writer` 226 与 `_flush_pending` 246 是 `_write_lock` 重入）；跨锁方向只有 `_write_lock → _lock`（observed）。本锁内不取 attempt / lifecycle 锁，也不取 `_write_lock`（`append` 在 `_lock` 之外才调 `_start_writer` / `_flush_pending`，161-164，observed）。
- 粒度评估：**紧凑**。`append`（147-160）只做内存更新与阈值判定，随后在锁外启动写线程与触发 flush。
- 建议（proposed，本轮不改码）：
  1. 修正类文档 93-94 与代码的不一致（`_write_lock` 并不覆盖 `open_stream`，203 处由 `_opening` 占位串行）。
  2. `store.open_stream`（203）若要纳入 `_write_lock`，需要评估"不同 key 的流头并发"与"单把写锁的争用"取舍；当前实现允许不同 key 并发打开（observed）。
  3. `close()` 失败路径（298-301）可考虑同时置 `_closed`，避免"写线程已停但仍接受 append"的窗口（风险 5 的延伸）。
  4. `_opening` 的 `done.wait()`（198）建议加显式超时或断言 owner 必在某锁内，以防将来新增无锁调用者（见风险 6）。

### `angelus.exec.traceBuffer.write`

- 受保护状态与不变量：`store.append_chunk` 的提交序列（262）与 `_heads[key].revision` 的单调性（265-267 在 `_lock` 内递增，认领值与 `expected_revision` 一起构成乐观校验，见 `trace_store.py:449-459`）；写线程创建/启动握手（226-235，文档 220-224 说明"持 `_write_lock` 时 `close()` 才读 `_thread`，因此不会观察到已占位但未启动的线程"）。
- 获取点（逐行）：226（`_start_writer`）、246（`_flush_pending`）、287（`close`）。全文件仅此三处（observed）。
- 临界区真实跨度：226-235（含 228-229 的 `_lock` 复查、230-233 的线程构造 + `start()`、234-235 的 `_thread` 回填）、246-267（循环：248-258 认领 → 261-264 逐流 `append_chunk` → 265-267 提交后清空前缀）、287-304（close 的 `_write_lock` 部分）。
- 锁内 I/O：**有**。`trace_buffer.py:262` 的 `store.append_chunk` → `trace_store.py:453` 的 `with self.connection(write=True)` → `trace_store.py:79` 新建连接 `timeout=5`、`trace_store.py:84` `BEGIN IMMEDIATE`，每次迭代新开连接（observed；busy 等待时长未测量）。`Thread.start()`（233）也在本锁内（开销未测量）。`join(timeout=2)`（308）已在本锁之外（observed）。
- 异常与取消路径：`with` 保障释放；`append_chunk` 抛错时 `_flush_pending` 直接向上传播（无 try/finally 吞错，261-267），此前已成功的流其前缀已清（267 已执行），故重试不会重复提交（与文档 241-244 一致，observed）。`_run` 后台路径在 317-322 捕获异常、在 `_lock` 内记 `_error` 并置 `_stop`。
- 嵌套获取：`_write_lock → _lock`（227、234、248、265、288、299、302）；`close` 内 297 的 `_flush_pending` 是同锁重入（`_write_lock` 已是 RLock）。本锁内不取 attempt / lifecycle / manifest 锁（observed）。
- 粒度评估：**偏大但语义必需**——它是 store 写的唯一串行点，且写线程的 `start()` 握手也依赖它。真正可优化的是 `open_stream` 未纳入本锁（见 `angelus.exec.traceBuffer` 建议 2）。
- 建议（proposed）：保持单锁；若要做"锁外提交多流批量"，需在 `trace_store.py` 侧提供跨流单事务 API，否则 `append_chunk` 的 `expected_revision` 校验无法合批。

### `angelus.exec.sigint`

- 受保护状态与不变量：`_pending`（`angelus/modules/execution_module/sigint_supervisor.py:34`）是"收到 SIGINT"的一次性标志；信号处理器（99-101）只 `set()`，不做任何锁与 I/O（文档 100 明确）。`_previous`（36）不是锁，由 `install`/`restore`（38-51）在宿主主线程改写（observed；依赖宿主调用约定，未见并发保护）。
- 获取点：`set()` 101；`is_set()` 59；`clear()` 61。
- 临界区跨度：无（Event，不持锁）。
- 锁内阻塞：无。`force_stop_all`（89-97）→ `request_force_stop_all`（65-76，逐次 `attempt.request_stop`，各自取 `angelus.exec.attempt.lifecycle` → `angelus.exec.attempt` 后释放）→ `wait_for_stop_all`（78-87，`attempt.wait(self.deadline_seconds)` 默认 5 s（20）在无锁状态等待，超时才调 `mark_interrupted`（87））。注意 `mark_interrupted` 现在把持久化放在 attempt 两类锁之外（见风险 3），因此这条路径对锁的占用很短（observed）。
- 异常与取消路径：无 `with`；`drain`（53-63）在确认 pending 后先 `clear()`（61）再执行关闭，重复调用返回 `False`（59-60）。
- 嵌套获取：自身无锁；间接进入 attempt 锁的区间是 `request_stop`（75）与 `mark_interrupted`（87）内部，逐次获取/释放（observed）。
- 粒度评估：紧凑（设计上刻意不在等待时持锁，文档 15-17、100）。
- 建议（proposed）：保持 Event 模式；若将来需要"关闭中"状态的可查询投影，应新增独立字段而不是引入 supervisor 锁，避免把 5 s 等待包进新锁。

### 覆盖与未决

- 未核对：`ExecutionController.request_stop`（`execution_attempt.py:366` 在 attempt 锁内、也在 lifecycle 锁内调用，llmfetcher 控制器内部锁不在本区）→ unresolved；相关权威记录见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)。
- 未核对：`attach_sse`/`detach_sse`（324、329）的调用方（HTTP 层）是否另有锁 → unresolved（不在本区）。
- 未核对：`angelus/lock_pool.py` 的池本身与 `SharedObjectPool` 的完整并发契约属锁基础设施，本轮只就地确认了 `LockPool._guard`（114）、`_pin`/`_unpin`/`_prune`（151-203）与 `PooledLock.__enter__`/`__exit__`（238-249）对"被持有或被等待的条目不会淘汰"的支撑（observed）。
- 未测量：锁内 SQLite busy 等待、fsync、Trace flush 批次、`Thread.start()` 的时长；**未运行任何测试**（本轮为文档同步）。
- 未发现：本轮核对范围内没有"持 `angelus.exec.attempt` 再取 `angelus.exec.attempt.lifecycle`"的路径，也没有"持 `angelus.exec.manifest` / `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write` / `angelus.exec.sigint` 再取 attempt 两类锁"的路径（observed，范围限本模块）。
- 引用边界：`../console_module/LOCK_RELATION.md`、`../swarm_module/LOCK_RELATION.md` 属其它并行工人的范围，本文件只作相对链接引用。
