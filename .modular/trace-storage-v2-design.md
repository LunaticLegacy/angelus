# Trace存储 schema v2设计稿

状态：**已实施（仅新库）；通过本地定向回归与基准，待用户验收与提交**。本稿在 Trace v1的真实会话测量基础上，重新设计请求引用与事件元数据落盘方式。配套 DDL：[trace-storage-v2-schema.sql](trace-storage-v2-schema.sql)。

## 1. 背景与目标

### 1.1  v1的真实测量

只读检查当前真实会话 `session_0b50fc76b5f4/trace.sqlite3`（约219.6 MiB；读取期间因本会话继续记录工具调用而略有增长）：

| 项目 | 规模 | 占用 |
|---|---:|---:|
| `content_blocks`（去重后的正文） |39,645块；raw91.1 MB → stored30.8 MB |表38.1 MiB +索引3.2 MiB |
| `request_items` |约50.3万行；仅引用7,074个不同内容块 |表63.2 MiB +主键索引29.3 MiB + `request_items_by_content`41.7 MiB = **134.2 MiB** |
| messages / tools引用 |379,702行 /7,022个不同内容；123,650行 / **52个**不同工具定义 |同上 |
| `events` |39,336行 |表16.0 MiB +索引约10.4 MiB |
| `event_contents` |48,638行 |表5.7 MiB +索引2.9 MiB |
| 小内容块 | ≤256 B的块26,649个，正文合计约2.2 MB | `content_blocks`行/页/索引开销很大 |

关键反例：

- 每个 attempt/section 平均85.6行，最长385行；`attempts × history`产生了二次增长的引用行。
- 123,650 行工具引用只对应 **52个** 不同工具定义。
- `event_contents`的48,638行中，绝大多数是 `call_id`（11,811）、`stream_call_id`（7,874）、`started_at`（3,937）、`backend`（2,993）、`temperature` / `max_tokens` / `thinking_mode` / `reasoning_effort`（各2,928）以及 checkpoint的 `run_graph` / `recovery` / `committed_at`（各2,924）。这些标量或短字段被拆成独立内容块和 `event_contents`行。
- `request_items_by_content`索引在现有查询中没有使用，却单独占41.7 MiB；`events_by_agent`索引也没有读取路径使用，占3.8 MiB。

结论：v1的**正文去重与压缩是有效的**，但引用结构和事件元数据规则导致了元数据主导的膨胀。完整请求历史仍必须可重建，不能简单删除。

### 1.2 目标

1.每个 dispatch attempt的 `messages` / `tools`仍可精确、有序重建，保留 `request_sha256`与完整性状态。
2.共享的请求前缀只存一次引用结构，避免 `attempts × history`的行数和索引膨胀；长会话、多 Agent、重试/fallback、压缩分叉都不丢失精确快照。
3.小标量事件字段进入有界 metadata，不再各自生成 content block与 `event_contents`行；只有真正的大正文/结构化 body才使用内容块引用。
4.删除无用列/索引，保持现有读取契约和前端 API形状不变。
5.数据模型自足，不依赖当前 context库；不改变 context、调度、停止和流语义。

### 1.3 非目标

- 不自动迁移、转换或清理 v1 trace；v2只用于全新数据库，旧 schema显式报不支持。
- 不改变实时 SSE、stream字节游标、工具执行语义或 provider-neutral请求契约。
- 不引入依赖 context私有表的请求重建。
- 不实现按 execution自动删除历史（后续清理工具需单独设计）。

## 2. 设计总览

v2仍为11张表，核心变化：

1. **请求序列**：`request_items`逐项行改为 `request_nodes`前缀共享链；`call_attempts`只保存每节 head与 count。
2. **事件元数据**：短标量直接进入 `metadata_json`；`event_contents`只承载事件 schema标记的 body。`events`增加32字节 `fingerprint`，不再把 `_fingerprint`塞进 metadata JSON。
3. **schema清理**：删除 `request_items_by_content`、`events_by_agent`（先确认无读取依赖）；删除从未填充的 `request_items.source_*`。
4.其余表与事务/流合同保持 v1：`content_blocks`、`executions`、`invocations`、`calls`、`tool_calls`、`streams`、`stream_chunks`、`event_contents`的结构语义不变。

## 3. 请求序列：前缀共享链

### 3.1 节点与 attempt字段

`request_nodes`：

- `node_id TEXT PRIMARY KEY`：64位十六进制摘要。
- `section`：`messages`或 `tools`。
- `parent_id`：指向前一个节点；序列首项为 NULL。
- `content_id`：该消息/工具定义的内容块。
- `depth`：从序列首项开始的1-based位置；根节点为1。

`call_attempts`增加：

- `messages_head_id`、`tools_head_id`：各自序列的尾节点（head）；空列表或没有快照时为 NULL。
- `messages_count`、`tools_count`：各自序列长度；与 head NULL一一对应。

节点身份：

```text
node_id = hex(sha256(
 b"angelus.trace.request-node.v1\0" +
 section.encode("ascii") + b"\0" +
 (parent_id or "").encode("ascii") + b"\0" +
 content_id.encode("ascii")
))
```

- 相同 section、相同 parent、相同 content的节点只有一个物理行；相同请求前缀跨 attempt、跨 invocation、跨 Agent自动共享。
- 写入时若 `node_id`已存在，必须校验 `(section, parent_id, content_id, depth)`完全一致；不一致视为哈希/完整性错误，不能覆盖。
- 链顺序为 root → ... → head；`depth`是节点在序列中的位置。读取时从 head沿 `parent_id`反向走到根，再按 `depth` ASC返回。
- 当前 v1中 `request_items.source_*`全部为 NULL（实测0个非空），因此删除这四列；若未来需要上下文溯源，应由 attempt/call级别的关系或独立表承载，而不是把 provenance复制到每个请求项。

### 3.2 写入

在同一个 `TraceStore`写事务里，对一个 `request_snapshot`的 `messages`和 `tools`分别执行：

1.逐项调用现有 `store.put(db, item)`得到 `content_id`。
2.按顺序计算 `node_id`；查询并校验已有节点，不存在则插入。
3.记录 head与 count，随后插入/更新 `call_attempts`。
4.现有 `request_sha256`仍对完整规范化快照计算；重建时继续校验，确保顺序和内容未被改变。

空列表产生 `head_id=NULL, count=0`；`request_completeness='unavailable'`时同样不产生节点。`partial`快照仍保存实际项（例如已把不可持久化图片替换为 unavailable占位），完整性由 `call_attempts.request_completeness`表示。

### 3.3 读取

`request(attempt_id)` / `_request`保持现有返回形状：

- 读取 `call_attempts`的 parameters、`messages_head_id`、`tools_head_id`、counts与 `request_sha256`。
- 对每个 section：若 head为 NULL且 count=0，返回 `[]`；否则用递归 CTE沿 `parent_id`取回节点，按 `depth` ASC读取 `content_id`，再逐个 `get`内容块。
- 校验 head的 depth == count、链长度 == count、节点 depth连续且 parent的 depth递减1、节点摘要可重算，最后校验 `request_sha256`。
- 任何 missing parent/content、摘要不一致、depth/count不一致或 request hash不一致都抛出显式 `ValueError`，不静默返回截断请求。
- `call_rows`的 counts改为直接读取 `messages_count` / `tools_count`，不再对 `request_items`做 `GROUP BY`。

### 3.4 复杂度与共享示例

- 对一个共享历史前缀的会话，N次 attempt引用同一 M条消息序列时，v2只增加约 O(M)个节点，后续 attempt只增加实际新增后缀节点；v1产生 O(N×M)行。
- 52个工具定义被2,927个 attempt引用时，相同工具列表复用同一 head，不再产生123,650行。
- 重试/fallback的同请求快照复用同一 head；压缩后历史替换会形成从某个前缀分叉的新链，旧请求仍指向旧 head，不丢失历史。
- 最坏情况（每次请求都是完全不同的历史）节点数等于真实不同前缀位置数，不会比旧引用模型更差；仍远小于重复行数。

### 3.5 不变量

1. `node_id`必须等于按上述公式重算的摘要。
2.节点的 `parent_id`必须属于同一 section，且 `parent.depth +1 == node.depth`；根节点 `parent_id IS NULL AND depth=1`。
3. `messages_head_id`指向 `section='messages'`的节点；`tools_head_id`指向 `section='tools'`的节点。
4. `messages_count >0`当且仅当 `messages_head_id IS NOT NULL`；tools同理；head.depth == count。
5.节点与内容块均不可变；删除清理只能针对不可达节点，且必须先确认共享引用，不自动运行。

## 4. 事件与元数据瘦身

### 4.1 新 metadata规则

v1只把 `SMALL`白名单内的标量放进 metadata，其他短字段全部生成 content block与 event_contents。v2改为两层规则：

1. **标量字段**：`None`、`bool`、有限 `int/float`、短字符串（canonical JSON编码 ≤256 bytes）可进入 `metadata_json`；超长字符串值走 body，不截断正文。
2. **结构化字段**：数组/对象默认走 body；只有事件类型 schema显式列出、且 canonical编码 ≤1024 bytes的小数组/小对象（如 `agent:remote_request`的 request摘要、`usage`摘要）才可进入 metadata。
3. **总上限**：`metadata_json`上限仍为8 KiB。若总大小超限，将整个 metadata放进单个 `_metadata`内容块并在 `metadata_json`留空对象，不拆成多个字段块。
4. **body字段**：长字符串、非白名单对象/数组、事件专用大字段进入 `event_contents`；`message >512 UTF-8 bytes`仍走 `_message` body，不写入 `events.message`。

这样 `call_id`、`stream_call_id`、`started_at`、`temperature`、`max_tokens`、`thinking_mode`、`reasoning_effort`、`committed_at`等短标量不再各生成一个 content block；`backend`等结构化对象仍按 body规则处理，若后续确认某个投影安全且有界再显式加入 schema白名单。Hydrate读出的 `data`键值与 v1保持一致。

### 4.2 事件 `fingerprint`与索引

- `events`增加 `fingerprint BLOB NOT NULL CHECK (length(fingerprint)=32)`，内容仍为现有事件幂等摘要；重试时直接比较列值，不再存 `metadata_json._fingerprint`。
- 删除 `events_by_agent`索引：当前 `TraceStore.events`读取契约没有 agent过滤参数，前端在客户端过滤；实施前用查询路径审计确认无使用。保留 `events_by_type`（类型分页）和 `event_id`唯一索引（幂等）。
- `event_contents` DDL不变，但行数应大幅下降；`content_blocks`的数量也随之下降，正文压缩策略不变。

## 5. v2 Schema摘要

完整 DDL见 [trace-storage-v2-schema.sql](trace-storage-v2-schema.sql)。要点：

```sql
CREATE TABLE request_nodes (
 node_id TEXT PRIMARY KEY NOT NULL,
 section TEXT NOT NULL CHECK (section IN ('messages','tools')),
 parent_id TEXT REFERENCES request_nodes(node_id),
 content_id TEXT NOT NULL REFERENCES content_blocks(content_id),
 depth INTEGER NOT NULL CHECK (depth >=1),
 CHECK (length(node_id) =64),
 CHECK ((parent_id IS NULL AND depth =1) OR (parent_id IS NOT NULL AND depth >1))
);
```

`call_attempts`增加 requests head/count四列及空值一致性 CHECK；`request_items`、`request_items_by_content`删除；`events`增加 `fingerprint BLOB`并删除 `events_by_agent`。其余 `content_blocks`、`executions`、`invocations`、`calls`、`tool_calls`、`event_contents`、`streams`、`stream_chunks`语义保持 v1。

`PRAGMA user_version`从1升到 **2**。入口 `trace.json`的定位格式字段不变；新代码只接受 `user_version=2`，对 v1数据库显式报不支持，不读取、不迁移、不写入、不自动转换。

## 6. 兼容性与可选的离线压缩

- v1数据库（包括当前约220 MiB的会话 trace）在 v2代码下视为不支持，保持原文件不动。
- 不自动迁移。保留旧 v1会话历史使用显式离线工具 `scripts/compact_trace_v1_to_v2.py`：只读 v1、在临时文件写入 v2（重建前缀链、迁移事件 fingerprint 并保留事件正文），校验全部内容与请求哈希后默认输出新文件，只有传入 `--in-place` 才原子替换；该工具不属于 v2运行时启动流程，不默认执行。
- `trace.json`的 `format_version`是否保持1由实施时统一决定；数据库 schema版本以 `PRAGMA user_version=2`为权威。

## 7. 空间与性能目标

以当前真实会话为基线（219.6 MiB）：

- `request_items`相关134.2 MiB预计降到约2–5 MiB（7千级节点 +少量 head/count列）。
- 小标量不再生成约3.8万条 `event_contents`引用及大量 ≤256 B内容块；按实测内容块开销估计可再减少约10–20 MiB量级。
- `events`的 fingerprint从 metadata移出、删除未使用索引可再减少数 MiB。
- 预计同类会话总占用降到约 **70–90 MiB**量级；最终数字以临时库基准和真实会话副本的只读测量为准，不把估算当承诺。

验收指标：

1. 50万级请求项引用产生 <1万级 `request_nodes`节点；引用结构不再随 `attempts ×历史长度`线性平方增长。
2. 相同请求快照的 `request()`输出逐字节等于 v1（含顺序、部分快照、空数组、重试/fallback、压缩分叉）。
3. 小标量事件不再产生 `event_contents` / content block；大正文仍按引用保存。
4. 现有 trace API形状、调用列表 counts、请求复制、流读取与 SSE行为不变。

## 8. 实施与验证记录

1. **schema与写入**：更新 `trace_schema.sql`、`trace_store.py`、`trace_ingest.py`；实现节点摘要函数、校验/插入、head/count写入与 metadata分类；`user_version=2`。
2. **读取**：实现 `request_nodes`递归读取与完整性校验；`call_rows` counts改列读取；保持 `events/call_detail/stream`返回形状。
3. **测试**：在临时目录覆盖 v1现有 trace测试并新增：
 - 请求链共享、跨邀请/重试/fallback/压缩分叉、空列表、unavailable/partial；
 - 篡改 node_id/parent/depth/count、缺失 content、request hash不一致；
 - 小标量 metadata回归、>8 KiB回退 `_metadata`、长 message body；
 - 并发 seq、幂等冲突、终态拒绝、事务回滚、流 CAS/恢复；
 - 长上下文基准（如200+轮共享前缀、多 Agent）断言节点数显著低于引用出现次数、数据库大小对比 v1。
4. **文档与 INDEX/TASK**：同步 `.modular`、各层 INDEX、TASK；不修改真实 `.angelus-state`，不调用收费 API，不自动迁移旧 trace。

## 9. 实施决策与结果

1. v2 对 v1 数据库**显式不支持**：`PRAGMA user_version != 2` 报错，不读取、不迁移、不回退、不自动转换；同时提供显式离线工具 `scripts/compact_trace_v1_to_v2.py`，用于经用户确认后转换旧 v1会话。
2. `events_by_agent` 已确认无读取依赖并删除；保留 `events_by_type` 与 `event_id` 唯一约束。
3. 小对象默认进入 body；仅保留 `agent:remote_request` 的 request 摘要与 `usage` 摘要白名单（canonical ≤1024 bytes），超限回退 body。
4. `trace.json` 的 `format_version` 保持 1；数据库 schema 版本以 `PRAGMA user_version=2` 为权威。
5. 实现已同步运行时副本 `angelus/modules/execution_module/trace_schema.sql`。定向回归 `tests/test_trace_store.py` 28 项通过；相关 trace/execution/session console 回归 100 passed、10 skipped。合成基准 80 轮共享历史输出 82 个 `request_nodes`、总文件 946,313 bytes（同步脚本估算 legacy envelopes 12,532,378 bytes，约减少 92.45%）；基准仅使用临时数据，真实会话未改动。

