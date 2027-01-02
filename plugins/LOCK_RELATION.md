# plugins/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`plugins/` 下的进程内插件代码（`blue-whale` 只有 CSS，无同步原语；`angelus`、`token-burner`、`angelus-control-plane-ui-v0.2.2` 为前端资源）。
- 状态 **updated**（本轮重锚 `plugins/async-task/main.py` 的未提交改动（c66bc25 之后 +19 行，文件 2329 → 2348 行）：全篇行号重核，并同步四处结论更新（`_write_fd` 的 Windows 轮询回退、`_drain_stream`/`_drain_pty` 吞 `ValueError`、`_signal_terminate` 的 Windows 分支改 `taskkill /T /F` + `process.kill()`、交叉引用 4 处漂移）；`deepseek-balance` 条目本轮仅做行号复核，逐条一致、内容不变）。
- 证据基线：工作树 HEAD `8387df0`，其中 `plugins/async-task/main.py` **处于未提交修改状态**（`git diff --stat`：37 行变更，文件 2329 → 2348 行），本文档据其现状重锚。本轮同时重核了引用的外部证据：`angelus/modules/plugin_module/manager.py`（`_lock` 176 → 180、`_bump` 191-194 → 198-201、`invoke_panel` 513 → 520、`action.handler(request)` 550 → 557、`_bump()` 558 → 565）与 `angelus/api/plugins.py`（`invoke_plugin_panel` 216 → 208、其调用 240 → 232）；`plugins/async-task/manifest.json:164-170` 与 `plugins/angelus-control-plane-ui-v0.2.2/plugin.js:1004` 复核一致。`plugins/deepseek-balance/main.py` 仍未改动（不在 `git diff --stat` 中）→ 其锁 ID、行号与结论按「未改动 → 复核」处理，复核一致（observed）。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；不含耗时、实例数或竞争频率测量，不声明死锁自由。`plugins/async-task/tests/test_pty_fd_lease.py`（c66bc25 提交，本轮工作树中另有 +72 行未提交改动）本轮**未执行**，仅作为行为意图的旁证引用。
- 版本库状态（`observed`，**本轮更正**）：本文档**已在版本库中**（由 `d7cf992` 纳入，`git ls-files` 可查到）。但 `.gitignore:73` 的 `/plugins/*` 仍匹配本文件（`git check-ignore --no-index` 命中），`.gitignore:74-95` 的否定规则只豁免 `plugins/INDEX.md` 与 9 个被捆绑进仓库的插件子目录，没有任何一条覆盖本文件。因此它是「被跟踪但被 ignore 规则命中」的强制加入文件：若被删除后重建，需要 `git add -f` 才能重新入库。本次未修改 `.gitignore`。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `plugins.asyncTask.registry` | `plugins/async-task/main.py:372`（`_TaskStore._lock`）、`739`（`TaskService._lock`） | RLock（两个对象，分别属于存储层与运行器） | 每插件实例 | 插件进程生命周期 | observed |
| `plugins.asyncTask.workers` | `plugins/async-task/main.py:737,738,743,751-758,1382-1418,833,919,1334` | `queue.Queue` + Event 字典 + Event + worker/读流 `Thread`（worker 数 = 设置 `max_workers`，`_int_setting` 范围 1-16、默认 2，见 `plugins/async-task/main.py:2110` 与 `plugins/async-task/manifest.json:164-170`；每任务再起 1-2 个读流线程） | 每插件实例；每任务一个 cancel Event（833、919、1334） | 任务生命周期；`join` 有界 | observed |
| `plugins.asyncTask.descriptorLease` | `plugins/async-task/main.py:252-320`（`_DescriptorLease`）+ `323-357`（`_lease_descriptor`）；取租约的锁内段 `1180-1184`，写前再校验 `1207-1208`，释放 `1214-1215` | 描述符租约（`os.dup` 副本 / 降级为借用 fd）+ `fstat` 身份 + 登记号再校验（**不是互斥锁**，不提供互斥） | 每 (任务, 输入模式) 一次写入尝试一个租约 | 一次 `write_input` / `interrupt` 调用内；最长持有 `INPUT_WRITE_TIMEOUT_SECONDS`（62，1.0s） | observed |
| `plugins.deepseekBalance.state` | `plugins/deepseek-balance/main.py:171` + `_cache_changed = Condition(self._lock)`（175） | RLock + Condition（同一把锁的两种用法，共用一个 ID） | 每插件实例 | 插件进程生命周期 | observed |
| `plugins.deepseekBalance.keyFile` | `plugins/deepseek-balance/main.py:183`（`self._key_lock = threading.Lock()`） | Lock（非可重入；覆盖密钥文件的落盘，并套在 `deepseekBalance.state` 外面） | 每插件实例 | 插件进程生命周期 | observed |

## 本轮变更摘要（相对上一版文档）

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| `async-task` 行号整体漂移（`plugins/async-task/main.py` 工作树中未提交改动，文件 2329 → 2348 行）：存储侧 11 处获取点 387…695 → 389…697；服务侧 11 处 830…1470 → 832…1481（块数仍为 11）；`cancel` 主块 906-939 → 908-941；`interrupt` 主块 1052-1089 → 1054-1091；`shutdown` 两块 1257/1267 → 1268/1278；`_run` 三块 1322/1360/1470 → 1333/1371/1481；`lease` 相关 1178/1205 → 1180/1207；`taskkill` 1708-1714 / 1741-1747 → 1726-1733 / 1758-1766 | 全部获取点、临界区跨度与调用点重核；**锁 ID 集合、锁块数量与嵌套方向均未变化** | `plugins/async-task/main.py:389-711,832-1484,1713-1780` |
| `_write_fd`（1218-1263）新增 Windows 轮询回退：`select.select`（1246）只在非 Windows 分支执行，Windows 分支改为 `time.sleep(min(WRITE_POLL_SECONDS, remaining))`（1243，`WRITE_POLL_SECONDS = 0.01` 见 64） | 「锁外有界写」结论不变，但 Windows 上的等待形态是**轮询**而非 `select`；预算仍是 `INPUT_WRITE_TIMEOUT_SECONDS`（62，1.0s，deadline 见 1234） | `plugins/async-task/main.py:62-64,1218-1263` |
| `_drain_stream`（1620-1661）与 `_drain_pty`（1664-1710）的异常处理由 `except OSError` 放宽为 `except (OSError, ValueError)`（1648、1703） | 与 `_run` 的 `join(timeout=5.0)`（1438、1440）配合：读流线程在 join 超时后写已关闭的捕获文件会抛 `ValueError`，现在静默丢弃；**没有引入新的锁**，`_drain_pty` 的裸 fd 竞争风险不变（见「风险 / 覆盖」） | `plugins/async-task/main.py:1648-1652,1703-1704` |
| `_signal_terminate`（1713-1747）的 Windows 分支改为 `taskkill /PID <pid> /T /F`（1728，原为 `/T`）并在其后补 `process.kill()`（1737，原为 `process.terminate()`） | 「锁内无子进程等待」结论不变；pid ABA 风险面**不变**（仍按整数 pid 定位），但 Windows 侧不再只请求优雅关闭 | `plugins/async-task/main.py:1726-1739` |
| 交叉引用漂移：`angelus/modules/plugin_module/manager.py` 的 `_lock` 176 → 180、`_bump` 191-194 → 198-201、`invoke_panel` 513 → 520、`action.handler(request)` 550 → 557、`_bump()` 558 → 565；`angelus/api/plugins.py` 的 `invoke_plugin_panel` 216 → 208、其调用 240 → 232 | 「宿主不持锁调用插件 handler」这条跨边界结论的**行号**重核；结论本身不变（observed） | `angelus/modules/plugin_module/manager.py:180,198-201,520,557,565`；`angelus/api/plugins.py:208,232` |

## 各家族细节

### `plugins.asyncTask.registry`

- 同一 ID 覆盖**两个不同的 `threading.RLock` 对象**：存储侧 `_TaskStore._lock`（`plugins/async-task/main.py:372`）与服务侧 `TaskService._lock`（`plugins/async-task/main.py:739`）；两者都可重入，但彼此独立。
- 锁内是否执行子进程等待：**已逐行核对（observed，本轮复核）** —— 存储侧 `_TaskStore` 的 11 处临界区（389、443、489、525、542、559、583、601、624、661、697）只做 SQLite 连接 + 单条语句 + `commit()`，无 `subprocess`；服务侧曾经有的两处早已移出：`cancel()` 的 `_signal_terminate`（948，定义 1713-1747，Windows `taskkill` 见 1726-1733）与 `interrupt()` 的写描述符（1106，实际 `select`/`os.write` 在 `_write_fd` 1218-1263，预算 1.0s 见 62）都在服务锁块（908-941、1054-1091）**之外**（源码注释 942-946、1092-1097 明确该意图）。
- **锁内是否执行描述符等待（本轮改写，observed）**：**否**——`select`（1246，仅非 Windows；Windows 为 `time.sleep` 轮询，1243）与 `os.write`（1252）都在 `TaskService._lock` 之外。**但锁内仍有一次系统调用**：`_lease_input_descriptor`（1165-1184）的 `with self._lock:`（1180-1184）覆盖「查登记号 + 取租约」，后者调 `_lease_descriptor`（323-357）→ `os.dup`（348），降级路径则是 `os.fstat`（354）。这是非阻塞调用，不构成等待；但它把「描述符在锁内仍然有效」这一前提写进了契约（见 `plugins.asyncTask.descriptorLease`）。
- 已发现**同族内嵌套**（`observed`，静态）：服务锁在外、存储锁在内 ——
  - `cancel()` 持服务锁（908-941）期间调 `self._store.get`（909、924、935）、`cancel_if_queued`（921）、`request_cancel`（932）；第二个短块（949-950）内 `self._store.get`（950）；
  - `interrupt()` 持服务锁（1054-1091）期间调 `self._store.get`（1055）；
  - `write_input()` 不在锁内读 `_store.get`（989，锁外），但在 `_lease_input_descriptor`（1180-1184）与 `_write_leased`（1207-1208）的锁内只调 `_current_input_fd`（1142-1163，纯内存 dict + `stream.fileno()`），**不调 `_store`**（observed）；
  - `_run()` 持服务锁（1333-1342）期间调 `cancel_if_queued`（1336）、`mark_running`（1339）、`get`（1342）；`1371-1375` 期间调 `set_pid`（1375）；
  - `shutdown()` 的两个快照块（1268-1270、1278-1283）**不调 `_store`**（只 `list()` 内存字典，observed）。
- 反向路径未发现（`_TaskStore` 不回调 `TaskService`，静态扫描全文件）→ 该方向无环；但嵌套会把存储侧的 `timeout=5.0` / `busy_timeout=5000`（`plugins/async-task/main.py:382,384`）等待叠加到服务锁的持有时间上（`observed` 结构 / `inferred` 时长）。
- `submit()` 保持两把锁不重叠：存储锁内建任务（822 `self._store.create`，其自身块在 489-508）→ 释放 → 服务锁内登记 cancel Event（832-833）→ 锁外 `_queue.put`（834）。
- 存储侧事务形态：`connection.isolation_level` 未改写，全部为「单语句隐式事务 + `commit()`」，未使用显式 `BEGIN IMMEDIATE`（`observed`，全文件无 `BEGIN`）；跨进程串行只靠 `timeout=5.0` 与 `PRAGMA busy_timeout = 5000`（382-384）。
- `shutdown()`（1265-1289）的分段结构未变：锁内快照（1268-1270）→ 锁外置位事件与 `_signal_terminate`（1271-1274）→ 锁外 `worker.join`（1275-1277，deadline 3.0s 见 1275）→ 锁内复查存活进程（1278-1283）→ 锁外 `_signal_kill`（1284-1285）与第二次 `join`（1286-1288，deadline 0.5s 见 1286）→ 锁外 `cancel_unfinished`（1289）。

### `plugins.asyncTask.workers`

- `_queue`（737）单队列 + `_workers` 列表（738）+ `_shutdown` Event（743）+ worker 线程（751-758 构造与启动）与读流线程（1382-1393 PTY / 1395-1406 stdout / 1407-1418 stderr，启动 1419-1421）；每任务 `cancel Event`（833 在 `submit`、919 在 `cancel`、1334 在 `_run`）。
- worker 数量来自插件设置 `max_workers`（`plugins/async-task/manifest.json:164-170` 的 `settings_schema` 默认 2、范围 1-16；读取处 `plugins/async-task/main.py:2110` 的 `_int_setting(runtime, "max_workers", 2, 1, 16)`）。
- 等待（全部在 RLock 之外，`observed`）：`worker.join(timeout=…)`（1277、1288）、`stdout_reader.join(timeout=5.0)`（1438）、`stderr_reader.join(timeout=5.0)`（1440）、异常路径 `join(timeout=2.0)`（1467、1469）→ 有界 join。**注意这两个 5.0s / 2.0s 上界是「关闭 PTY 主描述符之前」的唯一保护**，见下文的 `_drain_pty` 风险。
- `_terminate_and_wait`（1782-1804）的调用点全部在服务锁外：1379、1429、1433、1465；其内部的 `_signal_terminate`（1794）、`_signal_kill`（1800）与 `process.wait(timeout=2.0)`（1802）同样在锁外。`shutdown()` 的 1274 / 1285 也直接调这两个信号函数，同样在锁外。
- POSIX PTY 分支：`_spawn_pty`（1534-1585）用 `pty.openpty()`（1553）+ `fcntl.ioctl`（1556）+ `termios.TIOCSWINSZ`（1558）+ `struct.pack`（1559）设置窗口大小，最后 `os.set_blocking(master_fd, False)`（1584）；Windows 下 `fcntl is None`（38）→ 1551-1552 直接抛错，走无 PTY 分支（`submit` 侧 820-821 提前拒绝）。读流线程 `daemon=True`（1382-1393、1395-1406、1407-1418 三处构造 + 1419-1421 的 `start()`）；排空函数 `_drain_stream` 在 1620-1661、`_drain_pty` 在 1664-1710（两者本轮都把 `except OSError` 放宽为 `except (OSError, ValueError)`，见 1648 / 1703）。
- worker 主循环 `_worker_loop`（1314-1325）只做 `queue.get(timeout=0.2)`（1318）与 `_run`（1323），**不持任何插件 RLock**；因此 `_queue` 的阻塞不会与任何临界区互锁（`observed`）。

### `plugins.asyncTask.descriptorLease`（c66bc25 引入，本轮重锚）

- 定义：`_DescriptorLease`（`plugins/async-task/main.py:252-320`）+ 工厂 `_lease_descriptor`（323-357）。**它不是互斥锁**：没有 `acquire`/`release`，只提供「这份描述符引用在锁外仍然指向同一个打开文件描述」的保证；互斥由 `plugins.asyncTask.registry` 的 `TaskService._lock` 提供。
- 为什么存在（`observed`，源码注释 253-260、324-345）：上一版路径在锁内只快照**整数 fd**，随后在锁外写；worker 侧可能在中间 `os.close(fd)`（1487 的 PTY 主描述符，或 1492 的 `process.stdin`），而新任务会复用到同一个整数号 → 字节被送进别的任务的终端。c66bc25 的修法是把租约绑定到 open file description：`os.dup`（348）拿到自有副本，`verify()`（297-310）比对 `(st_dev, st_ino)`（280 记录），`source_fd`（274）只用于「登记是否仍是同一个号」的再校验。
- **lease 义务（本轮新增，全部 observed）**：
  1. **锁内取 lease**：查找与 `dup` 必须在同一个 `TaskService._lock` 临界区内（`_lease_input_descriptor` 1180-1184；`_current_input_fd` 的文档字符串 1145 要求「Must be called with `self._lock` held」；`_lease_descriptor` 的文档字符串 326-327 要求调用方持守护该 fd 的锁）。否则 dup 到的可能是已被关闭/复用的号。
  2. **锁外做 I/O**：有界 `select`（1246，仅非 Windows；Windows 分支为 `time.sleep` 轮询，1243，粒度 `WRITE_POLL_SECONDS = 0.01` 见 64）+ `os.write`（1252）在 `_write_fd`（1218-1263）内，`_write_fd` 由 `_write_leased`（1213）在锁外调用；预算 `INPUT_WRITE_TIMEOUT_SECONDS = 1.0`（62、1234）。
  3. **写前再校验登记**：`_write_leased` 在 1207-1208 重新取锁，比对 `_current_input_fd(task_id, mode) == lease.source_fd`；不匹配则返回 `None`（1209-1212），不写。
  4. **不得依赖整数 fd 或 PID 相等**：写入只用 `lease.fd`（282-285，即 dup 出来的号），`source_fd` 只参与「登记号是否仍是同一个」的判定；身份判定用 `fstat` 的 `(st_dev, st_ino)`（297-310）。降级路径（`owned=False`，353-357）保留旧的号复用风险，只有 `verify()` 能发现。
  5. **必须释放**：`_write_leased` 的 `finally: lease.close()`（1214-1215）；`close()`（312-320）只关自有副本（`_owned`），借用 fd 不动；重复关闭安全（314 先把 `_fd` 置 -1）。
  6. **寿命上界**：一个活着的 lease 最多让底层对象多保持打开 `INPUT_WRITE_TIMEOUT_SECONDS`（62；源码注释 343-345）。
- 调用面（`observed`）：`write_input` 的 PTY 与 pipe 两个分支共用同一条路径 —— 1009 取租约 → 1017 写；`interrupt` 的 PTY 分支 1099 取租约 → 1106 写。`interrupt` 的 pipe 分支（1126-1133，`os.killpg` 在 1127，非 POSIX 在 1079-1084 提前返回）**不走 lease**（它发信号而不是写描述符），见「风险 / 覆盖」的 pid ABA 条目。
- 粒度评估：不适用（非互斥对象）。它所在的 `plugins.asyncTask.registry` 临界区块（1180-1184、1207-1208）只含内存查表 + 一次 `os.dup`（或 `os.fstat`），无等待。

### `plugins.deepseekBalance.state`

- 同一 ID 覆盖 `self._lock`（`plugins/deepseek-balance/main.py:171`）与建在它上面的 `self._cache_changed = threading.Condition(self._lock)`（175）——`with self._cache_changed:` 取的就是这把 RLock（获取点 198、209、224、253、284）。
- 受保护状态（`observed`）：`_key`（170 从磁盘载入，199、210 改写）、`_in_flight`（176）、`_cache_generation`（179）、余额缓存 `_last_data` / `_last_at` / `_last_utc`（184-186）。
- **锁内无 I/O（observed，本轮行号复核一致）**：HTTP 请求在 `query_deepseek(key)`（250），位于 224-244 的 `with self._lock:` 块**之外**；响应的 `json.loads`（159）与 `parse_balance`（162）也都在锁外。锁块内只剩字典/标量读写与 `notify_all`（256、286）。
- 条件等待（`observed`）：238 `self._cache_changed.wait(timeout=IN_FLIGHT_WAIT_SECONDS)`——`Condition.wait` 期间**释放** `_lock`；预算 `IN_FLIGHT_WAIT_SECONDS = TIMEOUT_SECONDS + 5.0 = 15.0`（31，`TIMEOUT_SECONDS = 10` 见 27）。`waited` 标志（222、233、239）保证每个调用最多等一次，之后自己发起请求。
- 单飞与代际不变量（`observed`）：认领在 241-243（取 `key` 与 `generation`、`_in_flight += 1`）；发布在 265-281——若 `_cache_generation != generation`（265，说明请求在飞期间 key 被轮换或有更新的结果落地），不覆盖缓存，只回报本次取到的数据（269-273）。
- 缓存早退：`not force and self._last_data is not None and now - self._last_at < CACHE_TTL_SECONDS`（228，`CACHE_TTL_SECONDS = 25` 见 28）。
- 粒度评估：**紧凑**。

### `plugins.deepseekBalance.keyFile`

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
| `plugins.*` | 无共享锁 | `angelus.*` | 插件线程只持自有锁；宿主通过 `plugin_manager` 调面板（不传递锁对象） | `plugins/async-task/main.py:737-758`；`angelus/modules/plugin_module/manager.py:520-565` | observed（无共享对象）；unresolved（插件回调宿主时的线程） |
| 插件面板动作 | （宿主不持锁调用 handler） | 插件自有锁 | `invoke_panel`（520）在 557 调 `action.handler(request)` 时**不持** `pluginManager` 的 `_lock`（`_lock` 为 RLock，定义在 180）：`_bump()` 在动作返回之后才调用（565），其加锁在 198-201（200 取锁、201 自增） | `angelus/modules/plugin_module/manager.py:180,198-201,520,557,565` | observed |
| 宿主工作线程占用 | （不嵌套锁） | `plugins.deepseekBalance.*` | HTTP 入口 `invoke_plugin_panel` 是同步 `def`（`angelus/api/plugins.py:208`，调用在 232），故推断在 FastAPI 线程池线程上执行（`inferred`）；插件侧 HTTP 最长 `TIMEOUT_SECONDS = 10`（27）**不持任何插件锁**，但占住一个宿主工作线程 | `angelus/api/plugins.py:208,232`；`plugins/deepseek-balance/main.py:27,250` | inferred |
| `plugins.asyncTask.descriptorLease` | （跨锁边界的对象移交，不是锁嵌套） | 任务自身的描述符登记 `_pty_fds`（741）/ `_active[*].stdin` | 锁内取租约、锁外使用、写前再取锁校验；被移交的是 `os.dup` 副本而非整数 fd | `plugins/async-task/main.py:1180-1184,1207-1215` | observed |

## 风险 / 覆盖

- 插件锁为进程内锁；`async-task` 写自己的 SQLite（`timeout=5.0`，`plugins/async-task/main.py:382`），与宿主数据库无交集（observed）。
- `plugins/angelus`、`token-burner`、`angelus-control-plane-ui-v0.2.2`、`blue-whale`、`demo-hello`、`example-tool`、`gzctf`、`pofp-ctf` 中未发现线程同步原语（扫描覆盖 Python 与前端 JS）。
- 宿主工作线程占用（`inferred`）：`balance()` 的单次 HTTP 可达 10s（27），现在**不再**持 `deepseekBalance.state`，但仍占住一个 FastAPI 线程池线程；同一插件的其它调用不会被它阻塞（会走 233-238 的等待，或在 `waited` 后自行发起请求）。
- `plugins.asyncTask.registry` 服务锁内仍做插件自有 SQLite 调用（每次 `connect` 的 `timeout=5.0` + `busy_timeout=5000`，382-384）：`cancel()` 的 908-941 块内最多 3 次（909/921/924 或 909/932/935），`interrupt()` 的 1054-1091 块内 1 次（1055），`_run()` 的 1333-1342 块内 3 次（1336/1339/1342）。若这些等待真被触发，服务锁的理论上界是「次数 × 5s」（`inferred`，依 382-384 的配置推导，未测量）。
- **pid ABA（unresolved，上一轮登记、本轮仍在）**：三条路径在**锁外**对一个在锁内快照下来的 `Popen` 发进程组信号，且 `process.poll()` 守卫（1719、1756）只缩小窗口而不关闭它——子进程在快照之后退出、PID 被系统回收、信号打到无关进程组，是静态可见的可能（未复现）：
  - `interrupt()` 的 **pipe 分支**：1085 在锁内快照 `process`，1127 在锁外 `os.killpg(process.pid, signal.SIGINT)`（`os.name != "posix"` 在 1079-1084 提前返回）。
  - `_signal_terminate`（1713-1747）：POSIX 分支 1742 `os.killpg(process.pid, signal.SIGTERM)`，Windows 分支 1726-1733 的 `taskkill /PID <pid> /T /F`（本轮由 `/T` 改为 `/T /F`，其后补 `process.kill()` 见 1737）同样按 pid 定位；调用点全在锁外（1274、1379、1429、1433、1465，以及经 `_terminate_and_wait` 1794）。
  - `_signal_kill`（1750-1780）：POSIX 分支 1775 `os.killpg(process.pid, signal.SIGKILL)`，Windows 分支 1758-1766 的 `taskkill … /T /F`；调用点 1285 与经 `_terminate_and_wait` 1800，均在锁外。
  - 说明：c66bc25 只对**描述符**引入了 lease/身份校验，**没有**对 pid 引入等价物（`Popen` 对象本身仍是唯一身份载体，但 `os.killpg` 只接受整数 pid）。建议方向（proposed，不改码）：发信号前重新 `poll()` 并在 POSIX 上用「先确认 `process.poll() is None` 再在极短窗口内 killpg」之外，考虑把 pid 与进程启动时刻一并记录，或用 `os.waitpid`/进程组句柄（POSIX 无直接句柄，需 `pidfd_open`）替代；Windows 侧 `taskkill /PID` 无法完全避免 ABA。
- **`_drain_pty` 读线程与 `close` 的竞争（unresolved，上一轮登记、本轮仍在）**：`_drain_pty`（1664-1710）收到的是**裸整数** `master_fd`（1385 传入），循环里 `select.select([fd], [], [], 0.2)`（1685）与 `os.read(fd, STREAM_CHUNK_BYTES)`（1691）都不持锁；而 `_run` 的 `finally` 在 1481-1484 的锁内只做 `_pty_fds.pop`（1484），`os.close(fd)` 在**锁外**（1485-1489）。两者之间只有 1438 的 `stdout_reader.join(timeout=5.0)`（异常路径 1467 是 2.0s）作为屏障 → 若读线程在该上界内没有退出（例如 PTY 仍可读但子进程未退），close 与读线程就会在同一个整数号上并发，号被新任务复用后 `os.read` 会读到别的任务的终端输出（与 c66bc25 修掉的那类问题同形，但发生在排空侧）。本轮 `_drain_pty` 把 `except OSError` 放宽为 `except (OSError, ValueError)`（1703），注释说明 `ValueError` 来自「join 超时后 worker 已关闭捕获文件」（1649-1650）：这掩盖了症状但**不改变** fd 号复用的竞争。`_drain_stream`（1620-1661）不受影响：它在自己的 `finally` 里关自己的 `stream`（1654），没有外部 close 竞争者（observed；同样在 1648 吞掉 `ValueError`）。建议方向（proposed，不改码）：让读流线程同样持有 `_DescriptorLease`（或由 `_run` 只在 `join` 成功后才 close，否则放弃关闭并记录告警）。
- `_lease_descriptor` 的降级路径（323-357，`os.dup` 失败 → 353-357 回退到借用 fd、`owned=False`）保留了旧的号复用风险，只有 `verify()`（297-310）能发现，且此时 `verify()` 对 `_identity is None` 的情况直接返回 `True`（308-309）→ 该平台组合下等于无保护（observed 结构；具体平台组合未验证）。
- `deepseekBalance.keyFile` 的注释措辞与实现不一致（称 leaf、实际是最外层锁）：仅文档性问题，见该家族小节。

## 临界区与锁粒度

本节把「临界区里到底做了什么」写清楚：粒度评估基于静态阅读的临界区跨度与其中的 I/O / 等待类型，不代表运行时测量。跨度按源码缩进判定（`with` 行到同缩进的下一行之前）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `plugins.asyncTask.registry` | 两个对象：`_TaskStore._lock`（372）保护插件私有 `tasks.sqlite3` 任务表；`TaskService._lock`（739）保护运行器内存表 `_active`（740）/ `_pty_fds`（741）/ `_cancel_events`（742） | 存储侧 389、443、489、525、542、559、583、601、624、661、697；服务侧 832、908、949、1054、1180、1207、1268、1278、1333、1371、1481 | 存储侧 389-424、443-456、489-508、525-530、542-547、559-574、583-589、601-616、624-635、661-689、697-711；服务侧 832-833、908-941、949-950、1054-1091、1180-1184、1207-1208、1268-1270、1278-1283、1333-1342、1371-1375、1481-1484 | 有，只剩插件自有 SQLite（存储侧每块一次 `connect`（382-384）+ 单条语句 + `commit()`；服务侧 908-941 / 1054-1091 在锁内各做 1-3 次 `_store` 调用）。**不再有**子进程等待（`taskkill` 在 948 的锁外，定义 1726-1733 / 1758-1766）与描述符**等待**（`select` 在 1246、Windows 轮询 `time.sleep` 在 1243、`os.write` 在 1252，均在锁外，预算 1.0s 见 62）。锁内仍有一次 `os.dup`：1180-1184 的 `os.dup`（348，降级路径 354 的 `os.fstat`）——非阻塞系统调用，不是等待 | 偏粗（受 SQLite `busy_timeout` 约束），锁内无子进程/描述符等待，但锁内仍嵌套取同族另一把 RLock，并含一次描述符 dup | observed |
| `plugins.asyncTask.workers` | `_queue`（无界 `queue.Queue`，737）、`_workers`（738）、`_shutdown` Event（743）、每任务 `cancel Event`（833、919、1334）及这些对象的等待语义 | `plugins/async-task/main.py:737,738,743,751-758`（线程构造 751-758、1382-1393、1395-1406、1407-1418；启动 1419-1421） | 该家族不持互斥锁：等待全部以「一次性复制 / 带超时」形式出现 | 无。所有阻塞等待都在插件 RLock 之外：`worker.join(timeout=…)`（1277、1288）、`stdout_reader.join(timeout=5.0)`（1438）与 `stderr_reader.join(timeout=5.0)`（1440）、异常路径 `join(timeout=2.0)`（1467、1469）、`_terminate_and_wait`（1379、1429、1433、1465；定义 1782-1804） | 紧凑（有界 join，且不在临界区内） | observed |
| `plugins.asyncTask.descriptorLease` | 非互斥：一份描述符租约（`_fd` / `_owned` / `_source_fd` / `_identity`，262）与「任务登记仍指向同一个号」的校验 | 无自有锁获取；取租约的锁内段由 `plugins.asyncTask.registry` 的 1180-1184、1207-1208 提供 | 不适用（无自有临界区） | `select`（1246，仅非 Windows）/ `time.sleep` 轮询（1243，Windows）+ `os.write`（1252）在锁外，预算 1.0s（62、1234）；`os.dup`（348）在锁内 | 不适用（非互斥对象） | observed |
| `plugins.deepseekBalance.state` | `_key`（170、199、210）、`_in_flight`（176）、`_cache_generation`（179）、缓存 `_last_data` / `_last_at` / `_last_utc`（184-186） | `plugins/deepseek-balance/main.py:171`（获取点 198、209、224、253、284） | 198-204（`save_key` 发布）、209-215（`clear_key` 发布）、224-244（`balance` 认领，含缓存早退 228-232 与一次 `wait` 238）、253-281（发布，含失败/过期分支）、284-286（`finally` 归还 `_in_flight`） | **无**：HTTP 在 250、`json.loads`/`parse_balance` 在 `query_deepseek` 内（159、162），全在锁外；238 的 `_cache_changed.wait(timeout=15.0)` 会释放锁；最长块 253-281 只有内存读写与 `notify_all` | 紧凑 | observed |
| `plugins.deepseekBalance.keyFile` | 「密钥文件落盘 → 内存 `_key` 发布」的顺序；`LocalKeyStore.save` / `clear` 的并发串行 | `plugins/deepseek-balance/main.py:183`（获取点 196、207） | 196-204（`save_key`）、207-215（`clear_key`） | **有**：`os.fsync`（86）、`os.replace`（87）、`chmod 0600`（89）、`unlink`（97）都在锁内；锁内还嵌套取 `plugins.deepseekBalance.state`（198、209）；**不含**网络 | 「按设计偏大」（锁即密钥文件的落盘边界） | observed |

### `plugins.asyncTask.registry` 要点（本轮重锚）

- 「锁内是否有子进程 / 描述符等待」：**子进程等待仍为「否」**（`observed`，逐行核对 895-1263）：`cancel()` 的 `_signal_terminate(process)` 在 947-948、`interrupt()` 的写描述符在 1106、`os.killpg` 在 1127，三者都在服务锁块（908-941、1054-1091）**之外**。**描述符等待同样为「否」**：`select`/`os.write` 都在 `_write_fd`（1218-1263）里，由 `_write_leased`（1213）在锁外调用。**锁内仍有一次「描述符操作」**：`os.dup`（348）在 1180-1184 的锁内，这是 lease 契约的前提（见 `plugins.asyncTask.descriptorLease` 义务 1），不是可以移出的开销。
- 幂等性依据（`observed`）：`cancel()` 的第二次进入即使进程已结束也安全——取消事件已在锁内置位（919-920），`request_cancel` 已持久化（932），后续 `_signal_terminate` 对已退出进程会提前返回（1719-1720 的 `process.poll()` 判定）。
- 剩余锁内成本：SQLite（见上）+ 一次 `os.dup`/`os.fstat`。`_run()` 的 `finish`（1453、1470）、`set_pid`（1375）、`mark_running`（1339）、`cancel_if_queued`（1336）都在各自很短的服务锁块内或锁外。
- `interrupt()` 的返回值组装（1113-1119、1134-1140）与 `write_input` 的全部逻辑（958-1036，它本身不取锁，只在 1009 / 1017 两个辅助方法内取）都在服务锁块之外，故写描述符失败不会把服务锁拖长。
- `write_input` 的锁形态（`observed`）：989 的 `_store.get` 在**锁外**（与旧版不同：旧版 `write_input` 用两个短锁块分别快照 PTY fd 与 pipe stdin），随后 1009 `_lease_input_descriptor`（锁内 dup）→ 1017 `_write_leased`（锁内再校验 + 锁外写）。因此「先读状态、再取租约」之间任务可能已经结束——由义务 3 的写前再校验兜住。

### `plugins.deepseekBalance.state` 要点

- 上一版 unresolved「锁内是否做网络请求」现在**观测为否**：`balance()`（`plugins/deepseek-balance/main.py:217-286`）在 224-244 的锁块内只做「判空、缓存命中、认领在飞槽位」，随后在 246-250 **锁外**调 `query_deepseek(key)`；恢复后在 253-281 的锁块内发布结果。单次持锁不再是「约 10s」，而是若干次内存读写。
- 唯一的时间成本在 238 的 `_cache_changed.wait(timeout=15.0)`（预算见 31）：它在等待期释放 `_lock`，所以别的调用者仍可进出临界区；`waited` 只允许等一次，第二次进来就直接自己发请求（233-243）。
- 失败路径也不持锁：`BalanceError` 在 251-252 被捕获到局部 `failure`，之后在 253 起的锁块内组装 stale / error 结果（257-264）。
- 缓解项（`observed`）：缓存 TTL `CACHE_TTL_SECONDS = 25`（28）使非 `force` 调用在 228 短路返回；`force=True` 会跳过缓存但仍受 `_in_flight` 单飞约束。
- 调用面（跨域）：面板动作 `_check_balance`（332-338）由 `invoke_panel`（`angelus/modules/plugin_module/manager.py:520`）在其 557 处同步调用，而 invoke_panel 调用 handler 时**不持** `angelus.store.pluginManager` 锁（`_bump()` 的加锁在动作返回之后：565 → 198-201）；HTTP 入口 `invoke_plugin_panel` 是同步 `def`（`angelus/api/plugins.py:208`，调用在 232），故推断其在 FastAPI 线程池线程上执行（`inferred`）。结论：插件锁不与宿主锁嵌套，且**不再**有「持插件锁 ≤10s」的形态；代价是这段 ≤10s 的 HTTP 仍占住一个宿主工作线程。

### `plugins.deepseekBalance.keyFile` 要点

- 取锁顺序固定为 `keyFile → state`（196→198、207→209）；`balance()` 从不取 `keyFile`，所以不存在 `state → keyFile` 的方向（静态全文件扫描，`observed`）。
- 这把锁不是「`state` 的叶子」，而是「文件落盘的边界」：它让「磁盘内容」与「内存 `_key`」按同一顺序发布，两个并发 `save_key` 不会出现「A 的内容落盘、B 的内容先于 A 发布」的错序（`observed` 结构；源码注释 192-195 说明该意图）。
- 与 `balance()` 的交互：`save_key` 在 200 / `clear_key` 在 211 递增 `_cache_generation`，因此任何在飞请求的结果都不会覆盖新 key 的缓存（265-273）；反之 `save_key` 需要等一个极短的 `_lock` 块（198、209），不需要等 HTTP。

### 覆盖与未决

- 本次静态扫描（`plugins/**` 的 `.py` / `.js` / `.mjs` / `.cjs` / `.html`）确认：只有 `plugins/async-task/main.py` 与 `plugins/deepseek-balance/main.py` 含真正的同步原语；其余命中为 JS `Array.prototype.join`、DOM `new Event("input", …)`（`plugins/angelus-control-plane-ui-v0.2.2/plugin.js:1004`）与 Python `"\n".join(...)` 之类，不构成运行时锁。
- 未决（`unresolved`）：`plugins.asyncTask.registry` 的 `busy_timeout=5000` 是否真会被其它进程触发（取决于是否有多实例共享同一插件 state 目录）；本文档不断言运行时实例数。
- 未决（`unresolved`，上一轮登记、本轮仍在）：pid ABA（`os.killpg` / `taskkill` 在锁外按快照 pid 发信号）——见「风险 / 覆盖」。
- 未决（`unresolved`，上一轮登记、本轮仍在）：`_drain_pty` 读线程与 1487 的 `os.close(fd)` 的竞争——见「风险 / 覆盖」。
- 未决（`proposed`，未改源码）：`plugins/deepseek-balance/main.py:180-182` 的注释把 `_key_lock` 称为「Leaf lock」并说它「只在 `self._lock` 之前取」——后半句正确，但「leaf」通常指「持有它时不再取别的锁」，而 198 / 209 正是在持它时取 `_lock`。建议改注释为「最外层密钥文件锁」，以免后来者据此把嵌套方向读反。
- 已关闭（`observed`）：上一版 proposed「`interrupt()` 可把 `_write_fd` 移出临界区、`cancel()` 可把 `_signal_terminate` 移到锁外」——两项均已实现（`plugins/async-task/main.py:948,1106`，实际 I/O 在 1218-1263）。
- 已关闭（`observed`，本轮）：上一版「锁内快照整数 fd、锁外直写」的号复用缺口已在 `write_input` 与 `interrupt` 的 PTY 分支修掉（c66bc25，lease 路径 1180-1184 / 1207-1215）；**同一类缺口在 `_drain_pty` 的读线程上仍然存在**（见上）。
- 本轮复核（`observed`）：`plugins/async-task/main.py` 的未提交改动（`WRITE_POLL_SECONDS` 轮询回退、两个 drain 的 `except (OSError, ValueError)`、`_signal_terminate` 的 Windows 分支 `/T /F` + `process.kill()`）**未改变任何锁 ID、获取点数量、嵌套方向或临界区归属**；本文档结论仅随行号重锚，唯一新增的观察是「Windows 上写 stdin 走轮询而非 `select`」（见 `plugins.asyncTask.descriptorLease` 义务 2）。
