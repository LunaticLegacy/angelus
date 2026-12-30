# plugins/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`plugins/` 下的进程内插件代码（`blue-whale` 只有 CSS，无同步原语；`angelus`、`token-burner`、`angelus-control-plane-ui-v0.2.2` 为前端资源）。
- 状态 **updated**（本轮重写 `deepseek-balance` 与 `async-task` 的临界区与「锁内 I/O」结论，并重核全部行号）。
- 证据基线：工作树 HEAD `2d7a8ca` + 未提交改动。本轮逐行重读并重新核定行号：`plugins/deepseek-balance/main.py`（`BalanceService` 重写）、`plugins/async-task/main.py`（`cancel` / `interrupt` 改动）；其余插件文件本轮未改动（`observed`，`git diff --stat` 只列这两个文件）。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；不含耗时、实例数或竞争频率测量，不声明死锁自由。
- 版本库状态（`observed`）：**本文档不会进入版本库**。仓库 `.gitignore:73` 的 `/plugins/*` 命中本文件；`.gitignore:74-95` 的否定规则只豁免 `plugins/INDEX.md` 与 9 个被捆绑进仓库的插件子目录（`angelus`、`angelus-control-plane-ui-v0.2.2`、`demo-hello`、`example-tool`、`async-task`、`pofp-ctf`、`gzctf`、`token-burner`、`deepseek-balance`），没有任何一条覆盖本文件。因此本文档是**本地审计产物**：可随工作树流传，但不会被提交；本次未修改 `.gitignore`。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `plugins.asyncTask.registry` | `plugins/async-task/main.py:262`、`629` | RLock（两个对象，分别属于存储层与运行器） | 每插件实例 | 插件进程生命周期 | observed |
| `plugins.asyncTask.workers` | `plugins/async-task/main.py:627,628,632,633,642-647,1197,1210,1222` | `queue.Queue` + Event 字典 + Event + worker/读流 `Thread`（worker 数 = 设置 `max_workers`，`_int_setting` 范围 1-16、默认 2，见 `plugins/async-task/main.py:1917`；每任务再起 1-2 个读流线程） | 每插件实例；每任务一个 cancel Event（723、809、1149） | 任务生命周期；`join` 有界 | observed |
| `plugins.deepseekBalance.state` | `plugins/deepseek-balance/main.py:171` + `_cache_changed = Condition(self._lock)`（175） | RLock + Condition（同一把锁的两种用法，共用一个 ID） | 每插件实例 | 插件进程生命周期 | observed |
| `plugins.deepseekBalance.keyFile`（**本轮新增**） | `plugins/deepseek-balance/main.py:183`（`self._key_lock = threading.Lock()`） | Lock（非可重入；覆盖密钥文件的落盘，并套在 `deepseekBalance.state` 外面） | 每插件实例 | 插件进程生命周期 | observed |

## 本轮变更摘要（相对上一版文档）

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| `deepseek-balance`：HTTP 查询移出 `self._lock`（改为「锁内认领 → 锁外 `query_deepseek` → 锁内发布」的三段式，用 `_in_flight` + `Condition` 做单飞） | 上一版「`balance()` 整个方法体在锁内、单次持锁最长 ≈10s（`TIMEOUT_SECONDS`）」的结论**失效**；`plugins.deepseekBalance.state` 由「粗/含阻塞」变为「紧凑」 | `plugins/deepseek-balance/main.py:217-286` |
| `deepseek-balance`：密钥文件写（`store.save` 的 `fsync` + `os.replace` + `chmod`、`store.clear` 的 `unlink`）移出 `self._lock`，改由新的叶子锁 `_key_lock`（183）保护，锁内只做内存发布 | 上一版「`save_key` / `clear_key` 在 `self._lock` 内做 fsync 与 `unlink`」的结论**失效**；新增 lock ID `plugins.deepseekBalance.keyFile`，并新增同插件内嵌套 `keyFile → state`（196→198、207→209） | `plugins/deepseek-balance/main.py:183,191-215` |
| `async-task`：`cancel()` 的 `_signal_terminate`（838，Windows `taskkill` ≤2s）、`interrupt()` 的 `_write_fd`（1005，`select` 预算 1.0s）与 `os.killpg`（1026）全部移到 `TaskService._lock` 之外 | 上一版「最坏持锁约 2s（taskkill）」的结论**失效**；服务锁内只剩下插件自有 SQLite 调用 | `plugins/async-task/main.py:798-838,955-1026` |
| `async-task` 行号整体漂移（`cancel` +8 行、`interrupt` 之后累计 +28 行）：`shutdown` 的锁块由 1055/1065 变为 1083/1093，`_run` 的锁块由 1120/1158/1268 变为 1148/1186/1296，`_signal_terminate` 的 `taskkill` 由 1506-1512 变为 1534-1540 | 全部获取点、跨度与调用点重核 | `plugins/async-task/main.py:798-838,955-1026,1083-1103,1148-1299,1534-1540` |
| 上一版的 proposed（把 `_write_fd` / `_signal_terminate` 移出临界区）**已实现** | 该项由 proposed 转为 observed；新的 proposed 见下文 | `plugins/async-task/main.py:832-838,994-1005` |

## 各家族细节

### `plugins.asyncTask.registry`

- 同一 ID 覆盖**两个不同的 `threading.RLock` 对象**：存储侧 `_TaskStore._lock`（`plugins/async-task/main.py:262`）与服务侧 `TaskService._lock`（`plugins/async-task/main.py:629`）；两者都可重入，但彼此独立。
- 锁内是否执行子进程等待：**已逐行核对（observed，本轮复核）** —— 存储侧 `_TaskStore` 的 11 处临界区（279、333、379、415、432、449、473、491、514、551、587）只做 SQLite 连接 + 单条语句 + `commit()`，无 `subprocess`；服务侧曾经有的两处**本轮已移出**：`cancel()` 的 `_signal_terminate`（838）与 `interrupt()` 的 `_write_fd`（1005）现在都在锁外（源码注释 832-836、994-997 明确该意图）。
- 已发现**同族内嵌套**（`observed`，静态）：服务锁在外、存储锁在内 ——
  - `cancel()` 持服务锁（798-831）期间调 `self._store.get`（799、814、825）、`cancel_if_queued`（811）、`request_cancel`（822）；第二个短块 839-840 内 `self._store.get`（840）；
  - `interrupt()` 持服务锁（955-993）期间调 `self._store.get`（956）；
  - `_run()` 持服务锁（1148-1157）期间调 `cancel_if_queued`（1151）、`mark_running`（1154）、`get`（1157）；`1186-1190` 期间调 `set_pid`（1190）。
- 反向路径未发现（`_TaskStore` 不回调 `TaskService`，静态扫描全文件）→ 该方向无环；但嵌套会把存储侧的 `timeout=5.0` / `busy_timeout=5000`（`plugins/async-task/main.py:272,274`）等待叠加到服务锁的持有时间上（`observed` 结构 / `inferred` 时长）。
- `submit()` 保持两把锁不重叠：存储锁内建任务（712 `self._store.create`）→ 释放 → 服务锁内登记 cancel Event（722-723）→ 锁外 `_queue.put`（724）。
- 存储侧事务形态：`connection.isolation_level` 未改写，全部为「单语句隐式事务 + `commit()`」，未使用显式 `BEGIN IMMEDIATE`（`observed`，全文件无 `BEGIN`）；跨进程串行只靠 `timeout=5.0` 与 `PRAGMA busy_timeout = 5000`（272-274）。
- `shutdown()`（1080-1104）的分段结构未变：锁内快照（1083-1085）→ 锁外置位事件与 `_signal_terminate`（1086-1089）→ 锁外 `worker.join`（1091-1092）→ 锁内复查存活进程（1093-1098）→ 锁外 `_signal_kill`（1100）与第二次 `join`（1102-1103）。

### `plugins.asyncTask.workers`

- `_queue`（627）单队列 + `_workers` 列表（628）+ `_shutdown` Event（633）+ worker 线程（642-647 构造与启动）与读流线程（1197 PTY / 1210 stdout / 1222 stderr）；每任务 `cancel Event`（723 在 `submit`、809 在 `cancel`、1149 在 `_run`）。
- worker 数量来自插件设置 `max_workers`（`plugins/async-task/manifest.json` 的 `settings_schema` 默认 2、范围 1-16；读取处 `plugins/async-task/main.py:1917` 的 `_int_setting(runtime, "max_workers", 2, 1, 16)`）；上一版文档写的「Thread ×4」是笔误，实际数量由设置决定（observed）。
- 等待（全部在 RLock 之外，`observed`）：`worker.join(timeout=…)`（1092、1103）、`stdout_reader.join(timeout=5.0)`（1253）、`stderr_reader.join(timeout=5.0)`（1255）、异常路径 `join(timeout=2.0)`（1282、1284）→ 有界 join。
- `_terminate_and_wait`（1589-1611）的调用点全部在服务锁外：1194、1244、1248、1280；其内部的 `_signal_terminate`（1601）、`_signal_kill`（1607）与 `process.wait(timeout=2.0)`（1609）同样在锁外。
- POSIX PTY 分支：`_spawn_pty`（1349-1400）用 `fcntl.ioctl`（1371）+ `termios.TIOCSWINSZ`（1373）+ `struct.pack`（1374）设置窗口大小；Windows 下 `fcntl is None`（38）→ 1366-1367 直接抛错，走无 PTY 分支。读流线程 `daemon=True`（1197、1210、1222 三处构造 + 1234/1236 的 `start()`）；排空函数 `_drain_stream` 在 1435、`_drain_pty` 在 1477。
- worker 主循环 `_worker_loop`（1129-1140）只做 `queue.get(timeout=0.2)`（1133）与 `_run`（1138），**不持任何插件 RLock**；因此 `_queue` 的阻塞不会与任何临界区互锁（`observed`）。

### `plugins.deepseekBalance.state`

- 同一 ID 覆盖 `self._lock`（`plugins/deepseek-balance/main.py:171`）与建在它上面的 `self._cache_changed = threading.Condition(self._lock)`（175）——`with self._cache_changed:` 取的就是这把 RLock（获取点 198、209、224、253、284）。
- 受保护状态（`observed`）：`_key`（170 从磁盘载入，199、210 改写）、`_in_flight`（176）、`_cache_generation`（179）、余额缓存 `_last_data` / `_last_at` / `_last_utc`（184-186）。
- **锁内无 I/O（本轮更正）**：HTTP 请求在 `query_deepseek(key)`（250），位于 224-244 的 `with self._lock:` 块**之外**；响应的 `json.loads`（159）与 `parse_balance`（162）也都在锁外。锁块内只剩字典/标量读写与 `notify_all`（256、286）。
- 条件等待（`observed`）：238 `self._cache_changed.wait(timeout=IN_FLIGHT_WAIT_SECONDS)`——`Condition.wait` 期间**释放** `_lock`；预算 `IN_FLIGHT_WAIT_SECONDS = TIMEOUT_SECONDS + 5.0 = 15.0`（31，`TIMEOUT_SECONDS = 10` 见 27）。`waited` 标志（222、233、239）保证每个调用最多等一次，之后自己发起请求。
- 单飞与代际不变量（`observed`）：认领在 241-243（取 `key` 与 `generation`、`_in_flight += 1`）；发布在 265-281——若 `_cache_generation != generation`（265，说明请求在飞期间 key 被轮换或有更新的结果落地），不覆盖缓存，只回报本次取到的数据（269-273）。
- 缓存早退：`not force and self._last_data is not None and now - self._last_at < CACHE_TTL_SECONDS`（228，`CACHE_TTL_SECONDS = 25` 见 28）。
- 粒度评估：**紧凑**（本轮由「粗：阻塞网络 I/O 最长约 10s」降级）。

### `plugins.deepseekBalance.keyFile`（本轮新增）

- 定义：`self._key_lock = threading.Lock()`（`plugins/deepseek-balance/main.py:183`）。源码注释（180-182）称它为「Leaf lock」，并说明「从不在 HTTP 期间持有，且只在 `self._lock` **之前**取」。半句属实、半句需澄清：它在 196 与 207 被取，随后**在持它的情况下**进入 `with self._cache_changed:`（198、209）→ 因此它在本方法内是**最外层**锁，而不是「被嵌套在别的锁里」的叶子；该措辞与此处实际形态不一致（`observed`，建议改注释，行为上无问题）。
- 保护内容（`observed`）：
  - 「密钥文件落盘 + 内存 `_key` 发布」的相对顺序：`save_key`（191-204）在锁内 `self.store.save(key)`（197）→ 再在 `_cache_changed` 内改写 `_key` / 清缓存 / 递增 `_cache_generation` / `notify_all`（199-204）；`clear_key`（206-215）同形（208 → 210-215）。
  - 这把锁把 `LocalKeyStore.save`（74-94）的并发写串行化：临时文件（80）、`os.fsync`（86）、`os.replace`（87）、`chmod 0600`（89）。
- 锁内 I/O（`observed`）：**有**——`os.fsync`（86）、`os.replace`（87）、`chmod`（89）、`unlink`（97）；无网络（HTTP 在 `deepseekBalance.state` 之外，且本锁与 HTTP 无交集）。
- 粒度评估：**「按设计偏大」**（锁即密钥文件的落盘边界）。可用性上的影响范围有限：只有 `save_key` / `clear_key` 与彼此竞争，`balance()` 从不取本锁（静态全文件）。
- 嵌套（`observed`）：`plugins.deepseekBalance.keyFile → plugins.deepseekBalance.state`，方向固定（196→198、207→209）；反向不存在（`balance()` 全程不取 `_key_lock`）。即这对锁之间只有一个方向的边，不构成环；这只是对本文件的静态观察，不构成「本插件无死锁」的结论。

## 跨边界关系

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `plugins.*` | 无共享锁 | `angelus.*` | 插件线程只持自有锁；宿主通过 `plugin_manager` 调面板（不传递锁对象） | `plugins/async-task/main.py:627-647`；`angelus/modules/plugin_module/manager.py:505-551` | observed（无共享对象）；unresolved（插件回调宿主时的线程） |
| 插件面板动作 | （宿主不持锁调用 handler） | 插件自有锁 | `invoke_panel`（505）在 542 调 `action.handler(request)` 时**不持** `pluginManager` 的 `_lock`：`_bump()` 在动作返回之后才调用（550），其加锁在 191-194（193 取锁、194 自增） | `angelus/modules/plugin_module/manager.py:505,542,550,191-194` | observed |
| 宿主工作线程占用 | （不嵌套锁） | `plugins.deepseekBalance.*` | HTTP 入口 `invoke_plugin_panel` 是同步 `def`（`angelus/api/plugins.py:216`，调用在 240），故推断在 FastAPI 线程池线程上执行（`inferred`）；插件侧 HTTP 最长 `TIMEOUT_SECONDS = 10`（27）**不持任何插件锁**，但占住一个宿主工作线程 | `angelus/api/plugins.py:216,240`；`plugins/deepseek-balance/main.py:27,250` | inferred |

## 风险 / 覆盖

- 插件锁为进程内锁；`async-task` 写自己的 SQLite（`timeout=5.0`，`plugins/async-task/main.py:272`），与宿主数据库无交集（observed）。
- `plugins/angelus`、`token-burner`、`angelus-control-plane-ui-v0.2.2`、`blue-whale`、`demo-hello`、`example-tool`、`gzctf`、`pofp-ctf` 中未发现线程同步原语（扫描覆盖 Python 与前端 JS）。
- 宿主工作线程占用（`inferred`）：`balance()` 的单次 HTTP 可达 10s（27），现在**不再**持 `deepseekBalance.state`，但仍占住一个 FastAPI 线程池线程；同一插件的其它调用不会被它阻塞（会走 233-238 的等待，或在 `waited` 后自行发起请求）。
- `plugins.asyncTask.registry` 服务锁内仍做插件自有 SQLite 调用（每次 `connect` 的 `timeout=5.0` + `busy_timeout=5000`）：`cancel()` 的 798-831 块内最多 3 次（799/811/814 或 799/822/825），`interrupt()` 的 955-993 块内 1 次（956）。若这些等待真被触发，服务锁的理论上界是「次数 × 5s」（`inferred`，依 272-274 的配置推导，未测量）。
- `deepseekBalance.keyFile` 的注释措辞与实现不一致（称 leaf、实际是最外层锁）：仅文档性问题，见该家族小节。

## 临界区与锁粒度

本节把「临界区里到底做了什么」写清楚：粒度评估基于静态阅读的临界区跨度与其中的 I/O / 等待类型，不代表运行时测量。跨度按源码缩进判定（`with` 行到同缩进的下一行之前）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `plugins.asyncTask.registry` | 两个对象：`_TaskStore._lock`（262）保护插件私有 `tasks.sqlite3` 任务表；`TaskService._lock`（629）保护运行器内存表 `_active`（630）/ `_pty_fds`（631）/ `_cancel_events`（632） | 存储侧 279、333、379、415、432、449、473、491、514、551、587；服务侧 722、798、839、897、907、955、1083、1093、1148、1186、1296 | 存储侧 279-314、333-346、379-398、415-420、432-437、449-464、473-479、491-506、514-525、551-579、587-601；服务侧 722-723、798-831、839-840、897-898、907-908、955-993、1083-1085、1093-1098、1148-1157、1186-1190、1296-1299 | 有，只剩插件自有 SQLite：存储侧每块一次 `connect`（272-274）+ 单条语句 + `commit()`；服务侧 798-831 / 955-993 在锁内各做 2-3 次 `_store` 调用。**不再有**子进程等待（`taskkill` 已移出到 838，定义在 1534-1540）与描述符等待（`_write_fd` 已移出到 1005，`select` 在 1061，预算 1.0s 见 62） | 偏粗（受 SQLite `busy_timeout` 约束），锁内无子进程/描述符等待；且锁内仍嵌套取同族另一把 RLock | observed |
| `plugins.asyncTask.workers` | `_queue`（无界 `queue.Queue`，627）、`_workers`（628）、`_shutdown` Event（633）、每任务 `cancel Event`（723、809、1149）及这些对象的等待语义 | `plugins/async-task/main.py:627,628,632,633,642`（线程构造 642-647、1197、1210、1222；启动 1234、1236） | 该家族不持互斥锁：等待全部以「一次性复制 / 带超时」形式出现 | 无。所有阻塞等待都在插件 RLock 之外：`worker.join(timeout=…)`（1092、1103）、`stdout_reader.join(timeout=5.0)`（1253）与 `stderr_reader.join(timeout=2.0)`（1282、1284）、`_terminate_and_wait`（1194、1244、1248、1280） | 紧凑（有界 join，且不在临界区内） | observed |
| `plugins.deepseekBalance.state` | `_key`（170、199、210）、`_in_flight`（176）、`_cache_generation`（179）、缓存 `_last_data` / `_last_at` / `_last_utc`（184-186） | `plugins/deepseek-balance/main.py:171`（获取点 198、209、224、253、284） | 198-204（`save_key` 发布）、209-215（`clear_key` 发布）、224-244（`balance` 认领，含缓存早退 228-232 与一次 `wait` 238）、253-281（发布，含失败/过期分支）、284-286（`finally` 归还 `_in_flight`） | **无**（本轮更正）：HTTP 在 250、`json.loads`/`parse_balance` 在 `query_deepseek` 内（159、162），全在锁外；238 的 `_cache_changed.wait(timeout=15.0)` 会释放锁；最长块 253-281 只有内存读写与 `notify_all` | 紧凑（本轮由「粗：≤10s 网络 I/O 在锁内」降级） | observed |
| `plugins.deepseekBalance.keyFile` | 「密钥文件落盘 → 内存 `_key` 发布」的顺序；`LocalKeyStore.save` / `clear` 的并发串行 | `plugins/deepseek-balance/main.py:183`（获取点 196、207） | 196-204（`save_key`）、207-215（`clear_key`） | **有**：`os.fsync`（86）、`os.replace`（87）、`chmod 0600`（89）、`unlink`（97）都在锁内；锁内还嵌套取 `plugins.deepseekBalance.state`（198、209）；**不含**网络 | 「按设计偏大」（锁即密钥文件的落盘边界） | observed |

### `plugins.asyncTask.registry` 要点（本轮重写）

- 「锁内是否有子进程 / 描述符等待」的旧 unresolved **本轮关闭为「否」**（`observed`，逐行核对 785-1039）：`cancel()` 的 `_signal_terminate(process)` 在 837-838、`interrupt()` 的 `_write_fd(fd, b"\x03")` 在 1005、`os.killpg` 在 1026，三者都在服务锁块（798-831、955-993）**之外**；进程/描述符是锁内快照出来的局部变量（823 `_active.get`、973 `_pty_fds.get`、987 `_active.get`）。
- 幂等性依据（`observed`）：`cancel()` 的第二次进入即使进程已结束也安全——取消事件已在锁内置位（810），`request_cancel` 已持久化（822），后续 `_signal_terminate` 对已退出进程会提前返回（1530-1531 的 `process.poll()` 判定）。
- 剩余锁内成本：SQLite（见上）。`_run()` 的 `finish`（1268、1285）、`set_pid`（1190）、`mark_running`（1154）、`cancel_if_queued`（1151）都在各自很短的服务锁块内或锁外。
- `interrupt()` 的返回值组装（1012-1018、1033-1039）与 `write_input`（930-936）都在锁外，故写描述符失败不会把服务锁拖长。

### `plugins.deepseekBalance.state` 要点（本轮重写）

- 上一版 unresolved「锁内是否做网络请求」现在**观测为否**：`balance()`（`plugins/deepseek-balance/main.py:217-286`）在 224-244 的锁块内只做「判空、缓存命中、认领在飞槽位」，随后在 246-250 **锁外**调 `query_deepseek(key)`；恢复后在 253-281 的锁块内发布结果。单次持锁不再是「约 10s」，而是若干次内存读写。
- 唯一的时间成本在 238 的 `_cache_changed.wait(timeout=15.0)`（预算见 31）：它在等待期释放 `_lock`，所以别的调用者仍可进出临界区；`waited` 只允许等一次，第二次进来就直接自己发请求（233-243）。
- 失败路径也不持锁：`BalanceError` 在 251-252 被捕获到局部 `failure`，之后在 253 起的锁块内组装 stale / error 结果（257-264）。
- 缓解项（`observed`）：缓存 TTL `CACHE_TTL_SECONDS = 25`（28）使非 `force` 调用在 228 短路返回；`force=True` 会跳过缓存但仍受 `_in_flight` 单飞约束。
- 调用面（跨域）：面板动作 `_check_balance`（332-338）由 `invoke_panel`（`angelus/modules/plugin_module/manager.py:505`）在其 542 处同步调用，而 invoke_panel 调用 handler 时**不持** `angelus.store.pluginManager` 锁（`_bump()` 的加锁在动作返回之后：550 → 191-194）；HTTP 入口 `invoke_plugin_panel` 是同步 `def`（`angelus/api/plugins.py:216`，调用在 240），故推断其在 FastAPI 线程池线程上执行（`inferred`）。结论：插件锁不与宿主锁嵌套，且**不再**有「持插件锁 ≤10s」的形态；代价是这段 ≤10s 的 HTTP 仍占住一个宿主工作线程。

### `plugins.deepseekBalance.keyFile` 要点

- 取锁顺序固定为 `keyFile → state`（196→198、207→209）；`balance()` 从不取 `keyFile`，所以不存在 `state → keyFile` 的方向（静态全文件扫描，`observed`）。
- 这把锁不是「`state` 的叶子」，而是「文件落盘的边界」：它让「磁盘内容」与「内存 `_key`」按同一顺序发布，两个并发 `save_key` 不会出现「A 的内容落盘、B 的内容先于 A 发布」的错序（`observed` 结构；源码注释 192-195 说明该意图）。
- 与 `balance()` 的交互：`save_key` 在 200 / `clear_key` 在 211 递增 `_cache_generation`，因此任何在飞请求的结果都不会覆盖新 key 的缓存（265-273）；反之 `save_key` 需要等一个极短的 `_lock` 块（198、209），不需要等 HTTP。

### 覆盖与未决

- 本次静态扫描（`plugins/**` 的 `.py` / `.js` / `.mjs` / `.cjs` / `.html`）确认：只有 `plugins/async-task/main.py` 与 `plugins/deepseek-balance/main.py` 含真正的同步原语；其余命中为 JS `Array.prototype.join`、DOM `new Event("input", …)`（`plugins/angelus-control-plane-ui-v0.2.2/plugin.js:1004`）与 Python `"\n".join(...)` 之类，不构成运行时锁。
- 未决（`unresolved`）：`plugins.asyncTask.registry` 的 `busy_timeout=5000` 是否真会被其它进程触发（取决于是否有多实例共享同一插件 state 目录）；本文档不断言运行时实例数。
- 未决（`proposed`，未改源码）：`plugins/deepseek-balance/main.py:180-182` 的注释把 `_key_lock` 称为「Leaf lock」并说它「只在 `self._lock` 之前取」——后半句正确，但「leaf」通常指「持有它时不再取别的锁」，而 198 / 209 正是在持它时取 `_lock`。建议改注释为「最外层密钥文件锁」，以免后来者据此把嵌套方向读反。
- 已关闭（`observed`）：上一版 proposed「`interrupt()` 可把 `_write_fd` 移出临界区、`cancel()` 可把 `_signal_terminate` 移到锁外」——两项均已实现（`plugins/async-task/main.py:838,1005`）。
