# 首次执行的连接器传递与运行图完整性修复（2026-12-17）

问题已用临时会话复现：ensure_coordinator 显式选定连接器，但 materialize/rebuild_swarm 丢掉该选择，重新查询空的默认连接器后失败；coordinator 指纹却已标为可复用。下一次调用复用角色但保留空图，“全部”可能空跑成功，指定 coordinator 则报告 Unknown Session Agent target。

边界与契约：SessionService 负责运行时准备；SwarmGraphService 是现有运行图 materialize 入口。为 materialize/rebuild_swarm 增加可选 keyword-only connector_id，贯穿当前运行的显式选择，不更改持久化默认连接器。缓存仅在角色和图都准备成功后标为干净；匹配指纹但缺失/错绑 coordinator 的图必须修复后才返回。构建异常保留 dirty 状态，后续重试重新构建。

Architecture: PASS。所有权和依赖方向不变；不扩大执行目标的合法值，不将任意未知目标回退到 coordinator，不接触真实会话或调用付费模型。

实施范围：application_module/session_service.py、swarm_graph_service.py，以及临时数据回归和相关 INDEX。测试覆盖无默认连接器的显式运行、显式连接器覆盖默认值及 worker、缓存空图修复、构建失败重试、通过真实 HTTP 路由提交首次运行并读取调用事实。验证采用真实 Agent/Swarm/TraceStore 与假模型。

验证结果：新增五项回归通过，其中 HTTP 冒烟使用真实 Agent/Swarm/TraceStore 和假模型，分别选择 coordinator 与全部，要求一次主调用及可读取的输出正文。完整后端回归 407 passed、155 subtests passed、10 项原有跳过；git diff --check 通过。Implementation: PASS，真实 angelus-dogfood-v2 待用户重启后端后验收；真实状态只读检查，未改写或自动重跑。
