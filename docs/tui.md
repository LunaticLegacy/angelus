# Angelus TUI — Terminal Workbench

`angelus tui` opens Angelus in the terminal as the **daily main workbench**:
select a session, send a task, watch the run, intervene (stop, steer, approve),
and inspect plans, Agents, trace, usage and notes without a browser. UI text is
English-native; data keeps its own language. The TUI is a Textual application
and an **HTTP/SSE client** of the same API the browser and desktop workbenches
use; it never imports `AngelusCore`, FastAPI routers or execution modules.

## Install

```bash
pip install "angelus[tui]"        # optional extra: textual>=8.0 + httpx>=0.27
```

Core dependencies are unchanged. Without the extra, `angelus tui` exits with
`TUI dependencies are unavailable: install with pip install "angelus[tui]"`.

## Launch

```bash
angelus tui                                          # attach to 127.0.0.1:8765, or start an embedded host
angelus tui --attach http://127.0.0.1:8765           # attach to a host running in another process
angelus tui --attach http://127.0.0.1:8765 --session session-123
angelus tui --host 0.0.0.0 --port 9000               # bind the embedded host elsewhere
angelus --state-dir /path/to/.angelus-state tui      # state root used by the embedded host
```

- `--attach URL` strips trailing `/` and probes `GET {URL}/api/version`; an
  unreachable host exits with a clear error. This path **never constructs
  `AngelusCore`** and never touches local state.
- Without `--attach`, the CLI probes `http://{host}:{port}/api/version` (0.5 s).
  A host that already answers is attached; otherwise the TUI opens first while
  an embedded Uvicorn server starts in a daemon thread on the same port. The
  workbench immediately shows `● starting host…` in the top bar/status bar and
  `Starting local Angelus host — this can take a few seconds.` in the empty
  Chat view. Bootstrap retries `GET /api/sessions` with short backoff for up to
  10 s, then shows a concrete timeout error with `:retry` / `:q`. A fatal host
  error (for example a port conflict) is reported immediately and stops the
  retry loop. Leaving the TUI stops Uvicorn and shuts the core down exactly
  once. The embedded host uses `--state-dir` / `ANGELUS_STATE_DIR` exactly
  like `angelus web`.
- `--session SESSION` selects the session shown at launch; otherwise the most
  recently active session is used.

## Interaction model

The workbench is a true Vim-style **modal** terminal UI. There is no leader
key: Normal mode binds ordinary characters to Vim motions and commands, while
Insert, Command (`:`), Search (`/` `?`) and elicitation editing accept IME
text (Chinese and other input methods).

- **Normal** is the default mode. Moving focus to the Composer does not enter
  Insert; press `i` or `a` to edit.
- **Insert** is Composer text entry. `Esc` or `Ctrl+[` returns to Normal and
  keeps the draft. `Enter` sends or steers; `Ctrl+J` / `Shift+Enter` insert a
  newline (`Alt+Enter` also works).
- **Visual** is item-level multi-selection in the session rail, Chat and
  Activity (`v`; `y` copies the selection; `v` or `Esc` exits).
- **Command** is the persistent one-row **bottom command line** opened by `:`
  or `F10`. It supports fuzzy completion, command history and `requires`
  validation without pushing a modal screen. **Search** (`/` and `?`) uses the
  same bottom line for the live filter in Chat or Activity; `Esc` restores the
  previous filter, focus and Normal mode. **Overlay** covers help,
  new-session, confirmation and the MCP approval queue.
- `Esc` cancels a pending count/prefix first, then leaves the current mode or
  overlay. Space is unbound in Normal mode.
- The bottom status bar shows the current mode and focused window; dynamic key
  hints show only keys valid for the current context. The command line is
  always reserved below it (one row) so the main panes never jump when prompts
  appear or disappear.

## Workbench (implemented)

- **S1 workbench**: top status bar, session rail, **Chat** primary center view,
  inspector and composer, plus a dynamic bottom key bar and toast line.
- **Session rail**: durable sessions with run status; `j/k` moves the item
  cursor, `Enter` switches, `v` enters Visual selection, `y` copies the current
  session or selection, `/` searches, and `:new`, `:b <name>`, `:bn`, `:bp`,
  `:ls` manage sessions. `:new` without a name opens the new-session modal.
- **Chat (center, default)**: the session conversation as user / assistant
  message blocks, with tool-call summaries inside assistant replies and compact
  notice rows for live status, errors, approvals and steers. Assistant messages
  render Markdown (headings, emphasis, inline/fenced code, lists, blockquotes,
  links, tables) into styled terminal text; user messages stay literal. While a
  run is active, `agent:stream_delta` frames from the ephemeral lifecycle
  channel append live content and reasoning to a `streaming…` assistant row,
  which is replaced by durable history once the run settles.
- **Activity (secondary center view)**: the full `events/combined` SSE stream
  (messages, tool calls, edits, plan changes, approvals, steers and errors).
  `[` / `]` switch Chat ↔ Activity from the center (an optional count repeats
  the switch; `2]` returns to the same center view), while `:chat` and
  `:events` switch explicitly. Chat and Activity share the same item cursor,
  Visual selection and filter behavior.
- **Inspector**: `Plan · Agents · Trace · Usage · Notes`; `[` / `]` cycle tabs
  and wrap at the ends, an optional count advances that many tabs (for example
  `2]`), and clicking a tab header switches it. Tabs currently use lazy
  placeholder content until their live data milestones land.
- **Composer**: multi-line input up to eight visible rows. In Insert mode
  `Enter` sends to the selected session (`POST /api/runs`) or steers while a run
  is active. A leading `/` runs a composer slash command (`/help`, `/new`,
  `/clear`, `/plan`, …; `/quit` / `/exit` leave the TUI), and `//` sends a
  literal leading slash. Quit spellings typed as the entire composer text
  (`:quit`, `:exit`, `:q`) are treated as local commands and are never sent to
  the model.
- **Run control**: `Ctrl+C` gracefully stops a running attempt, or quits when
  idle. `:stop` stops gracefully; `:force-stop` opens a confirmation overlay
  and `y`/`Enter` confirms. `:q` while running requires a second `:q`.
- **Bottom command line**: `:` in Normal mode or `F10` opens the persistent
  bottom command line; `/` and `?` open the same line for search. Completion
  candidates are anchored above the line (up to six rows) and do not steal
  focus. `Tab` completes the selected candidate, `Up` / `Down` select
  candidates or browse history when no candidates are present, and `Enter`
  executes / commits. Unknown, incomplete or blocked commands show an error in
  the statusline/toast and leave the line open for editing. `Esc` / `Ctrl+[`
  cancels, restores any search filter, and returns focus to the pane that
  opened it. IME text in the command line is preserved verbatim.
- **Async startup and refresh**: `angelus tui` never blocks its first paint on
  session loading or host startup. `:retry` reruns bootstrap after a timeout
  (including when an embedded host was still binding), and `:status` refreshes
  the active session's run status in the background. UI actions (send, steer,
  stop, session switch, session creation, approvals) run as background tasks so
  the workbench remains interactive while requests are in flight. Switch races
  are generation-guarded: late messages or status for an old session are
  discarded.
- **Help and detail overlays**: `F1` or `:help` opens the help overlay; `Enter`
  on a Chat/Activity item opens a read-only detail overlay.

## Approvals (MCP sampling / elicitation)

Angelus approvals are the blocking MCP `sampling` / `elicitation` requests
from the backend execution attempt, not a general confirmation gate for every
tool call. A request is delivered over the TUI's live `events/combined` SSE
stream as `mcp_approval_requested`; the backend waits at most 300 seconds and
requires a live SSE subscriber to accept a decision.

- A newly arriving approval automatically opens the **ApprovalOverlay** queue.
  `:approvals` opens the pending queue manually. Esc dismisses the overlay but
  keeps pending items; `:approvals` reopens them. `:approve <id> [--remember]`
  and `:reject <id>` provide ex-command resolution.
- Overlay keys: `y` allow once, `a` allow and remember for the rest of the
  attempt (only offered for `sampling`), `n` reject, `j/k` move through the
  queue, `Tab` / `Shift+Tab` move between elicitation fields, `i` edits the
  selected elicitation field, and `Esc` backs out of editing or dismisses the
  overlay without resolving.
- Sampling approvals show the declared `max_tokens` and other details.
  Elicitation approvals render only the server-declared fields; field edits
  accept IME text and are submitted with `Enter` or by leaving the field.
  `approval_decision_payload` strips undeclared keys from elicitation content.
- A successful decision calls `POST /api/runs/{session_id}/mcp-approvals/{id}`
  and removes the item from the queue, showing an `MCP approved: <id>` or
  `MCP rejected: <id>` toast. `mcp_approval_resolved` events, HTTP 404
  (expired/already resolved) and HTTP 409 (no active execution) also remove or
  dismiss stale items. A failed request keeps the item available for retry.
- Pending approvals are execution-scoped in memory on the backend and in the
  TUI store. They are not persisted across server restarts or a new attempt.

## Layout (160×48 reference)

```text
top bar      Project · Session · ● run status · elapsed · tokens · ⚠ approvals
left rail    Sessions · j/k move · Enter switch · v visual · y copy
chat         conversation history — user/assistant blocks + tool summaries
             [ / ] toggles to Activity: events/combined (tool calls · edits ·
             plans · approvals · steers · errors)
inspector    Plan · Agents · Trace · Usage · Notes  ([ / ] tabs, counts advance)
composer     NORMAL: i/a edit · INSERT: Enter send/steer · Ctrl+J newline
             : ex command line · / search in Normal · / slash in Composer
statusline   MODE · focused window · contextual key hints · toast
command line always reserved row; : / / ? prompts open here
```

## Keymap (modal)

### Global Normal mode

| Key | Action |
| --- | --- |
| `i` / `a` | Enter Composer Insert mode |
| `Esc` / `Ctrl+[` | Return to Normal; cancel pending count/prefix, Visual, Search or overlay |
| `:` / `F10` | Open the bottom ex-command line |
| `/` / `?` | Search / filter Chat or Activity in the bottom command line |
| `n` / `N` | Move to the next / previous matching item in the filtered view |
| `v` | Enter Visual mode in the rail, Chat or Activity |
| `y` | Copy the current item; in Visual mode copy the selected items |
| `j`/`k`, `↑`/`↓`, counts, `gg`/`G` | Move the item cursor or scroll the focused pane |
| `Ctrl+D` / `Ctrl+U`, `Ctrl+F` / `Ctrl+B` | Half-page / full-page movement |
| `Enter` | Activate the current item; in the rail switch sessions |
| `Ctrl+w h/j/k/l` | Move focus to the visible pane left / down / up / right |
| `Ctrl+w w` / `Ctrl+w o` | Cycle panes / zoom the focused pane |
| `[` / `]` + optional count | Previous / next tab (Center: Chat/Activity; Inspector: five tabs) |
| `Ctrl+C` | Gracefully stop a running attempt; otherwise quit |
| `F1` | Open the help overlay |
| `:q` | Quit (confirm again while a run is active) |

### Context keys

| Context | Keys |
| --- | --- |
| Session rail | `j/k` move · `Enter` switch · `v` Visual · `y` copy · `:` `:new` / `:b` / `:bn` / `:bp` / `:ls` |
| Chat / Activity | `j/k` item cursor · `Enter` detail · `v` Visual · `y` copy · `/` search · `[` / `]` Chat↔Activity · `G` bottom + follow |
| Inspector | `j/k` scroll · `[` / `]` tabs (counts advance) · `Ctrl+w o` zoom |
| Composer (Normal) | `i` / `a` edit · `:` ex command · `Tab` focus |
| Composer (Insert) | `Enter` send/steer · `Ctrl+J` / `Shift+Enter` newline · `Esc` / `Ctrl+[` Normal · `Tab` focus away |
| Overlays | `Esc` close / back · `j/k` move · `y` / `n` confirm or reject where applicable |

## Two command surfaces: `:` vs `/`

- `:` in Normal mode (or `F10`) opens the **bottom command line** (`:` prompt).
  It uses the same grouped registry, fuzzy-filters as you type, completes with
  `Tab`, and runs global actions. Inside the Composer in Insert mode, `:` is
  literal text; press `Esc` first or use a leading `/` slash command. Blocked
  entries show a `needs …` reason in the completion list and in the status line
  when submitted, without opening a modal.
- `/` in Normal mode starts **Search** in the same bottom command line, with
  live preview in Chat or Activity. Inside
  the Composer in Insert mode, a leading `/` invokes the **composer slash**
  command surface (`composer: true` entries only), including `help`, `new`,
  `switch`, `clear`, `plan`, `agents`, `usage`, `trace`, `agent`, `stop`,
  `force-stop`, and `connectors`. A leading `//` sends one literal slash.
- Implemented ex commands include `:chat`, `:events`, `:inspector`, `:tab`,
  `:zoom`, `:rail`, `:follow`, `:new`, `:b`, `:bn`, `:bp`, `:ls`, `:clear`,
  `:filter`, `:agent`, `:all-agents`, `:send`, `:retry`, `:status`, `:stop`,
  `:force-stop`, `:steer`, `:approvals`, `:approve`, `:reject`, `:plan`,
  `:agents`, `:trace`, `:usage`, `:notes`, `:help`, `:keys`, `:version`, `:q`,
  `:exit`. Registry
  entries without an M1 handler (for example `:rename`, `:delete`, `:split`,
  `:graph`, `:compact`) remain visible as `not available in this milestone`
  until their milestone lands.
- The nine command groups in display order are `Go` (focus/layout/navigation),
  `Session` (session lifecycle and filters), `Run` (execution control, steer,
  approvals), `View` (inspector and read-only inspection), `Context`,
  `Graph`, `Settings`, `Data`, and `Help`. Commands declare `requires`
  (`always`, `session`, `running`, `idle`, `approval`) and disabled entries
  show a badge.

## Architecture boundary

```text
angelus/tui/app.py        Textual App: screen stack, modes, overlays, background tasks
angelus/tui/client.py     HttpBackendClient: HTTP + SSE; the only module building URLs
angelus/tui/contract.py   BackendClient protocol and normalized models
angelus/tui/mode.py       framework-free Vim ModeController (counts, prefixes, modes)
angelus/tui/state/        observable store and events/combined normalization
angelus/tui/screens/      Workbench screen: layout, modal dispatch, focus, cursor/yank
angelus/tui/widgets/      top bar, rail, chat, timeline (Activity), inspector,
                          composer, command line, help, approval and confirm overlays
angelus/tui/commands.py   command registry: groups, requires, completion, handlers
angelus/tui/app.tcss      Textual CSS shipped as package data
```

`angelus/cli.py` only parses `tui` arguments, probes or owns the HTTP host and
hands an `HttpBackendClient` to `run_tui`; everything else goes through the
public HTTP API. `pyproject.toml` ships `angelus.tui/*.tcss` as package data
and keeps Textual in the `tui` extra only.

## Status and roadmap

- **Implemented (M1 + modal interaction + approvals)**: `angelus tui` CLI
  (nonblocking attach/embedded host startup with `:retry`), HTTP/SSE client,
  contract/state seam, four-zone workbench, Chat primary center view and
  Activity event timeline, Vim-style Normal / Insert / Visual / Command /
  Search / Overlay modes with counts and `gg`/`G`/`[`/`]`/`Ctrl+w` prefixes,
  item cursor and Visual yank/copy in the rail and center views, composer
  send/steer with multiline editing and slash commands, run stop/force-stop
  confirmation, persistent bottom command line with completion/history,
  help and new-session overlays, responsive layout, and the MCP
  sampling/elicitation approval queue with automatic opening, timer display,
  field editing and HTTP resolution.
- **Next (M2)**: live inspector data (Plan/Agents/Usage/Notes), inline slash
  suggestions, session rename/delete/pin, live command completion.
  **M3**: Trace drill-down, context inspection, compaction stream.
  **M4**: split-pane workflows and richer steer UI.
  **M5**: Settings screens (connectors, run profile, tools, MCP, plugins,
  external agents). **M6**: run graph, workflow editing, archive import/export,
  artifacts. **M7**: themes, symbol readability, virtualized timelines.
