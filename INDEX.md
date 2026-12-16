# Angelus — Refactor Phase 1 INDEX

本仓库是本地优先的 Agent 控制平面。第一阶段已确立唯一的后端
所有权链：`AngelusCore → SessionHandler → Session → execution / swarm / agents`。
`Session` 是 Agent、llmfetcher `AgentSwarm`、coordinator 角色及其执行边界的唯一拥有者；
`AngelusCore` 不再拥有全局 swarm/executor 注册表。

## Route Map

| Intent | Next index / leaf | Current authority |
|---|---|---|
| 应用装配、CLI、SIGINT | [`angelus/INDEX.md`](angelus/INDEX.md) | 新架构入口 |
| HTTP 路由、SPA 挂载 | [`angelus/api/INDEX.md`](angelus/api/INDEX.md) | 新架构 API 边界 |
| Session、执行、设置、持久化 | [`angelus/modules/INDEX.md`](angelus/modules/INDEX.md) | 领域和应用服务 |
| 浏览器工作台 | [`frontend/INDEX.md`](frontend/INDEX.md) | `app.js` 组合根、Runtime API、Controller 与组件 |
| llmfetcher 运行时 | [`llmfetcher/INDEX.md`](llmfetcher/INDEX.md) | Git submodule |
| 控制平面回归测试 | [`tests/INDEX.md`](tests/INDEX.md) | Phase 1 验证 |
| 桌面壳 | [`src-tauri/INDEX.md`](src-tauri/INDEX.md) | Sidecar/桌面分发 |
| 构建脚本 | [`scripts/INDEX.md`](scripts/INDEX.md) | 构建与打包 |
| 历史设计资料 | [`docs/INDEX.md`](docs/INDEX.md) | 非运行时权威 |
| 发布说明 | [`CHANGELOG.md`](CHANGELOG.md) | 当前版本的用户可见变更与升级提示 |

## Runtime Ownership

```text
AngelusCore
├─ WorkspaceCatalog / ConversationStore / ConnectorStore / RunProfileStore
├─ SessionHandler
│  └─ Session(session_id)
│     ├─ coordinator role → concrete Agent after saved connector is usable
│     ├─ agents / AgentSwarm
│     └─ SessionExecutor → ExecutionAttempt → controller/journal/checkpoints
└─ Services (Session / Execution / Settings)
```

## Persistence Map

| Location | Owner | Contents |
|---|---|---|
| `.angelus-state/workspaces.json` | `WorkspaceCatalog` | Durable selectable Session identity and project binding |
| `.angelus-state/sessions/<id>/` | Session | Run profile, coordinator context, executions and checkpoints |
| `.angelus-state/settings/` | Settings stores | Connector metadata and global run profile |
| `.angelus-state/secrets/connectors/` | `ConnectorStore` | Write-only API-key documents |
| `workspace/` | Legacy bridge only | Imported/deletable historic transcripts; not new write target |

`.angelus-state/`, `workspace/`, virtual environments and build outputs are local state and must not be committed.

## Deliberate Phase-1 Boundaries

- `ExecutionService.start()` runs the Session-owned llmfetcher swarm graph;
  the coordinator remains the root result used for lifecycle outcome.
- The browser retains some historic modular files, but the mounted workbench is
  `frontend/static/app.js`; its transcript renderer and Session-console routes
  are the production authority.
- Conversation context, graph checkpoints, and the Session-console projection
  are durable; legacy `workspace/` transcript reading is migration-only.

## 当前协作导航（2026-12-16）

| 内容 | 入口 | 状态 |
|---|---|---|
| 已确认需求、进度和验收约定 | [TASK.md](TASK.md) | 持续维护；实现与用户验收分别记录 |
| 当前架构契约与专项设计 | [.modular/INDEX.md](.modular/INDEX.md) | 设计与运行时代码分开标注 |
| 连接器工作区、模型选择和动态文案 | [frontend/INDEX.md](frontend/INDEX.md) | 已实现；会话绑定与编辑草稿分离 |
| 模型列表与连接测试后端 | [angelus/api/INDEX.md](angelus/api/INDEX.md) | 已实现；通过 SettingsService 调用 LLMFetcher |
| 远程模型发现 | [llmfetcher/INDEX.md](llmfetcher/INDEX.md) | 子模块内新增独立模型发现能力 |
| 缓存用量 IR v2 | [.modular/cache-accounting-design.md](.modular/cache-accounting-design.md) | 扩展设计暂缓；当前采用 Anthropic handler 定向修正 |
| Agent 执行图专用操作面板 | [.modular/agent-workspace-design.md](.modular/agent-workspace-design.md) | 真实面板及原子保存已接入；侧栏入口已替换，待用户验收 |
| Agent / Subagent 语义重构交接 | [系统提示词与首次启动任务](docs/agent-semantics-system-prompt.md) | TASK.md 已拆分 AS-00～AS-07；提示词供 Angelus coordinator 使用，重构尚未实施 |

旧会话兼容与迁移已取消；现有数据及备份保留。仓库内历史迁移脚本不代表当前支持承诺。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| — | — | `None` | `None` | 本索引范围不直接拥有可执行函数；沿 Route Map 进入下级索引。 |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| — | — | `None` | `object` | 本索引范围不直接声明类；沿 Route Map 进入下级索引。 |

<!-- END GENERATED SYMBOL MAP -->
