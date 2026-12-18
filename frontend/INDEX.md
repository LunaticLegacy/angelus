# frontend/ — Workbench INDEX

The workbench is a static browser client served by `angelus/api/__init__.py`.
Its mounted entry is `templates/index.html`, which loads `static/slash.js` and
`static/app-loader.js`; the loader retries the composition root `static/app.js`
when a localhost module request fails. Domain requests live under
`static/runtime/`, coordination under `static/controllers/`, and DOM rendering
under `static/components/` and `static/ui/`.

A selected `session_id` is the identity for Session operations. Browser
`localStorage` is limited to UI selection, theme, and local Notes state; it is
not Session, Agent, or credential authority.

| Path | Responsibility |
|---|---|
| [`templates/INDEX.md`](templates/INDEX.md) | SPA HTML shell and dialog/control IDs. |
| [`static/INDEX.md`](static/INDEX.md) | Active runtime, controllers, components and styles. |

## Current Boundary

Session selection, message history, connectors, run profiles, Inspector
resources, MCP, plugins, and run streams cross the runtime API modules. The
composition root coordinates shared Session, connector, profile, tool, agent,
and locale resources; components do not call backend URLs directly.

The global External Agent Hub dialog uses `/api/external-agents` to configure
adapter definitions and inspect health, declared capabilities, remote session
summaries, and capability-gated readable context descriptors. A selected
external context can be previewed as a credential-redacted portable package;
unsupported adapters surface their domain error rather than an empty result.

The Hub can explicitly scan local known Agent processes and show ephemeral
candidate cards. Scanning neither attaches to nor persists a discovered
process; a separate user action creates any durable definition.


## Connector workspace and model discovery

| Source | Responsibility |
|---|---|
| [static/components/connector-workspace.js](static/components/connector-workspace.js) | Connector list/search, independent editor identity/draft, unsaved save/discard/cancel, save/test/delete/apply feedback. |
| [static/components/model-picker.js](static/components/model-picker.js) | Visible remote model suggestions, explicit filtering, custom IDs and stale-response guards. Selection updates the draft/highlight and restores the complete candidate list. |
| [static/runtime/connector-api.js](static/runtime/connector-api.js) | Connector CRUD plus backend-only model discovery and model connection probe. |
| [static/INDEX.md](static/INDEX.md) | Composition, controllers, locale and detailed runtime route map. |
| [templates/INDEX.md](templates/INDEX.md) | Connector workspace DOM, model results and unsaved-changes dialog. |

Viewing and saving a connector never change the active Session binding. Only
“Use for this session” writes the Session preference. The temporary entry is an
unsaved draft and must be saved before assignment. A model probe is an explicit
small inference request; fetching model suggestions does not perform inference.
Stored credentials stay backend-owned; drafts are not saved by discovery/testing.

[Frontend checks](../scripts/INDEX.md) cover model selection and a temporary
Chromium workspace. [Backend tests](../tests/INDEX.md) cover discovery and probes.

## Agent workflow workspace

The sidebar six-button toolbar is replaced by the real workspace entry. The
[workspace component](static/components/agent-workspace.js) owns session-bound
base/draft state, complete workflow edits, change summaries, save/discard/cancel,
and active-execution locks. The [graph view](static/components/agent-graph-view.js)
only renders/selects nodes and dependency/delegation edges; it owns no network or scheduling.

The configuration view reads durable blueprints and commits through an If-Match
atomic workflow PUT. Execution history is read-only, using attempts plus the
execution-only graph projection; it never overlays current blueprint nodes or
opens current context as a historical snapshot. Availability and live execution
records refresh every two seconds while the panel is open. Closing stops polling.

See the [design and implementation record](../.modular/agent-workspace-design.md),
[backend contracts](../angelus/api/INDEX.md) and [acceptance script](../scripts/check_agent_workspace_browser.py).
Cache accounting IR v2 is [deferred](../.modular/cache-accounting-design.md); current correction is confined to Anthropic usage normalization.

## Context inspection

Agent context opens in the remembered tab, defaulting to Context. The current
request preview is read-only, with searchable message/tool navigation and a
selected-content reader; updates invite manual refresh. Raw requests and persisted
metadata remain available as auxiliary disclosures. The preview excludes the
composer draft and is not represented as an already dispatched request.

## Session archive entry and preview

The sidebar exposes an import action beside new Session, while each Session
action menu exposes export. The import dialog uploads `.angelus-session`
archives to the preview endpoint before commit, renders the returned metadata,
conflict and redaction warnings, and discards any staged upload on replacement,
cancel, Escape or failed commit. See the
[design and acceptance record](../docs/plans/2026-12-18-session-archive.md).

## Call inspection

The Calls tab now selects a current/latest or persisted execution and presents
primary rounds and internal calls in one searchable, filterable list. A selected
record opens input/output/tools/details; missing or truncated journal content is
explicit. Run configuration is an auxiliary disclosure. This uses durable read-only
APIs and never creates or resumes an execution.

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
