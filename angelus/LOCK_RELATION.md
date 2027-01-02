# angelus/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 子文档：[modules/LOCK_RELATION.md](modules/LOCK_RELATION.md)
- 范围：`angelus/` 子树（主仓 HEAD `608688c`，分支 `feat/ui-redesign`），状态 **updated**（第 4 版：整篇复核，行号按当前 HEAD 重锚），静态阅读。
- 本轮改动面（observed，`git log 2d7a8ca..608688c -- angelus/` + 逐行阅读）：
  - **`angelus/lock_pool.py` 已提交（436 行；87b5fc8 引入、72a2bdc 修补）**：`LockPool`（99-209）、`PooledLock`（212-373）、`SharedObjectPool`（376-435）、`pool_limit`（62-80）、`DEFAULT_POOL_LIMIT = 256`（54）、`POOL_LIMIT_ENV_VAR = "ANGELUS_LOCK_POOL_LIMIT"`（57）。本文件据此记录 lock ID `angelus.lockPool`（池守卫家族，见「本地清单」）。上一版按未提交草稿写的行号（`LockPool` 93-203、`PooledLock` 206-367、`SharedObjectPool` 370-429、`_guard` 114/391 等）**全部漂移**，本版逐条重锚。
  - **`_MISSING` 哨兵（86；提交 72a2bdc）**：`_prune` 的「无可淘汰条目」答案从 `None` 改成私有 `object()` 哨兵（201-207）——`None` 是合法可哈希键，旧写法在池里真存过 `None` 键时会把「没找到」读成「找到了」，从而永久停止淘汰。pin / 淘汰 / 超限语义不变（observed，diff + 逐行阅读）。
  - **池化迁移（87b5fc8，observed，diff 删除行 + 全子树文本扫描）**：`angelus/` 子树现有 8 个模块级池实例（6 个 `LockPool` + 2 个 `SharedObjectPool`，构造点清单见 `angelus.lockPool` 小节）。**R5-5 更新**：`session_memory_module._SESSION_LOCKS`（`modules/session_memory_module/store.py:29`）已随 `angelus.store.sessionMemory` 状态锁整体删除，池实例数 9→8（`LockPool` 7→6）；该 store 的写入改由文档级 `document_write_lock` 承担（`store.py:62,102`）。被删掉的模块级守卫是 `api/attachments.py::_MANIFEST_LOCKS_GUARD`、`console_module/console_state.py::_CONSOLE_LOCKS_GUARD`、`context_version_module/store.py::_guard`（连同单例 `_CONTEXT_LOCK`）、`file_module/file_service.py::_FILE_LOCKS_GUARD`、`session_memory_module/store.py::_SESSION_LOCKS_GUARD`、`console_module/task_history.py::_guard`（配 `_locks` dict）。现在全 `angelus/` 子树只有 `angelus/lock_pool.py` 出现 `_guard`：定义 120、397，`with self._guard` 于 136、141、158、172、184、414、426、431。
  - **未改动但本轮复核**：`angelus/core.py` 与 `angelus/api/compact.py`（`git log 2d7a8ca..608688c` 无提交触及）。其 lock ID、获取点、临界区跨度与粒度结论逐条复核一致，行号未变。`angelus/api/attachments.py` 只被 87b5fc8 的池化迁移触及，本文件引用的 20、30、33-44、44、116-128、141-148、161-184、195-199 逐条复核一致。
  - **本文件内跨文档引用已复核（这些文件的权威文档在别处，本文件只核对自己引用的行号）**：`angelus/modules/execution_module/execution_attempt.py`（`request_stop` 的 `_lifecycle_lock` 365、`_lock` 366、`controller.request_stop` 372 附近、`journal.append` 376、`_write_manifest` 377、`snapshot` 的 `_lock` 389、`manifest_lock` 584；R6-3 重锚）、`angelus/modules/application_module/session_service.py`（`_tap_compaction_stream` 31-69，还原处 68 的 `is` 守卫；`compact` 327-395）、`angelus/modules/execution_module/trace_store.py`（79、83-84、199）、`angelus/modules/execution_module/sigint_supervisor.py`（37-39 `note_sigint`、41-50 `take_pending`、52-63 `request_force_stop_all`、65-74 `wait_for_stop_all`、76-84 `force_stop_all`；R6-3 重锚）、`llmfetcher/execution/control.py`（94、107-108、109-114）、`llmfetcher/context_handlers/linear/handler.py`（635-649）——全部与当前 HEAD 一致（observed）。
- 手段：静态逐行阅读 + 缩进判定（`with` 块跨度按源码缩进）+ 全子树文本扫描（`_guard`、`LockPool(`、`SharedObjectPool[` 的命中计数）。**未运行**线程转储、压力测试或死锁复现；不含耗时或实例数测量，不声明死锁自由。`tests/test_lock_pool.py`（87b5fc8 新增、72a2bdc 扩充）存在但本轮**未执行**，不记录运行结果。

## 同步模型

`angelus/` 承担 HTTP 层与运行时编排：uvicorn 请求线程、每个 attempt 一条非守护 worker 线程、会话删除池（2 线程）、MCP 操作池、信号排空线程、压缩流线程。所有互斥原语均为进程本地；本轮之后，「按 key 一把锁」的动态家族统一由 `angelus/lock_pool.py` 的 `LockPool` 承载（有界、可淘汰空闲条目），**锁池不再随被访问 key 无限增长**，但池上限是「空闲条目」上限而不是锁数量硬上界（见 `angelus.lockPool`）。

## 本地清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.lockPool` | `angelus/lock_pool.py::LockPool._guard`（120）与 `SharedObjectPool._guard`（397） | `threading.RLock` 各一把，随池实例创建 | 进程级：每个池对象一把；`angelus/` 子树内共 8 个模块级池实例（6 个 `LockPool` + 2 个 `SharedObjectPool`，构造点清单见下；静态计数 = 构造点计数，不等于运行时锁总数；R5-5 删除了 `session_memory_module` 的那个 `LockPool`） | 与所属池同生命周期（池为模块级对象 → 进程生命周期） | observed |
| `angelus.core.shutdown` | `angelus/core.py::AngelusCore._shutdown_lock`（232） | RLock | 进程单例，每 `AngelusCore` 一个 | 进程生命周期 | observed |
| `angelus.core.signalDrain` | `angelus/core.py::_signal_loop_stop`（234）+ `_signal_loop`（236，线程建于 258-263） | Event + Thread | 进程单例（daemon 线程 `angelus-signal-drain`） | 进程生命周期；`shutdown()` 置位（344）并 `join(timeout=1)`（346） | observed（**R6-3：该家族不取任何锁**） |
| `angelus.api.artifactManifest` | `angelus/api/attachments.py::_manifest_lock(root)`（33-44），池 `_MANIFEST_LOCKS`（30），`borrow` 于 44 | 池化 RLock 句柄（`PooledLock`）+ 池守卫 `angelus.lockPool` | 键 = `root.resolve()`（44），按 artifact 根目录归一化；进程本地**有界**池 | 进程生命周期；空闲条目按 LRU 淘汰（默认上限 256），被持有/等待的条目（pinned）不淘汰 | observed |
| `angelus.api.compactFrames` | `angelus/api/compact.py::frames`（122）+ `threading.Thread`（196） | `queue.Queue` + daemon 线程 | 每请求局部 | 请求生命周期，`__end__` 哨兵终止（194、199-200） | observed |

### `angelus.lockPool`

- **角色**：`LockPool` / `SharedObjectPool` 内部的登记表守卫，取代 87b5fc8 删除的模块级守卫（清单见文首「池化迁移」；`angelus/` 子树内已无这些符号，observed）。**上一版的清单有误**：它把三个不存在的名字写成被删守卫（`_WRITER_LOCKS_GUARD`、`_CONTEXT_LOCKS_GUARD`、`checkpoint_store._MANIFEST_LOCKS_GUARD`）——`json_store` 与 `checkpoint_store` 是在 87b5fc8 才**新增**自己的池（`json_store.py:246`、`checkpoint_store.py:59`），之前没有守卫；`context_version_module` 被删的是 `_guard` 加单例 `_CONTEXT_LOCK`。本轮按 diff 删除行更正。
- **模块级池实例（observed，构造点清单，共 8 个；全子树扫描 `LockPool(` / `SharedObjectPool[` 只命中这 8 处，无函数内/实例内构造；R5-5 已删除 `session_memory_module` 的池）**：`LockPool` —— `api/attachments.py:30`（`api.attachments.manifest_locks`）、`modules/console_module/console_state.py:78`（`console_state.state_locks`）、`modules/context_version_module/store.py:649`（`context_version_module.context_locks`）、`modules/execution_module/checkpoint_store.py:59`（`checkpoint_store.manifest_locks`）、`modules/file_module/file_service.py:18`（`file_service.target_locks`）、`modules/settings_module/json_store.py:246`（`json_store.document_write_lock`）；`SharedObjectPool` —— `modules/console_module/console_state.py:129`（`console_state.writers`）、`modules/console_module/task_history.py:34`（`console_module.task_history`）。各池自己的受保护状态与键归一化属对应子文档。
- **受保护状态**：`LockPool._entries`（121，`OrderedDict[Hashable, _Entry]`）、每个 `_Entry.pins`（96）、`_evicted`（122）；`SharedObjectPool._entries`（398，`dict[Hashable, weakref.ref]`）。`_Entry.lock`（95）是池化互斥锁本体，**不**由守卫保护：守卫只护登记表与 pin 计数，互斥锁的获取在守卫之外（247、269）。
- **获取点**（逐行核对，observed）：`LockPool` 136（`size`）、141（`pinned`）、158（`_pin`）、172（`_unpin`）、184（`_resolve`）；`SharedObjectPool` 414（`shared`）、426（`size`）、431（`_track` 内的 `forget` 弱引用回调）。临界区跨度：136-137、141-142、158-169、172-180、184-192、414-422、426-427、431-433。
- **叶子性（observed；源码 docstring 33-37 声明，逐行核对一致）**：池守卫**从不跨越互斥锁获取**——`PooledLock.__enter__` 先在 245 调 `_pin`（守卫在其内部取得并释放），再在 **247** 于守卫外 `entry.lock.acquire()`；`acquire`（257-277）同理（267 取 pin，269 在守卫外获取）；`_release_one`（351-361）在 359 释放互斥锁之后才 `_unpin`（361）。守卫临界区内只有字典操作：无 I/O、无 `wait`、无 `join`、无 `sleep`、无其它锁获取（`_prune` 只是一次 `OrderedDict` 线性扫描，201-205）。因此等待 `angelus.lockPool` 的线程最多等一次字典操作，不会成环。
- **唯一的叶子性例外（observed，契约依赖）**：`SharedObjectPool.shared` 在 414-422 持守卫，并在 **420** 调调用方传入的 `factory()`。守卫仍是叶子**当且仅当** factory 只构造对象（源码 docstring 405-409 已把它写成硬约束）。现有两个 factory 都满足：`_ConsoleWriter(path)`（`angelus/modules/console_module/console_state.py:106-110`，只赋字段）与 `_FileState()`（`angelus/modules/console_module/task_history.py:24-27`，只造两把 RLock 与一个计数器）——observed，静态。
- **弱引用回调**：`forget`（430-433，`_track` 的闭包）在对象被回收时取守卫删登记项，且带 `is reference` 身份检查（432-433）；回调可能跑在正持守卫的线程上，因此 `_guard` 用 `RLock`（源码注释 394-396）。同线程重入安全，跨线程只等一次字典操作。
- **淘汰语义（observed，157-209）**：`_pin` 在 167 **先** `pins += 1` 再在 168 调 `_prune`（194-209）；`_unpin`（172-180）与 `_resolve`（182-192）也在守卫内调 `_prune`（180、189），即 pin / unpin / resolve 三条路径都会做淘汰判定；`_prune` 只在 `len(_entries) > _limit` 时从最旧端挑 `pins == 0` 的条目删除，若全部条目都 pinned 就直接返回（206-207）→ 池可以超过上限，互斥优先于内存上界（源码 docstring 24-26）。pinned 同时覆盖「持有中」与「等待中」两种状态（pin 在 167 先于 269 的获取），因此同一 key 不会同时存在两把在用互斥锁。
- **`_MISSING` 哨兵（observed，86、201-207；72a2bdc）**：`_prune` 用私有 `object()` 而不是 `None` 表示「没有可淘汰条目」，因为 `None` 是合法可哈希键——若池里真存了 `None` 键，`victim is None` 会把「找不到空闲条目」与「找到的正是 `None`」混同，于是在 `len > limit` 时提前返回并永久停止淘汰。修复后 `None` 键与其它键行为一致。本轮未运行 `tests/test_lock_pool.py` 验证。
- **上限来源**：`pool_limit()`（62-80）读 `ANGELUS_LOCK_POOL_LIMIT`（57），无法解析为正整数时回退 `DEFAULT_POOL_LIMIT = 256`（54）；`LockPool.__init__`（107-122）在**构造时**读一次（117）→ 运行期改环境变量不生效。
- **句柄语义**：`borrow(key)`（144-155）只建句柄、不加 pin（155），所以 store 可在自己生命周期内缓存句柄而不让池条目常驻；句柄每次 `__enter__`/`acquire` 重新解析条目（245、267），因此淘汰后重建的条目仍与旧句柄指向同一把互斥锁。持有栈是 `threading.local`（232、363-373），跨线程代持/代释放会抛 `RuntimeError`（354-356）。
- **已知注意点（observed）**：`current_lock()`（283-296）在既无 held 也无 saved 时调 `_resolve`（182-192）——它会**新建**一个 `pins == 0` 的条目并立即允许其被淘汰，返回的互斥锁因此不可安全地直接持有；源码 286-288 已把它限定为「仅供检查」。`__getattr__`（343-346）通过该访问器透传到锁，同样会触碰守卫（`__` 开头与 `_OWN_NAMES`（227）除外）。

### `angelus.core.shutdown`

- 保护字段：`_sigint_received`、`_sigint_attempts`、`_shutdown_complete`、`_shutdown_reported`（`angelus/core.py:274-331`）。
- 获取点：`receive_sigint`（274）、`shutdown` 两段（293、309）、终态（330）。
- **锁外**完成重活：`sigint.wait_for_stop_all(...)`（303）、`_signal_loop.join(timeout=1)`（317-319）、`mcp_service.close(timeout=5.0)`（322）都在 `_shutdown_lock` 之外，只有状态迁移在锁内 → 未观察到「持 shutdown 锁等待子线程」的边。
- 覆盖缺口：`_shutdown_lock` 是否与模块锁在其它入口嵌套，未逐行核对。

### `angelus.core.signalDrain`（**R6-3：信号侧不取任何锁**）

- `_drain_signal_loop()` 轮询 `while not self._signal_loop_stop.wait(0.05)`（372-373），每轮调 `drain_signals()`（265-279）；`shutdown` 先置位（344）再 `join(timeout=1)`（346）。
- 线程生命周期：`start_signal_drain()`（247-263）建 daemon 线程 `angelus-signal-drain`，只由宿主（`angelus/cli.py::_cmd_web`）在进入 uvicorn 的 `serve()` 之前调用一次；Angelus 自己**不再安装、替换或恢复**任何进程信号处理器（`SigintSupervisor` 的 `install`/`restore` 已删除）。
- 等待关系：`shutdown` 线程 wait-for 排空线程（有界 1s），期间**不持** `_shutdown_lock`（`join` 在 344-346，`with self._shutdown_lock:` 止于 343）。

### `angelus.api.artifactManifest`

- 保护：`<artifact root>/manifest.json` 的读-改-写与文件落盘（`angelus/api/attachments.py:165-184` 上传；195-196 下载读取）。
- 锁内做文件 I/O（`path.write_bytes` 174、`manifest.write_text` 184）→ 阻塞 I/O 在临界区。
- 键归一化：`_manifest_lock(root)` 用 `root.resolve()`（44）。`borrow` 只建句柄；pin 由 `__enter__`（`angelus/lock_pool.py:245`）在守卫外获取互斥锁时加上。
- 与上一版的差别：guard 从本模块移进池内（`angelus.lockPool`），`_MANIFEST_LOCKS` 不再无界增长。

### `angelus.api.compactFrames`

- 生产者 `on_event`/`on_delta`（130-154）在 `angelus-compaction` 线程内 `put`；消费者为 HTTP 生成器 `frames.get()`（198）。
- 等待关系：请求线程 wait-for 压缩线程（`__end__` 哨兵 194）；无互斥锁嵌套。

## 子域

| 子目录 | 文档 | 摘要 |
|---|---|---|
| `angelus/modules/` | [modules/LOCK_RELATION.md](modules/LOCK_RELATION.md) | application / console / execution / mcp / swarm 五个并发密集子域，以及其余模块的状态守卫；该文件同时定义共享叶子写锁家族 `angelus.jsonStore.writer` 与 `angelus.toolRegistry`，也是跨子模块边的权威记录 |

## 跨子域关系

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.core.shutdown` | wait-for（锁外） | `angelus.mcp.service`（`close(timeout=5.0)`） | 关闭流程末尾，不持 shutdown 锁 | `angelus/core.py:317-328` | observed |
| `angelus.api.compactFrames` | wait-for | 压缩线程内触发的 `angelus.console.state` / 上下文锁 | 压缩线程调用 `session_service.compact`，其内部会取 Console 与上下文锁 | `angelus/api/compact.py:156-196` | inferred（未跟入 `compact()` 的完整调用链） |
| `angelus.api.artifactManifest` | acquire-while-held（重入或 `_acquire_restore` 路径） | `angelus.lockPool` | 已持有本锁后再次 `with`/`acquire` 会在 `_pin`（`angelus/lock_pool.py:158`）短暂取池守卫；`_acquire_restore` 在重新取得互斥锁后于 329 或 341 `_unpin` 取守卫 | `angelus/lock_pool.py:244-252,157-169,321-341` | observed（无环：守卫临界区内不等待、不取锁） |
| `angelus/modules/` 下的状态锁与池化锁（如 `angelus.admission.sessionExecutor`、`angelus.console.state`、`angelus.jsonStore.writer`） | acquire-while-held | `angelus.lockPool` | 两条路径：①持锁期间构造 `ConsoleState`（`angelus/modules/console_module/console_state.py:242` → 104）或 `TaskHistoryStore`（`angelus/modules/console_module/task_history.py:48`）会经 `SharedObjectPool.shared` 取守卫；②池化锁的重入与 `_acquire_restore` 经 `_pin`/`_unpin`（158、172、341）取守卫 | `angelus/lock_pool.py:158,172,341,414-422`；`angelus/modules/console_module/task_history.py:48`；`angelus/modules/console_module/console_state.py:242` | observed（守卫临界区内只有字典操作 → 无环；子文档实例记录见 [modules/LOCK_RELATION.md](modules/LOCK_RELATION.md)） |

## 风险 / 覆盖

- **锁池有界，但上界不是锁数量硬上界**（observed，本轮更正）：每个动态按 key 家族都用 `LockPool`（默认上限 256，`ANGELUS_LOCK_POOL_LIMIT` 可调；`angelus/lock_pool.py:54-80`）。被淘汰的只是 `pins == 0` 的空闲条目；`_prune`（194-209）在全部条目都被持有/等待时直接返回（206-207），所以「同一时刻活跃 key 数」仍是实际锁数量的下界来源，且该数量未知。
- **淘汰不破坏互斥**（observed，静态）：pin 在获取互斥锁之前加（157-169 的 167），在释放之后减（351-361 的 361）；句柄每次进入都重新解析条目（245、267）→ 不存在「同一 key 两把在用互斥锁」。本轮**未**运行并发压力测试验证该性质（`tests/test_lock_pool.py` 存在但本轮未执行，不记录运行结果）。
- **池守卫是叶子，但有一个契约依赖**：`SharedObjectPool.shared` 在守卫内调 `factory()`（420）——见 `angelus.lockPool` 小节的例外说明；给共享池新增 factory 时必须保持「只构造、不取锁、不等待」。
- `angelus.core.shutdown` 之外的关闭路径（`mcp_service.close`）内部锁关系见 [modules/LOCK_RELATION.md](modules/LOCK_RELATION.md)。
- **未加锁的实例方法替换（observed，proposed）**：`_tap_compaction_stream`（`angelus/modules/application_module/session_service.py:31-69`）在 64 用 `setattr` 替换 `linear.llm_handler.fetch_stream`，在 68-69 用 `if fetcher.fetch_stream is tee:` 守卫后 `del` 还原，全程不取任何锁；`compact()`（327-395）只用 338-341 的「有活动执行则拒绝」做互斥。本轮更正：还原处已有身份守卫（68），因此上一版「后还原者把前者的 tap 直接删掉」的机制**不成立**（还原者只会删除自己的 `tee`）；剩余缺口是「同一 Agent 上两次并发显式压缩时，后者的 `tee` 遮蔽前者的 `tee` → 前一次请求的 `on_delta` 从此收不到 delta」，且 `compact_context()` 并发改写同一 Agent 上下文仍未串行化。本轮**未**观察到该情况，也未测并发压缩；记录为潜在缺口，权威粒度记录属 [modules/application_module/LOCK_RELATION.md](modules/application_module/LOCK_RELATION.md)（`session_service.py` 不在其审计范围内）。建议方向：在 `linear` 上以互斥标志或引用计数串行化 `_tap_compaction_stream` 的进入/退出。

## 临界区与锁粒度

- 审计对象：本文件「本地清单」中 5 个 lock ID；静态阅读主仓 HEAD `608688c` 的源码（本轮按当前 HEAD 重新核定行号），未运行线程转储、压力测试或死锁复现。
- 行号来源：`angelus/core.py`、`angelus/api/attachments.py`、`angelus/api/compact.py`、`angelus/lock_pool.py`；跨文件引用一律带完整路径前缀。
- 「获取点」列出该 ID 的全部获取行；「临界区跨度」= 最外层获取点到对应释放点（`with` 块末行，或显式置位/释放语句），按源码缩进判定（observed）。
- 粒度基准：**紧凑** = 块内仅内存字段读写，无 I/O、无等待；**偏大** = 块内有可移出的读操作或 CPU 重活；**含阻塞风险** = 块内有文件/SQLite/网络/子进程 I/O 或等待。评估为静态判断，不含耗时、吞吐或并发度测量。
- 本节只做粒度分析：上文清单、跨子域关系、顺序约束与风险结论一律保留，不作改写；本节新发现的事实单列为 `observed`，并在文末汇总。

### 粒度总表

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.lockPool` | 池登记表 `LockPool._entries`（121）+ 各 `_Entry.pins`（96）+ `_evicted`（122）；`SharedObjectPool._entries`（398） | `LockPool` 136, 141, 158, 172, 184；`SharedObjectPool` 414, 426, 431 | 136-137, 141-142, 158-169, 172-180, 184-192, 414-422, 426-427, 431-433 | 无 I/O、无等待（守卫内只有 `OrderedDict`/`dict` 操作）；例外：414-422 在守卫内调 `factory()`（420），两个 factory 均为纯构造 | 紧凑（叶子） | observed |
| `angelus.core.shutdown` | `_sigint_received`、`_sigint_attempts`、`_shutdown_reported`、`_shutdown_complete` | 274, 293, 309, 330 | 274-283, 293-302, 309-316, 330-331 | 有：stderr 写 + flush；持锁调 force-stop（内含 attempt 的 `_lifecycle_lock`/`_lock`、SQLite 写、manifest 写、资源关闭回调） | 含阻塞风险 | observed |
| `angelus.core.signalDrain` | 非互斥：`_signal_loop_stop`（Event）与 `_signal_loop`（daemon 线程） | 无锁获取（Event 操作 257 `clear`、344 `set`、372 `wait(0.05)`；线程 258-263） | 无锁区间（等待区间 372） | 不持锁；372 的 `wait(0.05)` 有界，346 的 `join(timeout=1)` 在 `_shutdown_lock` 之外 | 不适用（无锁） | observed |
| `angelus.api.artifactManifest` | `manifest.json` 的读-改-写内容（`angelus/api/attachments.py:164,166,184`）+ 池内该 root 的条目 | 165, 195 | 165-184, 195-196 | 有：manifest 读（166 → 141-148 的 `read_text`）、20 MiB 级 `write_bytes`（174）、manifest 非原子 `write_text`（184）；195-196 只读 manifest | 含阻塞风险（偏大） | observed |
| `angelus.api.compactFrames` | 非互斥：无界 `queue.Queue` 的帧 + 压缩线程私有 `_AbstractText`/`summary`/`progress` | 无锁获取（`put` 143, 148, 168, 187, 194；`get` 198；线程 196） | 无用户态临界区 | 不持锁；198 的 `frames.get()` 无 timeout 阻塞响应线程 | 紧凑（无锁） | observed |

### `angelus.lockPool`（粒度补充）

- 受保护状态（字段）：见上表；另有 `limit`（124-127）与 `evicted`（129-132）只读属性读 `_limit`/`_evicted`，**不**取守卫（observed）。
- 获取点与跨度：见上表；`_prune`（194-209）自身不取守卫，由 `_pin`（168）、`_unpin`（180）、`_resolve`（189）在守卫内调用（源码注释 199）。
- 锁内 I/O 或阻塞：无。守卫内最重的是 `_prune` 的一次 `OrderedDict` 线性扫描（201-205），复杂度随条目数线性增长（默认受 `_limit` 约束；全部 pinned 时可超）。
- 异常与取消：`_pin`/`_unpin`/`_resolve` 都是 `with self._guard:`；`__enter__`（244-252）与 `acquire`（257-277）在互斥锁获取失败或抛错时用 `except BaseException` 补偿 `_unpin`（248-250、270-272），`acquire` 在 `blocking`/`timeout` 未取到锁时也 `_unpin`（273-275），保证 pin 计数不泄漏；`_release_save`（302-319）与 `_acquire_restore`（321-341）在 `finally` 里 `_unpin`（329、341）。本轮**未**做故障注入验证这些补偿路径。
- 粒度评估：**紧凑（叶子）**。唯一需要持续关注的是 `SharedObjectPool.shared` 的 factory 契约。
- 建议（proposed，只建议不改码）：①把 `SharedObjectPool.shared` 的 `factory()` 调用移到守卫外（配合双重检查），使叶子性不依赖调用方自律；②给 `current_lock()`（283-296）改名或加显式参数，避免后续代码把它当作可持有的锁（它会创建可淘汰条目）。

### `angelus.core.shutdown`

- 受保护状态（字段）：`_sigint_received`（`angelus/core.py:236`）、`_sigint_attempts`（234）、`_shutdown_reported`（238）、`_shutdown_complete`（239）；源码注释（231）说明其目的是「首个 Ctrl+C 接收与有序 host 关闭串行」。
- 获取点：274（`receive_sigint`）、293 与 309（`shutdown` 的两段）、330（`shutdown` 末尾置 `_shutdown_complete`）。
- 临界区跨度：274-283、293-302、309-316、330-331。
- 锁内 I/O 或阻塞：
  - 298-307（`_apply_sigint_force_stop`）：`print(..., file=sys.stderr, flush=True)`；307 `self.sigint.request_force_stop_all(reason="sigint")` 遍历活 attempt 调 `attempt.request_stop(force=True)`（`angelus/modules/execution_module/sigint_supervisor.py:52-63`）→ 取 `angelus.exec.attempt` 家族的 `_lifecycle_lock`（`angelus/modules/execution_module/execution_attempt.py:359`）再取 `_lock`（360）；块内 366 `controller.request_stop`（controller 锁见 `llmfetcher/execution/control.py:94`）与 368 `self.snapshot()`（383 的 `_lock` 重入）；出 `_lock` 后 370 `journal.append`（SQLite `BEGIN IMMEDIATE`/`synchronous=FULL`，`angelus/modules/execution_module/trace_store.py:79,83-84,199`）与 371 `_write_manifest`（文件写，其内 513 取 `angelus.exec.manifest`，见 [modules/execution_module/LOCK_RELATION.md](modules/execution_module/LOCK_RELATION.md)）；`_reject_pending_approvals` 在 374 执行（两个锁都已释放）；force canceller 回调在 controller 锁外、但在 `_lifecycle_lock` 与 `_shutdown_lock` 内执行（`llmfetcher/execution/control.py:109-114`）→ 关闭 provider 流/子进程（inferred，依据 `llmfetcher/execution/control.py:107-108` 的注释）。
  - 293-302：`host_shutdown` 分支在 301 做同样的 `request_force_stop_all`；296 的 `time.monotonic()` 不阻塞。
  - 309-316：`print(...)`（311-315）→ stderr I/O。
  - 330-331：仅一次赋值。
- 锁外重活（observed，与上文一致）：303 `wait_for_stop_all`（每次 `attempt.wait(5.0)` + `mark_interrupted`）、317-319 `_signal_loop_stop.set()` + `join(timeout=1)`、320 `restore()`、322 `mcp_service.close(timeout=5.0)`、332 的 print。因此上文「未观察到持 shutdown 锁等待子线程」的结论仍然成立。
- 异常与取消：四段都是 `with`；321-336 的 try/except/finally 保证 322 抛错后仍执行 330-331。
- 嵌套获取（本节 observed，行号本轮重新核定）：`core.shutdown → angelus.exec.attempt`（283/301 → `angelus/modules/execution_module/execution_attempt.py:359-360`）；`core.shutdown → llmfetcher.execution.control`（同路径 366）；`core.shutdown → angelus.exec.manifest`（同路径 371 → 513）。次数与活 attempt 数量线性相关（运行时数量未测量）。
- 粒度评估：**含阻塞风险**。两段长临界区（274-283、293-302）各含一次「遍历所有活 attempt 的 force-stop」，309-316 还含一次 stderr print；真正需要串行保护的只有状态字段的「检查-置位」与 `_sigint_attempts` 的快照写入。
- 建议（proposed，只建议不改码）：
  1. 低风险子集：把 278-282 的 `print` 移出临界区——拆成两段，274-277 完成「检查 + 置 `_sigint_received`」，释放后打印，再用第二个短临界区只包 283。等价性理由：stderr 打印不参与任何不变量；「首个 SIGINT 生效」的语义只依赖 276-277 的原子检查-置位。风险：若 `shutdown()`（297-298）恰落在「received 已置位、attempts 尚未写入」的窗口，会读到空元组而跳过等待 → 需要在这两段之间加 ready 标志，或保持 attempts 写入与 received 置位在同一临界区（那么移出的收益只剩 print）。推荐先只移 print，并加 ready 标志。
  2. 增强方案：把 `request_force_stop_all`（283、301）整体移到锁外，锁内只留状态字段。代价是「谁先请求停」不再由本锁决定，283 与 301 两条分支可能各请求一次 stop（`attempt.request_stop` 自身幂等：非活动态在 `angelus/modules/execution_module/execution_attempt.py:361-362` 直接返回快照），但 `_sigint_attempts` 与 `attempts` 快照的一致性需要显式设计（把原子置位的胜者作为唯一请求方）。风险中等，需 `receive_sigint` 与 `shutdown` 并发的测试后再实施。
  3. 不建议改动 330-331（已是最小块）。

### `angelus.core.signalDrain`

- 受保护状态：非互斥。`_signal_loop_stop`（`angelus/core.py:228`，`threading.Event`）与 `_signal_loop`（230，daemon 线程 `angelus-signal-drain`）。
- 获取点：无锁获取。Event 操作：250（`clear`）、317（`set`）、345（`wait(0.05)`）；线程创建与启动 251、256。
- 临界区跨度：无（无锁持有区间）；等待区间 345。
- 锁内 I/O 或阻塞：不持锁。345 的 `wait(0.05)` 是有界等待；319 的 `join(timeout=1)` 在 `_shutdown_lock` 之外，且 317 已置位，通常快返回（最坏 1 秒上界）。
- 异常与取消：线程体（364-373）无 try/finally，只检查 Event。启动处 256 的 `if self._signal_loop is not None and self._signal_loop.is_alive(): return` 不在任何锁内 → 并发调用 `start_signal_drain` 仍可能创建两条排空线程（inferred；注释 249-253 要求宿主在进入信号所有权循环前调用一次，实际风险低）。
- 嵌套获取（**R6-3 更正**）：排空线程内 `drain_signals()`（265-279）在 `angelus.core.shutdown` 锁内 `sigint.take_pending()`（`sigint_supervisor.py:41-50`，只是 `Event` 的 `is_set`/`clear`）后调 `_apply_sigint_force_stop()`（292-307）→ `request_force_stop_all(reason="sigint")` → `angelus.exec.attempt` + SQLite 写。本家族**不取任何锁**（`receive_sigint()` 281-290 只 `note_sigint()` 的一次 `Event.set()`，`sigint_supervisor.py:37-39`），故不是嵌套；但该线程每轮（0.05s）都会触达其它锁家族。
- 粒度评估：**不适用（无锁）**。所有等待都有界。
- 建议（proposed，只建议不改码）：把 255-263 的「检查-创建-启动」纳入已有的进程级 `_shutdown_lock`（或一把独立小锁），消除并发双线程窗口。等价性理由：正常路径只由宿主在启动时调用一次，加锁不改变行为；`shutdown()` 不会反向调用 `start_signal_drain`，不引入环。风险：`shutdown()` 在 317-329 持锁期间若宿主再调 `start_signal_drain`，会短暂阻塞（可接受）。

### `angelus.api.artifactManifest`

- 受保护状态（字段）：`project_path/attachments/manifest.json` 的读-改-写内容（`angelus/api/attachments.py:164` 路径、166 读、184 写）；`_MANIFEST_LOCKS`（30）是 `LockPool` 实例，键为 `root.resolve()`（44）。
- 获取点：165、195。`_manifest_lock(root)` 本身（33-44）只 `borrow` 一个句柄（44），不加 pin、不取互斥锁（`angelus/lock_pool.py:144-155`）。
- 临界区跨度：165-184（上传）、195-196（下载读 manifest）。
- 锁内 I/O 或阻塞：
  - 165-184：`_read_manifest`（166 → 141-148：142 的 `exists()`、145 的 `read_text`）、168 的 `is_file()`、171 的 `directory.mkdir`、174 的 `write_bytes(data)`（上限 20 MiB，`_MAX_FILE_BYTES` 见 20）、184 的 `manifest.write_text`（非原子：先截断再写）。
  - 195-196：`_read_manifest`（196 → 145 的 `read_text`）。
  - 池守卫不在此列：pin 的守卫临界区在 `angelus/lock_pool.py:158-169`，与 165-184 / 195-196 不重叠。
- 异常与取消：均为 `with`；169 的提前 `return` 也会释放。184 失败会留下「artifact 文件已写、manifest 未更新」的中间态（重传幂等：173 用 `path.exists()` 跳过写）；进程在 184 中途崩溃会留下截断 JSON，`_read_manifest` 捕获 `JSONDecodeError`（146-147）返回 `{}`，于是已登记的 artifact 全部不可见（代码路径 observed；未运行复现）。
- 嵌套获取：块内无其它 Angelus 锁获取。句柄的 `_pin`/`_unpin` 会短暂触碰 `angelus.lockPool`（`angelus/lock_pool.py:158,172`）——重入时确实在持本锁的情况下取守卫，构成上文跨子域表记录的那条边（observed，无环）。`_artifact_root`（116-128）内的 `workspaces.get`（118）与 `mkdir`（127）都在锁外。
- 粒度评估：**含阻塞风险（偏大）**。键是 `root.resolve()`，同一 project 下的上传与下载 manifest 串行；块内含 20 MiB 级文件写与两次 manifest I/O，且写 manifest 非原子。
- 建议（proposed，只建议不改码）：
  1. 把 170-174 的 artifact 字节落盘移出临界区，锁内只保留 manifest 读-改-写。等价性理由：`artifact_id` 是内容 sha256（161-162），文件路径 `root/artifact_id/logical_name` 由内容与净化后的文件名决定；下载侧必须先读到 manifest（195-196）才能定位文件（197），所以「先落盘、后登记」不会暴露半成品。风险：并发上传同一 `(artifact_id, logical_name)` 时两线程都看到 `not path.exists()`（173）→ 同路径并发写；必须配合「写临时文件 + `os.replace`」原子发布。
  2. 把 184 的 `manifest.write_text` 改为「同目录写临时文件 + `os.replace`」，仍在锁内。等价性理由：`os.replace` 在同文件系统为原子替换，195-196 的读者只会看到旧或新的完整 JSON。风险：Windows 上目标文件正被读取时 `os.replace` 会失败 → 需要保留重试或维持现状。
  3. 不建议去掉 195-196 的读锁：读侧一旦读到截断 JSON 会返回 `{}`（146-147），把「暂时不可见」判成「不存在」（198-199 的 404）。

### `angelus.api.compactFrames`

- 受保护状态：非互斥。`frames`（`angelus/api/compact.py:122`，**无界** `queue.Queue`）承载的帧 dict；另有只由压缩线程触碰的闭包状态 `summary`（123）、`progress`（127）、`live`（128）。
- 获取点：无锁获取。队列操作：`put` 于 143、148、168、187、194；`get` 于 198；压缩线程创建与启动 196。
- 临界区跨度：无用户态临界区（`Queue` 内部锁只在单次 `put`/`get` 内持有，不跨越用户代码）。
- 锁内 I/O 或阻塞：不持锁。**消费者阻塞**点是 198 的 `frames.get()`（无 timeout），它占用 HTTP 流式响应线程直到收到帧；生产者 `put` 不阻塞（队列无界，122）。线程边界：生产者是 daemon 线程 `angelus-compaction`（196），消费者是 120 的 `generate()` 生成器；以 `__end__` 帧（194、199-200）作为唯一终止信号。
- 异常与取消：`run()`（156-194）用 `except Exception`（186-192）把失败变成 `error` 帧，`finally`（193-194）保证任何路径都投递 `__end__`；客户端断开时生成器被关闭，压缩线程跑到结束为止（daemon、不 join）→ 无锁问题，但存在「响应已断、压缩仍在跑」的生命周期缺口（observed，静态）。
- 嵌套获取：生产者侧 `on_event`/`on_delta` 由 `core.session_service.compact(...)`（158-160）在压缩线程内回调；回调体只做 `frames.put` 与非阻塞字符串处理（`angelus/api/compact.py:69-104`）。`on_delta` 的投递机制（本轮补核，observed）：`SessionService.compact`（`angelus/modules/application_module/session_service.py:327-395`）在 382 用 `_tap_compaction_stream(linear, on_delta)`（同文件 31-69）把 `linear.llm_handler.fetch_stream` **临时替换**成 `tee`（64 的 `setattr`，68-69 守卫后 `del` 恢复），`tee`（50-59）在转出每个 chunk 前同步调 `on_delta`（55）；因此触发点仍在 llmfetcher 压缩流的消费循环内（`llmfetcher/context_handlers/linear/handler.py:635-649`，该循环内未见取锁，observed 且仅限该区间），更外层是否持上下文锁未逐行核对 → unresolved。`compact()` 自身（327-395）不取任何 Angelus 状态锁，只做 338-341 的「有活动执行则拒绝」状态检查（其中 `execution.snapshot()` 会走 `angelus.admission.sessionExecutor` 与 `angelus.exec.attempt` 的读路径，observed）。上文跨子域表中「`compactFrames` → `angelus.console.state` / 上下文锁（inferred）」保持不变。
- 粒度评估：**紧凑（无锁）**。唯一可评的是阻塞边界：198 的无超时等待把「压缩线程是否还活着」与「HTTP 流线程是否释放」绑在一起。
- 建议（proposed，只建议不改码）：
  1. 给 198 的 `frames.get()` 加 timeout（例如 10-15 秒），超时后 yield 一个心跳帧再继续等待，而不是直接失败。等价性理由：正常路径压缩会先发 `started` 帧（143），帧间隔远小于超时；心跳不改变 `stage` 语义（客户端按 `_STAGE_FRAMES` 与 `delta`/`done` 处理）。风险：纯思考型长响应可能长时间无 delta → 必须用心跳而非错误帧，否则把「慢」判成「失败」。
  2. 若要补 193 的生命周期缺口：保存压缩线程句柄并在生成器收到关闭信号时调 `controller.request_stop(...)` 让模型调用收尾；这属生命周期改造而非锁粒度问题，本轮不实施。

### 本节新增的 observed 事实（供汇总，不改写上文任何条目）

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.core.shutdown` | acquire-while-held | `angelus.exec.attempt` | 307（`_apply_sigint_force_stop`，可由 drain 线程或 `shutdown()` 触发）与 328（`host_shutdown` 分支）持 shutdown 锁调用 `sigint.request_force_stop_all` | `angelus/core.py:307,328` → `angelus/modules/execution_module/sigint_supervisor.py:52-63` → `angelus/modules/execution_module/execution_attempt.py:365,366` | observed |
| `angelus.core.shutdown` | acquire-while-held | `llmfetcher.execution.control` | 同上路径内 `controller.request_stop`（`execution_attempt.py:366` 的 `_lock` 内调用附近）；其 canceller 回调在 shutdown 锁内执行 | `angelus/modules/execution_module/execution_attempt.py:366` → `llmfetcher/execution/control.py:94,109-114` | observed（canceller 为阻塞 I/O：inferred） |
| `angelus.core.shutdown` | acquire-while-held | `angelus.exec.manifest` | 同上路径内 `_write_manifest`（377 → 584 的 `manifest_lock`） | `angelus/modules/execution_module/execution_attempt.py:377,584` | observed（权威记录见 [modules/execution_module/LOCK_RELATION.md](modules/execution_module/LOCK_RELATION.md)） |
| `angelus.api.artifactManifest` | acquire-while-held（重入/恢复路径） | `angelus.lockPool` | 重入时 `_pin`（158）与 `_acquire_restore` 后的 `_unpin`（329、341）在持互斥锁情况下取池守卫 | `angelus/lock_pool.py:244-252,157-169,321-341` | observed（守卫为叶子，无环） |
| `angelus.api.artifactManifest` | （无其它嵌套） | — | 165-184、195-196 两段互不嵌套，锁内无其它 Angelus 锁获取 | `angelus/api/attachments.py:165-184,195-196` | observed |
