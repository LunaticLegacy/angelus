# async-task — 异步任务执行插件

> Angelus `api_version: "1"`、`kind: "tool"` 插件。五个 Agent 工具 + 一个 Inspector **异步任务控制台**面板，仅使用 Python 标准库。

提交任务时同步返回一个稳定任务 ID；之后可通过 Agent 工具或工作台里的控制台面板按 ID 查询：

- 当前状态（`queued` / `running` / `succeeded` / `failed` / `timed_out` / `cancelled` / `interrupted`）
- exit code、开始/结束时间、耗时、错误信息
- stdout 和 stderr 的末尾内容、捕获字节数和截断标记
- 对 `input_mode=pipe/pty` 的运行中任务发送标准输入，或发送 Ctrl-C 中断

Agent 和用户共用同一套任务服务。用户无需让 Agent 代提交，可以直接在插件面板里提交、查询、列出、取消任务，或对交互式任务发送输入和 Ctrl-C。

## 文件清单

- `main.py`：任务服务（SQLite 元数据 + 输出文件）、五个 Agent 工具、`runtime.register_ui_action("console", handler)` 控制台动作。
- `manifest.json`：插件声明、权限、设置与**单个**声明式面板 `id=console`（`fields` 只用于宿主校验 Action 入参）。`frontend.assets` 白名单包含 `icon.svg`、`plugin.js`、`plugin.css`。
- `plugin.js`：通过 `window.Angelus.registerPanel("async-task", { id: "form-console", ... })` 接管宿主生成的声明式面板容器，渲染 `div.atw` 控制台；**不额外添加第二个侧栏按钮**。
- `plugin.css`：仅作用于 `.atw` 命名空间内的 Inspector UI，沿用 adw 的暗色调色板。
- `icon.svg`：右侧栏图标，由 manifest 的 `icon` 字段引用。

## Agent 工具

完整工具名为 `plugin.async-task.<tool>`：

| 工具 | 作用 |
|---|---|
| `submit_task` | 提交本地 shell 命令，立即返回 `task_id` 与 `queued` 状态 |
| `task_status` | 按 `task_id` 查询状态、exit code 与 stdout/stderr |
| `write_input` | 向以 `input_mode=pipe` 或 `pty` 运行中的任务发送标准输入 |
| `list_tasks` | 列出最近任务摘要（不含输出内容） |
| `cancel_task` | 取消排队任务，或终止运行中任务的进程组 |

参数：

- `submit_task(command, cwd="", timeout_seconds=0, input_mode="none")`：`command` 必填；`cwd` 可选；`timeout_seconds` 省略或传 `0` 时使用插件设置默认值；`input_mode` 可选 `none`（默认，无标准输入）、`pipe`（可写管道 stdin）或 `pty`（POSIX 伪终端）。
- `task_status(task_id, max_output_chars=12000)`：返回每路输出最多 `max_output_chars` 个字符。输出超过限制时返回末尾部分，并将 `stdout_truncated` / `stderr_truncated` 置为 `true`。
- `write_input(task_id, text, newline=true)`：向运行中的 `pipe` / `pty` 任务写入 UTF-8 文本；`newline=true` 且文本未以换行结尾时自动补一个 `\n`。
- `list_tasks(limit=20)`：`limit` 限制在 1–100。
- `cancel_task(task_id)`：运行中任务收到取消请求后，在状态更新前可能短暂仍显示 `running`，再次查询即可得到最终状态。

## 用户控制台面板

Manifest 中 `frontend.panels` 只有一个条目：`id=console`。宿主先生成声明式表单 `plugin-async-task-form-console`；随后 `plugin.js` 通过公开桥 `registerPanel` 以 `id=form-console` 注册自定义 `render(body)`，复用同一 DOM id 与侧栏按钮并替换容器内容。后端 **仅使用** `runtime.register_ui_action("console", handler)`。前端发起同源 POST：

```
POST /api/plugins/async-task/panels/console/invoke
Content-Type: application/json

{"operation":"任务列表","limit":100}
```

服务器沿用既有 `PluginUiActionResult`（`title / content / tone`），`content` 为 JSON 字符串。可用操作：`任务列表`、`查询任务`、`提交任务`、`取消任务`、`写入输入`、`中断任务`；字段必须与 manifest 声明的字段一致（宿主 `_validate_fields` 会拒绝未知字段或类型不符）。前端只用 `textContent` 写入命令、cwd、错误和输出，不把它们拼接成 HTML。

控制台包含：

- 顶部刷新 / 新建按钮、连接状态横幅、活动 / 已完成 / 异常统计、`全部 / 活动 / 完成 / 异常` 筛选。
- 列表每页 5 条，底部显示“第 X / Y 页 · 共 N 条”与上一页 / 下一页；切换筛选或提交新任务后回到第 1 页，删减任务时自动收敛页码。
- 任务卡片：命令、任务 ID、创建时间、状态标签、耗时、input mode 与 exit code；展开后显示 cwd、时间线、错误信息、stdout / stderr 末尾内容（PTY 合并为终端输出并清理 ANSI 控制序列；带字节数与截断标记）、取消 / 复制 ID / 重新查询。
- “新建”表单：`command`（必填）、`cwd`（可选）、`timeout_seconds`（0 使用默认值）、`input_mode`（`none` / `pipe` / `pty`）。
- 运行中的交互式任务显示输入行，可发送一行输入或 Ctrl-C；选中交互式活动任务时每 1.2 秒静默刷新详情，其他任务每 3.5 秒；面板不可见或插件卸载后轮询自动停止（`root.isConnected` / `active` 类判断）。

面板失败时的降级：`plugin.js` 未加载或注册失败时，宿主保留的声明式表单仍可执行同一批操作。

## 设置

在插件设置页配置：

| 设置 | 默认值 | 范围 | 作用 |
|---|---:|---:|---|
| `max_workers` | 2 | 1–16 | 同时执行的后台工作线程数 |
| `default_timeout_seconds` | 300 | 1–86400 | 提交任务未指定超时时的默认值 |
| `max_output_bytes` | 1048576 | 4096–16777216 | 每路 stdout/stderr 最多保存到磁盘的字节数 |

修改设置后需要重新加载插件，新值才会生效。

## 任务状态

| 状态 | 含义 |
|---|---|
| `queued` | 已提交，等待工作线程 |
| `running` | 正在执行，可查询实时 stdout/stderr |
| `succeeded` | 进程以 exit code `0` 结束 |
| `failed` | 进程非零退出，或启动/内部错误 |
| `timed_out` | 超过任务超时，进程组已被终止 |
| `cancelled` | 被取消、插件卸载终止，或启动前取消 |
| `interrupted` | Angelus / 插件进程上次停止时任务仍未结束，启动时标记 |

## 存储与进程边界

插件私有目录由 Angelus 的 `runtime.state_path` 提供，布局为：

```text
<state_path>/
├── tasks.sqlite3
└── outputs/
    ├── <task_id>.stdout
    └── <task_id>.stderr
```

- 任务进程使用系统 shell 启动（POSIX 为 `/bin/sh`，Windows 为 `cmd.exe`），继承 Angelus 进程的环境变量和工作目录。
- POSIX 下每个任务使用独立 session/process group，取消、超时和卸载时向整个进程组发送 `SIGTERM`，宽限期后发送 `SIGKILL`。Windows 下使用 `taskkill /T` 终止进程树。
- stdout/stderr 由独立线程持续读取，达到捕获上限后继续读取但丢弃，避免管道写满阻塞任务。
- `teardown()` 会停止工作线程、终止本插件拥有的运行任务，并将未完成任务标记为 `cancelled`。
- 宿主不会因为 `manifest.permissions` 自动限制插件行为；`shell` / `fs.write` 声明只用于加载前确认。请只加载可信插件。
- 默认 `input_mode=none` 不提供标准输入；`pipe` 使用可写管道，`pty` 使用 POSIX 伪终端并把 stdout/stderr 合并捕获。`write_input` 使用 1 秒写超时，输入上限 16000 字符，拒绝 NUL 字节；`中断任务` 对 PTY 写入 Ctrl-C，对 pipe 任务向进程组发送 `SIGINT`（仅 POSIX）。本插件没有任务输出自动清理策略；任务历史与输出文件会保留在插件私有目录中。

## 安装与启用

1. 在 Angelus 工作台的插件设置中重新扫描，找到 **Async Task Runner**。
2. 加入工作台并确认 `shell`、`fs.write` 权限后加载。
3. 在 Inspector 右侧图标栏打开“异步任务控制台”，或让 Agent 调用 `plugin.async-task.submit_task` 开始使用。

## 右侧栏图标

面板在 `manifest.json` 中用 `"icon": "icon.svg"` 指定右侧栏图标，并把 `icon.svg` 列在 `frontend.assets` 中。也可以填内置图标名（如 `tool`、`star`、`refresh`）。

```text
async-task/
├── manifest.json
├── main.py
├── plugin.js
├── plugin.css
├── icon.svg
└── README.md
```

## 验证

本包的隔离校验（不要求网络或外部服务）：

```bash
node --check plugins/async-task/plugin.js
python -m py_compile plugins/async-task/main.py
```

任务服务的 `pipe` / `pty` 输入、`none` 拒绝输入和 PTY Ctrl-C 已做临时 smoke 验证。浏览器级验收需在真实宿主中确认：右侧栏出现“异步任务控制台”图标、提交任务后卡片出现且 stdout 可见、交互式任务输入/中断、筛选 / 取消 / 复制 ID 可用、浏览器控制台无 SEVERE 错误。

仅使用 Python 标准库。
