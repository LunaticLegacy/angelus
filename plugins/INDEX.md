# plugins/ — Plugin Examples INDEX

开发期插件示例。Angelus 在启动时将本目录作为本地开发发现源，并同时扫描持久化的 `.angelus-state/plugins/packages/`。发现只读取 `manifest.json`；插件不会被复制、导入或执行，直到用户在设置页明确“加入工作台”并启用。具体格式见 [`../docs/plugin-guide.md`](../docs/plugin-guide.md)。

| Entry | Type | Purpose |
|---|---|---|
| `demo-hello/` | Tool + UI example | 演示受控、命名空间化工具和可选 CSS 前端资产。 |
| `example-tool/` | Tool example | 演示离线文档搜索 Tool provider。 |
| [`async-task/`](async-task/README.md) | Async executor | 后台执行本地 shell 命令；Agent 工具和用户面板均可提交任务、按 ID 查询状态与 stdout/stderr、向 pipe/PTY 任务写入输入并中断，支持列表和取消。 |
| `pofp-ctf/` | Tool example | 迁移后的 POFP CTF Markdown 知识库搜索与文档读取 Tool provider，带可持久化知识库目录设置。 |
| [`gzctf/`](gzctf/INDEX.md) | Tool example | 迁移后的 GZCTF v1 Provider：11 个命名空间 Agent 工具、插件私有 Cookie/下载/批量状态，以及宿主渲染的一次性密码登录面板。 |
| `angelus/` | UI skin example | 演示工作台皮肤插件的清单与前端样式/脚本。 |
| `angelus-control-plane-ui/` | Control-plane UI example | 演示更完整的控制平面 UI 插件，并附设计、变更和使用文档。 |
| `token-burner/` | Visual example | 把 token 消耗速率可视化为火焰的独立浮动窗口插件（纯前端，读 /api/sessions/{id}/usage）。 |
| [`deepseek-balance/`](deepseek-balance/INDEX.md) | Balance monitor | DeepSeek 官方余额浮窗；敏感面板配置密钥，后端查询余额，支持短期缓存和低余额提示。 |
| `*.zip` | Distribution snapshots | 插件示例的手工分发快照；可编辑权威内容仍是同名目录。 |

每个示例目录的 `manifest.json` 是声明式入口；仅 `kind: "tool"` 插件可以有 Python `main.py`。`plugin.js` / `plugin.css`（如存在）必须被清单白名单允许的前端资源。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [angelus-control-plane-ui-v0.2.2/main.py](angelus-control-plane-ui-v0.2.2/main.py#L17) | `ControlPlaneUIPlugin.setup` | `runtime: PluginRuntime` | `None` | Implement `ControlPlaneUIPlugin.setup`. |
| [angelus-control-plane-ui-v0.2.2/main.py](angelus-control-plane-ui-v0.2.2/main.py#L21) | `ControlPlaneUIPlugin.teardown` | `None` | `None` | Implement `ControlPlaneUIPlugin.teardown`. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L15) | `$` | `selector: unknown, root: unknown` | `unknown` | Perform the browser runtime operation: $. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L16) | `$$` | `selector: unknown, root: unknown` | `unknown` | Perform the browser runtime operation: $$. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L57) | `currentSessionId` | `None` | `unknown` | Perform the browser runtime operation: current session id. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L61) | `esc` | `value: unknown` | `unknown` | Perform the browser runtime operation: esc. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L70) | `pluginElement` | `tag: unknown, className: unknown` | `unknown` | Perform the browser runtime operation: plugin element. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L77) | `clamp` | `value: unknown, min: unknown, max: unknown` | `unknown` | Perform the browser runtime operation: clamp. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L81) | `finite` | `value: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: finite. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L86) | `formatDuration` | `ms: unknown` | `unknown` | Perform the browser runtime operation: format duration. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L96) | `formatClock` | `epochSeconds: unknown, withDate: unknown` | `unknown` | Perform the browser runtime operation: format clock. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L106) | `formatNumber` | `value: unknown, digits: unknown` | `unknown` | Perform the browser runtime operation: format number. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L111) | `eventKey` | `event: unknown, index: unknown` | `unknown` | Perform the browser runtime operation: event key. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L125) | `apiJson` | `path: unknown` | `Promise<unknown>` | Perform the browser runtime operation: api json. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L138) | `loadEventsSince` | `sessionId: unknown, cutoffSeconds: unknown, maxPages: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load events since. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L174) | `loadLatestRunEvents` | `sessionId: unknown, maxPages: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load latest run events. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L202) | `lastRunWindow` | `events: unknown` | `unknown` | Perform the browser runtime operation: last run window. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L273) | `setView` | `view: unknown` | `unknown` | Perform the browser runtime operation: set view. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L300) | `timelineSpans` | `events: unknown` | `unknown` | Perform the browser runtime operation: timeline spans. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L383) | `timelineBounds` | `spans: unknown, inputs: unknown` | `unknown` | Perform the browser runtime operation: timeline bounds. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L396) | `spanCard` | `span: unknown, bounds: unknown, pxPerSecond: unknown` | `unknown` | Perform the browser runtime operation: span card. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L410) | `timeTicks` | `bounds: unknown, pxPerSecond: unknown` | `unknown` | Perform the browser runtime operation: time ticks. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L425) | `renderTimeline` | `None` | `unknown` | Perform the browser runtime operation: render timeline. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L446) | `column` | `lane: unknown, spans: unknown` | `unknown` | Perform the browser runtime operation: column. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L473) | `detailRows` | `detail: unknown` | `unknown` | Perform the browser runtime operation: detail rows. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L481) | `jsonBlock` | `title: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: json block. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L489) | `overlayContent` | `span: unknown` | `unknown` | Perform the browser runtime operation: overlay content. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L504) | `chooseOverlayRect` | `sourceRect: unknown` | `unknown` | Perform the browser runtime operation: choose overlay rect. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L516) | `closeTimelineOverlay` | `animated: unknown` | `unknown` | Perform the browser runtime operation: close timeline overlay. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L537) | `openTimelineOverlay` | `source: unknown, span: unknown` | `unknown` | Perform the browser runtime operation: open timeline overlay. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L557) | `refreshTimeline` | `force: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh timeline. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L588) | `rangeCutoff` | `key: unknown` | `unknown` | Perform the browser runtime operation: range cutoff. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L598) | `quantile` | `values: unknown, p: unknown` | `unknown` | Perform the browser runtime operation: quantile. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L608) | `average` | `values: unknown` | `unknown` | Perform the browser runtime operation: average. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L612) | `stddev` | `values: unknown` | `unknown` | Perform the browser runtime operation: stddev. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L618) | `eventAgent` | `event: unknown` | `unknown` | Perform the browser runtime operation: event agent. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L623) | `telemetry` | `events: unknown` | `unknown` | Perform the browser runtime operation: telemetry. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L681) | `bucketSeries` | `items: unknown, start: unknown, end: unknown, bucketSeconds: unknown, valueFn: unknown, reducer: unknown` | `unknown` | Perform the browser runtime operation: bucket series. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L698) | `chartSvg` | `series: unknown, options: unknown` | `unknown` | Perform the browser runtime operation: chart svg. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L708) | `x` | `index: unknown` | `unknown` | Perform the browser runtime operation: x. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L709) | `y` | `value: unknown` | `unknown` | Perform the browser runtime operation: y. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L732) | `tokenTotals` | `modelCalls: unknown, internal: unknown` | `unknown` | Perform the browser runtime operation: token totals. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L740) | `activitySeries` | `modelCalls: unknown, tools: unknown, start: unknown, end: unknown, bucket: unknown` | `unknown` | Perform the browser runtime operation: activity series. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L748) | `internalBreakdown` | `records: unknown` | `unknown` | Perform the browser runtime operation: internal breakdown. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L758) | `renderStatistics` | `None` | `unknown` | Perform the browser runtime operation: render statistics. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L851) | `refreshStatistics` | `force: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh statistics. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L898) | `agentSuggestions` | `prefix: unknown` | `Promise<unknown>` | Perform the browser runtime operation: agent suggestions. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L907) | `sessionSuggestions` | `prefix: unknown` | `unknown` | Perform the browser runtime operation: session suggestions. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L914) | `commandCatalog` | `None` | `unknown` | Perform the browser runtime operation: command catalog. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L922) | `slashItems` | `value: unknown` | `Promise<unknown>` | Perform the browser runtime operation: slash items. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L951) | `renderSlashConsole` | `None` | `unknown` | Perform the browser runtime operation: render slash console. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L982) | `updateSlashConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: update slash console. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L994) | `closeSlashConsole` | `None` | `unknown` | Perform the browser runtime operation: close slash console. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L1001) | `replaceInput` | `value: unknown` | `unknown` | Perform the browser runtime operation: replace input. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L1008) | `clearAndResizeInput` | `None` | `unknown` | Perform the browser runtime operation: clear and resize input. |
| [angelus-control-plane-ui-v0.2.2/plugin.js](angelus-control-plane-ui-v0.2.2/plugin.js#L1013) | `acceptSlashSelection` | `execute: unknown` | `unknown` | Perform the browser runtime operation: accept slash selection. |
| [angelus/main.py](angelus/main.py#L14) | `AngelusSkinPlugin.setup` | `runtime: Any` | `Any` | Implement `AngelusSkinPlugin.setup`. |
| [angelus/main.py](angelus/main.py#L17) | `AngelusSkinPlugin.teardown` | `None` | `Any` | Implement `AngelusSkinPlugin.teardown`. |
| [angelus/plugin.js](angelus/plugin.js#L9) | `node` | `className: unknown, parent: unknown` | `unknown` | Perform the browser runtime operation: node. |
| [angelus/plugin.js](angelus/plugin.js#L18) | `mountOrnaments` | `None` | `unknown` | Perform the browser runtime operation: mount ornaments. |
| [async-task/main.py](async-task/main.py#L80) | `_utc_iso` | `value: float \| None` | `str \| None` | Convert one epoch timestamp to an ISO-8601 UTC string. |
| [async-task/main.py](async-task/main.py#L98) | `_json` | `payload: object` | `str` | Serialize a tool result as compact UTF-8 JSON text. |
| [async-task/main.py](async-task/main.py#L110) | `_pretty_json` | `payload: object` | `str` | Format a panel result for the host's plain-text result viewer. |
| [async-task/main.py](async-task/main.py#L122) | `_int_setting` | `runtime: PluginRuntime, key: str, default: int, minimum: int, maximum: int` | `int` | Read one integer plugin setting with defensive bounds. |
| [async-task/main.py](async-task/main.py#L147) | `_clamp_output_chars` | `value: object` | `int` | Clamp a requested output view length to a safe range. |
| [async-task/main.py](async-task/main.py#L161) | `_read_tail` | `path: Path, max_chars: int` | `tuple[str, int, bool]` | Read the tail of one captured output file without loading it all. |
| [async-task/main.py](async-task/main.py#L201) | `_clean_terminal_text` | `text: str` | `str` | Strip ANSI escapes and carriage returns from PTY output for display. |
| [async-task/main.py](async-task/main.py#L214) | `_normalize_input_mode` | `value: object` | `str` | Validate one requested stdin interaction mode. |
| [async-task/main.py](async-task/main.py#L238) | `_normalize_task_id` | `value: object` | `str` | Normalize a caller-supplied task identifier. |
| [async-task/main.py](async-task/main.py#L283) | `_DescriptorLease.fd` | `None` | `int` | Descriptor to pass to ``select`` and ``os.write``. |
| [async-task/main.py](async-task/main.py#L288) | `_DescriptorLease.source_fd` | `None` | `int` | Registered descriptor number this lease was taken from. |
| [async-task/main.py](async-task/main.py#L293) | `_DescriptorLease.owned` | `None` | `bool` | Whether the lease owns a private duplicate. |
| [async-task/main.py](async-task/main.py#L297) | `_DescriptorLease.verify` | `None` | `bool` | Report whether the leased descriptor still opens the same object. |
| [async-task/main.py](async-task/main.py#L312) | `_DescriptorLease.close` | `None` | `None` | Release an owned duplicate; borrowed descriptors stay untouched. |
| [async-task/main.py](async-task/main.py#L323) | `_lease_descriptor` | `fd: int` | `_DescriptorLease \| None` | Take a lease on a descriptor that another thread may close meanwhile. |
| [async-task/main.py](async-task/main.py#L376) | `_TaskStore._connect` | `None` | `sqlite3.Connection` | Open one short-lived SQLite connection. |
| [async-task/main.py](async-task/main.py#L387) | `_TaskStore._ensure_schema` | `None` | `None` | Create the task table and enable WAL journaling. |
| [async-task/main.py](async-task/main.py#L426) | `_TaskStore.output_paths` | `task_id: str` | `tuple[Path, Path]` | Return the stdout and stderr files for one trusted task ID. |
| [async-task/main.py](async-task/main.py#L440) | `_TaskStore.recover_interrupted` | `None` | `None` | Mark tasks left unfinished by a previous host process as interrupted. |
| [async-task/main.py](async-task/main.py#L458) | `_TaskStore.create` | `command: str, cwd: str, origin: str, timeout_seconds: int, input_mode: str` | `dict[str, Any] \| None` | Create one queued task and its empty output files. |
| [async-task/main.py](async-task/main.py#L516) | `_TaskStore.get` | `task_id: str` | `dict[str, Any] \| None` | Fetch one task by stable ID. |
| [async-task/main.py](async-task/main.py#L533) | `_TaskStore.list` | `limit: int` | `list[dict[str, Any]]` | Return newest tasks first. |
| [async-task/main.py](async-task/main.py#L550) | `_TaskStore.mark_running` | `task_id: str` | `bool` | Atomically transition a queued, non-cancelled task to running. |
| [async-task/main.py](async-task/main.py#L576) | `_TaskStore.set_pid` | `task_id: str, pid: int` | `None` | Record the OS process ID for a running task. |
| [async-task/main.py](async-task/main.py#L591) | `_TaskStore.cancel_if_queued` | `task_id: str, message: str` | `bool` | Cancel a task that has not started yet. |
| [async-task/main.py](async-task/main.py#L618) | `_TaskStore.request_cancel` | `task_id: str` | `None` | Persist a cancellation request for one running task. |
| [async-task/main.py](async-task/main.py#L637) | `_TaskStore.finish` | `task_id: str, status: str, exit_code: int \| None, error: str, stdout_bytes: int, stderr_bytes: int, stdout_truncated: bool, stderr_truncated: bool` | `None` | Store a task's terminal state and capture metadata. |
| [async-task/main.py](async-task/main.py#L691) | `_TaskStore.cancel_unfinished` | `message: str` | `None` | Cancel all queued or running tasks during plugin shutdown. |
| [async-task/main.py](async-task/main.py#L746) | `TaskService.start` | `None` | `None` | Recover stale tasks and start the daemon worker pool. |
| [async-task/main.py](async-task/main.py#L761) | `TaskService.submit` | `command: object, cwd: object, timeout_seconds: object, origin: str, input_mode: object` | `dict[str, Any]` | Validate and enqueue one command task. |
| [async-task/main.py](async-task/main.py#L837) | `TaskService.status` | `task_id: object, max_output_chars: object` | `dict[str, Any]` | Read one task and its captured stdout/stderr tail. |
| [async-task/main.py](async-task/main.py#L879) | `TaskService.list_tasks` | `limit: object` | `dict[str, Any]` | List recent tasks without their output contents. |
| [async-task/main.py](async-task/main.py#L895) | `TaskService.cancel` | `task_id: object` | `dict[str, Any]` | Cancel a queued task or request termination of a running task. |
| [async-task/main.py](async-task/main.py#L958) | `TaskService.write_input` | `task_id: object, text: object, newline: bool` | `dict[str, Any]` | Send interactive input to a running pipe or PTY task. |
| [async-task/main.py](async-task/main.py#L1038) | `TaskService.interrupt` | `task_id: object` | `dict[str, Any]` | Send an interrupt to a running interactive task. |
| [async-task/main.py](async-task/main.py#L1142) | `TaskService._current_input_fd` | `task_id: str, mode: str` | `int \| None` | Return the registered stdin-side descriptor of one task. |
| [async-task/main.py](async-task/main.py#L1165) | `TaskService._lease_input_descriptor` | `task_id: str, mode: str` | `_DescriptorLease \| None` | Lease the stdin-side descriptor of one task while holding the lock. |
| [async-task/main.py](async-task/main.py#L1186) | `TaskService._write_leased` | `task_id: str, mode: str, lease: _DescriptorLease, data: bytes` | `int \| None` | Write to a leased descriptor outside the lock, then release it. |
| [async-task/main.py](async-task/main.py#L1218) | `TaskService._write_fd` | `fd: int, data: bytes` | `int \| None` | Write bytes to a non-blocking descriptor, waiting for writability. |
| [async-task/main.py](async-task/main.py#L1265) | `TaskService.shutdown` | `None` | `None` | Stop workers and terminate all tasks owned by this plugin instance. |
| [async-task/main.py](async-task/main.py#L1291) | `TaskService._normalize_timeout` | `value: object` | `int` | Validate one optional task timeout. |
| [async-task/main.py](async-task/main.py#L1314) | `TaskService._worker_loop` | `None` | `None` | Consume queued task IDs until the plugin shuts down. |
| [async-task/main.py](async-task/main.py#L1327) | `TaskService._run` | `task_id: str` | `None` | Execute one queued task while streaming its captured output. |
| [async-task/main.py](async-task/main.py#L1502) | `TaskService._spawn` | `command: str, cwd: str, interactive: bool` | `subprocess.Popen[bytes]` | Start one shell subprocess in its own process group. |
| [async-task/main.py](async-task/main.py#L1534) | `TaskService._spawn_pty` | `command: str, cwd: str` | `tuple[subprocess.Popen[bytes], int]` | Start one shell command attached to a POSIX pseudo terminal. |
| [async-task/main.py](async-task/main.py#L1588) | `TaskService._persist_chunk` | `handle: Any, chunk: bytes, written: int, limit: int` | `tuple[int, bool]` | Persist one captured chunk and report whether it exceeded the cap. |
| [async-task/main.py](async-task/main.py#L1620) | `TaskService._drain_stream` | `stream: Any, handle: Any, limit: int, results: list[tuple[int, bool]], index: int` | `None` | Drain one process pipe into a file up to a capture limit. |
| [async-task/main.py](async-task/main.py#L1664) | `TaskService._drain_pty` | `fd: int, handle: Any, limit: int, results: list[tuple[int, bool]], index: int` | `None` | Drain one PTY master descriptor into a file up to a capture limit. |
| [async-task/main.py](async-task/main.py#L1713) | `TaskService._signal_terminate` | `process: subprocess.Popen[bytes]` | `None` | Ask one process group to stop. |
| [async-task/main.py](async-task/main.py#L1750) | `TaskService._signal_kill` | `process: subprocess.Popen[bytes]` | `None` | Force one process group to stop. |
| [async-task/main.py](async-task/main.py#L1782) | `TaskService._terminate_and_wait` | `process: subprocess.Popen[bytes], grace: float` | `None` | Terminate a process group, escalating to kill after a grace period. |
| [async-task/main.py](async-task/main.py#L1807) | `TaskService._summary` | `row: dict[str, Any]` | `dict[str, Any]` | Project one task row into a stable JSON summary. |
| [async-task/main.py](async-task/main.py#L1852) | `AsyncTaskProvider.materialize` | `session_id: str, policy: object, role: str` | `list[Tool]` | Create the async task tools for coordinator and worker roles. |
| [async-task/main.py](async-task/main.py#L1991) | `AsyncTaskProvider._submit_task` | `command: str, cwd: str, timeout_seconds: int, input_mode: str` | `str` | Enqueue one Agent-submitted task and return JSON text. |
| [async-task/main.py](async-task/main.py#L2021) | `AsyncTaskProvider._write_input` | `task_id: str, text: str, newline: bool` | `str` | Send input to a running interactive task and return JSON text. |
| [async-task/main.py](async-task/main.py#L2041) | `AsyncTaskProvider._task_status` | `task_id: str, max_output_chars: int` | `str` | Return one task status and output as JSON text. |
| [async-task/main.py](async-task/main.py#L2057) | `AsyncTaskProvider._list_tasks` | `limit: int` | `str` | Return recent task summaries as JSON text. |
| [async-task/main.py](async-task/main.py#L2068) | `AsyncTaskProvider._cancel_task` | `task_id: str` | `str` | Cancel or terminate one task and return JSON text. |
| [async-task/main.py](async-task/main.py#L2089) | `AsyncTaskPlugin.service` | `None` | `TaskService` | Return the active task service. |
| [async-task/main.py](async-task/main.py#L2102) | `AsyncTaskPlugin.setup` | `runtime: PluginRuntime` | `None` | Create the task service and publish tools and user panels. |
| [async-task/main.py](async-task/main.py#L2185) | `AsyncTaskPlugin.teardown` | `None` | `None` | Terminate plugin-owned tasks and release the runtime reference. |
| [async-task/main.py](async-task/main.py#L2193) | `AsyncTaskPlugin._ui_console` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Dispatch one operation from the combined user panel. |
| [async-task/main.py](async-task/main.py#L2222) | `AsyncTaskPlugin._ui_submit` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Handle one user-submitted task from the declarative panel. |
| [async-task/main.py](async-task/main.py#L2251) | `AsyncTaskPlugin._ui_status` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Handle one user status query from the declarative panel. |
| [async-task/main.py](async-task/main.py#L2282) | `AsyncTaskPlugin._ui_list` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Handle one user task-list query from the declarative panel. |
| [async-task/main.py](async-task/main.py#L2295) | `AsyncTaskPlugin._ui_cancel` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Handle one user cancellation request from the declarative panel. |
| [async-task/main.py](async-task/main.py#L2316) | `AsyncTaskPlugin._ui_input` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Send one line of interactive input to a running task. |
| [async-task/main.py](async-task/main.py#L2332) | `AsyncTaskPlugin._ui_interrupt` | `request: PluginUiActionRequest` | `PluginUiActionResult` | Send an interrupt to a running interactive task. |
| [async-task/plugin.js](async-task/plugin.js#L26) | `el` | `tag: unknown, className: unknown, content: unknown` | `unknown` | Perform the browser runtime operation: el. |
| [async-task/plugin.js](async-task/plugin.js#L33) | `icon` | `name: unknown` | `unknown` | Perform the browser runtime operation: icon. |
| [async-task/plugin.js](async-task/plugin.js#L52) | `actionButton` | `label: unknown, action: unknown, glyph: unknown` | `unknown` | Perform the browser runtime operation: action button. |
| [async-task/plugin.js](async-task/plugin.js#L60) | `duration` | `value: unknown` | `unknown` | Perform the browser runtime operation: duration. |
| [async-task/plugin.js](async-task/plugin.js#L67) | `clock` | `iso: unknown` | `unknown` | Perform the browser runtime operation: clock. |
| [async-task/plugin.js](async-task/plugin.js#L72) | `size` | `value: unknown` | `unknown` | Perform the browser runtime operation: size. |
| [async-task/plugin.js](async-task/plugin.js#L78) | `invoke` | `operation: unknown, fields: unknown` | `Promise<unknown>` | Perform the browser runtime operation: invoke. |
| [async-task/plugin.js](async-task/plugin.js#L92) | `copyText` | `text: unknown` | `Promise<unknown>` | Perform the browser runtime operation: copy text. |
| [async-task/plugin.js](async-task/plugin.js#L103) | `render` | `body: unknown` | `unknown` | Perform the browser runtime operation: render. |
| [async-task/plugin.js](async-task/plugin.js#L145) | `one` | `selector: unknown` | `unknown` | Perform the browser runtime operation: one. |
| [async-task/plugin.js](async-task/plugin.js#L146) | `say` | `message: unknown, tone: unknown` | `unknown` | Perform the browser runtime operation: say. |
| [async-task/plugin.js](async-task/plugin.js#L150) | `outputBlock` | `label: unknown, text: unknown, byteCount: unknown, truncated: unknown` | `unknown` | Perform the browser runtime operation: output block. |
| [async-task/plugin.js](async-task/plugin.js#L162) | `inputRow` | `data: unknown` | `unknown` | Perform the browser runtime operation: input row. |
| [async-task/plugin.js](async-task/plugin.js#L184) | `detailSection` | `data: unknown` | `unknown` | Perform the browser runtime operation: detail section. |
| [async-task/plugin.js](async-task/plugin.js#L219) | `paint` | `None` | `unknown` | Perform the browser runtime operation: paint. |
| [async-task/plugin.js](async-task/plugin.js#L282) | `loadDetail` | `id: unknown, quiet: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load detail. |
| [async-task/plugin.js](async-task/plugin.js#L292) | `sendInput` | `id: unknown, text: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send input. |
| [async-task/plugin.js](async-task/plugin.js#L300) | `sendInterrupt` | `id: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send interrupt. |
| [async-task/plugin.js](async-task/plugin.js#L308) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [async-task/plugin.js](async-task/plugin.js#L421) | `nextDelay` | `None` | `unknown` | Perform the browser runtime operation: next delay. |
| [async-task/plugin.js](async-task/plugin.js#L425) | `tick` | `None` | `Promise<unknown>` | Perform the browser runtime operation: tick. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L32) | `_stub_module` | `name: str, **attrs: object` | `types.ModuleType` | Register one stub module under ``name``. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L42) | `_install_host_stubs` | `None` | `None` | Provide the host-only names the plugin imports at module load. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L70) | `_load_plugin` | `None` | `Any` | Load the plugin module from its file path with stubbed host types. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L83) | `_try_read` | `fd: int, size: int` | `bytes` | Read whatever is immediately available on one descriptor. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L92) | `_plain_write` | `fd: int, data: bytes` | `int \| None` | Write without the plugin select loop, which needs sockets on Windows. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L100) | `_close_quietly` | `fd: int` | `None` | Close a descriptor that a test may already have closed. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L111) | `DescriptorLeaseTests.test_lease_survives_close_and_descriptor_reuse` | `None` | `Any` | Implement `DescriptorLeaseTests.test_lease_survives_close_and_descriptor_reuse`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L144) | `DescriptorLeaseTests.test_lease_falls_back_when_duplication_is_refused` | `None` | `Any` | Implement `DescriptorLeaseTests.test_lease_falls_back_when_duplication_is_refused`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L168) | `DescriptorLeaseTests.test_lease_reports_closed_descriptor` | `None` | `Any` | Implement `DescriptorLeaseTests.test_lease_reports_closed_descriptor`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L178) | `InterruptDescriptorReuseTests.setUp` | `None` | `Any` | Implement `InterruptDescriptorReuseTests.setUp`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L204) | `InterruptDescriptorReuseTests._patch_write_fd` | `replacement: Any` | `None` | Install one replacement for the blocking write used by the lease. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L212) | `InterruptDescriptorReuseTests._recycling_write` | `freed: int, reused: dict[str, int]` | `Any` | Build a write replacement that closes and recycles ``freed``. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L228) | `InterruptDescriptorReuseTests._assert_byte_stayed_on_the_retired_descriptor` | `reused: dict[str, int], expected: bytes` | `None` | Implement `InterruptDescriptorReuseTests._assert_byte_stayed_on_the_retired_descriptor`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L239) | `InterruptDescriptorReuseTests.test_interrupt_byte_never_reaches_reused_descriptor` | `None` | `Any` | Implement `InterruptDescriptorReuseTests.test_interrupt_byte_never_reaches_reused_descriptor`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L247) | `InterruptDescriptorReuseTests.test_write_input_byte_never_reaches_reused_descriptor` | `None` | `Any` | Implement `InterruptDescriptorReuseTests.test_write_input_byte_never_reaches_reused_descriptor`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L255) | `InterruptDescriptorReuseTests.test_write_is_skipped_after_registration_is_reclaimed` | `None` | `Any` | Implement `InterruptDescriptorReuseTests.test_write_is_skipped_after_registration_is_reclaimed`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L276) | `WriteDescriptorTests.test_write_fd_writes_into_a_pipe` | `None` | `Any` | Implement `WriteDescriptorTests.test_write_fd_writes_into_a_pipe`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L285) | `WriteDescriptorTests.test_write_fd_loops_until_a_full_pipe_is_drained` | `None` | `Any` | Implement `WriteDescriptorTests.test_write_fd_loops_until_a_full_pipe_is_drained`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L318) | `WriteDescriptorTests.test_write_fd_reports_closed_descriptor` | `None` | `Any` | Implement `WriteDescriptorTests.test_write_fd_reports_closed_descriptor`. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L328) | `DrainStreamHandleTests.test_drain_stream_ignores_a_closed_capture_handle` | `None` | `Any` | Implement `DrainStreamHandleTests.test_drain_stream_ignores_a_closed_capture_handle`. |
| [demo-hello/main.py](demo-hello/main.py#L23) | `GreetingProvider.materialize` | `session_id: str, policy: object, role: str` | `list[Tool]` | Return the namespaced greeting tool for coordinators and workers. |
| [demo-hello/main.py](demo-hello/main.py#L43) | `GreetingProvider._hello` | `name: str` | `str` | Format one safe, plain-text greeting. |
| [demo-hello/main.py](demo-hello/main.py#L58) | `DemoHelloPlugin.setup` | `runtime: PluginRuntime` | `None` | Declare the tool category and tool definition. |
| [demo-hello/main.py](demo-hello/main.py#L74) | `DemoHelloPlugin.teardown` | `None` | `None` | Release no resources because this plugin is stateless. |
| [example-tool/main.py](example-tool/main.py#L30) | `SearchProvider.materialize` | `session_id: str, policy: object, role: str` | `list[Tool]` | Return the offline search tool for supported Agent roles. |
| [example-tool/main.py](example-tool/main.py#L53) | `SearchProvider._search` | `query: str, limit: int` | `str` | Search the bounded local index and format matching documents. |
| [example-tool/main.py](example-tool/main.py#L75) | `ExampleToolPlugin.setup` | `runtime: PluginRuntime` | `None` | Declare the search category and definition through the host runtime. |
| [example-tool/main.py](example-tool/main.py#L90) | `ExampleToolPlugin.teardown` | `None` | `None` | Release no resources because the search index is immutable. |
| [image-gen/main.py](image-gen/main.py#L108) | `NoRedirect.redirect_request` | `req: Any, fp: Any, code: Any, msg: Any, headers: Any, newurl: Any` | `Any` | Implement `NoRedirect.redirect_request`. |
| [image-gen/main.py](image-gen/main.py#L117) | `_json` | `payload: object` | `str` | Compact JSON text; the Agent reads tool results as plain strings. |
| [image-gen/main.py](image-gen/main.py#L122) | `_text` | `value: object` | `str` | 面板字段读出来可能是 None / 数字，一律归一成去空白的字符串。 |
| [image-gen/main.py](image-gen/main.py#L129) | `_utc_now` | `None` | `datetime` | Implement `_utc_now`. |
| [image-gen/main.py](image-gen/main.py#L133) | `mask_secret` | `text: str, secret: str \| None` | `str` | 抹掉文本中可能出现的凭据（用于错误信息）。 |
| [image-gen/main.py](image-gen/main.py#L141) | `resolve_endpoint` | `base_url: str` | `str` | 把 api_base_url 归一化成完整的 /images/generations 地址。 |
| [image-gen/main.py](image-gen/main.py#L165) | `sniff_media_type` | `data: bytes` | `str \| None` | 按魔数判断图片类型（图片字节不做任何转换）。 |
| [image-gen/main.py](image-gen/main.py#L178) | `decode_b64_image` | `value: str` | `bytes` | 解码 b64_json；兼容 data: URL 前缀。 |
| [image-gen/main.py](image-gen/main.py#L194) | `save_image` | `data: bytes, directory: Path, stem: str` | `Path` | 把图片字节独占写入目录；扩展名由魔数决定，绝不覆盖已有文件。 |
| [image-gen/main.py](image-gen/main.py#L223) | `requested_stem` | `name: str` | `str` | 用户给的名称 → 安全主干；没给就是空串。 |
| [image-gen/main.py](image-gen/main.py#L238) | `safe_stem` | `name: str` | `str` | 生成安全的文件名主干（不含扩展名）；没给名字才随机兜底。 |
| [image-gen/main.py](image-gen/main.py#L246) | `job_fingerprint` | `prompt: str, model: str, size: str, quality: str, n: int, name: str` | `str` | 一次请求的指纹：参数完全相同才算「同一件事」。 |
| [image-gen/main.py](image-gen/main.py#L278) | `KeyStore.load` | `None` | `str \| None` | Implement `KeyStore.load`. |
| [image-gen/main.py](image-gen/main.py#L292) | `KeyStore.save` | `value: str` | `None` | Implement `KeyStore.save`. |
| [image-gen/main.py](image-gen/main.py#L314) | `KeyStore.clear` | `None` | `None` | Implement `KeyStore.clear`. |
| [image-gen/main.py](image-gen/main.py#L337) | `_setting_str` | `runtime: Any, key: str, default: str` | `str` | Implement `_setting_str`. |
| [image-gen/main.py](image-gen/main.py#L347) | `_setting_int` | `runtime: Any, key: str, default: int, minimum: int, maximum: int` | `int` | Implement `_setting_int`. |
| [image-gen/main.py](image-gen/main.py#L359) | `load_config` | `runtime: Any` | `ImageConfig` | 从 runtime.setting 读取带边界检查的设置快照。 |
| [image-gen/main.py](image-gen/main.py#L382) | `build_request_body` | `prompt: str, model: str, size: str, quality: str, n: int, response_format: str` | `dict[str, object]` | 组装 /images/generations 请求体；只发送确实需要的字段。 |
| [image-gen/main.py](image-gen/main.py#L404) | `parse_image_payload` | `payload: object` | `list[dict[str, str]]` | 把响应归一化为 [{b64\|url, revised_prompt?}]。 |
| [image-gen/main.py](image-gen/main.py#L435) | `_describe_http_error` | `exc: urllib.error.HTTPError, secret: str \| None` | `str` | 把 HTTP 错误变成不泄密的短消息。 |
| [image-gen/main.py](image-gen/main.py#L469) | `_active_proxy` | `None` | `str` | 当前生效的 HTTP(S) 代理（去掉凭据）；没有代理则空串。 |
| [image-gen/main.py](image-gen/main.py#L485) | `_connect_cause` | `exc: BaseException` | `BaseException` | URLError 把真正的原因放在 .reason 里；其它异常本身就是原因。 |
| [image-gen/main.py](image-gen/main.py#L491) | `is_pre_send_failure` | `exc: BaseException` | `bool` | 连接阶段就失败（请求还没发出去）→ 重试一次是安全的。 |
| [image-gen/main.py](image-gen/main.py#L496) | `describe_connect_error` | `exc: BaseException, timeout: float, secret: str \| None, subject: str` | `str` | 把连接/超时异常翻成一句能指导下一步的中文；绝不带出密钥。 |
| [image-gen/main.py](image-gen/main.py#L524) | `_post_generation` | `endpoint: str, api_key: str, body: dict[str, object], timeout: float` | `list[dict[str, str]]` | 发一次 POST /images/generations，返回原始响应体；HTTP 错误翻成人话。 |
| [image-gen/main.py](image-gen/main.py#L554) | `request_images` | `endpoint: str, api_key: str, body: dict[str, object], timeout: float` | `list[dict[str, str]]` | POST /images/generations，返回归一化后的图片条目。 |
| [image-gen/main.py](image-gen/main.py#L588) | `download_image` | `url: str, timeout: float` | `bytes` | 下载响应里给出的图片 URL。绝不附带 Authorization。 |
| [image-gen/main.py](image-gen/main.py#L616) | `probe_api` | `base_url: str, api_key: str, timeout: float, model: str` | `dict[str, object]` | 轻量连通性探测：GET {base_url}/models。不生成图片，只回答「通不通 / 多快 / 卡在哪」。 |
| [image-gen/main.py](image-gen/main.py#L697) | `thumbnail_data_url` | `path: Path, max_side: int` | `str \| None` | 把一张本地图片压成 JPEG data URL 给面板预览；失败（无 Pillow / 坏文件）返回 None。 |
| [image-gen/main.py](image-gen/main.py#L789) | `ImageService.jobs_path` | `None` | `Path` | Implement `ImageService.jobs_path`. |
| [image-gen/main.py](image-gen/main.py#L793) | `ImageService._job_record` | `job: ImageJob` | `dict[str, object]` | Implement `ImageService._job_record`. |
| [image-gen/main.py](image-gen/main.py#L813) | `ImageService._record_job` | `record: object` | `ImageJob \| None` | 把 jobs.json 里的一条记录还原成 ImageJob；字段坏了就跳过。 |
| [image-gen/main.py](image-gen/main.py#L846) | `ImageService._load_jobs` | `None` | `None` | 启动时读回上次的记录；没跑完的标 interrupted（结果未知，绝不自动重试）。 |
| [image-gen/main.py](image-gen/main.py#L881) | `ImageService._persist` | `None` | `None` | 把任务记录原子写盘；失败不影响生图，只记下 persist_error。 |
| [image-gen/main.py](image-gen/main.py#L908) | `ImageService.api_key` | `None` | `tuple[str \| None, str]` | 返回 (key, 来源标签)：插件私有文件优先，其次环境变量。 |
| [image-gen/main.py](image-gen/main.py#L922) | `ImageService.base_url` | `None` | `str` | 设置优先；设置为空时回退环境变量；最后用官方默认值。 |
| [image-gen/main.py](image-gen/main.py#L929) | `ImageService.endpoint` | `base_url: str \| None` | `str` | Implement `ImageService.endpoint`. |
| [image-gen/main.py](image-gen/main.py#L932) | `ImageService.resolve_output_directory` | `session_id: str` | `tuple[Path, str]` | 返回 (输出目录, 来源标签)；不创建目录。 |
| [image-gen/main.py](image-gen/main.py#L945) | `ImageService.output_directory` | `session_id: str` | `Path` | 解析输出目录并确保它存在：output_dir > 会话 workspace/images > 插件私有 images/。 |
| [image-gen/main.py](image-gen/main.py#L951) | `ImageService.describe_output` | `session_id: str` | `str` | 给面板看的一行描述，不创建目录。 |
| [image-gen/main.py](image-gen/main.py#L958) | `ImageService.preview_roots` | `None` | `list[Path]` | 允许面板预览的根目录：插件私有目录、输出目录、会话 workspace 所在树。 |
| [image-gen/main.py](image-gen/main.py#L976) | `ImageService.resolve_preview` | `raw: str` | `Path` | 把面板传来的路径解析成可预览的图片；不在允许范围内时抛 ImageApiError。 |
| [image-gen/main.py](image-gen/main.py#L998) | `ImageService._session_workspace` | `session_id: str` | `Path \| None` | 由插件私有路径反推会话 workspace：<root>/plugins/data/<id> → <root>/sessions/<sid>/workspace。 |
| [image-gen/main.py](image-gen/main.py#L1017) | `ImageService.submit` | `session_id: str, prompt: str, size: str, quality: str, model: str, n: int, name: str, idempotency_key: str` | `tuple[ImageJob, bool]` | 提交（或复用）一个后台生图任务，返回 (job, 是否新建)。 |
| [image-gen/main.py](image-gen/main.py#L1118) | `ImageService._lookup_existing` | `key_text: str, fingerprint: str` | `ImageJob \| None` | 锁内调用：按幂等键，或「同指纹且仍在跑」找回已有任务。 |
| [image-gen/main.py](image-gen/main.py#L1139) | `ImageService._run` | `job: ImageJob, endpoint: str, api_key: str, body: dict[str, object], directory: Path, stem: str, count: int` | `None` | Implement `ImageService._run`. |
| [image-gen/main.py](image-gen/main.py#L1186) | `ImageService.get` | `job_id: str` | `ImageJob \| None` | Implement `ImageService.get`. |
| [image-gen/main.py](image-gen/main.py#L1190) | `ImageService.recent` | `limit: int` | `list[dict[str, object]]` | Implement `ImageService.recent`. |
| [image-gen/main.py](image-gen/main.py#L1196) | `ImageService.wait` | `job: ImageJob, seconds: float` | `None` | Implement `ImageService.wait`. |
| [image-gen/main.py](image-gen/main.py#L1200) | `ImageService.snapshot` | `job: ImageJob` | `dict[str, object]` | 把任务投影成给 Agent / 面板看的 JSON 友好字典。 |
| [image-gen/main.py](image-gen/main.py#L1221) | `ImageService.shutdown` | `None` | `None` | 卸载时停止接收新任务；没跑完的标 interrupted 并写盘（结果未知，绝不自动重试）。 |
| [image-gen/main.py](image-gen/main.py#L1245) | `_allowed` | `policy: Any, tool_name: str` | `bool` | 按宿主 ToolPolicy 过滤（宿主在包装层也会再过滤一次）。 |
| [image-gen/main.py](image-gen/main.py#L1262) | `ImageGenProvider.materialize` | `session_id: str, policy: Any, role: str` | `list[Tool]` | Implement `ImageGenProvider.materialize`. |
| [image-gen/main.py](image-gen/main.py#L1272) | `ImageGenProvider._generate_tool` | `session_id: str` | `Tool` | Implement `ImageGenProvider._generate_tool`. |
| [image-gen/main.py](image-gen/main.py#L1334) | `ImageGenProvider._job_status_tool` | `None` | `Tool` | Implement `ImageGenProvider._job_status_tool`. |
| [image-gen/main.py](image-gen/main.py#L1371) | `_payload_result` | `title: str, payload: dict[str, object], tone: str` | `PluginUiActionResult` | 把一份 JSON payload 包成面板结果；plugin.js 读 ``content`` 后 JSON.parse。 |
| [image-gen/main.py](image-gen/main.py#L1378) | `_key_source_label` | `source: str` | `str` | Implement `_key_source_label`. |
| [image-gen/main.py](image-gen/main.py#L1392) | `ImageGenPlugin.setup` | `runtime: PluginRuntime` | `None` | Implement `ImageGenPlugin.setup`. |
| [image-gen/main.py](image-gen/main.py#L1425) | `ImageGenPlugin.teardown` | `None` | `None` | Implement `ImageGenPlugin.teardown`. |
| [image-gen/main.py](image-gen/main.py#L1432) | `ImageGenPlugin._console` | `request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console`. |
| [image-gen/main.py](image-gen/main.py#L1457) | `ImageGenPlugin._console_generate` | `service: ImageService, request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console_generate`. |
| [image-gen/main.py](image-gen/main.py#L1493) | `ImageGenPlugin._console_job` | `service: ImageService, request: Any` | `PluginUiActionResult` | 轮询用：按 job_id 返回当前状态；查询本身成功时 ok 恒为 true。 |
| [image-gen/main.py](image-gen/main.py#L1507) | `ImageGenPlugin._job_payload` | `job: ImageJob` | `dict[str, object]` | 把任务投影成 plugin.js 用的 JSON（含第一张图的缩略预览）。 |
| [image-gen/main.py](image-gen/main.py#L1543) | `ImageGenPlugin._console_save_key` | `service: ImageService, request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console_save_key`. |
| [image-gen/main.py](image-gen/main.py#L1559) | `ImageGenPlugin._console_clear_key` | `service: ImageService, request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console_clear_key`. |
| [image-gen/main.py](image-gen/main.py#L1576) | `ImageGenPlugin._console_status` | `service: ImageService, request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console_status`. |
| [image-gen/main.py](image-gen/main.py#L1624) | `ImageGenPlugin._console_preview` | `service: ImageService, request: Any` | `PluginUiActionResult` | Implement `ImageGenPlugin._console_preview`. |
| [image-gen/main.py](image-gen/main.py#L1645) | `ImageGenPlugin._console_test` | `service: ImageService, request: Any` | `PluginUiActionResult` | 10 秒级的轻量探测：先看有没有 Key，再看网络/代理通不通。 |
| [image-gen/plugin.js](image-gen/plugin.js#L39) | `el` | `tag: unknown, className: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: el. |
| [image-gen/plugin.js](image-gen/plugin.js#L58) | `glyph` | `name: unknown, size: unknown` | `unknown` | Perform the browser runtime operation: glyph. |
| [image-gen/plugin.js](image-gen/plugin.js#L73) | `miniButton` | `label: unknown, action: unknown, glyphName: unknown` | `unknown` | Perform the browser runtime operation: mini button. |
| [image-gen/plugin.js](image-gen/plugin.js#L86) | `clock` | `seconds: unknown` | `unknown` | Perform the browser runtime operation: clock. |
| [image-gen/plugin.js](image-gen/plugin.js#L92) | `duration` | `milliseconds: unknown` | `unknown` | Perform the browser runtime operation: duration. |
| [image-gen/plugin.js](image-gen/plugin.js#L98) | `toneOf` | `status: unknown` | `unknown` | Perform the browser runtime operation: tone of. |
| [image-gen/plugin.js](image-gen/plugin.js#L107) | `invoke` | `operation: unknown, fields: unknown` | `Promise<unknown>` | Perform the browser runtime operation: invoke. |
| [image-gen/plugin.js](image-gen/plugin.js#L137) | `copyText` | `text: unknown` | `Promise<unknown>` | Perform the browser runtime operation: copy text. |
| [image-gen/plugin.js](image-gen/plugin.js#L159) | `render` | `body: unknown` | `unknown` | Perform the browser runtime operation: render. |
| [image-gen/plugin.js](image-gen/plugin.js#L226) | `one` | `selector: unknown` | `unknown` | Perform the browser runtime operation: one. |
| [image-gen/plugin.js](image-gen/plugin.js#L264) | `say` | `message: unknown, tone: unknown` | `unknown` | Perform the browser runtime operation: say. |
| [image-gen/plugin.js](image-gen/plugin.js#L271) | `syncCustomSize` | `None` | `unknown` | Perform the browser runtime operation: sync custom size. |
| [image-gen/plugin.js](image-gen/plugin.js#L275) | `paintStatus` | `status: unknown` | `unknown` | Perform the browser runtime operation: paint status. |
| [image-gen/plugin.js](image-gen/plugin.js#L295) | `addPathRow` | `list: unknown, path: unknown` | `unknown` | Perform the browser runtime operation: add path row. |
| [image-gen/plugin.js](image-gen/plugin.js#L306) | `paintRecent` | `items: unknown` | `unknown` | Perform the browser runtime operation: paint recent. |
| [image-gen/plugin.js](image-gen/plugin.js#L341) | `showResult` | `payload: unknown` | `unknown` | Perform the browser runtime operation: show result. |
| [image-gen/plugin.js](image-gen/plugin.js#L377) | `showPreview` | `payload: unknown` | `unknown` | Perform the browser runtime operation: show preview. |
| [image-gen/plugin.js](image-gen/plugin.js#L393) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [image-gen/plugin.js](image-gen/plugin.js#L419) | `newKey` | `None` | `unknown` | Perform the browser runtime operation: new key. |
| [image-gen/plugin.js](image-gen/plugin.js#L424) | `delay` | `ms: unknown` | `unknown` | Perform the browser runtime operation: delay. |
| [image-gen/plugin.js](image-gen/plugin.js#L426) | `fingerprintOf` | `fields: unknown` | `unknown` | Perform the browser runtime operation: fingerprint of. |
| [image-gen/plugin.js](image-gen/plugin.js#L430) | `pollJob` | `jobId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: poll job. |
| [image-gen/plugin.js](image-gen/plugin.js#L469) | `generate` | `None` | `Promise<unknown>` | Perform the browser runtime operation: generate. |
| [image-gen/plugin.js](image-gen/plugin.js#L631) | `tick` | `None` | `unknown` | Perform the browser runtime operation: tick. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L102) | `FakeRuntime.setting` | `key: Any, default: Any` | `Any` | Implement `FakeRuntime.setting`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L105) | `FakeRuntime.register_tool_provider` | `contribution: Any` | `Any` | Implement `FakeRuntime.register_tool_provider`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L108) | `FakeRuntime.register_ui_action` | `action_id: Any, handler: Any` | `Any` | Implement `FakeRuntime.register_ui_action`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L117) | `FakeRequest.value` | `key: Any, default: Any` | `Any` | Implement `FakeRequest.value`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L126) | `FakePolicy.allows` | `category_id: Any, tool_id: Any` | `Any` | Implement `FakePolicy.allows`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L135) | `EndpointTests.test_base_url_variants` | `None` | `Any` | Implement `EndpointTests.test_base_url_variants`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L150) | `EndpointTests.test_base_url_rejects_bad_values` | `None` | `Any` | Implement `EndpointTests.test_base_url_rejects_bad_values`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L155) | `EndpointTests.test_payload_accepts_b64_and_url` | `None` | `Any` | Implement `EndpointTests.test_payload_accepts_b64_and_url`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L163) | `EndpointTests.test_payload_errors_are_clear_and_masked` | `None` | `Any` | Implement `EndpointTests.test_payload_errors_are_clear_and_masked`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L172) | `EndpointTests.test_mask_secret_hides_key` | `None` | `Any` | Implement `EndpointTests.test_mask_secret_hides_key`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L181) | `SaveTests.test_decode_b64_image` | `None` | `Any` | Implement `SaveTests.test_decode_b64_image`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L186) | `SaveTests.test_sniff_media_type` | `None` | `Any` | Implement `SaveTests.test_sniff_media_type`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L192) | `SaveTests.test_save_image_never_overwrites` | `None` | `Any` | Implement `SaveTests.test_save_image_never_overwrites`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L201) | `SaveTests.test_save_image_rejects_non_images` | `None` | `Any` | Implement `SaveTests.test_save_image_rejects_non_images`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L206) | `SaveTests.test_safe_stem` | `None` | `Any` | Implement `SaveTests.test_safe_stem`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L216) | `KeyStoreTests.test_roundtrip` | `None` | `Any` | Implement `KeyStoreTests.test_roundtrip`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L225) | `KeyStoreTests.test_rejects_bad_key_format` | `None` | `Any` | Implement `KeyStoreTests.test_rejects_bad_key_format`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L237) | `ServiceTests.test_submit_without_key_refuses` | `None` | `Any` | Implement `ServiceTests.test_submit_without_key_refuses`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L247) | `ServiceTests.test_generate_pipeline_writes_file` | `None` | `Any` | Implement `ServiceTests.test_generate_pipeline_writes_file`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L277) | `ServiceTests.test_generate_failure_is_reported` | `None` | `Any` | Implement `ServiceTests.test_generate_failure_is_reported`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L296) | `ServiceTests.test_submit_validates_arguments` | `None` | `Any` | Implement `ServiceTests.test_submit_validates_arguments`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L310) | `ServiceTests.test_output_directory_prefers_session_workspace` | `None` | `Any` | Implement `ServiceTests.test_output_directory_prefers_session_workspace`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L328) | `ServiceTests.test_env_fallback_and_stored_key_precedence` | `None` | `Any` | Implement `ServiceTests.test_env_fallback_and_stored_key_precedence`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L347) | `IdempotencyTests.test_same_key_and_params_returns_the_same_job` | `None` | `Any` | Implement `IdempotencyTests.test_same_key_and_params_returns_the_same_job`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L371) | `IdempotencyTests.test_same_key_with_different_params_is_rejected` | `None` | `Any` | Implement `IdempotencyTests.test_same_key_with_different_params_is_rejected`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L389) | `IdempotencyTests.test_overlong_key_is_rejected` | `None` | `Any` | Implement `IdempotencyTests.test_overlong_key_is_rejected`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L400) | `IdempotencyTests.test_identical_request_while_running_is_coalesced` | `None` | `Any` | Implement `IdempotencyTests.test_identical_request_while_running_is_coalesced`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L427) | `IdempotencyTests.test_a_finished_job_does_not_absorb_a_new_click` | `None` | `Any` | Implement `IdempotencyTests.test_a_finished_job_does_not_absorb_a_new_click`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L452) | `JobPersistenceTests.test_recent_jobs_survive_a_restart` | `None` | `Any` | Implement `JobPersistenceTests.test_recent_jobs_survive_a_restart`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L482) | `JobPersistenceTests.test_unfinished_jobs_become_interrupted_after_a_restart` | `None` | `Any` | Implement `JobPersistenceTests.test_unfinished_jobs_become_interrupted_after_a_restart`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L525) | `JobPersistenceTests.test_shutdown_marks_inflight_jobs_interrupted` | `None` | `Any` | Implement `JobPersistenceTests.test_shutdown_marks_inflight_jobs_interrupted`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L547) | `JobPersistenceTests.test_idempotency_key_still_matches_after_a_restart` | `None` | `Any` | Implement `JobPersistenceTests.test_idempotency_key_still_matches_after_a_restart`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L582) | `ProviderTests.test_materialize_respects_policy_and_role` | `None` | `Any` | Implement `ProviderTests.test_materialize_respects_policy_and_role`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L596) | `ProviderTests.test_tool_call_returns_json_result` | `None` | `Any` | Implement `ProviderTests.test_tool_call_returns_json_result`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L625) | `PanelTests._setup` | `tmp: Any, **settings: Any` | `Any` | Implement `PanelTests._setup`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L632) | `PanelTests._payload` | `result: Any` | `Any` | Implement `PanelTests._payload`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L635) | `PanelTests._poll` | `action: Any, job_id: Any, tries: Any` | `Any` | 用「查询任务」把任务等到底（生成本身不再阻塞）。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L645) | `PanelTests.test_setup_registers_one_action` | `None` | `Any` | Implement `PanelTests.test_setup_registers_one_action`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L660) | `PanelTests.test_generate_returns_a_json_payload_with_a_file_path` | `None` | `Any` | Implement `PanelTests.test_generate_returns_a_json_payload_with_a_file_path`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L700) | `PanelTests.test_generate_maps_custom_size_quality_and_name` | `None` | `Any` | Implement `PanelTests.test_generate_maps_custom_size_quality_and_name`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L729) | `PanelTests.test_generate_validates_prompt_and_size` | `None` | `Any` | Implement `PanelTests.test_generate_validates_prompt_and_size`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L746) | `PanelTests.test_generate_without_a_key_explains_itself` | `None` | `Any` | Implement `PanelTests.test_generate_without_a_key_explains_itself`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L760) | `PanelTests.test_unknown_operation_is_rejected` | `None` | `Any` | Implement `PanelTests.test_unknown_operation_is_rejected`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L771) | `PanelTests.test_key_operations_go_through_the_same_console` | `None` | `Any` | Implement `PanelTests.test_key_operations_go_through_the_same_console`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L792) | `PanelTests.test_status_operation_reports_configuration_and_recent_jobs` | `None` | `Any` | Implement `PanelTests.test_status_operation_reports_configuration_and_recent_jobs`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L830) | `PanelTests.test_preview_operation_serves_its_own_output_only` | `None` | `Any` | Implement `PanelTests.test_preview_operation_serves_its_own_output_only`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L869) | `PanelTests.test_test_operation_needs_a_key` | `None` | `Any` | Implement `PanelTests.test_test_operation_needs_a_key`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L883) | `PanelTests.test_test_operation_reports_latency_and_models` | `None` | `Any` | Implement `PanelTests.test_test_operation_reports_latency_and_models`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L910) | `PanelTests.test_test_operation_surfaces_a_refused_connection` | `None` | `Any` | Implement `PanelTests.test_test_operation_surfaces_a_refused_connection`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L927) | `PanelTests.test_status_recent_items_carry_a_timestamp` | `None` | `Any` | Implement `PanelTests.test_status_recent_items_carry_a_timestamp`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L948) | `PanelTests.test_generate_returns_before_the_upstream_answers` | `None` | `Any` | 生图不再阻塞：立刻拿到 job_id，随后用「查询任务」轮询到终态。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L983) | `PanelTests.test_job_query_unknown_id_is_an_error` | `None` | `Any` | Implement `PanelTests.test_job_query_unknown_id_is_an_error`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L996) | `PanelTests.test_same_idempotency_key_from_the_panel_reuses_the_job` | `None` | `Any` | Implement `PanelTests.test_same_idempotency_key_from_the_panel_reuses_the_job`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1026) | `ConnectErrorTests._describe` | `exc: Any, **kwargs: Any` | `Any` | Implement `ConnectErrorTests._describe`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1029) | `ConnectErrorTests.test_timeout_says_timeout` | `None` | `Any` | Implement `ConnectErrorTests.test_timeout_says_timeout`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1036) | `ConnectErrorTests.test_refused_names_the_proxy` | `None` | `Any` | Implement `ConnectErrorTests.test_refused_names_the_proxy`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1045) | `ConnectErrorTests.test_dns_failure_is_named` | `None` | `Any` | Implement `ConnectErrorTests.test_dns_failure_is_named`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1049) | `ConnectErrorTests.test_tls_failure_is_named` | `None` | `Any` | Implement `ConnectErrorTests.test_tls_failure_is_named`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1053) | `ConnectErrorTests.test_reset_and_unknown_fall_back_to_the_generic_line` | `None` | `Any` | Implement `ConnectErrorTests.test_reset_and_unknown_fall_back_to_the_generic_line`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1059) | `ConnectErrorTests.test_secrets_are_masked` | `None` | `Any` | Implement `ConnectErrorTests.test_secrets_are_masked`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1063) | `ConnectErrorTests.test_only_pre_send_failures_are_retryable` | `None` | `Any` | Implement `ConnectErrorTests.test_only_pre_send_failures_are_retryable`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1073) | `RequestRetryTests._call` | `None` | `Any` | Implement `RequestRetryTests._call`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1081) | `RequestRetryTests.test_refused_connection_is_retried_once` | `None` | `Any` | Implement `RequestRetryTests.test_refused_connection_is_retried_once`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1096) | `RequestRetryTests.test_read_timeout_is_not_retried` | `None` | `Any` | Implement `RequestRetryTests.test_read_timeout_is_not_retried`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1109) | `RequestRetryTests.test_second_refusal_gives_up_with_the_named_reason` | `None` | `Any` | Implement `RequestRetryTests.test_second_refusal_gives_up_with_the_named_reason`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1127) | `ManifestTests.setUp` | `None` | `Any` | Implement `ManifestTests.setUp`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1130) | `ManifestTests.test_top_level_whitelist` | `None` | `Any` | Implement `ManifestTests.test_top_level_whitelist`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1142) | `ManifestTests.test_settings_keys_never_look_like_credentials` | `None` | `Any` | Implement `ManifestTests.test_settings_keys_never_look_like_credentials`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1153) | `ManifestTests.test_there_is_exactly_one_panel` | `None` | `Any` | Implement `ManifestTests.test_there_is_exactly_one_panel`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1159) | `ManifestTests.test_panel_fields_cover_every_operation` | `None` | `Any` | Implement `ManifestTests.test_panel_fields_cover_every_operation`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1175) | `ManifestTests.test_only_the_key_field_is_sensitive` | `None` | `Any` | Implement `ManifestTests.test_only_the_key_field_is_sensitive`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1182) | `ManifestTests.test_manifest_panels_match_registered_actions` | `None` | `Any` | Implement `ManifestTests.test_manifest_panels_match_registered_actions`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1193) | `ManifestTests.test_assets_are_shipped_and_the_svg_icon_is_declared` | `None` | `Any` | Implement `ManifestTests.test_assets_are_shipped_and_the_svg_icon_is_declared`. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1204) | `ManifestTests.test_frontend_script_registers_the_same_panel_id` | `None` | `Any` | Implement `ManifestTests.test_frontend_script_registers_the_same_panel_id`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L16) | `Composer.check_node` | `None` | `Any` | Implement `Composer.check_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L24) | `Composer.get_node` | `None` | `Any` | Implement `Composer.get_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L29) | `Composer.get_single_node` | `None` | `Any` | Implement `Composer.get_single_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L50) | `Composer.compose_document` | `None` | `Any` | Implement `Composer.compose_document`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L63) | `Composer.compose_node` | `parent: Any, index: Any` | `Any` | Implement `Composer.compose_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L88) | `Composer.compose_scalar_node` | `anchor: Any` | `Any` | Implement `Composer.compose_scalar_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L99) | `Composer.compose_sequence_node` | `anchor: Any` | `Any` | Implement `Composer.compose_sequence_node`. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L117) | `Composer.compose_mapping_node` | `anchor: Any` | `Any` | Implement `Composer.compose_mapping_node`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L30) | `BaseConstructor.check_data` | `None` | `Any` | Implement `BaseConstructor.check_data`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L34) | `BaseConstructor.check_state_key` | `key: Any` | `Any` | Block special attributes/methods from being set in a newly created object, to prevent user-controlled methods from being called during deserialization |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L42) | `BaseConstructor.get_data` | `None` | `Any` | Implement `BaseConstructor.get_data`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L47) | `BaseConstructor.get_single_data` | `None` | `Any` | Implement `BaseConstructor.get_single_data`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L54) | `BaseConstructor.construct_document` | `node: Any` | `Any` | Implement `BaseConstructor.construct_document`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L67) | `BaseConstructor.construct_object` | `node: Any, deep: Any` | `Any` | Implement `BaseConstructor.construct_object`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L117) | `BaseConstructor.construct_scalar` | `node: Any` | `Any` | Implement `BaseConstructor.construct_scalar`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L124) | `BaseConstructor.construct_sequence` | `node: Any, deep: Any` | `Any` | Implement `BaseConstructor.construct_sequence`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L132) | `BaseConstructor.construct_mapping` | `node: Any, deep: Any` | `Any` | Implement `BaseConstructor.construct_mapping`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L147) | `BaseConstructor.construct_pairs` | `node: Any, deep: Any` | `Any` | Implement `BaseConstructor.construct_pairs`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L160) | `BaseConstructor.add_constructor` | `tag: Any, constructor: Any` | `Any` | Implement `BaseConstructor.add_constructor`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L166) | `BaseConstructor.add_multi_constructor` | `tag_prefix: Any, multi_constructor: Any` | `Any` | Implement `BaseConstructor.add_multi_constructor`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L173) | `SafeConstructor.construct_scalar` | `node: Any` | `Any` | Implement `SafeConstructor.construct_scalar`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L180) | `SafeConstructor.flatten_mapping` | `node: Any` | `Any` | Implement `SafeConstructor.flatten_mapping`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L215) | `SafeConstructor.construct_mapping` | `node: Any, deep: Any` | `Any` | Implement `SafeConstructor.construct_mapping`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L220) | `SafeConstructor.construct_yaml_null` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_null`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L233) | `SafeConstructor.construct_yaml_bool` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_bool`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L237) | `SafeConstructor.construct_yaml_int` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_int`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L270) | `SafeConstructor.construct_yaml_float` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_float`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L294) | `SafeConstructor.construct_yaml_binary` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_binary`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L322) | `SafeConstructor.construct_yaml_timestamp` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_timestamp`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L353) | `SafeConstructor.construct_yaml_omap` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_omap`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L375) | `SafeConstructor.construct_yaml_pairs` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_pairs`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L396) | `SafeConstructor.construct_yaml_set` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_set`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L402) | `SafeConstructor.construct_yaml_str` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_str`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L405) | `SafeConstructor.construct_yaml_seq` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_seq`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L410) | `SafeConstructor.construct_yaml_map` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_map`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L416) | `SafeConstructor.construct_yaml_object` | `node: Any` | `Any` | Implement `SafeConstructor.construct_yaml_object`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L426) | `SafeConstructor.construct_undefined` | `node: Any` | `Any` | Implement `SafeConstructor.construct_undefined`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L486) | `FullConstructor.get_state_keys_blacklist` | `None` | `Any` | Implement `FullConstructor.get_state_keys_blacklist`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L489) | `FullConstructor.get_state_keys_blacklist_regexp` | `None` | `Any` | Implement `FullConstructor.get_state_keys_blacklist_regexp`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L494) | `FullConstructor.construct_python_str` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_str`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L497) | `FullConstructor.construct_python_unicode` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_unicode`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L500) | `FullConstructor.construct_python_bytes` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_bytes`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L516) | `FullConstructor.construct_python_long` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_long`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L519) | `FullConstructor.construct_python_complex` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_complex`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L522) | `FullConstructor.construct_python_tuple` | `node: Any` | `Any` | Implement `FullConstructor.construct_python_tuple`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L525) | `FullConstructor.find_python_module` | `name: Any, mark: Any, unsafe: Any` | `Any` | Implement `FullConstructor.find_python_module`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L540) | `FullConstructor.find_python_name` | `name: Any, mark: Any, unsafe: Any` | `Any` | Implement `FullConstructor.find_python_name`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L565) | `FullConstructor.construct_python_name` | `suffix: Any, node: Any` | `Any` | Implement `FullConstructor.construct_python_name`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L572) | `FullConstructor.construct_python_module` | `suffix: Any, node: Any` | `Any` | Implement `FullConstructor.construct_python_module`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L579) | `FullConstructor.make_python_instance` | `suffix: Any, node: Any, args: Any, kwds: Any, newobj: Any, unsafe: Any` | `Any` | Implement `FullConstructor.make_python_instance`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L595) | `FullConstructor.set_python_instance_state` | `instance: Any, state: Any, unsafe: Any` | `Any` | Implement `FullConstructor.set_python_instance_state`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L614) | `FullConstructor.construct_python_object` | `suffix: Any, node: Any` | `Any` | Implement `FullConstructor.construct_python_object`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L623) | `FullConstructor.construct_python_object_apply` | `suffix: Any, node: Any, newobj: Any` | `Any` | Implement `FullConstructor.construct_python_object_apply`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L658) | `FullConstructor.construct_python_object_new` | `suffix: Any, node: Any` | `Any` | Implement `FullConstructor.construct_python_object_new`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L715) | `UnsafeConstructor.find_python_module` | `name: Any, mark: Any` | `Any` | Implement `UnsafeConstructor.find_python_module`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L718) | `UnsafeConstructor.find_python_name` | `name: Any, mark: Any` | `Any` | Implement `UnsafeConstructor.find_python_name`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L721) | `UnsafeConstructor.make_python_instance` | `suffix: Any, node: Any, args: Any, kwds: Any, newobj: Any` | `Any` | Implement `UnsafeConstructor.make_python_instance`. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L725) | `UnsafeConstructor.set_python_instance_state` | `instance: Any, state: Any` | `Any` | Implement `UnsafeConstructor.set_python_instance_state`. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L14) | `Mark.get_snippet` | `indent: Any, max_length: Any` | `Any` | Implement `Mark.get_snippet`. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L37) | `Mark.__str__` | `None` | `Any` | Implement `Mark.__str__`. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L58) | `MarkedYAMLError.__str__` | `None` | `Any` | Implement `MarkedYAMLError.__str__`. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L8) | `Event.__repr__` | `None` | `Any` | Implement `Event.__repr__`. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L8) | `Node.__repr__` | `None` | `Any` | Implement `Node.__repr__`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L89) | `Parser.dispose` | `None` | `Any` | Implement `Parser.dispose`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L94) | `Parser.check_event` | `*choices: Any` | `Any` | Implement `Parser.check_event`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L107) | `Parser.peek_event` | `None` | `Any` | Implement `Parser.peek_event`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L114) | `Parser.get_event` | `None` | `Any` | Implement `Parser.get_event`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L127) | `Parser.parse_stream_start` | `None` | `Any` | Implement `Parser.parse_stream_start`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L139) | `Parser.parse_implicit_document_start` | `None` | `Any` | Implement `Parser.parse_implicit_document_start`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L159) | `Parser.parse_document_start` | `None` | `Any` | Implement `Parser.parse_document_start`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L190) | `Parser.parse_document_end` | `None` | `Any` | Implement `Parser.parse_document_end`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L208) | `Parser.parse_document_content` | `None` | `Any` | Implement `Parser.parse_document_content`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L217) | `Parser.process_directives` | `None` | `Any` | Implement `Parser.process_directives`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L264) | `Parser.parse_block_node` | `None` | `Any` | Implement `Parser.parse_block_node`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L267) | `Parser.parse_flow_node` | `None` | `Any` | Implement `Parser.parse_flow_node`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L270) | `Parser.parse_block_node_or_indentless_sequence` | `None` | `Any` | Implement `Parser.parse_block_node_or_indentless_sequence`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L273) | `Parser.parse_node` | `block: Any, indentless_sequence: Any` | `Any` | Implement `Parser.parse_node`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L376) | `Parser.parse_block_sequence_first_entry` | `None` | `Any` | Implement `Parser.parse_block_sequence_first_entry`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L381) | `Parser.parse_block_sequence_entry` | `None` | `Any` | Implement `Parser.parse_block_sequence_entry`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L402) | `Parser.parse_indentless_sequence_entry` | `None` | `Any` | Implement `Parser.parse_indentless_sequence_entry`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L422) | `Parser.parse_block_mapping_first_key` | `None` | `Any` | Implement `Parser.parse_block_mapping_first_key`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L427) | `Parser.parse_block_mapping_key` | `None` | `Any` | Implement `Parser.parse_block_mapping_key`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L446) | `Parser.parse_block_mapping_value` | `None` | `Any` | Implement `Parser.parse_block_mapping_value`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L471) | `Parser.parse_flow_sequence_first_entry` | `None` | `Any` | Implement `Parser.parse_flow_sequence_first_entry`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L476) | `Parser.parse_flow_sequence_entry` | `first: Any` | `Any` | Implement `Parser.parse_flow_sequence_entry`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L502) | `Parser.parse_flow_sequence_entry_mapping_key` | `None` | `Any` | Implement `Parser.parse_flow_sequence_entry_mapping_key`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L512) | `Parser.parse_flow_sequence_entry_mapping_value` | `None` | `Any` | Implement `Parser.parse_flow_sequence_entry_mapping_value`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L526) | `Parser.parse_flow_sequence_entry_mapping_end` | `None` | `Any` | Implement `Parser.parse_flow_sequence_entry_mapping_end`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L537) | `Parser.parse_flow_mapping_first_key` | `None` | `Any` | Implement `Parser.parse_flow_mapping_first_key`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L542) | `Parser.parse_flow_mapping_key` | `first: Any` | `Any` | Implement `Parser.parse_flow_mapping_key`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L569) | `Parser.parse_flow_mapping_value` | `None` | `Any` | Implement `Parser.parse_flow_mapping_value`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L583) | `Parser.parse_flow_mapping_empty_value` | `None` | `Any` | Implement `Parser.parse_flow_mapping_empty_value`. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L587) | `Parser.process_empty_scalar` | `mark: Any` | `Any` | Implement `Parser.process_empty_scalar`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L33) | `ReaderError.__str__` | `None` | `Any` | Implement `ReaderError.__str__`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L87) | `Reader.peek` | `index: Any` | `Any` | Implement `Reader.peek`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L94) | `Reader.prefix` | `length: Any` | `Any` | Implement `Reader.prefix`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L99) | `Reader.forward` | `length: Any` | `Any` | Implement `Reader.forward`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L114) | `Reader.get_mark` | `None` | `Any` | Implement `Reader.get_mark`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L122) | `Reader.determine_encoding` | `None` | `Any` | Implement `Reader.determine_encoding`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L138) | `Reader.check_printable` | `data: Any` | `Any` | Implement `Reader.check_printable`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L146) | `Reader.update` | `length: Any` | `Any` | Implement `Reader.update`. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L177) | `Reader.update_raw` | `size: Any` | `Any` | Implement `Reader.update_raw`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L26) | `BaseResolver.add_implicit_resolver` | `tag: Any, regexp: Any, first: Any` | `Any` | Implement `BaseResolver.add_implicit_resolver`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L38) | `BaseResolver.add_path_resolver` | `tag: Any, path: Any, kind: Any` | `Any` | Implement `BaseResolver.add_path_resolver`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L91) | `BaseResolver.descend_resolver` | `current_node: Any, current_index: Any` | `Any` | Implement `BaseResolver.descend_resolver`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L114) | `BaseResolver.ascend_resolver` | `None` | `Any` | Implement `BaseResolver.ascend_resolver`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L120) | `BaseResolver.check_resolver_prefix` | `depth: Any, path: Any, kind: Any, current_node: Any, current_index: Any` | `Any` | Implement `BaseResolver.check_resolver_prefix`. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L143) | `BaseResolver.resolve` | `kind: Any, value: Any, implicit: Any` | `Any` | Implement `BaseResolver.resolve`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L113) | `Scanner.check_token` | `*choices: Any` | `Any` | Implement `Scanner.check_token`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L125) | `Scanner.peek_token` | `None` | `Any` | Implement `Scanner.peek_token`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L135) | `Scanner.get_token` | `None` | `Any` | Implement `Scanner.get_token`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L145) | `Scanner.need_more_tokens` | `None` | `Any` | Implement `Scanner.need_more_tokens`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L156) | `Scanner.fetch_more_tokens` | `None` | `Any` | Implement `Scanner.fetch_more_tokens`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L264) | `Scanner.next_possible_simple_key` | `None` | `Any` | Implement `Scanner.next_possible_simple_key`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L279) | `Scanner.stale_possible_simple_keys` | `None` | `Any` | Implement `Scanner.stale_possible_simple_keys`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L295) | `Scanner.save_possible_simple_key` | `None` | `Any` | Implement `Scanner.save_possible_simple_key`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L312) | `Scanner.remove_possible_simple_key` | `None` | `Any` | Implement `Scanner.remove_possible_simple_key`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L325) | `Scanner.unwind_indent` | `column: Any` | `Any` | Implement `Scanner.unwind_indent`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L349) | `Scanner.add_indent` | `column: Any` | `Any` | Implement `Scanner.add_indent`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L359) | `Scanner.fetch_stream_start` | `None` | `Any` | Implement `Scanner.fetch_stream_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L371) | `Scanner.fetch_stream_end` | `None` | `Any` | Implement `Scanner.fetch_stream_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L390) | `Scanner.fetch_directive` | `None` | `Any` | Implement `Scanner.fetch_directive`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L402) | `Scanner.fetch_document_start` | `None` | `Any` | Implement `Scanner.fetch_document_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L405) | `Scanner.fetch_document_end` | `None` | `Any` | Implement `Scanner.fetch_document_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L408) | `Scanner.fetch_document_indicator` | `TokenClass: Any` | `Any` | Implement `Scanner.fetch_document_indicator`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L424) | `Scanner.fetch_flow_sequence_start` | `None` | `Any` | Implement `Scanner.fetch_flow_sequence_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L427) | `Scanner.fetch_flow_mapping_start` | `None` | `Any` | Implement `Scanner.fetch_flow_mapping_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L430) | `Scanner.fetch_flow_collection_start` | `TokenClass: Any` | `Any` | Implement `Scanner.fetch_flow_collection_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L447) | `Scanner.fetch_flow_sequence_end` | `None` | `Any` | Implement `Scanner.fetch_flow_sequence_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L450) | `Scanner.fetch_flow_mapping_end` | `None` | `Any` | Implement `Scanner.fetch_flow_mapping_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L453) | `Scanner.fetch_flow_collection_end` | `TokenClass: Any` | `Any` | Implement `Scanner.fetch_flow_collection_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L470) | `Scanner.fetch_flow_entry` | `None` | `Any` | Implement `Scanner.fetch_flow_entry`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L484) | `Scanner.fetch_block_entry` | `None` | `Any` | Implement `Scanner.fetch_block_entry`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L517) | `Scanner.fetch_key` | `None` | `Any` | Implement `Scanner.fetch_key`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L545) | `Scanner.fetch_value` | `None` | `Any` | Implement `Scanner.fetch_value`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L601) | `Scanner.fetch_alias` | `None` | `Any` | Implement `Scanner.fetch_alias`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L612) | `Scanner.fetch_anchor` | `None` | `Any` | Implement `Scanner.fetch_anchor`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L623) | `Scanner.fetch_tag` | `None` | `Any` | Implement `Scanner.fetch_tag`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L634) | `Scanner.fetch_literal` | `None` | `Any` | Implement `Scanner.fetch_literal`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L637) | `Scanner.fetch_folded` | `None` | `Any` | Implement `Scanner.fetch_folded`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L640) | `Scanner.fetch_block_scalar` | `style: Any` | `Any` | Implement `Scanner.fetch_block_scalar`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L651) | `Scanner.fetch_single` | `None` | `Any` | Implement `Scanner.fetch_single`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L654) | `Scanner.fetch_double` | `None` | `Any` | Implement `Scanner.fetch_double`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L657) | `Scanner.fetch_flow_scalar` | `style: Any` | `Any` | Implement `Scanner.fetch_flow_scalar`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L668) | `Scanner.fetch_plain` | `None` | `Any` | Implement `Scanner.fetch_plain`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L683) | `Scanner.check_directive` | `None` | `Any` | Implement `Scanner.check_directive`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L690) | `Scanner.check_document_start` | `None` | `Any` | Implement `Scanner.check_document_start`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L698) | `Scanner.check_document_end` | `None` | `Any` | Implement `Scanner.check_document_end`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L706) | `Scanner.check_block_entry` | `None` | `Any` | Implement `Scanner.check_block_entry`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L711) | `Scanner.check_key` | `None` | `Any` | Implement `Scanner.check_key`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L721) | `Scanner.check_value` | `None` | `Any` | Implement `Scanner.check_value`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L731) | `Scanner.check_plain` | `None` | `Any` | Implement `Scanner.check_plain`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L752) | `Scanner.scan_to_next_token` | `None` | `Any` | Implement `Scanner.scan_to_next_token`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L787) | `Scanner.scan_directive` | `None` | `Any` | Implement `Scanner.scan_directive`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L806) | `Scanner.scan_directive_name` | `start_mark: Any` | `Any` | Implement `Scanner.scan_directive_name`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L827) | `Scanner.scan_yaml_directive_value` | `start_mark: Any` | `Any` | Implement `Scanner.scan_yaml_directive_value`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L844) | `Scanner.scan_yaml_directive_number` | `start_mark: Any` | `Any` | Implement `Scanner.scan_yaml_directive_number`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L857) | `Scanner.scan_tag_directive_value` | `start_mark: Any` | `Any` | Implement `Scanner.scan_tag_directive_value`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L867) | `Scanner.scan_tag_directive_handle` | `start_mark: Any` | `Any` | Implement `Scanner.scan_tag_directive_handle`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L876) | `Scanner.scan_tag_directive_prefix` | `start_mark: Any` | `Any` | Implement `Scanner.scan_tag_directive_prefix`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L885) | `Scanner.scan_directive_ignored_line` | `start_mark: Any` | `Any` | Implement `Scanner.scan_directive_ignored_line`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L899) | `Scanner.scan_anchor` | `TokenClass: Any` | `Any` | Implement `Scanner.scan_anchor`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L935) | `Scanner.scan_tag` | `None` | `Any` | Implement `Scanner.scan_tag`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L976) | `Scanner.scan_block_scalar` | `style: Any` | `Any` | Implement `Scanner.scan_block_scalar`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1052) | `Scanner.scan_block_scalar_indicators` | `start_mark: Any` | `Any` | Implement `Scanner.scan_block_scalar_indicators`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1092) | `Scanner.scan_block_scalar_ignored_line` | `start_mark: Any` | `Any` | Implement `Scanner.scan_block_scalar_ignored_line`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1106) | `Scanner.scan_block_scalar_indentation` | `None` | `Any` | Implement `Scanner.scan_block_scalar_indentation`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1121) | `Scanner.scan_block_scalar_breaks` | `indent: Any` | `Any` | Implement `Scanner.scan_block_scalar_breaks`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1134) | `Scanner.scan_flow_scalar` | `style: Any` | `Any` | Implement `Scanner.scan_flow_scalar`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1185) | `Scanner.scan_flow_scalar_non_spaces` | `double: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_flow_scalar_non_spaces`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1228) | `Scanner.scan_flow_scalar_spaces` | `double: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_flow_scalar_spaces`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1252) | `Scanner.scan_flow_scalar_breaks` | `double: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_flow_scalar_breaks`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1270) | `Scanner.scan_plain` | `None` | `Any` | Implement `Scanner.scan_plain`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1311) | `Scanner.scan_plain_spaces` | `indent: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_plain_spaces`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1348) | `Scanner.scan_tag_handle` | `name: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_tag_handle`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1372) | `Scanner.scan_tag_uri` | `name: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_tag_uri`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1397) | `Scanner.scan_uri_escapes` | `name: Any, start_mark: Any` | `Any` | Implement `Scanner.scan_uri_escapes`. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L1416) | `Scanner.scan_line_break` | `None` | `Any` | Implement `Scanner.scan_line_break`. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L6) | `Token.__repr__` | `None` | `Any` | Implement `Token.__repr__`. |
| [skills/main.py](skills/main.py#L19) | `agent_names` | `value: Any` | `Any` | Read one multi-Agent scope value written by the panel. |
| [skills/main.py](skills/main.py#L52) | `scope` | `request: Any` | `Any` | Return the Session/Agent/role scope carried by one panel action. |
| [skills/main.py](skills/main.py#L66) | `scope_of` | `item: Any` | `Any` | Return the Agent names one stored skill item matches. |
| [skills/main.py](skills/main.py#L90) | `Source.build_blocks` | `snapshot: Any` | `Any` | Implement `Source.build_blocks`. |
| [skills/main.py](skills/main.py#L108) | `Skills.setup` | `runtime: Any` | `Any` | Implement `Skills.setup`. |
| [skills/main.py](skills/main.py#L126) | `Skills.teardown` | `None` | `Any` | Implement `Skills.teardown`. |
| [skills/main.py](skills/main.py#L130) | `Skills.materialize_context` | `session_id: Any, role: Any, agent_name: Any` | `Any` | Implement `Skills.materialize_context`. |
| [skills/main.py](skills/main.py#L134) | `Skills.cost` | `items: Any` | `Any` | Implement `Skills.cost`. |
| [skills/main.py](skills/main.py#L137) | `Skills.commit` | `items: Any` | `Any` | Implement `Skills.commit`. |
| [skills/main.py](skills/main.py#L146) | `Skills.discard` | `item: Any` | `Any` | Implement `Skills.discard`. |
| [skills/main.py](skills/main.py#L155) | `Skills.install` | `request: Any` | `Any` | Implement `Skills.install`. |
| [skills/main.py](skills/main.py#L200) | `Skills.result` | `title: Any, payload: Any, tone: Any` | `Any` | Implement `Skills.result`. |
| [skills/main.py](skills/main.py#L203) | `Skills.document` | `item: Any` | `Any` | Implement `Skills.document`. |
| [skills/main.py](skills/main.py#L213) | `Skills.summary` | `name: Any, item: Any` | `Any` | Implement `Skills.summary`. |
| [skills/main.py](skills/main.py#L224) | `Skills.manage` | `request: Any` | `Any` | Implement `Skills.manage`. |
| [skills/main.py](skills/main.py#L236) | `Skills.update` | `request: Any, op: Any` | `Any` | Implement `Skills.update`. |
| [skills/package_io.py](skills/package_io.py#L14) | `parse` | `document: Any` | `Any` | Implement `parse`. |
| [skills/package_io.py](skills/package_io.py#L50) | `check_path` | `raw: Any` | `Any` | Implement `check_path`. |
| [skills/package_io.py](skills/package_io.py#L62) | `unpack` | `source: Any, target: Any` | `Any` | Implement `unpack`. |
| [skills/plugin.js](skills/plugin.js#L4) | `el` | `tag: unknown, cls: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: el. |
| [skills/plugin.js](skills/plugin.js#L10) | `mount` | `body: unknown` | `unknown` | Perform the browser runtime operation: mount. |
| [skills/plugin.js](skills/plugin.js#L21) | `button` | `text: unknown, fn: unknown, cls: unknown` | `unknown` | Perform the browser runtime operation: button. |
| [skills/plugin.js](skills/plugin.js#L35) | `action` | `operation: unknown, values: unknown` | `Promise<unknown>` | Perform the browser runtime operation: action. |
| [skills/plugin.js](skills/plugin.js#L46) | `notice` | `text: unknown, error: unknown` | `unknown` | Perform the browser runtime operation: notice. |
| [skills/plugin.js](skills/plugin.js#L49) | `run` | `fn: unknown` | `Promise<unknown>` | Perform the browser runtime operation: run. |
| [skills/plugin.js](skills/plugin.js#L66) | `renderList` | `None` | `unknown` | Perform the browser runtime operation: render list. |
| [skills/plugin.js](skills/plugin.js#L107) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [skills/plugin.js](skills/plugin.js#L113) | `closeDetail` | `None` | `unknown` | Perform the browser runtime operation: close detail. |
| [skills/plugin.js](skills/plugin.js#L114) | `field` | `label: unknown, control: unknown, plain: unknown` | `unknown` | Perform the browser runtime operation: field. |
| [skills/plugin.js](skills/plugin.js#L118) | `input` | `placeholder: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: input. |
| [skills/plugin.js](skills/plugin.js#L121) | `readJson` | `path: unknown` | `Promise<unknown>` | Perform the browser runtime operation: read json. |
| [skills/plugin.js](skills/plugin.js#L128) | `sessionChoices` | `None` | `Promise<unknown>` | Perform the browser runtime operation: session choices. |
| [skills/plugin.js](skills/plugin.js#L136) | `agentChoices` | `session: unknown` | `Promise<unknown>` | Perform the browser runtime operation: agent choices. |
| [skills/plugin.js](skills/plugin.js#L148) | `combo` | `options: object` | `unknown` | Perform the browser runtime operation: combo. |
| [skills/plugin.js](skills/plugin.js#L160) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [skills/plugin.js](skills/plugin.js#L180) | `pick` | `next: unknown` | `unknown` | Perform the browser runtime operation: pick. |
| [skills/plugin.js](skills/plugin.js#L181) | `open` | `None` | `unknown` | Perform the browser runtime operation: open. |
| [skills/plugin.js](skills/plugin.js#L191) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [skills/plugin.js](skills/plugin.js#L196) | `outside` | `event: unknown` | `unknown` | Perform the browser runtime operation: outside. |
| [skills/plugin.js](skills/plugin.js#L197) | `show` | `None` | `unknown` | Perform the browser runtime operation: show. |
| [skills/plugin.js](skills/plugin.js#L198) | `escape` | `event: unknown` | `unknown` | Perform the browser runtime operation: escape. |
| [skills/plugin.js](skills/plugin.js#L223) | `agentPicker` | `options: object` | `unknown` | Perform the browser runtime operation: agent picker. |
| [skills/plugin.js](skills/plugin.js#L231) | `toggle` | `name: unknown` | `unknown` | Perform the browser runtime operation: toggle. |
| [skills/plugin.js](skills/plugin.js#L236) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [skills/plugin.js](skills/plugin.js#L254) | `reload` | `session: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reload. |
| [skills/plugin.js](skills/plugin.js#L274) | `scopeCombos` | `sessionValue: unknown, agentValues: unknown` | `unknown` | Perform the browser runtime operation: scope combos. |
| [skills/plugin.js](skills/plugin.js#L281) | `roleSelect` | `value: unknown` | `unknown` | Perform the browser runtime operation: role select. |
| [skills/plugin.js](skills/plugin.js#L288) | `download` | `name: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: download. |
| [skills/plugin.js](skills/plugin.js#L294) | `showDetail` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: show detail. |
| [skills/plugin.js](skills/plugin.js#L328) | `showImport` | `existing: unknown` | `unknown` | Perform the browser runtime operation: show import. |
| [skills/plugin.js](skills/plugin.js#L341) | `check` | `label: unknown, checked: unknown` | `unknown` | Perform the browser runtime operation: check. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L18) | `Integration.setUp` | `None` | `Any` | Implement `Integration.setUp`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L30) | `Integration.load` | `None` | `Any` | Implement `Integration.load`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L33) | `Integration.composer` | `session: Any, agent: Any, role: Any` | `Any` | Implement `Integration.composer`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L36) | `Integration.install` | `path: Any, **fields: Any` | `Any` | Implement `Integration.install`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L39) | `Integration.manage` | `op: Any, **kw: Any` | `Any` | Implement `Integration.manage`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L42) | `Integration.test_live` | `None` | `Any` | Implement `Integration.test_live`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L70) | `Integration.test_directory_zip` | `None` | `Any` | Implement `Integration.test_directory_zip`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L86) | `Integration.test_atomic` | `None` | `Any` | Implement `Integration.test_atomic`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L93) | `Integration.test_reject` | `None` | `Any` | Implement `Integration.test_reject`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L105) | `Integration.test_upload_export` | `None` | `Any` | Implement `Integration.test_upload_export`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L123) | `Integration.test_legacy_index` | `None` | `Any` | Implement `Integration.test_legacy_index`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L135) | `Integration.test_multi_agent_scope` | `None` | `Any` | Implement `Integration.test_multi_agent_scope`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L163) | `Integration.test_multi_agent_scope` | `None` | `Any` | Implement `Integration.test_multi_agent_scope`. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L192) | `Integration.test_sample` | `None` | `Any` | Implement `Integration.test_sample`. |
| [token-burner/plugin.js](token-burner/plugin.js#L38) | `clamp` | `value: unknown, min: unknown, max: unknown` | `unknown` | Perform the browser runtime operation: clamp. |
| [token-burner/plugin.js](token-burner/plugin.js#L42) | `finite` | `value: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: finite. |
| [token-burner/plugin.js](token-burner/plugin.js#L47) | `readUiState` | `None` | `unknown` | Perform the browser runtime operation: read ui state. |
| [token-burner/plugin.js](token-burner/plugin.js#L56) | `writeUiState` | `patch: unknown` | `unknown` | Perform the browser runtime operation: write ui state. |
| [token-burner/plugin.js](token-burner/plugin.js#L64) | `currentSessionId` | `None` | `unknown` | Perform the browser runtime operation: current session id. |
| [token-burner/plugin.js](token-burner/plugin.js#L75) | `usageTotal` | `payload: unknown` | `unknown` | Perform the browser runtime operation: usage total. |
| [token-burner/plugin.js](token-burner/plugin.js#L90) | `getJson` | `url: unknown` | `Promise<unknown>` | Perform the browser runtime operation: get json. |
| [token-burner/plugin.js](token-burner/plugin.js#L101) | `normalizeSettings` | `values: unknown` | `unknown` | Perform the browser runtime operation: normalize settings. |
| [token-burner/plugin.js](token-burner/plugin.js#L113) | `refreshSettings` | `force: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh settings. |
| [token-burner/plugin.js](token-burner/plugin.js#L125) | `resetSessionState` | `nextSession: unknown` | `unknown` | Perform the browser runtime operation: reset session state. |
| [token-burner/plugin.js](token-burner/plugin.js#L139) | `recordUsage` | `total: unknown, now: unknown` | `unknown` | Perform the browser runtime operation: record usage. |
| [token-burner/plugin.js](token-burner/plugin.js#L171) | `poll` | `None` | `Promise<unknown>` | Perform the browser runtime operation: poll. |
| [token-burner/plugin.js](token-burner/plugin.js#L214) | `schedulePoll` | `None` | `unknown` | Perform the browser runtime operation: schedule poll. |
| [token-burner/plugin.js](token-burner/plugin.js#L220) | `formatNumber` | `value: unknown` | `unknown` | Perform the browser runtime operation: format number. |
| [token-burner/plugin.js](token-burner/plugin.js#L228) | `formatRate` | `value: unknown` | `unknown` | Perform the browser runtime operation: format rate. |
| [token-burner/plugin.js](token-burner/plugin.js#L234) | `visualTick` | `None` | `unknown` | Perform the browser runtime operation: visual tick. |
| [token-burner/plugin.js](token-burner/plugin.js#L246) | `renderTelemetry` | `None` | `unknown` | Perform the browser runtime operation: render telemetry. |
| [token-burner/plugin.js](token-burner/plugin.js#L285) | `flameMarkup` | `None` | `unknown` | Perform the browser runtime operation: flame markup. |
| [token-burner/plugin.js](token-burner/plugin.js#L304) | `panelMarkup` | `None` | `unknown` | Perform the browser runtime operation: panel markup. |
| [token-burner/plugin.js](token-burner/plugin.js#L330) | `mount` | `None` | `unknown` | Perform the browser runtime operation: mount. |
| [token-burner/plugin.js](token-burner/plugin.js#L362) | `onActionClick` | `event: unknown` | `unknown` | Perform the browser runtime operation: on action click. |
| [token-burner/plugin.js](token-burner/plugin.js#L372) | `setCollapsed` | `value: unknown` | `unknown` | Perform the browser runtime operation: set collapsed. |
| [token-burner/plugin.js](token-burner/plugin.js#L378) | `toggleLarge` | `None` | `unknown` | Perform the browser runtime operation: toggle large. |
| [token-burner/plugin.js](token-burner/plugin.js#L385) | `resetPosition` | `None` | `unknown` | Perform the browser runtime operation: reset position. |
| [token-burner/plugin.js](token-burner/plugin.js#L394) | `bindDrag` | `None` | `unknown` | Perform the browser runtime operation: bind drag. |
| [token-burner/plugin.js](token-burner/plugin.js#L420) | `finish` | `None` | `unknown` | Perform the browser runtime operation: finish. |
| [token-burner/plugin.js](token-burner/plugin.js#L431) | `openPopout` | `None` | `unknown` | Perform the browser runtime operation: open popout. |
| [token-burner/plugin.js](token-burner/plugin.js#L438) | `toggleVisible` | `None` | `unknown` | Perform the browser runtime operation: toggle visible. |
| [token-burner/plugin.js](token-burner/plugin.js#L445) | `registerBridge` | `None` | `unknown` | Perform the browser runtime operation: register bridge. |
| [token-burner/plugin.js](token-burner/plugin.js#L474) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [token-burner/plugin.js](token-burner/plugin.js#L481) | `start` | `None` | `Promise<unknown>` | Perform the browser runtime operation: start. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [angelus-control-plane-ui-v0.2.2/main.py](angelus-control-plane-ui-v0.2.2/main.py#L13) | `ControlPlaneUIPlugin` | `None` | `AngelusPlugin` | Provide `ControlPlaneUIPlugin` behavior. |
| [angelus/main.py](angelus/main.py#L10) | `AngelusSkinPlugin` | `None` | `AngelusPlugin` | Provide `AngelusSkinPlugin` behavior. |
| [async-task/main.py](async-task/main.py#L252) | `_DescriptorLease` | `fd: int, owned: bool, source_fd: int` | `object` | Stable reference to one descriptor taken while a lock is held. |
| [async-task/main.py](async-task/main.py#L360) | `_TaskStore` | `state_path: Path` | `object` | SQLite metadata and output-file layout owned by one plugin instance. |
| [async-task/main.py](async-task/main.py#L714) | `TaskService` | `state_path: Path, max_workers: int, default_timeout_seconds: int, max_output_bytes: int` | `object` | Run local commands asynchronously and expose persistent status queries. |
| [async-task/main.py](async-task/main.py#L1841) | `AsyncTaskProvider` | `plugin: 'AsyncTaskPlugin'` | `object` | Materialize the plugin's four namespaced Agent tools. |
| [async-task/main.py](async-task/main.py#L2080) | `AsyncTaskPlugin` | `None` | `object` | Angelus tool plugin that hosts background command tasks. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L24) | `_StubActionResult` | `*args: object, **kwargs: object` | `object` | Stand-in for the host result type used by the panel handlers. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L108) | `DescriptorLeaseTests` | `None` | `unittest.TestCase` | Lease behaviour in isolation, without the task service. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L175) | `InterruptDescriptorReuseTests` | `None` | `unittest.TestCase` | Service level regressions: input must not follow a reused descriptor. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L273) | `WriteDescriptorTests` | `None` | `unittest.TestCase` | ``_write_fd`` must deliver bytes on plain pipe descriptors on every OS. |
| [async-task/tests/test_pty_fd_lease.py](async-task/tests/test_pty_fd_lease.py#L325) | `DrainStreamHandleTests` | `None` | `unittest.TestCase` | Drain threads must not fail when the worker closed the capture file. |
| [demo-hello/main.py](demo-hello/main.py#L9) | `GreetingProvider` | `greeting: str` | `object` | Materialize the greeting tool for eligible Agent roles. |
| [demo-hello/main.py](demo-hello/main.py#L55) | `DemoHelloPlugin` | `None` | `object` | Publish one namespaced greeting tool through the constrained runtime. |
| [example-tool/main.py](example-tool/main.py#L12) | `SearchDocument` | `title: str, url: str, snippet: str` | `object` | One document in the plugin's intentionally offline demo index. |
| [example-tool/main.py](example-tool/main.py#L27) | `SearchProvider` | `None` | `object` | Materialize the offline search Tool without external permissions. |
| [example-tool/main.py](example-tool/main.py#L72) | `ExampleToolPlugin` | `None` | `object` | Publish one offline documentation search tool. |
| [image-gen/main.py](image-gen/main.py#L101) | `ImageApiError` | `None` | `RuntimeError` | 面向用户 / Agent 的生图错误信息（绝不包含 API Key）。 |
| [image-gen/main.py](image-gen/main.py#L105) | `NoRedirect` | `None` | `urllib.request.HTTPRedirectHandler` | 不要把 Bearer 密钥转发到重定向后的来源。 |
| [image-gen/main.py](image-gen/main.py#L261) | `KeyStore` | `directory: Path` | `object` | 把 API Key 存在插件私有目录的普通文件里（POSIX 0600）。 |
| [image-gen/main.py](image-gen/main.py#L324) | `ImageConfig` | `api_base_url: str, model: str, default_size: str, default_quality: str, response_format: str, output_dir: str, timeout_seconds: int, wait_seconds: int` | `object` | setup() 时读到的非敏感设置快照（改设置后需要重载插件才生效）。 |
| [image-gen/main.py](image-gen/main.py#L746) | `ImageJob` | `job_id: str, prompt: str, model: str, size: str, created_at: float, status: str, paths: list[str], revised_prompt: str, error: str, duration_ms: int, n: int, session_id: str, idempotency_key: str, fingerprint: str, updated_at: float, done: threading.Event` | `object` | 一次生图任务；记录会落到 <state>/jobs.json，插件重载 / 宿主重启后仍在。 |
| [image-gen/main.py](image-gen/main.py#L767) | `ImageService` | `state_path: Path, config: ImageConfig, max_workers: int` | `object` | 一个插件实例一个服务：提交生图任务、等待、快照、输出目录解析。 |
| [image-gen/main.py](image-gen/main.py#L1256) | `ImageGenProvider` | `service: ImageService` | `object` | 按 ToolPolicy 暴露 generate_image / image_job_status。 |
| [image-gen/main.py](image-gen/main.py#L1386) | `ImageGenPlugin` | `None` | `object` | image-gen 插件入口：注册 tool provider 与单个「生图」面板动作。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L45) | `FakeActionResult` | `title: str, content: str, tone: str` | `object` | Provide `FakeActionResult` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L52) | `FakeCategory` | `id: str, title: str, description: str` | `object` | Provide `FakeCategory` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L59) | `FakeDefinition` | `id: str, category_id: str, title: str, description: str, roles: frozenset` | `object` | Provide `FakeDefinition` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L68) | `FakeContribution` | `provider: object, categories: tuple, definitions: tuple` | `object` | Provide `FakeContribution` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L93) | `FakeRuntime` | `state_path: Any, settings: Any` | `object` | Minimal PluginRuntime stand-in: settings + registrations. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L113) | `FakeRequest` | `**values: Any` | `object` | Provide `FakeRequest` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L121) | `FakePolicy` | `allow: Any` | `object` | Provide `FakePolicy` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L134) | `EndpointTests` | `None` | `unittest.TestCase` | Provide `EndpointTests` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L180) | `SaveTests` | `None` | `unittest.TestCase` | Provide `SaveTests` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L215) | `KeyStoreTests` | `None` | `unittest.TestCase` | Provide `KeyStoreTests` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L236) | `ServiceTests` | `None` | `unittest.TestCase` | Provide `ServiceTests` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L344) | `IdempotencyTests` | `None` | `unittest.TestCase` | 幂等键与「在跑任务合并」：同一次点击的重试不会重复请求上游。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L449) | `JobPersistenceTests` | `None` | `unittest.TestCase` | jobs.json：任务记录落盘、重启可读、没跑完的标 interrupted（绝不自动重试）。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L581) | `ProviderTests` | `None` | `unittest.TestCase` | Provide `ProviderTests` behavior. |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L622) | `PanelTests` | `None` | `unittest.TestCase` | 面板只有一个 action（console），用 operation 字段区分五种动作，返回值都是 JSON。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1023) | `ConnectErrorTests` | `None` | `unittest.TestCase` | 连接层错误要分得清「超时」和「连不上」，并且带上真实原因（不泄密）。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1070) | `RequestRetryTests` | `None` | `unittest.TestCase` | 连接阶段失败重试一次；读超时一次都不重试。 |
| [image-gen/tests/test_image_gen.py](image-gen/tests/test_image_gen.py#L1126) | `ManifestTests` | `None` | `unittest.TestCase` | Provide `ManifestTests` behavior. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L8) | `ComposerError` | `None` | `MarkedYAMLError` | Provide `ComposerError` behavior. |
| [skills/_yaml/composer.py](skills/_yaml/composer.py#L11) | `Composer` | `None` | `object` | Provide `Composer` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L16) | `ConstructorError` | `None` | `MarkedYAMLError` | Provide `ConstructorError` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L19) | `BaseConstructor` | `None` | `object` | Provide `BaseConstructor` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L171) | `SafeConstructor` | `None` | `BaseConstructor` | Provide `SafeConstructor` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L482) | `FullConstructor` | `None` | `SafeConstructor` | Provide `FullConstructor` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L713) | `UnsafeConstructor` | `None` | `FullConstructor` | Provide `UnsafeConstructor` behavior. |
| [skills/_yaml/constructor.py](skills/_yaml/constructor.py#L747) | `Constructor` | `None` | `UnsafeConstructor` | Provide `Constructor` behavior. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L4) | `Mark` | `name: Any, index: Any, line: Any, column: Any, buffer: Any, pointer: Any` | `object` | Provide `Mark` behavior. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L45) | `YAMLError` | `None` | `Exception` | Provide `YAMLError` behavior. |
| [skills/_yaml/error.py](skills/_yaml/error.py#L48) | `MarkedYAMLError` | `context: Any, context_mark: Any, problem: Any, problem_mark: Any, note: Any` | `YAMLError` | Provide `MarkedYAMLError` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L4) | `Event` | `start_mark: Any, end_mark: Any` | `object` | Provide `Event` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L15) | `NodeEvent` | `anchor: Any, start_mark: Any, end_mark: Any` | `Event` | Provide `NodeEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L21) | `CollectionStartEvent` | `anchor: Any, tag: Any, implicit: Any, start_mark: Any, end_mark: Any, flow_style: Any` | `NodeEvent` | Provide `CollectionStartEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L31) | `CollectionEndEvent` | `None` | `Event` | Provide `CollectionEndEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L36) | `StreamStartEvent` | `start_mark: Any, end_mark: Any, encoding: Any` | `Event` | Provide `StreamStartEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L42) | `StreamEndEvent` | `None` | `Event` | Provide `StreamEndEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L45) | `DocumentStartEvent` | `start_mark: Any, end_mark: Any, explicit: Any, version: Any, tags: Any` | `Event` | Provide `DocumentStartEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L54) | `DocumentEndEvent` | `start_mark: Any, end_mark: Any, explicit: Any` | `Event` | Provide `DocumentEndEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L61) | `AliasEvent` | `None` | `NodeEvent` | Provide `AliasEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L64) | `ScalarEvent` | `anchor: Any, tag: Any, implicit: Any, value: Any, start_mark: Any, end_mark: Any, style: Any` | `NodeEvent` | Provide `ScalarEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L75) | `SequenceStartEvent` | `None` | `CollectionStartEvent` | Provide `SequenceStartEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L78) | `SequenceEndEvent` | `None` | `CollectionEndEvent` | Provide `SequenceEndEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L81) | `MappingStartEvent` | `None` | `CollectionStartEvent` | Provide `MappingStartEvent` behavior. |
| [skills/_yaml/events.py](skills/_yaml/events.py#L84) | `MappingEndEvent` | `None` | `CollectionEndEvent` | Provide `MappingEndEvent` behavior. |
| [skills/_yaml/loader.py](skills/_yaml/loader.py#L11) | `BaseLoader` | `stream: Any` | `Reader, Scanner, Parser, Composer, BaseConstructor, BaseResolver` | Provide `BaseLoader` behavior. |
| [skills/_yaml/loader.py](skills/_yaml/loader.py#L21) | `FullLoader` | `stream: Any` | `Reader, Scanner, Parser, Composer, FullConstructor, Resolver` | Provide `FullLoader` behavior. |
| [skills/_yaml/loader.py](skills/_yaml/loader.py#L31) | `SafeLoader` | `stream: Any` | `Reader, Scanner, Parser, Composer, SafeConstructor, Resolver` | Provide `SafeLoader` behavior. |
| [skills/_yaml/loader.py](skills/_yaml/loader.py#L41) | `Loader` | `stream: Any` | `Reader, Scanner, Parser, Composer, Constructor, Resolver` | Provide `Loader` behavior. |
| [skills/_yaml/loader.py](skills/_yaml/loader.py#L55) | `UnsafeLoader` | `stream: Any` | `Reader, Scanner, Parser, Composer, Constructor, Resolver` | Provide `UnsafeLoader` behavior. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L2) | `Node` | `tag: Any, value: Any, start_mark: Any, end_mark: Any` | `object` | Provide `Node` behavior. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L25) | `ScalarNode` | `tag: Any, value: Any, start_mark: Any, end_mark: Any, style: Any` | `Node` | Provide `ScalarNode` behavior. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L35) | `CollectionNode` | `tag: Any, value: Any, start_mark: Any, end_mark: Any, flow_style: Any` | `Node` | Provide `CollectionNode` behavior. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L44) | `SequenceNode` | `None` | `CollectionNode` | Provide `SequenceNode` behavior. |
| [skills/_yaml/nodes.py](skills/_yaml/nodes.py#L47) | `MappingNode` | `None` | `CollectionNode` | Provide `MappingNode` behavior. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L69) | `ParserError` | `None` | `MarkedYAMLError` | Provide `ParserError` behavior. |
| [skills/_yaml/parser.py](skills/_yaml/parser.py#L72) | `Parser` | `None` | `object` | Provide `Parser` behavior. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L24) | `ReaderError` | `name: Any, position: Any, character: Any, encoding: Any, reason: Any` | `YAMLError` | Provide `ReaderError` behavior. |
| [skills/_yaml/reader.py](skills/_yaml/reader.py#L45) | `Reader` | `stream: Any` | `object` | Provide `Reader` behavior. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L9) | `ResolverError` | `None` | `YAMLError` | Provide `ResolverError` behavior. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L12) | `BaseResolver` | `None` | `object` | Provide `BaseResolver` behavior. |
| [skills/_yaml/resolver.py](skills/_yaml/resolver.py#L167) | `Resolver` | `None` | `BaseResolver` | Provide `Resolver` behavior. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L32) | `ScannerError` | `None` | `MarkedYAMLError` | Provide `ScannerError` behavior. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L35) | `SimpleKey` | `token_number: Any, required: Any, index: Any, line: Any, column: Any, mark: Any` | `object` | Provide `SimpleKey` behavior. |
| [skills/_yaml/scanner.py](skills/_yaml/scanner.py#L46) | `Scanner` | `None` | `object` | Provide `Scanner` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L2) | `Token` | `start_mark: Any, end_mark: Any` | `object` | Provide `Token` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L17) | `DirectiveToken` | `name: Any, value: Any, start_mark: Any, end_mark: Any` | `Token` | Provide `DirectiveToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L25) | `DocumentStartToken` | `None` | `Token` | Provide `DocumentStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L28) | `DocumentEndToken` | `None` | `Token` | Provide `DocumentEndToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L31) | `StreamStartToken` | `start_mark: Any, end_mark: Any, encoding: Any` | `Token` | Provide `StreamStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L39) | `StreamEndToken` | `None` | `Token` | Provide `StreamEndToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L42) | `BlockSequenceStartToken` | `None` | `Token` | Provide `BlockSequenceStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L45) | `BlockMappingStartToken` | `None` | `Token` | Provide `BlockMappingStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L48) | `BlockEndToken` | `None` | `Token` | Provide `BlockEndToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L51) | `FlowSequenceStartToken` | `None` | `Token` | Provide `FlowSequenceStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L54) | `FlowMappingStartToken` | `None` | `Token` | Provide `FlowMappingStartToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L57) | `FlowSequenceEndToken` | `None` | `Token` | Provide `FlowSequenceEndToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L60) | `FlowMappingEndToken` | `None` | `Token` | Provide `FlowMappingEndToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L63) | `KeyToken` | `None` | `Token` | Provide `KeyToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L66) | `ValueToken` | `None` | `Token` | Provide `ValueToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L69) | `BlockEntryToken` | `None` | `Token` | Provide `BlockEntryToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L72) | `FlowEntryToken` | `None` | `Token` | Provide `FlowEntryToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L75) | `AliasToken` | `value: Any, start_mark: Any, end_mark: Any` | `Token` | Provide `AliasToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L82) | `AnchorToken` | `value: Any, start_mark: Any, end_mark: Any` | `Token` | Provide `AnchorToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L89) | `TagToken` | `value: Any, start_mark: Any, end_mark: Any` | `Token` | Provide `TagToken` behavior. |
| [skills/_yaml/tokens.py](skills/_yaml/tokens.py#L96) | `ScalarToken` | `value: Any, plain: Any, start_mark: Any, end_mark: Any, style: Any` | `Token` | Provide `ScalarToken` behavior. |
| [skills/main.py](skills/main.py#L81) | `Source` | `owner: Any, session: Any, agent: Any, role: Any` | `object` | Provide `Source` behavior. |
| [skills/main.py](skills/main.py#L107) | `Skills` | `None` | `object` | Provide `Skills` behavior. |
| [skills/tests/test_plugin.py](skills/tests/test_plugin.py#L17) | `Integration` | `None` | `unittest.TestCase` | Provide `Integration` behavior. |

<!-- END GENERATED SYMBOL MAP -->
