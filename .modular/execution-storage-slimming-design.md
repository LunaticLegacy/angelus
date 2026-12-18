# Angelus Execution 存储瘦身方案

状态：**P1–P3 已实施并通过临时数据回归；真实 Session 未自动迁移，清理需用户显式运行工具**。
本方案只缩小 `executions/<execution_id>/` 下的持久化文件；`trace.sqlite3`、Agent context
数据库和 Session 其它目录不在本轮改造范围内。

## 1. 现状与依据

### 1.1 实测占用

只读检查当前 worktree 的 `session_0b50fc76b5f4` 状态目录（95 个 execution）：

| 目录/文件 | 规模 | 说明 |
|---|---:|---|
| `executions/*/run-graph/*.json` | 3,648 个文件，约 188 MB | 主要增长源，单个 execution 最多 75 MB |
| `executions/*/tool-results/*.txt` | 59 个文件，26,769,210 字节（25.5 MiB） | 最大单文件 23,140,795 字节 |
| `executions/*/execution-manifest.json` | 95 个文件 | 很小，只指向最新 checkpoint |

Trace 历史已经迁到会话级 `trace.sqlite3`（Trace v2），event 正文去重并使用 zlib；
`run-graph` 快照仍是未压缩、带缩进的完整 JSON，并且每轮都生成一个新世代。

### 1.2 根因

1. `ExecutionService._journal_hook` 在每次 `agent:context_checkpoint` 事件后提交一份完整
   `RunGraph` 快照，而 context checkpoint 每个 Agent 每轮都会产生。
   - `1d62a14152bd49f8bf56152ee50d6821`：11,755 个 event，936 个 `checkpoint_committed`，
     仅 43 个结构性/生命周期事件；run-graph 71.85 MB。
   - `4e2c5a0143ea4621b54a5a19a4d05cd8`：2,005 个 event，150 个 checkpoint，8 个结构性事件。
   - `d9b51658d0a34349ba945bcebf97ff2c`：1,062 个 event，87 个 checkpoint，8 个结构性事件。
2. 每份快照都重复完整的 `tasks`（含任务报告）。以 `1d62` 最新快照为例：总计 87,158 字节，
   其中 `tasks` 58,687 字节（约 67%），`nodes` 4,740 字节，`edges` 1,438 字节。去掉 tasks
   后，拓扑部分约 6–7 KB。
3. 快照内嵌上一世代 checkpoint 引用，形成文件哈希链；清理旧世代时必须连带改写引用和哈希。
   运行时投影只使用 manifest 指向的最新快照，链信息只被归档导入的 ID 重写逻辑使用。
4. `tool-results/*.txt` 为完整原始输出，受 artifact `read/search/info` 语义保护，目前不压缩。
   最大 grep 输出 23.1 MB，gzip 后 6.4 MB（约 27.8%）；全部 59 个文件 gzip 后约 7.3 MB
   （约 27.1%，仅用于估算）。

### 1.3 运行时的真实依赖

- `RunGraphProjector.project()`：读取 manifest 最新 `run_graph` 快照（校验 SHA-256），用快照
  初始化图，然后只重放 `event_cursor` 之后的 Trace event。
- `RunGraphProjector.events()`：cursor 早于 checkpoint 时从第一个 event 完整重放；否则从
  快照恢复后重放尾段。
- `RunGraphProjector.recovery_checkpoint()`：只校验 manifest 最新快照、`recovery` 描述符和
  journal 中首个 `execution_started` 的初始消息/图片。
- `TaskHistoryService.task_records()`：历史任务通过 `swarm_graph.snapshot(...).tasks` 读取。
- `SessionArchiveService._rewrite_run_graphs()`：导入冲突时改写所有 run-graph 文件的
  `session_id`/artifact 引用，并递归修复旧格式内嵌 checkpoint 链和 manifest 哈希。

## 2. 目标、非目标与不变量

### 2.1 目标

1. `run-graph` 文件数量和体积由**结构性边界**而不是 Agent 轮数决定。
2. 快照不再每轮复制完整 `tasks/report`；任务事实从 Trace v2 事件重建，保持历史任务 API。
3. 提供显式、离线、可预览的清理工具，压缩已有 execution 的旧世代和重复数据。
4. 大 tool result 在不截断内容、不改变 artifact URI 语义的前提下透明压缩。
5. 保持现有 HTTP API、RunGraph 投影语义、恢复流程和 Session Archive 契约。

### 2.2 非目标

- 不自动删除 execution 或 Session 历史；清理必须由用户显式运行工具并对目标授权。
- 不自动迁移真实 Session；旧档案保持可读，清理工具只在临时副本或用户确认的目标上执行。
- 不修改 `trace.sqlite3` 的 event 历史、Trace v2 schema、context checkpoint 频率或调度语义。
- 不截断工具输出，不改变 `artifact://angelus/v1/...` URI 格式和原始字节的 SHA-256 身份。
- 不新增数据库；仍然以 manifest + run-graph + Trace v2 为持久层。

### 2.3 不变量

1. `manifest.checkpoint.run_graph` 是最新快照的唯一权威指针；文件字节必须匹配其 SHA-256。
2. 任意时刻：`最新快照 + event_cursor 之后的 Trace 事件` 的投影结果，必须与从事件零开始
   完整重放的结果一致（nodes、edges、state、tasks、removed_nodes、event_cursor）。
3. 首次 Agent context 安全保存后才产生可恢复 checkpoint；`recovery` 描述符及其
   `agent_context_checkpoint` 边界含义不变。
4. 清理或压缩只能作用于未被 manifest 引用的旧文件，或通过网络原子替换生成新文件后更新
   manifest；旧文件必须在新 manifest 落盘并校验通过后才删除。
5. 任何删减 `tasks` 的快照必须能从 Trace v2 完整重建任务；不能重建时保留原 `tasks`。

## 3. 方案设计

### 3.1 收敛 checkpoint 触发时机

把“每轮都写 run-graph 快照”改成“有意义的状态变化立即写，长静默期设上限兜底”：

| 类别 | 事件 | 行为 |
|---|---|---|
| 初始安全点 | 本 attempt 首个 `agent:context_checkpoint` | 立即提交首份快照并携带现有 `recovery` 描述符；保持首次可恢复时机不变 |
| 拓扑/身份 | `graph:identities`、`dynamic:add_agent`、`dynamic:remove_agent`、`dynamic:connect`、`dynamic:disconnect`、`dynamic:set_mapper`、`dynamic:set_router` | 立即提交 |
| 任务生命周期 | `task:dispatched`、`task:redispatched`、`task:reported`、`task:finalized`、`task:report_missing` | 立即提交 |
| Agent 生命周期 | `agent:submitted`、`agent:start`、`agent:complete`、`agent:completed`、`agent:failed`、`agent:error`、`agent:stopped`、`agent:termination`、`agent:completion_requested` | 立即提交 |
| 活动事件 | `agent:round`、`agent:llm_request`、`agent:remote_request`、`agent:model_response`、`agent:usage`、`agent:internal_*`、`agent:tools_requested`、`agent:tools_completed`、`agent:tool_started`、`agent:tool_call_*`、后续 `agent:context_checkpoint`、`plan:status`、compaction 事件 | 只追加 Trace 事件，不单独提交快照 |
| 兜底 | 距上次提交累计 200 个事件，或超过 60 秒（可配置常量） | 提交快照并重置计数/时间；覆盖长时间单 Agent 循环和大量活动事件 |

补充规则：

- 首次 `agent:context_checkpoint` 之前的选中事件不写可恢复 checkpoint；首个 context 安全点
  到达后再启用上述触发逻辑，避免提前暴露不完整的恢复边界。
- `stop_requested` 和终态事件由 `ExecutionAttempt` 直接写 journal；它们继续由快照 + 尾事件
  投影得到，不新增终态提交路径。若后续需要终态快照，可独立评估。
- 达到触发条件的投影与提交必须串行化（使用 attempt 级锁），防止多个 Agent 并发事件同时
  触发造成 cursor 倒退或重复提交。
- 快照数上界约为“有意义事件数 + 总事件数 / 200（或时长 / 60s）”。以 `1d62` 估算：约
  43 个有意义事件 + 约 58 次事件兜底 = 约 100 份快照，相比 936 份减少约 90%；若按 60 秒
  兜底，长执行通常更少。

### 3.2 减小单份快照体积

1. **持久化快照去掉 `tasks`，从 Trace v2 重建。**
   - 新增显式标记，例如快照保留 `tasks: []` 并写 `"tasks_omitted": true`，避免改变旧读取器
     对字段存在性的预期。
   - `RunGraphProjector` 读取带该标记的快照时，先从 Trace v2 查询任务事件（按 `seq <=
     event_cursor` 分页）还原任务表，再重放尾事件；任务更新逻辑抽成共享 reducer helper，
     与 `apply_journal_event` 复用同一套语义：
     - `task:dispatched` / `task:redispatched`：写入完整 task 记录；
     - `task:reported`：更新 `state` 与 `report`；
     - `task:finalized` / `task:report_missing`：更新 `state`。
   - 旧快照没有该标记时继续使用内嵌 `tasks`；带标记但 Trace 不可用/事件缺失时显式报错，
     不静默返回空任务。
   - 公开的 `RunGraph.to_json()` 返回值仍包含完整 `tasks`，HTTP API 形状不变。
   - 任务事件数量远少于总事件（样本约 3–14 个），使用 `events_by_type` 索引按类型读取即可；
     每页 1,000 条，必要时继续分页。
2. **自包含快照，移除内嵌上一世代 checkpoint 链。**
   - 新写入的快照不再写入 `checkpoint` 字段（置为 `null` 或省略）；manifest 是唯一指针。
   - 归档导入继续兼容旧快照的递归链改写，但新快照只需改写 `session_id`/artifact 引用和
     manifest 中的 SHA-256。
   - 该变化也简化清理工具：删除旧世代不需要递归修补链条。
3. **checkpoint 使用紧凑 JSON。**
   - 只对 run-graph 快照使用 `separators=(",", ":"), sort_keys=True`（不改变 manifest 和
     其它人类可读 JSON 的缩进格式）。
   - 拓扑快照预计从约 87 KB 降到约 6–7 KB（去 tasks + 紧凑编码）。

### 3.3 运行时保留策略

- 成功提交新快照并原子更新 manifest 后，保留**当前 + 上一代**两个 `run-graph` 文件，删除更早
  的、未被 manifest 引用的世代。保留上一代用于覆盖读者已读取旧 manifest、尚未打开旧文件的
  并发窗口。
- 只删除 `run-graph/` 下匹配生成规则的普通文件；跳过符号链接、目录和 manifest 当前引用。
- 若删除前进程崩溃，遗留孤儿文件由下一次提交或显式清理工具回收；manifest 仍指向有效快照。
- 旧的 `checkpoint_committed` 历史事件继续保留其原始路径文本，作为当时事实记录；恢复只读
  manifest 最新指针，不依赖旧事件引用的文件存在。

### 3.4 已有 Session 的离线压缩工具

新增 `scripts/compact_execution_storage.py`（默认 dry-run，加 `--apply` 才写入）：

- 输入：状态目录或单个 Session 路径（可选 `--session-id`、`--keep N`、`--no-strip-tasks`）。
- 安全条件：
  - 拒绝运行中/排队中/删除中的 Session 和状态 active 的 execution；拒绝符号链接、损坏
    manifest、SHA 不匹配或缺少 Trace v2 的 Session。
  - 只读打开 Trace；不修改 `trace.sqlite3`、context DB 或 workspace。
  - 当前目录或文件校验失败时整体跳过并报告，不留下半写入状态。
- 每个 execution 的处理流程：
  1. 校验 manifest 指向的最新快照 SHA-256，并记录基线：`project()` 的完整输出、
     `recovery_checkpoint()` 结果、任务列表与 cursor。
  2. 生成一份新的紧凑自包含快照：能够从 Trace v2 验证任务重建一致时去掉 `tasks` 并标记
     `tasks_omitted`；否则保留 `tasks`。写入新的临时/世代文件。
  3. 原子更新 manifest 指向新文件并写入新 SHA-256；随后重新执行 `project()`、
     `recovery_checkpoint()` 和任务列表比较，必须与基线一致。
  4. 校验通过后删除旧世代（保留 `--keep` 指定的最新数量，默认 1；运行中保留策略仍为 2）。
  5. 输出每个 execution 的文件数、字节数变化和跳过原因；重复运行幂等。
- 预期效果（当前样本，不含 `trace.sqlite3`）：
  - `run-graph` 188 MB / 3,648 个文件 → 约 95 个文件 / 约 0.6 MB（去 tasks + 只保留最新）；
    保守做法（保留最新快照中的 tasks）约 8 MB。
  - `1d62` 单 execution：71.85 MB / 936 个文件 → 约 10–100 个文件 / 约 0.06–0.7 MB（取决于
    兜底阈值和最终保留策略）。
  - `d9b516`：7.5 MB / 87 个文件 → 约 0.08–0.13 MB。
- 工具不自动运行，不在启动/关闭时触发；真实 Session 上的 `--apply` 须经用户明确授权。

### 3.5 大 tool result 的透明压缩（独立阶段）

- `SessionArtifactStore` 对超过阈值（建议 64 KB）的新 artifact 写入 gzip 压缩文件，路径使用
  `<digest>.txt.gz`；URI 仍是 `artifact://angelus/v1/<session>/<execution>/tool-result/<digest>`，
  `<digest>` 仍是**原始字节**的 SHA-256。
- `_resolve` 同时兼容旧 `<digest>.txt` 和新 `<digest>.txt.gz`；`info/read/search` 透明读取
  解压后的文本，保持现有行范围、字节上限、错误语义和 `sha256` 字段含义。
- `SessionMemoryStore._artifacts` 对压缩 artifact 解压后计算 SHA-256、字节数与相对路径元数据。
- 清理工具增加 `--compress-tool-results` 模式：原子写入 `.txt.gz`，校验解压后摘要与文件名
  摘要一致，再删除 `.txt`；中断时允许两个文件并存，读取端回退旧文件。
- 归档服务需要允许并正确打包/导入 `.txt.gz`，导入 ID 冲突仍只改写 SQL/JSON 中的 URI 前缀。
- 样本最大文件 23.1 MB → 6.4 MB，全部 59 个文件 26.8 MB → 约 7.3 MB；内容不截断。
- 兼容性提示：旧版代码只识别 `.txt`，因此必须先发布读取端支持再迁移现有文件；若需回滚，
  保留的 `.txt` 旧文件可继续读取。

## 4. 分阶段实施顺序

1. **P1：停止增长（低风险）**
   - 实现 3.1 的触发规则、首次 context 安全点、200 event / 60s 兜底和并发串行化。
   - 实现 3.2 的紧凑 JSON、自包含快照；运行时保留当前 + 上一代。
   - 保持 `tasks` 内嵌，暂不改变投影任务来源。
   - 预期 `1d62` 从 936 个文件降到约 100 个、71.85 MB 降到约 8 MB；先验证语义和性能。
2. **P2：任务去重与已有数据压缩**
   - 实现 Trace v2 任务重建、`tasks_omitted` 标记、共享任务 reducer 与兼容回退。
   - 新增 `compact_execution_storage.py` 的 dry-run、原子切换、验证、旧世代清理。
   - 新快照约 6–7 KB；清理后样本 `run-graph` 可降到约 0.6 MB。
3. **P3：tool-results 压缩**
   - 修改 artifact 读写、Session memory 元数据、归档打包和清理工具迁移模式。
   - 在临时副本上验证后，再决定是否对真实 Session 执行 `--apply`。

P1 可独立合入和验收；P2 依赖 P1 的快照格式；P3 与 P1/P2 无代码依赖，可并行设计但合并前
需单独验证 artifact 与归档回归。

## 5. 涉及文件与测试

### 5.1 预计改动文件

- `angelus/modules/application_module/execution_service.py`：触发时机、兜底计数、串行化、
  首份快照与恢复描述符、提交前剥离 tasks/内嵌链。
- `angelus/modules/execution_module/checkpoint_store.py`：run-graph 紧凑序列化选项、保留策略。
- `angelus/modules/run_graph_module/{models,reducer,projection}.py`：任务重建、共享任务 reducer、
  `tasks_omitted` 读取、轻量事件查询/选择性 hydration。
- `angelus/modules/execution_module/{trace_store,journal}.py`：按类型分页读取任务事件，或图投影
  专用的轻量事件读取接口（若需要）。
- `angelus/modules/application_module/session_archive_service.py`：自包含快照、`tool-results` 压缩
  文件兼容（P3）。
- `angelus/modules/session_module/artifact_store.py`、`angelus/modules/session_memory_module/store.py`：
  压缩 artifact 的透明读写与元数据（P3）。
- `scripts/compact_execution_storage.py`（新增）、可能的基准脚本。
- 测试：`tests/test_run_graph_projection.py`、`test_execution_service.py`、
  `test_execution_attempt.py`、`test_session_archive.py`，新增
  `tests/test_execution_storage_compaction.py` 和 artifact 测试。

### 5.2 验收与基准

- **触发规则单元测试**：纯活动事件不新增快照；structure/task/agent 生命周期立即新增；200
  事件或 60 秒兜底；多 Agent 并发不会重复或倒退 cursor；首个 context checkpoint 前无可恢复
  快照，之后行为符合契约。
- **投影等价性测试**：随机/合成的多 Agent、任务派发/报告/失败事件序列，分别从「旧完整快照」
  和「新紧凑快照 + Trace 尾段」投影，断言 `nodes/edges/tasks/state/event_cursor` 完全一致；
  覆盖 cursor 早于/等于/晚于 checkpoint 的 `events()`。
- **归档回归**：旧链式快照仍通过 ID 冲突重写测试；新紧凑快照经过导出/导入/冲突重命名后
  `project()`、任务 API、recovery 和 manifest SHA 校验一致。
- **清理工具测试**：dry-run 不写入；active Session 拒绝；损坏/缺 Trace 拒绝；清理前后
  `project()`/任务列表一致；重复执行幂等；中断留下孤儿但不破坏 manifest。
- **性能/空间基准**：临时目录构造 200–1,000 轮、含工具调用和多 Agent 任务的执行，记录
  snapshot 数量、单快照字节数、`project()` 延迟和总目录体积；对真实 Session 副本测量
  before/after，不修改原始 Session。
- **现有回归**：运行 RunGraph、execution、trace、agent semantics、session archive 和前端
  相关测试，确保 API 输出与历史任务面板不退化。

## 6. 风险与待确认项

| 事项 | 风险与处理 |
|---|---|
| 任务重建完整性 | 当前样本中任务事实可由 `task:*` 事件还原；清理工具执行前对每个 execution 做前后投影比较，失败则保留内嵌 `tasks` 并跳过该 execution。 |
| 回放尾部变长 | 用 200 event / 60s 兜底限制尾段，并让图投影只 hydration 所需事件；基准覆盖长执行。 |
| 恢复语义 | 首份可恢复快照仍由首次 `agent:context_checkpoint` 产生，`recovery` 字段不变；context 每轮持久化不变。 |
| 并发清理 | 运行时只在新 manifest 提交后删除上一代之外的文件；清理工具只处理已停止 Session，保留最新文件。 |
| 旧代码回滚 | 旧代码读取新快照仍能得到节点/状态，但看不到被省略的 tasks；如果需要回滚到旧代码并保留历史任务详情，清理工具可保留 tasks 到最新快照。 |
| 归档兼容 | 旧链式快照代码路径保留；新快照自包含。P3 的 `.txt.gz` 必须先更新读取端再迁移文件。 |

待用户确认：

1. 是否接受运行时只保留最新 2 个 run-graph 世代、离线工具默认只保留最新 1 个？
2. 是否接受新快照不再内嵌 `tasks`，历史任务从 Trace v2 重建（旧快照仍回退内嵌数据）？
3. P3 的 tool-results 透明 gzip 是纳入本轮，还是先完成 P1/P2 后单独实施？


## 7. 实施与验证记录

- P1：`execution_service.py` 将 checkpoint 触发收敛为首次 `agent:context_checkpoint`、图/任务/
  Agent 生命周期事件及 200 event / 60s 兜底，并用 attempt 级锁串行化提交；`checkpoint_store.py`
  以紧凑 JSON 写自包含快照，提交 manifest 后保留当前与上一代，回收其余 `run-graph/*.json`。
- P2：`compact_checkpoint_snapshot()` 省略 tasks 并写 `tasks_omitted: true`；`reducer.py` 抽出共享
  `apply_task_event()`；`projection.py` 按 `event_cursor` 从 Trace v2 任务事件分页重建 tasks，
  Trace 不可用或游标证据不足时显式报错，恢复检查点也物化完整 tasks。
- P3：`SessionArtifactStore` 对 ≥64 KiB 结果写 `<digest>.txt.gz`（`mtime=0`），读取端兼容
  `.txt.gz` 与旧 `.txt` 并回退损坏压缩副本到旧文件；`SessionMemoryStore` 解压后计算原始
  SHA-256/字节数，复制时写回原始字节。归档打包已按通用文件遍历支持 `.txt.gz`。
- 离线工具：`scripts/compact_execution_storage.py` 默认 dry-run，支持 Session 或状态目录、
  `--session-id`、`--apply`、`--keep`、`--no-strip-tasks`、`--compress-tool-results`；拒绝 active/
  损坏/缺 Trace v2 的 Session，校验 SHA 与投影/恢复等价，失败恢复原 manifest，重复执行幂等。
- 验证：`tests/test_execution_storage_compaction.py`、`tests/test_run_graph_projection.py`、
  `tests/test_session_artifacts.py`、`tests/test_execution_attempt.py`、
  `tests/test_execution_service.py`、`tests/test_session_archive.py` 等定向回归通过。真实 Session
  数据未修改。
