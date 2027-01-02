# scripts/ — Desktop Build Scripts INDEX

`check_stream_rounds.mjs` covers tool batch ownership across rounds, stable
tool identity, queued updates after settlement and durable stream recovery.

`check_terminated_rounds_browser.py` uses temporary Sessions and Chromium to
verify the restored terminated-round card, readable error/save objects, partial
tool confirmation status, live stream-card replacement and duplicate-frame
suppression. No real model call is used.

Dual-pane checks also prime a broken cached image composer requiring
`isRunning()`. Real WebDriver button and Enter submissions must reach the run
transport through the new component. Requests are intercepted and rejected
without a model call; drafts survive and retry releases the sending lock.

Integration browser checks additionally insert a late Inspector tab and verify
open/toggle/aria state, then scroll 40 Agent cards and compare heading/workflow
entry positions while asserting no outer scroll. No real plugin is loaded.

`check_trace_browser.py` seeds a durable `runtime:warning` event and verifies the
Trace renders its localized warning title and detail without marking the run as
failed. The integrations browser check separately verifies warning/error styles
in MCP settings.

`check_integrations_settings_browser.py` verifies redesigned MCP/plugin settings
using temporary state and mocked integration APIs: independent connection/access
saves, captured Session, tab draft retention, plugin settings, search and narrow
list/detail navigation. It does not connect to a real model, MCP or plugin.

`check_dual_pane_browser.py` uses temporary Session data and Chromium to check
startup, independent drafts, navigation, split persistence, reload and narrow
layout. It primes the previous versioned Session API without `renameSession` and
an unversioned file composer without `setSession`; negative controls confirm both
old modules remain cached while the new workbench succeeds. Attachment drafts
stay independent across panes and Session switches.
The check also covers six Session menu actions, pin/unpin, Escape ownership,
workflow/Subagent split targets, per-pane Agent restoration after refresh and
collapsed navigation. Pane-heading/peer-marker checks include focus switching,
same-Agent sharing, cross-Session and narrow isolation. Scroll checks grow both
transcripts, compare button/chat/composer rectangles and click the secondary
button to assert that only its own transcript scrolls. Startup failures stop the check immediately; severe browser
errors fail it.

`check_project_membership_browser.py` also verifies inline Session/project
creation and Session moves, backend rejection feedback with retained inputs,
directory-picker cancellation, duplicate-submit prevention, Escape ownership and
refresh persistence. A single injected create-request 503 is expected and filtered
specifically; other severe browser errors still fail the check. Navigation browser
checks verify temporary sidebar expansion and restoration from the rail.

供 Tauri 桌面封装使用的 Python sidecar 入口和构建脚本。

| File | Responsibility |
|---|---|
| `backend_entry.py` | PyInstaller sidecar 入口；在 bundle 内设置前端与 starter plugins 资源根目录后启动 `angelus web`。 |
| `build-backend.mjs` | `npm run build:backend` 的无 Shell 启动器：按 `ANGELUS_PYTHON`、项目 `.venv`、系统 Python/Windows `py` 的顺序选择 Python。 |
| `build_backend.py` | 跨平台 PyInstaller 构建逻辑：收集官方 `mcp` SDK，并将前端和默认示例插件作为数据打入 sidecar，随后放入 `src-tauri/binaries/`。 |
| `check_i18n_coverage.py` |扫描模板与运行期 JS统计 i18n覆盖率、校验词典对齐与缺失 key，并生成/校验 `frontend/static/i18n-coverage.js`。 |
| `sync_indexes.py` | 扫描最近 `INDEX.md` 所拥有的 Python/JavaScript/Rust 源码，生成 Function/Class Map；`--check` 只检测漂移。 |
| `migrate_context_checkpoints.py` | 一次性把旧版完整 JSON context checkpoint 转为 schema 3 SQLite 行存储；之后恢复与分页只读取所需的 200 条记录。 |
| `migrate_legacy_session.py` | 将旧 `workspace/<session>` 的 coordinator context 与任务计划迁入新的 Session state；源文件保留不动。 |
| `check_versions.py` | 校验 Angelus Python、npm、Cargo 与 Tauri manifest 是否与运行时全局版本一致；llmfetcher 版本独立。 |
| `compact_trace_v1_to_v2.py` | 显式离线工具：只读 v1 `trace.sqlite3`，在临时文件重建 Trace v2 请求前缀链、迁移事件 fingerprint 并校验全部请求哈希；默认输出新文件，`--in-place` 才原子替换。 |
| `compact_execution_storage.py` | 显式离线工具：默认 dry-run 预览；校验 active/损坏/缺 Trace v2 安全条件后，将 run-graph 快照压缩为紧凑自包含格式（可按 Trace v2 重建则省略 tasks）、验证投影/恢复等价并裁剪旧世代；`--compress-tool-results` 迁移大 tool result 为 `.txt.gz`。 |
| `check_session_archive_browser.py` | 使用临时 Session 与真实 Chromium/ChromeDriver 验证归档导出菜单下载、无效归档反馈、预览摘要、冲突导入、侧栏刷新及取消丢弃暂存。 |
| `spike_product_adapters/` | Claude Code / Codex 外部产品适配器的只读 Spike、运行脚本与验证说明。 |

`npm run build:backend` 不依赖 Bash、Git Bash 或 WSL。若需指定解释器，可设置 `ANGELUS_PYTHON` 为 Python 3 可执行文件路径。

`check_agent_workspace_browser.py` also verifies real Escape key handling: floating
dialogs, nested unsaved confirmation, composer popovers, and the slash palette
retain the Inspector; Escape collapses it when no upper surface is open.

## Connector UI checks

| File | Purpose / prerequisites |
|---|---|
| [check-model-picker.mjs](check-model-picker.mjs) | Node-based deferred-response checks: locale key parity, stale results, all candidates retained after selection, explicit filtering, manual IDs, empty/error states. |
| [check_connector_workspace_browser.py](check_connector_workspace_browser.py) | Real Chromium/ChromeDriver acceptance using a temporary backend, Session, dummy keys and mocked model discovery. Covers visible suggestions, save vs binding, unsaved save/discard/cancel, desktop/narrow layout. Requires `chromium` and `chromedriver`; writes a screenshot under `/tmp`. No real model service is called. |

Session archive browser acceptance:

```bash
python scripts/check_session_archive_browser.py
```

This temporary-data check verifies the per-Session export menu and download filename, sidebar import dialog and icons, invalid-archive feedback, preview metadata and ID-conflict warning, commit into an idle unassigned Session, list refresh, and staged-upload cleanup on cancel. No real Session or model call is used.

## Execution storage offline cleanup

`compact_execution_storage.py` accepts either a Session directory or a state
directory containing `sessions/`, and never runs automatically. Dry-run is the
default; `--apply` is required to write. Active executions, invalid manifests,
and missing Trace v2 evidence are refused without modifying files.

```bash
python scripts/compact_execution_storage.py STATE_OR_SESSION --session-id SESSION_ID --keep 1
python scripts/compact_execution_storage.py STATE_OR_SESSION --session-id SESSION_ID --apply --compress-tool-results
```

## Trace v1 offline conversion

`compact_trace_v1_to_v2.py` is an explicit offline tool for preserving one old
Trace v1 session while moving it to a v2 runtime. It never runs during startup
and does not change the runtime rule that v1 databases are rejected by default.
It validates every content block and request hash and rebuilds prefix-sharing
`request_nodes`; event `_fingerprint` values move into the v2 `fingerprint`
column while event bodies remain unchanged.

```bash
python scripts/compact_trace_v1_to_v2.py SOURCE/trace.sqlite3 --output CONVERTED.sqlite3
```

Run from repository root:

```bash
node scripts/check-model-picker.mjs
python scripts/check_connector_workspace_browser.py
```

The legacy migration scripts above remain historical tooling; old Session
compatibility/migration is cancelled, and their schema-3 output does not match
current unversioned SQLite pointers. Do not treat them as the current recovery procedure.

## Agent workspace acceptance

[check_agent_workspace_browser.py](check_agent_workspace_browser.py) launches a
temporary backend and Chromium/ChromeDriver. It checks the new sidebar entry,
node/dependency draft edits, atomic save, Mapper/Router reset, stale revisions,
active startup locks, unsaved choices, execution-only history/delegation,
branch/merge DAG display, dependency removal and narrow layout. It records a
small non-model execution to exercise history; no LLM service is called. The
screenshot is written to `/tmp/angelus-agent-workspace.png`.

```bash
python scripts/check_agent_workspace_browser.py
```

## Context reader browser verification

`check_context_reader_browser.py` uses a temporary backend/session and mocked
preview endpoints with Chromium/ChromeDriver. It checks default/remembered tabs,
search and message/tool selection, safe text, multimodal descriptors, raw request
and parameters, independent durable metadata, preserved scroll, refresh failures
and recovery, stale responses after close/reopen, and narrow layout. No remote
model calls or real session writes. Screenshots: `/tmp/angelus-context-reader.png`
and `/tmp/angelus-context-reader-narrow.png`.

Context-reader verification also serves a simulated cached positional translator,
checks all four tab/panel identities and both locales, and verifies the real
Chromium clipboard against the entire displayed request JSON. It exercises the
in-dialog copy fallback and explicit failure feedback without real session data.

## Call reader browser verification

`check_call_reader_browser.py` seeds real journals/manifests under a temporary
Session root and checks durable execution selection, newest-first order, kind/search
filters, input/output/tools/details, truncation and missing-content labels, config,
scroll retention, error/retry, stale responses, refresh, locale, reopen and narrow
layout. Fault injection wraps the actual disk projection. No model call or real
Session write occurs. Screenshots: `/tmp/angelus-call-reader.png` and
`/tmp/angelus-call-reader-narrow.png`.

Agent-workspace Chromium acceptance includes native pointer presses at an off-center
node position, 0/250ms/650ms/2.2s holds, bounding-box stability, queued graph refreshes
between down/up, and exactly one successful selection on release. Temporary data
only; it also retains the existing editor/Escape regression checks.

check-agent-identity.mjs covers role/source independence and explicit reporting;
Chromium workspace checks verify ordinary dependencies remain unindented and
dispatched nodes expose Subagent role, task ID and report recipient.

`check_agent_workspace_browser.py` additionally verifies Session-owned Agent
navigation: immediate selection, collapse preservation, inactive-Session privacy,
Session-name filtering, cross-Session reset to All, and desktop/narrow layout.

Navigation checks include always-present search for one/many Agents, no-result and
cross-role filtering, selection/query preservation, refresh focus retention and
independent scrolling of 41 temporary Subagents. No remote model calls.

## Sidebar navigation browser verification

[check_sidebar_navigation_browser.py](check_sidebar_navigation_browser.py)
launches temporary backends with and without Sessions plus Chromium/ChromeDriver.
It verifies the 56px collapsed rail, vertical/horizontal entry order, persisted
collapse state, no hover expansion, rail tooltips, shared temporary panel views,
query/scroll/focus retention, Esc versus Inspector ownership, canonical
project/session/Agent selection, new-session and settings mutual exclusion,
narrow sheet layout and the disabled Agent reason. No real Session data or model
calls are used.

```bash
python scripts/check_sidebar_navigation_browser.py
```

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [benchmark_trace_store.py](benchmark_trace_store.py#L14) | `main` | `None` | `Any` | Implement `main`. |
| [build_backend.py](build_backend.py#L19) | `add_data` | `source: Path, destination: str` | `str` | Return PyInstaller's platform-native source/destination argument. |
| [build_backend.py](build_backend.py#L24) | `main` | `None` | `None` | Package the backend and install the resulting sidecar for Tauri. |
| [check-frontend-syntax.mjs](check-frontend-syntax.mjs#L17) | `collect` | `directory: unknown` | `unknown` | Perform the browser runtime operation: collect. |
| [check-model-picker.mjs](check-model-picker.mjs#L7) | `element` | `None` | `unknown` | Perform the browser runtime operation: element. |
| [check_agent_workspace_browser.py](check_agent_workspace_browser.py#L15) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_agent_workspace_browser.py](check_agent_workspace_browser.py#L20) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_call_reader_browser.py](check_call_reader_browser.py#L20) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_call_reader_browser.py](check_call_reader_browser.py#L25) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_connector_workspace_browser.py](check_connector_workspace_browser.py#L17) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_connector_workspace_browser.py](check_connector_workspace_browser.py#L19) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_context_reader_browser.py](check_context_reader_browser.py#L20) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_context_reader_browser.py](check_context_reader_browser.py#L26) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_dual_pane_browser.py](check_dual_pane_browser.py#L21) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_dual_pane_browser.py](check_dual_pane_browser.py#L27) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L44) | `read_locales` | `None` | `Any` | Implement `read_locales`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L65) | `i18n_runtime_ids` | `None` | `Any` | Implement `i18n_runtime_ids`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L84) | `TemplateScanner.inside_skipped` | `None` | `Any` | Implement `TemplateScanner.inside_skipped`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L87) | `TemplateScanner.inside_language_select` | `None` | `Any` | Implement `TemplateScanner.inside_language_select`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L90) | `TemplateScanner.record` | `kind: Any, text: Any` | `Any` | Implement `TemplateScanner.record`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L99) | `TemplateScanner.scan_attrs` | `values: Any, node: Any` | `Any` | Implement `TemplateScanner.scan_attrs`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L113) | `TemplateScanner.handle_starttag` | `tag: Any, attrs: Any` | `Any` | Implement `TemplateScanner.handle_starttag`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L128) | `TemplateScanner.handle_startendtag` | `tag: Any, attrs: Any` | `Any` | Implement `TemplateScanner.handle_startendtag`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L133) | `TemplateScanner.handle_endtag` | `tag: Any` | `Any` | Implement `TemplateScanner.handle_endtag`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L139) | `TemplateScanner.handle_data` | `data: Any` | `Any` | Implement `TemplateScanner.handle_data`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L152) | `extract_js_literals` | `source: Any` | `Any` | Return (line, decoded_literal) for every JS string/template literal. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L280) | `runtime_js_files` | `None` | `Any` | Implement `runtime_js_files`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L290) | `area_for` | `relative: Any` | `Any` | Implement `area_for`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L322) | `build_report` | `None` | `Any` | Implement `build_report`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L465) | `render_module` | `report: Any` | `Any` | Implement `render_module`. |
| [check_i18n_coverage.py](check_i18n_coverage.py#L472) | `main` | `argv: Any` | `Any` | Implement `main`. |
| [check_integrations_settings_browser.py](check_integrations_settings_browser.py#L21) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_integrations_settings_browser.py](check_integrations_settings_browser.py#L27) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_project_membership_browser.py](check_project_membership_browser.py#L21) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_project_membership_browser.py](check_project_membership_browser.py#L27) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_session_archive_browser.py](check_session_archive_browser.py#L27) | `freeport` | `None` | `int` | Implement `freeport`. |
| [check_session_archive_browser.py](check_session_archive_browser.py#L33) | `req` | `url: str, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_sidebar_navigation_browser.py](check_sidebar_navigation_browser.py#L20) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_sidebar_navigation_browser.py](check_sidebar_navigation_browser.py#L26) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_sidebar_navigation_browser.py](check_sidebar_navigation_browser.py#L37) | `start_server` | `core: Any` | `Any` | Implement `start_server`. |
| [check_sql_binding.py](check_sql_binding.py#L98) | `_strip_noise` | `sql: str` | `str` | Remove comments and string literals so scanning sees code only. |
| [check_sql_binding.py](check_sql_binding.py#L125) | `Violation.render` | `None` | `str` | Format this violation as a single reportable line. |
| [check_sql_binding.py](check_sql_binding.py#L145) | `_Scope.lookup` | `name: str, lineno: int` | `ast.expr \| None` | Return the last binding of ``name`` assigned at or before ``lineno``. |
| [check_sql_binding.py](check_sql_binding.py#L159) | `_collect_assignments` | `nodes: list[ast.stmt]` | `dict[str, list[tuple[int, ast.expr]]]` | Collect ``name = value`` bindings that live directly in ``nodes``. |
| [check_sql_binding.py](check_sql_binding.py#L186) | `_fstring_source` | `node: ast.JoinedStr` | `str` | Return the literal text of an f-string, keeping its interpolation slots. |
| [check_sql_binding.py](check_sql_binding.py#L209) | `_FileChecker._fail` | `node: ast.AST, rule: int, message: str` | `None` | Record one violation against the line of ``node``. |
| [check_sql_binding.py](check_sql_binding.py#L220) | `_FileChecker._resolve` | `node: ast.expr, scope: _Scope, seen: frozenset[str]` | `tuple[list[str], list[str]]` | Resolve a SQL argument into literal texts plus interpolation reasons. |
| [check_sql_binding.py](check_sql_binding.py#L291) | `_FileChecker._param_kind` | `node: ast.expr \| None, scope: _Scope, seen: frozenset[str]` | `str` | Classify a binding argument as ``dict``, ``sequence`` or ``unknown``. |
| [check_sql_binding.py](check_sql_binding.py#L336) | `_FileChecker._apply_sql_rules` | `node: ast.AST, sql: str, params: ast.expr \| None, scope: _Scope` | `None` | Apply rules 1 and 3 to one statically known statement. |
| [check_sql_binding.py](check_sql_binding.py#L408) | `_FileChecker._inspect_call` | `node: ast.Call, scope: _Scope` | `None` | Apply the rules to one ```execute``-family call. |
| [check_sql_binding.py](check_sql_binding.py#L451) | `_FileChecker._walk_body` | `body: list[ast.stmt], scope: _Scope` | `None` | Walk a statement list in ``scope``. |
| [check_sql_binding.py](check_sql_binding.py#L456) | `_FileChecker._walk` | `node: ast.AST, scope: _Scope` | `None` | Walk ``node``, opening a nested scope at every function definition. |
| [check_sql_binding.py](check_sql_binding.py#L480) | `_FileChecker._walk_signature` | `node: ast.FunctionDef \| ast.AsyncFunctionDef \| ast.ClassDef, scope: _Scope` | `None` | Walk the decorators, defaults and annotations evaluated in ``scope``. |
| [check_sql_binding.py](check_sql_binding.py#L500) | `_FileChecker.run` | `None` | `None` | Check the whole module. |
| [check_sql_binding.py](check_sql_binding.py#L505) | `_iter_sources` | `root: Path, bases: tuple[str, ...]` | `list[Path]` | Return every ``.py`` file under ``bases``, skipping build artefacts. |
| [check_sql_binding.py](check_sql_binding.py#L527) | `check_file` | `path: Path` | `_FileChecker` | Parse and check one file, recording an unparsable file as a violation. |
| [check_sql_binding.py](check_sql_binding.py#L654) | `_self_test` | `None` | `int` | Check the planted cases and return a process exit status. |
| [check_sql_binding.py](check_sql_binding.py#L689) | `main` | `argv: list[str] \| None` | `int` | Run the checker over the repository and return a process exit status. |
| [check_stream_rounds.mjs](check_stream_rounds.mjs#L12) | `flush` | `None` | `unknown` | Perform the browser runtime operation: flush. |
| [check_terminated_rounds_browser.py](check_terminated_rounds_browser.py#L27) | `freeport` | `None` | `int` | Return one unused local TCP port. |
| [check_terminated_rounds_browser.py](check_terminated_rounds_browser.py#L34) | `req` | `url: str, data: Any, method: Any` | `Any` | Send one JSON HTTP request to the driver or app. |
| [check_trace_browser.py](check_trace_browser.py#L15) | `freeport` | `None` | `Any` | Implement `freeport`. |
| [check_trace_browser.py](check_trace_browser.py#L20) | `req` | `url: Any, data: Any, method: Any` | `Any` | Implement `req`. |
| [check_versions.py](check_versions.py#L16) | `npm_version` | `pepit: str` | `str` | Convert the supported PEP 440 release-candidate form to SemVer. |
| [check_versions.py](check_versions.py#L35) | `check_versions` | `None` | `list[str]` | Return one mismatch description for every stale version manifest. |
| [check_versions.py](check_versions.py#L63) | `main` | `None` | `int` | Print version drift and return a conventional process status. |
| [compact_execution_storage.py](compact_execution_storage.py#L45) | `_write_bytes_atomically` | `path: Path, data: bytes` | `None` | Durably replace one file without exposing a partial write. |
| [compact_execution_storage.py](compact_execution_storage.py#L69) | `_sha256_bytes` | `data: bytes` | `str` | Implement `_sha256_bytes`. |
| [compact_execution_storage.py](compact_execution_storage.py#L73) | `_json_files` | `graph_dir: Path` | `list[Path]` | Implement `_json_files`. |
| [compact_execution_storage.py](compact_execution_storage.py#L82) | `_load_session_manifests` | `session_root: Path` | `tuple[list[Path], dict[Path, tuple[dict[str, Any], bytes]]]` | Implement `_load_session_manifests`. |
| [compact_execution_storage.py](compact_execution_storage.py#L116) | `_graph_reference` | `attempt_root: Path, manifest: Mapping[str, Any]` | `tuple[Path, Mapping[str, Any], dict[str, Any]] \| None` | Implement `_graph_reference`. |
| [compact_execution_storage.py](compact_execution_storage.py#L160) | `_normalize_graph` | `graph: Mapping[str, Any]` | `dict[str, Any]` | Implement `_normalize_graph`. |
| [compact_execution_storage.py](compact_execution_storage.py#L176) | `_normalize_recovery` | `recovery: Mapping[str, Any]` | `dict[str, Any]` | Implement `_normalize_recovery`. |
| [compact_execution_storage.py](compact_execution_storage.py#L198) | `_recovery_snapshot` | `projector: RunGraphProjector, session_root: Path, execution_id: str` | `tuple[str, Any]` | Implement `_recovery_snapshot`. |
| [compact_execution_storage.py](compact_execution_storage.py#L205) | `_normalize_recovery_result` | `result: tuple[str, Any]` | `tuple[str, Any]` | Implement `_normalize_recovery_result`. |
| [compact_execution_storage.py](compact_execution_storage.py#L212) | `_verify_candidate` | `projector: RunGraphProjector, session_root: Path, execution_id: str, baseline_graph: Mapping[str, Any], baseline_recovery: tuple[str, Any]` | `tuple[bool, str]` | Implement `_verify_candidate`. |
| [compact_execution_storage.py](compact_execution_storage.py#L231) | `_restore_manifest` | `manifest_path: Path, original_bytes: bytes, candidate_path: Path \| None` | `bool` | Restore the original manifest and only then discard the new candidate. |
| [compact_execution_storage.py](compact_execution_storage.py#L246) | `_write_candidate_snapshot` | `attempt_root: Path, manifest_path: Path, original_manifest_frame: tuple[dict[str, Any], bytes], snapshot: Mapping[str, Any], omit_tasks: bool, current_path: Path` | `Path` | Implement `_write_candidate_snapshot`. |
| [compact_execution_storage.py](compact_execution_storage.py#L275) | `_plan_generation_prune` | `graph_dir: Path, current_path: Path, keep: int` | `tuple[list[Path], list[Path]]` | Implement `_plan_generation_prune`. |
| [compact_execution_storage.py](compact_execution_storage.py#L285) | `_compact_execution` | `attempt_root: Path, session_root: Path, projector: RunGraphProjector, manifest_frame: tuple[dict[str, Any], bytes], apply: bool, keep: int, strip_tasks: bool` | `dict[str, Any]` | Implement `_compact_execution`. |
| [compact_execution_storage.py](compact_execution_storage.py#L445) | `_compress_execution_artifacts` | `attempt_root: Path, apply: bool, threshold: int` | `dict[str, Any]` | Implement `_compress_execution_artifacts`. |
| [compact_execution_storage.py](compact_execution_storage.py#L522) | `_session_report` | `session_root: Path, options: argparse.Namespace` | `dict[str, Any]` | Implement `_session_report`. |
| [compact_execution_storage.py](compact_execution_storage.py#L605) | `_resolve_targets` | `target: Path, session_id: str \| None` | `list[Path]` | Implement `_resolve_targets`. |
| [compact_execution_storage.py](compact_execution_storage.py#L632) | `main` | `argv: list[str] \| None` | `int` | Implement `main`. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L49) | `_copy_rows` | `source: sqlite3.Connection, target: sqlite3.Connection, table: str, columns: tuple[str, ...], batch: int` | `int` | Stream rows from one table preserving the supplied column order. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L65) | `_validate_content_block` | `media_type: str, codec: str, raw_bytes: int, stored_bytes: int, payload: bytes, content_id: str` | `None` | Verify one immutable content row before copying it. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L85) | `_build_schema` | `target: sqlite3.Connection` | `None` | Create the v2 schema without the DDL's own transaction wrappers. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L100) | `_migrate_request_nodes` | `source: sqlite3.Connection, target: sqlite3.Connection` | `tuple[int, int]` | Rebuild request_nodes and call_attempt head/count columns from v1 items. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L177) | `_migrate_events` | `source: sqlite3.Connection, target: sqlite3.Connection` | `int` | Copy events, moving the v1 metadata _fingerprint into the v2 BLOB column. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L213) | `_verify_nodes` | `target: sqlite3.Connection` | `None` | Recompute every stored node identity and parent/depth relation. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L246) | `_decode_content` | `payload: bytes, codec: str, media_type: str` | `object` | Implement `_decode_content`. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L252) | `_verify_request_hashes` | `target: sqlite3.Connection` | `int` | Reconstruct every stored request from v2 nodes and verify request_sha256. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L304) | `convert` | `source_path: Path, output_path: Path, verify_requests: bool` | `dict[str, object]` | Convert one v1 trace database into a verified v2 database. |
| [compact_trace_v1_to_v2.py](compact_trace_v1_to_v2.py#L456) | `main` | `argv: list[str] \| None` | `int` | Implement `main`. |
| [eval/f1_fidelity_check.py](eval/f1_fidelity_check.py#L63) | `_sha256_file` | `path: Path` | `str` | Implement `_sha256_file`. |
| [eval/f1_fidelity_check.py](eval/f1_fidelity_check.py#L69) | `_recursive_diff` | `pre: Any, post: Any, path: str, diffs: list[tuple[str, str, str]]` | `None` | Collect field-level differences with a stable location string. |
| [eval/f1_fidelity_check.py](eval/f1_fidelity_check.py#L85) | `run_fidelity_check` | `manifest: dict[str, Any]` | `int` | Execute the F1 comparator for one run manifest; return exit code. |
| [eval/f1_fidelity_check.py](eval/f1_fidelity_check.py#L172) | `main` | `None` | `int` | Implement `main`. |
| [eval/f2_sibling_perturbation_check.py](eval/f2_sibling_perturbation_check.py#L45) | `_iter_events` | `event_log: Path` | `Any` | Implement `_iter_events`. |
| [eval/f2_sibling_perturbation_check.py](eval/f2_sibling_perturbation_check.py#L59) | `_round_sequence` | `event_log: Path, agent_name: str` | `list[int]` | Return the ordered list of round indices for one agent's agent:round events. |
| [eval/f2_sibling_perturbation_check.py](eval/f2_sibling_perturbation_check.py#L73) | `_error_rate` | `event_log: Path, agent_name: str, after: float \| None` | `float` | Fraction of an agent's rounds that carry an error/failed/stopped terminal. |
| [eval/f2_sibling_perturbation_check.py](eval/f2_sibling_perturbation_check.py#L96) | `run_perturbation_check` | `manifest: dict[str, Any]` | `int` | Execute the F2 checks for one run manifest; return exit code. |
| [eval/f2_sibling_perturbation_check.py](eval/f2_sibling_perturbation_check.py#L188) | `main` | `None` | `int` | Implement `main`. |
| [eval/f3_recovery_cost_check.py](eval/f3_recovery_cost_check.py#L35) | `run_cost_check` | `manifest: dict[str, Any]` | `int` | Execute the F3 inequality for one run manifest; return exit code. |
| [eval/f3_recovery_cost_check.py](eval/f3_recovery_cost_check.py#L94) | `main` | `None` | `int` | Implement `main`. |
| [eval/manifest.py](eval/manifest.py#L33) | `load_manifest` | `path: str \| Path` | `dict[str, Any]` | Load and structurally validate one run manifest. |
| [eval/manifest.py](eval/manifest.py#L50) | `require` | `manifest: dict[str, Any], section: str, field: str` | `Any` | Return a manifest field or raise with the section/field name. |
| [eval/manifest.py](eval/manifest.py#L58) | `resolve` | `root: str \| Path, value: str` | `Path` | Resolve a manifest path against the repo root when relative. |
| [migrate_context_checkpoints.py](migrate_context_checkpoints.py#L18) | `migrate_context` | `path: Path, raw: object \| None` | `Path` | Migrate one legacy checkpoint without loading it more than once. |
| [migrate_context_checkpoints.py](migrate_context_checkpoints.py#L74) | `main` | `None` | `int` | Migrate one file or recursively migrate a context directory. |
| [migrate_legacy_session.py](migrate_legacy_session.py#L21) | `migrate_legacy_session` | `legacy_root: Path, state_root: Path, session_id: str` | `Path` | Copy durable legacy coordinator context and task plan to one Session. |
| [migrate_legacy_session.py](migrate_legacy_session.py#L72) | `_bind_legacy_project` | `legacy_root: Path, state_root: Path, session_id: str` | `None` | Bind a recovered Session to its old project tree when it exists. |
| [migrate_legacy_session.py](migrate_legacy_session.py#L95) | `main` | `None` | `int` | Parse migration arguments, execute the copy, and print its target. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L19) | `_iso_to_epoch` | `iso: str \| None` | `float \| None` | Convert an ISO-8601 timestamp to a Unix epoch float (best effort). |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L29) | `_truncate` | `text: str \| None, limit: int` | `str \| None` | Implement `_truncate`. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L36) | `_extract_text` | `content: Any` | `str \| None` | Extract plain text from a content array or string. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L66) | `ClaudeAdapter.iter_events` | `path: Path` | `Iterator[dict[str, Any]]` | Implement `ClaudeAdapter.iter_events`. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L157) | `CodexAdapter.iter_events` | `path: Path` | `Iterator[dict[str, Any]]` | Implement `CodexAdapter.iter_events`. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L265) | `discover_transcripts` | `None` | `dict[str, list[Path]]` | Locate real transcript files on this machine (best effort). |
| [spike_product_adapters/run_spike.py](spike_product_adapters/run_spike.py#L27) | `validate_event` | `event: dict, product: str` | `list[str]` | Implement `validate_event`. |
| [spike_product_adapters/run_spike.py](spike_product_adapters/run_spike.py#L41) | `main` | `None` | `int` | Implement `main`. |
| [sync_indexes.py](sync_indexes.py#L76) | `_clean` | `value: str, fallback: str` | `str` | Normalize source text for a single Markdown table cell. |
| [sync_indexes.py](sync_indexes.py#L90) | `_summary` | `docstring: str \| None, fallback: str` | `str` | Return the first documented semantic sentence for a symbol. |
| [sync_indexes.py](sync_indexes.py#L106) | `_annotation` | `node: ast.expr \| None, fallback: str` | `str` | Render a Python type annotation without evaluating it. |
| [sync_indexes.py](sync_indexes.py#L119) | `_python_inputs` | `node: ast.FunctionDef \| ast.AsyncFunctionDef` | `str` | Render Python parameters and types for an index row. |
| [sync_indexes.py](sync_indexes.py#L146) | `_python_symbols` | `path: Path, relative: Path` | `tuple[list[FunctionSymbol], list[ClassSymbol]]` | Extract documented Python functions, methods, and classes. |
| [sync_indexes.py](sync_indexes.py#L204) | `_javascript_symbols` | `path: Path, relative: Path` | `tuple[list[FunctionSymbol], list[ClassSymbol]]` | Extract JavaScript declarations with conservative unknown types. |
| [sync_indexes.py](sync_indexes.py#L252) | `_rust_symbols` | `path: Path, relative: Path` | `tuple[list[FunctionSymbol], list[ClassSymbol]]` | Extract Rust functions and data types from source declarations. |
| [sync_indexes.py](sync_indexes.py#L282) | `_owned_sources` | `index: Path` | `Iterable[Path]` | Yield source files owned by one nearest-index boundary. |
| [sync_indexes.py](sync_indexes.py#L312) | `_source_link` | `symbol: FunctionSymbol \| ClassSymbol` | `str` | Build a relative source link for a symbol row. |
| [sync_indexes.py](sync_indexes.py#L325) | `_render_map` | `index: Path` | `str` | Render deterministic Function Map and Class Map tables. |
| [sync_indexes.py](sync_indexes.py#L369) | `_updated_index` | `index: Path` | `str` | Replace or append one generated symbol-map section. |
| [sync_indexes.py](sync_indexes.py#L388) | `sync_indexes` | `root: Path, check: bool` | `list[Path]` | Synchronize every repository INDEX while preserving prose sections. |
| [sync_indexes.py](sync_indexes.py#L413) | `main` | `argv: list[str] \| None` | `int` | Run INDEX synchronization or its non-mutating drift check. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [check_i18n_coverage.py](check_i18n_coverage.py#L74) | `TemplateScanner` | `runtime_ids: Any, file: Any` | `HTMLParser` | Provide `TemplateScanner` behavior. |
| [check_sql_binding.py](check_sql_binding.py#L117) | `Violation` | `path: str, line: int, rule: int, message: str` | `object` | One rule breach, located by file and line. |
| [check_sql_binding.py](check_sql_binding.py#L130) | `_Scope` | `assignments: dict[str, list[tuple[int, ast.expr]]] \| None, parent: '_Scope \| None'` | `object` | Name bindings visible at a line, chained to the enclosing scope. |
| [check_sql_binding.py](check_sql_binding.py#L197) | `_FileChecker` | `path: Path, tree: ast.Module` | `object` | Walk one module and apply the four rules to every SQL call site. |
| [compact_execution_storage.py](compact_execution_storage.py#L37) | `_RefuseSession` | `None` | `Exception` | Session-level safety refusal. |
| [compact_execution_storage.py](compact_execution_storage.py#L41) | `_SkipExecution` | `None` | `Exception` | Execution-level validation or verification failure. |
| [eval/manifest.py](eval/manifest.py#L29) | `ManifestError` | `None` | `ValueError` | Raised when a run-manifest is missing or malformed. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L61) | `ClaudeAdapter` | `None` | `object` | Parse `~/.claude/projects/<cwd-hash>/<session>.jsonl` transcript lines. |
| [spike_product_adapters/adapters.py](spike_product_adapters/adapters.py#L152) | `CodexAdapter` | `None` | `object` | Parse `~/.codex/sessions/<date>/rollout-*.jsonl` transcript lines. |
| [sync_indexes.py](sync_indexes.py#L35) | `FunctionSymbol` | `path: Path, line: int, name: str, inputs: str, output: str, semantics: str` | `object` | One searchable function or method map row. |
| [sync_indexes.py](sync_indexes.py#L56) | `ClassSymbol` | `path: Path, line: int, name: str, inputs: str, bases: str, semantics: str` | `object` | One searchable class map row. |

<!-- END GENERATED SYMBOL MAP -->
