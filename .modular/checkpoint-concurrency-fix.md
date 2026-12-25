# 检查点并发锁等待修复（2026-12-23）

saturn-reviewer（session_337862463572）的 Trace 最后停在 18:56:18，第 306 条事件 task:dispatched。协调者第 21 轮模型响应成功后并发调用 set_task_plan、dispatch_subagents，向 apps-review 派发了第一个任务；未记录子 Agent 开始执行。目标状态、Agent、历史接口均超时，随后其他会话接口也超时。线程池耗尽是可能的扩散机制，未取得在线线程栈，不能当作已确认的进程栈结论。用户随后自行 SIGKILL 服务。

已确认的代码问题是同步事件回调中的锁顺序反转：checkpoint_lock → Console.blueprint；dispatch_agent 则在 Console.transaction 内同步触发回调，形成 Console → checkpoint_lock。临时会话并发测试中，快照线程持有 checkpoint_lock 并等待 Console 时，另一个已落盘的派发事件不能返回；修复前稳定失败。

修复只修改 ExecutionService 检查点竞争行为：事件与关联任务状态仍先正常持久化，再尝试非阻塞获取检查点锁；已有快照正在生成时直接返回，不等待。获锁者仍生成完整检查点，并在 finally 中释放锁。争用期间的事件保留在 journal；RunGraphProjector 按快照 event_cursor 重放尾部，后续满足条件的回调仍可生成检查点。没有新增异步队列或持久化 schema，没有移动状态所有权。

定向验证：tests/test_execution_service.py、tests/test_run_graph_projection.py、tests/test_agent_semantics.py 共 43 项及 7 个 subtest 通过。并发回归验证 Console 仍被持有时派发回调可以返回、两个事件均已落盘、检查点存在、两条事件线程和执行 worker 都能退出。

真实会话数据未改写，未自动重启后端、恢复运行或调用模型。需要重启加载源码，并验收会话打开及新的 Subagent 派发；SIGKILL 前已发生的源码审查任务不会由本次修复自动续跑。
