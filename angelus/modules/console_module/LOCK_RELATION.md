# console_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/console_module/`，状态 **initial**（本轮按工作树当前内容重新核定了行号、临界区跨度、锁池形态与全部"锁内 I/O"结论）。
- 证据基线：静态阅读源码缩进（本环境 `git` 不可用，未能记录 revision）；**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。等级口径：observed = 源码逐行可见；inferred = 由 observed 结构推论并注明假设；unresolved = 本区范围外或无法静态确认；proposed = 尚未实施的设计建议。
- 本轮最重要的一条结构改动（`console_state.py` / `task_history.py`）：三处"按路径的锁"全部改为池化实现，**不再有无界字典，也不再有模块级建表 guard**（observed）：
  1. `angelus.console.state` → `_CONSOLE_LOCKS = LockPool("console_state.state_locks")`（`console_state.py:40`），`_console_lock`（43-54）返回 `PooledLock` 句柄；旧的 `_CONSOLE_LOCKS_GUARD` 已删除。
  2. `angelus.console.write` → `_CONSOLE_WRITERS = SharedObjectPool[_ConsoleWriter]("console_state.writers")`（91），弱引用共享池，`_console_writer`（94-104）按路径取 writer。
  3. `angelus.console.taskHistory` → `_states = SharedObjectPool[_FileState]("console_module.task_history")`（`task_history.py:31`），`_FileState` 新增 `__weakref__`（20）；旧的 `_guard` 已删除。
  池的实现见 `angelus/lock_pool.py`（`LockPool` 93-203、`PooledLock` 206-367、`SharedObjectPool` 370-429）。**旧文档"池无淘汰 / 进程生命周期"的结论全部作废**：`LockPool` 只回收 pin 计数为 0 的条目（`angelus/lock_pool.py:188-203`），`SharedObjectPool` 的条目随最后一个 owner 被回收而消失（423-429）。
- 既有结论仍然成立：`angelus.console.state` 的临界区内**不再有磁盘 I/O**（`save()` 改为"锁内取快照 + 序号，锁外 fsync"，318-324），fsync 在叶子锁 `angelus.console.write` 上（81-85）；两把锁**从不同时持有**（observed）。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.console.state` | `console_state.py::_console_lock(path)`（43-54）→ `_CONSOLE_LOCKS = LockPool("console_state.state_locks")`（40）；句柄存于 `ConsoleState._lock`（240） | `PooledLock`（`angelus/lock_pool.py:206-367`），代理底层 `threading.RLock`（`angelus/lock_pool.py:89`） | 按 `path.resolve()`（54）归一化路径，进程内共享 | 进程生命周期；池条目按 LRU 回收，只回收未被持有/等待的条目（`angelus/lock_pool.py:188-203`） | observed |
| `angelus.console.write` | `console_state.py::_ConsoleWriter._lock`（70）；writer 由 `_console_writer(path)`（94-104）从 `_CONSOLE_WRITERS`（91）取得（104），实例存于 `ConsoleState._writer`（242） | `Lock`（非重入，70） | 按 `path.resolve()`（104），进程内共享（不同 `ConsoleState` 实例共享同一 writer，242） | 弱共享池：条目存活到最后一个持有该 writer 的 owner 被回收（`angelus/lock_pool.py:394-416,423-429`） | observed |
| `angelus.console.taskHistory` | `task_history.py::_FileState.lock`（23），由 `_states`（31）按 `str(self.path.resolve())`（39）共享（40）；`_FileState` 带 `__weakref__`（20） | RLock | 按 `task-history.json` 归一化路径 | 弱共享池：条目存活到最后一个持有该 `_FileState` 的 store 被回收（`angelus/lock_pool.py:423-429`） | observed |
| `angelus.console.projection.steering` | `projection_service/service.py::_steering_lock`（110） | RLock | 每 projection service（进程单例） | 进程生命周期 | observed |
| `angelus.console.projection.calls` | `projection_service/service.py::_calls_lock`（114） | RLock | 每 projection service | 进程生命周期 | observed |
| `angelus.console.projection.blocks` | `projection_service/service.py::_blocks_lock`（126） | RLock | 每 projection service | 进程生命周期 | observed |

### `angelus.console.state`
- 保护：`ConsoleBlueprint`（`_blueprint`，`console_state.py:240` 由 `_load()`（249-276）建立）与其在内存中的全部结构；`_tx_depth`（245）与 `_pending_write`（247）也只在锁内读写（293、297、301、321-323）。
- 获取点（逐行）：54（`_console_lock` 的 `borrow`，只在 240 构造时调用；`borrow` 只返回句柄，互斥量在 `__enter__` 的 `_pin` 建立，见 `angelus/lock_pool.py:151-163`）、292（`transaction`）、318（`save`）、332（`blueprint`）、343（`replace`）、417（`add_worker`）、431（`remove_worker`）、453（`add_connection`）、477（`remove_connection`）、493（`mapper`）、507（`router`）、520（`plan`）、544（`set_plan`）、562（`update_task_status`）、586（`has_task`）、591（`is_bindable_leaf`）、597（`bind_execution`）、614（`update_assignment_status`）。
- 池与 guard（observed）：模块级 `_CONSOLE_LOCKS_GUARD` 已删除；同步改由池自身的 `LockPool._guard`（`angelus/lock_pool.py:114`）承担，且该 guard 是叶子 —— 它从不包裹互斥量 acquisition（`angelus/lock_pool.py:33-37` 的协议说明；实现见 151-174、238-249）。因此"等待某个 console 状态锁"不会阻塞另一个线程的池查找。池容量默认 `DEFAULT_POOL_LIMIT = 256`（`angelus/lock_pool.py:54`），可由 `ANGELUS_LOCK_POOL_LIMIT`（57）覆盖。
- 锁内 I/O：**无**（observed）。`save()`（306-324）在锁内只做 `next_sequence()`（319，纯计数）与 `to_json()`（320 → 173-179 的 `asdict(self)`，纯内存），真正的 `_write_json_atomically` 在锁外（324 → `_ConsoleWriter.commit` 79-85）。
- 事务语义（observed）：`transaction()`（278-304）在锁内只做 `_tx_depth` 增减与"退出时取走延迟快照"（293、297、298-301）；`_pending_write` 的落盘在 `finally`（302-304）里、锁外执行（304）。
- writer 归属：`self._writer`（242）按路径共享，`_ConsoleWriter._assigned`（71）由 `angelus.console.state` 保护（唯一写入点 `next_sequence` 74-77 在 319 的锁内被调用，文档 62-63 明确该约定），`_written`（72）由 `angelus.console.write` 保护（82-85）。**同一对象上两个字段分属两把不同的锁**（observed）。

### `angelus.console.write`
- 保护：`state.json` 的落盘序列与 `_written` 序号（`console_state.py:72,81-85`）。
- 获取点：81（`commit`），全模块仅此一处（observed）。
- 不变量（文档 57-66，observed）：`commit(sequence, payload)` 只在 `sequence > self._written` 时写盘（82-83），因此"序号更大但更慢"的快照不会被较小序号覆盖 —— 这是 `save()` 把 fsync 移出状态锁之后保证不回退的唯一机制。
- 与 `angelus.console.state` 的关系：**从不同时持有**（observed）。`save()` 在 318-323 持状态锁取快照与序号、324 才调 `commit`；`transaction()` 在 302-304 落盘，此时 292-301 的状态锁已经退出。因此两把锁之间不存在可记录的嵌套边或顺序约束。
- 生命周期边界（observed + inferred）：writer 来自弱共享池（`angelus/lock_pool.py:394-416`），只在"至少还有一个 `ConsoleState` 持有它"期间存在（`console_state.py:242`）；最后一个 owner 被回收后，下一个 owner 会拿到一个 `_written = 0` 的新 writer。序号不回退的保证因此是**针对活着的 owner 集合**，而不是针对进程内历史（inferred：因为没有任何 owner 存在时也就没有并发的 `commit`）。

### `angelus.console.taskHistory`
- 保护：`task-history.json` 的读（`load` 43-50）与写（`capture` 58-65），以及 `_FileState.written`（65 写入、59 读取）。
- 获取点：44（`load`）、58（`capture`）。模块级 `_guard` 已删除（observed）。
- 共享方式（observed）：`_states.shared(key, _FileState)`（40）返回同一路径唯一的 `_FileState`；`self._lock = self._state.lock`（41）缓存其 RLock（同一 `_FileState` 因此同时被 store 的 `_state` 与 `_lock` 引用，弱池条目在 owner 存活期间不会被回收）。`_FileState.__slots__`（20）新增 `__weakref__`，正是为了让池能弱引用它（注释 18-19）。
- 结论仍然成立（observed）：`supplier()` 在锁外（56）、锁内只剩文件写（63-65）；计数令牌 `_tokens`（34）与 `token <= written` 早退（59-62）保证"慢的 capture 不能覆盖新的镜像"。
- 与 `angelus.console.write` 的差异：`capture` 的 fsync 仍在锁内（64），而 writer 的 fsync 已在叶子锁内；两者都是"每路径一把锁"，但前者一个锁同时管读、写与 fsync。

### 投影缓存锁
- `_steering_lock`（`angelus/modules/console_module/projection_service/service.py:110`）保护 `_steering_cache`（108）与 `_steering_state`（109）；获取点 1510、1528。
- `_calls_lock`（114）保护 `_calls_cache`（112）与 `_calls_state`（113）；获取点 1727、1745。
- `_blocks_lock`（126）保护 `_blocks_cache`（123-125）；获取点 2317、2326。
- 两把 journal 缓存锁都已把 durable 读取移到锁外（1527、1744），锁内只做"取游标 / 校验前缀版本 / 合入增量"（observed）。

## 本地边

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.console.state` | reentrant acquire | 自身 | `replace()` 343 → `save()` 345；各变更方法 → `save()`；事务内再调 `blueprint`/`save`/`replace`/变更方法 | `console_state.py:343-345,417-419,431-439,453-465,477-480,493-495,507-509,544-546,562-582,597-609,614-626` | observed |
| `angelus.console.state` | handoff（不嵌套，锁内释锁后才取） | `angelus.console.write` | `save()` 318-323 取快照 + 序号 → 324 `commit`；`transaction()` 302-304 在锁外落盘 | `console_state.py:318-324,292-304` | observed |
| `angelus.console.write` | acquire-while-held | `angelus.console.state` | 未发现：`commit`（79-85）内不取状态锁 | `console_state.py:79-85` | observed（inverse 不存在） |
| `angelus.console.state` | acquire-while-held | `angelus.admission.sessionExecutor` | `transaction()` 跨度内由调用方取准入锁：`idle_edit()` 与 `execution.snapshot()` | `application_module/swarm_graph_service.py:281`（`idle_edit`，真实跨度 283-301）、`application_module/swarm_graph_service.py:235`、`mcp_module/service.py:277`（`idle_edit`，真实跨度 279-293） | observed（跨模块，权威顺序表在父文档） |
| `angelus.console.state` | acquire-while-held | `angelus.console.taskHistory` | 事务跨度内 `persist_task_history` → `capture` 取 taskHistory 锁 | `application_module/swarm_graph_service.py:505-520` → `application_module/task_history_service.py:7` → `console_module/task_history.py:58-65`；同步 hook 路径 `llmfetcher/swarm_module/execution_graph/graph.py:626-630`（逐 hook 直调）→ `application_module/execution_service.py:273-275` | observed |
| `angelus.console.state` | acquire-while-held | `angelus.exec.attempt` | 事务跨度内经 `execution.snapshot()`（准入锁 → attempt 锁）与同步 hook 的 `publish_ephemeral` | `application_module/swarm_graph_service.py:235`；`application_module/execution_service.py:267` | observed（跨模块） |
| `angelus.console.state` | acquire-while-held | `angelus.mcp.service` | `mcp_module/service.py:289` 的 `write_bindings` 在同一 console 事务内 | `mcp_module/service.py:273-293` | observed（跨模块，权威记录在父文档） |
| `angelus.console.taskHistory` | wait-for（无锁回调） | TaskBus 活状态（由 `session.swarm` 自己的锁保护） | `capture` 的 `supplier()` 在锁外执行（56） | `console_module/task_history.py:52-57` | observed |
| `angelus.console.projection.steering` | 无嵌套 | — | 锁内不取任何其它锁，也不做 I/O（1510-1525、1528-1548 全为字典/LRU 操作） | `projection_service/service.py:1509-1548` | observed |
| `angelus.console.projection.calls` | 无嵌套 | — | 同上（1727-1742、1745-1764） | `projection_service/service.py:1726-1764` | observed |
| `angelus.console.projection.blocks` | 无嵌套 | — | 同上（2317-2324、2326-2330） | `projection_service/service.py:2316-2330` | observed |

- 池自身不新增锁序（observed，`angelus/lock_pool.py:33-37` 的协议说明）：`LockPool._guard`（114）与 `SharedObjectPool._guard`（391）都是叶子，从不包裹互斥量 acquisition，也不在持业务锁时被嵌套进来。因此上面这张边表在本轮池化前后**没有变化**。
- 顺序约束（只引用，权威表在父文档 [../LOCK_RELATION.md](../LOCK_RELATION.md)）：`angelus.console.state` → `angelus.admission.sessionExecutor`，载荷证据为 `application_module/swarm_graph_service.py:265-266` 的注释与 266/281 的代码顺序，以及 `mcp_module/service.py:272-273`。

## 非锁互斥标记与握手

| 标记 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_tx_depth` | `console_state.py:245` | `transaction()` 的嵌套深度；> 0 时 `save()` 只记 `_pending_write`（321-323）并在最外层退出时提交（298-301） | 普通 int，只在 `angelus.console.state` 内读写 | observed |
| `_pending_write` | `console_state.py:247` | 延迟落盘的 `(sequence, payload)`；被后续 `save()` 覆盖，取走后清空（301） | 普通字段，只在 `angelus.console.state` 内读写 | observed |
| `_assigned` / `_written` | `console_state.py:71-72` | writer 侧的"已分配序号"与"已落盘序号"；`sequence <= _written` 时丢弃（82-83） | `_assigned` 由 `angelus.console.state` 保护；`_written` 由 `angelus.console.write` 保护 | observed |
| `_pending_write` 的事务失败语义 | `console_state.py:302-304` | 事务体抛错时 `finally` 仍提交最后一次 `save()` 的快照；回滚由调用方 `console.replace(previous)` 完成（它会再 `save()` 一次并覆盖 `_pending_write`） | 无（依赖调用方约定） | observed |
| `_tokens` + `_FileState.written` | `task_history.py:34,24` | capture 令牌：先取号（55）再读活状态（56），落盘前比对 `token <= written`（59-62） | `_tokens` 是 `itertools.count`（进程内单调，无需锁）；`written` 由 `angelus.console.taskHistory` 保护 | observed |
| 弱池条目存活 | `angelus/lock_pool.py:392,423-429`、`task_history.py:20`、`console_state.py:91,242` | `SharedObjectPool` 用弱引用登记池化值，最后一个 owner 消失时由弱引用回调删条目（`angelus/lock_pool.py:423-429`）；`_FileState` 因此必须支持弱引用（`task_history.py:20`） | 由 `SharedObjectPool._guard`（`angelus/lock_pool.py:391`）保护，且该 guard 是叶子（`angelus/lock_pool.py:394-416`） | observed |
| `_steering_state` / `_calls_state` 的"前缀版本" | `projection_service/service.py:109,113` | 锁内抓引用 `version`（1515 / 1732），锁外读取后再取锁比对 `is not version`（1533 / 1750），不等则 `recompute` 重来（1537-1538 / 1754-1755） | 普通字段，只在对应投影锁内读写 | observed |

## 风险

1. **事务内 `save()` 不再立即落盘（observed 语义变化）**：`transaction()` 内的 `save()` 在 321-323 直接返回，落盘发生在最外层退出后的 304。`transaction()` 的 docstring 只写了"reentrant ... mutations and save remain callable inside"（282-284），`save()` 的 docstring 写的是"fsynced before this method returns, or before the enclosing transaction exits"（315-316）。风险：调用方若在事务内依赖"已 fsync"（例如随后向外部发信号），实际拿到的是内存快照；失败退出时 `finally`（302-304）仍会把最后一次快照写盘（见上表），可能与调用方的回滚预期不一致。
2. **落盘序号只在单 writer 池内单调（observed）**：`_written` 是进程内 `_ConsoleWriter` 实例字段（72），不跨进程；且 writer 来自弱共享池，最后一个 owner 消失后序号会从 0 重新开始（见 `angelus.console.write` 的生命周期边界）。若两个进程共享同一 Session 目录，本机制无法阻止后写覆盖（`console_state.py` 内未见文件锁）—— 跨进程语义 unresolved。
3. **序号丢弃会产生"静默不写"（observed 机制 / 影响 inferred）**：`commit` 在 `sequence <= _written` 时直接返回（82-83），调用方拿不到"未写盘"的反馈。当两个 `ConsoleState` 实例（同一路径、各自 `_tx_depth` 与 `_blueprint`，见 240/245）并发 save 时，序号小者会被丢弃，磁盘上是序号大者的快照 —— 与内存状态可能不一致（inferred：取决于两实例的 `_blueprint` 是否已同步）。
4. **`angelus.console.state` 事务跨度仍由调用方决定（observed）**：`transaction()`（292-301）的真实跨度等于调用方 `with` 块。当前六处：`application_module/swarm_graph_service.py:232-239`（topology）、`266-308`（replace_workflow）、`399-428`（add_agent）、`447-476`（remove_agent）、`505-554`（dispatch_agent）、`672-686`（`_mutate`），以及测试 `tests/test_console_state_transaction.py:21`、`tests/test_execution_service.py:162`。这些跨度内仍会出现 projection 重建与 SQLite 读（`swarm_graph_service.py:94-158` → `angelus/modules/run_graph_module/projection.py`，不在本区），即"console 锁内 I/O"依然存在，但来源是调用方而非 `save()`（observed）。
5. **`taskHistory` 的锁内仍有 fsync（observed）**：`capture` 在锁内调 `_write_json_atomically`（`task_history.py:64` → `execution_module/checkpoint_store.py:24-53` 的写 + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44））。锁内已不再跑外部回调。
6. **`load` 仍在锁内整文件读（observed）**：`task_history.py:47`。`_write_json_atomically` 以 `os.replace` 原子替换（`checkpoint_store.py:40`），理论上可无锁读（inferred），当前实现保守。
7. **投影锁的重算抖动（inferred）**：`_cached_steering` / `_cached_calls` 在 `while True`（1509 / 1726）里做"锁内取游标 → 锁外读 → 锁内校验"，并发下会走 `recompute`（1537-1538 / 1754-1755）重读整段 journal。正确性由前缀版本比对保证（observed），但最坏情况是重复 I/O（次数未测量）。
8. **`_journal_signature` 在锁外读 `journal.cursor`（observed）**：`projection_service/service.py:1501` / `1718` → `execution_module/journal.py:29-31` → `trace_store.py:191`（SQLite 读）。它是每次 `steering()`/`calls()` 调用的固定开销，不在任何投影锁内。
9. **两把投影锁保持独立（observed）**：`_steering_lock` 与 `_calls_lock` 互不嵌套，也都不取 `_blocks_lock`；本轮未发现三者之间的任何嵌套或顺序关系。**不建议合并**（会扩大争用面）。
10. **`angelus.console.write` 是普通 `Lock`（非重入，observed）**：`commit`（79-85）内不再调 `commit`，当前无自锁路径；若将来在 commit 内做重试写盘，需要改为 RLock 或拆出内部函数。
11. **池淘汰与"同一文件两把锁"（observed 机制 / 边界 inferred）**：`LockPool._prune`（`angelus/lock_pool.py:188-203`）只淘汰 `pins == 0` 的条目，而 `PooledLock.__enter__`/`acquire` 先 pin 再 acquire（238-246、251-271），`release`/`__exit__` 释放后才 unpin（248-249、273-275 → 345-355）；因此被持有或被等待的条目不会被淘汰，同一路径不会同时出现两把互斥量。**但** pin 是每线程栈式的（`_held`/`_saved`，357-367），绕过句柄直接使用 `current_lock()`（277-290，文档明说仅供审计）会破坏该不变量 —— 本模块内没有这种用法（observed）。
12. **`_FileState` 弱引用的前提（observed）**：`_FileState` 必须能被弱引用（`task_history.py:20` 的 `__weakref__`）；`self._lock = self._state.lock`（41）同时保证在 store 存活期间条目不会被回收。若将来有人把 `_state.lock` 单独传出去而让 `TaskHistoryStore` 被回收，锁对象仍被引用但池条目已被删除，下一次 `shared()` 会创建新的 `_FileState`（可能造成两把锁并存）—— 当前代码没有这种路径（observed，属潜在契约风险）。

## 临界区与锁粒度

- 审计范围：`angelus/modules/console_module/` 的 `console_state.py`、`task_history.py`、`projection_service/service.py`，并只读引用 `angelus/lock_pool.py`、`angelus/modules/application_module/swarm_graph_service.py`、`angelus/modules/application_module/execution_service.py`、`angelus/modules/application_module/session_service.py`、`angelus/modules/application_module/task_history_service.py`、`angelus/modules/mcp_module/service.py`、`llmfetcher/swarm_module/execution_graph/graph.py` 作为锁池、事务与回调的落地点（未修改任何源码）。
- 方法：按源码缩进核定每个 `with` 块起止行。**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。行号取自工作树当前内容。
- 本轮已从文档中移除/改写的旧结论（均与当前源码不符，observed）：①"`_CONSOLE_LOCKS` + `_CONSOLE_LOCKS_GUARD`（37、43、84）是共享建表 guard"——模块级 guard 已删除，改为 `LockPool` 内部 `_guard`（`angelus/lock_pool.py:114`）；②"`_CONSOLE_WRITERS`（78）与 `_states`（24）是只增不减的字典"——现在是 `SharedObjectPool` 弱共享池（`console_state.py:91`、`task_history.py:31`），"池无淘汰"结论作废；③"`task_history._guard`（25）建表"——已删除，`_FileState` 不再需要 guard；④"`save()` 调 `_write_json_atomically`（232，写 + fsync）→ 阻塞 I/O 在临界区"——现在 `save()` 锁内无 I/O（318-324）；⑤"`taskHistory` 锁内调用外部 `supplier()`（27）"——现在 `supplier()` 在 56（锁外）；⑥"`_steering_lock`/`_calls_lock` 锁内读 journal（1519 / 1715）"——现在读取在 1527 / 1744（锁外）；⑦旧 `_locks` 字典已被 `_states` + `_FileState` 取代（`task_history.py:10-41`）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.console.state` | `_blueprint`（240）整体、`_tx_depth`（245）、`_pending_write`（247）；`transaction()` 期间额外覆盖调用方的整段读-改-写 | 54（`borrow`，仅构造期）, 292, 318, 332, 343, 417, 431, 453, 477, 493, 507, 520, 544, 562, 586, 591, 597, 614 | 292-301（`transaction`，含 `yield` 295，真实跨度延伸到调用方 `with` 块）；318-323；332；343-345；417-419；431-439；453-465；477-480；493-495；507-509；520-522；544-546；562-582；586-587；591-592；597-609；614-626 | **本锁自身无 I/O**（observed）：`save()` 内的写盘已移到锁外（324）。但 `transaction()` 的真实跨度 = 调用方块，其内含 projection 重建 + SQLite 读、swarm 重建、`persist_task_history`（fsync）、`write_bindings`（fsync）、准入锁与 attempt 锁（见要点块） | 锁本身紧凑；**偏大的是 `transaction()` 覆盖的调用方代码**；池化不改变临界区，只改变内存占用与建表同步 | observed |
| `angelus.console.write` | `state.json` 落盘序列与 `_written`（72） | 81 | 81-85 | 有：`_write_json_atomically`（84 → `execution_module/checkpoint_store.py:24-53` 写 + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44）） | 紧凑（叶子锁，从不与状态锁同时持有） | observed |
| `angelus.console.taskHistory` | `task-history.json` 与 `_FileState.written`（24） | 44（`load`）, 58（`capture`） | 44-50；58-65 | 有：整文件读（47）、fsync 原子写（64）；**已无**外部回调（`supplier()` 在 56 锁外） | 放弃 lock 内的外部调用后已明显收窄，仍有 fsync | observed |
| `angelus.console.projection.steering` | `_steering_cache`（108）、`_steering_state`（109） | 1510, 1528 | 1510-1525；1528-1548 | **无**：journal 读取在 1527（锁外）；锁内只有字典/LRU 与版本比较 | 紧凑 | observed |
| `angelus.console.projection.calls` | `_calls_cache`（112）、`_calls_state`（113） | 1727, 1745 | 1727-1742；1745-1764 | **无**：journal 读取在 1744（锁外） | 紧凑 | observed |
| `angelus.console.projection.blocks` | `_blocks_cache`（123-125，上限 16、TTL 15 s，127-128） | 2317, 2326 | 2317-2324；2326-2330 | 无：重活 `_compose_preview`（2325）与 `_run_active`（2313）都在锁外；锁内仅字典操作与 `_copy_block_payload`（2323） | 紧凑 | observed |

### `angelus.console.state`

- 受保护状态与不变量：`_blueprint`（`angelus/modules/console_module/console_state.py:240`）整体；不变量是"任何修改 `_blueprint` 的路径都持同一把按路径池化的 RLock"，以及"变更后都会 `save()`"（419、439、465、480、495、509、546、581、609、626）。另一条不变量（observed）："`save()` 的落盘序号与内存快照一一对应，且序号在状态锁内分配"（319，文档 62-63）。
- 获取点（逐行）：54（`_console_lock` 的 `borrow`，只在 240 调用一次）、292（`transaction`）、318（`save`）、332（`blueprint`）、343（`replace`）、417（`add_worker`）、431（`remove_worker`）、453（`add_connection`）、477（`remove_connection`）、493（`mapper`）、507（`router`）、520（`plan`）、544（`set_plan`）、562（`update_task_status`）、586（`has_task`）、591（`is_bindable_leaf`）、597（`bind_execution`）、614（`update_assignment_status`）。
- 跨模块事务调用点（列全本工作树，observed）：`angelus/modules/application_module/swarm_graph_service.py:232,266,399,447,505,672`、`angelus/modules/mcp_module/service.py:273`、`tests/test_console_state_transaction.py:21`、`tests/test_execution_service.py:162`。
- 临界区真实跨度（缩进 observed）：292-301、318-323、332、343-345、417-419、431-439、453-465、477-480、493-495、507-509、520-522、544-546、562-582、586-587、591-592、597-609、614-626。`transaction()`（292-301）自身只有"取锁 + `_tx_depth` 计数 + `yield` + 退出时取走 `_pending_write`"，**真实跨度等于调用方 `with` 块**。
- 事务跨度的当前取值（调用方侧，observed）：`swarm_graph_service.py:232-239`（`topology`：`blueprint` + `_workflow_document` + `execution.snapshot()`）、`266-308`（`replace_workflow`：只读准备 → `idle_edit` 283-301 → 释放准入锁后 308 仍算 projection）、`399-428`（`add_agent`）、`447-476`（`remove_agent`）、`505-554`（`dispatch_agent`）、`672-686`（`_mutate`）。注意 `replace_workflow` 的 `topology()`（308）在 `idle_edit` 之外，但仍在 console 事务之内（observed）。
- **锁内是否吞进 SQLite / projection 重建**：状态锁自身**不**吞；但事务跨度内、由调用方吞（observed）：`snapshot()`（`application_module/swarm_graph_service.py:94-158`）→ `RunGraphProjector.project(...)`（`angelus/modules/run_graph_module/projection.py`，读 attempt manifest、回放 journal、按页读 Trace v2）；`materialize`（`swarm_graph_service.py:310`）→ `session_service.py:397-439` 的 `rebuild_swarm`（逐 worker 构造 Agent，437 行 `restore_task_history` 读 task-history 文件）。投影缓存的 journal 读取则不发生在 console 锁内（各自的投影锁在 1527/1744 锁外读）。
- 锁内阻塞清单（本锁自身）：**无**。事务跨度内的阻塞（逐项，均为调用方代码，observed）：`persist_task_history`（`swarm_graph_service.py:520,536` → `task_history.py:58-65` fsync）、`write_bindings`（`mcp_module/service.py:289` → `mcp_module/store.py` 的 JSON 写，C 区）、同步 hook（`console_module/console_tools.py:504` → `swarm_graph_service.py:505` → `swarm_graph_service.py:515` 的 `dispatch(worker)`（定义见 `console_module/console_tools.py:493-502`）→ `llmfetcher/swarm_module/swarm.py:205` → `llmfetcher/swarm_module/execution_graph/graph.py:1028` 的 `dispatch_task` → `graph.py:1098-1111` 的 `_emit` → `graph.py:626-630` 逐个直调）→ `application_module/execution_service.py:245-296`：`publish_ephemeral`（267）、`persist_task_history`（274-275）、`flush_trace`（277）、`journal.append`（278-282，SQLite 写）、`update_assignment_status`（295，本锁重入）。
- 异常与取消路径：全部用 `with self._lock`，异常保证释放（observed）。`transaction()` 是 `@contextmanager`（278），调用方异常时由 292 的 `with` 释放，`_tx_depth` 在 297 回退；**并且** `finally`（302-304）仍会提交最后一次 `_pending_write`（见风险 1）。回滚由调用方完成：`swarm_graph_service.py:296` 的 `_rollback_failures(console, previous)`（定义在 `swarm_graph_service.py:34-50`），内部 `console.replace(previous)` 会再 `save()` 一次，从而覆盖 `_pending_write`。`update_assignment_status`（614-626）在无匹配 assignment 时不调 `save()` 直接落到方法末尾，锁由 `with` 释放（observed）。
- 嵌套获取（方向均为"持 console 锁后再取"）：同锁重入 —— `replace` 343 → `save` 318、各变更方法 → `save`、事务内再调 `blueprint`/`save`/`replace`/变更方法（observed）；跨锁 —— `→ angelus.admission.sessionExecutor`（`swarm_graph_service.py:281`、`mcp_module/service.py:277`、`swarm_graph_service.py:235`）、`→ angelus.exec.attempt`（同上经准入锁转发，以及 `application_module/execution_service.py:267` 的 `publish_ephemeral`）、`→ angelus.console.taskHistory`（`swarm_graph_service.py:520`、`execution_service.py:274-275`、`swarm_graph_service.py:536`）、`→ angelus.mcp.service`（`mcp_module/service.py:289`，其中 292-293 取 `angelus.mcp.service` 的 `self._lock`）。`angelus.console.taskHistory` 侧不存在反向嵌套（`task_history.py` 内不取任何其它锁，observed）。**`angelus.console.write` 不被任何路径在持锁时获取，也不在任何锁内取别的锁**（observed）：它是纯叶子。池 guard（`angelus/lock_pool.py:114`）会在本锁的 `__enter__`/`__exit__` 内被短暂获取，但它是叶子（`angelus/lock_pool.py:33-37`）。
- 粒度评估：**锁本身现在很紧凑**（锁内只有内存操作），偏大的是 `transaction()` 覆盖的调用方代码（见上）。把 fsync 从状态锁挪到按路径共享的叶子锁，并用序号保证不回退，是本模块的主要收窄。
- 建议（proposed，本轮不改码）：
  1. 把"事务内 `save()` 不落盘"写成 `ConsoleState` 的公开契约并检查调用方（风险 1）；若调用方需要即时落盘，可新增 `flush()` 显式提交 `_pending_write`。
  2. `transaction()` 的调用方继续缩短只读尾部：`swarm_graph_service.py:428,476,554,686` 的 `self.snapshot(session_id)` 都在事务内做投影重建，可"锁内先取 `blueprint()`、锁外投影"。风险：返回值不再包含同一时刻的其它并发修改。
  3. `angelus.console.taskHistory` 的 `capture` 仍持锁 fsync（64）；若要把 fsync 移出，需要与 `angelus.console.write` 同构的"序号 + 叶子写锁"，注意 `_FileState.written` 已经具备序号语义，只差一把叶子锁。
  4. 不建议缩小 417-626 的单点方法临界区：它们是"内存修改 + 一次 `save()`"，已是该锁的最小一致单元。
  5. 池容量可观测化：`LockPool.size()` / `pinned()` / `evicted`（`angelus/lock_pool.py:118-136`）已在基础设施里，建议在诊断接口暴露这两个池的计数，以便确认"淘汰确实只发生在空闲条目上"（当前只有静态论证，**未做运行时测量**）。

### `angelus.console.write`

- 受保护状态与不变量：`_written`（`angelus/modules/console_module/console_state.py:72`）；不变量是"磁盘上的 `state.json` 只会被序号更大的快照覆盖"（82-83）。`_assigned`（71）不属于本锁（见 `angelus.console.state`）。
- 获取点：`console_state.py:81`（`commit`），全模块仅此一处（observed）。
- 临界区真实跨度：81-85（判序号 82-83 → 原子写 84 → 记 `_written` 85）。
- 锁内 I/O：有 —— `_write_json_atomically`（84 → `execution_module/checkpoint_store.py:24-53`：`mkdir`（32）+ `mkstemp`（34）+ 写（37）+ `fsync`（39）+ `os.replace`（40）+ POSIX 目录 `fsync`（44））。
- 异常与取消路径：`with self._lock` 保证释放；`_write_json_atomically` 失败时 `_written` 不前进（85 未执行），下次更大的序号仍会重试（observed）。异常向上抛给 `save()` 的调用方（`save` 的 315-316 声明"fsynced before this method returns"），但因 `save()` 在 `transaction()` 内会提前返回（323），这条声明在事务路径上不成立（见风险 1）。
- 嵌套获取：无（`commit` 内不取任何其它锁，observed）。
- 粒度评估：**紧凑且必要**——它是同一路径上唯一的写串行点，且从不与状态锁同时持有，因此不参与任何潜在的锁循环。
- 建议（proposed）：保持；若要降低持锁时长，需要两个进程/线程共享同一路径时的"写合并"，当前没有（`_written` 只是进程内字段，见风险 2）。

### `angelus.console.taskHistory`

- 受保护状态与不变量：`_FileState`（`angelus/modules/console_module/task_history.py:10-24`）按 `str(self.path.resolve())`（39）在 `_states`（31）里共享；`_FileState.written`（24）保护"只前进"落盘序号。不变量：同一路径的读（44-50）与写（58-65）互斥，且"晚到的旧快照不会覆盖新快照"（59-62）。
- 获取点（逐行）：44（`load`）、58（`capture`）。`_states.shared(key, _FileState)` 在 40（构造期），不获取互斥量。
- 临界区真实跨度（缩进 observed）：44-50、58-65。
- 锁内阻塞：`load` 的 `read_text` + `json.loads`（47）；`capture` 的 `mkdir`（63）+ `_write_json_atomically`（64 → `execution_module/checkpoint_store.py:24-53` fsync）。**`supplier()`（56）与令牌分配（55）都在锁外**（observed）。
- 异常与取消路径：`with` 保障释放；schema 不符时抛 `ValueError` 并保留源文件（48-49）。`supplier()` 抛错时锁从未被获取（55-56 在 58 之前），`written` 不变（observed）；`_write_json_atomically` 抛错时 `written` 不前进（65 未执行），同一 token 的重试仍可写入（observed）。
- 嵌套获取：`angelus.console.state → angelus.console.taskHistory` 成立（见本地边表：`swarm_graph_service.py:505-520`、`execution_service.py:274-275`、`swarm_graph_service.py:536`，全部经 `application_module/task_history_service.py:7` → `task_history.py:58`）。反向不成立（本锁内不取其它锁，observed）。`supplier()`（56）是**无锁**的外部回调，它读的是 TaskBus 活状态（由 swarm 自己的锁保护，不在本区，unresolved）。
- 池化后的共享语义（observed）：两个活着的 store 对同一文件共享一个 `_FileState`，因此共享一把锁**和同一个发布序号**（`task_history.py:27-31` 的注释）；store 全部消失后条目被回收（`angelus/lock_pool.py:423-429`），下一个 store 会拿到 `written = 0` 的新状态。
- 粒度评估：**已收窄**（锁内不再跑外部回调），剩余为一次整文件读与一次 fsync 写。
- 建议（proposed）：①把 `load`（47）的读取移出锁：`_write_json_atomically` 以 `os.replace` 原子替换（`execution_module/checkpoint_store.py:40`），可读到完整旧版或新版；风险是"读到的不是最新"（inferred，未测量）。②`capture` 的 fsync 若要出锁，采用与 `angelus.console.write` 同构的叶子写锁（见 `angelus.console.state` 建议 3）。③把"console 事务内不写 task-history"写成显式顺序约束，避免 console 临界区被二次延长 —— 当前既有代码与此矛盾（`swarm_graph_service.py:520`），故只能作为目标而非现状描述。

### `angelus.console.projection.steering`

- 受保护状态与不变量：`_steering_cache`（LRU，上限 8，`angelus/modules/console_module/projection_service/service.py:108,111`）与 `_steering_state`（前缀状态 `(path, execution, {"records","cursor"})`，109）；不变量是缓存键为 `(journal 路径, 已提交字节数, execution_id)`（`_journal_signature`，1481-1485），据此对追加写日志做增量重放（文档 1488-1495）；路径或 execution 变化、或文件变短时整体重读（1516-1525）。
- 结构（observed）：`while True`（1509）里"锁内取游标 / 判命中 → 锁外读增量 → 锁内校验前缀版本后合入"，前缀被他人推进时 `recompute = True` 重来（1533-1538）。
- 获取点：1510（第一段）、1528（第二段）；全文件仅此两处（observed）。
- 临界区真实跨度：1510-1525（命中即返回 1511-1514；否则算 `reuse` 与游标 1515-1525）、1528-1548（再判命中、校验版本、合入事件、置 `state["cursor"] = size`、写缓存与 LRU 淘汰）。签名计算（1501 → `_journal_signature` 读 `journal.cursor`）与增量读取（1527）都在锁外（observed）。
- 锁内阻塞：**无**（observed）。锁内只有字典 / OrderedDict 操作与 `self._steering_state is version` 比较。
- 异常与取消路径：`with` 保障；重放抛错时缓存条目不会写入，`_steering_state` 也只在成功后更新（1543），故失败不留半成品（observed）。`signature is None` 分支（1502-1506）完全无锁、无缓存。
- 嵌套获取：无（锁内不取 console / admission / attempt 锁，observed）。
- 粒度评估：**紧凑**。
- 建议（proposed）：保留 `recompute` 重试；若将来发现抖动，可把"锁外读取"改为"按 `(path, cursor)` 单飞"，避免重复读同一段（当前未观察到问题，未测量）。

### `angelus.console.projection.calls`

- 受保护状态与不变量：`_calls_cache`（LRU，上限 8，`projection_service/service.py:112,115`）与 `_calls_state`（113）；同样的"路径 + 已提交字节数 + execution"缓存键（1718-1724）与前缀游标（1732-1742）。
- 获取点：1727、1745（各一处，observed）。
- 临界区真实跨度：1727-1742、1745-1764。签名计算（1718）与增量读取（1744）都在锁外。
- 锁内阻塞：**无**（observed）。
- 异常与取消路径：`with` 保障；失败时不写缓存与 `_calls_state`（1758-1760 才写）。`signature is None` 分支（1719-1723）无锁。
- 嵌套获取：无（同上，observed）。
- 粒度评估：**紧凑**。与 `angelus.console.projection.steering` 结构同构，但两把锁**保持独立**。

### `angelus.console.projection.blocks`

- 受保护状态与不变量：`_blocks_cache`（LRU，上限 16，TTL 15 s，`projection_service/service.py:123-128`），键含 session / agent / handler / plugin revision（`_blocks_cache_key`，2339）；不变量是"运行中不缓存"（2313-2314）。
- 获取点：2317（读缓存）、2326（写缓存）。
- 临界区真实跨度：2317-2324（查缓存 → 命中且未过期则 `move_to_end` 返回 2321-2323 → 过期则删除条目 2324）、2326-2330（写缓存 + LRU 淘汰）。`fresh` 为真时跳过整段读（2316）。
- 锁内阻塞：无 —— 重活 `_compose_preview`（2325，定义 2368）与 `_run_active`（2313，内部取 `angelus.admission.sessionExecutor` 与 `angelus.exec.attempt`）都在锁外；锁内只有字典操作与一次块行深拷贝（2323 的 `_copy_block_payload`，定义 76）。
- 异常与取消路径：`with` 保障；`_compose_preview`（2325）在两次取锁之间执行，抛错时缓存不会被写入（2326 未到达），也不会留下半成品（observed）。
- 嵌套获取：无（锁内不取其它锁，observed）。本模块"锁内不做事"的正面范例。
- 粒度评估：**紧凑**，无需缩小。
- 建议（proposed）：保持；若将来把 `_compose_preview` 纳入锁内会立刻引入"持投影锁做磁盘/插件读取"的阻塞风险，建议在文档层把它写成禁令。

### 覆盖与未决

- 未核对：`_compose_preview`（`console_module/projection_service/service.py:2368-2511`）与 `_terminated_round_cards`（1092）内部的磁盘/插件读取是否另有锁（本轮范围外）→ unresolved。
- 未核对：`supplier()`（`console_module/task_history.py:56`）在生产路径上是 `session.swarm.task_history_snapshot`（`application_module/task_history_service.py:5`），其内部锁属 llmfetcher → unresolved（见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md) 与 `llmfetcher` 侧文档）。
- 未核对：跨进程并发共享同一 Session 目录时的 `state.json` 顺序（`console_state.py` 内未见文件/进程锁）→ unresolved。
- 未核对：`_console_lock`（54）用 `path.resolve()` 归一化键，与 `checkpoint_store` 的 `os.path.normcase(str(Path(path).resolve()))`（`execution_module/checkpoint_store.py:79`）写法不同；Windows 上 `resolve()` 会规范化真实大小写，故推断两者等价（inferred）；本区只保证"同一 `ConsoleState` 路径字符串解析结果一致"。
- 未测量：fsync、projection 重建、SQLite 分页读与 journal 重放的时长、`recompute` 抖动次数、两个池的实际条目数与淘汰次数；**未运行任何测试**（本轮为文档同步）。
- 引用边界：`angelus/modules/mcp_module/service.py`、`angelus/modules/mcp_module/store.py` 由其它并行工人维护，本文件只作行号引用；[../swarm_module/LOCK_RELATION.md](../swarm_module/LOCK_RELATION.md) 由本文件作者同步更新。
