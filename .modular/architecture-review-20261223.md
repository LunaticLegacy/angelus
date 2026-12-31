# Angelus 五项架构审查 · 2026-12-23

基线为 Angelus 5abdd1a 和 llmfetcher 6282b53，加上当时工作树里的未提交修改，包括检查点非阻塞取锁改动。此次只做审查和隔离实验。初审统计与模块分工见文末。证据按实际观测、受控交错和静态风险区分。受控交错证明顺序可达，不能推出线上出现频率。

## 决策

保留单进程和 Session 作为执行边界。先保证一个会话的恢复异常不会阻止其他会话启动，再保证首次恢复点、读侧隔离和执行身份一致。当前证据不要求重写调度器或更换存储。架构评估为 REVISE。本文列出建议，未改动生产行为。

|对象|写入者与读取者|必须保持的条件|
|---|---|---|
|运行生命周期|SessionExecutor 分配，ExecutionAttempt 转换，ExecutionService 接受控制|状态查询不等资源关闭，控制回执关联同一次执行|
|编排|Console 保存计划与拓扑，ExecutionGraph 调度，TaskBus 记录派发与汇报|依赖边只表达工作流，派发、创建和汇报可指向不同 Agent|
|持久化|TraceStore 记录执行事实，CheckpointStore 发布图，DurableContextStore 提交上下文|终态不可追加，恢复依据要可验证，缺少快照不可伪装为可续跑|
|所有权|WorkspaceCatalog 更新项目归属，ProjectService 组织转移|活动时间不能回写旧名字和项目，转移与执行准入互斥|
|显示|投影服务按执行读取，SessionPane 持有窗格状态|同一回放中的事件属于同一执行，慢读不占跨会话共享锁|

## 一、持久化和恢复

**AR-01 · P0 · 已复现**。在新建临时状态目录里保存一条终态执行，留下 queued 清单，再构造 AngelusCore。completed、failed、stopped、interrupted 四种情况均报 `cannot append to terminal trace execution`，导致初始化退出。普通重启测试只验证成功对账后再执行一次，覆盖不到中途退出。

写入顺序见 angelus/modules/execution_module/execution_attempt.py 的 transition 和 _run。先写 SQLite 终态，后写 JSON。reconcile.py 的 reconcile_interrupted_attempts 只根据清单决定是否追加中断，trace_store.py 的 append 拒绝给终态追加。angelus/core.py 第 123 行在全局初始化时调用。src-tauri/src/main.rs 第 20 行桌面退出直接 kill 子进程。实际 saturn-reviewer 最后观测为 running，不能由这个实验推断其库已出现终态错位。

建议由 TraceStore 提供只读终态与必要时间信息。核对 Session 和 execution_id 后，已有终态只补清单并保留有效检查点。上个进程确认退出且仍活动才写中断。坏库、缺行、无效指针隔离至该会话并给出可见诊断。还要覆盖对账中途再次退出和上下文压缩对账遗漏。core.py 只把本次新收集的 interrupted_ids 交给 durable.py 的 reconcile，若清单落盘后退出，下次可能没有 ID。验收用四种终态加两次重启，确认无重复事件、无终态倒退、健康会话可用。

**AR-02 · P0 · 已复现**。上一轮的非阻塞锁消除了等待边，却允许首次安全边界被跳过。暂停一个已取得 checkpoint_lock 但尚未决定是否提交的 agent:submitted 回调，此时另一个线程写入唯一的 agent:context_checkpoint。后者竞争失败后返回，前者因 context_safe 仍为假而不提交。再发完成事件也无法补做。实际日志有上下文事件，没有 checkpoint_committed，recovery_checkpoint 报无可恢复快照。实验使用受控事件和假 Swarm，验证的是检查点协议，不涉及真实压缩或付费调用。

应把首次安全事件序号与待提交请求独立记录，由单一写入者合并并在交接前检查待处理项。避免持 Console 等待写入者，只有实际提交成功才能确认安全边界。验证无后续事件时可恢复、写入失败显式报告、全量重放与快照加尾部一致。恢复是创建新尝试，不能依赖重放自动恢复旧线程。

## 二、并发与跨会话阻塞

**AR-03 · P0 · 已复现**。console_module/projection_service/service.py 的 messages → _all_agent_messages → steering → _cached_steering 在实例共享的 _steering_lock 内遍历 journal.events。两个临时会话都完成运行后，阻塞 A 的日志迭代，B 的 all 历史在 350 ms 观察窗内没有返回，B 的执行状态仍可读。释放 A 后两者均返回。该实验没有测得真实 HTTP 线程池耗尽，也不能证明就是上次全站卡死的原因。重启后没有内存 attempt 的 steering 分支直接返回空列表，实验覆盖持有 attempt 的情形。

建议按会话和执行维护独立归并状态。共享锁只维护缓存映射和淘汰，读取数据库与归并放在锁外或对应执行的锁内。缓存游标按本批最后实际处理的 seq 更新。用双会话屏障验证 A 未释放时 B 的历史、打开、状态和停止均可完成，并在高并发下测线程池排队时间。

**AR-04 · P1 · 已复现**。让已注册的强停回调等待信号，同时查询该会话 snapshot，350 ms 内未返回，释放后结束。llmfetcher/execution/control.py 已在自身锁外调用回调，但 session_executor.py 的 request_stop 和 execution_attempt.py 的 request_stop 仍持有外层锁。agent_control.py 对指定 Agent 停止还持有控制表锁。后者为静态检查。应先锁内确定尝试身份和停止意图，再锁外关闭资源，核对回执不越过下一次尝试。保证慢回调期间状态可读，重复强停不重复关闭资源。

## 三、执行图与任务生命周期

**AR-05 · P1 · 静态风险**。llmfetcher/swarm_module/execution_graph/graph.py 的 dispatch_task 先在拓扑锁内建任务，释放锁后放入 _dynamic_ready，再同步发布 task:dispatched。调度线程可以先发 agent:submitted。Angelus 的 swarm_graph_service.py 在 console.transaction 中执行派发，console_tools.py 在 dispatch_task 返回后才绑定计划叶。不能假定 Trace 的入库顺序等于业务因果顺序。上次现场正好先见 submitted 后见 dispatched，没有取得线程栈。

用真实 ExecutionGraph 加假 Agent 覆盖极速完成、派发后绑定异常、回报晚于再次派发和停止交错。以 task_id 关联，旧回报不得覆盖新任务，回滚后不能留下可执行的孤立任务。区分静态依赖、运行时派发与报告目标。运行期任务记录保存入口目前同时存在于工具和应用服务，可用注入的持久化接口消除反向依赖。

## 四、项目与扩展隔离

**AR-06 · P1 · 两种受控交错均已复现**。project_service.py 的 move_session 检查空闲后才清固定项和改归属。在清理点注入一次真实 SessionExecutor.start，实验中 queued 仍成功移动。session_service.py 的 touch_activity 先 get 再用旧对象整行 replace。在这两步间成功 rename 后，最终名字回到 Demo。由 workspace_catalog.py 第 101–108 行可见项目字段也会整行回写，项目回退为静态推断。

工作区应提供锁内只更新时间的操作。项目移动应与分配尝试共用准入边界，并规定固定项清理失败的恢复办法。不要简单套上相反锁序。replace_workflow 当前先 Console 再 idle_edit。导出也应测空闲检查后开始执行的窗口，归档锁与执行锁不同。

**AR-07 · P1 · 静态风险**。plugin_module/manager.py 的 load 和 unload 在管理锁内进入扩展 setup、teardown。mcp_module/runtime.py 在管理锁外启动和清理，但上层 service.py 的 tools 仍在共享锁内 close 旧桥并 ensure_ready。工具处理直接调用桥，没有经过本文件中可见的 runtime.lease。需验证 drain 是否真正观察到活跃调用。建议按资源保留操作代次，在锁外启动与清理，发布前重新核对代次。验收用假插件和假桥阻塞 A，同时检查 B 的连接和工具物化。未运行真实扩展服务。

## 五、前端与 SSE

**AR-08 · P1 · 已复现**。同一会话创建两次临时执行，对 events_combined 显式指定第一次。读取真实生成器时，图事件的 execution_id 是第一次，生命周期事件却来自第二次并含第二条输入。仅替换响应包装和服务查找，未经过网络。angelus/api/session_console.py 向 graph_events 传入指定 ID，但 events 和 ephemeral_events 使用当前来源，_tracked_stream 还会登记当前尝试的订阅。探针证明同会话跨执行混合，未观察到跨会话混合。

明确历史回放契约。若为双通道回放，两个通道都固定同一执行 ID，关闭实时增量和审批订阅。若只回放图，则不推送生命周期。运行态也需在尝试切换时重置游标，分别保留 graph、event、ephemeral 的编号空间。测试两次执行输入各不相同，回放第一次不得出现第二次内容。

**AR-09 · P1 · 部分复现**。对 run-stream-controller.js 注入同一来源的持久帧 5、5、4，回调收到三次，游标退到 4。该结果只证明控制器行为，未证明浏览器一定重复渲染。switchSession 先设正在打开，依次等待设置、历史、状态和图，restoreRunState 的失败或已完成提示还可能被后续准备就绪覆盖。api.js 没有统一读取截止时间。combined SSE 将若干读取异常转换为空数组，终态时可能正常关闭。

建议按窗格、Session、执行和通道判断重复，切换时取消旧读取并检查请求代次。历史、Agent 和运行状态分别显示加载失败，未知状态不自动重发。测试断流、旧请求迟到、切换同会话新尝试、一个接口不返回和双窗格独立重连。

**AR-10 · P2 · 结构治理**。发布时需要校验变更模块的公开 URL 和上游引用，覆盖暖缓存按钮、Enter、执行中追加和成功提交。架构声明先映射实际包和抽象节点，再校验导入。静态导入检查不能发现 同步回调 的锁等待。

## 验证与边界

15 个定向测试文件共 161 项和 87 个子测试通过，28 条警告。前端架构脚本通过。新增探针见[复现实验](architecture-probes-20261223.md)。这批实验针对既有测试缺口，使用临时目录和受控交错。没有启动真实会话、真实模型、真实 MCP 或重放用户任务。优先级按影响和可恢复性评估，不代表每个问题都已在线上发生。

## 范围与方法

|目录|文件|行数|
|---|---:|---:|
|angelus|145|30,784|
|llmfetcher|254|65,751|
|frontend/static|67|14,641|
|plugins|49|13,535|
|src-tauri/src|1|140|
|tests|81|14,535|
|scripts|32|6,623|

统计 py、rs、js、mjs、css、html，排除 vendor、node_modules、.venv、target、data、__pycache__。另看了架构声明和模板入口。前端架构脚本通过。Python AST 扫描仅统计 angelus/modules 下 from import 的跨模块目录关系，含函数内导入，未解析动态注册和对象回调。含类型引用时 62 条有向边，跳过 TYPE_CHECKING 分支后 50 条。余下一对直接双向引用为 application_module 与 console_module。该结果不代表运行期出现循环导入异常，也不能排除更长的环。

## 状态和调用方向

|组件|掌握的事实|应保持的边界|
|---|---|---|
|Tauri / CLI / Core|进程生命周期、状态目录与服务装配|先确认状态目录的运行所有者，再做崩溃恢复|
|SessionPane / PaneManager|窗格选择、草稿、请求代次、滚动|界面加载状态与执行状态分开，过期请求不改当前页|
|FastAPI / ConsoleProjectionService|HTTP、SSE 与历史查询|读取应有明确的超时和部分失败语义|
|SessionExecutor / ExecutionAttempt|单会话执行准入、运行中状态、停止、终态|执行准入与互斥配置修改共享边界|
|Console / SwarmGraphService|计划、配置、派发与工作流编辑|区分可编辑拓扑、运行时任务和历史执行图|
|llmfetcher ExecutionGraph / TaskBus|调度、任务归属、汇报和同步事件回调|回调时间与锁等待会直接影响调度|
|TraceStore / CheckpointStore|执行事实、图快照与恢复指针|终态以可验证记录为准，图快照加速重放并提供显式恢复依据|
|DurableContextStore|每个 Agent 的上下文版本和压缩事务|通过执行 ID 对账，避免把记录缺失解释为已成功|
|PluginManager / MCP|全局扩展注册、会话绑定、运行资源|慢回调不应长期占有共享管理锁|

