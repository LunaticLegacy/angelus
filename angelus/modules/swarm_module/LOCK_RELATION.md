# swarm_module/LOCK_RELATION.md

- 父文档：[../LOCK_RELATION.md](../LOCK_RELATION.md)
- 范围：`angelus/modules/swarm_module/`（本目录仅 `session_executor.py` 含同步原语），状态 **initial**。本文件由锁粒度审计维护；父文档清单（`angelus/modules/LOCK_RELATION.md`）也登记了 `angelus.admission.sessionExecutor` 一行定义，**本文件是它的权威归属文档**。
- 证据：源码缩进静态阅读（本环境 `git` 不可用，未能记录 revision）；**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。等级口径：observed = 源码逐行可见；inferred = 由 observed 结构推论并注明假设；unresolved = 本区范围外或无法静态确认；proposed = 尚未实施的设计建议。
- 相关文档：[../execution_module/LOCK_RELATION.md](../execution_module/LOCK_RELATION.md)（`angelus.exec.attempt.lifecycle` / `angelus.exec.attempt` / `angelus.exec.manifest` / `angelus.exec.traceBuffer(.write)`）、[../console_module/LOCK_RELATION.md](../console_module/LOCK_RELATION.md)（`angelus.console.state` / `angelus.console.write` / `angelus.console.taskHistory`）。
- 本轮最重要的一条结论改动（`_starting` 窗口已封闭）：`start()` 仍然**只在准入锁内占位**（`session_executor.py:125-141`），`ExecutionAttempt(...)` 构造（151）、`before_start` 回调（152-153）与 `attempt.start(...)`（159）仍在锁外；占位由非锁互斥标记 `_starting`（50）+ 占位线程标记 `_starting_thread`（54）+ 就绪事件 `_start_ready`（59）承担。**占位期间 `request_stop`、`wait`、`snapshot`、`result` 不再"打到上一个 attempt"**：它们统一走新的 `_settled()`（82-96）→ `_await_start_settled()`（62-80），先在锁外等 `_start_ready`，再在锁内复查后进入临界区（observed）。因此上一版风险 1（"窗口内 `request_stop` / `snapshot` / `wait` 没有判活"）**已修复**；仍未覆盖的只有 `attempt` 属性（221-225，见风险 1）。

## 清单

| Lock ID | 定义 | 原语 | 实例范围 / 键 | 生命周期 | 证据 |
|---|---|---|---|---|---|
| `angelus.admission.sessionExecutor` | `swarm_module/session_executor.py:46`（`SessionExecutor._lock`）；对外门面 `idle_edit()`（108-114）与 `_settled()`（82-96） | RLock | 每 SessionExecutor（`Session.execution`，每 Session 一个） | Session 生命周期 | observed |

附带登记两个**非锁原语**（不是 Lock ID，不参与锁序）：

| 原语 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_start_ready` | `session_executor.py:59` | 占位关闭信号：占位打开时 `clear()`（141），关闭时 `set()`（106）；初始化即 `set()`（60） | 只在 `angelus.admission.sessionExecutor` 内读写（141 / 106 / 76 的引用快照） | observed |
| `_starting` + `_starting_thread` | `session_executor.py:50,54` | "当前有调用者正在锁外构造 attempt"及其线程身份（用于允许占位线程自身重入，77-79、92） | 普通 bool + int，只在 `angelus.admission.sessionExecutor` 内读写（139-140 置位、104-105 清除） | observed |

### `angelus.admission.sessionExecutor`

- 保护：`_attempt`（44）、`_attempt_number`（42）、`_starting`（50）、`_starting_thread`（54）、`_start_ready`（59）；`idle_edit()` 把"空闲判定 + 调用方整段配置提交"合成一个原子区间（111-114）。
- 获取点（逐行，直接 `with self._lock` 共 8 处）：72（`_await_start_settled` 复查）、91（`_settled`）、111（`idle_edit`）、125 / 154 / 161 / 171（`start` 的占位、发布、回滚、收尾四段）、224（`attempt` 属性）。
- 经 `_settled()` 间接进入（4 处）：188（`request_stop`）、200（`wait`，只取引用）、209（`snapshot`）、218（`result`）。这四处都**先**在锁外等占位关闭（90 → 80），再在 91 取锁并复查（92 命中则 `continue` 回到 90）。
- 锁内仍然存在的阻塞：`request_stop`（188-189）、`snapshot`（209-212）、`result`（218-219）与 `idle_edit` 的判活（112 → `snapshot()`）、`start` 的判活（126）都会转发到 `angelus.exec.attempt` 的 `snapshot`/`result`/`request_stop`（纯字段读，除 `request_stop` 见下）。`request_stop` 会进到 `execution_attempt.py:352-381`，其 journal 追加（376）与 manifest 原子写（377）现在发生在 `angelus.exec.attempt.lifecycle`（365-377）内、不再在 `angelus.exec.attempt`（`_lock` 块 366-374）内 —— **但它们仍在 admission 锁的临界区内**（observed，跨模块链）。`_write_manifest`（`execution_attempt.py:570-608`）的 fsync 发生在 377 → `execution_attempt.py:608` 的 `_write_json_atomically`（`checkpoint_store.py:24` 定义、39 文件 fsync、44 目录 fsync）。
- 已移出锁的（observed）：`ExecutionAttempt(self.session_id, number, self.root)`（151，内部 `execution_attempt.py:94-102` 建 `TraceStore`、`register_execution`（99）、journal（100）、checkpoint store（102））、`before_start(attempt)`（152-153）、`attempt.start(operation, start_data=start_data)`（159，内部 `execution_attempt.py:215-222` 的 lifecycle 锁 + `_write_manifest`（221）+ journal 写（222），以及 225 的线程启动）。
- 正确粒度范例：`wait`（200-205）在锁内只取 `_attempt` 引用（201），205 的 `attempt.wait(timeout)` 在锁外；注释 202-204 说明原因：worker 的第一个动作是读 `executor.attempt`（224，取同一把 `_lock`），持锁等待会饿死它。
- `attempt` 属性（221-225）刻意**不**走 `_settled()`：它在 224 直接取 `_lock`，因此在占位窗口内立即返回上一个 attempt（首次 start 时为 `None`）而不等待。这是"worker 首个动作必须能立刻读到已发布的 attempt"的配套约束（observed：发布在 154-158，`attempt.start` 在 159，故 worker 一定读到本次 attempt）。

## 非锁互斥标记与握手

| 标记 | 位置 | 语义 | 保护方式 | 证据 |
|---|---|---|---|---|
| `_starting` | `session_executor.py:50` | "有一个调用者正在锁外构造 attempt"的占位标记，承担原先由 `_lock` 全程覆盖的互斥；`start`（126）与 `idle_edit`（112）都以它判忙 | 普通 bool，**只**在 `angelus.admission.sessionExecutor` 内读写（139 置位、104 清除） | observed |
| `_starting_thread` | `session_executor.py:54` | 占位线程身份；允许占位线程自身通过 `before_start` 回调重入而不自锁（77-79、92 的比较对象） | 同上（140 置位、105 清除） | observed |
| `_start_ready` | `session_executor.py:59` | 占位关闭时 `set()`（106）、打开时 `clear()`（141）；等待方在锁外 `wait()`（80） | Event，读写都在 `angelus.admission.sessionExecutor` 内 | observed |
| `published`（局部变量） | `session_executor.py:144` | 记录 `self._attempt = attempt` 是否已发生在 154-158，决定异常回滚路径（161-170）是否要恢复 `previous`（164-165） | 函数局部，无需锁 | observed |
| `number` / `previous`（局部变量） | `session_executor.py:134-135` | 在锁内取出的序号与旧 attempt 引用，作为锁外构造与回滚的依据 | 函数局部，无需锁 | observed |
| `started`（局部变量） | `session_executor.py:174` | 收尾段在锁内读回的 `_attempt`；占位仍排除另一个 `start`，故必为本调用发布的 attempt（176 的 `assert`） | 函数局部 | observed |

- 占用/释放协议（observed）：`_starting = True` + `_starting_thread = get_ident()` + `_start_ready.clear()`（139-141，锁内）→ 锁外构造与回调（151-153）→ 锁内发布 `self._attempt`（154-158）→ `attempt.start`（159）→ 锁外异常分支在 161-170 里回滚 + `_release_start_reservation()`（169），或正常分支在 171-175 里读回 `started` + `_release_start_reservation()`（175）。`_release_start_reservation()`（98-106）必须持锁调用（101-102 的注释），它同时清两个标记并 `set()` 就绪事件（104-106），因此"打开着的占位 + 已置位的就绪事件"这种中间态不可观测。
- 等待协议（observed）：`_await_start_settled()`（62-80）循环"锁内查 `_starting`（72-76）→ 记录 `owner` 与 `ready` → 锁外 `ready.wait()`（80）"；若 `owner == get_ident()`（77）说明是占位线程自身重入，直接返回不等待。
- 互斥窗口的剩余可见性（observed 代码）：占位期间 `attempt` 属性（224）返回上一个 attempt；`idle_edit`（112）快速失败抛 `workflow_locked`；占位线程自身的重入调用（`before_start` 内调 `snapshot`/`request_stop`/`wait`/`result`）经 77-79 放行，观察到的也是**上一个** attempt（发布在它们之后）。

## 本地边

| From | Relation | To | 条件 | 源码 | 等级 |
|---|---|---|---|---|---|
| `angelus.admission.sessionExecutor` | acquire-while-held | `angelus.exec.attempt` | `idle_edit` 判活（112 → `snapshot()` 209-212）、`start` 判活（126）、`request_stop`（189）、`snapshot`（210）、`result`（219） | `angelus/modules/swarm_module/session_executor.py:112,126,188-189,209-212,218-219` | observed |
| `angelus.admission.sessionExecutor` | wait-for（锁外等 Event） | `_start_ready`（非锁原语）+ 占位线程 | `_await_start_settled` 在锁外 `ready.wait()`（80）；持锁等待会自锁，因为占位线程需要同一把锁发布与释放（72-76 的注释 65-68） | `session_executor.py:62-80` | observed |
| `angelus.admission.sessionExecutor` | handoff（已解除嵌套） | `angelus.exec.traceBuffer` / `angelus.exec.traceBuffer.write` | 原先经 `start` 内的 `ExecutionAttempt(...)` 与 `attempt.start` 间接嵌套；两者都在锁外（151、159），**该边不存在** | `session_executor.py:144-160` | observed |
| `angelus.admission.sessionExecutor` | wait-for | `angelus.exec.attempt.done` | `wait`（205）在锁外等待，有界 | `session_executor.py:200-205` | observed |

顺序约束（不在本文件设权威记录）：`angelus.console.state → angelus.admission.sessionExecutor`（先 Console 事务、后准入锁）由 `angelus/modules/application_module/swarm_graph_service.py:268-269`（注释 + `console.transaction()`）与 `284`（`idle_edit()`）、以及 `angelus/modules/mcp_module/service.py:298-299,303` 确定，权威表在父文档 [../LOCK_RELATION.md](../LOCK_RELATION.md)。准入锁之下的调用点在同方向追加目标：`angelus.console.taskHistory`（`angelus/modules/application_module/session_service.py:437` → `angelus/modules/application_module/task_history_service.py:9-12` → `console_module/task_history.py:44-50`）与 `angelus.mcp.service`（`mcp_module/service.py:315`（`write_bindings`）与 318-319（`with self._lock` + `_revision += 1`））。

## 风险

1. **`_starting` 窗口内仍未被等待协议覆盖的两处（observed 代码 / inferred 影响）**：`attempt` 属性（221-225）在占位期间返回**上一个** attempt（首次 `start` 时为 `None`），`idle_edit`（112）在占位期间快速失败抛 `workflow_locked`。另外占位线程自身的重入调用（`before_start`，152-153）经 77-79 放行，读到的也是上一个 attempt。三者都不会死锁（`attempt` 不等待；`idle_edit` 抛错），但调用方若在 `before_start` 里假设"attempt 已是本次的"，会拿到旧值。建议：把该约束写进 `start` 的 docstring（当前 117-124 只说明"prior attempt remains live"）。
2. **`_await_start_settled` 的 `ready.wait()`（80）没有超时（observed 代码 / inferred 可达性）**：占位关闭由 `_release_start_reservation()`（104-106）在锁内完成，`start` 的异常分支（160-170，`except BaseException`）与正常分支（171-175）都保证调用它，故当前不存在"占位永不释放"的正常路径（observed）。但若占位线程在 151（`ExecutionAttempt(...)`）内被永久阻塞（例如 SQLite busy timeout 5 s（`trace_store.py:79`）或 fsync 异常慢），`request_stop`/`wait`/`snapshot`/`result` 会**无界**等待到占位结束（inferred，未测量）。这是把"原本的 `_lock` 排他"换成"事件等待"后新增的等待点，建议加显式超时或在文档层写明"调用方可依赖的只有占位会结束"。
3. **`request_stop` 仍是持 admission 锁的阻塞（observed）**：188-189 持锁进 `execution_attempt.py:352-381`；其中 376 的 `journal.append`（`trace_store.py:199-238`，busy timeout `trace_store.py:79` = 5 s）与 377 的 `_write_manifest()`（`execution_attempt.py:570-608` → 608 的 `_write_json_atomically` → `checkpoint_store.py:39` fsync）都在 `angelus.exec.attempt.lifecycle` 内完成，而 admission 锁在整个 `_settled()` 期间未释放，因此这两处 I/O 也在 admission 锁内。这是本模块当前唯一"锁内 I/O"来源（observed 跨模块链；时长未测量）。注意本轮起它们**不在** `angelus.exec.attempt`（`_lock`）内，只在外层的 lifecycle 锁内。
4. **`idle_edit` 的跨度仍由调用方决定（observed）**：真实跨度 = 调用方 `with guard:` 块，当前两处 `application_module/swarm_graph_service.py:286-308` 与 `mcp_module/service.py:305-319`。两者内部都含 fsync、swarm 重建或 MCP 绑定写盘（见下）。这是"挡住 `start`"的设计代价，不是偶发。
5. **`before_start` 回调不再受锁保护（observed）**：`before_start(attempt)`（152-153）在锁外执行，此时 `self._attempt` 还是旧值、`_starting` 为真。生产实现 `application_module/execution_service.py:395-398` 的 `install_hook` 只做 `binding.attempt = attempt`（396）与一次条件性的 `journal.append`（398，`recovery is not None` 时）；但契约上它是"调用方传入的任意可调用对象"，若将来在其中回调 `executor.snapshot()`/`executor.attempt`/`executor.idle_edit()`，会看到旧 attempt（前两者）或拿到 `workflow_locked`（后者）（observed 契约 / inferred 风险）。
6. **`attempt.start`（159）在锁外，失败时靠回滚补偿（observed）**：若 159 抛错，161-170 会在锁内把 `_attempt` 恢复为 `previous`（164-165）、把 `_attempt_number` 退回 `number - 1`（166）并释放占位（169）；但 attempt 已经写下的 journal/manifest 事实不会被撤销（`execution_attempt.py:209-216` 已提交），留下"有序号但无 attempt"的持久痕迹（inferred，不影响进程内不变量）。
7. **`_attempt_number` 的单调性依赖回滚路径正确执行（observed）**：166 的 `number - 1` 假设窗口内没有第二个 `start` 成功（由 `_starting` 保证）。若有人绕过 `start` 直接改 `_attempt_number`，该假设失效。
8. **重入放行规则的对称性（observed）**：`_await_start_settled` 用 `owner == current`（77）放行占位线程自身；`_settled` 的复查（92）用同一判据。两者一致，因此占位线程通过 `before_start` 重入不会自锁。但若有第三方线程替占位线程调用（例如把 `executor` 交给另一个线程的回调），它会走等待路径直至占位关闭（inferred）。

## 临界区与锁粒度

- 审计范围：`angelus/modules/swarm_module/session_executor.py`（本目录唯一含同步原语的文件）；只读引用 `angelus/modules/execution_module/execution_attempt.py`、`execution_module/trace_store.py`、`execution_module/checkpoint_store.py`、`angelus/modules/application_module/swarm_graph_service.py`、`application_module/execution_service.py`、`application_module/session_service.py`、`angelus/modules/mcp_module/service.py`、`tests/test_workflow_editor.py` 作为嵌套与回调的落地点（未修改任何源码）。
- 方法：按源码缩进核定每个 `with` 块起止行。**未做运行时测量**，不给实例数、耗时、吞吐，也不声称无死锁。
- 上一版已移除的旧临界区描述（均与当前源码不符，observed）：①"`start` 在锁内构造 attempt + `before_start` + `attempt.start`"——现在锁内只有 125-141，构造/回调/启动分别在 151、152-153、159（锁外）；②"锁内 SQLite 建库/注册"——现在在 151 的锁外路径；③"`idle_edit()`（52-58）"——现在是 108-114；④"`start` 的占位/发布/回滚/收尾段为 69/92/99/105"——现在是 125/154/161/171。
- 本轮新增/删改的结构（observed）：`_await_start_settled`（62-80）、`_settled`（82-96）、`_release_start_reservation`（98-106）为新增；`request_stop`/`wait`/`snapshot`/`result` 改为经 `_settled()` 进入（188、200、209、218）；`attempt` 属性保持裸 `_lock`（224）。

| Lock ID | 受保护状态 | 获取点 | 临界区跨度 | 锁内 I/O 或阻塞 | 粒度评估 | 证据 |
|---|---|---|---|---|---|---|
| `angelus.admission.sessionExecutor` | `_attempt`（44）、`_attempt_number`（42）、`_starting`（50）、`_starting_thread`（54）、`_start_ready`（59）；`idle_edit` 期间额外覆盖调用方的整段配置提交 | 72, 91, 111, 125, 154, 161, 171, 224（直接）；188, 200, 209, 218（经 `_settled()`） | 72-76；91-96（含 `yield` 95，`idle_edit` 的真实跨度延伸到调用方 `with` 块）；111-114；125-141；154-158；161-170；171-175；224-225 | 无直接的磁盘/线程 I/O；仍有跨锁转发带阻塞：`request_stop`（189 → `execution_attempt.py:352-381`，含 journal 写 376 与 manifest fsync 377）、`snapshot`（210 → `execution_attempt.py:387-390`，纯字段读）、`result`（219 → `execution_attempt.py:392-396`）、`start` 判活（126 → `attempt.snapshot()`）。`idle_edit` 覆盖的调用方区块含 console 落盘、swarm 重建与 MCP 绑定写盘（见下） | 锁本身已收窄（构造/启动出锁，转发路径由 `_settled()` 保证"看到已就绪的 attempt"）；偏大的是 `idle_edit` 覆盖的调用方代码与 `request_stop` 的转发 | observed |

### `angelus.admission.sessionExecutor`

- 受保护状态与不变量：`_attempt`（`angelus/modules/swarm_module/session_executor.py:44`，唯一活跃/最近 attempt）、`_attempt_number`（42，进程内单调序号）、`_starting`（50）与 `_starting_thread`（54）、`_start_ready`（59）。`idle_edit`（108-114）把"空闲判定 `_starting or is_active_state(self.snapshot().state)`（112）"与"调用方提交完成"之间的互斥作为契约（docstring 110）。不变量（observed，注释 47-49、136-138、155-156、172-173）：`_starting` 为真时，任何第二个 `start`（126）或 `idle_edit`（112）都被拒绝；`request_stop`/`wait`/`snapshot`/`result` 通过 `_settled()` 等到占位关闭后才进入；`started = self._attempt`（174）必为本调用发布的 attempt。
- 获取点（逐行）：72（`_await_start_settled`）、91（`_settled`）、111（`idle_edit`）、125（`start` 判活 + 占位）、154（发布 `_attempt`）、161（异常回滚）、171（收尾读回 `_attempt` 并清占位）、224（`attempt` 属性）。
- 临界区真实跨度（缩进 observed）：72-76；91-96；111-114；125-141；154-158；161-170；171-175；224-225。`start` 的锁外片段：144-153（局部量声明；`ExecutionAttempt(...)` 151；`before_start` 152-153）与 159（`attempt.start`）与 176-177。`_settled()` 的调用点跨度：188-189、200-201（锁内）+ 205（锁外等待）、209-212、218-219。
- `idle_edit()` 临界区是否仍覆盖 workflow 提交：**是**（observed）。`replace_workflow`（`application_module/swarm_graph_service.py:263-315`）先取 `console.transaction()`（269）、在只读准备之后才取 `idle_edit()`（284），`with guard:`（286-308）覆盖：revision 校验（287-288）、候选校验结果判定（289-292）、`console.replace(candidate)`（295，**不再当场落盘**：事务内 `save()` 只挂 `_pending_write`，落盘由 300 的显式 `console.commit()` 完成，见下）、`materialize`（296 → `application_module/session_service.py:397-439` 重建 swarm、437 行 `restore_task_history` 读 task-history 文件）、以及回滚路径（297-308，含 `_rollback_failures(console, previous)` → `console.replace(previous)` + 其自身的 `console.commit()`，第二次落盘）。`return self.topology(session_id)`（315）在 `with guard:` 之外（仍在 console 事务内，observed）。MCP 侧对应跨度为 `mcp_module/service.py:299-319`。
- 锁内 I/O 或阻塞（逐项）：
  - 直接：**无**（`start` 的锁内四段、`idle_edit` 的锁内部分、`attempt` 属性都只做字段读写与 Event 操作，observed）。
  - 间接（经 `angelus.exec.attempt`，observed）：`request_stop`（188-189）→ `execution_attempt.py:352-381`：372 `self.controller.request_stop`（llmfetcher 控制器，unresolved，且在 `angelus.exec.attempt` 的 `_lock` 块 366-374 内）、376 `journal.append`（`trace_store.py:199-238`，在 `angelus.exec.attempt.lifecycle`（365-377）内）、377 `_write_manifest()`（`execution_attempt.py:570-608` → 608 的 `_write_json_atomically`（`checkpoint_store.py:24-53` 含 fsync），在 lifecycle 内）、380 `_reject_pending_approvals`（在两把锁之外）。
  - `idle_edit` 覆盖的调用方区块（observed，属调用方而非本锁）：`console.replace`（`console_state.py:402-413`）→ `save()`（373-392）：事务内只把快照挂到 `_pending_write`（389-391），真正的落盘由调用方显式 `console.commit()`（`console_state.py:350-371`，`swarm_graph_service.py:300`）或 `transaction()` 的 `finally`（`console_state.py:346-348`）完成 → `angelus.console.write` = `_ConsoleWriter.commit`（`console_state.py:117-123`，锁 119、写 122，含 fsync，**因此事务内 `commit()` 的 fsync 落在 `angelus.console.state` 跨度内**）；`materialize`（`swarm_graph_service.py:296`）→ `session_service.py:397-439` 的 swarm 重建与 `task_history.py:51-58` 的整文件读；MCP 路径的 `write_bindings`（`mcp_module/service.py:315` → `mcp_module/store.py` 的 JSON 写，C 区）。
- 异常与取消路径：全部用 `with self._lock`，异常保证释放（observed）。`idle_edit` 用 `@contextmanager`（108），`raise RuntimeError("workflow_locked")`（113）发生在 `yield`（114）之前，锁由 `with` 释放；调用方在 `except RuntimeError`（`application_module/swarm_graph_service.py:309-312`、`mcp_module/service.py:320-323`）把它翻译成业务错误。`start` 的判活失败（126-132）在锁内抛错后同样释放（占位尚未打开，无需清理）；锁外失败（151-159）由 160-170 的 `except BaseException` 在锁内回滚 `_attempt`、`_attempt_number` 并 `_release_start_reservation()` 后重抛（observed）。回滚分支本身若再抛错（锁内只有字段赋值与 Event.set，未见抛错点），占位可能残留 —— 当前不可达（observed 代码）。`_settled()` 的 `yield`（95）在 `with self._lock` 内，调用方异常时由 91 的 `with` 释放（observed）。
- 嵌套获取：`angelus.admission.sessionExecutor → angelus.exec.attempt`（observed：112→209-212、126、189、210、219）；持本锁期间调用方还会取 `angelus.console.state`（同一锁重入，`application_module/swarm_graph_service.py:295`，该锁在 269 已持有）与 `angelus.console.taskHistory`（`application_module/session_service.py:437` → `application_module/task_history_service.py:9-12`）——即 `admission → taskHistory` 亦成立（observed，静态调用链）。`wait`（200-205）刻意把阻塞等待放到锁外；`start` 已把 `ExecutionAttempt(...)`/`before_start`/`attempt.start` 移到锁外，因此 `admission → angelus.exec.traceBuffer(.write)` 的嵌套边**不存在**（observed）。
- 粒度评估：**锁本身已收窄为"判活 + 占位 + 发布 + 转发"**。新增的 `_settled()`/`_await_start_settled()` 没有扩大临界区（等待都在锁外，72-76 与 91-96 只做字段读与循环判定），但引入了一个**无超时的等待点**（风险 2）。剩余可优化的两处：`request_stop`（188-189）在锁内转发到 attempt 的持久化路径（风险 3），以及 `idle_edit` 的调用方跨度（风险 4）。
- 建议（proposed，本轮不改码）：
  1. `request_stop`（188-189）：可改为"锁内取 `attempt` 引用 → 锁外调 `attempt.request_stop(...)`"（与 `wait` 200-205 同构）。等价性理由：`request_stop` 需要的是"取到当前 attempt"，不需要在整个停止路径上排除 `start`；`attempt.request_stop` 自身的状态守卫（`execution_attempt.py:367-368`）仍会拒绝终态。风险：与 `start` 的占位窗口交错，需要沿用 `_settled()` 保证"看到的是已就绪的 attempt"。
  2. 给 `_await_start_settled` 的 `ready.wait()`（80）加显式超时（风险 2），或至少把"占位必然结束"的前提写进 docstring（63-69）。
  3. `idle_edit` 的跨度已收窄一半：只读准备（`application_module/swarm_graph_service.py:274-283`）与 `self.topology(...)`（315）都在 `with guard:`（286-308）之外。剩余 286-308 内的 `console.replace`（295）、`materialize`（296）、`console.commit`（300）与回滚路径（297-308）都直接作用于 live swarm，建议留在守卫内；若将来要拆 `materialize`，必须保证"新 swarm/agents 的构造与发布"整体仍在互斥内，否则 `start` 可能看到半成品配置。该调用点在 application_module（非本文件），仅作建议。
  4. 保持 `wait`（200-205）"锁内取引用、锁外等待"的写法，并在新方法上沿用，把它写成显式约束。
  5. 把 `attempt` 属性（221-225）"不等待占位"的理由写进该属性的 docstring（当前 223 只说"without creating a new one"）。

### 覆盖与未决

- 未核对：`before_start` 回调在所有调用点上的实现（本轮只确认生产路径 `application_module/execution_service.py:395-398`；测试与 `scripts/` 下的调用点未逐一核对）→ unresolved。
- 未核对：`mcp_module/service.py:283-327`（`replace_bindings`，其中 console 事务 299、`idle_edit` 303、`with guard:` 305-319、`write_bindings` 315、`self._lock` 318-319、`_release_bridges` 在 326 的 `finally` 内于两道 guard 之外）的完整跨度（其它并行工人维护，本文件只引用行号）。
- 未核对：`session_service.py:397-439` 的 `rebuild_swarm` 内部是否另有锁（属 `application_module` 文档范围，见 [../application_module/LOCK_RELATION.md](../application_module/LOCK_RELATION.md)）→ unresolved。
- 未测量：`start`/`request_stop`/`idle_edit` 临界区的实际时长，`_await_start_settled` 的等待次数与最长等待；**未运行任何测试**（含 `tests/test_workflow_editor.py:174-189` 的 `idle_edit` 串行化断言，本轮为文档同步未执行）。
- 引用边界：`angelus/modules/execution_module/`、`angelus/modules/console_module/` 的锁家族属本文件作者的另两份文档；`llmfetcher` 侧（`ExecutionController.request_stop`）见 [../../LOCK_RELATION.md](../../LOCK_RELATION.md)。
