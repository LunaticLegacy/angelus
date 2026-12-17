# frontend/static/ — Browser Runtime INDEX

| File / directory | Responsibility |
|---|---|
| `app-loader.js` | Retryable browser entry that imports the composition root after transient static-request failures. |
| `app.js` | Main workbench state/controller: selected Session, history, settings, Session-run control, image composer wiring and Session-console inspector calls. |
| `app.css` | Workbench visual layout, dialogs, session controls and responsive styling. |
| `plugins.js` | Loads active plugin assets and renders manifest-declared, host-owned Inspector panels with validated action submissions. |
| `components/` | DOM, session list, chat transcript, task-plan, trace, Notes, and External Agent Hub rendering helpers. |
| `controllers/` | Feature coordination for Session, Connector, Chat stream, Run SSE, Agent state, Inspector, Plugin, MCP, Settings and Workspace state. |
| `state/` | Pure workspace-navigation selectors and constants shared by the state owner and views. |
| `runtime/` | Browser transport boundary and domain API clients for sessions, projects/pins, connectors, settings, Inspector, Run, Plugin, and MCP. |
| `vendor/` | Pinned browser ESM copies of Marked and DOMPurify, including upstream licenses. |
| `api.js` | Low-level JSON transport used by `runtime/backend-bridge.js`; domain calls belong in `runtime/*-api.js`. |

`ui/shell.js` owns Inspector collapse on Escape only when no dialog owned the
keydown, no component consumed it and no navigation panel is open; an open
navigation panel consumes Escape first. Modal ownership is captured before child
handlers run, so closing a floating dialog preserves the Inspector behind it.
Composer popovers consume Escape locally and yield to open dialogs; the slash
palette already consumes its keyboard events.

## Phase-1 Controller Route Map

| Intent | `app.js` operation | API |
|---|---|---|
| List/select/create/delete session | `loadWorkspaces`, `switchSession`, `createAndSwitchSession` | `/api/sessions` |
| Project groups, pins and Session move | `selectProject`, `toggleProject`, `toggleNavigationPin`, `reorderNavigationPins`, `deleteProject`, `openMoveSessionDialog` | `/api/projects`, `/api/navigation/pins`, `PATCH /api/sessions/{id}/project` |
| Read transcript | `loadHistory`, `loadOlderMessages` | `/api/sessions/{id}/messages` |
| Connector workspace | `loadConnectors`, `createConnectorWorkspace` callbacks, `selectConnector` | `/api/connectors`, `/api/sessions/{id}/preferences` |
| Remote model suggestions | `createModelPicker`, `fetchModels` | `POST /api/connectors/models` |
| Explicit model probe | Connector workspace `onTest`, `testConnector` | `POST /api/connectors/test` |
| Profile reads/writes | `restoreSettings`, `persistSettings` | `/api/settings/run-profile`, `/api/sessions/{id}/run-profile` |
| Start/stop | `start`, stop controls | `/api/runs` (`target_agent` for concrete selection) |
| Attach/send image | `createImageComposer` upload, `beginSend` | `/api/sessions/{id}/attachments/images`, `/api/runs` |
| Inspector graph/plan/trace/usage/context | `loadGraph`, `loadPlan`, `loadTrace`, `loadUsage`, context dialog | `/api/sessions/{id}/…` |

Graph removal uses the mounted contracts: Agent removal uses the path identity
route, while connection removal sends its typed source/target JSON body.
The permissions panel exposes only the registered Session-console tools; both
its category and individual Tool switches control actual model tool schemas.

`workspaceController.refresh()` reloads canonical Sessions, Projects and pins after
mutations before membership validation; otherwise a successful POST appears as an
“unknown session”. Project groups, pinned navigation and the move-session dialog
render from the same workspace snapshot, and a move PATCHes the Session project
before re-reading canonical state.
Its graph and lifecycle SSE cursors are event counts maintained separately from
the journal byte offset used by Trace pagination. Lifecycle SSE feeds model
deltas directly into chat/Trace; graph SSE remains topology-only.
On an SSE reconnect error, it checks the Session run state and closes the
browser stream once the attempt is terminal.
The MCP console is live against the mounted managed-MCP routes. It edits only
public server metadata, write-only credentials and Session bindings; SDK
transports remain backend-owned.
Plugin discovery errors are terminal in the browser lifecycle UI: an invalid
manifest can be inspected but is never offered a registration or load action.
Plugin settings are manifest-declared user parameters. The mounted editor
renders typed scalar controls, bounded choices, numeric ranges, URI fields,
path hints, and multi-line text areas before the API persists them.
Active tool plugins may also declare transient `frontend.panels`; `plugins.js`
renders their fields and submit buttons inside the Inspector, posts only
declared values to the active plugin action endpoint, and displays textual
results without accepting plugin-supplied HTML.
The Agent settings form persists reply `max_tokens` and the independent
`compaction_output_max_tokens` separately; the latter controls only context
summary responses and is applied when the next Agent lifecycle is materialized.
It also persists the 1–3600 second provider request timeout used by future
coordinator, worker, preview, compaction, and retrieval model calls.
Image drafts live in `components/image-composer.js`, isolated per Session and uploaded as raw bytes; only
`attachment_id` references are sent with a run, and the chat renderer shows durable image URLs (no inline
bytes). While a run is active the composer accepts text steering only and explicitly keeps (never drops)
image drafts for a later run. Agent Markdown is parsed and sanitized only by `components/markdown-renderer.js`;
the active `components/chat-view.js` uses it for both restored and streamed
Agent output. The legacy modular entry and inspector files were removed after migration;
the active entry is `app.js` and the active transcript renderer is `components/chat-view.js`.

## Connector and locale responsibilities

| Source | Owned behavior |
|---|---|
| [components/connector-workspace.js](components/connector-workspace.js) | Left list and right editor, independent draft and Session binding, unsaved transitions, model probe/save/delete/apply actions. |
| [components/model-picker.js](components/model-picker.js) | Visible/filterable candidates; selecting does not search or collapse the candidate list. Failed discovery preserves manual model input. |
| [runtime/connector-api.js](runtime/connector-api.js) | Backend CRUD/discovery/probe calls; no direct browser requests to model providers. |
| [controllers/connector-controller.js](controllers/connector-controller.js) | Load choices, ignore superseded responses, preserve explicit temporary selection. Workspace writes use callbacks in app.js rather than controller create/save auto-binding. |
| [components/composer-scope.js](components/composer-scope.js) | Session connector chip/loading state, localized connector/tool controls and popovers. |
| [components/connector-select.js](components/connector-select.js) | Localized hidden select projection retained as an app wiring contract. |
| [controllers/session-controller.js](controllers/session-controller.js) | Renders the Session/project tree from workspace state, active-session searchable Agent navigation, move action wiring and translated empty states. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js) | Canonical Sessions/Projects/pins snapshot; selection, active group, expanded groups, pins, project deletion and Session move orchestration. |
| [state/workspace-model.js](state/workspace-model.js) | Pure workspace group keys, default project selection, active-group reconciliation and Session move availability. |
| [runtime/navigation-api.js](runtime/navigation-api.js) | Project catalog and navigation pin REST calls. |
| [components/navigation-panel.js](components/navigation-panel.js) | Shared temporary Pinned/Projects/Sessions/Agent panel over canonical workspace state; owns search/scope/scroll retention, focus return and disabled Agent reason. |
| [ui/shell.js](ui/shell.js) | Collapsed-sidebar persistence, toggle icon/label, rail tooltip and panel-first Escape handling around Inspector navigation. |
| [ui/icons.js](ui/icons.js) | Stroke-icon registry and idempotent hydration; setIcon swaps stateful glyphs including a root host. |
| [i18n.js](i18n.js), [locales/en.json](locales/en.json), [locales/zh-CN.json](locales/zh-CN.json) | Shared locale instance, static/runtime translations and connector/model feedback. |

Session preferences are restored before refreshing connectors. The editor draft is
not inference configuration; run submission carries the explicitly selected
connector ID. app-loader.js and template asset versions invalidate stale UI entries.
The model list URL override applies to the current editor only, without metadata persistence.
The collapsed sidebar is a 56px rail; `#navigation-panel` opens beside it as a
temporary overlay without reflowing `main.main-panel`. Panel search, session
scope and scroll positions stay in the component; Esc closes the panel before
the Inspector and restores focus to the rail trigger. At widths up to 700px the
rail becomes horizontal and the panel becomes a near-full-width sheet.

Usage IR v2 is deferred. The Agent graph panel is implemented as described below.

## Agent execution-graph workspace

| Source | Owned behavior |
|---|---|
| [components/agent-workspace.js](components/agent-workspace.js) | Session-bound configuration drafts, forms, change summaries, optimistic save, unsaved transitions, polling and read-only execution history. |
| [components/agent-graph-view.js](components/agent-graph-view.js) | Pure DAG/delegation rendering, node/edge selection and search focus; no transport or scheduler state. |
| [runtime/inspector-api.js](runtime/inspector-api.js) | `saveWorkflow` with If-Match, `getExecutionGraph` with execution-only projection, and `getExecutionAttempts`. |

The Inspector's old six-button/prompt editor is removed; `open-agent-workspace`
opens the modal. Configuration has a base revision and independent draft; edits
do not call the old single-mutation APIs. Save failures preserve the draft.
Missing/default and explicit-empty Router settings remain distinct.
The read-only execution view does not expose historical context as current data.
Keyboard selection and Delete target graph objects only; new unsaved workers
cannot open a current-context inspector. Closing stops the two-second refresh.

The dedicated panel is implemented; user acceptance is tracked in TASK.md.
Cache IR v2 is deferred; current correction is confined to Anthropic usage normalization.

## Context request reader

`components/context-reader.js` owns the searchable request directory, selected
message/tool body, explicit refresh, update notice and reading positions. It
consumes existing preview JSON through app callbacks; no provider or persistence
access lives in the component. Request parameters, complete JSON and durable
metadata are auxiliary disclosures; persisted timeline IDs are never treated as
request-message indexes. app.js defaults to Context, remembers the selected tab,
invalidates stale responses and marks lifecycle updates without replacing text.
Dialog close events queued before a reopen cannot reset the new reader.

Context tab text is rehydrated from each button's tab ID when selected, so a
cached positional translator cannot relabel the panels. The raw-request disclosure
includes full JSON copy, Clipboard API plus an in-dialog selection fallback and
success/failure feedback; copying and refreshing are mutually exclusive.

## Execution call reader

`components/call-reader.js` owns the selected execution, kind/search filters,
newest-first call list, selected input/output/tools/details pane and reading
positions. `runtime/inspector-api.js.getCalls` accepts executionId/limit options;
app.js pairs this with the existing durable execution list. The current/latest
entry follows backend selection; explicit historical choices remain pinned.
Statistics cover all recorded calls in the selected execution; the list-window
limit and capped/missing content are surfaced. Internal records do not invent
input/output. Config uses that execution's recorded summaries, not the live tool
registry. Lifecycle updates invite refresh without replacing reading content.
Locale, errors/retry, reset/close/reopen and superseded responses are handled by
the component. The former primary/internal parallel tables are no longer mounted.

All-Agent history renders each assistant using message.agent, including older-page
render paths, instead of labelling every reply coordinator. Overview is bounded
to 20 entries per Agent; single-Agent history retains the 200-entry reader.

Graph-node pressed styling retains its translate(-50%,-50%) anchor; the global
button :active transform cannot move it. agent-graph-view defers DOM replacement
while a primary pointer presses a node/edge and flushes after native click has
had a chance to select; a newer selection render supersedes queued data. Views
expose destroy() to clean window listeners/frames when the workspace shell resets.
This is selection feedback, not node dragging or a timed hold recognizer.

Agent identity uses components/agent-identity.js across selector, sidebar and graph.
Execution role is independent of creation origin; only explicit reporting facts
create sidebar hierarchy. Dependency edges never imply a Subagent or creator.
Task/report metadata and Mapper/Router scope are visible in execution details.


Trace v1: call-reader fetches lightweight lists then selected details, and copies complete historical requests.
runtime/trace-stream-reader.js reconciles live UTF-8 ranges with durable prefixes; resets reject stale Session replies.
Trace reverse pagination now passes before seq. No provider SDK or SQLite access is present in UI.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [api.js](api.js#L2) | `_fetch` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: fetch. |
| [api.js](api.js#L13) | `apiJson` | `url: unknown` | `unknown` | Perform the browser runtime operation: api json. |
| [api.js](api.js#L17) | `apiPost` | `url: unknown, body: unknown` | `unknown` | Perform the browser runtime operation: api post. |
| [api.js](api.js#L25) | `apiPut` | `url: unknown, body: unknown` | `unknown` | Perform the browser runtime operation: api put. |
| [api.js](api.js#L33) | `apiPatch` | `url: unknown, body: unknown` | `unknown` | Perform the browser runtime operation: api patch. |
| [api.js](api.js#L41) | `apiDelete` | `url: unknown, body: unknown` | `unknown` | Perform the browser runtime operation: api delete. |
| [app-loader.js](app-loader.js#L11) | `delay` | `milliseconds: unknown` | `unknown` | Perform the browser runtime operation: delay. |
| [app-loader.js](app-loader.js#L15) | `showBootFailure` | `error: unknown` | `unknown` | Perform the browser runtime operation: show boot failure. |
| [app-loader.js](app-loader.js#L26) | `isModuleLoadFailure` | `error: unknown` | `unknown` | Perform the browser runtime operation: is module load failure. |
| [app.js](app.js#L54) | `applyTheme` | `theme: unknown` | `unknown` | Perform the browser runtime operation: apply theme. |
| [app.js](app.js#L67) | `initTheme` | `None` | `unknown` | Perform the browser runtime operation: init theme. |
| [app.js](app.js#L144) | `value` | `id: unknown` | `unknown` | Perform the browser runtime operation: value. |
| [app.js](app.js#L146) | `config` | `None` | `unknown` | Perform the browser runtime operation: config. |
| [app.js](app.js#L162) | `persistedFields` | `ids: unknown` | `unknown` | Perform the browser runtime operation: persisted fields. |
| [app.js](app.js#L166) | `profileSettings` | `overrides: unknown` | `unknown` | Perform the browser runtime operation: profile settings. |
| [app.js](app.js#L191) | `profileUrl` | `None` | `unknown` | Perform the browser runtime operation: profile url. |
| [app.js](app.js#L192) | `saveSessionConnectorPreference` | `id: unknown, target: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save session connector preference. |
| [app.js](app.js#L196) | `applyProfile` | `profile: unknown` | `unknown` | Perform the browser runtime operation: apply profile. |
| [app.js](app.js#L197) | `persistSettings` | `overrides: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist settings. |
| [app.js](app.js#L198) | `restoreSettings` | `None` | `Promise<unknown>` | Perform the browser runtime operation: restore settings. |
| [app.js](app.js#L211) | `loadToolRegistry` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load tool registry. |
| [app.js](app.js#L223) | `renderToolPermissions` | `policy: unknown` | `unknown` | Perform the browser runtime operation: render tool permissions. |
| [app.js](app.js#L255) | `applyToolPermission` | `options: object` | `Promise<unknown>` | Perform the browser runtime operation: apply tool permission. |
| [app.js](app.js#L264) | `setStatus` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set status. |
| [app.js](app.js#L265) | `providerLabel` | `provider: unknown` | `unknown` | Perform the browser runtime operation: provider label. |
| [app.js](app.js#L266) | `updateProviderHint` | `None` | `unknown` | Perform the browser runtime operation: update provider hint. |
| [app.js](app.js#L267) | `applyProviderPreset` | `None` | `unknown` | Perform the browser runtime operation: apply provider preset. |
| [app.js](app.js#L268) | `updateModelSummary` | `None` | `unknown` | Perform the browser runtime operation: update model summary. |
| [app.js](app.js#L270) | `selectedMemorySessions` | `None` | `unknown` | Perform the browser runtime operation: selected memory sessions. |
| [app.js](app.js#L272) | `renderMemorySessionPicker` | `None` | `unknown` | Perform the browser runtime operation: render memory session picker. |
| [app.js](app.js#L421) | `liveTools` | `data: unknown` | `unknown` | Perform the browser runtime operation: live tools. |
| [app.js](app.js#L423) | `appendMessage` | `role: unknown, content: unknown, reasoning: unknown, tools: unknown, agentName: unknown, usage: unknown, modelDurationMs: unknown, roundDurationMs: unknown, timestamp: unknown` | `unknown` | Perform the browser runtime operation: append message. |
| [app.js](app.js#L424) | `renderStreamDelta` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: render stream delta. |
| [app.js](app.js#L425) | `renderStreamTool` | `agent: unknown, data: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: render stream tool. |
| [app.js](app.js#L426) | `discardStream` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: discard stream. |
| [app.js](app.js#L427) | `settleStream` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: settle stream. |
| [app.js](app.js#L428) | `discardAgentStreams` | `agent: unknown` | `unknown` | Perform the browser runtime operation: discard agent streams. |
| [app.js](app.js#L430) | `appendRunErrorBlock` | `title: unknown, message: unknown, rawContent: unknown` | `unknown` | Perform the browser runtime operation: append run error block. |
| [app.js](app.js#L432) | `upsertSteering` | `record: unknown` | `unknown` | Perform the browser runtime operation: upsert steering. |
| [app.js](app.js#L435) | `messageForChat` | `message: unknown` | `unknown` | Perform the browser runtime operation: message for chat. |
| [app.js](app.js#L445) | `renderMessagesInto` | `messages: unknown, assistantLabel: unknown` | `unknown` | Perform the browser runtime operation: render messages into. |
| [app.js](app.js#L447) | `ensureLoadMoreMessagesButton` | `None` | `unknown` | Perform the browser runtime operation: ensure load more messages button. |
| [app.js](app.js#L449) | `setScrollToBottomVisible` | `following: unknown` | `unknown` | Perform the browser runtime operation: set scroll to bottom visible. |
| [app.js](app.js#L450) | `setMessageHistoryButton` | `hasMore: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: set message history button. |
| [app.js](app.js#L451) | `loadAllAgentBehavior` | `snapshot: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load all agent behavior. |
| [app.js](app.js#L472) | `trace` | `title: unknown, message: unknown, data: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: trace. |
| [app.js](app.js#L473) | `tracePayload` | `event: unknown, position: unknown` | `unknown` | Perform the browser runtime operation: trace payload. |
| [app.js](app.js#L475) | `openMcpApproval` | `event: unknown` | `unknown` | Perform the browser runtime operation: open mcp approval. |
| [app.js](app.js#L477) | `answerMcpApproval` | `None` | `Promise<unknown>` | Perform the browser runtime operation: answer mcp approval. |
| [app.js](app.js#L478) | `updateHeaderMetrics` | `data: unknown` | `unknown` | Perform the browser runtime operation: update header metrics. |
| [app.js](app.js#L479) | `setRunning` | `running: unknown` | `unknown` | Perform the browser runtime operation: set running. |
| [app.js](app.js#L483) | `setSteerStatus` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set steer status. |
| [app.js](app.js#L484) | `sendSteer` | `message: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send steer. |
| [app.js](app.js#L486) | `setWorkspaceIndicator` | `id: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: set workspace indicator. |
| [app.js](app.js#L487) | `loadWorkspaces` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load workspaces. |
| [app.js](app.js#L504) | `applySelectedSession` | `value: unknown` | `unknown` | Perform the browser runtime operation: apply selected session. |
| [app.js](app.js#L513) | `selectProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: select project. |
| [app.js](app.js#L519) | `toggleProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: toggle project. |
| [app.js](app.js#L523) | `toggleNavigationPin` | `targetType: unknown, targetId: unknown, pinned: unknown` | `Promise<unknown>` | Perform the browser runtime operation: toggle navigation pin. |
| [app.js](app.js#L532) | `reorderNavigationPins` | `items: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reorder navigation pins. |
| [app.js](app.js#L541) | `deleteProject` | `projectId: unknown, projectName: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete project. |
| [app.js](app.js#L553) | `openProjectNotes` | `None` | `unknown` | Perform the browser runtime operation: open project notes. |
| [app.js](app.js#L557) | `filterRecentSessions` | `query: unknown` | `unknown` | Perform the browser runtime operation: filter recent sessions. |
| [app.js](app.js#L585) | `markConnectorDirty` | `None` | `unknown` | Perform the browser runtime operation: mark connector dirty. |
| [app.js](app.js#L587) | `selectConnector` | `id: unknown, {persist: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select connector. |
| [app.js](app.js#L593) | `loadConnectors` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load connectors. |
| [app.js](app.js#L600) | `connectorPayload` | `name: unknown` | `unknown` | Perform the browser runtime operation: connector payload. |
| [app.js](app.js#L602) | `openSettings` | `section: unknown` | `unknown` | Perform the browser runtime operation: open settings. |
| [app.js](app.js#L603) | `openConnectorDialog` | `None` | `unknown` | Perform the browser runtime operation: open connector dialog. |
| [app.js](app.js#L604) | `openAgentProfile` | `targetSessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open agent profile. |
| [app.js](app.js#L605) | `showSettingsSection` | `section: unknown` | `unknown` | Perform the browser runtime operation: show settings section. |
| [app.js](app.js#L606) | `setPluginFeedback` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set plugin feedback. |
| [app.js](app.js#L607) | `pluginStateLabel` | `state: unknown` | `unknown` | Perform the browser runtime operation: plugin state label. |
| [app.js](app.js#L608) | `pluginSettingsRegistration` | `name: unknown` | `unknown` | Perform the browser runtime operation: plugin settings registration. |
| [app.js](app.js#L609) | `pluginKey` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin key. |
| [app.js](app.js#L610) | `renderPluginStatusList` | `None` | `unknown` | Perform the browser runtime operation: render plugin status list. |
| [app.js](app.js#L611) | `loadPluginStatuses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plugin statuses. |
| [app.js](app.js#L612) | `pluginPermissionLabel` | `permission: unknown` | `unknown` | Perform the browser runtime operation: plugin permission label. |
| [app.js](app.js#L613) | `pluginPermissionsNote` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin permissions note. |
| [app.js](app.js#L614) | `pluginLifecycleControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin lifecycle controls. |
| [app.js](app.js#L615) | `bindPluginLifecycleControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: bind plugin lifecycle controls. |
| [app.js](app.js#L616) | `pluginThemeControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin theme controls. |
| [app.js](app.js#L617) | `renderPluginSettingsFields` | `schema: unknown, settings: unknown` | `unknown` | Perform the browser runtime operation: render plugin settings fields. |
| [app.js](app.js#L618) | `bindPluginTheme` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: bind plugin theme. |
| [app.js](app.js#L619) | `renderPluginDetail` | `plugin: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: render plugin detail. |
| [app.js](app.js#L620) | `selectPluginSettings` | `key: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select plugin settings. |
| [app.js](app.js#L621) | `savePluginSettings` | `event: unknown, plugin: unknown, schema: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save plugin settings. |
| [app.js](app.js#L643) | `confirmPluginLifecycle` | `plugin: unknown, action: unknown, missing: unknown` | `unknown` | Perform the browser runtime operation: confirm plugin lifecycle. |
| [app.js](app.js#L653) | `changePluginLifecycle` | `plugin: unknown, action: unknown` | `Promise<unknown>` | Perform the browser runtime operation: change plugin lifecycle. |
| [app.js](app.js#L667) | `setMcpFeedback` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set mcp feedback. |
| [app.js](app.js#L669) | `mcpKeyValues` | `id: unknown` | `unknown` | Perform the browser runtime operation: mcp key values. |
| [app.js](app.js#L671) | `updateMcpTransportFields` | `None` | `unknown` | Perform the browser runtime operation: update mcp transport fields. |
| [app.js](app.js#L673) | `resetMcpForm` | `None` | `unknown` | Perform the browser runtime operation: reset mcp form. |
| [app.js](app.js#L675) | `selectMcpServer` | `serverId: unknown` | `unknown` | Perform the browser runtime operation: select mcp server. |
| [app.js](app.js#L677) | `loadMcpConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load mcp console. |
| [app.js](app.js#L679) | `mcpBindingPayload` | `serverId: unknown` | `unknown` | Perform the browser runtime operation: mcp binding payload. |
| [app.js](app.js#L681) | `saveMcpServer` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save mcp server. |
| [app.js](app.js#L682) | `sessionApi` | `path: unknown, selectedSession: unknown` | `unknown` | Perform the browser runtime operation: session api. |
| [app.js](app.js#L683) | `planUrl` | `None` | `unknown` | Perform the browser runtime operation: plan url. |
| [app.js](app.js#L684) | `graphUrl` | `None` | `unknown` | Perform the browser runtime operation: graph url. |
| [app.js](app.js#L685) | `graphEventsUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: graph events url. |
| [app.js](app.js#L686) | `lifecycleEventsUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: lifecycle events url. |
| [app.js](app.js#L687) | `workflowUrl` | `None` | `unknown` | Perform the browser runtime operation: workflow url. |
| [app.js](app.js#L688) | `agentStateView` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: agent state view. |
| [app.js](app.js#L689) | `agentRunState` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: agent run state. |
| [app.js](app.js#L690) | `agentNode` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: agent node. |
| [app.js](app.js#L691) | `updateStopAvailability` | `None` | `unknown` | Perform the browser runtime operation: update stop availability. |
| [app.js](app.js#L692) | `acknowledgeAgent` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: acknowledge agent. |
| [app.js](app.js#L693) | `agentCard` | `agent: unknown, selected: unknown, view: unknown, title: unknown` | `unknown` | Perform the browser runtime operation: agent card. |
| [app.js](app.js#L698) | `renderAgentSelector` | `agents: unknown` | `unknown` | Perform the browser runtime operation: render agent selector. |
| [app.js](app.js#L733) | `filterAgentNavigation` | `None` | `unknown` | Perform the browser runtime operation: filter agent navigation. |
| [app.js](app.js#L755) | `contextNodeTone` | `type: unknown` | `unknown` | Perform the browser runtime operation: context node tone. |
| [app.js](app.js#L757) | `renderContextGraphDetail` | `graph: unknown, nodeId: unknown` | `unknown` | Perform the browser runtime operation: render context graph detail. |
| [app.js](app.js#L768) | `contextGraphForceLayout` | `nodes: unknown, edges: unknown, width: unknown, height: unknown` | `unknown` | Perform the browser runtime operation: context graph force layout. |
| [app.js](app.js#L793) | `renderContextGraph` | `payload: unknown` | `unknown` | Perform the browser runtime operation: render context graph. |
| [app.js](app.js#L825) | `contextDialogChrome` | `tab: unknown` | `unknown` | Perform the browser runtime operation: context dialog chrome. |
| [app.js](app.js#L844) | `selectContextDialogTab` | `tab: unknown` | `unknown` | Perform the browser runtime operation: select context dialog tab. |
| [app.js](app.js#L866) | `decodePromptText` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode prompt text. |
| [app.js](app.js#L868) | `readablePromptValue` | `value: unknown, indent: unknown` | `unknown` | Perform the browser runtime operation: readable prompt value. |
| [app.js](app.js#L878) | `loadContextPrompt` | `None` | `unknown` | Perform the browser runtime operation: load context prompt. |
| [app.js](app.js#L880) | `renderCompactionInput` | `payload: unknown` | `unknown` | Perform the browser runtime operation: render compaction input. |
| [app.js](app.js#L889) | `loadCompactionInput` | `agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load compaction input. |
| [app.js](app.js#L902) | `loadCalls` | `None` | `unknown` | Perform the browser runtime operation: load calls. |
| [app.js](app.js#L903) | `refreshOpenContextCalls` | `None` | `unknown` | Perform the browser runtime operation: refresh open context calls. |
| [app.js](app.js#L907) | `loadContextGraph` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: load context graph. |
| [app.js](app.js#L913) | `refreshOpenContextGraph` | `None` | `unknown` | Perform the browser runtime operation: refresh open context graph. |
| [app.js](app.js#L931) | `ensureContextDialogTab` | `tab: unknown` | `unknown` | Perform the browser runtime operation: ensure context dialog tab. |
| [app.js](app.js#L940) | `openAgentContextInspector` | `agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open agent context inspector. |
| [app.js](app.js#L951) | `hasSelectedSession` | `None` | `unknown` | Perform the browser runtime operation: has selected session. |
| [app.js](app.js#L952) | `renderInspectorEmpty` | `message: unknown` | `unknown` | Perform the browser runtime operation: render inspector empty. |
| [app.js](app.js#L953) | `loadAgents` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load agents. |
| [app.js](app.js#L964) | `selectAgent` | `agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select agent. |
| [app.js](app.js#L966) | `loadGraph` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load graph. |
| [app.js](app.js#L968) | `traceUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: trace url. |
| [app.js](app.js#L970) | `isTraceVisible` | `event: unknown` | `unknown` | Perform the browser runtime operation: is trace visible. |
| [app.js](app.js#L976) | `loadTrace` | `reset: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load trace. |
| [app.js](app.js#L977) | `agentContextStats` | `agent: unknown` | `unknown` | Perform the browser runtime operation: agent context stats. |
| [app.js](app.js#L1000) | `renderAgentTopology` | `agents: unknown, graph: unknown` | `unknown` | Perform the browser runtime operation: render agent topology. |
| [app.js](app.js#L1015) | `loadInspectorAgents` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load inspector agents. |
| [app.js](app.js#L1017) | `loadGraphEditInfo` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load graph edit info. |
| [app.js](app.js#L1024) | `usageCells` | `usage: unknown, run: unknown` | `unknown` | Perform the browser runtime operation: usage cells. |
| [app.js](app.js#L1025) | `value` | `key: unknown` | `unknown` | Perform the browser runtime operation: value. |
| [app.js](app.js#L1034) | `loadUsage` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load usage. |
| [app.js](app.js#L1035) | `selectInspectorPanel` | `panel: unknown, refresh: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: select inspector panel. |
| [app.js](app.js#L1036) | `initInspectorTabs` | `None` | `unknown` | Perform the browser runtime operation: init inspector tabs. |
| [app.js](app.js#L1038) | `refreshActiveInspector` | `None` | `unknown` | Perform the browser runtime operation: refresh active inspector. |
| [app.js](app.js#L1043) | `knownPlanAgents` | `None` | `unknown` | Perform the browser runtime operation: known plan agents. |
| [app.js](app.js#L1044) | `renderPlanAgentPicker` | `None` | `unknown` | Perform the browser runtime operation: render plan agent picker. |
| [app.js](app.js#L1045) | `loadPlan` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plan. |
| [app.js](app.js#L1047) | `loadHistory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load history. |
| [app.js](app.js#L1082) | `loadOlderMessages` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load older messages. |
| [app.js](app.js#L1116) | `rehydrateSelectedView` | `options: object` | `Promise<unknown>` | Perform the browser runtime operation: rehydrate selected view. |
| [app.js](app.js#L1117) | `switchSession` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: switch session. |
| [app.js](app.js#L1166) | `start` | `message: unknown, images: unknown, targetSession: unknown, files: unknown` | `Promise<unknown>` | Perform the browser runtime operation: start. |
| [app.js](app.js#L1195) | `clearCompactStatus` | `None` | `unknown` | Perform the browser runtime operation: clear compact status. |
| [app.js](app.js#L1196) | `scheduleCompactionRender` | `key: unknown` | `unknown` | Perform the browser runtime operation: schedule compaction render. |
| [app.js](app.js#L1204) | `compactCardEvent` | `event: unknown, manual: unknown` | `unknown` | Perform the browser runtime operation: compact card event. |
| [app.js](app.js#L1226) | `debounce` | `fn: unknown, wait: unknown, { maxWait: unknown` | `unknown` | Perform the browser runtime operation: debounce. |
| [app.js](app.js#L1247) | `pushTraceEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: push trace event. |
| [app.js](app.js#L1252) | `indexTraceEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: index trace event. |
| [app.js](app.js#L1258) | `rebuildTraceEventIndex` | `None` | `unknown` | Perform the browser runtime operation: rebuild trace event index. |
| [app.js](app.js#L1269) | `handleEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle event. |
| [app.js](app.js#L1304) | `finish` | `None` | `unknown` | Perform the browser runtime operation: finish. |
| [app.js](app.js#L1306) | `showSlashHelp` | `None` | `unknown` | Perform the browser runtime operation: show slash help. |
| [app.js](app.js#L1319) | `sessionByName` | `name: unknown` | `unknown` | Perform the browser runtime operation: session by name. |
| [app.js](app.js#L1320) | `switchSessionByName` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: switch session by name. |
| [app.js](app.js#L1321) | `deleteSessionByName` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete session by name. |
| [app.js](app.js#L1324) | `openSessionWorkspace` | `targetId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open session workspace. |
| [app.js](app.js#L1332) | `deleteSession` | `targetId: unknown, name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete session. |
| [app.js](app.js#L1333) | `runStop` | `None` | `Promise<unknown>` | Perform the browser runtime operation: run stop. |
| [app.js](app.js#L1334) | `runForceStop` | `None` | `Promise<unknown>` | Perform the browser runtime operation: run force stop. |
| [app.js](app.js#L1336) | `runCompact` | `agent: unknown` | `Promise<unknown>` | Perform the browser runtime operation: run compact. |
| [app.js](app.js#L1350) | `handleCompactStage` | `record: unknown, startedSession: unknown, requestedAgent: unknown` | `unknown` | Perform the browser runtime operation: handle compact stage. |
| [app.js](app.js#L1384) | `dispatchSlashCommand` | `parsed: unknown` | `unknown` | Perform the browser runtime operation: dispatch slash command. |
| [app.js](app.js#L1392) | `resizeComposer` | `None` | `unknown` | Perform the browser runtime operation: resize composer. |
| [app.js](app.js#L1393) | `applyRunGraphEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: apply run graph event. |
| [app.js](app.js#L1394) | `handleRunGraphEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle run graph event. |
| [app.js](app.js#L1395) | `connectRunGraphEvents` | `None` | `unknown` | Perform the browser runtime operation: connect run graph events. |
| [app.js](app.js#L1396) | `connectLifecycleEvents` | `None` | `unknown` | Perform the browser runtime operation: connect lifecycle events. |
| [app.js](app.js#L1397) | `restoreRunState` | `None` | `Promise<unknown>` | Perform the browser runtime operation: restore run state. |
| [app.js](app.js#L1409) | `loadContextOrder` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load context order. |
| [app.js](app.js#L1437) | `contextOrderFailure` | `message: unknown` | `unknown` | Perform the browser runtime operation: context order failure. |
| [app.js](app.js#L1445) | `persistContextOrder` | `priorities: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist context order. |
| [app.js](app.js#L1468) | `saveContextOrder` | `rows: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save context order. |
| [app.js](app.js#L1475) | `reorderContextBlocks` | `from: unknown, to: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reorder context blocks. |
| [app.js](app.js#L1499) | `resetContextOrder` | `None` | `Promise<unknown>` | Perform the browser runtime operation: reset context order. |
| [app.js](app.js#L1525) | `confirmConnectorLeave` | `None` | `unknown` | Perform the browser runtime operation: confirm connector leave. |
| [app.js](app.js#L1531) | `save` | `None` | `unknown` | Perform the browser runtime operation: save. |
| [app.js](app.js#L1533) | `cleanup` | `None` | `unknown` | Perform the browser runtime operation: cleanup. |
| [app.js](app.js#L1570) | `closeConnectorSettings` | `None` | `Promise<unknown>` | Perform the browser runtime operation: close connector settings. |
| [app.js](app.js#L1623) | `pickWorkspaceDirectory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: pick workspace directory. |
| [app.js](app.js#L1624) | `createAndSwitchSession` | `name: unknown, projectPath: unknown, projectId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create and switch session. |
| [app.js](app.js#L1642) | `populateNewSessionProjects` | `None` | `unknown` | Perform the browser runtime operation: populate new session projects. |
| [app.js](app.js#L1699) | `moveSessionGroupLabel` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: move session group label. |
| [app.js](app.js#L1703) | `updateMoveSessionSubmit` | `None` | `unknown` | Perform the browser runtime operation: update move session submit. |
| [app.js](app.js#L1710) | `openMoveSessionDialog` | `targetSessionId: unknown, sessionName: unknown` | `unknown` | Perform the browser runtime operation: open move session dialog. |
| [app.js](app.js#L1793) | `loadProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load providers. |
| [app.js](app.js#L1795) | `contextHandlerLabel` | `spec: unknown` | `unknown` | Perform the browser runtime operation: context handler label. |
| [app.js](app.js#L1796) | `contextSettingValue` | `handlerId: unknown, key: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: context setting value. |
| [app.js](app.js#L1797) | `renderContextHandlerSettings` | `spec: unknown` | `unknown` | Perform the browser runtime operation: render context handler settings. |
| [app.js](app.js#L1808) | `collectContextSettings` | `None` | `unknown` | Perform the browser runtime operation: collect context settings. |
| [app.js](app.js#L1817) | `renderContextHandlerOptions` | `None` | `unknown` | Perform the browser runtime operation: render context handler options. |
| [app.js](app.js#L1819) | `loadContextHandlers` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load context handlers. |
| [app.js](app.js#L1839) | `initializeConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: initialize console. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L6) | `createAgentGraphView` | `options: object` | `unknown` | Perform the browser runtime operation: create agent graph view. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L13) | `release` | `None` | `unknown` | Perform the browser runtime operation: release. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L22) | `render` | `options: object` | `unknown` | Perform the browser runtime operation: render. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L70) | `place` | `node: unknown, depth: unknown` | `unknown` | Perform the browser runtime operation: place. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L83) | `pick` | `None` | `unknown` | Perform the browser runtime operation: pick. |
| [components/agent-graph-view.js](components/agent-graph-view.js#L105) | `focusNode` | `id: unknown` | `unknown` | Perform the browser runtime operation: focus node. |
| [components/agent-identity.js](components/agent-identity.js#L3) | `agentIdentity` | `agent: unknown, edges: unknown` | `unknown` | Perform the browser runtime operation: agent identity. |
| [components/agent-task-history.js](components/agent-task-history.js#L4) | `createAgentTaskHistory` | `None` | `unknown` | Perform the browser runtime operation: create agent task history. |
| [components/agent-task-history.js](components/agent-task-history.js#L9) | `element` | `parent: unknown, tag: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: element. |
| [components/agent-task-history.js](components/agent-task-history.js#L10) | `render` | `options: object` | `unknown` | Perform the browser runtime operation: render. |
| [components/agent-task-history.js](components/agent-task-history.js#L19) | `paint` | `None` | `unknown` | Perform the browser runtime operation: paint. |
| [components/agent-task-history.js](components/agent-task-history.js#L42) | `load` | `append: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [components/agent-task-history.js](components/agent-task-history.js#L56) | `detail` | `None` | `Promise<unknown>` | Perform the browser runtime operation: detail. |
| [components/agent-workspace.js](components/agent-workspace.js#L8) | `a` | `key: unknown, variables: unknown` | `unknown` | Perform the browser runtime operation: a. |
| [components/agent-workspace.js](components/agent-workspace.js#L10) | `createAgentWorkspace` | `options: object` | `unknown` | Perform the browser runtime operation: create agent workspace. |
| [components/agent-workspace.js](components/agent-workspace.js#L17) | `dirty` | `None` | `unknown` | Perform the browser runtime operation: dirty. |
| [components/agent-workspace.js](components/agent-workspace.js#L18) | `editable` | `None` | `unknown` | Perform the browser runtime operation: editable. |
| [components/agent-workspace.js](components/agent-workspace.js#L19) | `runtime` | `None` | `unknown` | Perform the browser runtime operation: runtime. |
| [components/agent-workspace.js](components/agent-workspace.js#L20) | `setFeedback` | `text: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: set feedback. |
| [components/agent-workspace.js](components/agent-workspace.js#L21) | `shell` | `None` | `unknown` | Perform the browser runtime operation: shell. |
| [components/agent-workspace.js](components/agent-workspace.js#L38) | `changes` | `None` | `unknown` | Perform the browser runtime operation: changes. |
| [components/agent-workspace.js](components/agent-workspace.js#L55) | `chrome` | `None` | `unknown` | Perform the browser runtime operation: chrome. |
| [components/agent-workspace.js](components/agent-workspace.js#L73) | `renderGraph` | `None` | `unknown` | Perform the browser runtime operation: render graph. |
| [components/agent-workspace.js](components/agent-workspace.js#L78) | `renderSearch` | `None` | `unknown` | Perform the browser runtime operation: render search. |
| [components/agent-workspace.js](components/agent-workspace.js#L83) | `el` | `tag: unknown, text: unknown, parent: unknown` | `unknown` | Perform the browser runtime operation: el. |
| [components/agent-workspace.js](components/agent-workspace.js#L84) | `makeButton` | `text: unknown, callback: unknown, parent: unknown` | `unknown` | Perform the browser runtime operation: make button. |
| [components/agent-workspace.js](components/agent-workspace.js#L85) | `label` | `text: unknown, control: unknown, parent: unknown` | `unknown` | Perform the browser runtime operation: label. |
| [components/agent-workspace.js](components/agent-workspace.js#L86) | `input` | `value: unknown, area: unknown` | `unknown` | Perform the browser runtime operation: input. |
| [components/agent-workspace.js](components/agent-workspace.js#L87) | `select` | `options: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: select. |
| [components/agent-workspace.js](components/agent-workspace.js#L88) | `nodes` | `None` | `unknown` | Perform the browser runtime operation: nodes. |
| [components/agent-workspace.js](components/agent-workspace.js#L89) | `touch` | `None` | `unknown` | Perform the browser runtime operation: touch. |
| [components/agent-workspace.js](components/agent-workspace.js#L90) | `failure` | `error: unknown` | `unknown` | Perform the browser runtime operation: failure. |
| [components/agent-workspace.js](components/agent-workspace.js#L91) | `renderDetail` | `None` | `unknown` | Perform the browser runtime operation: render detail. |
| [components/agent-workspace.js](components/agent-workspace.js#L172) | `commitCreating` | `None` | `unknown` | Perform the browser runtime operation: commit creating. |
| [components/agent-workspace.js](components/agent-workspace.js#L176) | `commitConnecting` | `None` | `unknown` | Perform the browser runtime operation: commit connecting. |
| [components/agent-workspace.js](components/agent-workspace.js#L182) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/agent-workspace.js](components/agent-workspace.js#L183) | `loadSession` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load session. |
| [components/agent-workspace.js](components/agent-workspace.js#L193) | `paintAttempts` | `None` | `unknown` | Perform the browser runtime operation: paint attempts. |
| [components/agent-workspace.js](components/agent-workspace.js#L197) | `loadRuntime` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load runtime. |
| [components/agent-workspace.js](components/agent-workspace.js#L202) | `poll` | `None` | `Promise<unknown>` | Perform the browser runtime operation: poll. |
| [components/agent-workspace.js](components/agent-workspace.js#L212) | `save` | `None` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [components/agent-workspace.js](components/agent-workspace.js#L223) | `askLeave` | `None` | `unknown` | Perform the browser runtime operation: ask leave. |
| [components/agent-workspace.js](components/agent-workspace.js#L228) | `transition` | `action: unknown` | `Promise<unknown>` | Perform the browser runtime operation: transition. |
| [components/agent-workspace.js](components/agent-workspace.js#L229) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [components/agent-workspace.js](components/agent-workspace.js#L230) | `requestClose` | `None` | `Promise<unknown>` | Perform the browser runtime operation: request close. |
| [components/agent-workspace.js](components/agent-workspace.js#L231) | `switchMode` | `next: unknown` | `Promise<unknown>` | Perform the browser runtime operation: switch mode. |
| [components/agent-workspace.js](components/agent-workspace.js#L232) | `open` | `None` | `Promise<unknown>` | Perform the browser runtime operation: open. |
| [components/call-reader.js](components/call-reader.js#L4) | `l` | `key: unknown, values: unknown` | `unknown` | Perform the browser runtime operation: l. |
| [components/call-reader.js](components/call-reader.js#L8) | `timestamp` | `value: unknown` | `unknown` | Perform the browser runtime operation: timestamp. |
| [components/call-reader.js](components/call-reader.js#L11) | `duration` | `record: unknown` | `unknown` | Perform the browser runtime operation: duration. |
| [components/call-reader.js](components/call-reader.js#L15) | `title` | `record: unknown` | `unknown` | Perform the browser runtime operation: title. |
| [components/call-reader.js](components/call-reader.js#L20) | `createCallReader` | `options: object` | `unknown` | Perform the browser runtime operation: create call reader. |
| [components/call-reader.js](components/call-reader.js#L32) | `matching` | `None` | `unknown` | Perform the browser runtime operation: matching. |
| [components/call-reader.js](components/call-reader.js#L37) | `chrome` | `None` | `unknown` | Perform the browser runtime operation: chrome. |
| [components/call-reader.js](components/call-reader.js#L53) | `renderSummary` | `None` | `unknown` | Perform the browser runtime operation: render summary. |
| [components/call-reader.js](components/call-reader.js#L60) | `renderList` | `None` | `unknown` | Perform the browser runtime operation: render list. |
| [components/call-reader.js](components/call-reader.js#L75) | `block` | `target: unknown, heading: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: block. |
| [components/call-reader.js](components/call-reader.js#L79) | `preview` | `target: unknown, heading: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: preview. |
| [components/call-reader.js](components/call-reader.js#L84) | `renderBody` | `preserve: unknown` | `unknown` | Perform the browser runtime operation: render body. |
| [components/call-reader.js](components/call-reader.js#L138) | `renderConfig` | `None` | `unknown` | Perform the browser runtime operation: render config. |
| [components/call-reader.js](components/call-reader.js#L145) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/call-reader.js](components/call-reader.js#L146) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/call-reader.js](components/call-reader.js#L157) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [components/chat-view.js](components/chat-view.js#L15) | `createChatView` | `options: object` | `unknown` | Perform the browser runtime operation: create chat view. |
| [components/chat-view.js](components/chat-view.js#L39) | `isAtLatest` | `None` | `unknown` | Perform the browser runtime operation: is at latest. |
| [components/chat-view.js](components/chat-view.js#L54) | `setFollowState` | `next: unknown` | `unknown` | Perform the browser runtime operation: set follow state. |
| [components/chat-view.js](components/chat-view.js#L68) | `updateFollowState` | `None` | `unknown` | Perform the browser runtime operation: update follow state. |
| [components/chat-view.js](components/chat-view.js#L86) | `scrollToLatestIfFollowing` | `None` | `unknown` | Perform the browser runtime operation: scroll to latest if following. |
| [components/chat-view.js](components/chat-view.js#L101) | `scrollChatTo` | `top: unknown` | `unknown` | Perform the browser runtime operation: scroll chat to. |
| [components/chat-view.js](components/chat-view.js#L113) | `followLatest` | `None` | `unknown` | Perform the browser runtime operation: follow latest. |
| [components/chat-view.js](components/chat-view.js#L124) | `isFollowing` | `None` | `unknown` | Perform the browser runtime operation: is following. |
| [components/chat-view.js](components/chat-view.js#L132) | `removeWelcome` | `None` | `unknown` | Perform the browser runtime operation: remove welcome. |
| [components/chat-view.js](components/chat-view.js#L136) | `copyResult` | `text: unknown, button: unknown` | `Promise<unknown>` | Perform the browser runtime operation: copy result. |
| [components/chat-view.js](components/chat-view.js#L153) | `legacyPythonContainerToJson` | `source: unknown` | `unknown` | Perform the browser runtime operation: legacy python container to json. |
| [components/chat-view.js](components/chat-view.js#L210) | `decodeJson` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode json. |
| [components/chat-view.js](components/chat-view.js#L244) | `decodeDisplayString` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode display string. |
| [components/chat-view.js](components/chat-view.js#L266) | `renderJson` | `value: unknown` | `unknown` | Perform the browser runtime operation: render json. |
| [components/chat-view.js](components/chat-view.js#L288) | `renderToolPayload` | `value: unknown, emptyText: unknown` | `unknown` | Perform the browser runtime operation: render tool payload. |
| [components/chat-view.js](components/chat-view.js#L296) | `formatDuration` | `durationMs: unknown` | `unknown` | Perform the browser runtime operation: format duration. |
| [components/chat-view.js](components/chat-view.js#L304) | `toolPreview` | `tool: unknown` | `unknown` | Perform the browser runtime operation: tool preview. |
| [components/chat-view.js](components/chat-view.js#L320) | `renderTools` | `tools: unknown` | `unknown` | Perform the browser runtime operation: render tools. |
| [components/chat-view.js](components/chat-view.js#L340) | `formatClock` | `timestamp: unknown` | `unknown` | Perform the browser runtime operation: format clock. |
| [components/chat-view.js](components/chat-view.js#L345) | `pad` | `value: unknown` | `unknown` | Perform the browser runtime operation: pad. |
| [components/chat-view.js](components/chat-view.js#L350) | `buildTokenStats` | `usage: unknown, modelDurationMs: unknown, timestamp: unknown, roundDurationMs: unknown` | `unknown` | Perform the browser runtime operation: build token stats. |
| [components/chat-view.js](components/chat-view.js#L352) | `n` | `value: unknown` | `unknown` | Perform the browser runtime operation: n. |
| [components/chat-view.js](components/chat-view.js#L356) | `fmt` | `value: unknown` | `unknown` | Perform the browser runtime operation: fmt. |
| [components/chat-view.js](components/chat-view.js#L397) | `buildMessage` | `message: unknown, agentName: unknown` | `unknown` | Perform the browser runtime operation: build message. |
| [components/chat-view.js](components/chat-view.js#L439) | `buildSteer` | `message: unknown` | `unknown` | Perform the browser runtime operation: build steer. |
| [components/chat-view.js](components/chat-view.js#L458) | `append` | `message: unknown, agentName: unknown` | `unknown` | Perform the browser runtime operation: append. |
| [components/chat-view.js](components/chat-view.js#L465) | `upsertCompaction` | `event: unknown` | `unknown` | Perform the browser runtime operation: upsert compaction. |
| [components/chat-view.js](components/chat-view.js#L503) | `upsertSteer` | `steering: unknown` | `unknown` | Perform the browser runtime operation: upsert steer. |
| [components/chat-view.js](components/chat-view.js#L514) | `beginStream` | `agentName: unknown` | `unknown` | Perform the browser runtime operation: begin stream. |
| [components/chat-view.js](components/chat-view.js#L526) | `updateReasoningFollow` | `None` | `unknown` | Perform the browser runtime operation: update reasoning follow. |
| [components/chat-view.js](components/chat-view.js#L530) | `afterReasoningRender` | `None` | `unknown` | Perform the browser runtime operation: after reasoning render. |
| [components/chat-view.js](components/chat-view.js#L537) | `updateTool` | `tool: unknown` | `unknown` | Perform the browser runtime operation: update tool. |
| [components/chat-view.js](components/chat-view.js#L588) | `appendError` | `title: unknown, message: unknown, rawContent: unknown` | `unknown` | Perform the browser runtime operation: append error. |
| [components/chat-view.js](components/chat-view.js#L601) | `render` | `messages: unknown, assistantLabel: unknown` | `unknown` | Perform the browser runtime operation: render. |
| [components/chat-view.js](components/chat-view.js#L607) | `applyScroll` | `None` | `unknown` | Perform the browser runtime operation: apply scroll. |
| [components/composer-add.js](components/composer-add.js#L2) | `initComposerAdd` | `options: object` | `unknown` | Perform the browser runtime operation: init composer add. |
| [components/composer-add.js](components/composer-add.js#L3) | `close` | `focus: unknown` | `unknown` | Perform the browser runtime operation: close. |
| [components/composer-scope.js](components/composer-scope.js#L22) | `summarize` | `state: unknown` | `unknown` | Perform the browser runtime operation: summarize. |
| [components/composer-scope.js](components/composer-scope.js#L34) | `connectorMarkup` | `state: unknown` | `unknown` | Perform the browser runtime operation: connector markup. |
| [components/composer-scope.js](components/composer-scope.js#L48) | `promptMarkup` | `None` | `unknown` | Perform the browser runtime operation: prompt markup. |
| [components/composer-scope.js](components/composer-scope.js#L58) | `cardMarkup` | `state: unknown` | `unknown` | Perform the browser runtime operation: card markup. |
| [components/composer-scope.js](components/composer-scope.js#L87) | `charactersText` | `row: unknown` | `unknown` | Perform the browser runtime operation: characters text. |
| [components/composer-scope.js](components/composer-scope.js#L94) | `orderBadges` | `row: unknown` | `unknown` | Perform the browser runtime operation: order badges. |
| [components/composer-scope.js](components/composer-scope.js#L110) | `orderMarkup` | `order: unknown` | `unknown` | Perform the browser runtime operation: order markup. |
| [components/composer-scope.js](components/composer-scope.js#L160) | `createComposerScope` | `options: object` | `unknown` | Perform the browser runtime operation: create composer scope. |
| [components/composer-scope.js](components/composer-scope.js#L177) | `setOpen` | `target: unknown` | `unknown` | Perform the browser runtime operation: set open. |
| [components/composer-scope.js](components/composer-scope.js#L192) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/connector-select.js](components/connector-select.js#L3) | `renderConnectorSelect` | `select: unknown, connectors: unknown, selectedId: unknown` | `unknown` | Perform the browser runtime operation: render connector select. |
| [components/connector-workspace.js](components/connector-workspace.js#L4) | `createConnectorWorkspace` | `options: object` | `unknown` | Perform the browser runtime operation: create connector workspace. |
| [components/connector-workspace.js](components/connector-workspace.js#L16) | `draft` | `None` | `unknown` | Perform the browser runtime operation: draft. |
| [components/connector-workspace.js](components/connector-workspace.js#L17) | `dirty` | `None` | `unknown` | Perform the browser runtime operation: dirty. |
| [components/connector-workspace.js](components/connector-workspace.js#L18) | `saved` | `None` | `unknown` | Perform the browser runtime operation: saved. |
| [components/connector-workspace.js](components/connector-workspace.js#L19) | `paintEditor` | `None` | `unknown` | Perform the browser runtime operation: paint editor. |
| [components/connector-workspace.js](components/connector-workspace.js#L44) | `paintList` | `None` | `unknown` | Perform the browser runtime operation: paint list. |
| [components/connector-workspace.js](components/connector-workspace.js#L52) | `fill` | `id: unknown` | `unknown` | Perform the browser runtime operation: fill. |
| [components/connector-workspace.js](components/connector-workspace.js#L65) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/connector-workspace.js](components/connector-workspace.js#L70) | `save` | `None` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [components/connector-workspace.js](components/connector-workspace.js#L81) | `canLeave` | `None` | `Promise<unknown>` | Perform the browser runtime operation: can leave. |
| [components/connector-workspace.js](components/connector-workspace.js#L89) | `choose` | `id: unknown` | `Promise<unknown>` | Perform the browser runtime operation: choose. |
| [components/connector-workspace.js](components/connector-workspace.js#L90) | `newDraft` | `None` | `Promise<unknown>` | Perform the browser runtime operation: new draft. |
| [components/connector-workspace.js](components/connector-workspace.js#L91) | `markDirty` | `None` | `unknown` | Perform the browser runtime operation: mark dirty. |
| [components/connector-workspace.js](components/connector-workspace.js#L96) | `test` | `None` | `Promise<unknown>` | Perform the browser runtime operation: test. |
| [components/connector-workspace.js](components/connector-workspace.js#L111) | `use` | `None` | `Promise<unknown>` | Perform the browser runtime operation: use. |
| [components/connector-workspace.js](components/connector-workspace.js#L118) | `remove` | `None` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [components/context-reader.js](components/context-reader.js#L6) | `text` | `value: unknown` | `unknown` | Perform the browser runtime operation: text. |
| [components/context-reader.js](components/context-reader.js#L11) | `messageTitle` | `message: unknown` | `unknown` | Perform the browser runtime operation: message title. |
| [components/context-reader.js](components/context-reader.js#L16) | `copyText` | `value: unknown, root: unknown` | `Promise<unknown>` | Perform the browser runtime operation: copy text. |
| [components/context-reader.js](components/context-reader.js#L36) | `createContextReader` | `options: object` | `unknown` | Perform the browser runtime operation: create context reader. |
| [components/context-reader.js](components/context-reader.js#L45) | `chrome` | `None` | `unknown` | Perform the browser runtime operation: chrome. |
| [components/context-reader.js](components/context-reader.js#L53) | `buildEntries` | `None` | `unknown` | Perform the browser runtime operation: build entries. |
| [components/context-reader.js](components/context-reader.js#L65) | `renderList` | `None` | `unknown` | Perform the browser runtime operation: render list. |
| [components/context-reader.js](components/context-reader.js#L78) | `renderBody` | `preserve: unknown` | `unknown` | Perform the browser runtime operation: render body. |
| [components/context-reader.js](components/context-reader.js#L82) | `block` | `title: unknown, value: unknown` | `unknown` | Perform the browser runtime operation: block. |
| [components/context-reader.js](components/context-reader.js#L95) | `render` | `preserve: unknown` | `unknown` | Perform the browser runtime operation: render. |
| [components/context-reader.js](components/context-reader.js#L106) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/context-reader.js](components/context-reader.js#L117) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [components/dom.js](components/dom.js#L8) | `$` | `query: unknown` | `unknown` | Perform the browser runtime operation: $. |
| [components/dom.js](components/dom.js#L17) | `escapeHtml` | `text: unknown` | `unknown` | Perform the browser runtime operation: escape html. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L15) | `createExternalAgentHubView` | `dialog: unknown, root: unknown` | `unknown` | Perform the browser runtime operation: create external agent hub view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L22) | `open` | `None` | `Promise<unknown>` | Perform the browser runtime operation: open. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L28) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L33) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L46) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L65) | `agentCard` | `agent: unknown` | `unknown` | Perform the browser runtime operation: agent card. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L76) | `createView` | `None` | `unknown` | Perform the browser runtime operation: create view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L95) | `candidateSection` | `None` | `unknown` | Perform the browser runtime operation: candidate section. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L114) | `discoverLocalProcesses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: discover local processes. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L127) | `detailView` | `agent: unknown` | `unknown` | Perform the browser runtime operation: detail view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L155) | `definitionForm` | `agent: unknown, submitLabel: unknown` | `unknown` | Perform the browser runtime operation: definition form. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L198) | `readDefinition` | `form: unknown` | `unknown` | Perform the browser runtime operation: read definition. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L199) | `get` | `name: unknown` | `unknown` | Perform the browser runtime operation: get. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L208) | `mutate` | `prefix: unknown, operation: unknown` | `Promise<unknown>` | Perform the browser runtime operation: mutate. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L218) | `loadHealth` | `agentId: unknown, view: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load health. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L233) | `loadCapabilities` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load capabilities. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L244) | `loadSessions` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load sessions. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L255) | `loadContexts` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load contexts. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L271) | `previewContext` | `agentId: unknown, contextId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: preview context. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L285) | `request` | `path: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: request. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L297) | `element` | `tag: unknown, className: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: element. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L298) | `button` | `text: unknown, handler: unknown, className: unknown, title: unknown` | `unknown` | Perform the browser runtime operation: button. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L299) | `message` | `text: unknown, className: unknown` | `unknown` | Perform the browser runtime operation: message. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L300) | `heading` | `title: unknown, note: unknown` | `unknown` | Perform the browser runtime operation: heading. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L301) | `section` | `title: unknown, note: unknown, loading: unknown, className: unknown` | `unknown` | Perform the browser runtime operation: section. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L302) | `field` | `label: unknown, name: unknown, type: unknown, current: unknown, placeholder: unknown` | `unknown` | Perform the browser runtime operation: field. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L303) | `adapterLabel` | `kind: unknown` | `unknown` | Perform the browser runtime operation: adapter label. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L304) | `defaultDefinition` | `None` | `unknown` | Perform the browser runtime operation: default definition. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L305) | `definitionFromCandidate` | `candidate: unknown` | `unknown` | Perform the browser runtime operation: definition from candidate. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L306) | `setBusy` | `text: unknown` | `unknown` | Perform the browser runtime operation: set busy. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L307) | `renderError` | `container: unknown, error: unknown` | `unknown` | Perform the browser runtime operation: render error. |
| [components/file-composer.js](components/file-composer.js#L2) | `createFileComposer` | `options: object` | `unknown` | Perform the browser runtime operation: create file composer. |
| [components/file-composer.js](components/file-composer.js#L4) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/file-composer.js](components/file-composer.js#L10) | `addFiles` | `items: unknown` | `unknown` | Perform the browser runtime operation: add files. |
| [components/image-composer.js](components/image-composer.js#L2) | `attachmentImageUrl` | `sessionId: unknown, image: unknown` | `unknown` | Perform the browser runtime operation: attachment image url. |
| [components/image-composer.js](components/image-composer.js#L7) | `createImageComposer` | `options: object` | `unknown` | Perform the browser runtime operation: create image composer. |
| [components/image-composer.js](components/image-composer.js#L15) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/image-composer.js](components/image-composer.js#L30) | `addFiles` | `files: unknown` | `Promise<unknown>` | Perform the browser runtime operation: add files. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L28) | `isAllowedLink` | `href: unknown` | `unknown` | Perform the browser runtime operation: is allowed link. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L45) | `renderMarkdown` | `source: unknown` | `unknown` | Perform the browser runtime operation: render markdown. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L63) | `renderMarkdownInto` | `target: unknown, source: unknown` | `unknown` | Perform the browser runtime operation: render markdown into. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L85) | `createMarkdownStream` | `target: unknown, afterRender: unknown` | `unknown` | Perform the browser runtime operation: create markdown stream. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L89) | `flush` | `None` | `unknown` | Perform the browser runtime operation: flush. |
| [components/model-picker.js](components/model-picker.js#L3) | `createModelPicker` | `options: object` | `unknown` | Perform the browser runtime operation: create model picker. |
| [components/model-picker.js](components/model-picker.js#L11) | `fingerprint` | `None` | `unknown` | Perform the browser runtime operation: fingerprint. |
| [components/model-picker.js](components/model-picker.js#L12) | `renderModels` | `None` | `unknown` | Perform the browser runtime operation: render models. |
| [components/model-picker.js](components/model-picker.js#L49) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/model-picker.js](components/model-picker.js#L56) | `invalidate` | `None` | `unknown` | Perform the browser runtime operation: invalidate. |
| [components/model-picker.js](components/model-picker.js#L57) | `load` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [components/navigation-panel.js](components/navigation-panel.js#L14) | `viewTitle` | `view: unknown` | `unknown` | Perform the browser runtime operation: view title. |
| [components/navigation-panel.js](components/navigation-panel.js#L23) | `searchPlaceholder` | `view: unknown` | `unknown` | Perform the browser runtime operation: search placeholder. |
| [components/navigation-panel.js](components/navigation-panel.js#L32) | `emptyMarkup` | `message: unknown` | `unknown` | Perform the browser runtime operation: empty markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L36) | `localized` | `key: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: localized. |
| [components/navigation-panel.js](components/navigation-panel.js#L41) | `createNavigationPanel` | `options: object` | `unknown` | Perform the browser runtime operation: create navigation panel. |
| [components/navigation-panel.js](components/navigation-panel.js#L65) | `railButtons` | `None` | `unknown` | Perform the browser runtime operation: rail buttons. |
| [components/navigation-panel.js](components/navigation-panel.js#L69) | `groupName` | `snapshot: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: group name. |
| [components/navigation-panel.js](components/navigation-panel.js#L74) | `projectGroups` | `snapshot: unknown` | `unknown` | Perform the browser runtime operation: project groups. |
| [components/navigation-panel.js](components/navigation-panel.js#L98) | `optionMarkup` | `options: object` | `unknown` | Perform the browser runtime operation: option markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L104) | `pinnedMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: pinned markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L143) | `projectsMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: projects markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L167) | `sessionsMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: sessions markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L172) | `matches` | `session: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: matches. |
| [components/navigation-panel.js](components/navigation-panel.js#L211) | `agentMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: agent markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L220) | `roleOf` | `agent: unknown` | `unknown` | Perform the browser runtime operation: role of. |
| [components/navigation-panel.js](components/navigation-panel.js#L223) | `matches` | `agent: unknown` | `unknown` | Perform the browser runtime operation: matches. |
| [components/navigation-panel.js](components/navigation-panel.js#L230) | `option` | `agent: unknown` | `unknown` | Perform the browser runtime operation: option. |
| [components/navigation-panel.js](components/navigation-panel.js#L249) | `syncRail` | `snapshot: unknown` | `unknown` | Perform the browser runtime operation: sync rail. |
| [components/navigation-panel.js](components/navigation-panel.js#L268) | `saveScroll` | `None` | `unknown` | Perform the browser runtime operation: save scroll. |
| [components/navigation-panel.js](components/navigation-panel.js#L276) | `renderResults` | `None` | `unknown` | Perform the browser runtime operation: render results. |
| [components/navigation-panel.js](components/navigation-panel.js#L311) | `renderShell` | `None` | `unknown` | Perform the browser runtime operation: render shell. |
| [components/navigation-panel.js](components/navigation-panel.js#L340) | `open` | `view: unknown, trigger: unknown` | `unknown` | Perform the browser runtime operation: open. |
| [components/navigation-panel.js](components/navigation-panel.js#L367) | `close` | `options: object` | `unknown` | Perform the browser runtime operation: close. |
| [components/navigation-panel.js](components/navigation-panel.js#L387) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/navigation-panel.js](components/navigation-panel.js#L397) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [components/note-index-settings.js](components/note-index-settings.js#L4) | `initNoteIndexSettings` | `readSession: unknown, readAgent: unknown` | `unknown` | Perform the browser runtime operation: init note index settings. |
| [components/note-index-settings.js](components/note-index-settings.js#L9) | `json` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: json. |
| [components/note-index-settings.js](components/note-index-settings.js#L10) | `policyUrl` | `id: unknown` | `unknown` | Perform the browser runtime operation: policy url. |
| [components/note-index-settings.js](components/note-index-settings.js#L14) | `refresh` | `next: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/notes-view.js](components/notes-view.js#L4) | `jsonRequest` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: json request. |
| [components/notes-view.js](components/notes-view.js#L11) | `draft` | `scope: unknown` | `unknown` | Perform the browser runtime operation: draft. |
| [components/notes-view.js](components/notes-view.js#L12) | `formatDate` | `value: unknown` | `unknown` | Perform the browser runtime operation: format date. |
| [components/notes-view.js](components/notes-view.js#L15) | `createNotesView` | `root: unknown` | `unknown` | Perform the browser runtime operation: create notes view. |
| [components/notes-view.js](components/notes-view.js#L31) | `updatePinState` | `None` | `unknown` | Perform the browser runtime operation: update pin state. |
| [components/notes-view.js](components/notes-view.js#L41) | `setError` | `message: unknown` | `unknown` | Perform the browser runtime operation: set error. |
| [components/notes-view.js](components/notes-view.js#L42) | `url` | `suffix: unknown` | `unknown` | Perform the browser runtime operation: url. |
| [components/notes-view.js](components/notes-view.js#L43) | `updateCount` | `None` | `unknown` | Perform the browser runtime operation: update count. |
| [components/notes-view.js](components/notes-view.js#L44) | `syncScopeTabs` | `None` | `unknown` | Perform the browser runtime operation: sync scope tabs. |
| [components/notes-view.js](components/notes-view.js#L45) | `renderList` | `None` | `unknown` | Perform the browser runtime operation: render list. |
| [components/notes-view.js](components/notes-view.js#L54) | `updatePreview` | `None` | `unknown` | Perform the browser runtime operation: update preview. |
| [components/notes-view.js](components/notes-view.js#L55) | `openEditor` | `note: unknown` | `unknown` | Perform the browser runtime operation: open editor. |
| [components/notes-view.js](components/notes-view.js#L56) | `closeEditor` | `None` | `unknown` | Perform the browser runtime operation: close editor. |
| [components/notes-view.js](components/notes-view.js#L57) | `load` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [components/notes-view.js](components/notes-view.js#L68) | `save` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [components/notes-view.js](components/notes-view.js#L77) | `remove` | `None` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [components/notes-view.js](components/notes-view.js#L85) | `setScope` | `next: unknown` | `unknown` | Perform the browser runtime operation: set scope. |
| [components/notes-view.js](components/notes-view.js#L91) | `owners` | `None` | `Promise<unknown>` | Perform the browser runtime operation: owners. |
| [components/session-list.js](components/session-list.js#L8) | `renderSessionList` | `options: object` | `unknown` | Perform the browser runtime operation: render session list. |
| [components/session-list.js](components/session-list.js#L134) | `projectMarkup` | `group: unknown, { selectedId: unknown, currentProjectId: unknown, expanded: unknown, pinnedSessionIds: unknown, pinnedProjectIds }: unknown` | `unknown` | Perform the browser runtime operation: project markup. |
| [components/session-list.js](components/session-list.js#L159) | `sessionMarkup` | `session: unknown, selectedId: unknown, group: unknown, pinned: unknown` | `unknown` | Perform the browser runtime operation: session markup. |
| [components/session-list.js](components/session-list.js#L169) | `renderPinned` | `pins: unknown, sessions: unknown, projectById: unknown, selectedId: unknown, currentProjectId: unknown` | `unknown` | Perform the browser runtime operation: render pinned. |
| [components/session-list.js](components/session-list.js#L185) | `pinnedMarkup` | `options: object` | `unknown` | Perform the browser runtime operation: pinned markup. |
| [components/session-list.js](components/session-list.js#L189) | `bindPinned` | `pinned: unknown, pins: unknown, onSelect: unknown, onSelectProject: unknown, onPin: unknown, onReorderPins: unknown` | `unknown` | Perform the browser runtime operation: bind pinned. |
| [components/slash-palette.js](components/slash-palette.js#L10) | `label` | `state: unknown, match: unknown` | `unknown` | Perform the browser runtime operation: label. |
| [components/slash-palette.js](components/slash-palette.js#L16) | `signature` | `state: unknown, matches: unknown` | `unknown` | Perform the browser runtime operation: signature. |
| [components/slash-palette.js](components/slash-palette.js#L33) | `createSlashPalette` | `options: object` | `unknown` | Perform the browser runtime operation: create slash palette. |
| [components/slash-palette.js](components/slash-palette.js#L38) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [components/slash-palette.js](components/slash-palette.js#L48) | `highlight` | `None` | `unknown` | Perform the browser runtime operation: highlight. |
| [components/slash-palette.js](components/slash-palette.js#L57) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/slash-palette.js](components/slash-palette.js#L87) | `accept` | `index: unknown` | `unknown` | Perform the browser runtime operation: accept. |
| [components/slash-palette.js](components/slash-palette.js#L106) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/slash-palette.js](components/slash-palette.js#L122) | `enterCompletes` | `None` | `unknown` | Perform the browser runtime operation: enter completes. |
| [components/slash-palette.js](components/slash-palette.js#L135) | `handleKeydown` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle keydown. |
| [components/task-plan-view.js](components/task-plan-view.js#L14) | `renderTaskPlanItem` | `task: unknown, depth: unknown` | `unknown` | Perform the browser runtime operation: render task plan item. |
| [components/trace-view.js](components/trace-view.js#L9) | `createTraceView` | `None` | `unknown` | Perform the browser runtime operation: create trace view. |
| [components/trace-view.js](components/trace-view.js#L10) | `kindFor` | `event: unknown` | `unknown` | Perform the browser runtime operation: kind for. |
| [components/trace-view.js](components/trace-view.js#L17) | `formatTime` | `timestamp: unknown` | `unknown` | Perform the browser runtime operation: format time. |
| [components/trace-view.js](components/trace-view.js#L25) | `build` | `title: unknown, message: unknown, data: unknown, kind: unknown, meta: unknown` | `unknown` | Perform the browser runtime operation: build. |
| [components/trace-view.js](components/trace-view.js#L40) | `append` | `title: unknown, message: unknown, data: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: append. |
| [components/trace-view.js](components/trace-view.js#L46) | `appendEvent` | `event: unknown, position: unknown` | `unknown` | Perform the browser runtime operation: append event. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L1) | `stateView` | `canonical: unknown, message: unknown, agentId: unknown, acknowledged: unknown` | `unknown` | Perform the browser runtime operation: state view. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L10) | `createAgentStateController` | `options: object` | `unknown` | Perform the browser runtime operation: create agent state controller. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L12) | `acknowledgedAgents` | `None` | `unknown` | Perform the browser runtime operation: acknowledged agents. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L16) | `stateLabel` | `state: unknown` | `unknown` | Perform the browser runtime operation: state label. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L20) | `stateFor` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: state for. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L40) | `runState` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: run state. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L42) | `nodeFor` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: node for. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L44) | `acknowledge` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: acknowledge. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L8) | `createConnectorController` | `options: object` | `unknown` | Perform the browser runtime operation: create connector controller. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L21) | `load` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L35) | `create` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L42) | `save` | `None` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L52) | `remove` | `None` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L2) | `createInspectorController` | `options: object` | `unknown` | Perform the browser runtime operation: create inspector controller. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L13) | `select` | `panel: unknown, refresh: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: select. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L45) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L11) | `createMcpController` | `options: object` | `unknown` | Perform the browser runtime operation: create mcp controller. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L12) | `load` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L24) | `save` | `serverId: unknown, payload: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L29) | `saveBindings` | `bindings: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save bindings. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L33) | `remove` | `serverId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L37) | `probe` | `serverId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: probe. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L10) | `createPluginController` | `options: object` | `unknown` | Perform the browser runtime operation: create plugin controller. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L22) | `loadStatuses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load statuses. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L31) | `settings` | `pluginId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: settings. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L35) | `saveSettings` | `pluginId: unknown, settings: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save settings. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L39) | `changeLifecycle` | `plugin: unknown, action: unknown` | `Promise<unknown>` | Perform the browser runtime operation: change lifecycle. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L61) | `rescan` | `None` | `Promise<unknown>` | Perform the browser runtime operation: rescan. |
| [controllers/run-controller.js](controllers/run-controller.js#L4) | `createRunController` | `options: object` | `unknown` | Perform the browser runtime operation: create run controller. |
| [controllers/run-controller.js](controllers/run-controller.js#L5) | `session` | `None` | `unknown` | Perform the browser runtime operation: session. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L2) | `createRunStreamController` | `options: object` | `unknown` | Perform the browser runtime operation: create run stream controller. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L27) | `closeGraph` | `None` | `unknown` | Perform the browser runtime operation: close graph. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L33) | `closeLifecycle` | `None` | `unknown` | Perform the browser runtime operation: close lifecycle. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L39) | `closeAll` | `None` | `unknown` | Perform the browser runtime operation: close all. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L44) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L52) | `resumeGraph` | `broken: unknown` | `unknown` | Perform the browser runtime operation: resume graph. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L65) | `resumeLifecycle` | `broken: unknown` | `unknown` | Perform the browser runtime operation: resume lifecycle. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L76) | `connectGraph` | `None` | `unknown` | Perform the browser runtime operation: connect graph. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L113) | `connectLifecycle` | `None` | `unknown` | Perform the browser runtime operation: connect lifecycle. |
| [controllers/session-controller.js](controllers/session-controller.js#L5) | `createSessionController` | `options: object` | `unknown` | Perform the browser runtime operation: create session controller. |
| [controllers/session-controller.js](controllers/session-controller.js#L15) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [controllers/session-controller.js](controllers/session-controller.js#L35) | `renderEmpty` | `None` | `unknown` | Perform the browser runtime operation: render empty. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L10) | `createSettingsController` | `options: object` | `unknown` | Perform the browser runtime operation: create settings controller. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L17) | `restore` | `None` | `Promise<unknown>` | Perform the browser runtime operation: restore. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L23) | `persist` | `overrides: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L29) | `loadTools` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load tools. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L33) | `loadContextCatalog` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load context catalog. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L39) | `loadPreferences` | `sessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load preferences. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L1) | `streamKey` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: stream key. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L6) | `createStreamController` | `options: object` | `unknown` | Perform the browser runtime operation: create stream controller. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L14) | `stateFor` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: state for. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L29) | `updateDelta` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: update delta. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L53) | `updateTool` | `agent: unknown, data: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: update tool. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L64) | `settle` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: settle. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L72) | `discard` | `agent: unknown, round: unknown` | `unknown` | Perform the browser runtime operation: discard. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L80) | `discardAgent` | `agent: unknown` | `unknown` | Perform the browser runtime operation: discard agent. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L93) | `clear` | `None` | `unknown` | Perform the browser runtime operation: clear. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L99) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L23) | `createWorkspaceController` | `None` | `unknown` | Perform the browser runtime operation: create workspace controller. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L31) | `groupExists` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: group exists. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L36) | `defaultExpandedGroups` | `None` | `unknown` | Perform the browser runtime operation: default expanded groups. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L44) | `materializeExpanded` | `None` | `unknown` | Perform the browser runtime operation: materialize expanded. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L49) | `reconcile` | `desiredSelectedId: unknown` | `unknown` | Perform the browser runtime operation: reconcile. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L70) | `refresh` | `desiredSelectedId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L85) | `selectGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: select group. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L96) | `toggleGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: toggle group. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L101) | `createProject` | `name: unknown, projectId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create project. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L112) | `deleteProject` | `projectId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete project. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L119) | `moveSession` | `sessionId: unknown, targetGroupId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: move session. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L131) | `setPin` | `targetType: unknown, targetId: unknown, pinned: unknown` | `Promise<unknown>` | Perform the browser runtime operation: set pin. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L137) | `reorderPins` | `items: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reorder pins. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L143) | `getSessions` | `None` | `unknown` | Perform the browser runtime operation: get sessions. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L145) | `getProjects` | `None` | `unknown` | Perform the browser runtime operation: get projects. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L146) | `getPins` | `None` | `unknown` | Perform the browser runtime operation: get pins. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L147) | `getSelectedSessionId` | `None` | `unknown` | Perform the browser runtime operation: get selected session id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L148) | `getActiveGroupId` | `None` | `unknown` | Perform the browser runtime operation: get active group id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L149) | `getExpandedGroups` | `None` | `unknown` | Perform the browser runtime operation: get expanded groups. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L150) | `getDefaultNewSessionProjectId` | `None` | `unknown` | Perform the browser runtime operation: get default new session project id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L151) | `isKnownGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: is known group. |
| [external-agents.js](external-agents.js#L5) | `$` | `id: unknown` | `unknown` | Perform the browser runtime operation: $. |
| [external-agents.js](external-agents.js#L8) | `request` | `path: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: request. |
| [external-agents.js](external-agents.js#L10) | `feedback` | `message: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: feedback. |
| [external-agents.js](external-agents.js#L12) | `button` | `label: unknown, handler: unknown, disabled: unknown` | `unknown` | Perform the browser runtime operation: button. |
| [external-agents.js](external-agents.js#L14) | `renderProviders` | `None` | `unknown` | Perform the browser runtime operation: render providers. |
| [external-agents.js](external-agents.js#L25) | `loadProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load providers. |
| [external-agents.js](external-agents.js#L27) | `autoDetectProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: auto detect providers. |
| [external-agents.js](external-agents.js#L29) | `selectProvider` | `providerId: unknown` | `unknown` | Perform the browser runtime operation: select provider. |
| [external-agents.js](external-agents.js#L34) | `discoverSessions` | `None` | `Promise<unknown>` | Perform the browser runtime operation: discover sessions. |
| [external-agents.js](external-agents.js#L36) | `renderSessions` | `None` | `unknown` | Perform the browser runtime operation: render sessions. |
| [external-agents.js](external-agents.js#L38) | `reviewDiscoveredSession` | `session: unknown` | `unknown` | Perform the browser runtime operation: review discovered session. |
| [external-agents.js](external-agents.js#L40) | `readTranscriptFile` | `None` | `Promise<unknown>` | Perform the browser runtime operation: read transcript file. |
| [external-agents.js](external-agents.js#L42) | `previewFileImport` | `None` | `Promise<unknown>` | Perform the browser runtime operation: preview file import. |
| [external-agents.js](external-agents.js#L44) | `renderReport` | `report: unknown` | `unknown` | Perform the browser runtime operation: render report. |
| [external-agents.js](external-agents.js#L46) | `commitImport` | `None` | `Promise<unknown>` | Perform the browser runtime operation: commit import. |
| [external-agents.js](external-agents.js#L48) | `chooseImportDirectory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: choose import directory. |
| [i18n.js](i18n.js#L12) | `normalizeLocale` | `value: unknown` | `unknown` | Perform the browser runtime operation: normalize locale. |
| [i18n.js](i18n.js#L18) | `loadMessages` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load messages. |
| [i18n.js](i18n.js#L25) | `t` | `key: unknown, variables: unknown` | `unknown` | Perform the browser runtime operation: t. |
| [i18n.js](i18n.js#L30) | `currentLocale` | `None` | `unknown` | Perform the browser runtime operation: current locale. |
| [i18n.js](i18n.js#L44) | `translateRuntime` | `text: unknown` | `unknown` | Perform the browser runtime operation: translate runtime. |
| [i18n.js](i18n.js#L52) | `initI18n` | `None` | `Promise<unknown>` | Perform the browser runtime operation: init i 18 n. |
| [i18n.js](i18n.js#L64) | `setLocale` | `next: unknown` | `Promise<unknown>` | Perform the browser runtime operation: set locale. |
| [i18n.js](i18n.js#L75) | `onLocaleChange` | `listener: unknown` | `unknown` | Perform the browser runtime operation: on locale change. |
| [i18n.js](i18n.js#L80) | `setText` | `selector: unknown, key: unknown` | `unknown` | Perform the browser runtime operation: set text. |
| [i18n.js](i18n.js#L85) | `setTexts` | `selector: unknown, keys: unknown` | `unknown` | Perform the browser runtime operation: set texts. |
| [i18n.js](i18n.js#L92) | `setAttribute` | `selector: unknown, attribute: unknown, key: unknown` | `unknown` | Perform the browser runtime operation: set attribute. |
| [i18n.js](i18n.js#L97) | `applyTranslations` | `None` | `unknown` | Perform the browser runtime operation: apply translations. |
| [i18n.js](i18n.js#L207) | `bindLocaleToggle` | `None` | `unknown` | Perform the browser runtime operation: bind locale toggle. |
| [plugins.js](plugins.js#L72) | `_warn` | `plugin: unknown, message: unknown` | `unknown` | Perform the browser runtime operation: warn. |
| [plugins.js](plugins.js#L76) | `_validName` | `name: unknown` | `unknown` | Perform the browser runtime operation: valid name. |
| [plugins.js](plugins.js#L82) | `_safeId` | `value: unknown` | `unknown` | Perform the browser runtime operation: safe id. |
| [plugins.js](plugins.js#L89) | `_assertLoaded` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: assert loaded. |
| [plugins.js](plugins.js#L98) | `_injectScript` | `src: unknown, pluginName: unknown` | `unknown` | Perform the browser runtime operation: inject script. |
| [plugins.js](plugins.js#L110) | `_injectStylesheet` | `src: unknown, pluginName: unknown` | `unknown` | Perform the browser runtime operation: inject stylesheet. |
| [plugins.js](plugins.js#L122) | `_pluginAssetUrl` | `pluginName: unknown, asset: unknown` | `unknown` | Perform the browser runtime operation: plugin asset url. |
| [plugins.js](plugins.js#L126) | `_loadPluginAssets` | `plugin: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load plugin assets. |
| [plugins.js](plugins.js#L150) | `unloadPlugin` | `pluginName: unknown` | `unknown` | Perform the browser runtime operation: unload plugin. |
| [plugins.js](plugins.js#L171) | `_panelContainers` | `None` | `unknown` | Perform the browser runtime operation: panel containers. |
| [plugins.js](plugins.js#L178) | `_fillPanel` | `body: unknown, render: unknown` | `unknown` | Perform the browser runtime operation: fill panel. |
| [plugins.js](plugins.js#L188) | `_renderPanel` | `registration: unknown` | `unknown` | Perform the browser runtime operation: render panel. |
| [plugins.js](plugins.js#L247) | `_panelFieldControl` | `field: unknown` | `unknown` | Perform the browser runtime operation: panel field control. |
| [plugins.js](plugins.js#L293) | `_panelFieldValue` | `field: unknown, control: unknown` | `unknown` | Perform the browser runtime operation: panel field value. |
| [plugins.js](plugins.js#L301) | `_registerDeclarativePanel` | `plugin: unknown, panel: unknown` | `unknown` | Perform the browser runtime operation: register declarative panel. |
| [plugins.js](plugins.js#L360) | `_bindPanelTabs` | `None` | `unknown` | Perform the browser runtime operation: bind panel tabs. |
| [plugins.js](plugins.js#L380) | `_createBridge` | `None` | `unknown` | Perform the browser runtime operation: create bridge. |
| [plugins.js](plugins.js#L500) | `loadPlugins` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plugins. |
| [plugins.js](plugins.js#L538) | `initPlugins` | `None` | `Promise<unknown>` | Perform the browser runtime operation: init plugins. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L16) | `request` | `url: unknown, options: unknown` | `unknown` | Perform the browser runtime operation: request. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L23) | `createEventStream` | `url: unknown` | `unknown` | Perform the browser runtime operation: create event stream. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L26) | `openEventStream` | `url: unknown, { onMessage: unknown, onError: unknown, onOpen }: unknown` | `unknown` | Perform the browser runtime operation: open event stream. |
| [runtime/connector-api.js](runtime/connector-api.js#L2) | `listConnectors` | `None` | `unknown` | Perform the browser runtime operation: list connectors. |
| [runtime/connector-api.js](runtime/connector-api.js#L6) | `createConnector` | `payload: unknown` | `unknown` | Perform the browser runtime operation: create connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L10) | `updateConnector` | `id: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: update connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L14) | `deleteConnector` | `id: unknown` | `unknown` | Perform the browser runtime operation: delete connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L20) | `fetchModels` | `payload: unknown` | `unknown` | Perform the browser runtime operation: fetch models. |
| [runtime/connector-api.js](runtime/connector-api.js#L25) | `testConnector` | `payload: unknown` | `unknown` | Perform the browser runtime operation: test connector. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L2) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L7) | `getAgents` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get agents. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L9) | `getGraph` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L10) | `getGraphOptional` | `sessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: get graph optional. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L17) | `getGraphInfo` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get graph info. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L18) | `getWorkflow` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get workflow. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L19) | `getPlan` | `sessionId: unknown, agent: unknown` | `unknown` | Perform the browser runtime operation: get plan. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L20) | `getTrace` | `sessionId: unknown, cursor: unknown` | `unknown` | Perform the browser runtime operation: get trace. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L21) | `getUsage` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get usage. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L22) | `getContext` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: get context. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L29) | `previewContext` | `sessionId: unknown, agentId: unknown, { message: unknown, contextHandler: unknown` | `unknown` | Perform the browser runtime operation: preview context. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L34) | `getCompactionInput` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: get compaction input. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L35) | `getCalls` | `sessionId: unknown, agentId: unknown, { executionId: unknown, limit: unknown` | `unknown` | Perform the browser runtime operation: get calls. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L40) | `getContextGraph` | `sessionId: unknown, agentId: unknown, refresh: unknown` | `unknown` | Perform the browser runtime operation: get context graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L41) | `addGraphAgent` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: add graph agent. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L42) | `connectGraphNodes` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: connect graph nodes. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L43) | `setGraphMapper` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: set graph mapper. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L44) | `setGraphRouter` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: set graph router. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L45) | `removeGraphAgent` | `sessionId: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: remove graph agent. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L46) | `disconnectGraphNodes` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: disconnect graph nodes. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L49) | `saveWorkflow` | `sessionId: unknown, workflow: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save workflow. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L67) | `getExecutionGraph` | `sessionId: unknown, executionId: unknown` | `unknown` | Perform the browser runtime operation: get execution graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L69) | `listAgentTasks` | `sessionId: unknown, agentId: unknown, executionId: unknown, before: unknown` | `unknown` | Perform the browser runtime operation: list agent tasks. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L75) | `getAgentTask` | `sessionId: unknown, agentId: unknown, taskId: unknown, executionId: unknown` | `unknown` | Perform the browser runtime operation: get agent task. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L79) | `getTraceCall` | `sessionId: unknown, callId: unknown` | `unknown` | Perform the browser runtime operation: get trace call. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L81) | `getTraceRequest` | `sessionId: unknown, attemptId: unknown` | `unknown` | Perform the browser runtime operation: get trace request. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L82) | `getTraceStreams` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get trace streams. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L83) | `getTraceStream` | `sessionId: unknown, streamId: unknown, afterByte: unknown` | `unknown` | Perform the browser runtime operation: get trace stream. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L2) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L7) | `listMcpServers` | `None` | `unknown` | Perform the browser runtime operation: list mcp servers. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L11) | `listMcpBindings` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: list mcp bindings. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L15) | `saveMcpBindings` | `sessionId: unknown, bindings: unknown` | `unknown` | Perform the browser runtime operation: save mcp bindings. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L19) | `saveMcpServer` | `id: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: save mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L23) | `deleteMcpServer` | `id: unknown` | `unknown` | Perform the browser runtime operation: delete mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L27) | `probeMcpServer` | `id: unknown` | `unknown` | Perform the browser runtime operation: probe mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L31) | `connectMcpOauth` | `id: unknown, redirectUri: unknown` | `unknown` | Perform the browser runtime operation: connect mcp oauth. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L35) | `disconnectMcpOauth` | `id: unknown` | `unknown` | Perform the browser runtime operation: disconnect mcp oauth. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L4) | `listProjects` | `None` | `unknown` | Perform the browser runtime operation: list projects. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L7) | `createProject` | `options: object` | `unknown` | Perform the browser runtime operation: create project. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L11) | `renameProject` | `projectId: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: rename project. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L15) | `archiveProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: archive project. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L19) | `unarchiveProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: unarchive project. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L23) | `deleteProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: delete project. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L27) | `updateProjectGlobalNotesAccess` | `projectId: unknown, patch: unknown` | `unknown` | Perform the browser runtime operation: update project global notes access. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L31) | `listNavigationPins` | `None` | `unknown` | Perform the browser runtime operation: list navigation pins. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L35) | `setNavigationPin` | `targetType: unknown, targetId: unknown, pinned: unknown` | `unknown` | Perform the browser runtime operation: set navigation pin. |
| [runtime/navigation-api.js](runtime/navigation-api.js#L39) | `reorderNavigationPins` | `items: unknown` | `unknown` | Perform the browser runtime operation: reorder navigation pins. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L2) | `pluginAssetAvailable` | `pluginName: unknown, asset: unknown` | `Promise<unknown>` | Perform the browser runtime operation: plugin asset available. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L11) | `listPluginStatuses` | `None` | `unknown` | Perform the browser runtime operation: list plugin statuses. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L15) | `getPluginSettings` | `pluginId: unknown` | `unknown` | Perform the browser runtime operation: get plugin settings. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L19) | `savePluginSettings` | `pluginId: unknown, settings: unknown` | `unknown` | Perform the browser runtime operation: save plugin settings. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L23) | `changePluginLifecycle` | `plugin: unknown, action: unknown, options: unknown` | `unknown` | Perform the browser runtime operation: change plugin lifecycle. |
| [runtime/plugin-api.js](runtime/plugin-api.js#L35) | `rescanPlugins` | `None` | `unknown` | Perform the browser runtime operation: rescan plugins. |
| [runtime/run-api.js](runtime/run-api.js#L2) | `getRunStatus` | `runId: unknown` | `unknown` | Perform the browser runtime operation: get run status. |
| [runtime/run-api.js](runtime/run-api.js#L4) | `startRun` | `payload: unknown` | `unknown` | Perform the browser runtime operation: start run. |
| [runtime/run-api.js](runtime/run-api.js#L5) | `controlRun` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: control run. |
| [runtime/run-api.js](runtime/run-api.js#L8) | `openCompactionStream` | `sessionId: unknown, agent: unknown` | `unknown` | Perform the browser runtime operation: open compaction stream. |
| [runtime/session-api.js](runtime/session-api.js#L2) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/session-api.js](runtime/session-api.js#L7) | `listSessions` | `None` | `unknown` | Perform the browser runtime operation: list sessions. |
| [runtime/session-api.js](runtime/session-api.js#L11) | `createSession` | `options: object` | `unknown` | Perform the browser runtime operation: create session. |
| [runtime/session-api.js](runtime/session-api.js#L17) | `moveSessionProject` | `sessionId: unknown, projectId: unknown` | `unknown` | Perform the browser runtime operation: move session project. |
| [runtime/session-api.js](runtime/session-api.js#L20) | `deleteSession` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: delete session. |
| [runtime/session-api.js](runtime/session-api.js#L33) | `uploadSessionImage` | `sessionId: unknown, file: unknown` | `unknown` | Perform the browser runtime operation: upload session image. |
| [runtime/session-api.js](runtime/session-api.js#L42) | `uploadSessionArtifact` | `sessionId: unknown, file: unknown` | `unknown` | Perform the browser runtime operation: upload session artifact. |
| [runtime/session-api.js](runtime/session-api.js#L63) | `listMessages` | `sessionId: unknown, { agent: unknown, before: unknown, limit: unknown` | `unknown` | Perform the browser runtime operation: list messages. |
| [runtime/session-api.js](runtime/session-api.js#L69) | `sessionResource` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session resource. |
| [runtime/settings-api.js](runtime/settings-api.js#L2) | `loadRunProfile` | `url: unknown` | `unknown` | Perform the browser runtime operation: load run profile. |
| [runtime/settings-api.js](runtime/settings-api.js#L6) | `saveRunProfile` | `url: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: save run profile. |
| [runtime/settings-api.js](runtime/settings-api.js#L10) | `deleteRunProfile` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: delete run profile. |
| [runtime/settings-api.js](runtime/settings-api.js#L14) | `loadSessionPreferences` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: load session preferences. |
| [runtime/settings-api.js](runtime/settings-api.js#L18) | `saveSessionPreferences` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: save session preferences. |
| [runtime/settings-api.js](runtime/settings-api.js#L22) | `loadToolRegistry` | `None` | `unknown` | Perform the browser runtime operation: load tool registry. |
| [runtime/settings-api.js](runtime/settings-api.js#L26) | `loadContextHandlers` | `None` | `unknown` | Perform the browser runtime operation: load context handlers. |
| [runtime/settings-api.js](runtime/settings-api.js#L30) | `loadProviders` | `None` | `unknown` | Perform the browser runtime operation: load providers. |
| [runtime/settings-api.js](runtime/settings-api.js#L34) | `pickWorkspaceDirectory` | `None` | `unknown` | Perform the browser runtime operation: pick workspace directory. |
| [runtime/settings-api.js](runtime/settings-api.js#L38) | `openSessionWorkspace` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: open session workspace. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L2) | `createTraceStreamReader` | `options: object` | `unknown` | Perform the browser runtime operation: create trace stream reader. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L6) | `emit` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: emit. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L16) | `drain` | `streamId: unknown` | `unknown` | Perform the browser runtime operation: drain. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L21) | `recover` | `streamId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: recover. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L38) | `receive` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: receive. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L49) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [slash.js](slash.js#L22) | `isWhitespace` | `ch: unknown` | `unknown` | Perform the browser runtime operation: is whitespace. |
| [slash.js](slash.js#L28) | `tokenize` | `input: unknown` | `unknown` | Perform the browser runtime operation: tokenize. |
| [slash.js](slash.js#L70) | `parseSlashCommand` | `line: unknown` | `unknown` | Perform the browser runtime operation: parse slash command. |
| [slash.js](slash.js#L158) | `slashAvailability` | `entry: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: slash availability. |
| [slash.js](slash.js#L181) | `slashPaletteState` | `value: unknown, caret: unknown` | `unknown` | Perform the browser runtime operation: slash palette state. |
| [slash.js](slash.js#L231) | `applySlashSuggestion` | `value: unknown, state: unknown, match: unknown` | `unknown` | Perform the browser runtime operation: apply slash suggestion. |
| [slash.test.js](slash.test.js#L73) | `byName` | `name: unknown` | `unknown` | Perform the browser runtime operation: by name. |
| [state/workspace-model.js](state/workspace-model.js#L19) | `isSessionMovable` | `session: unknown` | `unknown` | Perform the browser runtime operation: is session movable. |
| [state/workspace-model.js](state/workspace-model.js#L24) | `groupKeyForSession` | `session: unknown` | `unknown` | Perform the browser runtime operation: group key for session. |
| [state/workspace-model.js](state/workspace-model.js#L29) | `isKnownGroup` | `projects: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: is known group. |
| [state/workspace-model.js](state/workspace-model.js#L35) | `activeProjects` | `projects: unknown` | `unknown` | Perform the browser runtime operation: active projects. |
| [state/workspace-model.js](state/workspace-model.js#L40) | `defaultProjectId` | `projects: unknown` | `unknown` | Perform the browser runtime operation: default project id. |
| [state/workspace-model.js](state/workspace-model.js#L49) | `defaultNewSessionProjectId` | `projects: unknown, activeGroupId: unknown` | `unknown` | Perform the browser runtime operation: default new session project id. |
| [state/workspace-model.js](state/workspace-model.js#L62) | `reconcileActiveGroup` | `options: object` | `unknown` | Perform the browser runtime operation: reconcile active group. |
| [ui/icons.js](ui/icons.js#L54) | `icon` | `name: unknown` | `unknown` | Perform the browser runtime operation: icon. |
| [ui/icons.js](ui/icons.js#L72) | `hydrateIcons` | `root: unknown` | `unknown` | Perform the browser runtime operation: hydrate icons. |
| [ui/icons.js](ui/icons.js#L92) | `setIcon` | `host: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: set icon. |
| [ui/shell.js](ui/shell.js#L9) | `element` | `id: unknown` | `unknown` | Perform the browser runtime operation: element. |
| [ui/shell.js](ui/shell.js#L11) | `setTheme` | `theme: unknown` | `unknown` | Perform the browser runtime operation: set theme. |
| [ui/shell.js](ui/shell.js#L15) | `readTheme` | `fallback: unknown` | `unknown` | Perform the browser runtime operation: read theme. |
| [ui/shell.js](ui/shell.js#L20) | `persistTheme` | `theme: unknown` | `unknown` | Perform the browser runtime operation: persist theme. |
| [ui/shell.js](ui/shell.js#L24) | `bindInspectorNavigation` | `options: object` | `unknown` | Perform the browser runtime operation: bind inspector navigation. |
| [ui/shell.js](ui/shell.js#L28) | `activate` | `panelId: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: activate. |
| [ui/shell.js](ui/shell.js#L52) | `readStored` | `key: unknown` | `unknown` | Perform the browser runtime operation: read stored. |
| [ui/shell.js](ui/shell.js#L56) | `message` | `key: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: message. |
| [ui/shell.js](ui/shell.js#L61) | `sidebarLabel` | `collapsed: unknown` | `unknown` | Perform the browser runtime operation: sidebar label. |
| [ui/shell.js](ui/shell.js#L68) | `updateShellButton` | `button: unknown, collapsed: unknown` | `unknown` | Perform the browser runtime operation: update shell button. |
| [ui/shell.js](ui/shell.js#L85) | `refreshShellLabels` | `None` | `unknown` | Perform the browser runtime operation: refresh shell labels. |
| [ui/shell.js](ui/shell.js#L90) | `initRailTooltip` | `None` | `unknown` | Perform the browser runtime operation: init rail tooltip. |
| [ui/shell.js](ui/shell.js#L102) | `hide` | `None` | `unknown` | Perform the browser runtime operation: hide. |
| [ui/shell.js](ui/shell.js#L103) | `show` | `button: unknown` | `unknown` | Perform the browser runtime operation: show. |
| [ui/shell.js](ui/shell.js#L137) | `initShellLayout` | `None` | `unknown` | Perform the browser runtime operation: init shell layout. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| — | — | `None` | `object` | 本索引范围不直接声明类；沿 Route Map 进入下级索引。 |

<!-- END GENERATED SYMBOL MAP -->
