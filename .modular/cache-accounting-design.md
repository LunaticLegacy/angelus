# 缓存用量统计改动设计

日期：2026-12-16
状态：保留为参考，暂缓实施。用户最新决定采用 Anthropic handler 定向覆盖，保留现有 TokenUsage。

当前实现：AnthropicHandler.normalize_usage 将缓存读写计入完整输入，Cached仅计读取，Total重算输入+输出。下文是之前的扩展设计，不代表当前实施计划。

## 目标与范围

统一厂商缓存统计的语义，以 LLMFetcher 的用量 IR 作为唯一事实来源。修正
Anthropic/DeepSeek Messages 输入漏计、缓存写入误作命中、命中率封顶、未知值
变零和前后端统计范围不一致。覆盖流式、非流式、主调用、内部调用、持久化和展示。

不做旧会话迁移，不修改或删除已有数据，不估算费用，不调整模型缓存策略或缓存请求参数。
这是计量层变更，不能因 usage 异常丢掉已经生成的模型回复。

## 模块边界

| 所有者 | 职责 | 禁止事项 |
|---|---|---|
| LLMFetcher TokenUsage / accounting | 统一 IR、字段约束、合并、序列化、比率与覆盖率 | 不认识 Angelus、DOM、厂商端点 |
| 各 handler | 依据实际响应协议提取字段并归一化 | 不维护会话累计，不假定所有兼容端点语义一致 |
| StreamUsageCapture | 保留单次调用的原始分段统计 | 不累计重复快照，不跨请求共享状态 |
| Agent / context / swarm ledger | 记录调用事实，使用统一累加器 | 不再次转换厂商字段、不手写零值替代未知 |
| Angelus projection | 按会话、执行、Agent、调用种类选择事实并汇总 | 不猜厂商语义、不从旧 cached 推导读写 |
| 前端及随仓插件 | 展示明确范围内的统计和未知/不完整状态 | 不计算另一套命中率、不把 null 转为零 |

依赖沿用：handler -> usage IR；Agent -> accounting；Angelus -> LLMFetcher；frontend -> Angelus API。
删除某个 handler 只影响该协议转换；替换聚合实现不改变消费契约。没有反向依赖或新循环。

## 统一的单次调用 IR

```python
@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    reasoning_tokens: int | None = None
    # 固定元数据：accounting_version = 2
    # issues: tuple[str, ...]，仅安全的错误代码，不含请求或密钥
```

- Input 是完整输入，包含缓存读取和写入。二者是 Input 的子集，不额外加到 Total。
- Output 是完整输出，包含该协议明确已计入的 reasoning，不再加一次。
- Total 在完整输入、输出均已知时等于 Input + Output。
- Cache read 是读取缓存的输入；Cache write 是写入缓存的输入，不能算命中。
- 移除含义不明确的 `cached_tokens`/`cached`；所有当前生产者和消费者同次升级。
- None 表示未提供/未知；0 表示厂商明确报告为零，或协议明确保证不存在这一项。
- 默认空 IR 是“未获得统计”，不是“这次调用消耗为零”。没有调用的聚合结果另行定义为零。
- 缓存写入的 TTL、价格、服务端工具费用不属于本轮 IR。

### 校验和异常处理

仅接受非负整数，拒绝 bool、负数、非整数、NaN 等。字段无效时记为 None，附 issue，
不截断、不补零。已知数据应满足 `read <= input`、`write <= input`、
`read + write <= input`；违反时保留可用于诊断的计数并标记异常，命中率不可用。

厂商原始 Total 与归一后的 Input + Output 不一致时，IR Total 采用可验证的完整输入输出之和，
记录 `provider_total_mismatch`。原始 total 可作为安全诊断字段记录，不成为第二套累计数。
若完整输入或输出缺失，不能把厂商只给出的 total 拆成输入输出；total 可保留原始已知值，
并标记分项不完整。

命中率只有在输入、缓存读取均已知、输入 > 0 且约束有效时计算：
`cache_read_tokens / input_tokens * 100`。不使用 `max(1,input)`，不封顶，不逐调用取平均。
缓存写入未知不阻止已确认口径的 input/read 比率；但已知写入与输入冲突会使该比率无效。
输入为 0 时显示“—”；缓存读取为明确的 0 且输入 > 0 时显示 0%。

## 各协议的转换规则

| 响应协议 | 完整 Input | Cache read | Cache write |
|---|---|---|---|
| OpenAI Chat Completions | prompt_tokens，不再添加缓存项 | prompt_tokens_details.cached_tokens | 已明确提供的 prompt_tokens_details.cache_write_tokens，否则未知 |
| OpenAI Responses / Codex | input_tokens | input_tokens_details.cached_tokens | 已明确提供的 input_tokens_details.cache_write_tokens，否则未知 |
| Anthropic Messages | input_tokens + cache_read_input_tokens + cache_creation_input_tokens | cache_read_input_tokens | cache_creation_input_tokens |
| DeepSeek Chat Completions | prompt_tokens（已含命中与未命中） | prompt_cache_hit_tokens | 未报告则未知，不由 miss 推导 |
| DeepSeek Messages | input_tokens + cache_read_input_tokens + cache_creation_input_tokens | cache_read_input_tokens | 官方规定为 0 |
| LiteLLM / Kimi / Codex App Server / 本地引擎 | 按实际适配器响应契约明确映射 | 无可靠字段时未知 | 无可靠字段时未知 |

Anthropic 缓存创建分 TTL 明细若同时存在，外层 cache_creation_input_tokens 是总项，
不能与内部明细重复相加。字段缺省只有在具体协议明确规定缺省即零时才能补零。
不能用任意嵌套 dict 扁平化来决定字段含义；每种协议明确列出所读取的字段路径。

DeepSeek Messages 额外的 output_tokens_details.thinking_tokens 已包含在 output_tokens 中；
映射为 reasoning_tokens，不再加到 Total。未提供 reasoning 分项时显示未知。
未知兼容代理必须使用显式兼容适配器/配置，不能仅凭模型名称推测包含关系。

## 流式与调用事实

- 在请求内合并统计后归一化一次，形成一次调用的事实。
- Anthropic/DeepSeek Messages 的 message_start 输入和 message_delta 输出合并；
  累计 output_tokens 更新为最后的已报告值，不累加多个 message_delta 的累计值。
- OpenAI 最后 usage 帧和非流式响应归一结果相同；保留嵌套 detail 字段和明确的零。
- 新快照中缺失的字段不清空此前已报告的字段；同字段按协议规定的快照或 delta 规则处理，
  不由通用工具猜测。中断时未报告的统计保持未知，不根据生成文本估算 token。
- 每次实际供应商请求使用 call_id / attempt_id 标识。累计快照、agent:round 和
  agent:usage 不能各记一次。usage 事实是唯一记账来源；round 是展示事件。
- 失败/重试请求若供应商没有上报 usage，统计覆盖标记不完整，不能承诺等同供应商账单。
  本轮不推算未知的失败请求费用，也不扩大到计费系统建设。
- 压缩、检索等内部模型调用走同一 IR 和记账链路。

## 聚合契约和未知值

累加器与单次调用 IR 分开。每个维度维护：

```text
known_sum: int
reported_calls: int
eligible_calls: int
```

eligible_calls 是所选范围内应计量的实际模型调用数；明确的不适用字段按适配器保证计为零。
若任一调用该维度未知，则该维度的完整 `value = null`；仍提供 known_sum 与覆盖数供解释，
不能把 known_sum 标成全部用量。无调用时 value/known_sum=0，覆盖数=0，命中率=null。

例如两次调用，Input 都为 100，缓存读取分别为 80 和未知：
完整 Input=200；Cache read=null；已知读取=80；覆盖 1/2；命中率=null。
不能显示 40%，也不能只拿已知调用显示 80% 并称它为总体命中率。

命中率采用同一范围中完整输入和完整读取的加权比值。
“所有调用 / 主模型调用”是显式范围选择；默认所有调用，不暗中用 primary 的缓存数
除以 all 的输入数，也不为得到更高命中率排除内部调用。

最新执行按 execution 的明确标识与启动信息选择，不按日志文件 mtime 推断。
会话、当前执行、各 Agent 使用同一批调用事实；原始已知分项之和及覆盖数应一致。

## 持久化和 API

一个序列化入口统一处理 IR；上下文 codec、Agent 事件、swarm、版本视图、消息投影
都必须通过它，避免各处手写五字段字典漏掉新字段或丢失 null。

单次快照与 usage 事件标记 `accounting_version: 2`。IR 使用完整 `_tokens` 字段名；
Angelus HTTP 的展示 DTO 延续 input/output/total/reasoning，并将 cached 替换为
cache_read/cache_write。这是一次明确的接口更新，随仓插件与前端同步更新。

每个聚合维度输出 `{value, known_sum, reported_calls, eligible_calls}`，
缓存命中率由统一 accounting helper 计算，API 提供 `cache_hit_rate` 和状态。
比例范围是 0..100 百分数，只有展示时四舍五入到一位小数。

示例（具体传输结构在实现时作为 schema 固化，不再更改语义）：

```json
{
  "accounting_version": 2,
  "scope": {"period":"execution", "kind":"all", "execution_id":"execution-id"},
  "metrics": {
    "input": {"value":1200,"known_sum":1200,"reported_calls":1,"eligible_calls":1},
    "cache_read": {"value":900,"known_sum":900,"reported_calls":1,"eligible_calls":1},
    "cache_write": {"value":200,"known_sum":200,"reported_calls":1,"eligible_calls":1}
  },
  "cache_hit_rate":75.0,
  "cache_hit_rate_status":"complete"
}
```

不读取旧 cached 并伪造新读写数。旧统计缺版本或语义不匹配时明确显示“不支持的旧统计格式”，
不混入新版累计，不自动转换或删除旧数据。新执行不会因旧统计文件存在而无法运行。

## UI/UX

- 用“输入 / 输出 / 总量 / 缓存读取 / 缓存写入 / 缓存命中率”明确命名。
- Reasoning 是 Output 的细分；详情可继续展示，但不把它额外加到总量。
- 明确标注“会话累计”和“本次执行”。原绿色 + 数字改为带标签的本次执行统计，
  不称其为最新一轮增量，未知时显示“—”。
- 未提供显示“未提供”或“—”；只有部分已知时显示“统计不完整”，详情显示覆盖数与已知值。
- 单条消息、用量面板、请求详情和 Token Burner 插件使用同一语义。禁止 `Number(null)||0`。
- 后端给出比率；前端不再自行计算/封顶。遇到异常显示“统计异常”，不把超限数显示成100%。
- 主调用/内部调用的选择同时影响分子、分母及所有计数。
- agent:usage、agent:internal_usage、执行结束都会触发去抖刷新；切换会话丢弃过期响应。

## 实施顺序与文件范围

1. IR 和 accounting：llmfetcher/llm_types/messages.py、usage_ledger.py，必要时独立
   usage_accounting.py 叶模块；统一验证、合并与 codec。先确定 contract fixtures。
2. 各 handler 及流式：fetcher_handlers/base.py、openai.py、anthropic.py、deepseek.py、
   codex.py、codex_app_server.py、litellm.py、本地 handler 和 llm_fetcher.py。
3. LLMFetcher 消费方：agent/core.py、context_handlers/base.py、linear/codec.py、
   graph_memory 的 builder/handler/retriever、swarm_module/swarm.py。全量清点手写累加器。
4. Angelus：projection_service/types.py、service.py、执行 journal、context_version/messages.py、
   相关用量 HTTP 路由和消息投影。只使用 v2 事实；覆盖持久化 round trip。
5. 前端：app.js、components/chat-view.js，必要时独立 usage-view.js；locale、模板、样式；
   plugins/token-burner/plugin.js 等随仓统计消费者同步升级。
6. 定向测试、真实浏览器模拟验收、更新索引、依赖/发行说明和 TASK.md。

不修改连接器 UI 业务、会话兼容逻辑或模型请求缓存策略。新增模块/接口若超出上述边界，
必须先更新设计和依赖验证。TokenUsage 为显式破坏性契约变更，两个仓库必须一起交付；
发布前同步 LLMFetcher 版本与 Angelus 依赖约束，不能仅更新父仓库代码而遗漏子模块提交。

## 必须通过的验收

- Anthropic：普通100 + 读取900 + 写入200 + 输出20 => Input1200、Total1220、命中率75%。
- OpenAI：Input1000、读取800、Output100 => Total1100、命中率80%，Input不能变1800。
- DeepSeek Chat：prompt1000、hit900、miss100 => Input1000、read900；写入未提供则未知。
- DeepSeek Messages：input100、read900、write0、output20 => Input1000、Total1020、命中率90%。
- Anthropic 分 TTL 写入与外层写入总项不能重复相加。
- explicit 0、missing、null、负数、bool、非整数、无 usage、超出输入、total冲突分别验证。
- 流式/非流式等价；多个累计输出帧不重复累计；dict/SDK model_dump/属性对象字段均不漏失。
- 混合厂商/未知字段聚合、加权比率、全零/无调用、所有调用/主调用范围一致。
- 主调用+内部调用各记一次；按会话/执行/Agent汇总一致，重启后值和覆盖信息不变。
- JSON round trip 保留 null、新字段、版本与 issues；旧格式明确不支持，不触发数据迁移。
- 前端面板/消息/插件不重复加缓存或推理；未知不显示0%，异常不显示100%。
- 模拟累计快照、重复展示事件、失败/重试未知 usage；不声称覆盖厂商未上报的费用。
- 原截图数值仅作错误现象，不能拿已被压缩的旧 cached 还原真实读写。

## 设计验证

PASS：IR 是唯一语义来源，handler 拥有厂商差异，累加器保留缺失信息，前端只展示；
范围、原始字段路径、异常、流式合并、重启与破坏性接口更新都有明确约束。
本阶段没有执行实现测试；这里列的是后续验收标准，不是测试通过声明。

## 官方依据

- Anthropic：https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- OpenAI：https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- DeepSeek Chat：https://api-docs.deepseek.com/api/create-chat-completion/
- DeepSeek Messages：https://api-docs.deepseek.com/api/create-message/
