# Angelus 插件系统 API 契约（v1）

> 状态：与当前 `angelus/modules/plugin_module/` 实现核对；`manifest.api_version` 为 `"1"`。
> 本文档只描述当前实现。旧的 `register_tool` / `register_route` / `register_hook` /
> `register_connector` 接口已不在当前插件运行时中；插件通过 `PluginRuntime` 注册
> Tool provider、Context provider 和声明式面板 action。

---

## 1. 当前扩展点

| 扩展点 | 注册方式 | 宿主接入 | 说明 |
|---|---|---|---|
| Tool provider | `runtime.register_tool_provider(PluginToolContribution(...))` | `ToolRegistry` | 插件提供 `materialize(session_id, policy, role) -> list[Tool]`，发布到名称以 `plugin.<name>.` 开头的工具集合 |
| Context provider | `runtime.register_context_provider(PluginContextContribution(...))` | `ContextProviderRegistry` | 为 Composer 提供 Session/Agent 级上下文源 |
| 声明式功能面板 | manifest `frontend.panels` + `runtime.register_ui_action(action_id, handler)` | `PluginManager.invoke_panel` | 宿主渲染输入控件，插件只返回纯文本 `PluginUiActionResult` |
| 前端资产 | manifest `frontend.assets` + `plugin.js` / `plugin.css` | 静态资源白名单 | 仅已加载插件可通过 `/plugins/<name>/static/<asset>` 提供白名单文件 |
| 主题包 | `kind: "theme_pack"` + `frontend.themes` | 设置页 | 只提供 CSS 皮肤，不执行 Python 代码 |

当前实现 **没有** 插件自定义 HTTP 路由、事件 hook 注册、连接器 provider 注册或独立进程沙箱。
`manifest.permissions` 只参与加载前的确认流程，宿主不会在插件加载后按 scope 拦截 Python 调用；详见第 3 节。

---

## 2. `manifest.json` v1

插件包根目录必须包含 `manifest.json`。发现阶段只读取并校验 JSON，不导入插件代码。

```json
{
  "name": "async-task",
  "display_name": "Async Task",
  "version": "0.1.0",
  "api_version": "1",
  "kind": "tool",
  "entry": "main",
  "description": "Submit background tasks and query their status.",
  "permissions": [],
  "frontend": {
    "assets": ["plugin.js", "plugin.css"],
    "settings": true,
    "themes": [],
    "panels": []
  },
  "settings_schema": [
    {
      "key": "max_workers",
      "type": "integer",
      "title": "Maximum background workers",
      "default": 2,
      "minimum": 1,
      "maximum": 16
    }
  ]
}
```

允许的顶层字段是严格白名单：

```text
name, display_name, version, api_version, kind, entry, description,
permissions, frontend, settings_schema
```

未知字段会被拒绝。`author`、`license`、`tools`、`entry_type`、`dependencies`、
`checksum` 和 `frontend.commands` 当前都不是合法字段。

### 2.1 顶层字段

| 字段 | 必填 | 约束与语义 |
|---|---|---|
| `name` | 是 | `^[a-z][a-z0-9_-]{1,63}$`；同时决定模块命名空间和插件工具前缀 `plugin.<name>.` |
| `display_name` | 否 | 最长 120 字符；省略时使用 `name` |
| `version` | 是 | `^\d+\.\d+\.\d+$` |
| `api_version` | 是 | 当前只接受 `"1"` |
| `kind` | 否 | `tool`、`ui`、`theme_pack`；默认 `tool` |
| `entry` | `kind=tool` 时必填 | Python 模块名，匹配 `^[A-Za-z_][A-Za-z0-9_]*$`；宿主加载 `<entry>.py`。非 tool 插件不能声明 `entry` |
| `description` | 否 | 最长 2000 字符 |
| `permissions` | 否 | `{ "action": string, "scope": string }` 数组；两个字段均为非空有界字符串（action ≤ 80，scope ≤ 500） |
| `frontend` | 否 | 只允许 `assets`、`settings`、`themes`、`panels` |
| `settings_schema` | 否 | 只有 `frontend.settings=true` 时才允许出现 |

### 2.2 `frontend`

| 字段 | 约束 |
|---|---|
| `assets` | 唯一字符串数组；每项匹配 `^[A-Za-z0-9][A-Za-z0-9._/-]{0,255}$`，不能以 `/` 开头，不能包含 `..` 路径段 |
| `settings` | 布尔值，默认 `false`；为 `true` 时设置页显示 `settings_schema` 表单 |
| `themes` | 只允许 `kind=theme_pack`；`theme_pack` 至少要有一个主题。每项包含 `id`、`title`、`asset`、`mode`，`asset` 必须在 `assets` 中且以 `.css` 结尾，`mode` 为 `dark` 或 `light` |
| `panels` | 只允许 `kind=tool`；声明式面板数组，详见第 6 节 |

### 2.3 `settings_schema`

`settings_schema` 是宿主渲染的持久标量设置，不是任意 JSON：

- 每项只允许：`key`、`type`、`title`、`description`、`required`、`default`、`enum`、`minimum`、`maximum`、`format`、`placeholder`
- `key` 匹配 `^[a-z][a-z0-9_-]{0,119}$`，且禁止包含 `api_key`、`apikey`、`token`、`password`、`secret`、`credential` 等凭据形片段
- `type` 只能是 `string`、`integer`、`number`、`boolean`
- `enum` 元素必须匹配字段类型；`minimum` / `maximum` 只用于数值字段且 `minimum <= maximum`
- `string` 的 `format` 可为 `uri`、`path`、`textarea`；`placeholder` 最长 240 字符
- 键必须唯一；默认值必须匹配声明类型

凭据不能进入持久设置。需要一次性密码或 API Key 输入时，使用第 6 节的声明式面板敏感字段。

### 2.4 声明式面板字段

`frontend.panels` 的每个 panel 只允许：

```json
{
  "id": "submit",
  "title": "Submit task",
  "description": "Start one background task.",
  "action": "submit",
  "submit_label": "Submit",
  "icon": "send",
  "fields": [
    {
      "key": "command",
      "type": "string",
      "title": "Command",
      "required": true,
      "format": "textarea"
    }
  ]
}
```

约束：

- `panel.id` 和 `panel.action` 都匹配 `^[a-z][a-z0-9_-]{1,63}$`，且各自唯一
- `panel.icon` 可选；可以是内置图标名（如 `tool`、`star`、`refresh`），也可以是列在 `frontend.assets` 中且扩展名为 `.svg`、`.png`、`.webp` 的相对资产路径；未知内置名回退为 `plugin` 图标
- 字段允许 `key`、`type`、`title`、`description`、`required`、`default`、`enum`、`minimum`、`maximum`、`format`、`placeholder`、`sensitive`、`visible_if`
- 字段 `key` 匹配 `^[a-z][a-z0-9_-]{0,119}$`；字段类型与设置相同，为四种标量
- 字段 `format` 可为 `uri`、`path`、`textarea`、`password`
- `sensitive: true` 只允许 `type: "string"` + `format: "password"`，不能有 `default`，且不能进入持久设置
- `visible_if` 支持 `key`、`equals`、`one_of`、`not_empty`、`all`、`any`
- 每个 manifest panel 必须恰好由插件注册一个同名 `register_ui_action`，否则加载失败

---

## 3. 权限声明与加载确认

`permissions` 用于在加载插件前向用户展示能力声明并请求确认。常见 action 约定包括：

```text
shell, network, fs.read, fs.write, env, http,
connector.read, connector.write, event.subscribe
```

当前实现的事实边界：

- `PluginManager.load(plugin_id, grant_permissions=...)` 检查 manifest 中声明的每条 permission 是否已经在注册记录中授予；缺失且 `grant_permissions=false` 时拒绝加载
- 授予结果保存在 `<plugin home>/registry.json` 的 `permissions_granted` 中
- **没有运行时能力沙箱**：插件是宿主进程内 Python 代码；加载后宿主不会按 `scope` 拦截网络、文件、环境变量或连接器访问。`permissions` 是显式加载确认和审计元数据，不是安全隔离边界
- 只加载可信的本地插件代码；`teardown()` 可以释放插件资源，但不能假设宿主会代替插件做权限检查

---

## 4. `AngelusPlugin` 与 `PluginRuntime`

`kind: "tool"` 的入口模块必须暴露模块级变量 `angelus_plugin`。对象需要提供 `setup(runtime)`，`teardown()` 可选（缺省视为空操作）。

```python
from angelus.modules.plugin_module import (
    PluginRuntime,
    PluginToolCategory,
    PluginToolContribution,
    PluginToolDefinition,
)
from llmfetcher import Tool, ToolParameter, ToolSchema


class AsyncTaskPlugin:
    def setup(self, runtime: PluginRuntime) -> None:
        self._runtime = runtime
        runtime.register_tool_provider(PluginToolContribution(
            provider=AsyncTaskProvider(runtime),
            categories=(PluginToolCategory(
                "tasks", "Async tasks", "Background task submission and status.",
            ),),
            definitions=(
                PluginToolDefinition(
                    "submit_task", "tasks", "Submit task",
                    "Submit one background task.", frozenset({"coordinator", "worker"}),
                ),
                PluginToolDefinition(
                    "task_status", "tasks", "Task status",
                    "Read one background task status.", frozenset({"coordinator", "worker"}),
                ),
            ),
        ))

    def teardown(self) -> None:
        return None


angelus_plugin = AsyncTaskPlugin()
```

`PluginRuntime` 当前字段和方法：

```python
runtime.plugin             # 当前 PluginManifest
runtime.settings           # tuple[PluginSettingValue, ...]
runtime.state_path         # str，插件私有可写目录
runtime.contributions      # list[PluginToolContribution]
runtime.context_contributions  # list[PluginContextContribution]
runtime.ui_actions         # list[PluginUiActionRegistration]

runtime.setting(key, default=None) -> str | int | float | bool | None
runtime.register_tool_provider(contribution: PluginToolContribution) -> None
runtime.register_context_provider(contribution: PluginContextContribution) -> None
runtime.register_ui_action(action_id: str, handler: Callable) -> None
```

加载生命周期：

1. 发现阶段只校验 manifest，不导入代码
2. `register` 只写入注册表，不执行代码
3. `load` 确认权限后，按模块命名空间加载 `<entry>.py`，取得 `angelus_plugin` 并调用 `setup(runtime)`
4. setup 成功返回后，Tool provider、Context provider、UI action 才一次性发布；setup 抛异常时插件加载失败并清理临时注册
5. `unload` 移除贡献并调用 `teardown()`；`teardown()` 应当幂等，异常会被宿主捕获

`runtime.state_path` 指向 `<plugin home>/data/<plugin id>`，适合保存任务数据库、临时文件和日志。它不在插件源码目录内。

当前 `PluginRuntime` **没有** `name`、`logger`、`state_dir`、`register_tool`、`register_route`、`register_hook` 或 `register_connector`。旧文档中的这些名字不应继续使用。

---

## 5. 工具 schema 与执行契约

### 5.1 Contribution 类型

```python
PluginToolCategory(
    id: str,
    title: str,
    description: str,
)

PluginToolDefinition(
    id: str,
    category_id: str,
    title: str,
    description: str,
    roles: frozenset[str],
)

PluginToolContribution(
    provider: PluginToolProvider,
    categories: tuple[PluginToolCategory, ...],
    definitions: tuple[PluginToolDefinition, ...],
)
```

`provider` 必须实现：

```python
def materialize(
    self,
    session_id: str,
    policy: ToolPolicy,
    role: str,
) -> list[Tool]:
    ...
```

宿主会为每个贡献创建 provider ID，并对声明的 Tool 加命名空间：

```text
category: plugin.<manifest.name>.<category.id>
tool:     plugin.<manifest.name>.<definition.id>
```

工具过滤规则：

- `materialize` 返回的每个 `Tool.name` 必须以 `plugin.<manifest.name>.` 开头
- 工具必须出现在 contribution 的 `definitions` 中，且其 category 必须已声明
- `roles` 包含当前 Agent 角色
- `ToolPolicy` 必须同时授予该插件 category 和具体 tool；否则该工具不会暴露给 Agent

### 5.2 `Tool` / `ToolSchema` / `ToolParameter`

当前参数声明使用 `llmfetcher` 的紧凑模型：

```python
ToolParameter(
    name: str,
    type: str = "string",
    description: str = "",
    required: bool = True,
    enum: list[str] | None = None,
    default: JsonValue = None,
)

ToolSchema(
    type: str = "object",
    properties: list[ToolParameter] = [],
    raw_schema: dict | None = None,
)

Tool(
    name: str,
    description: str,
    schemas: ToolSchema,
    handler: Callable[..., object],
)
```

`type` 支持 JSON Schema 基本类型：

```text
string, integer, number, boolean, array, object, null
```

示例：

```python
Tool(
    name="plugin.async-task.submit_task",
    description="Submit one asynchronous task.",
    schemas=ToolSchema(properties=[
        ToolParameter(
            name="command",
            type="string",
            description="Task command or prompt to execute.",
            required=True,
        ),
        ToolParameter(
            name="timeout_seconds",
            type="integer",
            description="Optional timeout in seconds.",
            required=False,
            default=300,
        ),
    ]),
    handler=self._submit_task,
)
```

`ToolSchema.to_dict()` 会把 `ToolParameter` 列表转换为 JSON Schema。若设置
`raw_schema`，原始 JSON Schema 会优先使用，可保留嵌套 object、array 元素约束和
`additionalProperties` 等外部协议约束。

模型调用前宿主会校验：

- 参数必须是 JSON object
- `required` 字段不能缺失
- 参数类型必须匹配 `type`
- 值必须位于 `enum` 中
- 普通 `ToolParameter` schema 默认拒绝未声明的多余字段；`raw_schema` 只有在显式 `additionalProperties: false` 时才拒绝多余字段

注意：`ToolParameter.default` 是提供给模型的 schema 元数据，当前执行器不会自动把默认值注入 Python handler。handler 应自己声明 Python 默认参数，例如：

```python
def _submit_task(self, command: str, timeout_seconds: int = 300) -> str:
    ...
```

### 5.3 返回值与异步限制

当前 `ToolExecutor` 同步调用 handler：

```python
handler(**arguments)
```

它不会 `await` 协程。虽然 `Tool.handler` 的类型别名允许任意 callable，当前实现不能直接使用
`async def` 作为工具 handler；`async def` 会返回 coroutine 对象而不是执行结果。

工具返回值会经过 `str(raw_result)` 进入 Agent 上下文：

- 返回 `str` 最稳定；推荐插件内部 `json.dumps(...)` 返回 JSON 文本
- 返回 `dict` 会以 Python 字典字符串形式出现在上下文中
- 返回包含 `{"ok": false, ...}` 的字典会被宿主判为失败结果

因此异步任务插件应采用以下模式：

1. `submit_task` 同步创建后台线程或线程池任务，立即返回 `task_id` 和状态 `queued/running`
2. `task_status` 读取插件私有状态（例如 `<state_path>/tasks.sqlite3`）并返回 JSON 文本
3. 在 `teardown()` 中通知后台任务停止；不要让线程在插件卸载后继续写状态

---

## 6. Context、设置与声明式面板

### 6.1 Context provider

```python
PluginContextContribution(
    provider: PluginContextProvider,
    roles: frozenset[str] = frozenset({"coordinator", "worker"}),
)
```

provider 实现：

```python
def materialize_context(
    self,
    session_id: str,
    role: str,
    agent_name: str,
) -> list[ContextProvider]:
    ...
```

宿主在构建 Agent 上下文时调用，返回的必须是 `llmfetcher.context_handlers.ContextProvider` 实例。

### 6.2 设置读取

插件在 `setup()` 中通过：

```python
value = runtime.setting("max_workers", 2)
```

读取用户保存的非敏感标量设置。设置保存在插件注册表中；保存设置不会热重载 Python 插件，新值在下一次插件加载的 `setup()` 中生效。

### 6.3 声明式面板 action

manifest 声明的每个 panel 都必须在 setup 中注册对应 action：

```python
def submit_action(request: PluginUiActionRequest) -> PluginUiActionResult:
    command = request.value("command", "")
    return PluginUiActionResult("Task submitted", f"command={command}", "success")


runtime.register_ui_action("submit", submit_action)
```

规则：

- `action_id` 集合必须与 manifest panels 的 `action` 集合完全一致，不能缺失、重复或多出
- handler 只接收宿主已校验的 `PluginUiActionRequest`
- 返回必须是 `PluginUiActionResult`，字段为 `title`、`content`、`tone`（`info` / `success` / `error`）
- 返回值只作为纯文本展示，不能注入 HTML/DOM
- panel 的字段值是一次性的，不会进入插件设置；`sensitive` 字段只在本次请求内存中存在

---

## 7. 前端资源与 `window.Angelus`

当前端加载已启用且已加载的插件时：

- 只探测白名单中的 `plugin.js` 和 `plugin.css`
- CSS 主题包只加载其声明的 CSS，不执行 `plugin.js`
- 静态文件仅通过 `GET /plugins/<name>/static/<asset>` 提供；未加载插件、非白名单文件、路径穿越均返回 404
- 面板图标资产同样来自白名单静态路由；自定义 SVG/PNG/WebP 以 `<img>` 渲染，不执行 SVG 脚本

插件脚本可使用 `window.Angelus`：

```javascript
window.Angelus.registerPanel(pluginName, { id, title, icon, render });
window.Angelus.registerCommand(pluginName, { id, description, handler });
window.Angelus.registerSettings(pluginName, { title, description });
```

`registerPanel` 的 `icon` 可省略，取值规则与 `frontend.panels[].icon` 相同：内置图标名或插件白名单内的 `.svg` / `.png` / `.webp` 资产路径；资产加载失败时回退为内置 `plugin` 图标。只有当前已加载的插件名允许注册；面板 DOM id 会自动加插件命名空间。manifest 的 `frontend.panels` 是宿主渲染的声明式面板，和 `plugin.js` 通过 `window.Angelus.registerPanel` 注册的自定义面板是两套入口。

---

## 8. HTTP 端点与目录

### 8.1 REST 端点

```text
GET  /api/plugins
→ 仅返回当前 active 的插件状态

GET  /api/plugins/status
→ 返回发现、注册、inactive、active、error 的全部插件状态

POST /api/plugins/rescan
→ 重新读取插件目录中的 manifest；返回 {"discovered": N}。
   当前只刷新发现结果，不自动加载或卸载已运行的插件

POST /api/plugins/discovered/{name}/register
→ body: {"confirm": true}；只登记已发现包，不执行代码

POST /api/plugins/{id}/load
→ body: {"confirm": true, "grant_permissions": false}
→ 加载插件代码；存在未授予权限且 grant_permissions=false 时拒绝

POST /api/plugins/{id}/unload
→ body: {"confirm": true}；卸载贡献并调用 teardown，保留包与设置

GET  /api/plugins/{id}/settings
→ 返回 settings、settings_schema、panels

PUT  /api/plugins/{id}/settings
→ 校验并保存非敏感标量设置

POST /api/plugins/{id}/panels/{panel_id}/invoke
→ body 仅包含该 panel 声明的字段；返回 {title, content, tone}

GET  /plugins/{name}/static/{asset:path}
→ 返回 active 插件 manifest 白名单中的静态文件
```

当前没有 `/plugins/<name>/api/*` 动态插件路由挂载点，也没有 `PATCH /api/plugins/{id}` 或
`ANGELUS_PLUGIN_AUTORELOAD` 自动重扫循环。

### 8.2 目录与持久化

插件 home 目录默认是 `<state_root>/plugins`，可由 `ANGELUS_PLUGIN_DIR` 覆盖：

```text
<plugin home>/
├── package/<name>/       # 受控插件包目录（只扫描这里）
├── data/<plugin id>/     # PluginRuntime.state_path，插件私有可写目录
└── registry.json         # 注册记录、权限授予和设置，schema_version=1
```

同时发现仓库开发目录 `<cwd>/plugins/`（可通过 `ANGELUS_BUNDLED_PLUGIN_ROOT` 或
`ANGELUS_DISABLE_DEVELOPMENT_PLUGINS=1` 调整/关闭）。管理目录和开发目录都只扫描各自根目录下的
直接子目录，不跟随符号链接。

启动时 `PluginManager.restore_enabled()` 只尝试恢复注册表中 `enabled=true` 且权限已授予的插件；
恢复失败不会阻止 Angelus 启动，插件保持可发现/未激活状态。

---

## 9. `api_version` 版本策略

- `manifest.api_version` 当前只接受 `"1"`
- 同一主版本内的增量变更只能新增可选 manifest 字段或新增声明式能力
- 移除字段、改变 `PluginRuntime` 方法签名、改变 Tool schema 语义或扩大必填字段属于破坏性变更，需要提升 `api_version`
- 加载器对不支持的 `api_version` 拒绝加载并给出错误
- `registry.json` 当前使用 `schema_version: 1`；注册表格式变化同样需要显式版本策略

当前插件代码运行在宿主 Python 进程内。子进程隔离和运行时权限沙箱属于后续架构变更，不在当前 v1 契约内。
