<div align="center">

<img src="src-tauri/icons/icon.png" alt="Angelus icon" width="96" height="96" />

# Angelus

### Operate a live Agent organization — not just launch a workflow.

**Local-first · Observable · Steerable · Recoverable · Extensible**

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![CI](https://github.com/LunaticLegacy/angelus/actions/workflows/ci.yml/badge.svg)](https://github.com/LunaticLegacy/angelus/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LunaticLegacy/angelus)](https://github.com/LunaticLegacy/angelus/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB)](https://www.python.org/)

[Quick start](#quick-start) · [What is Angelus](#what-is-angelus) · [Core capabilities](#core-capabilities) · [Architecture](#architecture) · [Documentation](#documentation) · [中文 README](README.md)

</div>

![Angelus execution graph](docs/assets/angelus-hero.png)

> **Angelus treats a running Agent organization as first-class runtime state: observable, steerable, auditable, and recoverable.**
>
> When multiple Agents collaborate on a long-running task, the important questions are not just “which node runs next?” but: who exists, who reports to whom, who is doing what, why, where the evidence is, what can be stopped or changed, and what can continue after a crash.

---

## What is Angelus?

Most Agent frameworks focus on how to get Agents running. Angelus focuses on **what happens after Agents are running**.

A long-running Agent system needs answers to questions such as:

```text
What is it doing right now?
Why is it doing that?
Which Agent is responsible for this part?
What context does this Agent currently have?
Which evidence supports this conclusion?
Which task is blocked?
Can I stop it, change it, or recover it?
```

Angelus makes those answers part of the runtime: durable sessions, organization topology, per-Agent context, task plans and TaskBus reports, event ledgers, traces, notes, approvals, and recovery state — instead of leaving you to reconstruct them from terminal logs.

### Why Angelus

| Platform | Primary abstraction | Main question |
| --- | --- | --- |
| **CrewAI** | Crew / Task / Flow | How does a team of roles complete planned work? |
| **AutoGen** | AgentChat / Message / Runtime | How do Agents communicate? |
| **LangGraph** | Graph / State / Checkpoint | How do stateful workflows execute reliably? |
| **OpenAI Agents SDK** | Agent / Runner / Handoff / Guardrails | How do turns, tools, handoffs, and guardrails work with small primitives? |
| **Claude Code** | Repository / Shell / Tools / Skills / Hooks | How can coding Agents complete real repository tasks? |
| **Angelus** | **Agent Organization / Session / TaskBus / Context / Trace** | **How is a running Agent organization observed, steered, audited, and recovered?** |

This is not a claim that other projects cannot support these capabilities. It is a difference in **design center**: **Angelus manages the organization, not just a graph or a single conversation.**

---

## Core capabilities

### Observe

- **Sessions, projects, and a split-pane workbench**: project groups, pinned navigation, session project moves, a collapsible sidebar with a 56px rail and temporary navigation panel, and a **dual-pane view** for inspecting two sessions or Agents side by side.
- **Events and traces**: a durable event ledger, execution traces, a Calls reader (inputs, outputs, tools, details), context previews, and compaction history for post-run inspection.
- **Organization views**: the live Agent graph and execution history, nested task plans, TaskBus reports, per-Agent context, artifacts, and usage statistics.
- **Notes**: Agent, Session, Project, and Global notes with project isolation, explicit Global authorization, index policies, and pinning.
- **Localized UI**: Simplified Chinese and English, with an i18n coverage report under Settings → Language.

### Steer

- **Run control**: steer at safe turn boundaries; stop a single Agent or the whole organization cooperatively; force stop while cleaning up registered shell subprocesses; stop workers from the console.
- **Context surgery**: versioned per-Agent context editing with SHA-256 baselines and actor/reason audit entries, rollback to any revision, and task plans that follow actual work instead of maintaining a second state store.
- **Approvals and permissions**: MCP sampling and elicitation are approved in the browser; high-risk tools are gated by session policy; plugin capabilities are scope-gated.
- **Connectors and models**: a connector workspace, remote model discovery, connection tests, and session binding; supports OpenAI-compatible, Anthropic, LiteLLM, and other providers, plus native image input for OpenAI and Anthropic.

### Recover

- **Organization snapshots**: completed or interrupted Swarms persist topology, workers, assignments, and TaskBus history in `swarm-runtime.json` (without credentials), so the organization can be rebuilt after a process restart.
- **Interruption diagnosis**: runs lost with the service are marked and persisted as `interrupted` instead of pretending to be active.
- **Durable local state**: sessions, events, context/checkpoints, notes, traces, artifacts, and settings live under the local state root and can be audited or backed up.
- Resuming an in-flight run from a breakpoint after a crash remains on the roadmap.

### Extend

- **LLMFetcher runtime**: multiple providers, streaming output, context compaction, graph-style long-term memory, tools, AgentSwarm, and TaskBus.
- **MCP**: `stdio` and Streamable HTTP server registration, an encrypted global registry, session-level Agent/tool grants, and browser-backed interactive approvals.
- **Plugin system**: tools, routes, hooks, connectors, and frontend panels with permission gates, SHA-256 integrity checks, and audit logs; the repository includes example plugins for CTF, GIS, knowledge bases, balance monitoring, and more.
- **External Agent Hub**: configure external Agent adapters, inspect health, capabilities, session summaries, and readable context previews, and explicitly scan local candidate processes.
- **Domain extensibility**: knowledge trees, retrieval modules, graph memory, and artifact references for adapting the control plane to a specific workflow.

---

## Workbench surfaces

| View | Purpose |
| --- | --- |
| **Sessions / Projects / Pinned** | Manage projects, session membership, pinned items, and navigation; supports the collapsed rail and split-pane view. |
| **Agents** | Inspect the live organization, reporting and delegation topology, configuration/execution views, and node details. |
| **Plans** | Track nested tasks, assignments, and blocked work. |
| **Trace / Calls** | Replay lifecycle, model, tool, and TaskBus events; inspect each round's calls. |
| **Context / Compaction** | Inspect an Agent's current context, request preview, and compaction history, with audited edits. |
| **Notes** | Browse and search Agent, Session, Project, and Global notes. |
| **Artifacts / Usage** | Keep large outputs as references and distinguish lifetime usage from the current run. |
| **Settings** | Configure connectors, models, prompts, tools, MCP, plugins, and language. |

---

## Architecture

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

The layers are intentionally separated and can evolve independently: `LLM execution → Agent runtime → Swarm organization → control plane → human workbench`.

---

## Quick start

### Option A: Desktop app (recommended, about 2 minutes)

1. Open [Releases](https://github.com/LunaticLegacy/angelus/releases) and download the installer for your platform.
2. Install and launch it. The desktop shell starts the local backend automatically; **no** Python, virtual environment, or command line is required.

### Option B: Run from source (about 5 minutes)

Requires **Python 3.12+** and Git. Node.js 20+ and a Rust toolchain are needed only for frontend or desktop-shell development.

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

Open <http://127.0.0.1:8765>.

> `requirements.txt` installs both the `llmfetcher` submodule and Angelus itself. If the submodule is empty, run
> `git submodule update --init --recursive`. On Python 3.14, run
> `python -m pip install --upgrade pip setuptools` first.

The CLI also provides local session-workspace commands:

```bash
angelus session create demo "Demo Session" /path/to/your/project
angelus session list
```

### Terminal workbench (TUI)

Prefer the terminal? The same workbench is available as an optional extra:

```bash
python -m pip install "angelus[tui]"
angelus tui                                 # attach to 127.0.0.1:8765, or start an embedded host
angelus tui --attach http://127.0.0.1:8765  # attach to a running angelus web
```

See [docs/tui.md](docs/tui.md) for layout, keymap, and command groups.

### First run

1. Open **Settings → Connectors** and enter a provider (OpenAI-compatible, Anthropic, LiteLLM, and others), model, API URL, and API key; save it as a connector. You can test the connection or query available models first. The session binding is written only after clicking “Use for this session”.
2. Create or select a session and bind it to a project directory.
3. Send a **multi-step** task (for example, “Research X and produce an evidence-backed report”), then open the right-hand views: **Agents / Plans / Trace / Calls / Context / Notes / Usage**. Use the split-pane view when comparing two sessions.
4. To try multiple Agents, enable **Agent Swarm** in Settings and send another task.

---

## Data and security

Angelus is **local-first**. All state is stored by default in `.angelus-state/` under the current directory (override with `ANGELUS_STATE_DIR`):

```text
.angelus-state/
├── workspaces.json # session index and project membership
├── sessions/<id>/ # per-session profile, context, executions, checkpoints, notes, traces
├── settings/ # connector metadata and global run configuration
├── secrets/connectors/ # write-only credential documents (encrypted locally)
└── plugins/ # private plugin state
```

**Security boundaries** (see [docs/security.md](docs/security.md) for details):

- API keys are encrypted locally and decrypted only by the server at runtime; they are **never returned to the browser**.
- Plugin capabilities (shell, network, fs, env, connector, and others) are granted by scope; unauthorized actions are rejected and audited.
- Plugin manifests and entries are verified with SHA-256; a single-byte change rejects loading.
- MCP configuration is encrypted, and MCP sampling/elicitation requires explicit approval.
- Forced stop cleans up registered shell subprocesses.

---

## Development and verification

```bash
npm install # frontend/desktop development only
python -m pytest tests -v # Python tests
npm run check:frontend # frontend architecture boundary check
python scripts/check_i18n_coverage.py --check # i18n coverage check
cargo check --manifest-path src-tauri/Cargo.toml # desktop check (requires Rust)
npm run build:backend # build the Python sidecar alone
npm run build # build the desktop installer
```

See [INDEX.md](INDEX.md) for the repository map, [docs/semantic-map.md](docs/semantic-map.md) for code semantics, and [docs/current-code-architecture-mermaid.md](docs/current-code-architecture-mermaid.md) for the current runnable architecture diagram.

---

## Documentation

| Topic | Document |
| --- | --- |
| Architecture and code semantics | [docs/semantic-map.md](docs/semantic-map.md) · [docs/current-code-architecture-mermaid.md](docs/current-code-architecture-mermaid.md) |
| Agent workflow and task delegation | [docs/agent-workflow-and-task-guide.md](docs/agent-workflow-and-task-guide.md) |
| Note scopes and indexing | [docs/note-scopes.md](docs/note-scopes.md) |
| Security model | [docs/security.md](docs/security.md) |
| Plugin development / API / panels | [docs/plugin-guide.md](docs/plugin-guide.md) · [docs/plugin-api.md](docs/plugin-api.md) · [docs/plugin-panel-manifest.md](docs/plugin-panel-manifest.md) |
| Context and graph memory | [docs/graph_context_design.md](docs/graph_context_design.md) |
| Design decisions | [docs/decisions.md](docs/decisions.md) |
| Module designs and tasks | [.modular/INDEX.md](.modular/INDEX.md) · [TASK.md](TASK.md) |
| Release notes | [CHANGELOG.md](CHANGELOG.md) |

---

## Status and roadmap

- **Current source version**: `0.7.0` (the source of truth is `angelus/_version.py` and GitHub Releases; see [CHANGELOG.md](CHANGELOG.md)). The project is under active development, and persistence formats and UI may still change.
- **CI**: covers Python 3.12 and 3.14 plus frontend/desktop build checks.

**Next priorities**

1. Crash recovery for a live Agent organization: resume from a checkpoint after a restart, not only restoration of completed/interrupted state.
2. Failure semantics: preserve the side effects of tools that already completed.
3. Continue consolidating Agent/Subagent semantics and task ownership (in progress; see [TASK.md](TASK.md)).
4. Unified control for heterogeneous coding Agents (Codex, Claude Code, and OpenCode adapters) and more example plugins.

---

## Community and license

Questions and ideas are welcome in [GitHub Issues](https://github.com/LunaticLegacy/angelus/issues).

**License**: Apache-2.0 (commercial use, modification, and distribution are permitted with copyright and license notices retained).
`llmfetcher` is an independent repository under its own license.

<div align="center">

**Do not merely run Agents. Operate them.**

</div>
