# Agent 语义改造进度审查（2026-12-17）

本次检查以实时源码和临时数据复现为准，不把计划或新增测试视为完整重构。

## 基线

- 主仓库：`production/angelus-desktop`，检查开始时 HEAD `bfb6355`。
- llmfetcher：本地 `main`，HEAD `92ee7da`；工作树已有未提交修改。
- 当前用户修改涉及 SwarmGraphService.control_nodes、动态图状态清理及任务输入说明，另有相关测试和索引。DeepSeek balance 插件及其他文档修改不属于此次语义重构的完成证据。
- 保留所有已有改动；未切换分支、提交代码、修改真实会话、停服或调用模型。

## 已有修改的审查结果

| 修改 | 结果 | 范围限制 |
|---|---|---|
| control_nodes 读取 SwarmViewSnapshot | 通过相关测试，能包含实时动态 worker、排除 routing node，不再因 typed 对象而回退旧蓝图 | 这是控制目标发现修正，没有新增身份或任务 schema |
| 动态删除清理 _node_states、忽略已删除节点的迟到事件 | llmfetcher 局部快照测试通过 | RunGraph 投影仍会从历史 assignments 重建已删除节点，尚未闭环 |
| Assigner 改为 Coordinator handoff | 文案测试通过，避免把 handoff 正文标成派发者 | 没有新增实际 created_by / dispatched_by 字段 |

AS-00 的工作树核查已完成；完整调用链/行为基线仍未完成。AS-01～AS-07
尚未实施。创建来源与任务参与混用、报告接收方与父级混用、跨执行重建等此前
发现的完整语义问题，不能因上述局部修改就标记解决。

## 新 Issue：单 Agent 停止

已复现：选择 Coordinator，或直接运行某个 worker 后，对该入口 Agent
发送 stop / force_stop。局部控制确实生效，图调度器返回携带 AgentRunStopped
的 AgentFailure，但 ExecutionService 将其包装成 RuntimeError；ExecutionAttempt
只根据全局控制器判断终态，因此错误记录 execution_failed。

本轮修复：ExecutionService 透传根节点的停止异常；ExecutionAttempt 将明确的
AgentRunStopped 记为 stopped。没有将局部 stop 升级为全局 stop，其他并发 Agent
仍独立运行。普通 provider/业务失败继续记为 failed。

验证：真实 AgentSwarm + 临时 Session + 受控假 Agent，覆盖两个入口身份、
两种停止模式；检查作用域、manifest 和 journal。另用真实 ExecutionGraph
同时运行两个假 Agent，验证停止一个时另一个不受影响。

```bash
.venv/bin/python -m pytest -q tests/test_execution_service.py tests/test_execution_attempt.py tests/test_agent_control.py tests/test_swarm_graph_control_nodes.py tests/test_subagent_prompt.py tests/test_execution_graph_target_dynamic.py tests/test_workflow_editor.py --disable-warnings --tb=short
```

结果：48 passed，23 subtests passed，48 warnings。首次受限环境的整组检查
卡在 TestClient，已中断；上述结果来自允许本地线程通信后的重跑。没有真实模型请求。

界面实际验收尚未完成。用户最初的“停止语义无效”未明确是按钮禁用、请求错误，
还是继续执行；本轮仅将有证据复现的终态分类错误标记解决。

## 删除节点投影残留（已修复）

复现：dispatch_task → dynamic_remove_agent → view_snapshot → apply_live_snapshot。
实时 snapshot.nodes 只剩 coordinator，但历史 assignments 仍含该 worker；
reducer 对 assignments 无条件 ensure_node，投影再次出现已删除 worker。

处理：当前拓扑只按 snapshot.nodes 重建；历史任务留在 tasks 审计索引；消失节点记录到
`removed_nodes` 并忽略迟到事件。已由 `tests/test_agent_semantics.py` 覆盖。

## 2026-12-17 后续工作树收尾

- 修复既有失败：`tests/test_swarm_graph_live_concurrency.py` 的 `_LiveSwarm` 测试桩接受
  `created_by` 关键字；`scripts/check-agent-identity.mjs` 改为断言新的显式身份字段、
  unknown 值与禁止边推断语义。
- `apply_live_snapshot` 现在记录消失节点的 `removed_nodes`、对重新出现的实时节点清除标记，
  迟到事件不会复活已删除节点；任务审计记录仍保留。
- 新增 `ExecutionGraph.rollback_task` / `AgentSwarm.rollback_task`：派发失败回滚将未发布
  任务关闭为 cancelled（运行中为 interrupted，不制造报告）、发出 `task:finalized`、移除
  孤立 live 节点并持久化历史；历史保存失败进入回滚失败聚合。`SwarmGraphService.dispatch_agent`
  的成功持久化也纳入回滚 try 块。
- 任务 API：未知 Agent 列表返回 404；详情工作包 objective/handoff/expected_artifacts 有界截断；
  补充分页、空历史、非法 limit、蓝图身份字段校验测试。
- 新增 `tests/test_agent_semantics.py`：身份/参与/派发者/报告接收方分离、报告目标拒绝、
  任务历史存储与恢复归一化、删除投影与迟到事件、派发回滚、任务 API 与蓝图 schema。

验证命令与结果：

```bash
.venv/bin/python -m pytest -q tests/ --disable-warnings --tb=short
# 379 passed, 10 skipped, 145 subtests passed, 104 warnings

node scripts/check-agent-identity.mjs   # passed
node scripts/check-frontend-architecture.mjs  # passed
cd llmfetcher && ../.venv/bin/python -m pytest -q \
  tests/test_graph_snapshot_roundtrip.py tests/test_graph_save_concurrency.py \
  tests/test_graph_tools.py   # 7 passed
```

未完成：真实浏览器 AS-05/AS-06 验收、创建失败/跨执行复用/完整重启重放矩阵、剩余教程与可审查提交。

### 重启后「身份未记录」修复（2026-12-17）

用户报告系统重启并刷新前端后 Agent 显示「身份未记录」。复现确认后端持久化执行图还原丢失
identity：普通工作流 Agent 事件不携带 identity，`RunGraphNode` 默认 `unknown`；旧 checkpoint
也没有 `participation`。修复：`ExecutionService` 在调度开始前将当前 Agent 身份事实写入
`graph:identities` journal 事件（含 origin/created_by/participation 及 task_id/reply_to/
dispatched_by）；`apply_journal_event` 重放该事件重建节点身份及 delegation/report 边。
新增回归覆盖 journal 事件解析与 ExecutionService 启动→重启投影链路。旧 checkpoint 缺失字段
按既有契约保持 unknown，不做旧会话推断或迁移。全量回归 381 passed / 10 skipped。
