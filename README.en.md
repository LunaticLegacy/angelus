<div align="center">

# Angelus

### An Agent OS for operating an organization of Agents—not just running a workflow.

**Local-first · Observable · Recoverable · Composable · Product-ready**

[中文 README](README.md) · [Quick Start](#quick-start) · [Why Angelus](#why-angelus) · [Architecture](#architecture) · [Documentation](#documentation)

</div>

![Angelus multi-agent execution graph](docs/assets/angelus-hero.png)

---

## What is Angelus?

Angelus is a local-first **Agent Operating System** for long-running Agents and dynamic multi-Agent organizations.

It brings execution, organization, tools, memory, context, plans, events, permissions, and recovery into one observable and controllable runtime.

The product promise is simple:

> Agents should be able to act, while people can understand, intervene in, audit, recover, and continue their work.

Angelus treats the running Agent organization as first-class runtime state. A Coordinator can discover new work, delegate it to Workers, create temporary specialists, receive structured reports, inspect context, change execution, stop a run, and recover the organization after a process restart.

```text
User goal
   │
   ▼
Coordinator ───► Workers / temporary specialists
   │                         │
   ├── Task Plan ◄── TaskBus ◄┘
   │
   └── Evidence · Artifacts · Trace · Recovery state
```

## Why Angelus

### Agent OS, not only an Agent loop

Most Agent frameworks focus on prompts, messages, graphs, or task execution. Angelus focuses on the operational layer around a live Agent system:

- who exists and who is responsible;
- what each Agent can see and use;
- how work is delegated and reported;
- what is happening right now;
- what can be stopped or changed safely;
- what survives a restart;
- how a human can resume work without starting over.

### A durable organization boundary

Worker reasoning, tool calls, failed attempts, and raw transcripts remain in the Worker context. Coordinator-facing communication crosses a structured report boundary through TaskBus. This keeps shared decision context useful without losing auditability.

### Operable by design

The workbench exposes Agents, plans, topology, trace, context, artifacts, usage, settings, and controls. These are not debug-only views: they are the operating surface of the Agent OS.

## Positioning among Agent platforms

The following comparison describes each project’s current design center based on its official documentation. It is not an exclusivity ranking: most platforms support more than one of these patterns.

| Platform | Type | Primary abstraction | Design center |
| --- | --- | --- | --- |
| [CrewAI](https://docs.crewai.com/en/concepts/agents) | Multi-Agent application framework / platform | Agent / Crew / Task / Flow | Role-based Agents collaborating on tasks. |
| [AutoGen](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/index.html) | Multi-Agent framework / runtime | AgentChat / Core Runtime / Messages | Agent collaboration through messages, events, and a managed runtime. |
| [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) | Low-level orchestration framework / state runtime | Graph / Node / State / Checkpoint | Controlled, stateful, and durable Agent workflows. |
| [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/) | Lightweight Agent SDK / runtime | Agent / Runner / Tools / Handoffs / Guardrails | Managing turns, tools, handoffs, sessions, and guardrails with a small set of primitives. |
| [Google ADK](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/adk) | Agent development framework / deployment platform | Agent / Workflow / Graph / Tools / Evaluation | Building, evaluating, and deploying predictable or dynamically routed multi-Agent applications. |
| [Dify](https://docs.dify.ai/en/getting-started/readme) | Visual low-code AI application platform | Application / Workflow / Knowledge / Tools | Building, connecting, and publishing AI applications with low-code workflows. |
| [OpenHands SDK](https://docs.openhands.dev/sdk) | Software-engineering Agent SDK / platform | Coding Agent / Tools / Events / Server / Sandbox | Building coding Agents that operate on repositories, tools, and isolated workspaces. |
| [Claude Code](https://code.claude.com/docs/en/overview) | Developer-facing coding Agent product / SDK | Repository / Shell / Tools / Skills / Hooks | Completing real software tasks across terminal, IDE, desktop, and browser surfaces. |
| [Microsoft Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/fundamentals-what-is-copilot-studio) | Enterprise low-code Agent / workflow platform | Agent / Workflow / Connectors / Harness | Connecting business data and systems, then governing and publishing business Agents. |
| **Angelus** | **Local-first Agent OS / control plane** | **Agent Organization / Session / Swarm / TaskBus / Context / Trace** | **Making a running Agent organization observable, steerable, auditable, recoverable, and able to evolve.** |

```text
CrewAI         → role-based task collaboration
AutoGen        → Agent messages and runtime
LangGraph      → stateful graph execution
Agents SDK     → turns, tools, handoffs, and guardrails
Google ADK     → Agent development, evaluation, and deployment
Dify           → low-code AI applications
OpenHands      → software-engineering Agents
Claude Code    → repository-centered development tasks
Copilot Studio → enterprise Agents and workflows

Angelus        → the operating system for the running Agent organization
```

## Core capabilities

- Coordinator / Worker Swarms with dynamic delegation;
- runtime Worker creation, revival, and reassignment;
- isolated Agent context and bounded compaction;
- nested task plans linked to real delegated work;
- structured TaskBus reports and handoffs;
- cooperative stop, forced stop, steering, and resume;
- append-only execution events and replayable traces;
- durable context checkpoints and recovery descriptors;
- graph memory, archive retrieval, and artifact references;
- MCP tools, local tools, connectors, and namespace-isolated plugins;
- browser workbench and optional Tauri desktop packaging;
- session-level tool permissions and explicit side-effect boundaries.

## Architecture

```text
Browser / Tauri Workbench
        │
        ▼
FastAPI Control Plane + SSE
        │
        ├── Session and Agent lifecycle
        ├── Plans, TaskBus, and handoffs
        ├── Context and artifact persistence
        ├── Event ledger and recovery
        ├── Plugins, MCP, and connectors
        │
        ▼
LLMFetcher Runtime
        ├── Agent loop
        ├── Provider adapters
        ├── Context / compaction
        ├── Graph memory
        ├── Tools
        └── AgentSwarm
```

The layers are intentionally separated:

```text
LLM execution → Agent runtime → Swarm organization → Control plane → Human workbench
```

## Quick start

### Requirements

- Python 3.11 or newer;
- Node.js 20 or newer for frontend development;
- an API-compatible model connector;
- optional system tools for domain-specific Agents.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m angelus
```

Open the local workbench, configure a connector, create or select a session, and start a run. The browser UI is the recommended product entry point; the Python modules remain available for embedding and automation.

## Product surfaces

| Surface | Purpose |
| --- | --- |
| Agents | Inspect the live organization and delegation topology |
| Plans | Track nested work and assignment status |
| Trace | Replay lifecycle, model, tool, and TaskBus events |
| Context | Inspect and safely revise Agent-owned context |
| Artifacts | Keep large outputs outside the prompt while preserving references |
| Usage | Distinguish lifetime usage from the current run |
| Settings | Configure connectors, prompts, models, and tool permissions |

## Extension model

Angelus can be extended through:

- plugins for tools, routes, hooks, connectors, and frontend integration;
- MCP servers for external tools and resources;
- provider connectors for compatible model backends;
- domain knowledge trees and retrieval modules.

Extensions are subject to explicit permissions, namespace isolation, and enable/disable controls. Provider-facing tool names are normalized to safe function identifiers before being sent to model APIs.

## Security and data

Angelus is local-first. Sessions, events, context checkpoints, and artifacts are stored under the configured local state root. Credentials are resolved through connectors and are not included in Agent blueprints, reports, or observability payloads.

Side-effecting capabilities—such as shell execution, remote platform actions, container lifecycle operations, and submissions—should be enabled deliberately through the tool policy.

## Documentation

- [Architecture and semantic map](docs/semantic-map.md)
- [Plugin guide](docs/plugin-guide.md)
- [Security boundaries](docs/security.md)
- [Design decisions](docs/decisions.md)
- [Changelog](CHANGELOG.md)
- [Repository index](INDEX.md)

## Product direction

Angelus is designed as a deployable Agent OS for personal workstations, small teams, research environments, and domain-specific Agent products. It does not try to replace every cloud infrastructure orchestrator. Its responsibility is narrower and more practical: make a live Agent organization observable, controllable, auditable, and recoverable.

## License

Angelus is released under the Apache-2.0 license. See [LICENSE](LICENSE).

<div align="center">

### Angelus

**Do not merely run Agents. Operate them.**

</div>
