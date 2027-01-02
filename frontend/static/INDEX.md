# frontend/static/ — Browser Runtime INDEX

Live chat scopes tool updates by Agent, invocation and round. Tool batches
inherit ownership from their enclosing lifecycle event. Completed rounds ignore
late deltas. Tool cards and live Agent navigation coalesce updates per frame.

Workflow save refresh (2026-12-23): session-dialogs-controller, session-pane-controller,
agent-workspace, pane-manager-controller, app.js, app-loader and loader URLs advance
together (workflow-refresh-1 / pane-9 / loader-44). Saving an idle workflow reloads every
pane bound to that Session so the Agent selector, navigation panel, Inspector graph,
plan picker and graph-edit summary all follow the committed blueprint.

Composer send repair (2026-12-23): image-composer uses `pane-drafts-2`;
SessionPane, pane manager, app and loader URLs advance together. The old
`pane-drafts-1` may require an absent `isRunning` callback and must not be reused.

Inspector navigation uses one delegated listener in inspector-controller, including
plugin tabs added after init. The plugin bridge owns panel contributions only.
When Agents is active, the business surface is bounded to the viewport and only
the card list scrolls; heading, legend and workflow entry remain fixed.

Plugin status colors: discovered/not-added is neutral gray, registered inactive
is amber, active is green, and error/blocked remain red. These overrides are
scoped to the plugin settings page; MCP probe colors have separate semantics.

Plugin settings fields own a bounded scrolling area (`flex:1 1 0`,
`min-height:0`, `overflow:auto`); the detail title/tabs and save footer stay
visible while long forms scroll. A multi-field browser fixture checks the
scroll range and footer bounds.

Runtime warnings use one durable `runtime:warning` event with `severity`,
`code`, `source`, `message` and `details`. `components/runtime-notice.js`
owns the shared classification and localized title mapping used by the chat
card, Trace, and status bar; MCP-specific warning events are not recognized.
Warning cards never mark the run as failed or change Agent node state.

MCP/plugin settings (2026-12-23) use compact resource lists and scoped detail
subtabs. MCP connection saves affect only the global server; authorization saves
use the Session captured when opening settings, even if the active pane changes.
Tabs keep mounted drafts; narrow layouts provide list/detail navigation. Runtime
API, controller, entry and CSS references are versioned together.

Refresh startup repair (2026-12-17): `renderSessionList` forwards its runtime
`statusFor` callback to each project renderer. Session API, navigation controllers,
icons, stylesheet and entry URLs advance together to avoid mixed cached modules.
Pane draft components and run transports also use versioned imports: an old
`file-composer.js` lacks `setSession` and has incompatible send semantics. The
dual-pane Chromium check keeps that old component and an API without
`renameSession` cached while checking new startup, attachment isolation and reload
restoration.

Session archive (2026-12-18): `session-list` adds an Export session item to each
Session action menu and `app-shell-controller` owns import dialog preview,
commit, replacement/reject cleanup and download; `runtime/session-api.js` exposes
the four archive transport calls. `icons.js` adds download/upload glyphs and
template/controller/API cache versions advance together.

Session navigation (2026-12-18): `session-list` owns a native top-layer `…`
menu for six Session actions. `SessionPane` owns its Agent filter and emits a
Session/Agent split intent without changing the source filter. Pane manager
waits for the target Session before selecting its Agent, serializes repeated
requests, and persists each pane's Agent. Expanded and collapsed navigation
share this intent; narrow layouts disable it with a localized reason. Escape
ownership includes open popovers so their dismissal retains Inspector.

Pane identity (2026-12-18): pane manager derives `getPaneViews()` from live
controllers and visible panes. SessionPane renders top identity/focus labels and
same-Session peer markers; collapsed navigation consumes the same snapshot.
Peer badges focus their pane without changing either Agent filter. Single-pane
and narrow fallback clear peer markers. Chat/composer grid placement uses
`data-pane-field` in both panes, so the no-ID right pane keeps its scroll-to-bottom
button at the bottom of its own chat viewport rather than an auto-placed track.

Sidebar inline editors (2026-12-18): AppShell coordinates Session creation,
project creation and Session moves using stable sidebar sections outside the
rendered Session tree. Only one form is visible; in-flight submissions lock the
form. Errors retain inputs, directory cancellation retains the draft, and Escape
cancels without closing Inspector. A collapsed sidebar expands temporarily and
restores its earlier state after completion/cancel. Captured move targets and
backend access checks remain unchanged; Session creation errors no longer alert.

Expanded desktop sidebar width is 304px (previously 272px), giving Agent names
and inline forms 32px more room. Collapsed rail and narrow layout rules retain
their existing dimensions.

| File / directory | Responsibility |
|---|---|
| `app-loader.js` | Retryable browser entry that imports the composition root after transient static-request failures. |
| `app.js` | Composition root for the shared shell and independent Session panes; startup errors appear in the visible status, console and Trace. |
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
| [state/workspace-model.js](state/workspace-model.js) | Pure workspace group keys, unassigned-group new-Session selection, active-group reconciliation and Session move availability. |
| [runtime/navigation-api.js](runtime/navigation-api.js) | Project catalog and navigation pin REST calls. |
| [components/navigation-panel.js](components/navigation-panel.js) | Shared temporary Pinned/Projects/Sessions/Agent panel over canonical workspace state; owns search/scope/scroll retention, focus return and disabled Agent reason. |
| [ui/shell.js](ui/shell.js) | Collapsed-sidebar persistence, toggle icon/label, rail tooltip and panel-first Escape handling around Inspector navigation. |
| [ui/icons.js](ui/icons.js) | Stroke-icon registry and idempotent hydration; setIcon swaps stateful glyphs including a root host. |
| [i18n-coverage.js](i18n-coverage.js) | Generated i18n coverage report consumed by settings → Language; regenerate with `scripts/check_i18n_coverage.py`. |
| [components/language-settings.js](components/language-settings.js) | Settings → Language coverage card: current dictionary completeness, UI copy coverage %, unfinished counts by area. |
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
| [app-loader.js](app-loader.js#L15) | `showBootFailure` | `error: unknown` | `Promise<unknown>` | Perform the browser runtime operation: show boot failure. |
| [app-loader.js](app-loader.js#L33) | `isModuleLoadFailure` | `error: unknown` | `unknown` | Perform the browser runtime operation: is module load failure. |
| [app.js](app.js#L19) | `applyTheme` | `theme: unknown` | `unknown` | Perform the browser runtime operation: apply theme. |
| [app.js](app.js#L32) | `initTheme` | `None` | `unknown` | Perform the browser runtime operation: init theme. |
| [app.js](app.js#L45) | `getActivePane` | `None` | `unknown` | Perform the browser runtime operation: get active pane. |
| [app.js](app.js#L48) | `trace` | `args: unknown` | `unknown` | Perform the browser runtime operation: trace. |
| [app.js](app.js#L59) | `handleSplitSession` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: handle split session. |
| [app.js](app.js#L82) | `onActivePaneSessionChange` | `value: unknown` | `unknown` | Perform the browser runtime operation: on active pane session change. |
| [app.js](app.js#L88) | `onActivePaneChange` | `controller: unknown` | `unknown` | Perform the browser runtime operation: on active pane change. |
| [app.js](app.js#L138) | `initializeConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: initialize console. |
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
| [components/chat-view.js](components/chat-view.js#L16) | `createChatView` | `options: object` | `unknown` | Perform the browser runtime operation: create chat view. |
| [components/chat-view.js](components/chat-view.js#L17) | `chatRoot` | `None` | `unknown` | Perform the browser runtime operation: chat root. |
| [components/chat-view.js](components/chat-view.js#L18) | `loadMoreButton` | `None` | `unknown` | Perform the browser runtime operation: load more button. |
| [components/chat-view.js](components/chat-view.js#L45) | `isAtLatest` | `None` | `unknown` | Perform the browser runtime operation: is at latest. |
| [components/chat-view.js](components/chat-view.js#L60) | `setFollowState` | `next: unknown` | `unknown` | Perform the browser runtime operation: set follow state. |
| [components/chat-view.js](components/chat-view.js#L74) | `updateFollowState` | `None` | `unknown` | Perform the browser runtime operation: update follow state. |
| [components/chat-view.js](components/chat-view.js#L92) | `scrollToLatestIfFollowing` | `None` | `unknown` | Perform the browser runtime operation: scroll to latest if following. |
| [components/chat-view.js](components/chat-view.js#L107) | `scrollChatTo` | `top: unknown` | `unknown` | Perform the browser runtime operation: scroll chat to. |
| [components/chat-view.js](components/chat-view.js#L119) | `followLatest` | `None` | `unknown` | Perform the browser runtime operation: follow latest. |
| [components/chat-view.js](components/chat-view.js#L130) | `isFollowing` | `None` | `unknown` | Perform the browser runtime operation: is following. |
| [components/chat-view.js](components/chat-view.js#L138) | `removeWelcome` | `None` | `unknown` | Perform the browser runtime operation: remove welcome. |
| [components/chat-view.js](components/chat-view.js#L142) | `copyResult` | `text: unknown, button: unknown` | `Promise<unknown>` | Perform the browser runtime operation: copy result. |
| [components/chat-view.js](components/chat-view.js#L159) | `legacyPythonContainerToJson` | `source: unknown` | `unknown` | Perform the browser runtime operation: legacy python container to json. |
| [components/chat-view.js](components/chat-view.js#L216) | `decodeJson` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode json. |
| [components/chat-view.js](components/chat-view.js#L250) | `decodeDisplayString` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode display string. |
| [components/chat-view.js](components/chat-view.js#L272) | `renderJson` | `value: unknown` | `unknown` | Perform the browser runtime operation: render json. |
| [components/chat-view.js](components/chat-view.js#L294) | `renderToolPayload` | `value: unknown, emptyText: unknown` | `unknown` | Perform the browser runtime operation: render tool payload. |
| [components/chat-view.js](components/chat-view.js#L302) | `errorText` | `value: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: error text. |
| [components/chat-view.js](components/chat-view.js#L338) | `formatDuration` | `durationMs: unknown` | `unknown` | Perform the browser runtime operation: format duration. |
| [components/chat-view.js](components/chat-view.js#L346) | `toolPreview` | `tool: unknown` | `unknown` | Perform the browser runtime operation: tool preview. |
| [components/chat-view.js](components/chat-view.js#L362) | `renderTools` | `tools: unknown` | `unknown` | Perform the browser runtime operation: render tools. |
| [components/chat-view.js](components/chat-view.js#L389) | `formatClock` | `timestamp: unknown` | `unknown` | Perform the browser runtime operation: format clock. |
| [components/chat-view.js](components/chat-view.js#L394) | `pad` | `value: unknown` | `unknown` | Perform the browser runtime operation: pad. |
| [components/chat-view.js](components/chat-view.js#L399) | `buildTokenStats` | `usage: unknown, modelDurationMs: unknown, timestamp: unknown, roundDurationMs: unknown` | `unknown` | Perform the browser runtime operation: build token stats. |
| [components/chat-view.js](components/chat-view.js#L401) | `n` | `value: unknown` | `unknown` | Perform the browser runtime operation: n. |
| [components/chat-view.js](components/chat-view.js#L405) | `fmt` | `value: unknown` | `unknown` | Perform the browser runtime operation: fmt. |
| [components/chat-view.js](components/chat-view.js#L444) | `buildImageGallery` | `images: unknown` | `unknown` | Perform the browser runtime operation: build image gallery. |
| [components/chat-view.js](components/chat-view.js#L459) | `buildMessage` | `message: unknown, agentName: unknown` | `unknown` | Perform the browser runtime operation: build message. |
| [components/chat-view.js](components/chat-view.js#L497) | `buildTerminatedMessage` | `message: unknown, agentName: unknown` | `unknown` | Perform the browser runtime operation: build terminated message. |
| [components/chat-view.js](components/chat-view.js#L537) | `buildSteer` | `message: unknown` | `unknown` | Perform the browser runtime operation: build steer. |
| [components/chat-view.js](components/chat-view.js#L562) | `append` | `message: unknown, agentName: unknown` | `unknown` | Perform the browser runtime operation: append. |
| [components/chat-view.js](components/chat-view.js#L569) | `upsertCompaction` | `event: unknown` | `unknown` | Perform the browser runtime operation: upsert compaction. |
| [components/chat-view.js](components/chat-view.js#L607) | `upsertSteer` | `steering: unknown` | `unknown` | Perform the browser runtime operation: upsert steer. |
| [components/chat-view.js](components/chat-view.js#L618) | `beginStream` | `agentName: unknown` | `unknown` | Perform the browser runtime operation: begin stream. |
| [components/chat-view.js](components/chat-view.js#L630) | `updateReasoningFollow` | `None` | `unknown` | Perform the browser runtime operation: update reasoning follow. |
| [components/chat-view.js](components/chat-view.js#L634) | `afterReasoningRender` | `None` | `unknown` | Perform the browser runtime operation: after reasoning render. |
| [components/chat-view.js](components/chat-view.js#L642) | `updateTool` | `tool: unknown` | `unknown` | Perform the browser runtime operation: update tool. |
| [components/chat-view.js](components/chat-view.js#L737) | `appendError` | `title: unknown, message: unknown, rawContent: unknown` | `unknown` | Perform the browser runtime operation: append error. |
| [components/chat-view.js](components/chat-view.js#L751) | `appendWarning` | `title: unknown, message: unknown` | `unknown` | Perform the browser runtime operation: append warning. |
| [components/chat-view.js](components/chat-view.js#L762) | `render` | `messages: unknown, assistantLabel: unknown` | `unknown` | Perform the browser runtime operation: render. |
| [components/chat-view.js](components/chat-view.js#L768) | `applyScroll` | `None` | `unknown` | Perform the browser runtime operation: apply scroll. |
| [components/composer-add.js](components/composer-add.js#L2) | `initComposerAdd` | `options: object` | `unknown` | Perform the browser runtime operation: init composer add. |
| [components/composer-add.js](components/composer-add.js#L3) | `close` | `focus: unknown` | `unknown` | Perform the browser runtime operation: close. |
| [components/composer-add.js](components/composer-add.js#L19) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [components/composer-scope.js](components/composer-scope.js#L22) | `summarize` | `state: unknown` | `unknown` | Perform the browser runtime operation: summarize. |
| [components/composer-scope.js](components/composer-scope.js#L34) | `connectorMarkup` | `state: unknown` | `unknown` | Perform the browser runtime operation: connector markup. |
| [components/composer-scope.js](components/composer-scope.js#L48) | `promptMarkup` | `None` | `unknown` | Perform the browser runtime operation: prompt markup. |
| [components/composer-scope.js](components/composer-scope.js#L58) | `cardMarkup` | `state: unknown` | `unknown` | Perform the browser runtime operation: card markup. |
| [components/composer-scope.js](components/composer-scope.js#L87) | `charactersText` | `row: unknown` | `unknown` | Perform the browser runtime operation: characters text. |
| [components/composer-scope.js](components/composer-scope.js#L94) | `orderBadges` | `row: unknown` | `unknown` | Perform the browser runtime operation: order badges. |
| [components/composer-scope.js](components/composer-scope.js#L110) | `orderMarkup` | `order: unknown` | `unknown` | Perform the browser runtime operation: order markup. |
| [components/composer-scope.js](components/composer-scope.js#L173) | `createComposerScope` | `options: object` | `unknown` | Perform the browser runtime operation: create composer scope. |
| [components/composer-scope.js](components/composer-scope.js#L192) | `setOpen` | `target: unknown` | `unknown` | Perform the browser runtime operation: set open. |
| [components/composer-scope.js](components/composer-scope.js#L207) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/composer-scope.js](components/composer-scope.js#L284) | `closeOnOutsidePointer` | `event: unknown` | `unknown` | Perform the browser runtime operation: close on outside pointer. |
| [components/composer-scope.js](components/composer-scope.js#L290) | `closeOnEscape` | `event: unknown` | `unknown` | Perform the browser runtime operation: close on escape. |
| [components/composer-scope.js](components/composer-scope.js#L300) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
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
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L16) | `createExternalAgentHubView` | `dialog: unknown, root: unknown` | `unknown` | Perform the browser runtime operation: create external agent hub view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L23) | `open` | `None` | `Promise<unknown>` | Perform the browser runtime operation: open. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L29) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L34) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L47) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L66) | `agentCard` | `agent: unknown` | `unknown` | Perform the browser runtime operation: agent card. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L77) | `createView` | `None` | `unknown` | Perform the browser runtime operation: create view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L96) | `candidateSection` | `None` | `unknown` | Perform the browser runtime operation: candidate section. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L115) | `discoverLocalProcesses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: discover local processes. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L128) | `detailView` | `agent: unknown` | `unknown` | Perform the browser runtime operation: detail view. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L156) | `definitionForm` | `agent: unknown, submitLabel: unknown` | `unknown` | Perform the browser runtime operation: definition form. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L199) | `readDefinition` | `form: unknown` | `unknown` | Perform the browser runtime operation: read definition. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L200) | `get` | `name: unknown` | `unknown` | Perform the browser runtime operation: get. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L209) | `mutate` | `prefix: unknown, operation: unknown` | `Promise<unknown>` | Perform the browser runtime operation: mutate. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L219) | `loadHealth` | `agentId: unknown, view: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load health. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L234) | `loadCapabilities` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load capabilities. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L245) | `loadSessions` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load sessions. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L256) | `loadContexts` | `agentId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load contexts. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L272) | `previewContext` | `agentId: unknown, contextId: unknown, container: unknown` | `Promise<unknown>` | Perform the browser runtime operation: preview context. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L286) | `request` | `path: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: request. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L298) | `element` | `tag: unknown, className: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: element. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L299) | `button` | `text: unknown, handler: unknown, className: unknown, title: unknown` | `unknown` | Perform the browser runtime operation: button. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L300) | `message` | `text: unknown, className: unknown` | `unknown` | Perform the browser runtime operation: message. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L301) | `heading` | `title: unknown, note: unknown` | `unknown` | Perform the browser runtime operation: heading. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L302) | `section` | `title: unknown, note: unknown, loading: unknown, className: unknown` | `unknown` | Perform the browser runtime operation: section. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L303) | `field` | `label: unknown, name: unknown, type: unknown, current: unknown, placeholder: unknown` | `unknown` | Perform the browser runtime operation: field. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L304) | `adapterLabel` | `kind: unknown` | `unknown` | Perform the browser runtime operation: adapter label. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L305) | `defaultDefinition` | `None` | `unknown` | Perform the browser runtime operation: default definition. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L306) | `definitionFromCandidate` | `candidate: unknown` | `unknown` | Perform the browser runtime operation: definition from candidate. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L307) | `setBusy` | `text: unknown` | `unknown` | Perform the browser runtime operation: set busy. |
| [components/external-agent-hub-view.js](components/external-agent-hub-view.js#L308) | `renderError` | `container: unknown, error: unknown` | `unknown` | Perform the browser runtime operation: render error. |
| [components/file-composer.js](components/file-composer.js#L3) | `createFileComposer` | `options: object` | `unknown` | Perform the browser runtime operation: create file composer. |
| [components/file-composer.js](components/file-composer.js#L6) | `getDraft` | `id: unknown` | `unknown` | Perform the browser runtime operation: get draft. |
| [components/file-composer.js](components/file-composer.js#L11) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/file-composer.js](components/file-composer.js#L34) | `addFiles` | `items: unknown` | `unknown` | Perform the browser runtime operation: add files. |
| [components/image-composer.js](components/image-composer.js#L3) | `attachmentImageUrl` | `sessionId: unknown, image: unknown` | `unknown` | Perform the browser runtime operation: attachment image url. |
| [components/image-composer.js](components/image-composer.js#L8) | `createImageComposer` | `options: object` | `unknown` | Perform the browser runtime operation: create image composer. |
| [components/image-composer.js](components/image-composer.js#L16) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/image-composer.js](components/image-composer.js#L31) | `addFiles` | `files: unknown` | `Promise<unknown>` | Perform the browser runtime operation: add files. |
| [components/language-settings.js](components/language-settings.js#L15) | `escapeHtml` | `value: unknown` | `unknown` | Perform the browser runtime operation: escape html. |
| [components/language-settings.js](components/language-settings.js#L24) | `localeName` | `code: unknown` | `unknown` | Perform the browser runtime operation: locale name. |
| [components/language-settings.js](components/language-settings.js#L28) | `renderLanguageCoverage` | `None` | `unknown` | Perform the browser runtime operation: render language coverage. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L28) | `isAllowedLink` | `href: unknown` | `unknown` | Perform the browser runtime operation: is allowed link. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L45) | `renderMarkdown` | `source: unknown` | `unknown` | Perform the browser runtime operation: render markdown. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L63) | `renderMarkdownInto` | `target: unknown, source: unknown` | `unknown` | Perform the browser runtime operation: render markdown into. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L92) | `createMarkdownStream` | `target: unknown, afterRender: unknown` | `unknown` | Perform the browser runtime operation: create markdown stream. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L102) | `clearTail` | `None` | `unknown` | Perform the browser runtime operation: clear tail. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L108) | `clearTimer` | `None` | `unknown` | Perform the browser runtime operation: clear timer. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L116) | `projectTail` | `None` | `unknown` | Perform the browser runtime operation: project tail. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L129) | `renderNow` | `None` | `unknown` | Perform the browser runtime operation: render now. |
| [components/markdown-renderer.js](components/markdown-renderer.js#L137) | `flush` | `None` | `unknown` | Perform the browser runtime operation: flush. |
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
| [components/navigation-panel.js](components/navigation-panel.js#L68) | `railButtons` | `None` | `unknown` | Perform the browser runtime operation: rail buttons. |
| [components/navigation-panel.js](components/navigation-panel.js#L72) | `groupName` | `snapshot: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: group name. |
| [components/navigation-panel.js](components/navigation-panel.js#L77) | `projectGroups` | `snapshot: unknown` | `unknown` | Perform the browser runtime operation: project groups. |
| [components/navigation-panel.js](components/navigation-panel.js#L101) | `optionMarkup` | `options: object` | `unknown` | Perform the browser runtime operation: option markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L109) | `pinnedMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: pinned markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L148) | `projectsMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: projects markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L172) | `sessionsMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: sessions markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L177) | `matches` | `session: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: matches. |
| [components/navigation-panel.js](components/navigation-panel.js#L216) | `agentMarkup` | `snapshot: unknown, query: unknown` | `unknown` | Perform the browser runtime operation: agent markup. |
| [components/navigation-panel.js](components/navigation-panel.js#L225) | `roleOf` | `agent: unknown` | `unknown` | Perform the browser runtime operation: role of. |
| [components/navigation-panel.js](components/navigation-panel.js#L228) | `matches` | `agent: unknown` | `unknown` | Perform the browser runtime operation: matches. |
| [components/navigation-panel.js](components/navigation-panel.js#L235) | `option` | `agent: unknown` | `unknown` | Perform the browser runtime operation: option. |
| [components/navigation-panel.js](components/navigation-panel.js#L256) | `syncRail` | `snapshot: unknown` | `unknown` | Perform the browser runtime operation: sync rail. |
| [components/navigation-panel.js](components/navigation-panel.js#L275) | `saveScroll` | `None` | `unknown` | Perform the browser runtime operation: save scroll. |
| [components/navigation-panel.js](components/navigation-panel.js#L283) | `renderResults` | `None` | `unknown` | Perform the browser runtime operation: render results. |
| [components/navigation-panel.js](components/navigation-panel.js#L318) | `renderShell` | `None` | `unknown` | Perform the browser runtime operation: render shell. |
| [components/navigation-panel.js](components/navigation-panel.js#L347) | `open` | `view: unknown, trigger: unknown` | `unknown` | Perform the browser runtime operation: open. |
| [components/navigation-panel.js](components/navigation-panel.js#L374) | `close` | `options: object` | `unknown` | Perform the browser runtime operation: close. |
| [components/navigation-panel.js](components/navigation-panel.js#L394) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/navigation-panel.js](components/navigation-panel.js#L404) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [components/note-index-settings.js](components/note-index-settings.js#L10) | `initNoteIndexSettings` | `readSession: unknown, readAgent: unknown` | `unknown` | Perform the browser runtime operation: init note index settings. |
| [components/note-index-settings.js](components/note-index-settings.js#L15) | `json` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: json. |
| [components/note-index-settings.js](components/note-index-settings.js#L16) | `policyUrl` | `id: unknown` | `unknown` | Perform the browser runtime operation: policy url. |
| [components/note-index-settings.js](components/note-index-settings.js#L20) | `refresh` | `next: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [components/notes-view.js](components/notes-view.js#L5) | `jsonRequest` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: json request. |
| [components/notes-view.js](components/notes-view.js#L12) | `draft` | `scope: unknown` | `unknown` | Perform the browser runtime operation: draft. |
| [components/notes-view.js](components/notes-view.js#L13) | `formatDate` | `value: unknown` | `unknown` | Perform the browser runtime operation: format date. |
| [components/notes-view.js](components/notes-view.js#L16) | `createNotesView` | `root: unknown` | `unknown` | Perform the browser runtime operation: create notes view. |
| [components/notes-view.js](components/notes-view.js#L33) | `urlFor` | `targetSessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: url for. |
| [components/notes-view.js](components/notes-view.js#L34) | `url` | `suffix: unknown` | `unknown` | Perform the browser runtime operation: url. |
| [components/notes-view.js](components/notes-view.js#L35) | `editorTargetAgent` | `None` | `unknown` | Perform the browser runtime operation: editor target agent. |
| [components/notes-view.js](components/notes-view.js#L36) | `updatePinState` | `None` | `unknown` | Perform the browser runtime operation: update pin state. |
| [components/notes-view.js](components/notes-view.js#L55) | `setError` | `message: unknown` | `unknown` | Perform the browser runtime operation: set error. |
| [components/notes-view.js](components/notes-view.js#L56) | `updateCount` | `None` | `unknown` | Perform the browser runtime operation: update count. |
| [components/notes-view.js](components/notes-view.js#L57) | `syncScopeTabs` | `None` | `unknown` | Perform the browser runtime operation: sync scope tabs. |
| [components/notes-view.js](components/notes-view.js#L58) | `pinnedAgentsOf` | `note: unknown` | `unknown` | Perform the browser runtime operation: pinned agents of. |
| [components/notes-view.js](components/notes-view.js#L59) | `pinBadge` | `note: unknown` | `unknown` | Perform the browser runtime operation: pin badge. |
| [components/notes-view.js](components/notes-view.js#L68) | `renderList` | `None` | `unknown` | Perform the browser runtime operation: render list. |
| [components/notes-view.js](components/notes-view.js#L81) | `updatePreview` | `None` | `unknown` | Perform the browser runtime operation: update preview. |
| [components/notes-view.js](components/notes-view.js#L82) | `openEditor` | `note: unknown` | `unknown` | Perform the browser runtime operation: open editor. |
| [components/notes-view.js](components/notes-view.js#L86) | `finishDialogClosed` | `None` | `unknown` | Perform the browser runtime operation: finish dialog closed. |
| [components/notes-view.js](components/notes-view.js#L90) | `closeEditor` | `None` | `unknown` | Perform the browser runtime operation: close editor. |
| [components/notes-view.js](components/notes-view.js#L95) | `load` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [components/notes-view.js](components/notes-view.js#L107) | `save` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [components/notes-view.js](components/notes-view.js#L127) | `remove` | `None` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [components/notes-view.js](components/notes-view.js#L140) | `setScope` | `next: unknown` | `unknown` | Perform the browser runtime operation: set scope. |
| [components/notes-view.js](components/notes-view.js#L146) | `owners` | `None` | `Promise<unknown>` | Perform the browser runtime operation: owners. |
| [components/notes-view.js](components/notes-view.js#L147) | `relabel` | `None` | `unknown` | Perform the browser runtime operation: relabel. |
| [components/runtime-notice.js](components/runtime-notice.js#L20) | `isRuntimeWarning` | `event: unknown` | `unknown` | Perform the browser runtime operation: is runtime warning. |
| [components/runtime-notice.js](components/runtime-notice.js#L25) | `runtimeWarningPresentation` | `event: unknown` | `unknown` | Perform the browser runtime operation: runtime warning presentation. |
| [components/session-list.js](components/session-list.js#L6) | `renderSessionList` | `options: object` | `unknown` | Perform the browser runtime operation: render session list. |
| [components/session-list.js](components/session-list.js#L155) | `projectMarkup` | `group: unknown, { selectedId: unknown, currentProjectId: unknown, expanded: unknown, pinnedSessionIds: unknown, pinnedProjectIds: unknown, statusFor }: unknown` | `unknown` | Perform the browser runtime operation: project markup. |
| [components/session-list.js](components/session-list.js#L177) | `sessionMarkup` | `session: unknown, selectedId: unknown, group: unknown, pinned: unknown, statusValue: unknown` | `unknown` | Perform the browser runtime operation: session markup. |
| [components/session-list.js](components/session-list.js#L184) | `label` | `key: unknown` | `unknown` | Perform the browser runtime operation: label. |
| [components/session-list.js](components/session-list.js#L198) | `bindSessionMenus` | `recent: unknown` | `unknown` | Perform the browser runtime operation: bind session menus. |
| [components/session-list.js](components/session-list.js#L201) | `items` | `None` | `unknown` | Perform the browser runtime operation: items. |
| [components/session-list.js](components/session-list.js#L202) | `close` | `focus: unknown` | `unknown` | Perform the browser runtime operation: close. |
| [components/session-list.js](components/session-list.js#L207) | `open` | `last: unknown` | `unknown` | Perform the browser runtime operation: open. |
| [components/session-list.js](components/session-list.js#L241) | `renderPinned` | `pins: unknown, sessions: unknown, projectById: unknown, selectedId: unknown, currentProjectId: unknown` | `unknown` | Perform the browser runtime operation: render pinned. |
| [components/session-list.js](components/session-list.js#L257) | `pinnedMarkup` | `options: object` | `unknown` | Perform the browser runtime operation: pinned markup. |
| [components/session-list.js](components/session-list.js#L261) | `bindPinned` | `pinned: unknown, pins: unknown, onSelect: unknown, onSelectProject: unknown, onPin: unknown, onReorderPins: unknown` | `unknown` | Perform the browser runtime operation: bind pinned. |
| [components/slash-palette.js](components/slash-palette.js#L13) | `label` | `state: unknown, match: unknown` | `unknown` | Perform the browser runtime operation: label. |
| [components/slash-palette.js](components/slash-palette.js#L20) | `heading` | `state: unknown, match: unknown` | `unknown` | Perform the browser runtime operation: heading. |
| [components/slash-palette.js](components/slash-palette.js#L31) | `badgeText` | `token: unknown` | `unknown` | Perform the browser runtime operation: badge text. |
| [components/slash-palette.js](components/slash-palette.js#L36) | `signature` | `state: unknown, matches: unknown` | `unknown` | Perform the browser runtime operation: signature. |
| [components/slash-palette.js](components/slash-palette.js#L55) | `createSlashPalette` | `options: object` | `unknown` | Perform the browser runtime operation: create slash palette. |
| [components/slash-palette.js](components/slash-palette.js#L60) | `close` | `None` | `unknown` | Perform the browser runtime operation: close. |
| [components/slash-palette.js](components/slash-palette.js#L70) | `highlight` | `None` | `unknown` | Perform the browser runtime operation: highlight. |
| [components/slash-palette.js](components/slash-palette.js#L79) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [components/slash-palette.js](components/slash-palette.js#L109) | `accept` | `index: unknown` | `unknown` | Perform the browser runtime operation: accept. |
| [components/slash-palette.js](components/slash-palette.js#L128) | `refresh` | `None` | `unknown` | Perform the browser runtime operation: refresh. |
| [components/slash-palette.js](components/slash-palette.js#L144) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [components/slash-palette.js](components/slash-palette.js#L149) | `enterCompletes` | `None` | `unknown` | Perform the browser runtime operation: enter completes. |
| [components/slash-palette.js](components/slash-palette.js#L162) | `handleKeydown` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle keydown. |
| [components/task-plan-view.js](components/task-plan-view.js#L26) | `statusOf` | `task: unknown` | `unknown` | Perform the browser runtime operation: status of. |
| [components/task-plan-view.js](components/task-plan-view.js#L32) | `estimateText` | `minutes: unknown` | `unknown` | Perform the browser runtime operation: estimate text. |
| [components/task-plan-view.js](components/task-plan-view.js#L49) | `taskPlanStats` | `tasks: unknown` | `unknown` | Perform the browser runtime operation: task plan stats. |
| [components/task-plan-view.js](components/task-plan-view.js#L53) | `walk` | `items: unknown` | `unknown` | Perform the browser runtime operation: walk. |
| [components/task-plan-view.js](components/task-plan-view.js#L81) | `renderTaskPlanOverview` | `plan: unknown, tasks: unknown` | `unknown` | Perform the browser runtime operation: render task plan overview. |
| [components/task-plan-view.js](components/task-plan-view.js#L113) | `renderTaskPlanItem` | `task: unknown, depth: unknown` | `unknown` | Perform the browser runtime operation: render task plan item. |
| [components/task-plan-view.js](components/task-plan-view.js#L148) | `renderTaskPlan` | `tasks: unknown` | `unknown` | Perform the browser runtime operation: render task plan. |
| [components/task-plan-view.js](components/task-plan-view.js#L163) | `renderTaskPlanEmpty` | `hint: unknown` | `unknown` | Perform the browser runtime operation: render task plan empty. |
| [components/trace-view.js](components/trace-view.js#L11) | `createTraceView` | `None` | `unknown` | Perform the browser runtime operation: create trace view. |
| [components/trace-view.js](components/trace-view.js#L12) | `kindFor` | `event: unknown` | `unknown` | Perform the browser runtime operation: kind for. |
| [components/trace-view.js](components/trace-view.js#L20) | `formatTime` | `timestamp: unknown` | `unknown` | Perform the browser runtime operation: format time. |
| [components/trace-view.js](components/trace-view.js#L28) | `build` | `title: unknown, message: unknown, data: unknown, kind: unknown, meta: unknown` | `unknown` | Perform the browser runtime operation: build. |
| [components/trace-view.js](components/trace-view.js#L48) | `trim` | `target: unknown` | `unknown` | Perform the browser runtime operation: trim. |
| [components/trace-view.js](components/trace-view.js#L52) | `append` | `title: unknown, message: unknown, data: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: append. |
| [components/trace-view.js](components/trace-view.js#L59) | `appendEvent` | `event: unknown, position: unknown` | `unknown` | Perform the browser runtime operation: append event. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L11) | `createAgentStateController` | `options: object` | `unknown` | Perform the browser runtime operation: create agent state controller. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L13) | `acknowledgedAgents` | `None` | `unknown` | Perform the browser runtime operation: acknowledged agents. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L17) | `stateLabel` | `state: unknown` | `unknown` | Perform the browser runtime operation: state label. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L21) | `stateFor` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: state for. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L41) | `runState` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: run state. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L43) | `nodeFor` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: node for. |
| [controllers/agent-state-controller.js](controllers/agent-state-controller.js#L45) | `acknowledge` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: acknowledge. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L20) | `createAppShell` | `options: object` | `unknown` | Perform the browser runtime operation: create app shell. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L33) | `activePane` | `None` | `unknown` | Perform the browser runtime operation: active pane. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L34) | `allPanes` | `None` | `unknown` | Perform the browser runtime operation: all panes. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L46) | `getSessionRuntimeStatus` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get session runtime status. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L50) | `setSessionRuntimeStatus` | `sessionId: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: set session runtime status. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L59) | `setStatus` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set status. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L67) | `selectProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: select project. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L74) | `toggleProject` | `projectId: unknown` | `unknown` | Perform the browser runtime operation: toggle project. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L78) | `toggleNavigationPin` | `targetType: unknown, targetId: unknown, pinned: unknown` | `Promise<unknown>` | Perform the browser runtime operation: toggle navigation pin. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L82) | `reorderNavigationPins` | `items: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reorder navigation pins. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L86) | `deleteProject` | `projectId: unknown, projectName: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete project. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L98) | `openProjectNotes` | `None` | `unknown` | Perform the browser runtime operation: open project notes. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L102) | `filterRecentSessions` | `query: unknown` | `unknown` | Perform the browser runtime operation: filter recent sessions. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L215) | `selectInspectorPanel` | `panel: unknown, refresh: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: select inspector panel. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L216) | `initInspectorTabs` | `None` | `unknown` | Perform the browser runtime operation: init inspector tabs. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L217) | `refreshActiveInspector` | `None` | `unknown` | Perform the browser runtime operation: refresh active inspector. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L218) | `loadGraphEditInfo` | `None` | `unknown` | Perform the browser runtime operation: load graph edit info. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L219) | `openSessionWorkspace` | `targetId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open session workspace. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L224) | `deleteSession` | `targetId: unknown, name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete session. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L248) | `pickWorkspaceDirectory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: pick workspace directory. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L253) | `createAndSwitchSession` | `name: unknown, projectPath: unknown, projectId: unknown, { onError }: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create and switch session. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L280) | `openSidebarEditor` | `id: unknown, focusId: unknown` | `unknown` | Perform the browser runtime operation: open sidebar editor. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L293) | `closeSidebarEditor` | `None` | `unknown` | Perform the browser runtime operation: close sidebar editor. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L305) | `setEditorBusy` | `editor: unknown, busy: unknown` | `unknown` | Perform the browser runtime operation: set editor busy. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L312) | `populateNewSessionProjects` | `None` | `unknown` | Perform the browser runtime operation: populate new session projects. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L323) | `moveSessionGroupLabel` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: move session group label. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L327) | `updateMoveSessionSubmit` | `None` | `unknown` | Perform the browser runtime operation: update move session submit. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L333) | `refreshPaneSessionMetadata` | `None` | `unknown` | Perform the browser runtime operation: refresh pane session metadata. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L338) | `openRenameSessionDialog` | `targetSessionId: unknown, sessionName: unknown` | `unknown` | Perform the browser runtime operation: open rename session dialog. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L349) | `openMoveSessionEditor` | `targetSessionId: unknown, sessionName: unknown` | `unknown` | Perform the browser runtime operation: open move session editor. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L368) | `exportSession` | `targetId: unknown, sessionName: unknown` | `Promise<unknown>` | Perform the browser runtime operation: export session. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L390) | `formatByteSize` | `value: unknown` | `unknown` | Perform the browser runtime operation: format byte size. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L397) | `importWarningLabel` | `code: unknown` | `unknown` | Perform the browser runtime operation: import warning label. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L411) | `renderImportPreview` | `None` | `unknown` | Perform the browser runtime operation: render import preview. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L439) | `resetImportDialog` | `None` | `unknown` | Perform the browser runtime operation: reset import dialog. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L451) | `openImportSessionDialog` | `None` | `unknown` | Perform the browser runtime operation: open import session dialog. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L459) | `closeImportDialog` | `discard: unknown` | `Promise<unknown>` | Perform the browser runtime operation: close import dialog. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L471) | `previewImportFile` | `file: unknown` | `Promise<unknown>` | Perform the browser runtime operation: preview import file. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L501) | `submitImportSession` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: submit import session. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L547) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L566) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/app-shell-controller.js](controllers/app-shell-controller.js#L725) | `initializeConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: initialize console. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L9) | `createConnectorController` | `options: object` | `unknown` | Perform the browser runtime operation: create connector controller. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L24) | `nextTicket` | `context: unknown` | `unknown` | Perform the browser runtime operation: next ticket. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L32) | `currentTicket` | `context: unknown` | `unknown` | Perform the browser runtime operation: current ticket. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L35) | `load` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L49) | `create` | `name: unknown, context: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L56) | `save` | `context: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [controllers/connector-controller.js](controllers/connector-controller.js#L66) | `remove` | `context: unknown` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L2) | `createInspectorController` | `options: object` | `unknown` | Perform the browser runtime operation: create inspector controller. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L14) | `select` | `panel: unknown, refresh: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: select. |
| [controllers/inspector-controller.js](controllers/inspector-controller.js#L46) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L11) | `createMcpController` | `options: object` | `unknown` | Perform the browser runtime operation: create mcp controller. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L12) | `load` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L24) | `save` | `serverId: unknown, payload: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L29) | `saveBindings` | `bindings: unknown, sessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save bindings. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L33) | `remove` | `serverId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: remove. |
| [controllers/mcp-controller.js](controllers/mcp-controller.js#L37) | `probe` | `serverId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: probe. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L23) | `clampRatio` | `value: unknown` | `unknown` | Perform the browser runtime operation: clamp ratio. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L30) | `createStorageFacade` | `storage: unknown` | `unknown` | Perform the browser runtime operation: create storage facade. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L38) | `createPaneManager` | `options: object` | `unknown` | Perform the browser runtime operation: create pane manager. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L68) | `readPrimarySession` | `None` | `unknown` | Perform the browser runtime operation: read primary session. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L72) | `readSecondarySession` | `None` | `unknown` | Perform the browser runtime operation: read secondary session. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L75) | `entryById` | `id: unknown` | `unknown` | Perform the browser runtime operation: entry by id. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L77) | `activeEntry` | `None` | `unknown` | Perform the browser runtime operation: active entry. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L78) | `isActiveEntry` | `entry: unknown` | `unknown` | Perform the browser runtime operation: is active entry. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L79) | `isNarrow` | `None` | `unknown` | Perform the browser runtime operation: is narrow. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L82) | `getPaneViews` | `None` | `unknown` | Perform the browser runtime operation: get pane views. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L87) | `refreshViewIndicators` | `None` | `unknown` | Perform the browser runtime operation: refresh view indicators. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L93) | `applyRatio` | `None` | `unknown` | Perform the browser runtime operation: apply ratio. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L106) | `persistRatio` | `None` | `unknown` | Perform the browser runtime operation: persist ratio. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L110) | `updateSplitButtons` | `None` | `unknown` | Perform the browser runtime operation: update split buttons. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L130) | `applyActiveVisuals` | `None` | `unknown` | Perform the browser runtime operation: apply active visuals. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L141) | `activate` | `id: unknown, { notify: unknown` | `unknown` | Perform the browser runtime operation: activate. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L150) | `createEntry` | `id: unknown, element: unknown, { initialSessionId: unknown, initialAgentId }: unknown` | `unknown` | Perform the browser runtime operation: create entry. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L192) | `cloneSecondaryElement` | `None` | `unknown` | Perform the browser runtime operation: clone secondary element. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L208) | `pickSecondarySession` | `preferred: unknown` | `unknown` | Perform the browser runtime operation: pick secondary session. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L219) | `loadSecondary` | `entry: unknown, target: unknown, agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load secondary. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L243) | `openSecondary` | `options: object` | `unknown` | Perform the browser runtime operation: open secondary. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L276) | `closeSecondary` | `None` | `unknown` | Perform the browser runtime operation: close secondary. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L306) | `toggleSplit` | `None` | `unknown` | Perform the browser runtime operation: toggle split. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L315) | `openSessionInSecondary` | `sessionId: unknown, { agentId: unknown` | `unknown` | Perform the browser runtime operation: open session in secondary. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L331) | `run` | `None` | `Promise<unknown>` | Perform the browser runtime operation: run. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L349) | `applyViewportFallback` | `None` | `unknown` | Perform the browser runtime operation: apply viewport fallback. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L369) | `bindStageEvents` | `None` | `unknown` | Perform the browser runtime operation: bind stage events. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L373) | `activateFromEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: activate from event. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L395) | `bindResizer` | `None` | `unknown` | Perform the browser runtime operation: bind resizer. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L400) | `updateFromClientX` | `clientX: unknown` | `unknown` | Perform the browser runtime operation: update from client x. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L406) | `stop` | `None` | `unknown` | Perform the browser runtime operation: stop. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L438) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L449) | `onChange` | `None` | `unknown` | Perform the browser runtime operation: on change. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L462) | `restoreSplit` | `None` | `Promise<unknown>` | Perform the browser runtime operation: restore split. |
| [controllers/pane-manager-controller.js](controllers/pane-manager-controller.js#L473) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L10) | `createPluginController` | `options: object` | `unknown` | Perform the browser runtime operation: create plugin controller. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L22) | `loadStatuses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load statuses. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L31) | `settings` | `pluginId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: settings. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L35) | `saveSettings` | `pluginId: unknown, settings: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save settings. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L39) | `changeLifecycle` | `plugin: unknown, action: unknown` | `Promise<unknown>` | Perform the browser runtime operation: change lifecycle. |
| [controllers/plugin-controller.js](controllers/plugin-controller.js#L61) | `rescan` | `None` | `Promise<unknown>` | Perform the browser runtime operation: rescan. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L14) | `createPluginMcpSettings` | `options: object` | `unknown` | Perform the browser runtime operation: create plugin mcp settings. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L16) | `lookup` | `id: unknown` | `unknown` | Perform the browser runtime operation: lookup. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L17) | `value` | `id: unknown` | `unknown` | Perform the browser runtime operation: value. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L18) | `activePane` | `None` | `unknown` | Perform the browser runtime operation: active pane. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L19) | `hasSelectedSession` | `None` | `unknown` | Perform the browser runtime operation: has selected session. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L23) | `consoleRoot` | `kind: unknown` | `unknown` | Perform the browser runtime operation: console root. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L60) | `captureMcpSession` | `None` | `unknown` | Perform the browser runtime operation: capture mcp session. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L66) | `setMobileView` | `kind: unknown, view: unknown` | `unknown` | Perform the browser runtime operation: set mobile view. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L72) | `selectSubtab` | `kind: unknown, tab: unknown` | `unknown` | Perform the browser runtime operation: select subtab. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L88) | `subtabInfo` | `element: unknown` | `unknown` | Perform the browser runtime operation: subtab info. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L94) | `setPluginFeedback` | `text: unknown, state: unknown, { detail: unknown` | `unknown` | Perform the browser runtime operation: set plugin feedback. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L101) | `pluginStateLabel` | `state: unknown` | `unknown` | Perform the browser runtime operation: plugin state label. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L112) | `visiblePluginStatuses` | `None` | `unknown` | Perform the browser runtime operation: visible plugin statuses. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L120) | `pluginSettingsRegistration` | `name: unknown` | `unknown` | Perform the browser runtime operation: plugin settings registration. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L125) | `pluginKey` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin key. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L127) | `renderPluginStatusList` | `options: object` | `unknown` | Perform the browser runtime operation: render plugin status list. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L161) | `loadPluginStatuses` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plugin statuses. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L167) | `pluginPermissionLabel` | `permission: unknown` | `unknown` | Perform the browser runtime operation: plugin permission label. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L171) | `pluginPermissionList` | `permissions: unknown` | `unknown` | Perform the browser runtime operation: plugin permission list. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L175) | `pluginPermissionsNote` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin permissions note. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L186) | `pluginLifecycleControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin lifecycle controls. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L193) | `bindPluginLifecycleControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: bind plugin lifecycle controls. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L198) | `pluginThemeControls` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: plugin theme controls. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L208) | `renderPluginSettingsFields` | `schema: unknown, settings: unknown` | `unknown` | Perform the browser runtime operation: render plugin settings fields. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L223) | `bindPluginTheme` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: bind plugin theme. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L244) | `renderPluginDetail` | `plugin: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: render plugin detail. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L268) | `selectPluginSettings` | `key: unknown, { reveal: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select plugin settings. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L292) | `savePluginSettings` | `event: unknown, plugin: unknown, schema: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save plugin settings. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L315) | `confirmPluginLifecycle` | `plugin: unknown, action: unknown, missing: unknown` | `unknown` | Perform the browser runtime operation: confirm plugin lifecycle. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L328) | `changePluginLifecycle` | `plugin: unknown, action: unknown` | `Promise<unknown>` | Perform the browser runtime operation: change plugin lifecycle. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L351) | `setMcpFeedback` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set mcp feedback. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L359) | `mcpKeyValues` | `id: unknown` | `unknown` | Perform the browser runtime operation: mcp key values. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L370) | `updateMcpTransportFields` | `None` | `unknown` | Perform the browser runtime operation: update mcp transport fields. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L378) | `mcpStatusInfo` | `server: unknown` | `unknown` | Perform the browser runtime operation: mcp status info. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L384) | `updateMcpEditorState` | `server: unknown` | `unknown` | Perform the browser runtime operation: update mcp editor state. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L400) | `syncMcpAvailability` | `None` | `unknown` | Perform the browser runtime operation: sync mcp availability. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L418) | `updateMcpBindingEditor` | `server: unknown, binding: unknown, tools: [] }: unknown` | `unknown` | Perform the browser runtime operation: update mcp binding editor. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L467) | `resetMcpForm` | `options: object` | `unknown` | Perform the browser runtime operation: reset mcp form. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L488) | `selectMcpServer` | `serverId: unknown, { reveal: unknown` | `unknown` | Perform the browser runtime operation: select mcp server. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L526) | `visibleMcpServers` | `None` | `unknown` | Perform the browser runtime operation: visible mcp servers. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L534) | `renderMcpServerList` | `None` | `unknown` | Perform the browser runtime operation: render mcp server list. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L559) | `loadMcpConsole` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load mcp console. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L572) | `mcpSelectedTargets` | `None` | `unknown` | Perform the browser runtime operation: mcp selected targets. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L582) | `mcpBindingPayload` | `serverId: unknown` | `unknown` | Perform the browser runtime operation: mcp binding payload. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L591) | `mcpConnectionPayload` | `None` | `unknown` | Perform the browser runtime operation: mcp connection payload. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L617) | `saveMcpServer` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save mcp server. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L637) | `saveMcpBinding` | `event: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save mcp binding. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L668) | `onSettingsSection` | `section: unknown` | `unknown` | Perform the browser runtime operation: on settings section. |
| [controllers/plugin-mcp-settings-controller.js](controllers/plugin-mcp-settings-controller.js#L680) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/run-controller.js](controllers/run-controller.js#L5) | `createRunController` | `options: object` | `unknown` | Perform the browser runtime operation: create run controller. |
| [controllers/run-controller.js](controllers/run-controller.js#L6) | `session` | `None` | `unknown` | Perform the browser runtime operation: session. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L9) | `createRunStreamController` | `options: object` | `unknown` | Perform the browser runtime operation: create run stream controller. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L61) | `clearDispatchTick` | `None` | `unknown` | Perform the browser runtime operation: clear dispatch tick. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L68) | `dropDispatchQueue` | `None` | `unknown` | Perform the browser runtime operation: drop dispatch queue. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L74) | `scheduleDispatchTick` | `None` | `unknown` | Perform the browser runtime operation: schedule dispatch tick. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L85) | `mergeableDelta` | `previous: unknown, next: unknown` | `unknown` | Perform the browser runtime operation: mergeable delta. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L105) | `mergeDelta` | `previous: unknown, next: unknown` | `unknown` | Perform the browser runtime operation: merge delta. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L111) | `enqueueDispatch` | `channel: unknown, event: unknown, cursor: unknown` | `unknown` | Perform the browser runtime operation: enqueue dispatch. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L126) | `commitDispatchCursor` | `item: unknown` | `unknown` | Perform the browser runtime operation: commit dispatch cursor. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L133) | `flushDispatch` | `None` | `unknown` | Perform the browser runtime operation: flush dispatch. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L157) | `activeRunStatus` | `state: unknown` | `unknown` | Perform the browser runtime operation: active run status. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L161) | `stopCombinedTimer` | `None` | `unknown` | Perform the browser runtime operation: stop combined timer. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L166) | `closeCombined` | `None` | `unknown` | Perform the browser runtime operation: close combined. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L174) | `closeCombinedSource` | `None` | `unknown` | Perform the browser runtime operation: close combined source. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L181) | `classifyRunStatus` | `state: unknown` | `unknown` | Perform the browser runtime operation: classify run status. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L186) | `combinedResume` | `broken: unknown` | `unknown` | Perform the browser runtime operation: combined resume. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L198) | `combinedCheckStatus` | `broken: unknown` | `unknown` | Perform the browser runtime operation: combined check status. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L215) | `connectCombined` | `None` | `unknown` | Perform the browser runtime operation: connect combined. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L278) | `connectGraphLegacy` | `None` | `unknown` | Perform the browser runtime operation: connect graph legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L310) | `resumeGraphLegacy` | `broken: unknown` | `unknown` | Perform the browser runtime operation: resume graph legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L323) | `closeGraphLegacy` | `None` | `unknown` | Perform the browser runtime operation: close graph legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L331) | `connectLifecycleLegacy` | `None` | `unknown` | Perform the browser runtime operation: connect lifecycle legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L373) | `resumeLifecycleLegacy` | `broken: unknown` | `unknown` | Perform the browser runtime operation: resume lifecycle legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L386) | `closeLifecycleLegacy` | `None` | `unknown` | Perform the browser runtime operation: close lifecycle legacy. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L394) | `closeGraph` | `None` | `unknown` | Perform the browser runtime operation: close graph. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L399) | `closeLifecycle` | `None` | `unknown` | Perform the browser runtime operation: close lifecycle. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L404) | `closeAll` | `None` | `unknown` | Perform the browser runtime operation: close all. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L410) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L432) | `seedCursors` | `options: object` | `unknown` | Perform the browser runtime operation: seed cursors. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L441) | `connectGraph` | `None` | `unknown` | Perform the browser runtime operation: connect graph. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L446) | `connectLifecycle` | `None` | `unknown` | Perform the browser runtime operation: connect lifecycle. |
| [controllers/run-stream-controller.js](controllers/run-stream-controller.js#L455) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [controllers/run-stream-controller.test.mjs](controllers/run-stream-controller.test.mjs#L22) | `installFrames` | `None` | `unknown` | Perform the browser runtime operation: install frames. |
| [controllers/run-stream-controller.test.mjs](controllers/run-stream-controller.test.mjs#L48) | `combinedUrl` | `cursors: unknown` | `unknown` | Perform the browser runtime operation: combined url. |
| [controllers/run-stream-controller.test.mjs](controllers/run-stream-controller.test.mjs#L58) | `build` | `options: object` | `unknown` | Perform the browser runtime operation: build. |
| [controllers/run-stream-controller.test.mjs](controllers/run-stream-controller.test.mjs#L96) | `lifecycleFrame` | `cursor: unknown, type: unknown` | `unknown` | Perform the browser runtime operation: lifecycle frame. |
| [controllers/session-controller.js](controllers/session-controller.js#L5) | `createSessionController` | `options: object` | `unknown` | Perform the browser runtime operation: create session controller. |
| [controllers/session-controller.js](controllers/session-controller.js#L16) | `render` | `None` | `unknown` | Perform the browser runtime operation: render. |
| [controllers/session-controller.js](controllers/session-controller.js#L37) | `renderEmpty` | `None` | `unknown` | Perform the browser runtime operation: render empty. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L43) | `contextNodeTone` | `type: unknown` | `unknown` | Perform the browser runtime operation: context node tone. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L45) | `renderContextGraphDetail` | `graph: unknown, nodeId: unknown` | `unknown` | Perform the browser runtime operation: render context graph detail. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L56) | `contextGraphForceLayout` | `nodes: unknown, edges: unknown, width: unknown, height: unknown` | `unknown` | Perform the browser runtime operation: context graph force layout. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L81) | `renderContextGraph` | `payload: unknown` | `unknown` | Perform the browser runtime operation: render context graph. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L113) | `contextDialogChrome` | `tab: unknown` | `unknown` | Perform the browser runtime operation: context dialog chrome. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L133) | `decodePromptText` | `value: unknown` | `unknown` | Perform the browser runtime operation: decode prompt text. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L135) | `readablePromptValue` | `value: unknown, indent: unknown` | `unknown` | Perform the browser runtime operation: readable prompt value. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L137) | `renderCompactionInput` | `payload: unknown` | `unknown` | Perform the browser runtime operation: render compaction input. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L145) | `createSessionDialogs` | `options: object` | `unknown` | Perform the browser runtime operation: create session dialogs. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L149) | `activePane` | `None` | `unknown` | Perform the browser runtime operation: active pane. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L171) | `selectContextDialogTab` | `tab: unknown` | `unknown` | Perform the browser runtime operation: select context dialog tab. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L195) | `loadContextPrompt` | `None` | `unknown` | Perform the browser runtime operation: load context prompt. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L196) | `loadCompactionInput` | `agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load compaction input. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L219) | `loadCalls` | `None` | `unknown` | Perform the browser runtime operation: load calls. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L220) | `refreshOpenContextCalls` | `sourceSessionId: unknown` | `unknown` | Perform the browser runtime operation: refresh open context calls. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L227) | `loadContextGraph` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: load context graph. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L235) | `refreshOpenContextGraph` | `sourceSessionId: unknown` | `unknown` | Perform the browser runtime operation: refresh open context graph. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L256) | `ensureContextDialogTab` | `tab: unknown` | `unknown` | Perform the browser runtime operation: ensure context dialog tab. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L266) | `openAgentContextInspector` | `agentId: unknown, sourceSessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open agent context inspector. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L282) | `closeContextDialog` | `None` | `unknown` | Perform the browser runtime operation: close context dialog. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L289) | `notifyContextEvent` | `event: unknown, sourceSessionId: unknown` | `unknown` | Perform the browser runtime operation: notify context event. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L299) | `isContextTarget` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: is context target. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L302) | `panesShowingSession` | `savedSessionId: unknown` | `unknown` | Perform the browser runtime operation: panes showing session. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L311) | `refreshWorkflowSurfaces` | `savedSessionId: unknown` | `unknown` | Perform the browser runtime operation: refresh workflow surfaces. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L316) | `ensureAgentWorkspace` | `None` | `unknown` | Perform the browser runtime operation: ensure agent workspace. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L329) | `getAgentWorkspace` | `None` | `unknown` | Perform the browser runtime operation: get agent workspace. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L330) | `openAgentWorkspace` | `None` | `unknown` | Perform the browser runtime operation: open agent workspace. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L335) | `beforeSessionChange` | `None` | `unknown` | Perform the browser runtime operation: before session change. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L339) | `prepareLocale` | `None` | `unknown` | Perform the browser runtime operation: prepare locale. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L346) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L347) | `mcpApprovalTargetSession` | `sourcePane: unknown` | `unknown` | Perform the browser runtime operation: mcp approval target session. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L352) | `showNextMcpApproval` | `None` | `unknown` | Perform the browser runtime operation: show next mcp approval. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L374) | `openMcpApproval` | `event: unknown, sourcePane: unknown` | `unknown` | Perform the browser runtime operation: open mcp approval. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L382) | `discardMcpApproval` | `None` | `unknown` | Perform the browser runtime operation: discard mcp approval. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L389) | `notifyMcpApprovalResolved` | `event: unknown, sourceSessionId: unknown` | `unknown` | Perform the browser runtime operation: notify mcp approval resolved. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L396) | `answerMcpApproval` | `decision: unknown` | `Promise<unknown>` | Perform the browser runtime operation: answer mcp approval. |
| [controllers/session-dialogs-controller.js](controllers/session-dialogs-controller.js#L419) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L73) | `installDocument` | `None` | `unknown` | Perform the browser runtime operation: install document. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L75) | `nodeFor` | `id: unknown` | `unknown` | Perform the browser runtime operation: node for. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L91) | `installFetch` | `options: object` | `unknown` | Perform the browser runtime operation: install fetch. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L106) | `buildDialogs` | `None` | `Promise<unknown>` | Perform the browser runtime operation: build dialogs. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L122) | `approval` | `id: unknown, extra: unknown` | `unknown` | Perform the browser runtime operation: approval. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L207) | `nodeValue` | `_dialog: unknown, id: unknown` | `unknown` | Perform the browser runtime operation: node value. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L34) | `DEFAULT_GRAPH` | `None` | `unknown` | Perform the browser runtime operation: default graph. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L36) | `createSessionPane` | `options: object` | `unknown` | Perform the browser runtime operation: create session pane. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L68) | `trace` | `args: unknown` | `unknown` | Perform the browser runtime operation: trace. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L111) | `hasSelectedSession` | `None` | `unknown` | Perform the browser runtime operation: has selected session. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L113) | `resizeComposer` | `None` | `unknown` | Perform the browser runtime operation: resize composer. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L164) | `sessionApi` | `path: unknown, selectedSession: unknown` | `unknown` | Perform the browser runtime operation: session api. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L169) | `graphEventsUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: graph events url. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L173) | `lifecycleEventsUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: lifecycle events url. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L177) | `combinedEventsUrl` | `cursors: unknown` | `unknown` | Perform the browser runtime operation: combined events url. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L192) | `durableResumeCursor` | `targetSession: unknown` | `Promise<unknown>` | Perform the browser runtime operation: durable resume cursor. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L200) | `traceUrl` | `cursor: unknown` | `unknown` | Perform the browser runtime operation: trace url. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L205) | `agentStateView` | `agentId: unknown, agents: unknown` | `unknown` | Perform the browser runtime operation: agent state view. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L206) | `agentNode` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: agent node. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L207) | `updateStopAvailability` | `None` | `unknown` | Perform the browser runtime operation: update stop availability. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L218) | `agentCard` | `agent: unknown, selected: unknown, view: unknown, title: unknown` | `unknown` | Perform the browser runtime operation: agent card. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L224) | `filterAgentNavigation` | `None` | `unknown` | Perform the browser runtime operation: filter agent navigation. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L247) | `knownPlanAgents` | `None` | `unknown` | Perform the browser runtime operation: known plan agents. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L261) | `planTarget` | `None` | `unknown` | Perform the browser runtime operation: plan target. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L264) | `planAgentLabel` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: plan agent label. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L268) | `renderPlanTarget` | `None` | `unknown` | Perform the browser runtime operation: render plan target. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L273) | `renderAgentSelector` | `agents: unknown` | `unknown` | Perform the browser runtime operation: render agent selector. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L292) | `cards` | `items: unknown` | `unknown` | Perform the browser runtime operation: cards. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L339) | `scheduleLiveAgentRender` | `includeTopology: unknown` | `unknown` | Perform the browser runtime operation: schedule live agent render. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L351) | `acknowledgeAgent` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: acknowledge agent. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L355) | `updateHeaderMetrics` | `data: unknown` | `unknown` | Perform the browser runtime operation: update header metrics. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L362) | `setSteerStatus` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set steer status. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L376) | `setRunning` | `running: unknown` | `unknown` | Perform the browser runtime operation: set running. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L405) | `controlTarget` | `target: unknown` | `unknown` | Perform the browser runtime operation: control target. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L412) | `sendSteer` | `message: unknown, images: unknown, target: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send steer. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L422) | `sendInvoke` | `message: unknown, images: unknown, target: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send invoke. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L429) | `targetControlMode` | `agentId: unknown` | `unknown` | Perform the browser runtime operation: target control mode. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L435) | `refreshSteerMode` | `None` | `unknown` | Perform the browser runtime operation: refresh steer mode. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L449) | `sendActiveMessage` | `message: unknown, images: unknown, target: unknown` | `Promise<unknown>` | Perform the browser runtime operation: send active message. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L455) | `hasTerminatedCard` | `card: unknown` | `unknown` | Perform the browser runtime operation: has terminated card. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L461) | `trackTerminatedCards` | `messages: unknown` | `unknown` | Perform the browser runtime operation: track terminated cards. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L469) | `appendTerminatedRoundCard` | `card: unknown, event: unknown` | `unknown` | Perform the browser runtime operation: append terminated round card. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L476) | `appendMessage` | `role: unknown, content: unknown, reasoning: unknown, tools: unknown, agentName: unknown, usage: unknown, modelDurationMs: unknown, roundDurationMs: unknown, timestamp: unknown` | `unknown` | Perform the browser runtime operation: append message. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L480) | `renderStreamDelta` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: render stream delta. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L481) | `renderStreamTool` | `agent: unknown, data: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: render stream tool. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L482) | `settleStream` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: settle stream. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L483) | `discardAgentStreams` | `agent: unknown` | `unknown` | Perform the browser runtime operation: discard agent streams. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L484) | `appendRunErrorBlock` | `title: unknown, message: unknown, rawContent: unknown` | `unknown` | Perform the browser runtime operation: append run error block. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L485) | `appendRunWarning` | `title: unknown, message: unknown` | `unknown` | Perform the browser runtime operation: append run warning. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L486) | `upsertSteering` | `record: unknown` | `unknown` | Perform the browser runtime operation: upsert steering. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L491) | `renderMessagesInto` | `messages: unknown, assistantLabel: unknown` | `unknown` | Perform the browser runtime operation: render messages into. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L492) | `ensureLoadMoreMessagesButton` | `None` | `unknown` | Perform the browser runtime operation: ensure load more messages button. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L504) | `setScrollToBottomVisible` | `following: unknown` | `unknown` | Perform the browser runtime operation: set scroll to bottom visible. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L508) | `setMessageHistoryButton` | `hasMore: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: set message history button. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L514) | `tracePayload` | `event: unknown, position: unknown` | `unknown` | Perform the browser runtime operation: trace payload. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L515) | `renderInspectorEmpty` | `message: unknown` | `unknown` | Perform the browser runtime operation: render inspector empty. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L521) | `loadAgents` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load agents. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L534) | `selectAgent` | `agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select agent. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L551) | `loadGraph` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load graph. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L571) | `isTraceVisible` | `event: unknown` | `unknown` | Perform the browser runtime operation: is trace visible. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L573) | `debounce` | `fn: unknown, wait: unknown, { maxWait: unknown` | `unknown` | Perform the browser runtime operation: debounce. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L602) | `loadTrace` | `reset: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load trace. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L636) | `agentContextStats` | `agent: unknown` | `unknown` | Perform the browser runtime operation: agent context stats. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L653) | `renderAgentTopology` | `agents: unknown, graph: unknown` | `unknown` | Perform the browser runtime operation: render agent topology. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L685) | `open` | `None` | `unknown` | Perform the browser runtime operation: open. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L690) | `loadInspectorAgents` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load inspector agents. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L709) | `loadGraphEditInfo` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load graph edit info. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L722) | `usageCells` | `usage: unknown, run: unknown` | `unknown` | Perform the browser runtime operation: usage cells. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L723) | `value` | `key: unknown` | `unknown` | Perform the browser runtime operation: value. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L731) | `loadUsage` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load usage. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L750) | `selectInspectorPanel` | `panel: unknown, refresh: unknown, open: unknown` | `unknown` | Perform the browser runtime operation: select inspector panel. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L751) | `refreshActiveInspector` | `None` | `unknown` | Perform the browser runtime operation: refresh active inspector. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L752) | `loadPlan` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plan. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L759) | `setPlanBusy` | `busy: unknown` | `unknown` | Perform the browser runtime operation: set plan busy. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L794) | `loadAllAgentBehavior` | `snapshot: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load all agent behavior. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L816) | `loadHistory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load history. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L852) | `loadOlderMessages` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load older messages. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L887) | `rehydrateSelectedView` | `options: object` | `Promise<unknown>` | Perform the browser runtime operation: rehydrate selected view. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L895) | `applySelectedSession` | `value: unknown` | `unknown` | Perform the browser runtime operation: apply selected session. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L906) | `loadWorkspaces` | `selected: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load workspaces. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L925) | `switchSession` | `selected: unknown, { agentId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: switch session. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1002) | `start` | `message: unknown, images: unknown, targetSession: unknown, files: unknown, targetAgent: unknown` | `Promise<unknown>` | Perform the browser runtime operation: start. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1070) | `clearCompactStatus` | `None` | `unknown` | Perform the browser runtime operation: clear compact status. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1071) | `scheduleCompactionRender` | `key: unknown` | `unknown` | Perform the browser runtime operation: schedule compaction render. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1079) | `compactCardEvent` | `event: unknown, manual: unknown` | `unknown` | Perform the browser runtime operation: compact card event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1096) | `pushTraceEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: push trace event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1100) | `indexTraceEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: index trace event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1105) | `rebuildTraceEventIndex` | `None` | `unknown` | Perform the browser runtime operation: rebuild trace event index. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1117) | `handleEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1284) | `finish` | `None` | `unknown` | Perform the browser runtime operation: finish. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1295) | `showSlashHelp` | `None` | `unknown` | Perform the browser runtime operation: show slash help. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1311) | `sessionByName` | `name: unknown` | `unknown` | Perform the browser runtime operation: session by name. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1312) | `switchSessionByName` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: switch session by name. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1318) | `deleteSessionByName` | `name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete session by name. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1323) | `runStop` | `None` | `Promise<unknown>` | Perform the browser runtime operation: run stop. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1333) | `runForceStop` | `None` | `Promise<unknown>` | Perform the browser runtime operation: run force stop. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1344) | `runCompact` | `agent: unknown` | `Promise<unknown>` | Perform the browser runtime operation: run compact. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1379) | `handleCompactStage` | `record: unknown, startedSession: unknown, requestedAgent: unknown` | `unknown` | Perform the browser runtime operation: handle compact stage. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1413) | `dispatchSlashCommand` | `parsed: unknown` | `unknown` | Perform the browser runtime operation: dispatch slash command. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1419) | `applyRunGraphEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: apply run graph event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1441) | `handleRunGraphEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: handle run graph event. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1452) | `connectRunGraphEvents` | `None` | `unknown` | Perform the browser runtime operation: connect run graph events. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1453) | `connectLifecycleEvents` | `None` | `unknown` | Perform the browser runtime operation: connect lifecycle events. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1454) | `restoreRunState` | `resumeCursor: unknown` | `Promise<unknown>` | Perform the browser runtime operation: restore run state. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1489) | `loadContextOrder` | `options: object` | `Promise<unknown>` | Perform the browser runtime operation: load context order. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1510) | `contextOrderFailure` | `message: unknown` | `unknown` | Perform the browser runtime operation: context order failure. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1516) | `persistContextOrder` | `priorities: unknown, loaded: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist context order. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1529) | `saveContextOrder` | `rows: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save context order. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1547) | `reorderContextBlocks` | `from: unknown, to: unknown` | `unknown` | Perform the browser runtime operation: reorder context blocks. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1560) | `applyContextOrder` | `None` | `Promise<unknown>` | Perform the browser runtime operation: apply context order. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1579) | `resetContextOrder` | `None` | `Promise<unknown>` | Perform the browser runtime operation: reset context order. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1668) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1727) | `refreshAgentSelector` | `None` | `unknown` | Perform the browser runtime operation: refresh agent selector. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1729) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1738) | `hasUnsavedDraft` | `None` | `unknown` | Perform the browser runtime operation: has unsaved draft. |
| [controllers/session-pane-controller.js](controllers/session-pane-controller.js#L1743) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [controllers/session-pane-cursor.test.mjs](controllers/session-pane-cursor.test.mjs#L19) | `section` | `startMarker: unknown, endMarker: unknown` | `unknown` | Perform the browser runtime operation: section. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L10) | `createSettingsController` | `options: object` | `unknown` | Perform the browser runtime operation: create settings controller. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L17) | `restore` | `context: unknown` | `Promise<unknown>` | Perform the browser runtime operation: restore. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L23) | `persist` | `overrides: unknown, context: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L29) | `loadTools` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load tools. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L33) | `loadContextCatalog` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load context catalog. |
| [controllers/settings-controller.js](controllers/settings-controller.js#L39) | `loadPreferences` | `sessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load preferences. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L29) | `createSettingsShell` | `options: object` | `unknown` | Perform the browser runtime operation: create settings shell. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L31) | `lookup` | `id: unknown` | `unknown` | Perform the browser runtime operation: lookup. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L32) | `value` | `id: unknown` | `unknown` | Perform the browser runtime operation: value. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L35) | `activePane` | `None` | `unknown` | Perform the browser runtime operation: active pane. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L36) | `resolvePane` | `pane: unknown` | `unknown` | Perform the browser runtime operation: resolve pane. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L37) | `isPaneActive` | `pane: unknown` | `unknown` | Perform the browser runtime operation: is pane active. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L42) | `getSessionId` | `pane: unknown` | `unknown` | Perform the browser runtime operation: get session id. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L43) | `getConnectorId` | `pane: unknown` | `unknown` | Perform the browser runtime operation: get connector id. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L44) | `setConnectorId` | `next: unknown, pane: unknown` | `unknown` | Perform the browser runtime operation: set connector id. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L45) | `getCurrentProfile` | `pane: unknown` | `unknown` | Perform the browser runtime operation: get current profile. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L46) | `setCurrentProfile` | `profile: unknown, pane: unknown` | `unknown` | Perform the browser runtime operation: set current profile. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L47) | `hasSelectedSession` | `pane: unknown` | `unknown` | Perform the browser runtime operation: has selected session. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L51) | `refreshComposer` | `pane: unknown` | `unknown` | Perform the browser runtime operation: refresh composer. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L111) | `getRunConfig` | `pane: unknown` | `unknown` | Perform the browser runtime operation: get run config. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L143) | `persistedFields` | `ids: unknown` | `unknown` | Perform the browser runtime operation: persisted fields. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L152) | `profileSettings` | `overrides: unknown, pane: unknown` | `unknown` | Perform the browser runtime operation: profile settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L188) | `profilePayload` | `overrides: unknown, pane: unknown` | `unknown` | Perform the browser runtime operation: profile payload. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L190) | `profileUrl` | `pane: unknown, targetSessionId: unknown, explicitPane: unknown` | `unknown` | Perform the browser runtime operation: profile url. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L201) | `saveSessionConnectorPreference` | `id: unknown, target: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save session connector preference. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L206) | `applyProfile` | `profile: unknown, pane: unknown, targetSessionId: unknown, explicitPane: unknown` | `unknown` | Perform the browser runtime operation: apply profile. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L232) | `persistSettings` | `overrides: unknown, pane: unknown` | `Promise<unknown>` | Perform the browser runtime operation: persist settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L238) | `restoreSettings` | `pane: unknown, { targetSessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: restore settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L247) | `bindSettingsPersistence` | `None` | `unknown` | Perform the browser runtime operation: bind settings persistence. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L261) | `loadToolRegistry` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load tool registry. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L281) | `catalogLabel` | `kind: unknown, id: unknown, field: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: catalog label. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L288) | `rebuildToolRegistryGroups` | `None` | `unknown` | Perform the browser runtime operation: rebuild tool registry groups. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L301) | `renderToolPermissions` | `policy: unknown` | `unknown` | Perform the browser runtime operation: render tool permissions. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L330) | `applyToolPermission` | `options: object` | `Promise<unknown>` | Perform the browser runtime operation: apply tool permission. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L346) | `providerLabel` | `provider: unknown` | `unknown` | Perform the browser runtime operation: provider label. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L348) | `updateProviderHint` | `None` | `unknown` | Perform the browser runtime operation: update provider hint. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L359) | `applyProviderPreset` | `None` | `unknown` | Perform the browser runtime operation: apply provider preset. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L371) | `updateModelSummary` | `None` | `unknown` | Perform the browser runtime operation: update model summary. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L383) | `selectedMemorySessions` | `pane: unknown` | `unknown` | Perform the browser runtime operation: selected memory sessions. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L390) | `renderMemorySessionPicker` | `pane: unknown` | `unknown` | Perform the browser runtime operation: render memory session picker. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L420) | `markConnectorDirty` | `None` | `unknown` | Perform the browser runtime operation: mark connector dirty. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L423) | `selectConnector` | `id: unknown, { persist: unknown, pane: unknown` | `Promise<unknown>` | Perform the browser runtime operation: select connector. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L438) | `loadConnectors` | `selected: unknown, pane: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load connectors. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L455) | `connectorPayload` | `name: unknown` | `unknown` | Perform the browser runtime operation: connector payload. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L461) | `openSettings` | `section: unknown` | `unknown` | Perform the browser runtime operation: open settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L468) | `openConnectorDialog` | `None` | `unknown` | Perform the browser runtime operation: open connector dialog. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L470) | `openAgentProfile` | `targetSessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: open agent profile. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L479) | `showSettingsSection` | `section: unknown` | `unknown` | Perform the browser runtime operation: show settings section. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L489) | `loadProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load providers. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L500) | `contextHandlerLabel` | `spec: unknown` | `unknown` | Perform the browser runtime operation: context handler label. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L506) | `contextSettingValue` | `handlerId: unknown, key: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: context setting value. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L510) | `renderContextHandlerSettings` | `spec: unknown` | `unknown` | Perform the browser runtime operation: render context handler settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L524) | `collectContextSettings` | `None` | `unknown` | Perform the browser runtime operation: collect context settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L543) | `renderContextHandlerOptions` | `None` | `unknown` | Perform the browser runtime operation: render context handler options. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L558) | `loadContextHandlers` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load context handlers. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L562) | `confirmConnectorLeave` | `None` | `unknown` | Perform the browser runtime operation: confirm connector leave. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L567) | `finish` | `choice: unknown` | `unknown` | Perform the browser runtime operation: finish. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L568) | `save` | `None` | `unknown` | Perform the browser runtime operation: save. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L569) | `discard` | `None` | `unknown` | Perform the browser runtime operation: discard. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L570) | `cancel` | `None` | `unknown` | Perform the browser runtime operation: cancel. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L571) | `escape` | `event: unknown` | `unknown` | Perform the browser runtime operation: escape. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L572) | `cleanup` | `None` | `unknown` | Perform the browser runtime operation: cleanup. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L585) | `closeConnectorSettings` | `None` | `Promise<unknown>` | Perform the browser runtime operation: close connector settings. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L589) | `ensureConnectorWorkspace` | `None` | `unknown` | Perform the browser runtime operation: ensure connector workspace. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L627) | `ensureModelPicker` | `None` | `unknown` | Perform the browser runtime operation: ensure model picker. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L640) | `init` | `None` | `unknown` | Perform the browser runtime operation: init. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L682) | `localeChanged` | `None` | `unknown` | Perform the browser runtime operation: locale changed. |
| [controllers/settings-shell-controller.js](controllers/settings-shell-controller.js#L694) | `prepareLocale` | `None` | `unknown` | Perform the browser runtime operation: prepare locale. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L3) | `streamRoundKey` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: stream round key. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L8) | `toolKey` | `data: unknown` | `unknown` | Perform the browser runtime operation: tool key. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L14) | `createStreamController` | `options: object` | `unknown` | Perform the browser runtime operation: create stream controller. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L19) | `stateFor` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: state for. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L38) | `flush` | `None` | `unknown` | Perform the browser runtime operation: flush. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L51) | `schedule` | `state: unknown` | `unknown` | Perform the browser runtime operation: schedule. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L56) | `updateDelta` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: update delta. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L79) | `updateTool` | `agent: unknown, data: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: update tool. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L92) | `updateToolBatch` | `agent: unknown, data: unknown, completed: unknown` | `unknown` | Perform the browser runtime operation: update tool batch. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L105) | `remove` | `key: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: remove. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L113) | `settle` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: settle. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L120) | `discardAgent` | `agent: unknown` | `unknown` | Perform the browser runtime operation: discard agent. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L126) | `clear` | `None` | `unknown` | Perform the browser runtime operation: clear. |
| [controllers/stream-controller.js](controllers/stream-controller.js#L132) | `reset` | `None` | `unknown` | Perform the browser runtime operation: reset. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L23) | `createWorkspaceController` | `None` | `unknown` | Perform the browser runtime operation: create workspace controller. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L31) | `groupExists` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: group exists. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L36) | `defaultExpandedGroups` | `None` | `unknown` | Perform the browser runtime operation: default expanded groups. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L44) | `materializeExpanded` | `None` | `unknown` | Perform the browser runtime operation: materialize expanded. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L49) | `reconcile` | `desiredSelectedId: unknown` | `unknown` | Perform the browser runtime operation: reconcile. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L70) | `refresh` | `desiredSelectedId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L87) | `selectSession` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: select session. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L95) | `selectGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: select group. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L106) | `toggleGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: toggle group. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L111) | `createProject` | `name: unknown, projectId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: create project. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L122) | `deleteProject` | `projectId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: delete project. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L129) | `renameSession` | `sessionId: unknown, name: unknown` | `Promise<unknown>` | Perform the browser runtime operation: rename session. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L135) | `moveSession` | `sessionId: unknown, targetGroupId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: move session. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L147) | `setPin` | `targetType: unknown, targetId: unknown, pinned: unknown` | `Promise<unknown>` | Perform the browser runtime operation: set pin. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L153) | `reorderPins` | `items: unknown` | `Promise<unknown>` | Perform the browser runtime operation: reorder pins. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L159) | `getSessions` | `None` | `unknown` | Perform the browser runtime operation: get sessions. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L161) | `getProjects` | `None` | `unknown` | Perform the browser runtime operation: get projects. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L162) | `getPins` | `None` | `unknown` | Perform the browser runtime operation: get pins. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L163) | `getSelectedSessionId` | `None` | `unknown` | Perform the browser runtime operation: get selected session id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L164) | `getActiveGroupId` | `None` | `unknown` | Perform the browser runtime operation: get active group id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L165) | `getExpandedGroups` | `None` | `unknown` | Perform the browser runtime operation: get expanded groups. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L166) | `getDefaultNewSessionProjectId` | `None` | `unknown` | Perform the browser runtime operation: get default new session project id. |
| [controllers/workspace-controller.js](controllers/workspace-controller.js#L167) | `isKnownGroup` | `groupId: unknown` | `unknown` | Perform the browser runtime operation: is known group. |
| [external-agents.js](external-agents.js#L6) | `$` | `id: unknown` | `unknown` | Perform the browser runtime operation: $. |
| [external-agents.js](external-agents.js#L9) | `request` | `path: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: request. |
| [external-agents.js](external-agents.js#L11) | `feedback` | `message: unknown, kind: unknown` | `unknown` | Perform the browser runtime operation: feedback. |
| [external-agents.js](external-agents.js#L13) | `button` | `label: unknown, handler: unknown, disabled: unknown` | `unknown` | Perform the browser runtime operation: button. |
| [external-agents.js](external-agents.js#L15) | `renderProviders` | `None` | `unknown` | Perform the browser runtime operation: render providers. |
| [external-agents.js](external-agents.js#L26) | `loadProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load providers. |
| [external-agents.js](external-agents.js#L28) | `autoDetectProviders` | `None` | `Promise<unknown>` | Perform the browser runtime operation: auto detect providers. |
| [external-agents.js](external-agents.js#L30) | `selectProvider` | `providerId: unknown` | `unknown` | Perform the browser runtime operation: select provider. |
| [external-agents.js](external-agents.js#L34) | `paintSourceDetail` | `provider: unknown` | `unknown` | Perform the browser runtime operation: paint source detail. |
| [external-agents.js](external-agents.js#L38) | `discoverSessions` | `None` | `Promise<unknown>` | Perform the browser runtime operation: discover sessions. |
| [external-agents.js](external-agents.js#L40) | `renderSessions` | `None` | `unknown` | Perform the browser runtime operation: render sessions. |
| [external-agents.js](external-agents.js#L42) | `reviewDiscoveredSession` | `session: unknown` | `unknown` | Perform the browser runtime operation: review discovered session. |
| [external-agents.js](external-agents.js#L44) | `readTranscriptFile` | `None` | `Promise<unknown>` | Perform the browser runtime operation: read transcript file. |
| [external-agents.js](external-agents.js#L46) | `previewFileImport` | `None` | `Promise<unknown>` | Perform the browser runtime operation: preview file import. |
| [external-agents.js](external-agents.js#L48) | `renderReport` | `report: unknown` | `unknown` | Perform the browser runtime operation: render report. |
| [external-agents.js](external-agents.js#L50) | `commitImport` | `None` | `Promise<unknown>` | Perform the browser runtime operation: commit import. |
| [external-agents.js](external-agents.js#L52) | `chooseImportDirectory` | `None` | `Promise<unknown>` | Perform the browser runtime operation: choose import directory. |
| [external-agents.js](external-agents.js#L62) | `boot` | `None` | `Promise<unknown>` | Perform the browser runtime operation: boot. |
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
| [panes/pane-context.js](panes/pane-context.js#L34) | `createPaneContext` | `options: object` | `unknown` | Perform the browser runtime operation: create pane context. |
| [panes/pane-context.js](panes/pane-context.js#L54) | `el` | `id: unknown` | `unknown` | Perform the browser runtime operation: el. |
| [panes/pane-context.js](panes/pane-context.js#L56) | `isActivePane` | `None` | `unknown` | Perform the browser runtime operation: is active pane. |
| [panes/pane-context.js](panes/pane-context.js#L72) | `query` | `id: unknown` | `unknown` | Perform the browser runtime operation: query. |
| [panes/pane-context.js](panes/pane-context.js#L83) | `isSecondaryPane` | `None` | `unknown` | Perform the browser runtime operation: is secondary pane. |
| [panes/pane-context.js](panes/pane-context.js#L85) | `composedEl` | `id: unknown` | `unknown` | Perform the browser runtime operation: composed el. |
| [panes/pane-context.js](panes/pane-context.js#L91) | `ifActive` | `fn: unknown` | `unknown` | Perform the browser runtime operation: if active. |
| [panes/pane-context.js](panes/pane-context.js#L97) | `setStatus` | `text: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: set status. |
| [panes/pane-context.js](panes/pane-context.js#L108) | `setWorkspaceIndicator` | `id: unknown, status: unknown` | `unknown` | Perform the browser runtime operation: set workspace indicator. |
| [panes/pane-context.js](panes/pane-context.js#L122) | `updatePaneIndicators` | `views: unknown` | `unknown` | Perform the browser runtime operation: update pane indicators. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L29) | `imageReferences` | `images: unknown` | `unknown` | Perform the browser runtime operation: image references. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L33) | `liveTools` | `data: unknown` | `unknown` | Perform the browser runtime operation: live tools. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L51) | `terminalErrorText` | `value: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: terminal error text. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L62) | `terminatedCardFromEvent` | `event: unknown` | `unknown` | Perform the browser runtime operation: terminated card from event. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L105) | `terminatedCardKey` | `card: unknown, event: unknown` | `unknown` | Perform the browser runtime operation: terminated card key. |
| [panes/pane-view-model.js](panes/pane-view-model.js#L109) | `messageForChat` | `message: unknown` | `unknown` | Perform the browser runtime operation: message for chat. |
| [panes/pane-view-model.test.mjs](panes/pane-view-model.test.mjs#L21) | `deepFreeze` | `value: unknown` | `unknown` | Perform the browser runtime operation: deep freeze. |
| [plugins.js](plugins.js#L73) | `_warn` | `plugin: unknown, message: unknown` | `unknown` | Perform the browser runtime operation: warn. |
| [plugins.js](plugins.js#L77) | `_validName` | `name: unknown` | `unknown` | Perform the browser runtime operation: valid name. |
| [plugins.js](plugins.js#L83) | `_safeId` | `value: unknown` | `unknown` | Perform the browser runtime operation: safe id. |
| [plugins.js](plugins.js#L90) | `_validPanelIcon` | `value: unknown` | `unknown` | Perform the browser runtime operation: valid panel icon. |
| [plugins.js](plugins.js#L102) | `_applyPanelIcon` | `button: unknown, pluginName: unknown, icon: unknown` | `unknown` | Perform the browser runtime operation: apply panel icon. |
| [plugins.js](plugins.js#L129) | `_assertLoaded` | `plugin: unknown` | `unknown` | Perform the browser runtime operation: assert loaded. |
| [plugins.js](plugins.js#L138) | `_injectScript` | `src: unknown, pluginName: unknown` | `unknown` | Perform the browser runtime operation: inject script. |
| [plugins.js](plugins.js#L150) | `_injectStylesheet` | `src: unknown, pluginName: unknown` | `unknown` | Perform the browser runtime operation: inject stylesheet. |
| [plugins.js](plugins.js#L162) | `_pluginAssetUrl` | `pluginName: unknown, asset: unknown` | `unknown` | Perform the browser runtime operation: plugin asset url. |
| [plugins.js](plugins.js#L166) | `_loadPluginAssets` | `plugin: unknown` | `Promise<unknown>` | Perform the browser runtime operation: load plugin assets. |
| [plugins.js](plugins.js#L190) | `unloadPlugin` | `pluginName: unknown` | `unknown` | Perform the browser runtime operation: unload plugin. |
| [plugins.js](plugins.js#L211) | `_panelContainers` | `None` | `unknown` | Perform the browser runtime operation: panel containers. |
| [plugins.js](plugins.js#L218) | `_fillPanel` | `body: unknown, render: unknown` | `unknown` | Perform the browser runtime operation: fill panel. |
| [plugins.js](plugins.js#L228) | `_renderPanel` | `registration: unknown` | `unknown` | Perform the browser runtime operation: render panel. |
| [plugins.js](plugins.js#L283) | `_panelFieldControl` | `field: unknown` | `unknown` | Perform the browser runtime operation: panel field control. |
| [plugins.js](plugins.js#L329) | `_panelFieldValue` | `field: unknown, control: unknown` | `unknown` | Perform the browser runtime operation: panel field value. |
| [plugins.js](plugins.js#L343) | `_panelVisibilityMatch` | `condition: unknown, values: unknown` | `unknown` | Perform the browser runtime operation: panel visibility match. |
| [plugins.js](plugins.js#L367) | `_registerDeclarativePanel` | `plugin: unknown, panel: unknown` | `unknown` | Perform the browser runtime operation: register declarative panel. |
| [plugins.js](plugins.js#L388) | `readPanelValues` | `None` | `unknown` | Perform the browser runtime operation: read panel values. |
| [plugins.js](plugins.js#L400) | `updatePanelVisibility` | `None` | `unknown` | Perform the browser runtime operation: update panel visibility. |
| [plugins.js](plugins.js#L472) | `_createBridge` | `None` | `unknown` | Perform the browser runtime operation: create bridge. |
| [plugins.js](plugins.js#L594) | `loadPlugins` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load plugins. |
| [plugins.js](plugins.js#L632) | `initPlugins` | `None` | `Promise<unknown>` | Perform the browser runtime operation: init plugins. |
| [plugins.test.mjs](plugins.test.mjs#L48) | `walk` | `node: unknown` | `unknown` | Perform the browser runtime operation: walk. |
| [plugins.test.mjs](plugins.test.mjs#L91) | `bootPanel` | `panel: unknown` | `Promise<unknown>` | Perform the browser runtime operation: boot panel. |
| [plugins.test.mjs](plugins.test.mjs#L134) | `submit` | `None` | `Promise<unknown>` | Perform the browser runtime operation: submit. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L16) | `request` | `url: unknown, options: unknown` | `unknown` | Perform the browser runtime operation: request. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L23) | `createEventStream` | `url: unknown` | `unknown` | Perform the browser runtime operation: create event stream. |
| [runtime/backend-bridge.js](runtime/backend-bridge.js#L26) | `openEventStream` | `url: unknown, { onMessage: unknown, onError: unknown, onOpen }: unknown` | `unknown` | Perform the browser runtime operation: open event stream. |
| [runtime/connector-api.js](runtime/connector-api.js#L2) | `listConnectors` | `None` | `unknown` | Perform the browser runtime operation: list connectors. |
| [runtime/connector-api.js](runtime/connector-api.js#L6) | `createConnector` | `payload: unknown` | `unknown` | Perform the browser runtime operation: create connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L10) | `updateConnector` | `id: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: update connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L14) | `deleteConnector` | `id: unknown` | `unknown` | Perform the browser runtime operation: delete connector. |
| [runtime/connector-api.js](runtime/connector-api.js#L20) | `fetchModels` | `payload: unknown` | `unknown` | Perform the browser runtime operation: fetch models. |
| [runtime/connector-api.js](runtime/connector-api.js#L25) | `testConnector` | `payload: unknown` | `unknown` | Perform the browser runtime operation: test connector. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L3) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L8) | `getAgents` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get agents. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L10) | `getGraph` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L11) | `getGraphOptional` | `sessionId: unknown` | `Promise<unknown>` | Perform the browser runtime operation: get graph optional. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L18) | `getGraphInfo` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get graph info. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L19) | `getWorkflow` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get workflow. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L20) | `getPlan` | `sessionId: unknown, agent: unknown` | `unknown` | Perform the browser runtime operation: get plan. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L21) | `getTrace` | `sessionId: unknown, cursor: unknown` | `unknown` | Perform the browser runtime operation: get trace. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L22) | `getUsage` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get usage. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L23) | `getContext` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: get context. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L30) | `previewContext` | `sessionId: unknown, agentId: unknown, { message: unknown, contextHandler: unknown` | `unknown` | Perform the browser runtime operation: preview context. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L35) | `getContextBlocks` | `sessionId: unknown, agentId: unknown, { contextHandler: unknown, fresh: unknown` | `unknown` | Perform the browser runtime operation: get context blocks. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L47) | `getCompactionInput` | `sessionId: unknown, agentId: unknown` | `unknown` | Perform the browser runtime operation: get compaction input. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L48) | `getCalls` | `sessionId: unknown, agentId: unknown, { executionId: unknown, limit: unknown` | `unknown` | Perform the browser runtime operation: get calls. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L53) | `getContextGraph` | `sessionId: unknown, agentId: unknown, refresh: unknown` | `unknown` | Perform the browser runtime operation: get context graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L54) | `addGraphAgent` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: add graph agent. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L55) | `connectGraphNodes` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: connect graph nodes. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L56) | `setGraphMapper` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: set graph mapper. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L57) | `setGraphRouter` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: set graph router. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L58) | `removeGraphAgent` | `sessionId: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: remove graph agent. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L59) | `disconnectGraphNodes` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: disconnect graph nodes. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L62) | `saveWorkflow` | `sessionId: unknown, workflow: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save workflow. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L80) | `getExecutionGraph` | `sessionId: unknown, executionId: unknown` | `unknown` | Perform the browser runtime operation: get execution graph. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L82) | `listAgentTasks` | `sessionId: unknown, agentId: unknown, executionId: unknown, before: unknown` | `unknown` | Perform the browser runtime operation: list agent tasks. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L88) | `getAgentTask` | `sessionId: unknown, agentId: unknown, taskId: unknown, executionId: unknown` | `unknown` | Perform the browser runtime operation: get agent task. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L92) | `getTraceCall` | `sessionId: unknown, callId: unknown` | `unknown` | Perform the browser runtime operation: get trace call. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L94) | `getTraceRequest` | `sessionId: unknown, attemptId: unknown` | `unknown` | Perform the browser runtime operation: get trace request. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L95) | `getTraceStreams` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: get trace streams. |
| [runtime/inspector-api.js](runtime/inspector-api.js#L96) | `getTraceStream` | `sessionId: unknown, streamId: unknown, afterByte: unknown` | `unknown` | Perform the browser runtime operation: get trace stream. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L3) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L8) | `listMcpServers` | `None` | `unknown` | Perform the browser runtime operation: list mcp servers. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L12) | `listMcpBindings` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: list mcp bindings. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L16) | `saveMcpBindings` | `sessionId: unknown, bindings: unknown` | `unknown` | Perform the browser runtime operation: save mcp bindings. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L20) | `saveMcpServer` | `id: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: save mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L24) | `deleteMcpServer` | `id: unknown` | `unknown` | Perform the browser runtime operation: delete mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L28) | `probeMcpServer` | `id: unknown` | `unknown` | Perform the browser runtime operation: probe mcp server. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L32) | `connectMcpOauth` | `id: unknown, redirectUri: unknown` | `unknown` | Perform the browser runtime operation: connect mcp oauth. |
| [runtime/mcp-api.js](runtime/mcp-api.js#L36) | `disconnectMcpOauth` | `id: unknown` | `unknown` | Perform the browser runtime operation: disconnect mcp oauth. |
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
| [runtime/run-api.js](runtime/run-api.js#L8) | `resolveMcpApproval` | `sessionId: unknown, payload: unknown` | `unknown` | Perform the browser runtime operation: resolve mcp approval. |
| [runtime/run-api.js](runtime/run-api.js#L11) | `openCompactionStream` | `sessionId: unknown, agent: unknown` | `unknown` | Perform the browser runtime operation: open compaction stream. |
| [runtime/session-api.js](runtime/session-api.js#L3) | `sessionPath` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session path. |
| [runtime/session-api.js](runtime/session-api.js#L8) | `listSessions` | `None` | `unknown` | Perform the browser runtime operation: list sessions. |
| [runtime/session-api.js](runtime/session-api.js#L12) | `createSession` | `options: object` | `unknown` | Perform the browser runtime operation: create session. |
| [runtime/session-api.js](runtime/session-api.js#L18) | `moveSessionProject` | `sessionId: unknown, projectId: unknown` | `unknown` | Perform the browser runtime operation: move session project. |
| [runtime/session-api.js](runtime/session-api.js#L21) | `renameSession` | `sessionId: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: rename session. |
| [runtime/session-api.js](runtime/session-api.js#L25) | `deleteSession` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: delete session. |
| [runtime/session-api.js](runtime/session-api.js#L38) | `archiveFilename` | `disposition: unknown, fallback: unknown` | `unknown` | Perform the browser runtime operation: archive filename. |
| [runtime/session-api.js](runtime/session-api.js#L53) | `exportSession` | `sessionId: unknown` | `unknown` | Perform the browser runtime operation: export session. |
| [runtime/session-api.js](runtime/session-api.js#L64) | `previewSessionImport` | `file: unknown` | `unknown` | Perform the browser runtime operation: preview session import. |
| [runtime/session-api.js](runtime/session-api.js#L76) | `commitSessionImport` | `importId: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: commit session import. |
| [runtime/session-api.js](runtime/session-api.js#L88) | `discardSessionImport` | `importId: unknown` | `unknown` | Perform the browser runtime operation: discard session import. |
| [runtime/session-api.js](runtime/session-api.js#L92) | `uploadSessionImage` | `sessionId: unknown, file: unknown` | `unknown` | Perform the browser runtime operation: upload session image. |
| [runtime/session-api.js](runtime/session-api.js#L101) | `uploadSessionArtifact` | `sessionId: unknown, file: unknown` | `unknown` | Perform the browser runtime operation: upload session artifact. |
| [runtime/session-api.js](runtime/session-api.js#L122) | `listMessages` | `sessionId: unknown, { agent: unknown, before: unknown, limit: unknown` | `unknown` | Perform the browser runtime operation: list messages. |
| [runtime/session-api.js](runtime/session-api.js#L128) | `sessionResource` | `sessionId: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: session resource. |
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
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L39) | `receive` | `agent: unknown, data: unknown` | `unknown` | Perform the browser runtime operation: receive. |
| [runtime/trace-stream-reader.js](runtime/trace-stream-reader.js#L50) | `refresh` | `None` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [slash.js](slash.js#L26) | `isWhitespace` | `ch: unknown` | `unknown` | Perform the browser runtime operation: is whitespace. |
| [slash.js](slash.js#L32) | `tokenize` | `input: unknown` | `unknown` | Perform the browser runtime operation: tokenize. |
| [slash.js](slash.js#L74) | `parseSlashCommand` | `line: unknown` | `unknown` | Perform the browser runtime operation: parse slash command. |
| [slash.js](slash.js#L175) | `slashAvailability` | `entry: unknown, state: unknown` | `unknown` | Perform the browser runtime operation: slash availability. |
| [slash.js](slash.js#L198) | `slashPaletteState` | `value: unknown, caret: unknown` | `unknown` | Perform the browser runtime operation: slash palette state. |
| [slash.js](slash.js#L248) | `applySlashSuggestion` | `value: unknown, state: unknown, match: unknown` | `unknown` | Perform the browser runtime operation: apply slash suggestion. |
| [slash.test.js](slash.test.js#L73) | `byName` | `name: unknown` | `unknown` | Perform the browser runtime operation: by name. |
| [state/workspace-model.js](state/workspace-model.js#L18) | `isSessionMovable` | `session: unknown` | `unknown` | Perform the browser runtime operation: is session movable. |
| [state/workspace-model.js](state/workspace-model.js#L23) | `groupKeyForSession` | `session: unknown` | `unknown` | Perform the browser runtime operation: group key for session. |
| [state/workspace-model.js](state/workspace-model.js#L28) | `isKnownGroup` | `projects: unknown, groupId: unknown` | `unknown` | Perform the browser runtime operation: is known group. |
| [state/workspace-model.js](state/workspace-model.js#L34) | `activeProjects` | `projects: unknown` | `unknown` | Perform the browser runtime operation: active projects. |
| [state/workspace-model.js](state/workspace-model.js#L43) | `defaultNewSessionProjectId` | `projects: unknown, activeGroupId: unknown` | `unknown` | Perform the browser runtime operation: default new session project id. |
| [state/workspace-model.js](state/workspace-model.js#L53) | `reconcileActiveGroup` | `options: object` | `unknown` | Perform the browser runtime operation: reconcile active group. |
| [ui/icons.js](ui/icons.js#L58) | `icon` | `name: unknown` | `unknown` | Perform the browser runtime operation: icon. |
| [ui/icons.js](ui/icons.js#L76) | `hydrateIcons` | `root: unknown` | `unknown` | Perform the browser runtime operation: hydrate icons. |
| [ui/icons.js](ui/icons.js#L96) | `setIcon` | `host: unknown, name: unknown` | `unknown` | Perform the browser runtime operation: set icon. |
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
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L14) | `FakeNode` | `unknown` | `object` | Provide `FakeNode` browser-side state and behavior. |
| [controllers/session-dialogs-controller.test.mjs](controllers/session-dialogs-controller.test.mjs#L64) | `FakeOption` | `unknown` | `FakeNode` | Provide `FakeOption` browser-side state and behavior. |
| [plugins.test.mjs](plugins.test.mjs#L15) | `FakeNode` | `unknown` | `object` | Provide `FakeNode` browser-side state and behavior. |

<!-- END GENERATED SYMBOL MAP -->
