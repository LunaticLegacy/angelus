# Agent 工作流与任务委派操作教程

## 先选执行范围

左侧会话展开后，“全部”进入 Coordinator 并沿可达工作流执行。
选中某个具体 Agent 后发送消息，是对该 Agent 的直接对话，不自动执行普通后继，
也不重新领取它以前的任务。它在这轮对话中明确派发的新任务仍会调度。

搜索始终可用，只过滤列表，不改变当前选择；“全部”和 Coordinator 保持入口。
Subagent 单独滚动；收起保留搜索，换会话清空。

## 设置一个普通工作流

在右侧 Agents 打开执行图面板的“工作流配置”，新增 researcher 和 writer，
分别设置系统提示词。连接 Coordinator → researcher → writer，然后保存。
执行时选择“全部”，从 Coordinator 发起任务。无连接的普通节点不会成为隐式入口。
Mapper 组织前驱结果；Router 从普通后继中选择下一步。它们不定义报告接收方。

## 派发一个 Subagent

为 Coordinator 启用实际需要的 swarm/任务报告工具权限。明确要求它通过
`dispatch_subagent` 创建独立执行者，并提供 name、system_prompt、objective、
handoff、reply_to 和预期产物。若关联计划，plan_task_id 应指向已有叶子任务。
工具返回 task_id 后，用 `wait_for_reports` 等待该任务；Worker 提交结构化报告。

创建者、派发者和报告接收方分别显示，不要求是同一个 Agent。
未知事实显示“未记录”。动态新增但没有接受任务的 Agent 仍是普通工作流参与者。
普通工作流 Agent 不会因为运行时创建就变成 Subagent。

## 复用与查看历史

已结束任务的 Worker 可通过 `revive_agent` 接受新任务，获得新的 task_id。
旧任务及报告保留；普通固定节点不能用 revive 隐式转换成任务 Worker。
执行图“执行记录”中选择执行与 Agent，在详情的“任务历史”选择具体任务，
查看派发者、报告接收方、任务状态、目标、交接信息、预期产物和报告。
历史面板按选中的执行隔离；跨执行完整历史可通过任务历史 API 查询。

## 停止、删除与重启

停止某个 Agent 只向它发送局部停止；普通停止在安全步骤边界生效，强制停止
取消其已注册资源。停止入口 Agent 的终态是 stopped，不是 provider failure。
其他独立 Agent 不会因此被全局取消。“全部”的停止用于整个运行。

删除节点不删除任务审计；历史 assignment 不会将它重新加入当前拓扑。
重启只恢复定义、上下文、任务历史和收件箱，不恢复线程或自动执行旧任务。
未完成任务按恢复规则标成 cancelled/interrupted，不伪造成功报告。
旧版本数据不会自动迁移；来源缺失时不能由 parent、dynamic 或 task_id 猜测。
