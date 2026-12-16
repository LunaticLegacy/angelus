# 上下文摘要与压缩历史 Schema 设计

状态：**存储与压缩流程已接入，自动验证通过，待用户验收**。
用户在完成 schema 设计后已授权实施。没有直接修改真实会话数据库。
DDL：[context-storage-schema.sql](context-storage-schema.sql)。SQL 用于空的内存库验证，不是迁移脚本。

## 1. 目标与范围

同一 Agent 的活动消息、归档原文、工具结果、摘要、压缩历史与当前状态共用一个 SQLite。
保留 `context.json` 作为数据库入口；SQLite 是摘要及提交状态的唯一权威。
既能恢复当前上下文，也能审计一次压缩的输入、结果、失败、重试和最终提交。

首版覆盖默认 linear 及组合它的 graph。Sage 分支状态的 schema/适配不在本轮范围，
实施时不得把 Sage 文件按 linear 格式打开或静默丢弃分支。已授权实现存储、压缩流程与只读 API；旧格式转换未获授权，
不自动扫描、转换、删除旧会话，不从不完整日志伪造历史压缩请求。

## 2. 所有权与依赖

- context handler：选择压缩边界、构建请求计划、解析摘要、决定归档/保留内容。
- context storage：schema、事务、revision 检查、摘要/压缩记录读写和分页。
- provider dispatcher：在真实 dispatch 边界提供每次请求尝试快照与结果；不拥有上下文状态。
- Agent：协调完成后的 checkpoint；宿主传 execution_id（可空），不把 Session 身份逻辑塞进 llmfetcher。
- execution journal：外部观察日志，通过 compaction_id/attempt_id/generation 关联 SQLite 提交。
- HTTP/UI：只读查询投影，不执行 SQL、不恢复模型、不改写历史状态。

沿用 handler -> storage、Agent -> handler/fetcher、宿主 -> llmfetcher、UI -> API；
禁止 storage -> API/AgentSwarm。没有新增运行模块或反向依赖。

## 3. 文件和 JSON 入口

```text
agents/<agent>/
  context.json
  context.json.sqlite3
```

拟议 JSON：

```json
{
  "format": "angelus.context",
  "format_version": 1,
  "storage": "sqlite",
  "database": "context.json.sqlite3",
  "context_id": "ctx_uuid",
  "checkpoint_generation": "generation_uuid",
  "current_summary_id": "summary_uuid",
  "last_compaction_id": "compaction_uuid"
}
```

后三个字段是最近提交的镜像提示，可为空；加载必须查询 DB 的 context_state，
不能用 JSON 镜像决定加载哪份旧摘要，也不能因镜像落后回滚 DB。
format_version 是**新入口格式**版本，与 SQLite `PRAGMA user_version=1` 分开。
当前已有无版本 JSON 读取器会拒绝新格式，必须在后续实施中显式加入新格式分支；
此提案不意味着直接给旧文件加字段就能生效。

JSON 不再内嵌 abstract、消息数组、摘要历史或不断增长的压缩 ID 列表。
context_id 必须与 DB 匹配；database 只能指向同目录数据库，禁止目录逃逸和意外串库。
数据库缺失/损坏是可见错误，不能回退成空会话。读取过程不更新 JSON。

首次建立上下文：先提交含 context_state 的数据库，再原子发布 JSON。已存在的 JSON
始终可定位同一个 DB；之后 DB 提交成功而 JSON 镜像写入失败，不得当作 DB 回滚。

## 4. 表与职责

| 表 | 语义 |
|---|---|
| messages | 当前活动原消息，保留 timeline + JSON payload 形状 |
| archive | 被摘要替代的完整原消息；归档移出 messages |
| tool_results | 独立的完整工具结果及图片引用 |
| summaries | 不可变摘要实体；summary_id 直接复用 ContextSummaryItem.item_id |
| compactions | 一次逻辑压缩的计划、边界、生命周期及提交关联 |
| compaction_attempts | 一次压缩中的每次可观测 dispatch，含重试/回退 |
| context_state | 单行当前状态：摘要引用、revision、generation、轮次及 handler 元数据 |

同一个 SQLite 已经对应一个 Agent，不在所有表重复 session_id/agent_id。
execution_id 允许空，支持不属于宿主执行图的显式压缩；不是跨数据库外键。
时间统一 Unix 秒 REAL；duration_ms 用毫秒。ID 使用独立随机 UUID 文本，不能用轮次作主键。

### summaries

保存摘要全文、timeline、source_item_ids/source_timelines/source_result_ids 三组 JSON 数组、
origin 和创建时间。保留现有 ContextSummaryItem 的数据，不发明第二套摘要 ID。
数组元素类型、ID/时间线对应关系、来源工具结果必须由 storage 契约校验。
历史摘要不覆盖、不随下一次压缩删除；当前生效与否由 context_state.current_summary_id 决定。
上下文编辑产生的摘要 origin=context_edit，不伪造一次模型压缩。

### compactions

- base_revision/base_checkpoint_generation/base_summary_id：压缩所依据的已持久化状态。
- plan_json：完整 CompactionRequestPreview：text、system_prompt、temperature、max_tokens、
  messages、omitted、threshold、round。创建时冻结，不能在事后用当前配置重建。
- boundary_json：明确 archive/retain 的 item_id + timeline；旧摘要引用来自 base_summary_id。
- output_summary_id：生成成功后指向 summaries；generated 摘要并不等于当前摘要。
- output_attempt_id：明确哪次请求尝试产生该摘要；storage 校验它属于同一 compaction 且已成功返回。
- committed_checkpoint_generation：只有 committed 状态才有，关联最终上下文提交。
- error_json：stage(request/parse/commit 等)、type、message；取消与中断单列状态。

**替代/归档范围与实际模型输入覆盖不是一回事**：输入预算可能省略旧消息，或仅保留
超长条目的尾部。plan.text 和实际 attempt.request_json 保留当时真实输入文本，不能
依据 boundary 推断模型看到了全部原文。首版不声称能把每个输入字符精确映射回原消息。

### compaction_attempts

每次可观测的 LLMFetcher provider dispatch 之前持久化 request_json、实际选择的 provider/backend/model，
重试/回退增加 ordinal，不能把同一次逻辑压缩的多个请求误计为多个摘要。
request_json 使用已有 credential-free RemoteRequestSnapshot 形状，图片使用可序列化的
持久引用；这是 provider-neutral 请求，不宣称等于厂商最终 HTTP 字节。
SDK 内部隐式重试在没有 transport hook 时不可逐次观测，不得把 attempt 行数称为 HTTP 请求次数。
不保存 API Key、认证头、endpoint。原对话和模型回复仍按原有内容策略保存。

结果包含 raw_response、usage_json、时间/耗时、错误。raw_response 保存完整最终回复，
包括解析失败的内容；默认不逐 chunk 写库。崩溃于流式输出中途，不保证有半段回复，
也不能续接旧 HTTP 请求。usage_json 复用现有 TokenUsage 字段，不新增缓存 IR；
未收集到 usage 为 null，不能通过状态填造零值或账单数据。

### context_state

current_summary_id 是当前摘要的唯一权威。last_compaction_id 记录最近提交的逻辑压缩，
不要求其输出永远等于当前摘要（之后可能执行 context_edit）。
revision 随每次上下文提交递增，generation 标识该提交；两者不是可恢复的历史数据库
快照。查询历史压缩能查看冻结的请求/摘要，但不能据此宣称可还原任意旧活动上下文。

handler_state_json 容纳现有 context_editing 和 graph_checkpoint 引用等有归属的元数据；
可达的图文件必须先落盘，再把引用与当前状态一起提交。不能借此偷偷删除 Sage 分支。

## 5. 生命周期和原子提交

```text
started -> generated -> committed
   |           |
   +-> failed  +-> failed (提交失败，摘要历史仍可见)
   +-> cancelled/interrupted
               +-> cancelled/interrupted/superseded
```

1. 先将内存里尚未保存的最新消息和工具结果落盘，建立新的 revision/generation；
   与 compactions.started 计划/边界的创建共用事务。自动压缩通常在轮次 save 之前触发，
   不能假定输入涉及的最新助手消息已经存在于库里。
2. 按同一快照准备请求。每次实际 dispatch 前插入 attempt.started，提交后再访问远程。
   不在等待模型时持有 SQLite 写事务。
3. 每次尝试结束保存结果；成功解析时在短事务中插入 summaries，关联 output_attempt_id，
   并更新 compaction.generated。
   格式错误也保留 raw_response，但不切换当前摘要，不移动活动消息。
4. 应用摘要使用 `BEGIN IMMEDIATE`，检查当前 revision/generation 仍等于 base。
   不一致则标记 superseded，保留结果供检查，不归档或覆盖新上下文。
5. 一致时，**同一事务**完成：验证来源仍为选定的活动项、归档选中消息、移出 messages、
   保留其余消息与工具结果、切换 current_summary_id、递增 revision、写新 generation、
   标记 compaction.committed、更新 last_compaction_id。任一步失败整体回滚。
   不删除按 result_id 引用的工具结果。
6. DB commit 成功后再更新 JSON 镜像并发 journal committed 通知；DB 是判断提交的依据。
   JSON/日志写入失败与 DB 提交失败分开报告，不重发模型，也不重复归档。

执行日志使用 compaction_started/generated/committed 等明确阶段；既有 compact_success
不得继续混用“模型解析成功”和“上下文已提交”两种含义。提交日志缺失时历史 UI 仍能
从 DB 判断 committed；可以在后续宿主协调阶段按 compaction_id 幂等补记，不双计 usage。

没有被 DB 事务解决的问题不能用 schema CHECK 掩盖：CAS、边界完整性、不可变字段、
summary 来源校验、写入顺序必须在 storage 方法中执行并做故障注入验证。

## 6. 崩溃恢复和保留

- started：输入已保存；没有终态不能当成无调用/成功，显示未完成。
- generated：结果和摘要已保存，但尚未应用，不自动替换当前上下文。
- committed：从 context_state/summaries 恢复，与 JSON 镜像/通知是否最新无关。
- 只读查询不把 started 改成 interrupted。运行所有者在确认原进程不再活跃后显式协调
  遗留 opened 记录为 interrupted，再允许新压缩，不能仅凭页面刷新判定中断。
- 每库最多一个 started/generated 压缩；普通上下文提交仍可推进 revision，最终由 CAS 检查。
- 不自动恢复旧网络流，不自动重新计费调用，不自动应用 generated 历史结果。
- 首版不自动清理压缩原文或历史摘要；保留策略单独设计，不能删掉当前引用或来源证据。

## 7. 存储接口草案

```text
begin_compaction(snapshot, plan, boundary, execution_id?, trigger) -> CompactionRecord
begin_compaction_attempt(compaction_id, request_snapshot, backend) -> AttemptRecord
finish_compaction_attempt(attempt_id, result/error) -> AttemptRecord
record_generated_summary(compaction_id, summary) -> SummaryRecord
commit_compaction(compaction_id, expected_revision) -> ContextHead
load_context_head() -> ContextHead
load_summary(summary_id) -> ContextSummaryItem
list_compactions(before?, limit) -> page (无大段正文)
get_compaction(compaction_id) -> 计划/边界/摘要/状态
list_compaction_attempts(compaction_id) -> attempts
```

begin/finish/final commit 都必须有调用者稳定 ID 和幂等语义；已 committed 的同 ID 不重复
归档/计数，终态不能改回 started。对状态和不可变字段的非法更新明确报错。

API/UI 后续通过以上端口投影，不直接 SQL JOIN。当前“压缩输入”仍是未来预览，历史
压缩页使用 compaction_id 加载保存内容；不得用当前预览冒充过去的实际请求。

## 8. 验证与后续实施顺序

设计审查：边界明确；无反向依赖；DB 为单一权威；无跨 JSON/SQLite 原子承诺；
普通轮次、自动压缩的未保存输入、并发编辑、重试/回退、失败回复与空 usage 均有归属。

实施顺序（存储/运行/API 已完成；历史 UI 留待独立交互设计）：
1. 新 storage schema/typed record/事务和 in-memory SQL 约束测试。
2. handler 保存/加载摘要引用与 canonical head；单独处理新格式识别。
3. 压缩计划冻结、真实 dispatcher attempt hook、generated/committed 生命周期。
4. checkpoint/graph pair、journal 幂等关联和故障恢复。
5. 只读查询/分页及历史压缩 UI；最后考虑另行授权的一次性转换工具。

必要验收：同库摘要读取、至少两次压缩历史保留、失败不改当前摘要、事务中断无半归档、
并发 revision 冲突不覆盖、DB 成功但 JSON/日志失败仍可恢复、重启无自动远程调用、
attempt 重试序号和实际模型准确、只读分页不修改状态、graph 引用先写后提交。

## 9. 当前验证结果

设计审查：PASS。实现验证：PASS（存储、运行、只读历史 API）。
已在独立内存 SQLite 执行 DDL，验证外键/版本、单个开放压缩、非法生命周期及引用/JSON
拒绝、归档事务回滚、最终摘要切换与提交标记。已执行运行适配、请求 hook、失败注入/CAS/重启加载验证；测试使用临时数据库与模拟模型。

## 10. 实施记录

- `llmfetcher/context_handlers/durable.py`：ContextHead、七表静态 DDL、命名 SQL 绑定、
  revision CAS、不可变摘要、原子归档/切换、分页/详情和仅所有者可调用的中断协调。
  DDL 内嵌于模块供打包和 SQL 静态检查；本目录 SQL 仅作完整参考，不自动执行迁移。
- `linear/handler.py`：新 SQLite 上下文默认写 format_version=1 入口；摘要只存在 DB。
  压缩前将最新内存消息/工具结果和 started 计划一起提交，generated 摘要先保存，最终
  归档/当前状态/committed 同事务。绑定前的纯内存用法不会凭空创建持久化历史。
- 新格式运行时加载完整活动上下文；网页历史/归档 API 仍按最大 200 条分页，避免
  把分页窗口当成完整模型记忆而丢掉更早的活动消息。
- 默认 LLMFetcher 的 fetch_stream 在可观测 dispatch 边界保存每次尝试。自定义旧协议
  compactor 若无观察 hook，记录单次逻辑 fetch，并在 request._observation 标明 logical_fetch，
  不冒充逐次 HTTP 审计。没有新增缓存 usage IR。
- Graph 写入不可变图文件后再提交 DB 引用；读取图元数据经过 canonical head，不依赖
  JSON 镜像的 generation。上下文编辑同事务替换活动内容及摘要引用。
- Agent 预先绑定 checkpoint；宿主 agent:start 绑定 execution_id。启动仅协调已由
  execution manifest 确认中断的 execution_id，读取历史不改变任何运行状态。
- JSON 已存在时镜像写失败不否认 DB 提交；首次发布 JSON 失败会报告错误，已提交 DB
  保留，可通过已配置的 checkpoint 路径加载其同名有效新格式 sidecar 后恢复。
- 已加载的当前无版本 SQLite 格式继续原保存路径，不自动转换；不支持的更旧格式不
  新增兼容。自定义 row storage 和 Sage 路径不强行切换。历史摘要不会从残缺日志伪造。
- 只读 API：GET /api/sessions/{id}/agents/{agent}/context/compactions?before=&limit=
  及 GET .../compactions/{compaction_id}。列表不含大段正文；详情包括冻结计划、摘要、
  尝试/原始回复。无新格式历史的上下文 available=false，未伪装成已审计的空历史。
- 当前“压缩输入”页仍表示未来请求预览；本轮未重排压缩历史 UI。

最终定向回归 233 项、38 个子用例通过，SQL 绑定检查通过。覆盖取消、准备阶段失败、
幂等通知、失败回复保留、重试、事务回滚、并发冲突、JSON 落后、首次入口发布失败、
graph/编辑/归档及挂载 API 的重启只读查询。没有调用真实模型。
