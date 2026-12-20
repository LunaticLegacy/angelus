<div align="center">

<img src="src-tauri/icons/icon.png" alt="Angelus icon" width="96" height="96" />

# Angelus

### 管理一个正在运行的 Agent 组织，而不只是启动一条工作流。

**本地优先 · 可观察 · 可干预 · 可恢复 · 可扩展**

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![CI](https://github.com/LunaticLegacy/angelus/actions/workflows/ci.yml/badge.svg)](https://github.com/LunaticLegacy/angelus/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LunaticLegacy/angelus)](https://github.com/LunaticLegacy/angelus/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB)](https://www.python.org/)

[快速开始](#快速开始) · [它是什么](#它是什么) · [核心能力](#核心能力) · [架构](#架构) · [文档](#文档) · [English](README.en.md)

</div>

![Angelus 执行图](docs/assets/angelus-hero.png)

> **Angelus 把「正在运行的 Agent 组织」当作可观察、可干预、可恢复的一等运行时状态。**
>
> 当多个 Agent 协作执行一个长任务时，你真正需要回答的不是「它下一步跑哪个节点」，而是：
> 现在有哪些 Agent？谁向谁汇报？谁在做什么？为什么？证据在哪？能不能停？能不能改？崩了能不能接着跑？

---

## 它是什么

大多数 Agent 框架解决「怎么把 Agent 跑起来」。Angelus 解决「**Agent 跑起来之后怎么办**」。

一个长任务的 Agent 系统，需要能回答：

```text
它现在在做什么？
它为什么这么做？
哪个 Agent 对这件事负责？
这个 Agent 当前拥有什么上下文？
哪个证据支持了这个结论？
哪个任务被阻塞了？
我能不能停掉它/修改它/恢复它？
```

Angelus 把这些问题的答案做成运行时的一部分：持久化会话、组织拓扑、每 Agent 上下文、任务计划与 TaskBus、事件账本、Trace、笔记、审批和恢复状态，而不是让你事后翻终端日志猜。

### 为什么是 Angelus

| 平台 | 主要抽象 | 它主要回答的问题 |
| --- | --- | --- |
| **CrewAI** | Crew / Task / Flow | 一组角色怎么完成既定工作？ |
| **AutoGen** | AgentChat / Message / Runtime | Agent 之间怎么通信？ |
| **LangGraph** | Graph / State / Checkpoint | 状态化工作流怎么可靠执行？ |
| **OpenAI Agents SDK** | Agent / Runner / Handoff / Guardrails | 如何用少量原语管理轮次、工具、交接与护栏？ |
| **Claude Code** | Repository / Shell / Tools / Skills / Hooks | 如何完成面向仓库的软件工程任务？ |
| **Angelus** | **Agent Organization / Session / TaskBus / Context / Trace** | **一个正在运行的 Agent 组织，怎么被看见、被干预、被审计、被恢复？** |

这不是「别人做不到」的能力断言，而是 **design center** 的差别：**Angelus 管理的是「组织」，不是「图」或单条会话。**

---

## 核心能力

### 观察 · Observe

- **会话、项目与分屏工作台**：项目分组、置顶、会话归属移动、可折叠导航栏与 56px 收缩态临时导航面板；**双栏分屏**可并排查看两个会话或 Agent。
- **事件与 Trace**：持久化事件账本、执行 Trace、Calls 读取器（输入/输出/工具/明细）、上下文预览与压缩历史，支持在运行后复盘。
- **组织视图**：真实的 Agent 图与执行历史、嵌套任务计划、TaskBus 汇报、每 Agent 独立上下文、Artifacts 与用量统计。
- **笔记**：Agent / Session / Project / Global 四层笔记，支持项目组隔离、Global 显式授权、索引策略与 pin。
- **界面本地化**：简体中文 / English，设置 → 语言展示 i18n 覆盖率报告。

### 干预 · Steer

- **运行控制**：在安全轮次边界注入方向（Steer）；支持单 Agent/组织级协作停止、强制停止（并清理已登记的 shell 子进程）；控制台提供 worker 停止工具。
- **上下文手术**：版本化编辑每个 Agent 的上下文，带 SHA-256 基线与 actor / reason 审计，可回滚到任意修订；任务计划随实际工作流转，而不是两套数据。
- **审批与授权**：MCP sampling / elicitation 在前端审批；高风险工具按会话策略授权；插件能力按 scope 门禁。
- **连接器与模型**：连接器工作区、远程模型发现、连接测试、会话绑定；支持 OpenAI 兼容 / Anthropic 等提供方，以及 OpenAI / Anthropic 原生图片输入。

### 恢复 · Recover

- **组织快照**：已完成/已中断的 Swarm 通过 `swarm-runtime.json` 持久化拓扑、worker、分配和 TaskBus 历史（不含凭据），进程重启后可按快照重建组织。
- **中断诊断**：服务丢失的运行会显示为 `interrupted` 并持久化，不会伪装成仍在运行。
- **本地持久化**：会话、事件、上下文/检查点、笔记、Trace、产物与设置都保存在本地状态目录中，可审计、可备份。
- 运行中（in-flight）崩溃后从断点继续仍在路线图中。

### 扩展 · Extend

- **LLMFetcher 运行时**：多 provider、流式输出、上下文压缩、图式长期记忆、工具、AgentSwarm 与 TaskBus。
- **MCP**：`stdio` 与 Streamable HTTP 服务器注册、全局加密配置、会话级 Agent/工具授权与浏览器端交互审批。
- **插件系统**：工具/路由/钩子/连接器/前端面板扩展点，权限门禁、SHA-256 完整性校验与审计日志；仓库内置多个示例插件（CTF、GIS、知识库、余额监控等）。
- **External Agent Hub**：配置外部 Agent adapter，查看健康状态、能力、会话摘要与可读上下文预览，并可显式扫描本机候选进程。
- **领域扩展**：领域知识树、检索模块、图记忆与产物引用，适合把控制平面适配到具体工作流。

---

## 工作台视图

| 视图 | 用途 |
| --- | --- |
| **会话/项目/置顶** | 管理项目、会话归属、置顶与导航；支持收缩态导航与双栏分屏 |
| **Agents** | 查看实时组织、汇报与委派拓扑；配置/执行视图与节点详情 |
| **Plans** | 跟踪嵌套任务、分配与阻塞状态 |
| **Trace / Calls** | 回放生命周期、模型、工具与 TaskBus 事件；检查每轮调用明细 |
| **Context / Compaction** | 查看 Agent 当前上下文、请求预览与压缩历史，并进行审计式修订 |
| **Notes** | 浏览与检索 Agent / Session / Project / Global 四层笔记 |
| **Artifacts / Usage** | 保留大产物引用，区分会话总用量与当前运行用量 |
| **Settings** | 配置连接器、模型、Prompt、工具、MCP、插件与语言 |

---

## 架构

```text
Browser / Tauri desktop workbench
 Sessions · Agents · Plans · Trace · Calls · Context · Notes · Settings
 │ FastAPI + SSE
 ▼
Angelus control plane
 Session runtime · Run control · Task plans / TaskBus
 Context editing · Event ledger / Trace · Notes / Projects
 MCP / Connectors / Plugins / External agents
 │
 ▼
LLMFetcher runtime
 Agent loop · Provider backends · Context / compaction
 Graph memory · Tools · AgentSwarm · TaskBus
 │
 ┌───────────────┼───────────────┐
 ▼ ▼ ▼
 LLM APIs MCP tools Local tools
```

层次刻意分离，每一层都能独立演进：`LLM 执行机制 → Agent 运行时 → Swarm 组织 → 控制平面 → 人类工作台`。

---

## 快速开始

### 方式 A：桌面应用（推荐，约 2 分钟）

1. 打开 [Releases](https://github.com/LunaticLegacy/angelus/releases)，下载对应平台的安装包。
2. 安装并打开。桌面壳会自动启动本地后端，**不需要** Python、虚拟环境或命令行。

### 方式 B：从源码运行（约 5 分钟）

需要 **Python 3.12+** 与 Git。仅在开发前端/桌面壳时需要 Node.js 20+ 与 Rust 工具链。

```bash
git clone --recurse-submodules https://github.com/LunaticLegacy/angelus.git
cd angelus

python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1

python -m pip install --no-build-isolation -r requirements.txt
angelus web --host 127.0.0.1 --port 8765
```

打开 <http://127.0.0.1:8765>。

> `requirements.txt` 会同时安装 `llmfetcher` 子模块与 Angelus 本体。如果子模块是空的，执行
> `git submodule update --init --recursive`。在 Python 3.14 上，建议先执行
> `python -m pip install --upgrade pip setuptools`。

命令行也提供只涉及本地会话工作区的命令：

```bash
angelus session create demo "Demo Session" /path/to/your/project
angelus session list
```

### 终端工作台（TUI）

不想开浏览器时，可以在终端里使用同一个工作台（可选依赖）：

```bash
python -m pip install "angelus[tui]"
angelus tui                                 # 附着到 127.0.0.1:8765，或自启内嵌后端
angelus tui --attach http://127.0.0.1:8765  # 附着到已运行的 angelus web
```

布局、键位与命令组见 [docs/tui.md](docs/tui.md)。

### 第一次运行，做什么

1. 打开 **设置 → 连接器**：填写 provider（OpenAI 兼容 / Anthropic / LiteLLM 等）、模型、API URL、API Key，保存为连接器；可先测试连接或查询可用模型。点击「用于当前会话」后才会写入该会话的绑定。
2. 新建或选择会话，并绑定到项目目录。
3. 发送一个**多步骤**任务（例如「调研 X，产出带证据的报告」），再打开右侧视图：
   **Agents / Plans / Trace / Calls / Context / Notes / Usage**；需要对比时使用双栏分屏。
4. 想体验多 Agent：在设置里打开 **Agent Swarm**，再发任务。

---

## 数据与安全

Angelus 是 **local-first** 的。所有状态默认保存在当前目录的 `.angelus-state/`（可用 `ANGELUS_STATE_DIR` 覆盖）：

```text
.angelus-state/
├── workspaces.json # 会话索引与项目归属
├── sessions/<id>/ # 每会话：run profile、上下文、执行记录、检查点、笔记、Trace
├── settings/ # 连接器元数据、全局运行配置
├── secrets/connectors/ # 只写密钥文档（本机加密保存）
└── plugins/ # 插件私有状态
```

**安全边界**（详见 [docs/security.md](docs/security.md)）：

- API Key 只在本机加密保存，运行时由服务端按需解密，**永不回传浏览器**；
- 插件能力（shell / network / fs / env / connector 等）按 scope 授权，未授权一律拒绝并记审计日志；
- 插件 manifest / entry 做 SHA-256 完整性校验，改一字节即拒绝加载；
- MCP 配置加密保存，MCP sampling / elicitation 需要显式审批；
- 强制停止会清理已登记的 shell 子进程。

---

## 开发与验证

```bash
npm install # 仅前端/桌面开发需要
python -m pytest tests -v # Python 测试
npm run check:frontend # 前端架构边界检查
python scripts/check_i18n_coverage.py --check # i18n 覆盖率检查
cargo check --manifest-path src-tauri/Cargo.toml # 检查桌面端（需要 Rust）
npm run build:backend # 单独构建 Python sidecar
npm run build # 构建桌面安装包
```

仓库地图见 [INDEX.md](INDEX.md)，代码语义见 [docs/semantic-map.md](docs/semantic-map.md)，当前可运行架构图见 [docs/current-code-architecture-mermaid.md](docs/current-code-architecture-mermaid.md)。

---

## 文档

| 主题 | 文档 |
| --- | --- |
| 架构与代码语义 | [docs/semantic-map.md](docs/semantic-map.md) · [docs/current-code-architecture-mermaid.md](docs/current-code-architecture-mermaid.md) |
| Agent 工作流与任务委派 | [docs/agent-workflow-and-task-guide.md](docs/agent-workflow-and-task-guide.md) |
| 笔记作用域与索引 | [docs/note-scopes.md](docs/note-scopes.md) |
| 安全模型 | [docs/security.md](docs/security.md) |
| 插件开发 / API / 面板 | [docs/plugin-guide.md](docs/plugin-guide.md) · [docs/plugin-api.md](docs/plugin-api.md) · [docs/plugin-panel-manifest.md](docs/plugin-panel-manifest.md) |
| 上下文与图记忆 | [docs/graph_context_design.md](docs/graph_context_design.md) |
| 设计决策 | [docs/decisions.md](docs/decisions.md) |
| 专项设计与任务 | [.modular/INDEX.md](.modular/INDEX.md) · [TASK.md](TASK.md) |
| 发布说明 | [CHANGELOG.md](CHANGELOG.md) |

---

## 状态与路线图

- **当前源码版本**：`0.7.0`（版本以 `angelus/_version.py` 与 GitHub Release 为准；发布说明见 [CHANGELOG.md](CHANGELOG.md)），处于活跃开发阶段，持久化格式与 UI 仍可能变化。
- **CI**：覆盖 Python 3.12 / 3.14 与前端/桌面构建检查。

**下一步（按优先级）**

1. 运行中 Agent 组织的崩溃恢复：重启后从断点继续，而非仅恢复完成/中断态。
2. 失败语义补齐：不丢失已完成的工具副作用。
3. Agent / Subagent 语义与任务所有权继续收敛（进行中，见 [TASK.md](TASK.md)）。
4. 异构 Coding Agent 统一控制（Codex / Claude Code / OpenCode 适配器补齐）与更多示例插件。

---

## 社区与许可

问题与想法请通过 [GitHub Issues](https://github.com/LunaticLegacy/angelus/issues) 反馈。

**许可证**：Apache-2.0（允许商用、修改与分发，需保留版权声明与许可文本）。
`llmfetcher` 为独立仓库，遵循其自身许可。

<div align="center">

**不要只是运行 Agent。要真正驾驭它们。**

</div>
