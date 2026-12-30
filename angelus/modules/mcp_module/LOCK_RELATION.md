# mcp_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)（跨子模块边以父文档为准）
- 范围：`angelus/modules/mcp_module/`（`bridge.py`、`runtime.py`、`service.py`、`store.py`）；状态 **updated**（本轮同步 store 的文档写锁、runtime 的按 key 回收、service 的行号重核）。
- 证据基线：工作树 HEAD `2d7a8ca` + 未提交改动。本轮**逐行重读**并重新核定行号：`angelus/modules/mcp_module/store.py`、`angelus/modules/mcp_module/runtime.py`、`angelus/modules/mcp_module/service.py`（三者在工作树中均有改动）；`angelus/modules/mcp_module/bridge.py` 本轮未改动，其锁 ID、行号与结论按「未改动 → 复核」处理，复核一致（observed）。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；不含耗时、实例数或竞争频率测量，不声明死锁自由。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.mcp.bridge` | `angelus/modules/mcp_module/bridge.py`：`_calls_lock`（191）、`_warnings_lock`（187）、`_ready`（184）、`_thread`（178）、事件循环内 `asyncio.Event/Queue`（181-182、472-473） | Lock ×2、Event、Thread、asyncio 对象 | 每 bridge | 进程生命周期；`close()` 结束线程 | observed |
| `angelus.mcp.runtime` | `angelus/modules/mcp_module/runtime.py`：`MCPRuntime._lock`（57）+ `_drained = Condition(self._lock)`（58）；`MCPRuntimeManager._lock`（125） | RLock + Condition（两处 RLock 共用一个 ID，见下文） | 每 runtime 对象 / 每 manager 单例 | 进程/会话生命周期；runtime 条目现可按 key 摘除（154-202） | observed |
| `angelus.mcp.service` | `angelus/modules/mcp_module/service.py`：`_lock`（126，RLock）、`_warning_lock`（129，Lock）、`_operation_pool`（135） | RLock、Lock、`ThreadPoolExecutor(max_workers=4)` | 每 MCPService（进程单例） | 进程生命周期；`close()`（685-688）用 `shutdown(wait=False, cancel_futures=True)` | observed |
| `angelus.mcp.bridgeStart` | `angelus/modules/mcp_module/service.py` 的 `_BridgeStart`（60-71）：`future`（70）+ `cancelled`（71）；登记表 `_bridge_starts`（128）由 `angelus.mcp.service` 的 `_lock` 保护 | `concurrent.futures.Future` + 布尔取消位（**不是互斥锁**） | 按 key `(session_id, fingerprint)` 一个在飞槽位 | 起始期间存在；成功/失败后都在 604-606 摘除；`_detach_bridges` 只置 `cancelled`（652-654） | observed |
| `angelus.jsonStore.writer`（本模块视图；家族权威定义在父文档） | `angelus/modules/mcp_module/store.py`：`_catalog_lock`（76）、`_pending_lock`（77）、`_secret_lock`（480-482）、bindings 句柄（169、320 现场新建） | 共享叶子写锁家族；每次借用得到 `PooledLock` 代理（**不是互斥体本身**） | 4 类文档键：`settings/mcp-servers.json`、`secrets/mcp/<id>.json`（每 server 一键）、`sessions/<id>/mcp-bindings.json`（每 Session 一键）、`secrets/mcp-oauth-pending.json`；键 = `os.path.normcase(str(path.resolve()))` | 池在 `angelus/modules/settings_module/json_store.py:162`；条目按 LRU 淘汰，被持有或等待的条目不淘汰（`angelus/lock_pool.py:188-203` 的 `_prune`） | observed |

## 本轮变更摘要（相对上一版文档）

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| `MCPStore` 接入共享叶子写锁：写路径从「无锁直写 `write_json`」变为「读-改-写整段持有该文档的 `document_write_lock`」；经核实用的**全部是 `document_write_lock`**，`publish_json` 在本模块出现 0 次 | 上一版「`MCPStore` 完全无锁、写者之间无串行」的**覆盖缺口关闭**；`write_json` 的 4 个调用点（345、390、437、464）现在都在一个锁块内 | `angelus/modules/mcp_module/store.py:76-77,169,320,389,436,463` |
| `runtime.py` 新增按 key 回收：`_reclaim`（145-152）、`detach`（154-182）、`drop`（184-202），且 `ensure_ready` 在 `start()` 失败时回收自己创建的实例（141） | 「启动失败 / 被 `invalidate` 撤销的 runtime 长期占住 `_runtimes` 键」的泄漏已修；manager 锁获取点由上一版的 2 处变为 3 处（129、177、205） | `angelus/modules/mcp_module/runtime.py:128-143,145-152,154-182,184-202` |
| `service._start_bridge` 的 `finally` 把「摘 start 槽位 + 按 `cancelled` 决定发布/丢弃 + 摘掉本次不会发布的 runtime」合成**一个**服务锁块（604-627），close / drain 仍在锁外（631-634） | 服务锁内新增一次 manager 记账锁获取（625）→ 新增本地边 `angelus.mcp.service → angelus.mcp.runtime`；「服务锁内无 close / join / 阻塞」的结论不变，范围更明确 | `angelus/modules/mcp_module/service.py:598-634` |
| service 行号整体漂移（649 行 → 719 行；`_BRIDGE_START_WAIT` 由 39 变为 45，`_BridgeStart` 由 55-65 变为 60-71）；服务锁 14 处、告警锁 4 处的处数不变，最长服务锁块由 11 行变为 24 行（604-627） | 全部获取点、临界区跨度、常量与字段行号重核 | `angelus/modules/mcp_module/service.py:45,60-71,126-135,139-660` |

## 各家族细节

### `angelus.mcp.bridge`

- 跨线程桥：`_run_loop`（229）在 `angelus-mcp` 线程里跑 asyncio 循环；调用线程通过 `asyncio.run_coroutine_threadsafe(...)`（240、311、588、613）提交协程。
- 阻塞等待（observed，均在锁外）：`_owner_future.result(timeout=...)`（279）、`future.result()`（317）、`.result(timeout=120)`（590、616）、`_thread.join(timeout=...)`（284）、`_ready.wait(timeout=120)`（241）。
- `_calls_lock` 获取点（6 处）：217、299、314、319、702、715（块 217-219、299-300、314-315、319-320、702-703、715-719）；`_warnings_lock`（3 处）：212、522、541（块 212-213、522-523、541-542）。
- **已定性（observed，缩进核对）**：`future.result()`（317）**不在** `with self._calls_lock:`（314）块内——314 的 `with` 体只含 315；319-320 的块只做 `discard`。因此「持 `_calls_lock` 等事件循环」不成立。
- 粒度评估：**紧凑**。两块锁内只有内存 dict/set 更新。
- 本轮说明：`angelus/modules/mcp_module/bridge.py` 未被本轮改动，上述行号与上一版一致（observed）。本模块新增的 runtime 回收逻辑不改变本家族任何边，只改变「谁在何时调用 `close()`」——所有调用点都在锁外，见下文。

### `angelus.mcp.runtime`

- `MCPRuntime._lock`（57）保护 `_active_calls`（59）、`_state`（60）、`_error`（61）；`_drained`（58）用于排空等待：`with self._drained: ... wait_for(lambda: self._active_calls == 0, timeout=timeout)`（104-108）→ `Condition.wait()` 期间**释放**锁。
- runtime 侧获取点（9 处，本轮复核一致）：66、71、75、81、86、91、98、104、117（98 与 104 的 `with self._drained` 取的是同一把 `_lock`）。
- manager 侧获取点（3 处）：`ensure_ready`（129）、`detach`（177）、`drain`（205）；跨度 129-133、177-182、205-213。
- 锁内 I/O 或阻塞：除 110-115 的超时日志（`_LOGGER.warning`，handler 可能落盘：inferred）外无 I/O；`bridge.start()`（79）的 120s 握手与 `bridge.close()`（84、116）的 `join` 都在锁外（observed）。
- **按 key 回收（本轮新增，observed）**：
  - `detach(key, *, expected=None)`（154-182）：块内只做「按 `expected` 校验所有权 + `pop`」（177-182），**不 drain**，因此允许在调用方的临界区内执行（方法文档字符串 160-176 明确该意图）。`expected` 把回收权绑定到调用方自己创建的实例，慢启动的旧尝试不会摘掉新尝试已发布的 runtime（179-181）。
  - `drop(key, *, expected=None, timeout=5.0)`（184-202）：先 `detach`（198），再**在 manager 锁外** `runtime.drain(timeout=timeout)`（201）。
  - `_reclaim(key, runtime)`（145-152）：包装 `drop` 并把清理期的 `Exception` 降级为告警（150-152），保证调用方看到的是**启动失败本身**而不是清理异常。
  - `ensure_ready` 的失败回收（136-142）：`runtime.start()`（135）抛错 → `_reclaim(key, runtime)`（141）→ 重新抛出。被回收的 runtime 达不到任何调用方，因此不会再从缓存里被交出去（源码注释 137-140）。
  - 服务侧对应回收：`_start_bridge` 在 615-627（服务锁内）`detach(runtime_key, expected=owned_runtime)`，在 633-634（锁外）`stale_runtime.drain()`。触发条件是「本次尝试没有发布 bridge 但确实创建了 runtime」——典型场景是 `invalidate()` 在本尝试 `ensure_ready` 之前就已经排空过 `_runtimes`（源码注释 616-624）。
- 嵌套获取（observed）：manager 的 `with self._lock:`（129-133）块内 131 读 `runtime.state` → 该 property（64-67）取 runtime 侧 `_lock`，构成同一 ID 的跨实例嵌套（manager 实例 → runtime 实例）；反向静态未见。`detach`（177-182）与 `drain`（205-213）的块内不调用任何 runtime 方法，故**不**产生 manager → runtime 的二次嵌套。
- 粒度评估：**紧凑**。三个 manager 块只含 dict 查询/弹出、一次属性读取（131）与一次构造（133）。
- 建议（proposed，不改码）：`drain()` 的 110-115 日志可移到 `with` 块外（先把 `_active_calls` 取值到局部变量）。等价性：日志不影响状态；风险：日志中的计数与超时瞬间的真实值可能相差一次并发 `lease()`。
- 风险提示（observed 结构 / inferred 时长）：`_reclaim` 与 `_start_bridge` 的 634 都会走 `runtime.drain()` → `bridge.close(timeout=5.0)`（116）→ `_thread.join`（`angelus/modules/mcp_module/bridge.py:284`）。这些调用现在全部发生在服务锁与 manager 锁之外，因此不会延长任何临界区；代价是失败路径上会多出一次有界关闭（未测量实际耗时）。

### `angelus.mcp.service`

- 受保护状态（observed）：`_lock`（`angelus/modules/mcp_module/service.py:126`，RLock）保护 `_revision`（133）、`_operations`（134）、`_bridges: dict[(session_id, fingerprint), MCPToolBridge]`（127）、`_bridge_starts: dict[(session_id, fingerprint), _BridgeStart]`（128）；`_warning_lock`（129，Lock）保护 `_reported_warnings`（130，含 64 条 LRU 淘汰，379-380）与 `_warning_cache`（131）。`_runtimes`（132）由 `angelus.mcp.runtime` 的 manager 锁保护，不属本 ID；`_operation_pool`（135）不是锁。
- `_lock` 获取点（14 处，observed）：139、143、161、166、172、176、204、214、222、292、542、584、604、645。跨度：139-140、143-147、161-162、166-168、172-174、176-178、204-205、214-215、222-223、292-293、542-550、584-585、604-627、645-654。最长 24 行（604-627）。
- `_warning_lock` 获取点（4 处，observed）：374、426、508、655；跨度 374-383、426-430、508-509、655-660。
- **服务锁内无 I/O、无等待（observed，本轮复核仍然成立）**：最长块 604-627 的内容只有 `_bridge_starts.pop`（605-606）、按 `start.cancelled` 的布尔判定与 `_bridges` 赋值（607-614）、以及 615-627 的 `self._runtimes.detach(...)`；`detach` 自身的 manager 块（177-182）也只做 dict 操作。`ensure_ready`（592，含 120s 握手）在 584-585 那个小块**之外**；`discarded.close()`（632）与 `stale_runtime.drain()`（634）在 604-627 块之外。
- 单飞语义（observed，`angelus.mcp.bridgeStart`）：
  - 认领：542-550 在锁内判「已缓存 → 直接返回（544-545）/ 已有在飞启动 → 跟随（547 的 `leader = start is None` 为 `False`）/ 都没有 → 新建 `_BridgeStart` 并登记（548-550）」。
  - 跟随：555 `start.future.result(timeout=_BRIDGE_START_WAIT)`（`angelus/modules/mcp_module/service.py:45`，180.0s，大于 `_ready.wait(timeout=120)` + 有界关闭）**在锁外**等待；`TimeoutError` 于 556-558 转成告警文本。
  - 撤销检查：584-585 在锁内读 `start.cancelled`；为真则 586-589 直接以 `_BRIDGE_CONFIG_CHANGED` 结束，不做远程握手。
  - 发布：`_start_bridge` 的 `finally`（598-634）先在 604-627 的锁内摘槽位（605-606）、按 `cancelled` 决定「丢弃并在 632 锁外 close」（608-612、631-632）或「写入 `_bridges`（614）」，再在 628-629 于**锁外** `start.future.set_result((bridge, error))` 唤醒跟随者（`if not start.future.done()` 守卫）。
  - 失败不缓存：`_bridges` 只在成功且未被取消时写入（614），所以失败后下一次调用会重试。
  - 取消：`_detach_bridges` 在锁内把该 session 的 `start.cancelled = True`（652-654）；`_start_bridge` 读同一标志（585、608）。
- `invalidate` / `close` 的拆分（observed）：
  - `_detach_bridges`（637-661）：锁内只做记账——按 `session_id` 过滤键、`pop` 出 `_bridges`（646-651）、把匹配的 `start.cancelled` 置真（652-654）；随后在 `_warning_lock`（655-660）清该 session 的告警缓存；返回被摘下的 bridge 元组，**不 close**。
  - `_release_bridges`（663-676）：无任何锁；逐个 `bridge.close(timeout=timeout)`（672），再按 `session_id` 选择 `self._runtimes.close(...)`（674）或 `self._runtimes.drain(server_id=session_id, ...)`（676）；后两者的 manager 锁块只在 205-213 做弹出，`runtime.drain`（214-215）也在锁外。
  - `invalidate`（678-683）本身没有临界区：`_release_bridges(session_id, self._detach_bridges(session_id), timeout=timeout)`（681-683）。
  - 命名提醒（observed）：`MCPRuntimeManager.drain` 的形参名是 `server_id`（`angelus/modules/mcp_module/runtime.py:204`），但 `_start_bridge` 用的是 `MCPRuntimeKey(key[0], key[1])`（581），而 `key[0]` 是 **session id** → 676 传 `server_id=session_id` 与键一致。这是历史命名，不是缺陷；读代码时勿误判为「按 server 排空」。
- `replace_bindings`（257-301）的临界区构成（observed）：`console.transaction()`（273 取得、276 进入）→ `idle_edit()`（277 取得、279 进入）→ `with guard:`（279-301）内做：已知 Agent 集合（280 → `binding_targets` → `_agent_participation` 的 `console.blueprint()`，234）、读旧绑定（281-284）、校验（285-288）、`store.write_bindings`（289，内取该 Session 的文档写锁）、`session.runtime_agents_dirty = True`（290）、`detached = self._detach_bridges(session_id)`（291，内取服务锁 645）、`self._lock` 内 `_revision += 1`（292-293）。`finally`（298-300）里 `self._release_bridges(session_id, detached)` 在**两层 guard 都已释放之后**执行 → close 的 `join` 与 runtime 排空不再延长 console / 准入临界区（方法文档字符串 262-269 与 299 注释明确该意图）。异常分支 294-297 把 `workflow_locked` 映射为 `MCPToolError`。
- 未覆盖该锁的读写（observed）：`_runtimes`（132）不经本锁；`snapshot()`（180-194）经 `revision()`（137-140）短路取锁；`binding_targets`（236-246）不取本锁；store 的写（203、213、221、329）不取本锁。
- 异常与取消（observed）：`_start_bridge` 的 `finally` 保证「槽位摘除 + 唤醒跟随者」在非 `Exception` 中断下也执行（599-601 把 error 补成文本）；`_operation_pool` 的 `_run_operation`（165-178）三处短锁分别写 `running`（166-168）/ `failed`（172-174）/ `completed`（176-178），`action()`（170）在锁外。
- 粒度评估：**紧凑**。14 个 `_lock` 块与 4 个 `_warning_lock` 块内均无 I/O、无等待、无外部回调；604-627 是记账 + 一次 manager 记账锁。
- 风险与 unresolved：
  1. **同线程自等待（潜在，未复现）**：`_obtain_bridge` 若在同一次调用链里对**同一 key** 重入（先在 548-550 登记为 leader，随后在更深调用里再次进入 542 见 `start` 非 `None`），跟随分支会在 555 等自己最多 180s。当前静态路径（`tools()` → `_obtain_bridge` → `_start_bridge` → `runtime.ensure_ready` → `bridge.start()` → `_discover_all`）未见回调 `MCPService.tools`，故未观察到该路径；属待验证的潜在自等待，建议检测方式：给 `_BridgeStart` 记录 owner 线程 id（对照实现见 `_PluginJob.owner`，`angelus/modules/plugin_module/manager.py:135`）。
  2. **180s 等待上界**：跟随者在 555 的等待上界 180s（`angelus/modules/mcp_module/service.py:45`）取决于 leader 侧 `_ready.wait(timeout=120)`（`angelus/modules/mcp_module/bridge.py:241`）与其后的有界关闭；本轮起失败路径还会多出 `ensure_ready` 的 `_reclaim` → `drain` → `bridge.close(timeout=5.0)`（`angelus/modules/mcp_module/runtime.py:201`、116）以及 `_start_bridge` 的 632/634 两次有界关闭。若 leader 侧出现未预期的长耗时（例如 `_discover_all` 对多服务器串行握手），跟随者会超时并转成 `runtime_failed` 告警，而 leader 稍后仍会成功发布 bridge（observed 代码路径；实际耗时未测量）。
  3. **`_warning_cache` 的清理口径**：`_detach_bridges` 按 `key[0] == session_id` 清缓存（656-660），与 `_obtain_bridge` 的 key 形状 `(session_id, fingerprint)`（420 构造）一致（observed）。
  4. **`detach` 的 `expected` 是所有权不变量**：`_start_bridge` 传 `expected=owned_runtime`（626）；若某处漏传，`detach` 的判定会退化为「只看键」（179），可能摘走新尝试刚发布的 runtime。静态未见漏传点（`drop` / `_reclaim` 内部都传，148、198），此处作为不变量提醒（observed）。

### `angelus.mcp.bridgeStart`

- 定义：`_BridgeStart`（`angelus/modules/mcp_module/service.py:60-71`）——`future: Future[tuple[bridge|None, error|None]]`（70）+ `cancelled: bool`（71）。**它不是互斥锁**：没有 `acquire` / `release`，只有「槽位存在即有人在启动」的约定；登记表由 `angelus.mcp.service` 的 `_lock` 保护。
- 实例范围 / 键：每 `(session_id, fingerprint)` 一个在飞槽位（key 由 420 的 `key = (session_id, fingerprint)` 构造）；同一 key 的并发调用共享同一个 `Future`。
- 接触点（observed）：542-550（登记）、584-585（读 `cancelled`）、605-606（摘除）、608（读 `cancelled`）、614（发布 `_bridges`）、628-629（`set_result`，锁外）、652-654（置 `cancelled`）。
- 等待关系：跟随线程 wait-for leader 线程（555 的 `future.result(timeout=180.0)`）；leader 在 629 唤醒。等待期间**不持**任何 Angelus 锁。
- 粒度评估：不适用（非互斥对象）。其所在的 `angelus.mcp.service` 临界区块（542-550、584-585、604-627、645-654）均不含 I/O 与等待。

### `MCPStore` 的文档写锁（`angelus.jsonStore.writer` 家族，本模块视图）

- 家族归属（observed）：`MCPStore` 不自建池，全部经 `document_write_lock`（`angelus/modules/settings_module/json_store.py:165-195`）从共享池 `_WRITER_LOCKS`（162）借用条目；键归一化在 195（`os.path.normcase(str(path.resolve()))`）。家族定义、池语义与跨模块嵌套的权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)。**本文件不为它另立 lock ID**。
- 「是 `document_write_lock` 还是 `publish_json`」（本轮核实，observed）：**全部是 `document_write_lock`**，`publish_json`（`angelus/modules/settings_module/json_store.py:231-241`）在该文件出现 0 次。四处 `write_json` 调用点（345、390、437、464）都在一个已取得的文档写锁块内；`write_pending`（386-396）对 `_pending_lock` 的用法与 `publish_json` 等价（同一个键），并且额外在锁内做 `chmod(0o600)`（392）。
- 4 个键的句柄来源、获取点与跨度（observed）：

| 文档键 | 句柄来源 | 获取点 | 临界区跨度 |
|---|---|---|---|
| `settings/mcp-servers.json` | `_catalog_lock`（76，`__init__` 缓存一次） | 100、116、155、184、213、436（`_write`，被前 5 处重入） | 100-105、116-150、155-158、184-194、213-251、436-439 |
| `secrets/mcp/<id>.json` | `_secret_lock(server_id)`（480-482，**每次调用返回新句柄**） | 119、160、216、463（`_write_secret`） | 119-150、160-162、216-251、463-470 |
| `sessions/<id>/mcp-bindings.json` | `document_write_lock(self._binding_path(...))`（169、320 现场借用） | 169（`remove` 的逐 Session 循环）、320（`write_bindings`） | 169-175、320-345 |
| `secrets/mcp-oauth-pending.json` | `_pending_lock`（77） | 389 | 389-396 |

- 锁内 I/O（observed）：每个块内都有一次整文件读（`read_json`）和/或一次 `write_json`（`mkstemp` + `flush` + `os.fsync` + `os.replace` + POSIX 目录 `fsync`，`angelus/modules/settings_module/json_store.py:198-228`）；463-470 与 389-396 还各含一次 `chmod`。这正是该家族的设计职责（锁即 fsync 边界），不是可移出的读操作。
- 重入与键一致（observed）：`_write`（436）重入 `_catalog_lock`；`_write_secret`（463）重入 119 / 216 已持有的 `_secret_lock(server_id)`；`remove` 的 169 → 175 重入同一 bindings 锁。三处都是**同一线程、同一归一化路径键**，重入由 `PooledLock` 代理的底层 `threading.RLock` 完成（条目里的 RLock 在 `angelus/lock_pool.py:89`；代理类 `PooledLock` 在 `angelus/lock_pool.py:206`，`__enter__` 238 / `acquire` 251 负责「pin 条目 → 取锁」，`_release_one` 345 负责「释放 → 取消 pin」）。
- 句柄 ≠ 互斥体（observed）：`_catalog_lock` / `_pending_lock` 是缓存在 store 生命周期内的**句柄**（空闲时不占池条目，句柄文档 173-180）；`_secret_lock` 每次返回**新句柄**。两者都靠句柄在 `__enter__` 时按 key 重新解析条目（`angelus/lock_pool.py:151-186` 的 `_pin`），故同键的任意多个句柄共享同一互斥体（`angelus/lock_pool.py:207-216` 的 `PooledLock` 文档字符串）。`_secret_lock` 的类型注解仍写 `-> threading.RLock`（480），实际返回 `PooledLock`——注解过期，无行为影响（`PooledLock.__getattr__` 代理其余 RLock 属性）。
- 锁序（observed）：catalog 锁**先**、secret 锁**后**，只有这一个方向（116→119、213→216）；`remove`（155-158 → 160-162 → 169-175）是三个**串行**块，不是嵌套；全文件未见「持 secret 锁取 catalog 锁」或「持 bindings 锁取 catalog 锁」的路径。
- 跨文档原子性（observed，本轮新增的注意点）：`create`（100-105 之后 106）把 catalog 与 secret 文档分成两个独立临界区；`remove`（155-175）分成 catalog / secret / 每 Session 三个。因此并发读者可能看到「catalog 已有条目、secret 文档尚未写入」的中间态；`_secret`（441-453）在文档缺失时返回默认 `MCPSecrets()`，所以中间态是「无凭据 server」而不是读取错误（静态可见；未做并发探测）。
- 与 `angelus.mcp.service` 锁的关系（observed）：`create_server`（203）、`replace_server`（213）、`remove_server`（221）、`probe`（329）都在服务锁**之外**做 store 写；唯一的「宿主状态锁 → writer 锁」形态来自 `replace_bindings` 的 289，而它在 `angelus.console.state` 事务（276）与 `angelus.admission.sessionExecutor`（279）之内——见「顺序约束」与下文「覆盖缺口」的约定冲突条目。

## 本地边

| From | Relation | To | 模式 / 实例约束 | 条件 / 持有区间 | 源码 | 等级 |
|---|---|---|---|---|---|---|
| `angelus.mcp.bridgeStart` | wait-for | leader 线程 | 同一 key | 555 `future.result(timeout=180.0)`，不持锁；leader 在 629 唤醒 | `angelus/modules/mcp_module/service.py:555,629` | observed |
| `angelus.mcp.service` | （同 ID 内）保护 `angelus.mcp.bridgeStart` 登记表 | `_bridge_starts` | 同一 service | 542-550、584-585、604-606、645-654 | `angelus/modules/mcp_module/service.py:542,584,604,645` | observed |
| `angelus.mcp.service` | acquire-while-held | `angelus.mcp.runtime`（manager 记账锁） | 同一 service → 同一 manager 单例 | 604-627 块内 625 的 `self._runtimes.detach(...)` → manager 块 177-182（只做 dict 查询/弹出） | `angelus/modules/mcp_module/service.py:604-627,625`；`angelus/modules/mcp_module/runtime.py:177-182` | observed |
| `angelus.mcp.service` | （close / drain 在锁外） | `angelus.mcp.bridge` / `angelus.mcp.runtime` | 同一 service | 604-627 块外：632 `discarded.close()`、634 `stale_runtime.drain()`；`_release_bridges`（663-676）无锁：672 close、674/676 manager close/drain | `angelus/modules/mcp_module/service.py:632,634,663-676` | observed |
| `angelus.mcp.runtime` | reentrant acquire | 自身（manager → runtime 跨实例） | 同一 manager → 某一 runtime | 129-133 内 131 读 `runtime.state`（64-67） | `angelus/modules/mcp_module/runtime.py:129-133,66` | observed |
| `angelus.mcp.runtime` | condition-wait | 活动调用排空 | 同一 runtime | 104-108 `wait_for(..., timeout=timeout)`，等待期释放锁 | `angelus/modules/mcp_module/runtime.py:98-108` | observed |
| `angelus.mcp.bridge` | wait-for | bridge 事件循环 | 同一 bridge | `run_coroutine_threadsafe(...).result(timeout=120)`（均在 `_calls_lock` 之外：317、590、616） | `angelus/modules/mcp_module/bridge.py:311-317,588-616` | observed |
| `angelus.mcp.bridge` | wait-for | `angelus-mcp` 线程 | 同一 bridge | `close()` → `join(timeout=...)`（284） | `angelus/modules/mcp_module/bridge.py:284` | observed |
| `angelus.mcp.service` | dispatch-wait | `angelus-mcp-op` 线程池 | 每 service | `_operation_pool.submit`（151、156）；未见 `.result()` 阻塞 | `angelus/modules/mcp_module/service.py:151,156` | observed |
| `angelus.mcp.service` | （不嵌套） | `angelus.jsonStore.writer` | — | store 写点 203、213、221、329 都在服务锁外；`replace_bindings` 的 289 在 console / 准入之内，但**不在**服务锁内（服务锁要到 291、292 才取） | `angelus/modules/mcp_module/service.py:203,213,221,289,291-292,329` | observed |

**已排除（本轮复核）**：上一版记录的两条嵌套——`angelus.mcp.service → angelus.mcp.runtime`（`ensure_ready` 在服务锁内）与 `angelus.mcp.service → bridge.start() / _ready.wait` ——**仍不成立**：`ensure_ready`（592）在 584-585 那一小块之外，`_start_bridge` 的阻塞段 591-595 与 630-634 都不持服务锁（observed）。本轮新增的服务锁 → manager 记账锁（625）**不**包含任何阻塞调用。

## 顺序约束

| 等级 | 规则 | 依据 |
|---|---|---|
| observed | `angelus.console.state → angelus.admission.sessionExecutor → angelus.mcp.service`（console 事务 276 → 准入 279 → 服务锁 292；`_detach_bridges`（291）在准入块内先取一次服务锁 645） | `angelus/modules/mcp_module/service.py:276,279,291,292`（跨子模块权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)） |
| observed | `_release_bridges`（close/drain）必须在 console 事务与准入 guard 都释放之后执行 | `angelus/modules/mcp_module/service.py:298-300` |
| observed | `angelus.mcp.service` 的 `_lock` 在 `_obtain_bridge` / `_start_bridge` / `_release_bridges` 的阻塞段内**不持有** | `angelus/modules/mcp_module/service.py:542-555,591-595,630-634,671-676` |
| observed | `angelus.mcp.service → angelus.mcp.runtime`（manager）方向固定；服务锁内只允许 `detach` 这类记账方法（不得在服务锁内调 `ensure_ready` / `drop` / `drain`） | `angelus/modules/mcp_module/service.py:625`；`angelus/modules/mcp_module/runtime.py:154-182` |
| observed | `angelus.mcp.runtime` 的实例嵌套方向恒为 manager → runtime | `angelus/modules/mcp_module/runtime.py:129-133,66` |
| observed | `angelus.jsonStore.writer` 的键内锁序只有 catalog → secret 一个方向 | `angelus/modules/mcp_module/store.py:116,119,213,216` |
| observed（**与家族约定冲突**） | 存在 `angelus.console.state → angelus.jsonStore.writer` 与 `angelus.admission.sessionExecutor → angelus.jsonStore.writer` 的嵌套（`store.write_bindings` 在 289 被调用，处于两层 guard 之内）。`angelus/modules/settings_module/json_store.py` 的 Ordering rule（189-193）要求「持 writer 锁时不得再取任何其它 Angelus 锁，调用方必须先释放自己的状态锁」，而 `angelus/modules/mcp_module/store.py` 的 316-319 明确接受 `state lock -> writer lock`；两份文档措辞不一致，需由 [../LOCK_RELATION.md](../LOCK_RELATION.md) 裁定 | `angelus/modules/mcp_module/store.py:316-319`；`angelus/modules/settings_module/json_store.py:189-193`；`angelus/modules/mcp_module/service.py:276,279,289` |
| proposed | `_BridgeStart` 应记录 owner 线程 id，与 `_PluginJob.owner` 同构，以把「同线程自等待」从潜在风险降为显式错误 | 见「`angelus.mcp.service`」小节的第 1 条风险 |

## 临界区与锁粒度

- 审计范围：`angelus/modules/mcp_module/bridge.py`、`angelus/modules/mcp_module/runtime.py`、`angelus/modules/mcp_module/service.py`、`angelus/modules/mcp_module/store.py` 的静态逐行阅读（工作树 HEAD `2d7a8ca` + 未提交改动）；**未执行**任何运行时测量，因此本节的阻塞结论来自调用链与缩进，不含耗时、实例数或竞争频率数据。
- 临界区跨度按源码缩进判定：从 `with` 行到与之同缩进的下一行之前（`return` 若在块内则计入跨度）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.mcp.bridge` | `_calls`（agent → 在飞 future 集合，190）、`_active_server_agents`（server → 活跃 agent 集合，199）；`_warnings`（启动告警列表，186） | `_calls_lock` 217, 299, 314, 319, 702, 715；`_warnings_lock` 212, 522, 541 | 217-219, 299-300, 314-315, 319-320, 702-703, 715-719；212-213, 522-523, 541-542 | 无（`future.result()` 317 在 `with` 之外） | 紧凑 | observed |
| `angelus.mcp.runtime` | runtime 侧 `_state`、`_error`、`_active_calls`（59-61）；manager 侧 `_runtimes` 键值表（126） | runtime 侧 66, 71, 75, 81, 86, 91, 98, 104, 117；manager 侧 129, 177, 205 | 66-67, 71-72, 75-77, 81-83, 86-87, 91-94, 98-101, 104-115, 117-118；129-133, 177-182, 205-213 | 104-115 的 `wait_for(...)`（108）在等待期释放锁；110-115 写日志（inferred 可能落盘）；其余块无 I/O | 紧凑 | observed |
| `angelus.mcp.service` | `_revision`（133）、`_operations`（134）、`_bridges`（127）、`_bridge_starts`（128）；`_reported_warnings`（130）、`_warning_cache`（131） | `_lock` 139, 143, 161, 166, 172, 176, 204, 214, 222, 292, 542, 584, 604, 645；`_warning_lock` 374, 426, 508, 655 | 139-140, 143-147, 161-162, 166-168, 172-174, 176-178, 204-205, 214-215, 222-223, 292-293, 542-550, 584-585, 604-627, 645-654；374-383, 426-430, 508-509, 655-660 | 无（`ensure_ready` 592 / `bridge.close` 632 / `drain` 634 全部在锁外；604-627 内唯一外部调用是 manager 记账锁） | 紧凑 | observed |
| `angelus.mcp.bridgeStart` | 非互斥：`future`（70）与 `cancelled`（71）；登记表 `_bridge_starts`（128） | 无锁获取（其字段由 `angelus.mcp.service` 的 542 / 584 / 604 / 645 四处保护） | 不适用（无自有临界区） | 555 的 `future.result(timeout=180.0)` 在锁外等待；629 的 `set_result` 在锁外 | 不适用（非互斥对象） | observed |
| `angelus.jsonStore.writer`（本模块视图） | 4 个 JSON 文档的「读-改-写 → fsync → replace」整段（`_catalog_lock`、`_pending_lock`、`_secret_lock`、bindings 句柄） | `angelus/modules/mcp_module/store.py`：100, 116, 155, 184, 213, 436；119, 160, 216, 463；169, 320；389 | 100-105, 116-150, 155-158, 184-194, 213-251, 436-439；119-150, 160-162, 216-251, 463-470；169-175, 320-345；389-396 | 有：每块内一次整文件读 +（或）一次 `write_json`（`mkstemp`/`fsync`/`os.replace`/目录 `fsync`，`angelus/modules/settings_module/json_store.py:198-228`）；463-470 与 389-396 还各含一次 `chmod` | 「按设计偏大」（锁即 fsync 边界） | observed |

### 跨子模块引用（不在本文件登记权威边）

- `replace_bindings` 的 `console → 准入 → service` 顺序与 `angelus.admission.sessionExecutor` 的临界区范围，权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)。
- `console → writer` 与 `admission → writer` 的嵌套（本轮由 `MCPStore` 接入写锁而出现）同样应登记在 [../LOCK_RELATION.md](../LOCK_RELATION.md) 与 `angelus/modules/LOCK_RELATION.md`；本文件只记录 `angelus/modules/mcp_module/store.py` 侧的锁序事实。
- `bridge.close()` 的 `_thread.join(timeout=5.0)`（在 `_release_bridges` 内）不再延长 console / 准入临界区（observed，`angelus/modules/mcp_module/service.py:298-300` 与 672）。

### 覆盖缺口（不是锁，但影响本模块的持久化顺序）

| 观察 | 说明 | 等级 |
|---|---|---|
| 无锁直写已消除（本轮更正） | `MCPStore` 的 4 个 `write_json`（345、390、437、464）现在全部位于一个文档写锁块内；上一版「`MCPStore` 完全无锁，只有 `write_json` 自身的原子替换」条目**关闭** | observed |
| OAuth pending 文档的读-改-写仍跨两个临界区 | `angelus/api/mcp.py` 的 `_pending`（23-25）是无锁读，`_write_pending`（26-28）是单独的整文档写；88（connect 追加事务）与 95（callback 删一个 state）都在两次调用之间改字典。`MCPStore.write_pending`（386-396）只序列化「写」这一段，因此并发 connect / callback 可能互相覆盖（丢一条事务或丢一次删除） | observed（静态；未复现） |
| 建议（proposed，不改码） | 给 pending 文档加一个「锁内读-改-写」的 store 方法（例如 `update_pending(mutate)`，内部 `with self._pending_lock:` 后再 `read_pending` + `write_pending`），API 层只调它。等价性：键与写入内容不变，只是把读也纳入同一临界区；风险：`chmod`（392）也会落在同一块内，持锁时间略增 | proposed |
| 跨文档原子性 | catalog 与 secret 文档在 `create`（100-105 / 106）与 `remove`（155-158 / 160-162）里分属不同临界区，读者可能看到「有条目无凭据」的中间态（`_secret` 441-453 的默认值使其可读） | observed |
| 与 `replace_bindings` 的关系 | 服务侧的串行来自 `angelus.console.state → angelus.admission.sessionExecutor` 两层 guard（`angelus/modules/mcp_module/service.py:276,279`）：它把「绑定校验 + `store.write_bindings`（289）」与执行启动互斥。`create_server`/`replace_server`/`remove_server`（203、213、221）在服务锁外调 store，但**现在**各自都在对应文档的 writer 锁内完成读-改-写，写者之间已按文档串行（本轮的修复） | observed |

### 本节新增的 observed 事实（供汇总）

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.mcp.bridgeStart` | wait-for | leader 线程 | 555 跟随等待，锁外，上界 180s | `angelus/modules/mcp_module/service.py:45,555,629` | observed |
| `angelus.mcp.service` | acquire-while-held | `angelus.mcp.runtime`（manager 记账锁） | 604-627 块内 625 的 `detach`；不含任何阻塞调用 | `angelus/modules/mcp_module/service.py:604-627,625` | observed |
| `angelus.mcp.service` | （无阻塞嵌套） | `angelus.mcp.runtime` | `_start_bridge` 在锁外调 `ensure_ready`（592） | `angelus/modules/mcp_module/service.py:584-595` | observed |
| `angelus.mcp.service` | （close / drain 在锁外） | `angelus.mcp.bridge` | 632 `discarded.close()`、634 `stale_runtime.drain()`；`_release_bridges`（663-676）无锁 | `angelus/modules/mcp_module/service.py:632,634,663-676` | observed |
| `angelus.mcp.runtime` | （按 key 回收） | 自身（manager 条目） | `ensure_ready` 失败 → `_reclaim`（141）→ `drop` → `detach` + 锁外 `drain`；`_start_bridge` 失败/被撤销 → `detach`（625）+ 锁外 `drain`（634） | `angelus/modules/mcp_module/runtime.py:136-152,184-202`；`angelus/modules/mcp_module/service.py:615-634` | observed |
| `angelus.jsonStore.writer`（本模块视图） | （写者间串行） | 4 个 MCP 文档 | `document_write_lock`（**不是** `publish_json`）覆盖各自的读-改-写整段 | `angelus/modules/mcp_module/store.py:100,116,119,155,160,169,213,216,320,389,436,463` | observed |
| `angelus.console.state` / `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.jsonStore.writer` | `replace_bindings` 289（两层 guard 之内） | `angelus/modules/mcp_module/service.py:276,279,289` | observed（**与 writer 锁的叶子约定冲突**，需父文档裁定） |
