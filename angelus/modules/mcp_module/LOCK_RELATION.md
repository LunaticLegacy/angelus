# mcp_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)（跨子模块边以父文档为准）
- 范围：`angelus/modules/mcp_module/`（`bridge.py`、`runtime.py`、`service.py`、`store.py`）。
- 状态 **updated**（本轮同步 41a00b2「按精确实例失效」：`_detach_bridges` 在服务锁内原子摘除 bridge + cache 条目 + 对应 runtime 实例、`MCPRuntimeManager.detach_matching`、`MCPRuntime.start()` 的 STARTING 守卫，并重核 `runtime.py` / `service.py` 全部行号）。
- 证据基线：工作树 HEAD `608688c`（`git status --short` 只列外部子模块 `llmfetcher`，本子树无未提交改动）。本轮**逐行重读**并重新核定行号：`angelus/modules/mcp_module/runtime.py`（41a00b2，+55/-5）、`angelus/modules/mcp_module/service.py`（41a00b2，+124/-37）。`angelus/modules/mcp_module/bridge.py` 自文档基线提交 `d7cf992` 起未改动（`git diff --stat d7cf992 HEAD` 确认）→ 其锁 ID、行号与结论按「未改动 → 复核」处理，复核一致（observed）。**R5-5 起 `angelus/modules/mcp_module/store.py` 已改动**（写路径全部改走 writer 叶子锁、`replace` 增加唯一名校验 `_ensure_unique_name`（162 调用、528 定义）），其行号已按当前源码整体重锚。
- 本轮同时重核了本文件引用的**外部**证据行号：`angelus/lock_pool.py` 在 72a2bdc 插入 `_MISSING` 哨兵（+6 行）→ 本文件内所有 lock_pool 行号已整体更新；`angelus/modules/settings_module/json_store.py` 在 R5-2/R5-5 有改动（`document_write_lock` 249-282、`write_json` 285-318、`publish_json` 320-330、例外清单 24-28），本文件内对它的引用已同步重锚；`angelus/api/mcp.py`、`angelus/modules/application_module/session_service.py` 未改动，引用行号一致。
- 手段：静态逐行阅读 + 缩进判定。**未运行**线程转储、压力测试或死锁复现；不含耗时、实例数或竞争频率测量，不声明死锁自由。41a00b2 一并提交的回归测试 `tests/test_mcp_invalidation_scope.py` 本轮**未执行**，仅作为行为意图的旁证引用。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.mcp.bridge` | `angelus/modules/mcp_module/bridge.py`：`_calls_lock`（191）、`_warnings_lock`（187）、`_ready`（184）、`_thread`（178）、事件循环内 `asyncio.Event/Queue`（181-182、472-473） | Lock ×2、Event、Thread、asyncio 对象 | 每 bridge | 进程生命周期；`close()` 结束线程 | observed |
| `angelus.mcp.runtime` | `angelus/modules/mcp_module/runtime.py`：`MCPRuntime._lock`（57）+ `_drained = Condition(self._lock)`（58）；`MCPRuntimeManager._lock`（133） | RLock + Condition（两处 RLock 共用一个 ID，见下文） | 每 runtime 对象 / 每 manager 单例 | 进程/会话生命周期；条目可按 key 摘除（162-190 `detach`、192-210 `drop`）、按选择条件整批摘除（212-251 `detach_matching`），或单键无副作用查询（270-287 `lookup`，R5-3 新增） | observed |
| `angelus.mcp.service` | `angelus/modules/mcp_module/service.py`：`_lock`（144，RLock）、`_warning_lock`（147，Lock）、`_operation_pool`（153） | RLock、Lock、`ThreadPoolExecutor(max_workers=4)` | 每 MCPService（进程单例） | 进程生命周期；`close()`（792-795）用 `shutdown(wait=False, cancel_futures=True)` | observed |
| `angelus.mcp.bridgeStart` | `angelus/modules/mcp_module/service.py` 的 `_BridgeStart`（60-75）：`future`（70）+ `cancelled`（71）+ `servers`（75）；登记表 `_bridge_starts`（146）由 `angelus.mcp.service` 的 `_lock` 保护 | `concurrent.futures.Future` + 布尔取消位 + 只读服务器元组（**不是互斥锁**） | 按 key `(session_id, fingerprint)` 一个在飞槽位 | 起始期间存在；成功/失败后都在 651-652 摘除；`_detach_bridges` 只置 `cancelled`（730-737） | observed |
| `angelus.jsonStore.writer`（本模块视图；家族权威定义在父文档） | `angelus/modules/mcp_module/store.py`：`_catalog_lock`（79）、`_pending_lock`（80）、`_secret_lock`（523-525）、bindings 句柄（184、335 现场新建） | 共享叶子写锁家族；每次借用得到 `PooledLock` 代理（**不是互斥体本身**） | 4 类文档键：`settings/mcp-servers.json`、`secrets/mcp/<id>.json`（每 server 一键）、`sessions/<id>/mcp-bindings.json`（每 Session 一键）、`secrets/mcp-oauth-pending.json`；键 = `os.path.normcase(str(path.resolve()))` | 池在 `angelus/modules/settings_module/json_store.py:246`；条目按 LRU 淘汰，被持有或等待的条目不淘汰（`angelus/lock_pool.py:194-209` 的 `_prune`） | observed |

## 本轮变更摘要（相对上一版文档）

| 变更 | 对本文件的影响 | 源码 |
|---|---|---|
| `_detach_bridges` 改为在服务锁内**原子**完成「按选择条件摘除 runtime 精确实例 → 用实例身份反查并摘掉对应 `_bridges` 缓存条目 → 置匹配的 `start.cancelled`」，返回 `_DetachedTransports(bridges, runtimes)`；`_release_bridges` 只遍历这两个元组，**不再**在慢速阶段按 session id 重扫 registry | 上一版「`_release_bridges` 在锁外调 `self._runtimes.close(...)` / `self._runtimes.drain(server_id=session_id, ...)`，由 manager 在慢速阶段弹出条目」的描述**失效**；新增不变量「失效阶段必须摘除精确实例（identity / generation），关闭阶段不得重扫 registry」 | `angelus/modules/mcp_module/service.py:683-747,749-769`；`angelus/modules/mcp_module/runtime.py:212-251` |
| `MCPRuntimeManager.detach_matching(server_id=…, revision=…, uses_server=…)` 新增：按选择条件一次性摘除并**返回精确实例元组**；`drain`（253-265）改为委托它再逐个 `runtime.drain` | manager 锁获取点本轮为 4 处（137、185、238，加上 R5-3 新增的 `lookup` 286），但 `drain` / `close` 自身不再取锁；`uses_server` 让 admin 失效只命中「解析集包含该 server」的 runtime | `angelus/modules/mcp_module/runtime.py:212-251,253-265,267-268` |
| 四个 admin 调用点逐个收窄：`create_server`（218-228）**不再失效任何东西**（只在 226-227 递增 `_revision`）；`replace_server`（236）、`remove_server`（246）、`probe`（357）改为 `invalidate(server_id=server_id)`；模块内无参 `invalidate()` 现在只剩 `close()`（794） | 上一版「admin 路径按 session / 全局失效」的描述失效；新增两条 unresolved（见「`angelus.mcp.service`」风险 4、5） | `angelus/modules/mcp_module/service.py:218-228,230-240,242-249,329-358,772-775` |
| `MCPRuntime.start()` 加 STARTING 守卫：状态只在 `STARTING` 时才能写 `FAILED`（84-86）或 `READY`（94-95），不再用 `READY` 覆盖并发 `drain()` 写的 `DRAINING`（115）/ `CLOSED`（126） | 新增不变量「`start()` 只拥有 `STARTING→READY` 与 `STARTING→FAILED` 两个迁移」；`lease()` 的 READY 前置判定（100-101）因此不会被并发 drain 击穿 | `angelus/modules/mcp_module/runtime.py:74-95,97-109` |
| 行号整体漂移（service.py 719 → 838 行、runtime.py 208 → 287 行）：服务锁 14 处、告警锁 4 处、runtime 侧 9 处的**处数**不变，manager 侧 3 → 4 处（`lookup`），最长服务锁块仍是 34 行（692-725 → 705-738，`_detach_bridges`） | 全部获取点、临界区跨度、常量与字段行号重核；`_BRIDGE_START_WAIT` 仍在 45，`_BridgeStart` 由 60-71 扩到 60-75（新增 `servers` 字段） | `angelus/modules/mcp_module/service.py:45,60-75,144-153,157-795`；`angelus/modules/mcp_module/runtime.py:57-58,66-287` |

## 各家族细节

### `angelus.mcp.bridge`

- 跨线程桥：`_run_loop`（229）在 `angelus-mcp` 线程里跑 asyncio 循环；调用线程通过 `asyncio.run_coroutine_threadsafe(...)`（240、311、588、613）提交协程。
- 阻塞等待（observed，均在锁外）：`_owner_future.result(timeout=...)`（279）、`future.result()`（317）、`.result(timeout=120)`（590、616）、`_thread.join(timeout=...)`（284）、`_ready.wait(timeout=120)`（241）。
- `_calls_lock` 获取点（6 处）：217、299、314、319、702、715（块 217-219、299-300、314-315、319-320、702-703、715-719）；`_warnings_lock`（3 处）：212、522、541（块 212-213、522-523、541-542）。
- **已定性（observed，缩进核对）**：`future.result()`（317）**不在** `with self._calls_lock:`（314）块内——314 的 `with` 体只含 315；319-320 的块只做 `discard`。因此「持 `_calls_lock` 等事件循环」不成立。
- 粒度评估：**紧凑**。两块锁内只有内存 dict/set 更新。
- 本轮说明：`angelus/modules/mcp_module/bridge.py` 自 `d7cf992` 起未改动，上述行号与上一版一致（observed）。本模块新增的精确实例失效不改变本家族任何边，只改变「谁在何时调用 `close()`」——所有调用点都在锁外，见下文。**新增注意点（inferred）**：`MCPRuntime.drain()` 的 `bridge.close(timeout=...)`（`angelus/modules/mcp_module/runtime.py:124`）现在可能在一个正处在 `bridge.start()` 握手（`angelus/modules/mcp_module/bridge.py:240-241`，`_ready.wait(timeout=120)`）的 bridge 上并发执行，见「`angelus.mcp.service`」风险 3。

### `angelus.mcp.runtime`

- `MCPRuntime._lock`（57）保护 `_active_calls`（59）、`_state`（60）、`_error`（61）；`_drained`（58）用于排空等待：`with self._drained: ... wait_for(lambda: self._active_calls == 0, timeout=timeout)`（112-116）→ `Condition.wait()` 期间**释放**锁。`servers`（56）与 `bridge`（62）在构造后不再赋值，是无锁读取的不可变字段（observed）。
- runtime 侧获取点（9 处，本轮复核一致）：66、71、75、81、89、99、106、112、125（106 与 112 的 `with self._drained` 取的是同一把 `_lock`）。跨度：66-67、71-72、75-77、81-86、89-95、99-102、106-109、112-123、125-126。
- manager 侧获取点（4 处）：`ensure_ready`（137）、`detach`（185）、`detach_matching`（238）、`lookup`（286，R5-3 新增）；跨度 137-141、185-190、238-250、286-287。
- 锁内 I/O 或阻塞：除 118-123 的超时日志（`_LOGGER.warning`，handler 可能落盘：inferred）外无 I/O；`bridge.start()`（79）的 120s 握手与 `bridge.close()`（87、124）的 `join` 都在锁外（observed）。
- **`start()` 的状态机（本轮新增，observed）**：75-77 在 `_lock` 内先判 `_state is not STARTING` → 直接返回（重复 start 是空操作）；80-88 异常路径只在仍为 `STARTING` 时写 `FAILED`（84-86），`bridge.close()`（87）在锁外；89-95 成功路径同样只在仍为 `STARTING` 时写 `READY`。因此「并发 `drain()` 已把实例推到 `DRAINING`/`CLOSED` 时，`start()` 不会把状态写回 `READY`」是显式代码意图（源码注释 82-83、90-93）。**未验证的部分**：`start()` 仍会在 `drain()` 已关闭 transport 之后返回成功（不抛错），见「`angelus.mcp.service`」风险 3。
- **按 key 回收（observed，本轮扩写）**：
  - `detach(key, *, expected=None)`（162-190）：块内只做「按 `expected` 校验所有权 + `pop`」（185-190），**不 drain**，因此允许在调用方的临界区内执行（方法文档字符串 168-184 明确该意图）。`expected` 把回收权绑定到调用方自己创建的实例，慢启动的旧尝试不会摘掉新尝试已发布的 runtime（187-188）。
  - `detach_matching(*, server_id=None, revision=None, uses_server=None)`（212-251，**本轮新增**）：238-250 一个 manager 锁块内完成「按选择条件筛选 → 逐个 `pop`」，251 返回**精确实例元组**。文档字符串 219-236 明确了契约：返回的实例是后续慢速 drain **唯一**可以触碰的对象，锁释放后不再查 registry；`server_id` 是 runtime 键的 owner（即 Session id，不是配置的 server），`uses_server` 才是配置 server 记录 id（匹配「解析集包含它」的 runtime，246）。块内 246 读 `runtime.servers`（56 的不可变元组）不取 runtime 锁（observed）。
  - `drop(key, *, expected=None, timeout=5.0)`（192-210）：先 `detach`（206），再**在 manager 锁外** `runtime.drain(timeout=timeout)`（209）。
  - `drain(...)`（253-265）：对 `detach_matching` 的返回值逐个 `runtime.drain`（265）；`close(...)`（267-268）只是委托 `drain`。**R5-3 起 `drain` 已在生产路径上被调用**：`_release_bridges`（`angelus/modules/mcp_module/service.py:766-767`）对 `detached.runtimes` 逐个 `runtime.drain(timeout=timeout)`；service 侧其它调用仍是 `ensure_ready`（638）、`detach`（671）、`detach_matching`（706）与 `lookup`（455）。`MCPRuntimeManager.close()` 仍无生产调用点（observed，全仓 `findstr` 核实）。
  - `_reclaim(key, runtime)`（153-160）：包装 `drop(expected=runtime)` 并把清理期的 `Exception` 降级为告警（157-160），保证调用方看到的是**启动失败本身**而不是清理异常。
  - `ensure_ready` 的失败回收（142-150）：`runtime.start()`（143）抛错 → `_reclaim(key, runtime)`（149）→ 重新抛出。被回收的 runtime 达不到任何调用方，因此不会再从缓存里被交出去（源码注释 145-148）。
     - 服务侧对应回收：`_start_bridge` 在 661-673（服务锁内）`detach(runtime_key, expected=owned_runtime)`，在 679-680（锁外）`stale_runtime.drain()`。触发条件是「本次尝试没有发布 bridge 但确实创建了 runtime」——典型场景是 `invalidate()` 在本尝试 `ensure_ready` 之前就已经排空过 `_runtimes`（源码注释 662-670）。
- 嵌套获取（observed）：manager 的 `with self._lock:`（137-141）块内 139 读 `runtime.state` → 该 property（64-67）取 runtime 侧 `_lock`，构成同一 ID 的跨实例嵌套（manager 实例 → runtime 实例）；反向静态未见。`detach`（185-190）与 `detach_matching`（238-250）的块内不调用任何 runtime 方法（只读不可变 `servers`），故**不**产生 manager → runtime 的二次嵌套。
- 粒度评估：**紧凑**。三个 manager 块只含 dict 查询/弹出、一次属性读取（139）与一次构造（140）。
- 建议（proposed，不改码）：`drain()` 的 118-123 日志可移到 `with` 块外（先把 `_active_calls` 取值到局部变量）。等价性：日志不影响状态；风险：日志中的计数与超时瞬间的真实值可能相差一次并发 `lease()`。
- 风险提示（observed 结构 / inferred 时长）：`_reclaim`、`_start_bridge`（680）与 `_release_bridges`（767）都会走 `runtime.drain()` → `bridge.close(timeout=5.0)`（124）→ `_owner_future.result` / `_thread.join`（`angelus/modules/mcp_module/bridge.py:279,284`）。这些调用现在全部发生在服务锁与 manager 锁之外，因此不会延长任何临界区；代价是失败/失效路径上会多出有界关闭（未测量实际耗时）。**注意 `_release_bridges`（766-767）是按实例串行 drain 的**，一次全局失效（`detach_matching()` 全选）的最坏时长是「命中实例数 × timeout」（inferred，未测量）。

### `angelus.mcp.service`

- 受保护状态（observed）：`_lock`（`angelus/modules/mcp_module/service.py:144`，RLock）保护 `_revision`（151）、`_operations`（152）、`_bridges: dict[(session_id, fingerprint), MCPToolBridge]`（145）、`_bridge_starts: dict[(session_id, fingerprint), _BridgeStart]`（146）；`_warning_lock`（147，Lock）保护 `_reported_warnings`（148，含 64 条 LRU 淘汰，408-409）与 `_warning_cache`（149）。`_runtimes`（150）由 `angelus.mcp.runtime` 的 manager 锁保护，不属本 ID；`_operation_pool`（153）不是锁。
- `_lock` 获取点（14 处，observed）：157、161、179、184、190、194、226、238、248、318、584、630、650、705。跨度：157-158、161-165、179-180、184-186、190-192、194-196、226-227、238-239、248-249、318-319、584-596、630-631、650-673、705-738。最长 34 行（705-738）。
- `_warning_lock` 获取点（4 处，observed）：403、462、550、739；跨度 403-412、462-466、550-551、739-746。
- **服务锁内无 I/O、无等待（observed，本轮复核仍然成立）**：最长块 705-738（`_detach_bridges`）的内容只有 706-708 的 `self._runtimes.detach_matching(...)`（其 manager 块 238-250 只做 dict 遍历/弹出与不可变字段读取）、709-729 的键集合与 `_bridges.pop`、730-737 的 `_bridge_starts` 遍历与 `cancelled` 置位、738 的 `set(keys)`；650-673 块内也只有 `_bridge_starts` 摘槽位（651-652）、`_bridges[key] = bridge`（660）、`self._runtimes.detach(...)`（671-673，其 manager 块 185-190 只做 dict 操作）。`ensure_ready`（638-640，含 120s 握手）在 630-631 那个小块**之外**；`discarded.close()`（678）与 `stale_runtime.drain()`（680）在 650-673 块之外。
- 单飞语义（observed，`angelus.mcp.bridgeStart`）：
  - 认领：584-596 在锁内判「已缓存 → 直接返回（585-591）/ 已有在飞启动 → 跟随（593 的 `leader = start is None` 为 `False`）/ 都没有 → 新建 `_BridgeStart(servers=tuple(valid_servers))` 并登记（595-596）」。**585-591 的缓存命中不做存活校验**，源码注释 587-590 给出的理由就是本轮新增的不变量：`_detach_bridges` 在同一个临界区里既摘掉 `_bridges` 条目又摘掉它背后的 runtime，所以「即将被关闭的 bridge」在这里已经不可达（observed）。
  - 跟随：601 `start.future.result(timeout=_BRIDGE_START_WAIT)`（`angelus/modules/mcp_module/service.py:45`，180.0s，大于 `_ready.wait(timeout=120)` + 有界关闭）**在锁外**等待；`TimeoutError` 于 602-604 转成告警文本。
  - 撤销检查：630-631 在锁内读 `start.cancelled`；为真则 632-635 直接以 `_BRIDGE_CONFIG_CHANGED` 结束，不做远程握手。
  - 发布：`_start_bridge` 的 `finally`（644-680）先在 650-673 的锁内摘槽位（651-652，`if self._bridge_starts.get(key) is start` 身份守卫）、按 `cancelled` 决定「丢弃（657）或写入 `_bridges`（660）」、再按「未发布且本次确实创建了 runtime」摘掉陈旧 runtime（661-673），随后在 674-675 于**锁外** `start.future.set_result((bridge, error))` 唤醒跟随者（`if not start.future.done()` 守卫）。
  - 失败不缓存：`_bridges` 只在成功且未被取消时写入（660），所以失败后下一次调用会重试。
  - 取消：`_detach_bridges` 在锁内把匹配的 `start.cancelled = True`（730-737）；`_start_bridge` 读同一标志（631、654）。
- **`invalidate` / `close` 的拆分（本轮重写，observed）**：
  - `_detach_bridges(session_id=None, *, server_id=None)`（683-747）：服务锁块 705-738 内完成三件事——(a) 706-708 `self._runtimes.detach_matching(server_id=session_id, uses_server=server_id)` 取回**精确实例**元组；(b) 709-729 用实例身份反查缓存条目（714 `self._bridges.get(key) is runtime.bridge`）并 `pop`；当作用域是「按 Session」或「全局」（716 的条件 `session_id is not None or server_id is None`）时额外把该作用域内的**全部**指纹键都算进去（720-724，覆盖「runtime 尚未登记」的条目）；(c) 730-737 按 session / `uses_server` 过滤在飞 start 并置 `cancelled`。随后在 `_warning_lock`（739-746）按 `revoked` 集合 / session / 全局口径清告警缓存。返回 `_DetachedTransports(tuple(bridges), runtimes)`（747），**不 close**。
  - `_release_bridges(detached, *, timeout=5.0)`（749-769）：无任何锁；**R5-3 起顺序改为先 drain 后 close**——先遍历 `detached.runtimes` 调 `runtime.drain(timeout=timeout)`（766-767），再遍历 `detached.bridges` 调 `bridge.close(timeout=timeout)`（768-769）。文档字符串 752-765 明确：先 drain 是因为 `bridge.close` 会取消 transport 上的全部在飞调用，而 `runtime.drain` 正是要等在飞 `lease()` 结束；先 close 会取消掉 drain 本该等完的那次调用。并且**不重扫 runtime registry**，因此关闭期间别处注册的 runtime 不受影响。
  - `invalidate(session_id=None, *, server_id=None, timeout=5.0)`（771-790）本身没有临界区：`self._release_bridges(self._detach_bridges(session_id, server_id=server_id), timeout=timeout)`（788-790）。
  - `close(*, timeout=5.0)`（792-795）：无参 `invalidate(timeout=timeout)`（794）+ `self._operation_pool.shutdown(wait=False, cancel_futures=True)`（795）。**模块内无参 `invalidate()` 现在只有这一个调用点**（observed）；模块外仍有 `angelus/api/mcp.py:105,109,121`，见风险 4。
  - 命名提醒（observed）：`MCPRuntimeManager.detach_matching` / `drain` 的形参 `server_id`（`angelus/modules/mcp_module/runtime.py:215,256`）指的是**runtime 键的 owner，即 Session id**，而 `uses_server`（217、258）才是配置 server 记录 id；`_detach_bridges` 的调用 `detach_matching(server_id=session_id, uses_server=server_id)`（706-708）与文档字符串 230-231 一致。这是历史命名，不是缺陷；读代码时勿误判为「按 server 排空」。
  - **新增不变量（observed，本轮核心）**：
    1. **失效阶段必须摘除精确实例**：`_detach_bridges` 用 `detach_matching` 的返回值（而非重新查询 registry）驱动 `_bridges` 摘除与 `_release_bridges` 的关闭（706-729、766-769）。等价说法：**关闭阶段不得按 session id / key 重新扫描 registry**，否则会把「失效之后新注册的 generation」一起关掉。
    2. **摘除 runtime 必须同步摘除 `_bridges` 缓存条目**：因为 585-591 的命中路径不做存活校验，任何关闭 transport 的路径都必须先在同一临界区里把对应缓存条目摘掉（714-729）。
    3. **作用域一致性**：`_detach_bridges` 对 runtime（`uses_server`，707）与对在飞 start（733-736 检查 `start.servers`）用的是同一套选择条件，而 `_BridgeStart.servers`（595）与 `MCPRuntime.servers`（`angelus/modules/mcp_module/runtime.py:56`，由 638-640 的同一份 `valid_servers` 构造）同源 → **被摘除的 runtime 对应的在飞 start 一定同时被置 `cancelled`**，因此不存在「runtime 已被 drain 但本次尝试仍把它的 bridge 发布进 `_bridges`」的静态路径（observed，依上述同源假设）。
- `replace_bindings`（283-327）的临界区构成（observed）：`console.transaction()`（299 取得、302 进入）→ `idle_edit()`（303 取得、305 进入）→ `with guard:`（305-319）内做：已知 Agent 集合（306 → `binding_targets` → `_agent_participation` 的 `console.blueprint()`，260）、读旧绑定（307-310）、校验（311-314）、`store.write_bindings`（315，内取该 Session 的文档写锁）、`session.runtime_agents_dirty = True`（316）、`detached = self._detach_bridges(session_id)`（317，内取服务锁 705）、`self._lock` 内 `_revision += 1`（318-319）。`finally`（324-326）里 `self._release_bridges(detached)` 在**两层 guard 都已释放之后**执行 → close 的 `join` 与 runtime 排空不再延长 console / 准入临界区（方法文档字符串 286-296 与 325 注释明确该意图）。异常分支 320-323 把 `workflow_locked` 映射为 `MCPToolError`。
- 未覆盖该锁的读写（observed）：`_runtimes`（150）不经本锁；`snapshot()`（198-212）经 `revision()`（155-158）短路取锁；`binding_targets`（262-272）不取本锁；store 的写（225、237、247、331、358）不取本锁。
- 异常与取消（observed）：`_start_bridge` 的 `finally`（644-647）保证「槽位摘除 + 唤醒跟随者」在非 `Exception` 中断下也执行（645-647 把 error 补成文本）；`_operation_pool` 的 `_run_operation`（183-196）三处短锁分别写 `running`（184-186）/ `failed`（190-192）/ `completed`（194-196），`action()`（188）在锁外。
- 粒度评估：**紧凑**。14 个 `_lock` 块与 4 个 `_warning_lock` 块内均无 I/O、无等待、无外部回调；705-738 是记账 + 一次 manager 记账锁。
- 风险与 unresolved：
  1. **同线程自等待（潜在，未复现）**：`_obtain_bridge` 若在同一次调用链里对**同一 key** 重入（先在 582-583 登记为 leader，随后在更深调用里再次进入 571 见 `start` 非 `None`），跟随分支会在 588 等自己最多 180s。当前静态路径（`tools()`（429-534）→ `_obtain_bridge` → `_start_bridge` → `runtime.ensure_ready` → `bridge.start()` → `_discover_all`）未见回调 `MCPService.tools`，故未观察到该路径；属待验证的潜在自等待，建议检测方式：给 `_BridgeStart` 记录 owner 线程 id（对照实现见 `_PluginJob.owner`，`angelus/modules/plugin_module/manager.py:135`）。
     2. **180s 等待上界**：跟随者在 601 的等待上界 180s（`angelus/modules/mcp_module/service.py:45`）取决于 leader 侧 `_ready.wait(timeout=120)`（`angelus/modules/mcp_module/bridge.py:241`）与其后的有界关闭；失败路径还会多出 `ensure_ready` 的 `_reclaim` → `drop` → `detach` + `drain` → `bridge.close(timeout=5.0)`（`angelus/modules/mcp_module/runtime.py:209,124`）以及 `_start_bridge` 的 678/680 两次有界关闭。若 leader 侧出现未预期的长耗时（例如 `_discover_all` 对多服务器串行握手），跟随者会超时并转成 `runtime_failed` 告警，而 leader 稍后仍会成功发布 bridge（observed 代码路径；实际耗时未测量）。
  3. **并发 `start()` 与 `drain()` 的交叉（unresolved，本轮新增）**：`ensure_ready`（136-151）在 manager 锁外调 `runtime.start()`（143），而 `start()` 在 `bridge.start()`（79）期间**不持任何锁**（最多 120s 的 `_ready.wait`，`angelus/modules/mcp_module/bridge.py:241`）。此时一个并发 `invalidate` 可以经 `_detach_bridges` 摘掉该 runtime 并在慢速阶段 `drain()` → `bridge.close(timeout=5.0)`（`angelus/modules/mcp_module/runtime.py:124` → `bridge.py:268-284`）。两点后果：(a) 失效的慢速阶段仍可能**等在一个正在握手的 `bridge.start()` 上**（上界 = `timeout`，默认 5s；`bridge.close` 内部又各有 `timeout` 上界）；(b) `start()` 在 `drain()` 之后仍可能正常返回（STARTING 守卫只阻止状态被写回 `READY`，不阻止返回），此后 `_start_bridge` 拿到 `owned_runtime.bridge`（641）——它是否被丢弃完全依赖 654 的 `start.cancelled`，而后者按上文「作用域一致性」应恒为真。**未验证**的是 `bridge.close()` 与 `bridge.start()` 在同一实例上的并发行为（`_closed` 置位在 `bridge.py:272`、`_owner_future` 清理在 279、`_thread.join` 在 284，与 `_ready.wait` 的先后关系未做运行时验证）。建议：为这条交叉补一个「start 中失效」的定向测试。
  4. **`angelus/api/mcp.py` 的 OAuth 路径仍调无参 `invalidate()`（unresolved，本轮新增，文件不在本轮改动范围）**：`angelus/api/mcp.py:105`（callback 写 token）、`109`（disconnect）、`121`（refresh）都是 `_service(request).invalidate()`，即 `session_id=None, server_id=None` → `_detach_bridges()` 走全局口径：`detach_matching()` 全选（706-708）+ 716-724 把**所有** `_bridges` 键都算进去 + 730-737 取消**所有**在飞 start。后果是「更新一个 server 的 OAuth 凭据」会关闭进程内**所有** Session 的健康 MCP transport（并在 `_release_bridges` 里按实例串行 drain，见上）。模块内的收窄只覆盖了 236/246/357/794 四处。修法（proposed，不改码）：把三处改成 `invalidate(server_id=...)`；注意这三处都是在 `store.update_credentials` **之前**调用的（105、109、121 的顺序），因此修法还需决定失效与凭据写入的先后（见风险 5）。
  5. **失效与 store 写的先后顺序（unresolved，本轮新增）**：`replace_server`（236 失效 → 237 写 store）、`remove_server`（246 → 247）、`probe`（357 → 358）、以及 `angelus/api/mcp.py` 的 105/109/121 都是「先失效、后改文档」。指纹由 `updated_at` 与 `probe.ok` 参与（`_resolved_fingerprint` 110-134、`resolve`），因此存在一个窗口：失效已经跑完、store 还没写，此时一个并发 `tools()` 仍按**旧**数据算出旧指纹 → 旧键已被摘空 → 重新建一个旧 generation 的 bridge/runtime；store 写完之后该键永久陈旧，且**不会被本次调用**回收（下一次 session 级/全局失效才会）。这是静态推断（inferred），未复现。另：`create_server`（218-228）**完全不做失效**，其理由（源码注释 220-224：绑定只能引用已存在的 id，`resolve` 跳过未知 id，`store.write_bindings` 336-347 也拒绝未知 server id）经核对成立（observed），但它意味着**任何**被指纹变化淘汰的旧键只能靠后续的 session/全局失效回收——没有任何路径按「陈旧指纹」清扫。
     6. **`_warning_cache` 的清理口径**：`_detach_bridges` 在 739-746 按「全局 / `revoked` 集合 / session 前缀」三种口径清缓存，与 `_obtain_bridge` 的 key 形状 `(session_id, fingerprint)`（449 构造）一致（observed）。注意 `server_id` 作用域下 `revoked` 只含身份命中的键（716 的条件为假时不追加），因此**仅按 server 失效时**，`_warning_cache` 里同 session 其它指纹的条目会保留（observed）。
     7. **`detach` 的 `expected` 是所有权不变量**：`_start_bridge` 传 `expected=owned_runtime`（671-673）；若某处漏传，`detach` 的判定会退化为「只看键」（187），可能摘走新尝试刚发布的 runtime。静态未见漏传点（`drop` / `_reclaim` 内部都传，206、156），此处作为不变量提醒（observed）。

### `angelus.mcp.bridgeStart`

- 定义：`_BridgeStart`（`angelus/modules/mcp_module/service.py:60-75`）——`future: Future[tuple[bridge|None, error|None]]`（70）+ `cancelled: bool`（71）+ `servers: tuple[MCPResolvedServer, ...]`（75，本轮新增，供 server 作用域失效选择在飞 start）。**它不是互斥锁**：没有 `acquire` / `release`，只有「槽位存在即有人在启动」的约定；登记表由 `angelus.mcp.service` 的 `_lock` 保护。
- 实例范围 / 键：每 `(session_id, fingerprint)` 一个在飞槽位（key 由 449 的 `key = (session_id, fingerprint)` 构造）；同一 key 的并发调用共享同一个 `Future`。
- 接触点（observed）：584-596（登记，595 写入 `servers`）、630-631（读 `cancelled`）、651-652（摘除）、654（读 `cancelled`）、660（发布 `_bridges`）、674-675（`set_result`，锁外）、730-737（置 `cancelled`，按 session / `uses_server` 过滤）。
- 等待关系：跟随线程 wait-for leader 线程（601 的 `future.result(timeout=180.0)`）；leader 在 675 唤醒。等待期间**不持**任何 Angelus 锁。
- 粒度评估：不适用（非互斥对象）。其所在的 `angelus.mcp.service` 临界区块（584-596、630-631、650-673、705-738）均不含 I/O 与等待。

### `MCPStore` 的文档写锁（`angelus.jsonStore.writer` 家族，本模块视图）

- 家族归属（observed）：`MCPStore` 不自建池，全部经 `document_write_lock`（`angelus/modules/settings_module/json_store.py:249-282`）从共享池 `_WRITER_LOCKS`（246）借用条目；键归一化在 282（`os.path.normcase(str(path.resolve()))`）。家族定义、池语义与跨模块嵌套的权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)。**本文件不为它另立 lock ID**。
- 「是 `document_write_lock` 还是 `publish_json`」（observed，本轮复核一致）：**全部是 `document_write_lock`**，`publish_json`（`angelus/modules/settings_module/json_store.py:320-330`）在该文件出现 0 次。四处 `write_json` 调用点（360、405、480、507）都在一个已取得的文档写锁块内；`write_pending`（401-411）对 `_pending_lock` 的用法与 `publish_json` 等价（同一个键），并且额外在锁内做 `chmod(0o600)`（407）。
- 4 个键的句柄来源、获取点与跨度（observed）：

| 文档键 | 句柄来源 | 获取点 | 临界区跨度 |
|---|---|---|---|
| `settings/mcp-servers.json` | `_catalog_lock`（79，`__init__` 缓存一次） | 103、124、170、199、228、479（`_write`，被前 5 处重入） | 103-107、124-165、170-173、199-209、228-266、479-482 |
| `secrets/mcp/<id>.json` | `_secret_lock(server_id)`（523-525，**每次调用返回新句柄**） | 127、175、231、506（`_write_secret`） | 127-165、175-177、231-266、506-513 |
| `sessions/<id>/mcp-bindings.json` | `document_write_lock(self._binding_path(...))`（184、335 现场借用） | 184（`remove` 的逐 Session 循环）、335（`write_bindings`） | 184-190、335-360 |
| `secrets/mcp-oauth-pending.json` | `_pending_lock`（80） | 404 | 404-411 |

- 锁内 I/O（observed）：每个块内都有一次整文件读（`read_json`）和/或一次 `write_json`（`mkstemp` + `flush` + `os.fsync` + `os.replace` + POSIX 目录 `fsync`，`angelus/modules/settings_module/json_store.py:285-318`）；506-513 与 404-411 还各含一次 `chmod`。这正是该家族的设计职责（锁即 fsync 边界），不是可移出的读操作。
- 重入与键一致（observed）：`_write`（479）重入 `_catalog_lock`；`_write_secret`（506）重入 127 / 231 已持有的 `_secret_lock(server_id)`；`remove` 的 184-190 块内 190 调 `write_bindings`（335）重入同一 bindings 锁（源码注释 181-183 明确该意图）。三处都是**同一线程、同一归一化路径键**，重入由 `PooledLock` 代理的底层 `threading.RLock` 完成（条目里的 RLock 在 `angelus/lock_pool.py:95`；代理类 `PooledLock` 在 `angelus/lock_pool.py:212`，`__enter__` 244 / `acquire` 257 负责「pin 条目 → 取锁」，`_release_one` 351 负责「释放 → 取消 pin」）。
- 句柄 ≠ 互斥体（observed）：`_catalog_lock` / `_pending_lock` 是缓存在 store 生命周期内的**句柄**（空闲时不占池条目，句柄文档在 `angelus/modules/settings_module/json_store.py:249-282` 的 docstring 内）；`_secret_lock` 每次返回**新句柄**。两者都靠句柄在 `__enter__` 时按 key 重新解析条目（`angelus/lock_pool.py:157-192` 的 `_pin`），故同键的任意多个句柄共享同一互斥体（`angelus/lock_pool.py:213-222` 的 `PooledLock` 文档字符串）。`_secret_lock` 的类型注解仍写 `-> threading.RLock`（523），实际返回 `PooledLock`——注解过期，无行为影响（`PooledLock.__getattr__` 代理其余 RLock 属性）。
- 锁序（observed）：catalog 锁**先**、secret 锁**后**，只有这一个方向（124→127、228→231）；`remove`（170-173 → 175-177 → 184-190）是三个**串行**块，不是嵌套；全文件未见「持 secret 锁取 catalog 锁」或「持 bindings 锁取 catalog 锁」的路径。
- 跨文档原子性（observed）：`create`（103-107 之后另有 secret 写）把 catalog 与 secret 文档分成两个独立临界区；`remove`（168-190）分成 catalog / secret / 每 Session 三个。因此并发读者可能看到「catalog 已有条目、secret 文档尚未写入」的中间态；`_secret`（484-496）在文档缺失时返回默认 `MCPSecrets()`，所以中间态是「无凭据 server」而不是读取错误（静态可见；未做并发探测）。
- 与 `angelus.mcp.service` 锁的关系（observed）：`create_server`（225）、`replace_server`（237）、`remove_server`（247）、`probe`（331、358）都在服务锁**之外**做 store 写；唯一的「宿主状态锁 → writer 锁」形态来自 `replace_bindings` 的 315，而它在 `angelus.console.state` 事务（302）与 `angelus.admission.sessionExecutor`（305）之内——见「顺序约束」与下文「覆盖缺口」的条目（已按 T-CONC-10 由父文档登记为例外）。

## 本地边

| From | Relation | To | 模式 / 实例约束 | 条件 / 持有区间 | 源码 | 等级 |
|---|---|---|---|---|---|---|
| `angelus.mcp.bridgeStart` | wait-for | leader 线程 | 同一 key | 601 `future.result(timeout=180.0)`，不持锁；leader 在 674-675 唤醒 | `angelus/modules/mcp_module/service.py:601,674-675` | observed |
| `angelus.mcp.service` | （同 ID 内）保护 `angelus.mcp.bridgeStart` 登记表 | `_bridge_starts` | 同一 service | 584-596、630-631、651-652、730-737 | `angelus/modules/mcp_module/service.py:584,630,650,705` | observed |
| `angelus.mcp.service` | acquire-while-held | `angelus.mcp.runtime`（manager 记账锁） | 同一 service → 同一 manager 单例 | 两处：650-673 块内 671 的 `detach(runtime_key, expected=…)` → manager 块 185-190；705-738 块内 706 的 `detach_matching(...)` → manager 块 238-250。两处都只做 dict 查询/弹出 | `angelus/modules/mcp_module/service.py:650-673,671,705-738,706`；`angelus/modules/mcp_module/runtime.py:185-190,238-250` | observed |
| `angelus.mcp.service` | （close / drain 在锁外，且只针对已摘除实例） | `angelus.mcp.bridge` / `angelus.mcp.runtime` | 同一 service | 650-673 块外：678 `discarded.close()`、680 `stale_runtime.drain()`；`_release_bridges`（749-769）无锁且**不重扫 registry**：766-767 drain、768-769 close（R5-3 起先 drain 后 close） | `angelus/modules/mcp_module/service.py:677-680,749-769` | observed |
| `angelus.mcp.service` | （失效阶段摘除精确实例） | `angelus.mcp.runtime` / `_bridges` 缓存 | 同一 service；实例身份（identity / generation） | 706-708 取回精确实例元组 → 714 身份比对 → 727 摘 `_bridges` 条目；`_release_bridges` 只消费该元组 | `angelus/modules/mcp_module/service.py:705-729,749-769`；`angelus/modules/mcp_module/runtime.py:212-251` | observed |
| `angelus.mcp.runtime` | reentrant acquire | 自身（manager → runtime 跨实例） | 同一 manager → 某一 runtime | 137-141 内 139 读 `runtime.state`（64-67）。`detach`（185-190）、`detach_matching`（238-250）与 `lookup`（286-287）块内不取 runtime 锁 | `angelus/modules/mcp_module/runtime.py:137-141,66,286-287` | observed |
| `angelus.mcp.runtime` | condition-wait | 活动调用排空 | 同一 runtime | 112-123 `wait_for(..., timeout=timeout)`（116），等待期释放锁 | `angelus/modules/mcp_module/runtime.py:112-123` | observed |
| `angelus.mcp.runtime` | （状态机迁移约束） | 自身（`_state`） | 同一 runtime | `start()` 只在 `STARTING` 时写 `FAILED`（84-86）/ `READY`（94-95）；`drain()` 写 `DRAINING`（115）/ `CLOSED`（126）不被 start 覆盖 | `angelus/modules/mcp_module/runtime.py:74-95,112-126` | observed |
| `angelus.mcp.bridge` | wait-for | bridge 事件循环 | 同一 bridge | `run_coroutine_threadsafe(...).result(timeout=120)`（均在 `_calls_lock` 之外：317、590、616） | `angelus/modules/mcp_module/bridge.py:311-317,588-616` | observed |
| `angelus.mcp.bridge` | wait-for | `angelus-mcp` 线程 | 同一 bridge | `close()` → `join(timeout=...)`（284） | `angelus/modules/mcp_module/bridge.py:284` | observed |
| `angelus.mcp.service` | dispatch-wait | `angelus-mcp-op` 线程池 | 每 service | `_operation_pool.submit`（169、174）；未见 `.result()` 阻塞 | `angelus/modules/mcp_module/service.py:169,174` | observed |
| `angelus.mcp.service` | （不嵌套） | `angelus.jsonStore.writer` | — | store 写点 225、237、247、331、358 都在服务锁外；`replace_bindings` 的 315 在 console / 准入之内，但**不在**服务锁内（服务锁要到 317 的 `_detach_bridges` 与 318 才取） | `angelus/modules/mcp_module/service.py:225,237,247,315,317,318,331,358` | observed |

**已排除（本轮复核）**：上一版记录的两条嵌套——`angelus.mcp.service → angelus.mcp.runtime`（`ensure_ready` 在服务锁内）与 `angelus.mcp.service → bridge.start() / _ready.wait` ——**仍不成立**：`ensure_ready`（638-640）在 630-631 那一小块之外，`_start_bridge` 的阻塞段 636-641 与 677-680 都不持服务锁（observed）。服务锁内的两次 manager 记账锁（671、706）**不**包含任何阻塞调用。

## 顺序约束

| 等级 | 规则 | 依据 |
|---|---|---|
| observed | `angelus.console.state → angelus.admission.sessionExecutor → angelus.mcp.service`（console 事务 299/302 → 准入 303/305 → 服务锁 317 的 `_detach_bridges` 与 318-319 的 `_revision += 1`） | `angelus/modules/mcp_module/service.py:299,302,303,305,317,318-319`（跨子模块权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)） |
| observed | `_release_bridges`（close/drain）必须在 console 事务与准入 guard 都释放之后执行 | `angelus/modules/mcp_module/service.py:324-326` |
| observed | `angelus.mcp.service` 的 `_lock` 在 `_obtain_bridge` / `_start_bridge` / `_release_bridges` 的阻塞段内**不持有** | `angelus/modules/mcp_module/service.py:584-601,636-641,677-680,749-769` |
| observed | `angelus.mcp.service → angelus.mcp.runtime`（manager）方向固定；服务锁内只允许 `detach` / `detach_matching` 这类记账方法（不得在服务锁内调 `ensure_ready` / `drop` / `drain`） | `angelus/modules/mcp_module/service.py:671,706`；`angelus/modules/mcp_module/runtime.py:162-190,212-251` |
| observed（**本轮新增**） | **失效阶段必须摘除精确实例（identity / generation），关闭阶段不得重扫 registry**：`_detach_bridges` 在服务锁内完成全部摘除并把实例元组交出去，`_release_bridges` 只关闭元组里的对象 | `angelus/modules/mcp_module/service.py:683-747,749-769`；`angelus/modules/mcp_module/runtime.py:212-251`（文档字符串 219-236） |
| observed（**本轮新增**） | **`_obtain_bridge` 的缓存命中（585-591）不做存活校验**，因此任何关闭 transport 的路径都必须先在同一临界区内摘掉对应 `_bridges` 条目 | `angelus/modules/mcp_module/service.py:585-591,709-729` |
| observed（**本轮新增**） | `MCPRuntime.start()` 只拥有 `STARTING→READY`（94-95）与 `STARTING→FAILED`（84-86）两个迁移；`DRAINING` / `CLOSED` 只能由 `drain()` 写入 | `angelus/modules/mcp_module/runtime.py:74-95,111-126` |
| observed（**本轮新增**） | `_detach_bridges` 对 runtime 与对在飞 start 用同一套选择条件（`_BridgeStart.servers` 595 与 `MCPRuntime.servers` `runtime.py:56` 同源于 `valid_servers`）→ 被摘除 runtime 对应的 start 一定同时 `cancelled` | `angelus/modules/mcp_module/service.py:595,638-640,706-708,730-737` |
| observed | `angelus.mcp.runtime` 的实例嵌套方向恒为 manager → runtime | `angelus/modules/mcp_module/runtime.py:137-141,66` |
| observed | `angelus.jsonStore.writer` 的键内锁序只有 catalog → secret 一个方向 | `angelus/modules/mcp_module/store.py:124,127,228,231` |
| observed（**与家族约定冲突，已登记例外**（T-CONC-10）） | 存在 `angelus.console.state → angelus.jsonStore.writer` 与 `angelus.admission.sessionExecutor → angelus.jsonStore.writer` 的嵌套（`store.write_bindings` 在 315 被调用，处于两层 guard 之内）。`angelus/modules/settings_module/json_store.py` 的 Ordering rule（273-280）要求「持 writer 锁时不得再取任何其它 Angelus 锁，调用方必须先释放自己的状态锁」，而 `angelus/modules/mcp_module/store.py` 的 331-334 明确接受 `state lock -> writer lock`；措辞不一致已由父文档裁定：登记为第二处例外（`json_store.py:24-28` + [../LOCK_RELATION.md](../LOCK_RELATION.md)），因为校验与写盘必须与执行启动互斥 | `angelus/modules/mcp_module/store.py:331-334`；`angelus/modules/settings_module/json_store.py:189-193`；`angelus/modules/mcp_module/service.py:302,305,315` |
| proposed | `_BridgeStart` 应记录 owner 线程 id，与 `_PluginJob.owner`（`angelus/modules/plugin_module/manager.py:135`）同构，以把「同线程自等待」从潜在风险降为显式错误 | 见「`angelus.mcp.service`」风险 1 |
| proposed | `angelus/api/mcp.py:105,109,121` 的无参 `invalidate()` 应改为 `invalidate(server_id=…)`，并确定失效与 `store.update_credentials` 的先后 | 见「`angelus.mcp.service`」风险 4、5 |

## 临界区与锁粒度

- 审计范围：`angelus/modules/mcp_module/bridge.py`、`angelus/modules/mcp_module/runtime.py`、`angelus/modules/mcp_module/service.py`、`angelus/modules/mcp_module/store.py` 的静态逐行阅读（工作树 HEAD `608688c`，本子树无未提交改动）；**未执行**任何运行时测量，因此本节的阻塞结论来自调用链与缩进，不含耗时、实例数或竞争频率数据。
- 临界区跨度按源码缩进判定：从 `with` 行到与之同缩进的下一行之前（`return` 若在块内则计入跨度）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.mcp.bridge` | `_calls`（agent → 在飞 future 集合，190）、`_active_server_agents`（server → 活跃 agent 集合，199）；`_warnings`（启动告警列表，186） | `_calls_lock` 217, 299, 314, 319, 702, 715；`_warnings_lock` 212, 522, 541 | 217-219, 299-300, 314-315, 319-320, 702-703, 715-719；212-213, 522-523, 541-542 | 无（`future.result()` 317 在 `with` 之外） | 紧凑 | observed |
| `angelus.mcp.runtime` | runtime 侧 `_state`、`_error`、`_active_calls`（59-61）；manager 侧 `_runtimes` 键值表（134） | runtime 侧 66, 71, 75, 81, 89, 99, 106, 112, 125；manager 侧 137, 185, 238 | 66-67, 71-72, 75-77, 81-86, 89-95, 99-102, 106-109, 112-123, 125-126；137-141, 185-190, 238-250 | 112-123 的 `wait_for(...)`（116）在等待期释放锁；118-123 写日志（inferred 可能落盘）；其余块无 I/O | 紧凑 | observed |
| `angelus.mcp.service` | `_revision`（151）、`_operations`（152）、`_bridges`（145）、`_bridge_starts`（146）；`_reported_warnings`（148）、`_warning_cache`（149） | `_lock` 157, 161, 179, 184, 190, 194, 226, 238, 248, 318, 584, 630, 650, 705；`_warning_lock` 403, 462, 550, 739 | 157-158, 161-165, 179-180, 184-186, 190-192, 194-196, 226-227, 238-239, 248-249, 318-319, 584-596, 630-631, 650-673, 705-738；403-412, 462-466, 550-551, 739-746 | 无（`ensure_ready` 638 / `discarded.close` 678 / `stale_runtime.drain` 680 全部在锁外；705-738 与 650-673 内唯一的外部调用是 manager 记账锁） | 紧凑 | observed |
| `angelus.mcp.bridgeStart` | 非互斥：`future`（70）、`cancelled`（71）、`servers`（75）；登记表 `_bridge_starts`（146） | 无锁获取（其字段由 `angelus.mcp.service` 的 584 / 630 / 650 / 705 四处保护） | 不适用（无自有临界区） | 601 的 `future.result(timeout=180.0)` 在锁外等待；674-675 的 `set_result` 在锁外 | 不适用（非互斥对象） | observed |
| `angelus.jsonStore.writer`（本模块视图） | 4 个 JSON 文档的「读-改-写 → fsync → replace」整段（`_catalog_lock`、`_pending_lock`、`_secret_lock`、bindings 句柄） | `angelus/modules/mcp_module/store.py`：103, 124, 170, 199, 228, 479；127, 175, 231, 506；184, 335；404 | 103-107, 124-165, 170-173, 199-209, 228-266, 479-482；127-165, 175-177, 231-266, 506-513；184-190, 335-360；404-411 | 有：每块内一次整文件读 +（或）一次 `write_json`（`mkstemp`/`fsync`/`os.replace`/目录 `fsync`，`angelus/modules/settings_module/json_store.py:285-318`）；506-513 与 404-411 还各含一次 `chmod` | 「按设计偏大」（锁即 fsync 边界） | observed |

### 跨子模块引用（不在本文件登记权威边）

- `replace_bindings` 的 `console → 准入 → service` 顺序与 `angelus.admission.sessionExecutor` 的临界区范围，权威记录在 [../LOCK_RELATION.md](../LOCK_RELATION.md)。
- `console → writer` 与 `admission → writer` 的嵌套已登记在 [../LOCK_RELATION.md](../LOCK_RELATION.md) 与 `angelus/modules/LOCK_RELATION.md`（T-CONC-10，已登记例外）；本文件只记录 `angelus/modules/mcp_module/store.py` 侧的锁序事实。
- `bridge.close()` 的 `_thread.join(timeout=5.0)`（在 `_release_bridges` 内）不再延长 console / 准入临界区（observed，`angelus/modules/mcp_module/service.py:324-326` 与 768-769）。
- `angelus/modules/application_module/session_service.py:711` 的 `mcp_service.invalidate(session_id)` 是**按 Session** 的失效（在 704-706 停止执行之后），其慢速阶段（`_release_bridges` 749-769）不在 `angelus.app.sessionDelete` 的锁内（父文档 `angelus.app.sessionDelete` 条目已记录）。

### 覆盖缺口（不是锁，但影响本模块的持久化顺序）

| 观察 | 说明 | 等级 |
|---|---|---|
| 无锁直写已消除 | `MCPStore` 的 4 个 `write_json`（360、405、480、507）全部位于一个文档写锁块内 | observed |
| OAuth pending 文档的读-改-写仍跨两个临界区 | `angelus/api/mcp.py` 的 `_pending`（23-25）是无锁读，`_write_pending`（26-28）是单独的整文档写；88（connect 追加事务）与 95（callback 删一个 state）都在两次调用之间改字典。`MCPStore.write_pending`（401-411）只序列化「写」这一段，因此并发 connect / callback 可能互相覆盖（丢一条事务或丢一次删除） | observed（静态；未复现） |
| 建议（proposed，不改码） | 给 pending 文档加一个「锁内读-改-写」的 store 方法（例如 `update_pending(mutate)`，内部 `with self._pending_lock:` 后再 `read_pending` + `write_pending`），API 层只调它。等价性：键与写入内容不变，只是把读也纳入同一临界区；风险：`chmod`（407）也会落在同一块内，持锁时间略增 | proposed |
| OAuth 路径仍用全局失效 | `angelus/api/mcp.py:105,109,121` 的 `invalidate()` 是全局口径（关闭进程内所有 Session 的 transport 并取消所有在飞 start），且发生在 `store.update_credentials` 之前；见「`angelus.mcp.service`」风险 4、5 | observed（静态；未复现） |
| 跨文档原子性 | catalog 与 secret 文档在 `create`（103-107 与随后的 secret 写）与 `remove`（170-173 / 175-177）里分属不同临界区，读者可能看到「有条目无凭据」的中间态（`_secret` 484-496 的默认值使其可读） | observed |
| 陈旧指纹键的清扫路径 | 没有任何路径按「陈旧指纹」清扫 `_bridges` / `_runtimes`：只有 session 级（`_detach_bridges(session_id)`，716-724 覆盖该 session 全部指纹）与全局（`close()`）失效会整段回收。`create_server`（218-228）不失效，`replace_server` / `remove_server` / `probe` 的 server 级失效只命中身份匹配的键 → 被指纹变化淘汰的旧键会残留到下一次 session/全局失效（静态推断；未测量实例数） | inferred |
| 与 `replace_bindings` 的关系 | 服务侧的串行来自 `angelus.console.state → angelus.admission.sessionExecutor` 两层 guard（`angelus/modules/mcp_module/service.py:302,305`）：它把「绑定校验 + `store.write_bindings`（315）」与执行启动互斥。`create_server`/`replace_server`/`remove_server`（225、237、247）在服务锁外调 store，但各自都在对应文档的 writer 锁内完成读-改-写，写者之间已按文档串行 | observed |

### 本节新增的 observed 事实（供汇总）

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.mcp.bridgeStart` | wait-for | leader 线程 | 601 跟随等待，锁外，上界 180s | `angelus/modules/mcp_module/service.py:45,601,674-675` | observed |
| `angelus.mcp.service` | acquire-while-held | `angelus.mcp.runtime`（manager 记账锁） | 650-673 块内 671 的 `detach`、705-738 块内 706 的 `detach_matching`；不含任何阻塞调用 | `angelus/modules/mcp_module/service.py:650-673,671,705-738,706`；`angelus/modules/mcp_module/runtime.py:185-190,238-250` | observed |
| `angelus.mcp.service` | （无阻塞嵌套） | `angelus.mcp.runtime` | 但 `_start_bridge` 在锁外调 `ensure_ready`（638-640） | `angelus/modules/mcp_module/service.py:630-641` | observed |
| `angelus.mcp.service` | （close / drain 在锁外且只针对已摘除实例） | `angelus.mcp.bridge` / `angelus.mcp.runtime` | 678 `discarded.close()`、680 `stale_runtime.drain()`；`_release_bridges`（749-769）无锁、不重扫 registry、先 drain 后 close | `angelus/modules/mcp_module/service.py:677-680,749-769` | observed |
| `angelus.mcp.service` | （失效阶段摘除精确实例） | `angelus.mcp.runtime` + `_bridges` | `detach_matching` 返回元组 → 身份比对（714）→ 摘缓存（727）；关闭阶段只消费该元组 | `angelus/modules/mcp_module/service.py:705-729,749-769`；`angelus/modules/mcp_module/runtime.py:212-251` | observed |
| `angelus.mcp.runtime` | （按 key / 按选择条件回收） | 自身（manager 条目） | `ensure_ready` 失败 → `_reclaim`（149）→ `drop` → `detach` + 锁外 `drain`；`_start_bridge` 失败/被撤销 → `detach`（671）+ 锁外 `drain`（680）；`_detach_bridges` → `detach_matching`（706）+ `_release_bridges` 锁外 `drain`（767） | `angelus/modules/mcp_module/runtime.py:142-160,192-210,212-251`；`angelus/modules/mcp_module/service.py:661-673,706-708,766-767` | observed |
| `angelus.mcp.runtime` | （状态机） | 自身（`_state`） | `start()` 的 `STARTING→READY`/`STARTING→FAILED` 守卫；`drain()` 的 `DRAINING`/`CLOSED` 不被覆盖 | `angelus/modules/mcp_module/runtime.py:74-95,111-126` | observed |
| `angelus.jsonStore.writer`（本模块视图） | （写者间串行） | 4 个 MCP 文档 | `document_write_lock`（**不是** `publish_json`）覆盖各自的读-改-写整段 | `angelus/modules/mcp_module/store.py:103,124,127,170,175,184,199,228,231,335,404,479,506` | observed |
| `angelus.console.state` / `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.jsonStore.writer` | `replace_bindings` 315（两层 guard 之内） | `angelus/modules/mcp_module/service.py:302,305,315` | observed（**与 writer 锁的叶子约定冲突**，已由父文档登记为第二处例外（T-CONC-10）） |
