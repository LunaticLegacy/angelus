# Trace 存储 schema v1（2026-12-17）

状态：Trace v1 已实施并完成本地回归，待用户验收。仅用于全新数据库；不读取、迁移、自动转换或回退到旧 trace schema。真实会话和备份保持原样。

配套：[DDL](trace-storage-schema.sql)、[待办](../TASK.md)。本文件是本专项的边界、契约、架构验证及实施计划，不替换其他专项设计。

## 1. 目标与现状

四个当前会话只读测量：events 187.04 MiB、stream 147.66 MiB。remote_request 149.27 MiB，stream_delta 147.66 MiB，tools_completed 15.72 MiB，llm_request 9.98 MiB。请求消息按完整序列化内容精确去重，147.13 MiB 可缩为 9.47 MiB（不含引用、索引及事务开销）；423,471 个流事件的实际 delta UTF-8 文本约 2.52 MiB。此结果是数据基线，不是新版空间承诺。

目标：保留执行事实、历史调用内容、顺序、工具结果、用量和部分流恢复；取消逐 delta 事件落盘和跨轮重复正文。实时推送继续存在。无需逐 token 时间回放，不保存凭据、认证头或端点机密。

## 2. 文件与所有权

```text
sessions/<session_id>/
  trace.json                 # 小型定位入口；非可变运行状态权威
  trace.sqlite3              # 会话内全部执行、内容块、流头与批次
  trace.sqlite3-wal / -shm    # SQLite 管理，不能单独当作备份或清理对象
  agents/<agent_id>/
    context.json
    context.json.sqlite3     # 现有上下文所有权不变
```

入口示例：

```json
{"format":"angelus.trace","format_version":1,"storage":"sqlite","database":"trace.sqlite3","session_id":"session_…"}
```

数据库 schema 版本由 `PRAGMA user_version=1` 标识，入口格式版本独立。数据库文件名限定同目录 basename；未知格式显式报不支持，不能伪装为空历史。数据库绑定一个 Session，不因用户重命名而改变；正常加载校验入口 session_id 与目录所属 Session 一致。

- execution_module 内的 TraceStore 拥有数据库、事件提交顺序、内容编码和流持久化。
- execution_service 绑定真实 execution/invocation/call/attempt/tool 身份；协调生命周期，不直接执行 SQL。
- llmfetcher 在真实调用边界产出结构化快照、调用 ID、片段及结果；不依赖 Angelus SQLite。
- projection_service 只读重建调用/trace/运行图；API 负责分页和校验；前端只消费 API。
- context handler 继续拥有上下文。trace 复用其“内容身份与顺序分开”的方式，不把 trace 历史所有权交给 context。

trace 内容块自足，不能只引用当前 context 表行：上下文可编辑/压缩/删除，且实际请求经过 Composer、工具放置和 provider-neutral 转换。来源 context_id/item_id/timeline/generation 仅用于溯源；已有正文仍进入 trace 的去重块，避免跨库悬空和跨库事务。跨执行同一 Session 可去重，跨 Session 不共享。

## 3. 表及身份语义（11 张表）

| 表 | 唯一职责 |
|---|---|
| content_blocks | 不可变内容块，正文/结构化消息/参数/工具定义/结果/用量/错误按哈希去重 |
| executions | 一次执行的状态、配置引用和最后提交的事件序号 |
| invocations | 每次实际 Agent.run；同一 Agent 同一次执行可多次调用，各有 invocation_id |
| calls | 一次逻辑主调用或内部调用，含 round/purpose/可选父调用 |
| call_attempts | 每次可观测 dispatch 的模型、请求参数、输出、用量、错误和状态 |
| request_items | 某次 dispatch 的消息及工具定义的有序不可变引用 |
| tool_calls | 该模型 attempt 产出的每个工具调用，参数/结果引用、执行状态和耗时 |
| events | 小型追加事实，execution 内单调 seq，关联调用等实体 |
| event_contents | 事件独有的大正文引用，例如任务报告、压缩摘要、结构化错误 |
| streams | 每条流的头，归属 attempt/channel/tool、状态、提交偏移、最终正文引用 |
| stream_chunks | open 流的临时合并批次，完成封存后删除，不逐 delta 存储 |

三个顺序不能混用：

1. `events(execution_id,seq)`：多 Agent 并发事实的持久化提交总序；timestamp 仅展示，不保证因果总序。
2. `request_items(attempt_id,section,ordinal)`：某次实际 dispatch 的 messages/tools 数组顺序。ordinal 从 0 连续，按 ordinal ASC 重建。
3. `stream_chunks(stream_id,byte_start)`：同一条流的 UTF-8 字节顺序，不代表上下文 timeline，也不代表事件 seq。

`invocations.ordinal` 是本次执行的运行实例登记序；`calls.ordinal` 是该 invocation 的调用登记序；`call_attempts.ordinal` 是该逻辑调用的初次/重试/fallback 序号。round 不能充当全局 ID；agent_id、provider_call_id、工具名也不能充当唯一调用 ID。

## 4. 内容编码及请求重建

- 文本：原样 UTF-8，不 trim、不换行归一化；媒体类型 text/plain;charset=utf-8。
- JSON：契约定义的规范 JSON（递归排序对象键，保留数组顺序，紧凑分隔，UTF-8，禁止 NaN/Infinity、重复键及不可序列化隐式 str 转换）；媒体类型 application/json。
- content_id = SHA256(`media_type UTF-8 + NUL + canonical uncompressed payload`)。编码器版本由 request_format/入口版本绑定，不静默改变规范化规则。
- payload 可 identity 或 zlib，哈希针对未压缩内容；仅在压缩实际更小时采用 zlib。读取校验长度/哈希和解压上限；冲突 INSERT 时必须比对类型、原长度及内容，不能默默覆盖。
- 空文本也是有效内容块。NULL 表示未捕获/未知，不等于空字符串或零用量。
- 内容块插入后不可修改。DDL 未用触发器实现不可变性；写端禁止 UPDATE，后续维护仅允许不可达块删除。

messages 每个元素保存实际发出快照的一整个结构化消息，保留 role、content parts、工具 call ID、图片等有序结构。tools 每个元素保存完整工具定义。参数块保存除 messages/tools 外的非机密请求字段及其 presence 语义。system prompt 如已进入 messages 不重复保存；若协议使用独立字段则保存在参数块中。

重建：读取 parameters_id，再按 section/ordinal 读取块，装回对应数组。request_sha256 对完整规范化请求快照计算；它不是 HTTP wire-body 哈希。本版承诺 provider-neutral dispatch 快照，不能标为原始 HTTP 字节记录。

request_completeness=complete 需全部请求项和参数齐全、无裁剪、引用附件可读取；partial 需标注具体缺失/截断，unavailable 表示没有快照。不可用项可用含原因/原长度的结构化占位块，不能冒充真实正文。图片只使用可持久访问的附件引用；有期签名 URL、内联 base64 和 API key 不得混入普通事件 metadata。脱敏或未持久保存附件时标 partial。

工具 args 解析后的规范 JSON 与流式工具参数原始文本不保证字节一致。共享块只在媒体类型和原始字节确实一致时成立；不能为省空间丢掉必要差异。正文/推理在同样字节与类型时直接共享 stream.body_id 和 attempt 输出引用。

现有 context 的 revision/generation 是提交标记，不是可按版本读回的完整历史快照；不能仅记录一个 generation 就假设历史请求可重建。

## 5. 事件瘦身与四大占用源的映射

| 原事件 | 新版权威内容 | events 中留下什么 |
|---|---|---|
| agent:llm_request | calls + 请求参数/消息/工具引用 | call_id、round、简短状态；不重复 prompt/tools/user text |
| agent:remote_request | call_attempts + request_items | attempt_id、简短 dispatch 事实；不内嵌 request_content |
| agent:stream_delta | streams + 合并 stream_chunks/body_id | 不写每个 delta 事件；开流/封存可各写一条事实 |
| agent:tools_completed | tool_calls + arguments_id/result_id | 结束事实和 tool_id；批次事件只留小型计数 |

agent:round 也引用已有 attempt 和工具，不再携带另一份助手正文/推理/参数。usage 的权威是 attempt.usage_id；批次、round、Agent 生命周期中的汇总只作为投影，不能重复计费。

内部调用需要明确 invocation/call/attempt 及 usage；目前只发 internal_usage 的路径必须补足调用边界，不能虚构完整请求。不可观测的 SDK 内部重试不凭空建立 attempt。

任务、计划、图身份、干预、checkpoint 和压缩事实继续支持；大正文通过 event_contents 引用，可与摘要/报告内容块共享。context 库仍是上下文恢复权威，trace 里的摘要是独立历史证据，不反向覆盖上下文。

events.message 最多 512 UTF-8 字节；metadata_json 最多 8 KiB，使用各事件类型白名单，只允许短标识、数字、布尔和有界小数组。超过上限提取为内容块引用或拒绝写入并显式报错，不静默截掉关键事实。禁止整个 event.data 原样写 metadata。

## 6. 流头、批次、封存与刷新

- stream_id 在第一片段前创建。正文/推理各一条流，每个工具各一条 tool_arguments 流；retry/fallback 是不同 attempt，绝不拼接。
- 工具参数尚未解析时先创建 tool_calls(state=generating)，用内部 tool_id 关联流；provider_call_id/tool_name 允许之后补全。
- 内存 delta 继续即时发布，附 stream_id 与 byte_start/byte_end。浏览器按范围去重；不能将“内存已展示”冒充“已落盘”。
- 缓冲默认候选：250ms 或 32KiB UTF-8 正文即刷盘，以先到者为准；实现需背压和缓冲上限。触发计时器不等于每次 fsync 的硬时延保证。
- 一个批次事务：验证流 open、expected revision 和 byte_start=committed_bytes，插入 UTF-8 完整字符边界的 chunk，更新 committed_bytes/revision 后 COMMIT。不存每个 delta 的消息描述/时间戳/usage 包装。
- 流查询返回头、durable committed_bytes、revision、正文和 next byte cursor。分页上限按字节约束并退到 UTF-8 边界。open 从 chunks 读；closed 从 body 块读，原字节偏移不改变。封存与读在一致事务快照中进行，避免“头已关闭但块未读到”的竞态。
- 完成时先 flush，合并 chunks，生成不可变块；事务内设置 body_id/state=completed/closed_at、绑定相同最终正文、删临时 chunks。提交前旧 chunks 仍可读，提交后只有 body。逐字流不生成自然语言摘要。
- 完成流不等于调用成功：若 provider 随后失败，attempt 仍失败；若已知缺失片段或缓冲落盘失败，不能标 complete。
- 强制停止/重启发现 open 流：只封存已提交连续前缀，state=interrupted，保留 committed_bytes，并把对应未终态 attempt/invocation 标 interrupted。未提交尾部不可恢复，不能补零、补完或伪造正常完成。
- 某通道没有生成内容时可不建流；空流被封存时引用空文本块。失败尾部不是可继续发给模型的合法 assistant/tool 消息，恢复执行仍依据 context 安全边界。
- 暂不承诺逐 token 到达时间回放；只保留批次提交时间和调用/工具耗时。

## 7. 事务与不变量

SQLite：WAL + foreign_keys=ON + synchronous=FULL；一个 Session 写端串行提交，繁忙超时有限且错误可见。读请求短事务，分页不长期持有快照。每个调用准备事务先写内容块/请求引用，再发布“已准备”；落盘失败不能继续宣称可恢复。

事件提交：一个事务内读取/递增 executions.last_event_seq，插入事件及全部引用；COMMIT 后才发布 durable seq/SSE。事件重试用 event_id 幂等：已有且内容完全相同则返回原 seq，不再递增；内容冲突报错。分配身份可先于实际调度，queued 与 started 区分。

attempt 完成事务同时写输出/usage/tool 引用与相应事实，避免用量事件已出现但结果缺失。工具状态与关联结果同事务提交。执行终态在 open 流都封存且未终态实体已结算后提交；保留已有安全停止与 deadline 中断的语义，不让迟到 worker 覆盖已终态执行。

DDL 可约束外键、字段状态、非负范围和局部唯一性；以下必须由存储事务/验证器保证，不能声称 SQL 已全部约束：

1. 同一事件的 invocation/call/attempt/tool 所属链一致；复合外键只保证属于同一 execution，仍需核对父子关系。
2. call.parent_call_id 无环，主调用 round 在一个 invocation 内唯一。
3. ordinal 无空洞；请求整体哈希与所有引用匹配；complete 不含 partial 项。
4. 内容不可变；状态转换单向、终态不可被迟到回调覆盖。
5. 流 chunk 区间无重叠/空洞、只向 open 流追加、expected revision CAS；closed 无 chunks，body 解压长度=committed_bytes。
6. 不是每条流都必须同时写出对应 assistant 完整结果；失败通道前缀仅作历史，不当作成功输出。
7. DB 错误显式暴露；不通过关闭 trace、忽略错误或写旧 NDJSON 来降级。新格式执行记录应明确可观测性失败。

跨库 context checkpoint 与 trace commit 无法原子提交。上下文恢复以 context 库为准，trace checkpoint 事件仅在 context commit 成功后写入；崩溃造成缺通知时显示缺失，不声称整个上下文提交已回滚。调和流程使用显式 generation/ID 验证，不凭时间戳猜测。

备份使用 SQLite backup API/一致快照，不只拷主库。第一版不自动淘汰历史或运行 VACUUM。后续按 execution 删除时，必须保护共享块、执行外父引用并显式授权；去重会降低新增量，不保证删除后主库文件立即变小。

## 8. 读取契约草案

以下是服务层语义，不在设计阶段承诺最终 HTTP 路由名称：

- events(execution_id, before_seq, limit, agent_id?, type?)：索引倒序分页；有 durable seq，可跟随增量。
- calls(execution_id, invocation_id?, agent_id?, before_cursor, limit)：返回轻列表，分页游标来自稳定登记顺序，不能用 round 跨 Agent 排序。
- call_detail(call_id)：attempt 列表及其状态、用量/输出引用；按需读取正文。
- request(attempt_id)：按序恢复请求，返回 format/completeness/缺失原因；完整请求可复制。
- tool_detail(tool_id)：参数、结果、计时及状态。
- stream(stream_id, after_byte, max_bytes)：头、正文范围、committed_bytes、revision、state；live transport 单独带内存进度。
- content(content_id, range?)：受 Session 授权/归属校验的有界解码读取，不能用哈希访问其他 Session。

刷新先读快照及其 durable cursor，再订阅增量；补发使用 stream 字节偏移、事件 seq 去重。调用列表、上下文预览、trace 与运行图共享事实 ID，不能各自保存完整正文副本。

## 9. 架构审查

Architecture: PASS（本专项边界、调用契约及实现依赖检查）。

依赖保持：frontend → API → application/projection → execution_module.TraceStore；execution_service → llmfetcher 事件边界；context handler → 自有 storage 不变。无 UI → SQLite、llmfetcher → Angelus 或 trace → context 私有 SQL 依赖。

反证检查：删掉投影不影响写入；替换 SQLite 只需保持 TraceStore 契约；删除或编辑当前 context 不破坏历史调用；并发 Agent 不复用 round 身份；流封存不改变 byte cursor；重试不覆盖旧 attempt；未知数据返回 unknown/unavailable；块去重不会把有序数组变集合。

剩余取舍：完整请求历史仍会随新增真实内容增长；SQLite 单写端需用基准验证；规范化字节和 provider-neutral 契约必须锁定；实时推送仍有不可持久的最后缓冲窗口；不承诺网络原始字节或 token 时序回放。

## 10. 实施阶段（本轮已接入）

| 阶段 | 文件范围与输出 | 依赖 / 验收 |
|---|---|---|
| TR-01 契约 | llmfetcher 调用/事件类型及 Agent、压缩调用边界；新增稳定 invocation/call/attempt/tool/stream 身份 | 先核对真实路径；同 Agent 重复派发、retry/fallback、内部调用不冲突 |
| TR-02 存储 | angelus/modules/execution_module 内独立 TraceStore、内容规范化/压缩、schema、入口与事务 | TR-01；空库、FK、去重、哈希、并发序号、失败注入、终态幂等 |
| TR-03 写端 | execution_service/execution_attempt 接入事实与批次流；移除新路径 NDJSON 写入 | TR-02；四大正文不重复、工具生成/执行分离、跨库提交中断可解释 |
| TR-04 读端 | projection_service 与 API 按稳定 ID 分页、调用详情、历史请求和 stream 范围恢复 | TR-03；列表轻量、正文按需、重启一致、旧格式显式不支持 |
| TR-05 前端 | trace、调用、实时 transcript 使用 seq/byte cursor，刷新恢复与复制请求 | TR-04；多 Agent/重试/工具参数并行、封存竞态、断线重连浏览器验收 |
| TR-06 验证文档 | 临时数据及假模型回归，更新各层 INDEX/TASK；记录空间与性能基准 | 全部；故障矩阵通过，用户验收后才确认完成 |

保护范围：不改真实 .angelus-state、不读写密钥、不调用收费 API、不自动转换旧 trace、不顺带更改 context schema/Agent 调度/停止语义。未来实施需针对真实模块路径细化文件清单与测试，不凭本 DDL 自动宣称完整上线。

设计验证：配套 DDL 可在全新 SQLite 执行，11 表创建及外键完整性检查通过；只在临时/内存库验证。运行时使用 execution_module/trace_schema.sql；以下验证数据全部位于临时目录。

## 实施契约锁定（2026-12-17）

本轮实施 TR-01—06。`TraceStore(root, session_id, create=False)` 为 Session 存储入口；只读实例不创建文件，旧 NDJSON 显式不支持。`ExecutionJournal` 保留 append/events 领域接口，底层只写 TraceStore；offset 改为 durable seq。`events(after, before, limit, hydrate)`、`request(attempt_id)`、`call_detail(call_id)`、`stream(stream_id, after_byte, max_bytes)` 是存储公开读取契约。前端不接触 SQL。

写端：Agent 发出 invocation_id、trace_call_id、trace_attempt_id；每次 remote dispatch 分配新 attempt；model_response 在工具执行前结算模型。compaction observer 发出同样的内部调用边界。无请求观测的自定义 handler 标 unavailable。失败存储必须使执行失败，不能被普通 observer 隔离吞掉。

文件范围：llmfetcher/events.py、agent/core.py、llm_fetcher.py、context_handlers/compaction_history.py 和 linear/handler.py；Angelus execution_module、application_module/execution_service.py、console_module/projection_service、run_graph_module/projection.py、api/session_console.py；frontend trace/calls/live 流消费；对应 tests/scripts/INDEX/TASK。禁止修改真实 .angelus-state、context schema、调度关系、停止策略。依赖与所有权未变。Architecture: PASS。


## 11. 实施验证与已知边界

- TR-01—05 已接入：Agent invocation/逻辑 call/dispatch attempt/tool 身份；压缩观察器的内部调用边界；Session TraceStore；SQL 事件序号、请求有序引用、内容去重及流字节游标；调用列表轻量读取、选中后加载正文、完整请求复制。
- TraceBuffer 默认 250ms / 32KiB 总缓冲阈值，单个片段上限 1MiB，超限明确失败。TraceStore.open_stream 提供开流契约，缓冲器不直接执行 SQL。TraceWriter Protocol 限定 ingest 对存储的调用面，避免导入环；trace_codec 锁定哈希媒体类型与规范 JSON。
- trace_buffer.py / trace_ingest.py 的全部函数均有参数/返回值类型注解与 docstring；AST 检查及 basedpyright 两文件及 TraceStore 检查为 0 errors / 0 warnings。说明涵盖状态所有权、事务、字节/版本、失败保留、调用身份和封存验证。
- 后端 402 项测试 / 153 项子测试、llmfetcher 120 项测试 / 8 项子测试通过（另 10 项原有测试跳过）；浏览器检查覆盖工作台原功能、调用正文按需加载、完整请求精确复制、刷新与搜索；Node 检查覆盖 UTF-8 字节去重、缺失前缀恢复和过期会话响应。
- 新增故障回归：并发事件 seq、幂等冲突、跨 Agent 身份误绑定、FK、内容哈希/压缩、未知版本/所有者、事务回滚、重试流隔离、半开流重启、后台写失败、终态提交失败、成功正文与流不一致，以及图片 wire 内容省略。
- 只读 SQLite 连接可能建立/修改 WAL/SHM 协作文件；主库事实不因读取而改变。这些辅助文件不算业务写入，也不能单独复制作为备份。
- 合成基准：80 轮增长上下文、8,000 个流片段及工具结果。旧式 JSON 包装 12,532,378 bytes，新格式全部文件 1,659,017 bytes，减少约 86.76%；325 个内容块、402 个事件，封存后 0 个临时 chunk。使用 scripts/benchmark_trace_store.py 可复现；数字随 SQLite 页分配有小幅波动，不代表真实会话保证。
- 没有自动迁移、清理或转换真实历史。旧 NDJSON 格式显式不支持；本轮没有修改真实 .angelus-state 或调用模型 API。新格式需要重启后端后用于后续执行。
- 不承诺 SDK 内部不可观测的重试。自定义后端若未提供请求观测，快照标 unavailable；图片 inline/signed wire URL 不持久化，相关请求标 partial，禁止作为“完整请求”复制。实时末尾仍可能有一个未提交缓冲窗口。
- 用户实时验收仍待完成，特别是长运行、多 Agent、重试/停止、刷新和窄屏布局。
