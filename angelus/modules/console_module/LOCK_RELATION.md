# console_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/console_module/`，状态 **updated**（本轮按工作树 HEAD `608688c` 重新核定了行号、临界区跨度与全部"锁内 I/O"结论，并新增锁家族 `angelus.console.taskHistoryGate`）。
- 证据基线：工作树 HEAD `608688c`（本轮相关提交：`8c7c890` console 延迟提交、`9128d5b` task-history capture 定序、`72a2bdc` 锁池哨兵）；**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。等级口径：observed = 源码逐行可见；inferred = 由 observed 结构推论并注明假设；unresolved = 本区范围外或无法静态确认；proposed = 尚未实施的设计建议。
- 本轮三处结构改动（均 observed）：
  1. **新增 `angelus.console.taskHistoryGate`**（`task_history.py:25`）：`_FileState` 现在有 `gate`（25）+ `lock`（26）两把 RLock，`__slots__` 含 `gate`（22）。`capture` 在闸门内完成"取号 + 读活状态"（69-71），写盘仍在 `self._lock` 内（73-80）。源码注释 39-41 明确闸门**只在单个进程内**给 capture 定序。
  2. **新增 `ConsoleState.commit()`**（`console_state.py:312-333`）：把事务内的延迟落盘移进调用方的错误处理范围；`transaction()` 的 `finally`（308-310）降级为"调用方从未显式 commit"时的兜底。
  3. 因此出现一条**新的条件嵌套边** `angelus.console.state → angelus.console.write`：调用方在 `transaction()` 跨度内显式调 `commit()` 时，`_ConsoleWriter.commit`（117-123）的 fsync 落在状态锁跨度内（见「本地边」与风险 1）。
- 上一版仍然成立的结构事实（observed）：三处"按路径的锁"仍是池化实现，无模块级建表 guard：
  1. `angelus.console.state` → `_CONSOLE_LOCKS = LockPool("console_state.state_locks")`（`console_state.py:78`），`_console_lock`（81-92）返回 `PooledLock` 句柄。
  2. `angelus.console.write` → `_CONSOLE_WRITERS = SharedObjectPool[_ConsoleWriter]("console_state.writers")`（129），`_console_writer`（132-142）按路径取 writer。
  3. `angelus.console.taskHistory` / `.taskHistoryGate` → `_states = SharedObjectPool[_FileState]("console_module.task_history")`（`task_history.py:34`），`_FileState` 带 `__weakref__`（22）。
  池实现见 `angelus/lock_pool.py`（`LockPool` 99-209、`PooledLock` 212-373、`SharedObjectPool` 376-435）。本轮 `72a2bdc` 把"没有空闲条目可淘汰"的哨兵由 `None` 换成模块级 `_MISSING`（`angelus/lock_pool.py:86`，用在 201-209），语义不变：`_prune` 仍只回收 pin 计数为 0 的条目（194-209）。**池自身不引入锁序**（`angelus/lock_pool.py:33-37` 的协议说明）。
- 本轮**改正的上一版错误**（observed）：① 上一版把"事务内 `save()` 的落盘位置"写成只有 `finally` 兜底一条路径、并把 `replace()` 说成"覆盖 `_pending_write` 即落盘"——现在落盘有两条路径：显式 `commit()`（330-333）与 `transaction()` 的 `finally`（308-310），而 `replace`（364-375）只做 `deepcopy` + `save()`（374-375）；② 上一版在「事务跨度」处引用的 `console_state.py:672-686`（`_mutate`）不存在：`_mutate` 在 `application_module/swarm_graph_service.py:658-697`，`console_state.py:748-753` 才是 `_PLAN_FIELDS` / `_ITEM_FIELDS` / `_LEGACY_ITEM_FIELDS` 字段集合，`_decode_workers` 在 769；③ 上一版说"`supplier()` 在锁外"——现在 `supplier()` 在 `gate` 内（71），只是仍不在文件锁内。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.console.state` | `console_state.py::_console_lock(path)`（81-92）→ `_CONSOLE_LOCKS = LockPool("console_state.state_locks")`（78）；句柄存于 `ConsoleState._lock`（278） | `PooledLock`（`angelus/lock_pool.py:212-373`），代理底层 `threading.RLock`（`angelus/lock_pool.py:95`） | 按 `path.resolve()`（92）归一化路径，进程内共享 | 进程生命周期；池条目按 LRU 回收，只回收未被持有/等待的条目（`angelus/lock_pool.py:194-209`） | observed |
| `angelus.console.write` | `console_state.py::_ConsoleWriter._lock`（108）；writer 由 `_console_writer(path)`（132-142）从 `_CONSOLE_WRITERS`（129）取得（142），实例存于 `ConsoleState._writer`（280） | `Lock`（非重入，108） | 按 `path.resolve()`（142），进程内共享（不同 `ConsoleState` 实例共享同一 writer，280） | 弱共享池：条目存活到最后一个持有该 writer 的 owner 被回收（`angelus/lock_pool.py:400-422,429-435`） | observed |
| `angelus.console.taskHistory` | `task_history.py::_FileState.lock`（26），由 `_states`（34）按 `str(self.path.resolve())`（47）共享（48）；`_FileState` 带 `__weakref__`（22） | RLock | 按 `task-history.json` 归一化路径 | 弱共享池：条目存活到最后一个持有该 `_FileState` 的 store 被回收（`angelus/lock_pool.py:429-435`） | observed |
| `angelus.console.taskHistoryGate` | `task_history.py::_FileState.gate`（25），与 `lock` 同一个 `_FileState`（48）、同一把 key（47）；`__slots__` 含 `gate`（22） | RLock（重入，25） | 按 `task-history.json` 归一化路径，**仅进程内**（注释 39-41） | 与 `_FileState` 同生命周期（弱共享池，`angelus/lock_pool.py:429-435`） | observed |
| `angelus.console.projection.steering` | `projection_service/service.py::_steering_lock`（110） | RLock | 每 projection service（进程单例） | 进程生命周期 | observed |
| `angelus.console.projection.calls` | `projection_service/service.py::_calls_lock`（114） | RLock | 每 projection service | 进程生命周期 | observed |
| `angelus.console.projection.blocks` | `projection_service/service.py::_blocks_lock`（126） | RLock | 每 projection service | 进程生命周期 | observed |

### `angelus.console.state`
- 保护：`ConsoleBlueprint`（`_blueprint`，`console_state.py:278` 由 `_load()`（287-315）建立）与其在内存中的全部结构；`_tx_depth`（283）与 `_pending_write`（285）也只在锁内读写（337、341、345、369、389-390）。
- 获取点（逐行）：92（`_console_lock` 的 `borrow`，只在 278 构造时调用；`borrow` 只返回句柄，互斥量在 `__enter__` 的 `_pin` 建立，见 `angelus/lock_pool.py:157-169`）、336（`transaction`）、368（`commit`）、386（`save`）、400（`blueprint`）、411（`replace`）、483（`add_worker`）、497（`remove_worker`）、546（`add_connection`）、573（`remove_connection`）、590（`mapper`）、612（`router`）、626（`plan`）、650（`set_plan`）、668（`update_task_status`）、692（`has_task`）、697（`is_bindable_leaf`）、703（`bind_execution`）、720（`update_assignment_status`）。
- 池与 guard（observed）：模块级 `_CONSOLE_LOCKS_GUARD` 已删除；同步改由池自身的 `LockPool._guard`（`angelus/lock_pool.py:120`）承担，且该 guard 是叶子 —— 它从不包裹互斥量 acquisition（`angelus/lock_pool.py:33-37` 的协议说明；实现见 157-169、244-252）。因此"等待某个 console 状态锁"不会阻塞另一个线程的池查找。池容量默认 `DEFAULT_POOL_LIMIT = 256`（`angelus/lock_pool.py:54`），可由 `ANGELUS_LOCK_POOL_LIMIT`（57，解析在 62-80）覆盖。
- 锁内 I/O（**本轮改写**）：分三种调用形态（observed）：
  1. 非事务 `save()`：锁内只做 `next_sequence()`（387，纯计数）与 `to_json()`（388 → 205-219 的 `asdict(self)`，纯内存），fsync 在锁外 392 → `_ConsoleWriter.commit`（117-123）。**无 I/O**。
  2. 事务外显式 `commit()`：`with self._lock`（368-369）只取走 `_pending_write`，写盘在 371（此时不持状态锁）。**无 I/O**。
  3. **事务体内显式 `commit()`**（`swarm_graph_service.py:45,300,422,476,530,693`）：368 的 `with self._lock` 是同线程重入（事务在 336 仍持有该锁），因此 371 的 `_writer.commit` → `_write_json_atomically`（`execution_module/checkpoint_store.py:24-53`：`mkdir` 32、`mkstemp` 34、写 37、`fsync` 39、`os.replace` 40、POSIX 目录 `fsync` 44）**落在 `angelus.console.state` 跨度内**。这是 `8c7c890` 的显式取舍：写失败必须能在调用方回滚范围内被捕获（`commit` docstring 353-357、`transaction` docstring 325-329、回归测试 `tests/test_swarm_graph_write_failure_rollback.py:44-137`），代价是把 fsync 重新放回状态锁跨度（与池化前基线一致）。
- 事务语义（observed）：`transaction()`（317-348）在锁内只做 `_tx_depth` 增减（337、341）与"最外层退出时取走延迟快照"（342-345）；兜底落盘在锁外的 `finally`（346-348）。
- 新增不变量（observed，`8c7c890`）：**"事务内的 `save()` 只是内存快照；落盘由 `commit()` 或事务 `finally` 完成，二者都从 `_pending_write` 取走后再写"**。推论：调用方若自带回滚状态，必须显式 `commit()`，否则写失败会逃出 `with` 块、此时 `_pending_write` 已被 345 取走并丢弃（`commit` docstring 364-366）。
- writer 归属：`self._writer`（280）按路径共享，`_ConsoleWriter._assigned`（109）由 `angelus.console.state` 保护（唯一写入点 `next_sequence` 112-115 在 387 的锁内被调用，文档 100-103 明确该约定），`_written`（110）由 `angelus.console.write` 保护（119-123）。**同一对象上两个字段分属两把不同的锁**（observed）。
- 校验真源（observed，CR4-P1-05）：`_validate_mapper`（41-54）与 `_validate_router_targets`（56-74）是本文件**唯一**的 mapper / router 校验实现，全量候选路径（`workflow_candidate` 的 461、463）与增量 setter（`mapper` 591、`router` 614）共用同一对函数，因此两条路径不再各自判不变量（`_prune_router_targets`（522）只在删除节点/边时收尾，不做校验）。

### `angelus.console.write`
- 保护：`state.json` 的落盘序列与 `_written` 序号（`console_state.py:110,119-123`）。
- 获取点：119（`commit`），全模块仅此一处（observed）。
- 不变量（文档 96-104，observed）：`commit(sequence, payload)` 只在 `sequence > self._written` 时写盘（120-121），因此"序号更大但更慢"的快照不会被较小序号覆盖 —— 这是把 fsync 移出状态锁之后保证不回退的唯一机制。回滚路径同样依赖它：`replace` 再 `save()` 得到更大的序号（`swarm_graph_service.py:42` → `console_state.py:413` → `commit` 120），因此恢复快照能覆盖候选快照（回归测试 `tests/test_swarm_graph_write_failure_rollback.py:70-98` 断言恰好两次尝试）。
- 与 `angelus.console.state` 的关系（**本轮改写**）：不再是"从不同时持有"。`save()` 路径（386-392）与事务外 `commit()`（368-371）都在释放状态锁后写盘；但**事务体内显式 `commit()`**（368-371 在 336 的跨度内）会让本锁被持状态锁的同一线程取得（observed，`swarm_graph_service.py:45,300,422,476,530,693`）。本锁内部不取任何其它锁，仍是叶子。
- 生命周期边界（observed + inferred）：writer 来自弱共享池（`angelus/lock_pool.py:400-422`），只在"至少还有一个 `ConsoleState` 持有它"期间存在（`console_state.py:280`）；最后一个 owner 被回收后，下一个 owner 会拿到一个 `_written = 0` 的新 writer。序号不回退的保证因此是**针对活着的 owner 集合**，而不是针对进程内历史（inferred：因为没有任何 owner 存在时也就没有并发的 `commit`）。

### `angelus.console.taskHistory`
- 保护：`task-history.json` 的读（`load` 51-58）与写（`capture` 60-80），以及 `_FileState.written`（27；80 写入、74 读取）。
- 获取点：52（`load`）、73（`capture`）。模块级 `_guard` 已删除（observed）。
- 共享方式（observed）：`_states.shared(key, _FileState)`（48）返回同一路径唯一的 `_FileState`；`self._lock = self._state.lock`（49）缓存其 RLock（同一 `_FileState` 因此同时被 store 的 `_state` 与 `_lock` 引用，弱池条目在 owner 存活期间不会被回收）。`_FileState.__slots__`（22）含 `__weakref__`，正是为了让池能弱引用它（注释 20-21）。
- 结论（observed，本轮更新）：锁内只剩文件写（78-80：`mkdir`、`_write_json_atomically`、记 `written`）；`load` 仍是锁内整文件读（53-55）。计数令牌 `_tokens`（42）与 `token <= written` 早退（74-77）保证"慢的 capture 不能覆盖新的镜像"——**但它现在只是第二道防线**：主防线是闸门把"取号 + 读活状态"变成不可交错的临界段（见 `angelus.console.taskHistoryGate`）。
- 与 `angelus.console.write` 的差异：`capture` 的 fsync 仍在锁内（79），而 writer 的 fsync 已在叶子锁内；两者都是"每路径一把锁"，但前者一个锁同时管读、写与 fsync。

### `angelus.console.taskHistoryGate`
- 保护的不是文件，而是**"取号 + 读活状态"的次序**（`task_history.py:69-71`）：`token = next(_tokens)`（70）与 `supplier()`（71）在同一闸门临界段内，因此"序号更大的 capture 读到的活状态不会更旧"（注释 35-38）。上一版源码的注释声称"order of a capture is decided before the supplier reads live state"，但当时取号在无锁状态完成、与读取无先后保证 —— 该注释本轮已随实现改正（observed，`9128d5b`）。
- 获取点：69（`capture`），全文件仅此一处（observed）。
- 临界区真实跨度：69-71（只有取号与一次 `supplier()` 调用）。
- 锁内 I/O：**无本模块自己的 I/O**（observed）；但块内跑外部回调 `supplier()`（71），生产路径上是 `session.swarm.task_history_snapshot`（`application_module/task_history_service.py:5`），其内部锁属 llmfetcher（unresolved，见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)）。
- 与 `angelus.console.taskHistory` 的关系：**不嵌套**（observed）。闸门块在 71 结束，`self._lock` 在 73 才取；源码注释 62-63 明确"acquired after the gate is released and never nested inside it"。因此"持文件锁等闸门"与"持闸门等文件锁"两条路都不存在。
- 重入（observed，注释 66-68）：闸门是 RLock；若 `supplier` 递归调用 `capture`，内层取到更大序号并先发布，外层随后在 74-77 因 `token <= written` 被丢弃 —— 不死锁，但外层的快照被丢弃是设计行为。
- 进程边界（observed，注释 39-41）：`threading.RLock` 只在**一个进程内**定序；另一个进程写同一 `task-history.json` 仍无序，与改动前一致。
- 粒度评估：紧凑（块内无本模块 I/O、无等待）；唯一阻塞源是外部 `supplier()`。
- 建议（proposed，本轮不改码）：① 把"`supplier` 必须是有界、不回调 console 事务的纯读取"写成显式契约 —— 当前生产实现读的是 TaskBus 活状态（`task_history_service.py:5`），但闸门内跑外部回调仍是本模块唯一的锁内外部调用；② 若将来要跨进程定序，闸门需要换成文件锁/DB 序列（当前无）；③ 若 `supplier` 抛错，闸门释放、`written` 不变（observed：异常在 71 抛出，73 的块未进入），该路径无需额外保护。

### 投影缓存锁
- `_steering_lock`（`angelus/modules/console_module/projection_service/service.py:110`）保护 `_steering_cache`（108）与 `_steering_state`（109）；获取点 1510、1528。
- `_calls_lock`（114）保护 `_calls_cache`（112）与 `_calls_state`（113）；获取点 1727、1745。
- `_blocks_lock`（126）保护 `_blocks_cache`（123-125）；获取点 2317、2326。
- 两把 journal 缓存锁都已把 durable 读取移到锁外（1527、1744），锁内只做"取游标 / 校验前缀版本 / 合入增量"（observed）。本轮这三个文件未改动，行号经复核仍然命中（observed）。

## 本地边

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.console.state` | reentrant acquire | 自身 | `replace()` 402 → `save()` 413；各变更方法 → `save()`；`commit()` 368 在事务跨度内重入 336；事务内再调 `blueprint`/`save`/`replace`/变更方法 | `console_state.py:368,386,402-413,483-485,497-504,546-558,573-578,590-592,612-615,650-652,668-688,703-715,720-732` | observed |
| `angelus.console.state` | handoff（不嵌套，锁内释锁后才取） | `angelus.console.write` | `save()` 386-391 取快照 + 序号 → 392 `commit`（锁外）；事务外 `commit()` 368-369 取快照 → 371 写盘（锁外）；`transaction()` 的 `finally` 346-348 在 336 释放后写盘 | `console_state.py:386-392,368-371,346-348` | observed |
| `angelus.console.state` | **acquire-while-held（本轮新增）** | `angelus.console.write` | 同一线程在 `transaction()` 跨度内显式调 `commit()`：368 重入、371 的 fsync 仍在 336 的持有期内 | `console_state.py:336,368-371`；调用点 `application_module/swarm_graph_service.py:45,300,422,476,530,693` | observed |
| `angelus.console.write` | acquire-while-held | `angelus.console.state` | 未发现：`commit`（117-123）内不取状态锁 | `console_state.py:117-123` | observed（inverse 不存在） |
| `angelus.console.state` | acquire-while-held | `angelus.admission.sessionExecutor` | `transaction()` 跨度内由调用方取准入锁：`idle_edit()` 与 `execution.snapshot()` | `application_module/swarm_graph_service.py:284`（`idle_edit`，真实跨度 286-308）、`application_module/swarm_graph_service.py:238`、`mcp_module/service.py:303`（`idle_edit`，真实跨度 305-319） | observed（跨模块，权威顺序表在父文档） |
| `angelus.console.state` | acquire-while-held | `angelus.console.taskHistoryGate` | 事务跨度内 `persist_task_history` → `capture` 在 69 取闸门 | `application_module/swarm_graph_service.py:514-530` → `application_module/task_history_service.py:7` → `console_module/task_history.py:69-71`；同步 hook 路径 `llmfetcher/swarm_module/execution_graph/graph.py:628-630`（逐 hook 直调）→ `application_module/execution_service.py:274-275` | observed |
| `angelus.console.taskHistoryGate` | acquire-while-held（外部回调） | TaskBus 活状态（`session.swarm` 自己的锁，llmfetcher 侧） | `supplier()` 在闸门内执行（71）；闸门内**不**持文件锁 | `console_module/task_history.py:69-71`；`application_module/task_history_service.py:5` | observed（外部锁内部行为 unresolved） |
| `angelus.console.taskHistoryGate` | handoff（不嵌套） | `angelus.console.taskHistory` | 闸门块 69-71 结束后才在 73 取 `_lock`；注释 62-63 明确"never nested inside it" | `console_module/task_history.py:69-73` | observed |
| `angelus.console.taskHistoryGate` | reentrant acquire | 自身 | `supplier` 重入 `capture` 时同线程再进闸门（注释 66-68）；内层取更大序号先发布，外层在 74-77 被丢弃 | `console_module/task_history.py:66-71,74-77` | observed |
| `angelus.console.state` | acquire-while-held | `angelus.exec.attempt` | 事务跨度内经 `execution.snapshot()`（准入锁 → attempt 锁）与同步 hook 的 `publish_ephemeral` | `application_module/swarm_graph_service.py:238`；`application_module/execution_service.py:267` | observed（跨模块） |
| `angelus.console.state` | acquire-while-held | `angelus.mcp.service` | `mcp_module/service.py:315` 的 `write_bindings` 在同一 console 事务内（318-319 取 `self._lock`） | `mcp_module/service.py:299-319` | observed（跨模块，权威记录在父文档） |
| `angelus.console.projection.steering` | 无嵌套 | — | 锁内不取任何其它锁，也不做 I/O（1510-1525、1528-1548 全为字典/LRU 操作） | `projection_service/service.py:1509-1548` | observed |
| `angelus.console.projection.calls` | 无嵌套 | — | 同上（1727-1742、1745-1764） | `projection_service/service.py:1726-1764` | observed |
| `angelus.console.projection.blocks` | 无嵌套 | — | 同上（2317-2324、2326-2330） | `projection_service/service.py:2316-2330` | observed |

- 池自身不新增锁序（observed，`angelus/lock_pool.py:33-37` 的协议说明）：`LockPool._guard`（120）与 `SharedObjectPool._guard`（397）都是叶子，从不包裹互斥量 acquisition，也不在持业务锁时被嵌套进来。因此除了上面新增的 `state → write`（来自 `commit()` 语义，不是来自池化），本表在池化前后没有变化。
- 顺序约束（只引用，权威表在父文档 [../LOCK_RELATION.md](../LOCK_RELATION.md)）：`angelus.console.state` → `angelus.admission.sessionExecutor`，载荷证据为 `application_module/swarm_graph_service.py:268-269` 的注释与 269/284 的代码顺序，以及 `mcp_module/service.py:298-299`（"Match workflow edits: Console first, then the execution admission lock"）。
- 新边 `angelus.console.state → angelus.console.write` **不构成环**（observed）：`angelus.console.write` 内不取任何锁，且不存在"持 `angelus.console.write` 再取状态锁"的路径。

## 非锁互斥标记与握手

| 标记 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_tx_depth` | `console_state.py:283` | `transaction()` 的嵌套深度；> 0 时 `save()` 只记 `_pending_write`（389-391）并在最外层退出时由 `finally` 兜底提交（342-345） | 普通 int，只在 `angelus.console.state` 内读写（337、341、389） | observed |
| `_pending_write` | `console_state.py:285` | 延迟落盘的 `(sequence, payload)`；被后续 `save()` 覆盖（390），被 `commit()`（369）或 `transaction()` 的 `finally`（345）取走并清空 | 普通字段，只在 `angelus.console.state` 内读写 | observed |
| `_assigned` / `_written` | `console_state.py:109-110` | writer 侧的"已分配序号"与"已落盘序号"；`sequence <= _written` 时丢弃（120-121） | `_assigned` 由 `angelus.console.state` 保护；`_written` 由 `angelus.console.write` 保护 | observed |
| `_pending_write` 的事务失败语义（**本轮改写**） | `console_state.py:346-348,368-371`；`swarm_graph_service.py:34-53` | 有回滚状态的调用方必须在自己的 `try` 内显式 `commit()`（45、300、422、476、530、693），写失败于是进入 `_rollback_failures`（34-53，内部 42 `replace(previous)` + 45 `commit()`）；`transaction()` 的 `finally`（346-348）只在从未显式 commit 时兜底，此时失败已无法回滚（docstring 325-329） | 依赖调用方约定；回归测试 `tests/test_swarm_graph_write_failure_rollback.py:44-137` | observed |
| `_tokens` + `_FileState.written` | `task_history.py:42,27` | capture 令牌：闸门内先取号（70）再读活状态（71），落盘前比对 `token <= written`（74-77） | `_tokens` 是 `itertools.count`（进程内单调）；`written` 由 `angelus.console.taskHistory` 保护；取号次序由 `angelus.console.taskHistoryGate` 保护 | observed |
| 弱池条目存活 | `angelus/lock_pool.py:398,429-435`、`task_history.py:22`、`console_state.py:129,280` | `SharedObjectPool` 用弱引用登记池化值，最后一个 owner 消失时由弱引用回调删条目（`angelus/lock_pool.py:429-435`）；`_FileState` 因此必须支持弱引用（`task_history.py:22`） | 由 `SharedObjectPool._guard`（`angelus/lock_pool.py:397`）保护，且该 guard 是叶子（`angelus/lock_pool.py:400-422`） | observed |
| `_steering_state` / `_calls_state` 的"前缀版本" | `projection_service/service.py:109,113` | 锁内抓引用 `version`（1515 / 1732），锁外读取后再取锁比对 `is not version`（1533 / 1750），不等则 `recompute` 重来（1537-1538 / 1754-1755） | 普通字段，只在对应投影锁内读写 | observed |

## 风险

1. **事务内 fsync 回到状态锁跨度（observed，本轮新增的取舍）**：显式 `commit()` 在事务体内执行时（`swarm_graph_service.py:45,300,422,476,530,693`），`_write_json_atomically` 的 `fsync`（`checkpoint_store.py:39`）与 `os.replace`（40）在 `angelus.console.state` 持有期内完成。**代价**：状态锁跨度重新包含阻塞 I/O，`replace_workflow` 的 300 还同时持有准入锁（`idle_edit` 286-308），因此"Console → 准入"窗口内多了一次 fsync。**收益**：写失败可以在调用方回滚范围内被捕获（否则候选蓝图、live swarm 与 Agent 列表已生效而回滚不再执行，见 `tests/test_swarm_graph_write_failure_rollback.py:1-8` 的模块 docstring）。**文档/代码不一致（observed）**：`commit()` 的 docstring 353-357 与 `save()` 的 376-380 仍写"fsync 在状态锁之外"，该表述只对事务外的调用成立；本轮不改码，仅记录。
2. **落盘序号只在单 writer 池内单调（observed）**：`_written` 是进程内 `_ConsoleWriter` 实例字段（110），不跨进程；且 writer 来自弱共享池，最后一个 owner 消失后序号会从 0 重新开始（见 `angelus.console.write` 的生命周期边界）。若两个进程共享同一 Session 目录，本机制无法阻止后写覆盖（`console_state.py` 内未见文件锁）—— 跨进程语义 unresolved。
3. **序号丢弃会产生"静默不写"（observed 机制 / 影响 inferred）**：`commit` 在 `sequence <= _written` 时直接返回（120-121），调用方拿不到"未写盘"的反馈。当两个 `ConsoleState` 实例（同一路径、各自 `_tx_depth` 与 `_blueprint`，见 278/283）并发 save 时，序号小者会被丢弃，磁盘上是序号大者的快照 —— 与内存状态可能不一致（inferred：取决于两实例的 `_blueprint` 是否已同步）。注意显式 `commit()` 会把 `_pending_write` 置空（369）后再写，所以"丢弃"在这里表现为"本次事务没有持久化任何东西"而不是"留待下次"。
4. **`angelus.console.state` 事务跨度仍由调用方决定（observed）**：`transaction()`（336-345）的真实跨度等于调用方 `with` 块。当前六处（行号本轮重核）：`application_module/swarm_graph_service.py:235-242`（`topology`）、`269-315`（`replace_workflow`）、`406-436`（`add_agent`）、`455-485`（`remove_agent`）、`514-564`（`dispatch_agent`）、`682-697`（`_mutate`，定义在 `swarm_graph_service.py:658-697`），以及 `mcp_module/service.py:299-323`（`replace_bindings`）、测试 `tests/test_console_state_transaction.py:21`、`tests/test_execution_service.py:162`。这些跨度内仍会出现 projection 重建与 SQLite 读（`swarm_graph_service.py:97-161` → `angelus/modules/run_graph_module/projection.py`，不在本区），即"console 锁内 I/O"依然存在，但来源是调用方（加上风险 1 的 fsync）而非 `save()`（observed）。
5. **`taskHistory` 的锁内仍有 fsync（observed）**：`capture` 在锁内调 `_write_json_atomically`（`task_history.py:79` → `execution_module/checkpoint_store.py:24-53` 的写 + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44））。锁内已不再跑外部回调（回调在闸门内、不在文件锁内）。
6. **`load` 仍在锁内整文件读（observed）**：`task_history.py:53-55`。`_write_json_atomically` 以 `os.replace` 原子替换（`checkpoint_store.py:40`），理论上可无锁读（inferred），当前实现保守。
7. **闸门把外部回调拉进了临界段（observed 结构 / 影响 inferred）**：`supplier()`（`task_history.py:71`）在闸门内执行，因此**同一 mirror 文件的其它 capture 会等它**。生产路径的 `supplier` 是 `session.swarm.task_history_snapshot`（`application_module/task_history_service.py:5`），它取 TaskBus 自己的锁；若该读取被阻塞（或将来变慢），本文件的 capture 全串行等待。闸门内无本模块 I/O，也**不**持文件锁（注释 62-63），因此不会与 `_lock` 形成 ABBA；但"持 console 事务 → 闸门 → TaskBus 锁"的传递边（`swarm_graph_service.py:514-530` → `task_history.py:69-71`）把 TaskBus 锁纳入了 console 临界区，TaskBus 侧的反向路径属 llmfetcher（unresolved，见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)）。
8. **闸门只在一个进程内定序（observed，注释 39-41）**：跨进程写同一 `task-history.json` 时序号无序，`written` 仍是唯一的局部防线（进程内）。
9. **投影锁的重算抖动（inferred）**：`_cached_steering` / `_cached_calls` 在 `while True`（1509 / 1726）里做"锁内取游标 → 锁外读 → 锁内校验"，并发下会走 `recompute`（1537-1538 / 1754-1755）重读整段 journal。正确性由前缀版本比对保证（observed），但最坏情况是重复 I/O（次数未测量）。
10. **`_journal_signature` 在锁外读 `journal.cursor`（observed）**：`projection_service/service.py:1501` / `1718` → `execution_module/journal.py:29-31` → `trace_store.py:191`（SQLite 读）。它是每次 `steering()`/`calls()` 调用的固定开销，不在任何投影锁内。
11. **两把投影锁保持独立（observed）**：`_steering_lock` 与 `_calls_lock` 互不嵌套，也都不取 `_blocks_lock`；本轮未发现三者之间的任何嵌套或顺序关系。**不建议合并**（会扩大争用面）。
12. **`angelus.console.write` 是普通 `Lock`（非重入，observed）**：`commit`（117-123）内不再调 `commit`，当前无自锁路径；若将来在 commit 内做重试写盘，需要改为 RLock 或拆出内部函数。
13. **池淘汰与"同一文件两把锁"（observed 机制 / 边界 inferred）**：`LockPool._prune`（`angelus/lock_pool.py:194-209`）只淘汰 `pins == 0` 的条目（哨兵 `_MISSING` 86 使 `None` 之类的合法 key 也能被淘汰，201-209），而 `PooledLock.__enter__`/`acquire` 先 pin 再 acquire（244-252、257-277），`release`/`__exit__` 释放后才 unpin（254-255、279-281 → 351-361）；因此被持有或被等待的条目不会被淘汰，同一路径不会同时出现两把互斥量。**但** pin 是每线程栈式的（`_held`/`_saved`，363-373），绕过句柄直接使用 `current_lock()`（283-296，文档明说仅供审计）会破坏该不变量 —— 本模块内没有这种用法（observed）。
14. **`_FileState` 弱引用的前提（observed）**：`_FileState` 必须能被弱引用（`task_history.py:22` 的 `__weakref__`）；`self._lock = self._state.lock`（49）同时保证在 store 存活期间条目不会被回收。若将来有人把 `_state.lock`（或 `.gate`）单独传出去而让 `TaskHistoryStore` 被回收，锁对象仍被引用但池条目已被删除，下一次 `shared()` 会创建新的 `_FileState`（可能造成两把闸门/两把文件锁并存，序号也从 0 重来）—— 当前代码没有这种路径（observed，属潜在契约风险）。

## 临界区与锁粒度

- 审计范围：`angelus/modules/console_module/` 的 `console_state.py`、`task_history.py`、`projection_service/service.py`，并只读引用 `angelus/lock_pool.py`、`angelus/modules/application_module/swarm_graph_service.py`、`angelus/modules/application_module/execution_service.py`、`angelus/modules/application_module/session_service.py`、`angelus/modules/application_module/task_history_service.py`、`angelus/modules/mcp_module/service.py`、`llmfetcher/swarm_module/execution_graph/graph.py` 作为锁池、事务与回调的落地点（未修改任何源码）。
- 方法：按源码缩进核定每个 `with` 块起止行。**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。行号取自工作树 HEAD `608688c`。
- 本轮已从文档中移除/改写的旧结论（均与当前源码不符，observed）：①"`_CONSOLE_LOCKS` + `_CONSOLE_LOCKS_GUARD` 是共享建表 guard"——模块级 guard 已删除，改为 `LockPool` 内部 `_guard`（`angelus/lock_pool.py:120`）；②"`_CONSOLE_WRITERS` 与 `_states` 是只增不减的字典"——现在是 `SharedObjectPool` 弱共享池（`console_state.py:129`、`task_history.py:34`），"池无淘汰"结论作废；③"`task_history._guard` 建表"——已删除；④"`save()` 调 `_write_json_atomically` → 阻塞 I/O 在临界区"——现在 `save()` 锁内无 I/O（386-392）；⑤"`taskHistory` 锁内调用外部 `supplier()`"——现在 `supplier()` 在 `gate` 内（71）、文件锁外（73）；⑥"`_steering_lock`/`_calls_lock` 锁内读 journal"——现在读取在 1527 / 1744（锁外）；⑦旧 `_locks` 字典已被 `_states` + `_FileState` 取代；⑧**本轮新增**："两把锁从不同时持有"（状态锁 / 写锁）只对 `save()` 与事务外 `commit()` 成立，事务内显式 `commit()` 会让写锁被持状态锁的线程取得（`console_state.py:336,368-371`）；⑨**本轮新增**："`supplier()` 在锁外"已过期（现 71，在闸门内）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.console.state` | `_blueprint`（278）整体、`_tx_depth`（283）、`_pending_write`（285）；`transaction()` 期间额外覆盖调用方的整段读-改-写 | 92（`borrow`，仅构造期）, 336, 368, 386, 400, 411, 483, 497, 546, 573, 590, 612, 626, 650, 668, 692, 697, 703, 720 | 336-345（`transaction`，含 `yield` 339，真实跨度延伸到调用方 `with` 块）；368-369；386-391；400；411-413；483-485；497-504；546-558；573-578；590-592；612-615；626-628；650-652；668-688；692-693；697-698；703-715；720-732 | **本锁自身的块内无 I/O**（observed）：`save()` 的写盘在锁外（392）。但（a）`transaction()` 的真实跨度 = 调用方块，其内含 projection 重建 + SQLite 读、swarm 重建、`persist_task_history`（闸门 + fsync）、`write_bindings`（fsync）、准入锁与 attempt 锁；（b）**事务内显式 `commit()` 时，`_writer.commit` 的 fsync 落在 336 的持有期内**（368-371） | 锁本身紧凑；**偏大的是 `transaction()` 覆盖的调用方代码**；池化不改变临界区，只改变内存占用与建表同步 | observed |
| `angelus.console.write` | `state.json` 落盘序列与 `_written`（110） | 119 | 119-123 | 有：`_write_json_atomically`（122 → `execution_module/checkpoint_store.py:24-53` 写 + `fsync`（39）+ `os.replace`（40）+ 目录 `fsync`（44）） | 紧凑（叶子锁，内部不取其它锁）；**可被持状态锁的线程取得**（事务内 `commit()`） | observed |
| `angelus.console.taskHistory` | `task-history.json` 与 `_FileState.written`（27） | 52（`load`）, 73（`capture`） | 52-58；73-80 | 有：整文件读（53-55）、fsync 原子写（78-79）；**无**外部回调（`supplier()` 在闸门内、文件锁外，71） | 写块紧凑（3 行 + 一次 fsync），`load` 仍整文件读 | observed |
| `angelus.console.taskHistoryGate` | "取号 + 读活状态"的次序（`_tokens` 42 与 `_FileState.written` 27 的比较前提） | 69 | 69-71 | 无本模块 I/O；块内是外部回调 `supplier()`（71，`application_module/task_history_service.py:5` → TaskBus 锁，unresolved） | 紧凑；唯一跨锁/跨模块调用点在本块内 | observed |
| `angelus.console.projection.steering` | `_steering_cache`（108）、`_steering_state`（109） | 1510, 1528 | 1510-1525；1528-1548 | **无**：journal 读取在 1527（锁外）；锁内只有字典/LRU 与版本比较 | 紧凑 | observed |
| `angelus.console.projection.calls` | `_calls_cache`（112）、`_calls_state`（113） | 1727, 1745 | 1727-1742；1745-1764 | **无**：journal 读取在 1744（锁外） | 紧凑 | observed |
| `angelus.console.projection.blocks` | `_blocks_cache`（123-125，上限 16、TTL 15 s，127-128） | 2317, 2326 | 2317-2324；2326-2330 | 无：重活 `_compose_preview`（2325）与 `_run_active`（2313）都在锁外；锁内仅字典操作与 `_copy_block_payload`（2323） | 紧凑 | observed |

### `angelus.console.state`

- 受保护状态与不变量：`_blueprint`（`angelus/modules/console_module/console_state.py:278`）整体；不变量是"任何修改 `_blueprint` 的路径都持同一把按路径池化的 RLock"，以及"变更后都会 `save()`"（413、485、504、558、578、592、615、652、688、715、732）。另两条（observed）："`save()` 的落盘序号与内存快照一一对应，且序号在状态锁内分配"（387，文档 100-103）；"落盘只在锁外或调用方显式 `commit()` 时发生，二者都先把 `_pending_write` 取走再写"（345、369）。
- 获取点（逐行）：92（`_console_lock` 的 `borrow`，只在 278 调用一次）、336（`transaction`）、368（`commit`）、386（`save`）、400（`blueprint`）、411（`replace`）、483（`add_worker`）、497（`remove_worker`）、546（`add_connection`）、573（`remove_connection`）、590（`mapper`）、612（`router`）、626（`plan`）、650（`set_plan`）、668（`update_task_status`）、692（`has_task`）、697（`is_bindable_leaf`）、703（`bind_execution`）、720（`update_assignment_status`）。
- 跨模块事务调用点（列全本工作树，observed，`findstr console.transaction()` 逐点核对）：`angelus/modules/application_module/swarm_graph_service.py:235,269,406,455,514,682`、`angelus/modules/mcp_module/service.py:299`（句柄，302 进入）、`tests/test_console_state_transaction.py:21`、`tests/test_execution_service.py:162`。
- 临界区真实跨度（缩进 observed）：336-345、368-369、386-391、400、411-413、483-485、497-504、546-558、573-578、590-592、612-615、626-628、650-652、668-688、692-693、697-698、703-715、720-732。`transaction()`（336-345）自身只有"取锁 + `_tx_depth` 计数 + `yield` + 退出时取走 `_pending_write`"，**真实跨度等于调用方 `with` 块**。
- 事务跨度的当前取值（调用方侧，observed）：`swarm_graph_service.py:235-242`（`topology`：`blueprint` 236 + `_workflow_document` 237 + `execution.snapshot()` 238）、`269-315`（`replace_workflow`：只读准备 274-283 → `idle_edit` 284、`with guard:` 286-308 → 释放准入锁后 315 的 `topology()` 仍算 projection）、`406-436`（`add_agent`）、`455-485`（`remove_agent`）、`514-564`（`dispatch_agent`）、`682-697`（`_mutate`，定义在 `swarm_graph_service.py:658-697`）。注意 `replace_workflow` 的 `topology()`（315）在 `idle_edit` 之外，但仍在 console 事务之内（observed）。
- **锁内是否吞进 SQLite / projection 重建**：状态锁自身**不**吞；但事务跨度内、由调用方吞（observed）：`snapshot()`（`application_module/swarm_graph_service.py:97-161`）→ `RunGraphProjector.project(...)`（129-137；实现见 `angelus/modules/run_graph_module/projection.py`，读 attempt manifest、回放 journal、按页读 Trace v2）；`materialize`（`swarm_graph_service.py:317-338`）→ `session_service.py:397-439` 的 `rebuild_swarm`（逐 worker 构造 Agent，437 行 `restore_task_history` 读 task-history 文件）。投影缓存的 journal 读取则不发生在 console 锁内（各自的投影锁在 1527/1744 锁外读）。
- 锁内阻塞清单（本锁自身）：**`save()` 与事务外 `commit()` 内无**；**事务内 `commit()` 内有一次 fsync**（风险 1）。事务跨度内的阻塞（逐项，均为调用方代码，observed）：`persist_task_history`（`swarm_graph_service.py:529,546` → `task_history.py:69-71` 闸门 + 79 fsync）、`write_bindings`（`mcp_module/service.py:315` → `mcp_module/store.py` 的 JSON 写，C 区）、同步 hook（`console_module/console_tools.py:504` → `swarm_graph_service.py:514` → `swarm_graph_service.py:524` 的 `dispatch(worker)`（定义见 `console_module/console_tools.py:493-502`）→ `llmfetcher/swarm_module/swarm.py:205` → `llmfetcher/swarm_module/execution_graph/graph.py:1028` 的 `dispatch_task` → `graph.py:1098-1111` 的 `_emit` → `graph.py:626-630` 逐个直调）→ `application_module/execution_service.py:245-299`：`publish_ephemeral`（267）、`persist_task_history`（274-275）、`flush_trace`（277）、`journal.append`（278-282，SQLite 写）、`update_assignment_status`（295，本锁重入）。**本轮 I/O 相关变化**：299 的 `sequence` 读取现在只在 `journal.append` 未返回 `seq` 时才走 `attempt.journal.cursor`（`execution_module/journal.py:29-31` → `trace_store.py:191`），此前 `journaled.get("seq", attempt.journal.cursor)` 会在**每个**事件上求值默认参数、多开一次 SQLite 读（observed，`execution_service.py:297-299` 注释）。
- 异常与取消路径：全部用 `with self._lock`，异常保证释放（observed）。`transaction()` 是 `@contextmanager`（317），调用方异常时由 336 的 `with` 释放，`_tx_depth` 在 341 回退；若调用方未显式 `commit()`，`finally`（346-348）仍会提交最后一次 `_pending_write`（此时已无法回滚，见风险 1）。回滚由调用方完成：`swarm_graph_service.py:303` 的 `_rollback_failures(console, previous)`（定义在 `swarm_graph_service.py:34-53`），内部 42 `console.replace(previous)` + 45 `console.commit()`，失败收进 `failures` 列表。`update_assignment_status`（720-732）在无匹配 assignment 时不调 `save()` 直接落到方法末尾，锁由 `with` 释放（observed）。
- 嵌套获取（方向均为"持 console 锁后再取"）：同锁重入 —— `replace` 411 → `save` 386、各变更方法 → `save`、事务内 `commit` 368、事务内再调 `blueprint`/`save`/`replace`/变更方法（observed）；跨锁 —— `→ angelus.admission.sessionExecutor`（`swarm_graph_service.py:284`、`mcp_module/service.py:303`、`swarm_graph_service.py:238`）、`→ angelus.exec.attempt`（同上经准入锁转发，以及 `application_module/execution_service.py:267` 的 `publish_ephemeral`）、`→ angelus.console.taskHistoryGate`（`swarm_graph_service.py:529`、`execution_service.py:274-275`、`swarm_graph_service.py:546`）、`→ angelus.mcp.service`（`mcp_module/service.py:315`，其中 318-319 取 `angelus.mcp.service` 的 `self._lock`）、`→ angelus.console.write`（**本轮新增**：事务内 `commit()`，`console_state.py:368-371`）。`angelus.console.taskHistory` 与 `.taskHistoryGate` 侧不存在反向嵌套（`task_history.py` 内不取任何 console 锁，observed；闸门内只调外部 `supplier`）。池 guard（`angelus/lock_pool.py:120`）会在本锁的 `__enter__`/`__exit__` 内被短暂获取，但它是叶子（`angelus/lock_pool.py:33-37`）。
- 粒度评估：**锁自身的块仍紧凑**（除事务内 `commit()` 的 fsync）；偏大的是 `transaction()` 覆盖的调用方代码（见上）。本轮用"显式 `commit()`"把写失败放回调用方回滚范围，代价是 fsync 重新进入状态锁跨度 —— 这是正确性优先于持锁时长的取舍。
- 建议（proposed，本轮不改码）：
  1. 修正 `commit()` docstring 353-357 与 `save()` docstring 376-380 关于"fsync 在状态锁外"的表述（对事务内调用不成立），或让 `commit()` 检测"当前是否在事务跨度内"并在文档里显式说明（风险 1）。
  2. 把"有回滚状态的调用方必须显式 `commit()`"写成 `ConsoleState` 的公开契约并检查其余调用方；当前 6 处都在 `swarm_graph_service.py`（45、300、422、476、530、693）。
  3. `transaction()` 的调用方继续缩短只读尾部：`swarm_graph_service.py:436,485,564,697` 的 `self.snapshot(session_id)` 都在事务内做投影重建，可"锁内先取 `blueprint()`、锁外投影"。风险：返回值不再包含同一时刻的其它并发修改。
  4. `angelus.console.taskHistory` 的 `capture` 仍持锁 fsync（79）；若要把 fsync 移出，需要与 `angelus.console.write` 同构的"序号 + 叶子写锁"，注意 `_FileState.written` 已经具备序号语义，只差一把叶子锁。
  5. 不建议缩小 483-732 的单点方法临界区：它们是"内存修改 + 一次 `save()`"，已是该锁的最小一致单元。
  6. 池容量可观测化：`LockPool.size()` / `pinned()` / `evicted`（`angelus/lock_pool.py:124-142`）已在基础设施里，建议在诊断接口暴露池计数，以便确认"淘汰确实只发生在空闲条目上"（当前只有静态论证，**未做运行时测量**）。

### `angelus.console.write`

- 受保护状态与不变量：`_written`（`angelus/modules/console_module/console_state.py:110`）；不变量是"磁盘上的 `state.json` 只会被序号更大的快照覆盖"（120-121）。`_assigned`（109）不属于本锁（见 `angelus.console.state`）。
- 获取点：`console_state.py:119`（`commit`），全模块仅此一处（observed）。
- 临界区真实跨度：119-123（判序号 120-121 → 原子写 122 → 记 `_written` 123）。
- 锁内 I/O：有 —— `_write_json_atomically`（122 → `execution_module/checkpoint_store.py:24-53`：`mkdir`（32）+ `mkstemp`（34）+ 写（37）+ `fsync`（39）+ `os.replace`（40）+ POSIX 目录 `fsync`（44））。
- 异常与取消路径：`with self._lock` 保证释放；`_write_json_atomically` 失败时 `_written` 不前进（123 未执行），下次更大的序号仍会重试（observed）。异常向上抛给 `save()`（392）或 `commit()`（371）的调用方；`commit()` 的 docstring 364-366 明确"pending 快照无论如何都被丢弃"，因此失败后由后续 `save()` 以更大序号重试。
- 嵌套获取：无（`commit` 内不取任何其它锁，observed）。
- 粒度评估：**紧凑且必要**——它是同一路径上唯一的写串行点；内部不取锁，因此不参与任何锁循环（虽然它现在可能被持状态锁的线程取得）。
- 建议（proposed）：保持；若要降低持锁时长，需要两个进程/线程共享同一路径时的"写合并"，当前没有（`_written` 只是进程内字段，见风险 2）。

### `angelus.console.taskHistory`

- 受保护状态与不变量：`_FileState`（`angelus/modules/console_module/task_history.py:10-27`）按 `str(self.path.resolve())`（47）在 `_states`（34）里共享；`_FileState.written`（27）保护"只前进"落盘序号。不变量：同一路径的读（52-58）与写（73-80）互斥，且"晚到的旧快照不会覆盖新快照"（74-77）。
- 获取点（逐行）：52（`load`）、73（`capture`）。`_states.shared(key, _FileState)` 在 48（构造期），不获取互斥量。
- 临界区真实跨度（缩进 observed）：52-58、73-80。
- 锁内阻塞：`load` 的 `read_text` + `json.loads`（53-55）；`capture` 的 `mkdir`（78）+ `_write_json_atomically`（79 → `execution_module/checkpoint_store.py:24-53` fsync）。**`supplier()`（71）与令牌分配（70）都不在本锁内，但在 `gate` 内**（observed）。
- 异常与取消路径：`with` 保障释放；schema 不符时抛 `ValueError` 并保留源文件（56-57）。`supplier()` 抛错时本锁从未被获取（71 在 73 之前），`written` 不变（observed）；`_write_json_atomically` 抛错时 `written` 不前进（80 未执行），同一 token 的重试仍可写入（observed）。
- 嵌套获取：`angelus.console.state → angelus.console.taskHistoryGate` 成立（见本地边表：`swarm_graph_service.py:514-530`、`execution_service.py:274-275`、`swarm_graph_service.py:546`，全部经 `application_module/task_history_service.py:7` → `task_history.py:69`）；`gate → _lock` 不嵌套（69-71 与 73 分离）。反向不成立（本锁内不取其它锁，observed）。
- 池化后的共享语义（observed）：两个活着的 store 对同一文件共享一个 `_FileState`，因此共享**一把闸门、一把文件锁和同一个发布序号**（`task_history.py:30-33` 的注释）；store 全部消失后条目被回收（`angelus/lock_pool.py:429-435`），下一个 store 会拿到 `written = 0` 的新状态。
- 粒度评估：**已收窄**（锁内不再跑外部回调），剩余为一次整文件读与一次 fsync 写。
- 建议（proposed）：①把 `load`（53-55）的读取移出锁：`_write_json_atomically` 以 `os.replace` 原子替换（`execution_module/checkpoint_store.py:40`），可读到完整旧版或新版；风险是"读到的不是最新"（inferred，未测量）。②`capture` 的 fsync 若要出锁，采用与 `angelus.console.write` 同构的叶子写锁（见 `angelus.console.state` 建议 4）。③把"console 事务内不写 task-history"写成显式顺序约束，避免 console 临界区被二次延长 —— 当前既有代码与此矛盾（`swarm_graph_service.py:529`），故只能作为目标而非现状描述。

### `angelus.console.taskHistoryGate`

- 受保护状态与不变量：`_tokens`（`angelus/modules/console_module/task_history.py:42`）的取号次序与 `supplier()` 读取活状态的次序一致（69-71）；定义、共享方式与全部边见上文「清单」的 `### angelus.console.taskHistoryGate`。
- 获取点：69（`capture`），全文件仅此一处（observed）。
- 临界区真实跨度：69-71（取号 70 + 外部回调 71）。
- 锁内 I/O：本模块**无**；块内是外部回调 `supplier()`（71 → `application_module/task_history_service.py:5`，TaskBus 锁属 llmfetcher，unresolved）。
- 异常与取消路径：`with` 保障释放；`supplier()` 抛错时 `written` 不变（73 的块未进入），异常向上传播（observed）。
- 嵌套获取：同锁重入（`supplier` 递归 `capture`，注释 66-68）；不取 `angelus.console.taskHistory`（69-71 与 73 分离）。
- 粒度评估：**紧凑**；唯一不确定量是外部回调时长（风险 7）。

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
- 未核对：`supplier()`（`console_module/task_history.py:71`）在生产路径上是 `session.swarm.task_history_snapshot`（`application_module/task_history_service.py:5`），其内部锁属 llmfetcher → unresolved（见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md) 与 `llmfetcher` 侧文档）。本轮它被纳入闸门临界段（风险 7）。
- 未核对：跨进程并发共享同一 Session 目录时的 `state.json` 顺序（`console_state.py` 内未见文件/进程锁）与 `task-history.json` 的序号顺序（闸门只在进程内，注释 39-41）→ unresolved。
- 未核对：`_console_lock`（92）用 `path.resolve()` 归一化键，与 `checkpoint_store` 的 `os.path.normcase(str(Path(path).resolve()))`（`execution_module/checkpoint_store.py:79`）写法不同；Windows 上 `resolve()` 会规范化真实大小写，故推断两者等价（inferred）；本区只保证"同一 `ConsoleState` 路径字符串解析结果一致"。
- 未测量：fsync、projection 重建、SQLite 分页读与 journal 重放的时长、`recompute` 抖动次数、两个池的实际条目数与淘汰次数、闸门等待时长；**未运行任何测试**（本轮为文档同步，只引用了既有测试文件作为证据）。
- 引用边界：`angelus/modules/mcp_module/service.py`、`angelus/modules/mcp_module/store.py` 由其它并行工人维护，本文件只作行号引用（本轮已按 HEAD 重锚 `mcp_module/service.py:298-319`）；[../swarm_module/LOCK_RELATION.md](../swarm_module/LOCK_RELATION.md) 由其它工人维护。
