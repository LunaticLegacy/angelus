# frontend/templates/ — SPA Shell INDEX

| File | Responsibility |
|---|---|
| `index.html` | Workbench structure: Session sidebar, transcript/composer, stop controls, inspector and settings dialogs. Loads `static/app-loader.js`, which imports versioned `static/app.js`. |
| `external_agents.html` | Historic External Agent Hub shell; its backend route is not mounted in Phase 1. |

The IDs in `index.html` are the contract consumed by `static/app.js`. A cache
version change on the script reference is required whenever controller behavior
changes incompatibly with a previously served browser copy. The dual-pane startup
repair also advances the stylesheet URL, so a refreshed shell receives its layout
rules together with the new controllers. Session action menus and Agent split
controls also advance the stylesheet, controller graph and loader URLs together.

## Connector workspace shell

`index.html` now provides the connector list/search and detail editor, explicit
save/test/use/delete actions, visible model candidates, optional model-list URL,
and a save/discard/keep-editing dialog. Settings close/Escape is guarded by the
editor's unsaved state. The model ID remains editable without remote suggestions.
The right editor scrolls independently while its actions remain visible; narrow
screens stack list and detail. `app.css` and loader query versions change together.

The Agents graph toolbar is replaced by `open-agent-workspace`, a durable-workflow
summary and the `agent-workspace-dialog` / `agent-workspace-unsaved` shells. The
component owns their localized contents and unsaved-draft close guards.

## Context inspector shell

Tabs appear as Context / Calls / Compaction / Entity graph. `context-panel-prompt`
is mounted by `createContextReader`, which owns its internal data-cr controls;
app.js no longer relies on the former metadata-table/status element IDs. The
near-viewport dialog retains bounded navigation/body scroll areas and stacks them
on narrow screens. Empty entity graphs suppress the empty lower detail panels.

Context tab labels bind to stable tab identities, independently of their visual
order. The reader's raw-request disclosure includes an explicit complete-JSON copy
button, localized status and permission-denied fallback. Loader/component/cache
versions change together for this interaction update.

## Call reader shell

`context-panel-calls` is mounted by `createCallReader` and no longer contains the
old primary/internal table IDs. Internal controls use data-cl attributes: execution
selection and refresh, counts/usage, kind filters/search, navigation/detail panes,
and a run-configuration disclosure. Shared reader geometry becomes stacked on
narrow screens. Tab identity remains independent from translated labels.

## Project group and move session shell
`new-project-dialog`, `new-session-project` and `move-session-dialog` add project-group creation, new-Session ownership selection and moving an idle Session between project groups. The move dialog lists active projects plus the unassigned group, preselects the current group, disables submit for an unchanged target and surfaces conflict failures inline; app.js refreshes canonical workspace state after the PATCH response.

## Collapsed sidebar rail and navigation panel
`#sidebar-rail` provides the collapsed-state entries for new Session, Pinned,
Projects, Sessions, Agent, External Agent Hub, Settings and theme; expanded
sidebar blocks are hidden while collapsed. `#navigation-panel-backdrop` and
`#navigation-panel` mount beside the rail as temporary overlays that do not
reflow `main.main-panel`, with a near-full-width narrow-screen sheet.

## Session archive shell
`#import-session` opens `#import-session-dialog` with a file input, editable name, hidden preview summary/warnings and commit button. Each rendered Session menu carries `data-session-export`; `app-shell-controller` binds the import form and refreshes the Session list after a committed import.

## Session Agent navigation
The Agent selector is mounted inside the active recent-session row by session-list;
there is no permanent Agent strip in the template. `agent-location` is the compact
Session/Agent breadcrumb in the second main-panel track. Inactive Session rows
expose no Agent list/count; collapsed navigation retains the selected view.

Expanded Session navigation always exposes `agent-search`, including one-Agent
Sessions. All/Coordinator are pinned ahead of role groups; only Subagent rows
scroll internally. Search matches name/ID across groups without changing execution
scope; collapse preserves query and Session change clears it.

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

Pane headings reuse each pane's `agent-location` surface for position, full
Session/Agent identity and focus. Scroll overlays, chat and composer use pane-local
`data-pane-field` grid placement, including the secondary template without IDs.

New Session, new project group and move Session use `new-session-editor`,
`new-project-editor` and `move-session-editor` sections in the sidebar. Their
forms keep the existing field IDs, add disabled submission fieldsets, and remain
outside `recent-sessions` so navigation re-renders do not erase drafts. They are
not native dialogs; AppShell handles visibility, Escape, errors and focus.

MCP uses separate `mcp-server-form` and `mcp-binding-form` tab panels. Plugin
settings and information/permissions use mounted subpanels. Both integration pages
include narrow-layout back navigation and scoped feedback surfaces.
