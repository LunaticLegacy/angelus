"""Command registry, parser and M1 command bus for the Angelus TUI.

One registry (:data:`COMMANDS`) drives two entry points:

* the persistent bottom command line for ``:`` ex commands (all nine groups), and
* the composer ``/`` slash menu (only ``composer=True`` entries, mirroring
  the browser workbench ``slash.js`` command set).

Everything in this module is framework-free: the executor receives the
Textual app (or any duck-typed object exposing the same methods) so the
parsing, filtering and blocking rules stay unit-testable without a terminal.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Literal

Requires = Literal["always", "session", "running", "idle", "approval"]

#: Canonical command group order (command line / help rendering).
GROUP_ORDER: tuple[str, ...] = (
    "Go",
    "Session",
    "Run",
    "View",
    "Context",
    "Graph",
    "Settings",
    "Data",
    "Help",
)

#: Short badges shown next to a blocked command entry.
REQUIRES_BADGE: dict[str, str] = {
    "always": "",
    "session": "needs session",
    "running": "needs running run",
    "idle": "needs idle session",
    "approval": "needs approval",
}

#: Inspector tab keys accepted by ``tab`` and the ``1..5`` shortcuts.
INSPECTOR_TABS: tuple[str, ...] = ("plan", "agents", "trace", "usage", "notes")

_VALID_REQUIRES: frozenset[str] = frozenset(REQUIRES_BADGE)


@dataclass(frozen=True)
class CommandSpec:
    """One entry of the command registry."""

    name: str
    group: str
    usage: str
    summary: str
    requires: Requires = "always"
    flags: tuple[str, ...] = ()
    composer: bool = False
    action: str = ""
    alias: tuple[str, ...] = ()


def _cmd(
    name: str,
    group: str,
    usage: str,
    summary: str,
    requires: Requires = "always",
    *,
    flags: tuple[str, ...] = (),
    composer: bool = False,
    action: str = "",
    alias: tuple[str, ...] = (),
) -> CommandSpec:
    return CommandSpec(
        name=name,
        group=group,
        usage=usage,
        summary=summary,
        requires=requires,
        flags=flags,
        composer=composer,
        action=action,
        alias=alias,
    )


# ---------------------------------------------------------------------------
# Registry: nine groups in canonical order.
# ---------------------------------------------------------------------------
COMMANDS: tuple[CommandSpec, ...] = (
    # ---------------------------------------------------------------- Go
    _cmd("sessions", "Go", "sessions", "Focus the session rail", action="focus.sessions", alias=("ls",)),
    _cmd("chat", "Go", "chat", "Focus the chat log", "session", action="center.chat", alias=("messages",)),
    _cmd("timeline", "Go", "timeline", "Focus the center pane", "session", action="focus.timeline"),
    _cmd("inspector", "Go", "inspector", "Focus the inspector", "session", action="focus.inspector"),
    _cmd("composer", "Go", "composer", "Focus the composer", "session", action="focus.composer"),
    _cmd("tab", "Go", "tab <plan|agents|trace|usage|notes>", "Open an inspector tab", "session", action="inspector.tab"),
    _cmd("zoom", "Go", "zoom", "Toggle zoom on the focused pane", action="layout.zoom", alias=("only",)),
    _cmd("rail", "Go", "rail", "Toggle the session rail", action="layout.rail"),
    _cmd("follow", "Go", "follow", "Toggle auto-follow of the latest event", "session", action="layout.follow"),
    _cmd("split", "Go", "split [on|off]", "Toggle the secondary timeline pane", "session", action="layout.split"),
    _cmd("retry", "Go", "retry", "Retry loading sessions / connecting to the host", action="startup.retry"),
    # ----------------------------------------------------------- Session
    _cmd(
        "new",
        "Session",
        "new <name> [--project=<p>] [--path=<dir>]",
        "Create and switch to a new session",
        flags=("--project", "--path"),
        composer=True,
        action="session.new",
    ),
    _cmd("switch", "Session", "switch <session>", "Switch the active session", composer=True, action="session.switch", alias=("b",)),
    _cmd("bn", "Session", "bn", "Switch to the next session", "session", action="session.next"),
    _cmd("bp", "Session", "bp", "Switch to the previous session", "session", action="session.prev"),
    _cmd("rename", "Session", "rename <name>", "Rename the current session", "session", action="session.rename"),
    _cmd("project", "Session", "project <project>", "Assign the session to a project", "session", action="session.project"),
    _cmd("pin", "Session", "pin", "Pin the current session", "session", action="session.pin"),
    _cmd("unpin", "Session", "unpin", "Unpin the current session", "session", action="session.unpin"),
    _cmd("delete", "Session", "delete [session]", "Delete a session", "session", flags=("--force",), composer=True, action="session.delete"),
    _cmd("clear", "Session", "clear", "Clear the chat view (history kept)", "session", composer=True, action="timeline.clear"),
    _cmd("filter", "Session", "filter <text>", "Filter the chat text", "session", action="timeline.filter"),
    _cmd("agent", "Session", "agent <agentId>", "Show only one agent's messages", "session", composer=True, action="timeline.agent"),
    _cmd("all-agents", "Session", "all-agents", "Clear the agent filter", "session", action="timeline.all_agents"),
    # --------------------------------------------------------------- Run
    _cmd("send", "Run", "send <text>", "Send the text as a new run", "session", action="run.send"),
    _cmd("stop", "Run", "stop", "Stop at the next safe boundary", "running", composer=True, action="run.stop", alias=("run.stop",)),
    _cmd("force-stop", "Run", "force-stop", "Interrupt the model request and terminate shell tools", "running", composer=True, action="run.force_stop"),
    _cmd("steer", "Run", "steer <text>", "Queue an instruction for the next safe turn boundary", "running", action="run.steer"),
    _cmd("status", "Run", "status", "Refresh the run status", "session", action="run.status"),
    _cmd("approvals", "Run", "approvals", "Open the pending approvals overlay", "approval", action="run.approvals"),
    _cmd("approve", "Run", "approve <id> [--remember]", "Approve a pending MCP request", "approval", flags=("--remember",), action="run.approve"),
    _cmd("reject", "Run", "reject <id>", "Reject a pending MCP request", "approval", action="run.reject"),
    # -------------------------------------------------------------- View
    _cmd("plan", "View", "plan", "Task plan panel", "session", composer=True, action="view.plan"),
    _cmd("agents", "View", "agents", "Agent roster and task history", "session", composer=True, action="view.agents"),
    _cmd("trace", "View", "trace", "Open the Trace inspector", "session", composer=True, action="view.trace"),
    _cmd("trace call", "View", "trace call <call_id>", "Open one call by id", "session", action="view.trace_call"),
    _cmd("trace req", "View", "trace req <attempt_id>", "Open one request by attempt id", "session", action="view.trace_req"),
    _cmd("trace streams", "View", "trace streams", "List trace streams", "session", action="view.trace_streams"),
    _cmd("calls", "View", "calls [--agent=<id>]", "List an agent's calls", "session", flags=("--agent",), action="view.calls"),
    _cmd("usage", "View", "usage", "Token and cost usage", "session", composer=True, action="view.usage"),
    _cmd("notes", "View", "notes", "Session notes panel", "session", action="view.notes"),
    _cmd("note new", "View", "note new <title>", "Create a note", "session", action="view.note_new"),
    _cmd("note pin", "View", "note pin <id>", "Pin or unpin a note", "session", action="view.note_pin"),
    _cmd("handoffs", "View", "handoffs", "Session handoffs", "session", action="view.handoffs"),
    _cmd("artifacts", "View", "artifacts", "Session artifacts", "session", action="view.artifacts"),
    _cmd("events", "View", "events", "Switch the center view to the event timeline (Activity)", "session", action="view.events", alias=("activity",)),
    # ----------------------------------------------------------- Context
    _cmd("compact", "Context", "compact [--agent=<id>]", "Compact the context into a summary", "idle", flags=("--agent",), composer=True, action="context.compact"),
    _cmd("compactions", "Context", "compactions [agent]", "List context compactions", "session", action="context.compactions"),
    _cmd("context", "Context", "context [agent]", "Inspect an agent's context", "session", action="context.inspect"),
    _cmd("context graph", "Context", "context graph [agent]", "View the context graph", "session", action="context.graph"),
    _cmd("context preview", "Context", "context preview [agent]", "Preview the outgoing request", "session", action="context.preview"),
    _cmd("context export", "Context", "context export [agent]", "Export an agent's context", "session", action="context.export"),
    _cmd("context import", "Context", "context import [agent] <path>", "Import an agent's context", "idle", action="context.import"),
    _cmd("context archive", "Context", "context archive [agent]", "View archived context", "session", action="context.archive"),
    # ------------------------------------------------------------- Graph
    _cmd("graph", "Graph", "graph", "Open the run graph", "session", action="graph.open"),
    _cmd("graph info", "Graph", "graph info", "Show run graph info", "session", action="graph.info"),
    _cmd("recover", "Graph", "recover", "Recover from the last checkpoint", "session", action="graph.recover"),
    _cmd("workflow", "Graph", "workflow", "Edit the workflow", "session", action="workflow.open"),
    _cmd("workflow add-agent", "Graph", "workflow add-agent <name>", "Add a workflow agent", "session", action="workflow.add_agent"),
    _cmd("workflow rm-agent", "Graph", "workflow rm-agent <name>", "Remove a workflow agent", "session", action="workflow.rm_agent"),
    _cmd("workflow connect", "Graph", "workflow connect <from> <to>", "Connect two agents", "session", action="workflow.connect"),
    _cmd("workflow disconnect", "Graph", "workflow disconnect <from> <to>", "Remove a connection", "session", action="workflow.disconnect"),
    _cmd("workflow mapper", "Graph", "workflow mapper", "Configure the mapper", "session", action="workflow.mapper"),
    _cmd("workflow router", "Graph", "workflow router", "Configure the router", "session", action="workflow.router"),
    # ---------------------------------------------------------- Settings
    _cmd("connectors", "Settings", "connectors", "Connector settings", composer=True, action="settings.connectors"),
    _cmd("connector test", "Settings", "connector test <id>", "Test a connector", action="settings.connector_test"),
    _cmd("connector models", "Settings", "connector models <id>", "Fetch model candidates", action="settings.connector_models"),
    _cmd(
        "settings",
        "Settings",
        "settings [--panel=<connection|agent|permissions|mcp|plugins|external|general>]",
        "Open a settings panel",
        flags=("--panel",),
        composer=True,
        action="settings.open",
    ),
    _cmd("run-profile", "Settings", "run-profile [--global]", "Edit the run profile", flags=("--global",), action="settings.run_profile"),
    _cmd("tools", "Settings", "tools", "Tool registry", action="settings.tools"),
    _cmd("context-handlers", "Settings", "context-handlers", "Context handlers", action="settings.context_handlers"),
    _cmd("mcp", "Settings", "mcp", "MCP servers", action="settings.mcp"),
    _cmd("mcp probe", "Settings", "mcp probe <id>", "Probe an MCP server", action="settings.mcp_probe"),
    _cmd("mcp bindings", "Settings", "mcp bindings", "Session MCP bindings", "session", action="settings.mcp_bindings"),
    _cmd("plugins", "Settings", "plugins", "Plugin manager", action="settings.plugins"),
    _cmd("external-agents", "Settings", "external-agents", "External Agent Hub", action="settings.external_agents"),
    _cmd("theme", "Settings", "theme <dark|light|contrast>", "Set the TUI theme", action="settings.theme"),
    # -------------------------------------------------------------- Data
    _cmd("export", "Data", "export", "Export the current session archive", "session", action="data.export"),
    _cmd("import", "Data", "import <path>", "Preview and import a session archive", action="data.import"),
    _cmd("open-folder", "Data", "open-folder", "Open the session workspace folder", "session", action="data.open_folder"),
    _cmd("workspace pick", "Data", "workspace pick", "Pick a workspace directory", action="data.workspace_pick"),
    # -------------------------------------------------------------- Help
    _cmd("help", "Help", "help", "Show all commands and keys", composer=True, action="help.open"),
    _cmd("keys", "Help", "keys", "Keymap overlay", action="help.keys"),
    _cmd("version", "Help", "version", "Show the Angelus version", action="help.version"),
    _cmd("quit", "Help", "quit", "Quit (confirm when running)", composer=True, action="help.quit", alias=("q",)),
    _cmd("exit", "Help", "exit", "Quit (alias of quit)", composer=True, action="help.quit"),
)

_BY_NAME: dict[str, CommandSpec] = {spec.name: spec for spec in COMMANDS}
# Longest names first so multi-word names win over their first word.
_NAMES_BY_LENGTH: tuple[tuple[str, ...], ...] = tuple(
    sorted((tuple(name.split()) for name in _BY_NAME), key=len, reverse=True)
)

#: Short ex aliases (``:q``, ``:b``, ``:activity``, ...).
_ALIASES: dict[str, str] = {
    alias.lower(): spec.name
    for spec in COMMANDS
    for alias in spec.alias
}


def get_spec(name: str) -> CommandSpec | None:
    """Return the registry entry for an exact command name."""
    return _BY_NAME.get(name.strip().lower())


def composer_commands() -> tuple[CommandSpec, ...]:
    """Return the commands visible in the composer ``/`` menu."""
    return tuple(spec for spec in COMMANDS if spec.composer)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CommandContext:
    """Snapshot of the state that decides whether a command may run."""

    session_selected: bool
    running: bool
    pending_approvals: int = 0


@dataclass(frozen=True)
class ParsedCommand:
    """One tokenized command line."""

    name: str
    args: tuple[str, ...] = ()
    flags: dict[str, str | bool] = field(default_factory=dict)
    raw: str = ""


class CommandError(Exception):
    """Raised for unknown, blocked or not-yet-available commands."""


def _tokenize(body: str) -> list[str]:
    try:
        return shlex.split(body, posix=True)
    except ValueError as exc:
        raise CommandError(f"invalid command: {exc}") from exc


def _split_flags(tokens: list[str]) -> tuple[list[str], dict[str, str | bool]]:
    positional: list[str] = []
    flags: dict[str, str | bool] = {}
    for token in tokens:
        if token.startswith("--") and len(token) > 2:
            body = token[2:]
            if "=" in body:
                key, value = body.split("=", 1)
                if key:
                    flags[key] = value
            else:
                flags[body] = True
        else:
            positional.append(token)
    return positional, flags


def _resolve_name(positional: list[str]) -> tuple[str, tuple[str, ...]]:
    """Resolve the longest registry name matching the leading tokens."""
    lowered = [token.lower() for token in positional]
    for parts in _NAMES_BY_LENGTH:
        size = len(parts)
        if size <= len(lowered) and tuple(lowered[:size]) == parts:
            return " ".join(parts), tuple(positional[size:])
    alias = _ALIASES.get(lowered[0])
    if alias is not None:
        return alias, tuple(positional[1:])
    return lowered[0], tuple(positional[1:])


def _parse_body(body: str, raw: str) -> ParsedCommand | None:
    tokens = _tokenize(body)
    if not tokens:
        return None
    positional, flags = _split_flags(tokens)
    if not positional:
        return None
    name, args = _resolve_name(positional)
    return ParsedCommand(name=name, args=args, flags=flags, raw=raw)


def parse_command_line(line: str) -> ParsedCommand | None:
    """Parse a ``:``/``/`` command line.

    Returns ``None`` when the line is blank, is a ``//`` literal-text escape,
    or is not a command (no leading ``:`` or ``/``).  Exactly one leading
    prefix character is stripped before ``shlex`` tokenization.

    Raises:
        CommandError: When the quotes in the line are unbalanced.
    """
    text = (line or "").strip()
    if not text or text.startswith("//"):
        return None
    if text[0] not in ":/":
        return None
    body = text[1:].strip()
    if not body:
        return None
    return _parse_body(body, text)


def resolve_command(line: str) -> CommandSpec | None:
    """Return the spec for a command line with or without a ``:`` prefix."""
    text = (line or "").strip()
    if not text or text.startswith("//"):
        return None
    parsed = parse_command_line(text)
    if parsed is None:
        body = text
        if body[:1] in ":/":
            body = body[1:].strip()
        if not body:
            return None
        parsed = _parse_body(body, text)
    if parsed is None:
        return None
    return _BY_NAME.get(parsed.name)


# ---------------------------------------------------------------------------
# Requirements, filtering and grouping
# ---------------------------------------------------------------------------
def blocked_reason(spec: CommandSpec, ctx: CommandContext) -> str | None:
    """Return the English reason a command is blocked, or ``None`` if enabled."""
    requires = spec.requires
    if requires == "always":
        return None
    if requires == "session":
        return None if ctx.session_selected else "needs a selected session"
    if requires == "running":
        return None if ctx.running else "needs a running run"
    if requires == "idle":
        if not ctx.session_selected:
            return "needs a selected session"
        return "needs an idle session" if ctx.running else None
    if requires == "approval":
        return None if ctx.pending_approvals > 0 else "needs a pending approval"
    return None


def context_from_state(state: Any) -> CommandContext:
    """Build a :class:`CommandContext` from an ``AppState``-like snapshot."""
    active = getattr(state, "active_session_id", None)
    running = bool(getattr(state, "is_running", False))
    approvals = getattr(state, "approvals", None) or []
    return CommandContext(
        session_selected=bool(active),
        running=running,
        pending_approvals=len(approvals),
    )


def _subsequence_index(token: str, haystack: str) -> int | None:
    position = 0
    first: int | None = None
    for char in token:
        found = haystack.find(char, position)
        if found == -1:
            return None
        if first is None:
            first = found
        position = found + 1
    return first


def _token_score(token: str, spec: CommandSpec) -> int | None:
    """Score one query token against a spec; lower is better, ``None`` misses."""
    needle = token.lower()
    name = spec.name.lower()
    usage = spec.usage.lower()
    summary = spec.summary.lower()
    group = spec.group.lower()
    if name.startswith(needle):
        return 0
    found = name.find(needle)
    if found != -1:
        return 1 + found
    sub = _subsequence_index(needle, name)
    if sub is not None:
        return 20 + sub
    found = usage.find(needle)
    if found != -1:
        return 40 + found
    sub = _subsequence_index(needle, usage)
    if sub is not None:
        return 60 + sub
    found = summary.find(needle)
    if found != -1:
        return 80 + found
    found = group.find(needle)
    if found != -1:
        return 90 + found
    sub = _subsequence_index(needle, summary)
    if sub is not None:
        return 100 + sub
    sub = _subsequence_index(needle, group)
    if sub is not None:
        return 120 + sub
    return None


def filter_commands(
    query: str,
    *,
    composer_only: bool = False,
    ctx: CommandContext | None = None,
) -> list[tuple[CommandSpec, str | None]]:
    """Fuzzy-filter the registry.

    Each whitespace-separated query token must match the name, usage, summary
    or group (substring or subsequence).  Returns ``(spec, disabled_reason)``
    pairs where the reason is ``None`` when the command is enabled (or when no
    context was supplied).
    """
    tokens = [token for token in (query or "").split() if token]
    ranked: list[tuple[int, int, CommandSpec]] = []
    for order, spec in enumerate(COMMANDS):
        if composer_only and not spec.composer:
            continue
        if tokens:
            worst = 0
            matched = True
            for token in tokens:
                score = _token_score(token, spec)
                if score is None:
                    matched = False
                    break
                worst = max(worst, score)
            if not matched:
                continue
            ranked.append((worst, order, spec))
        else:
            ranked.append((0, order, spec))
    ranked.sort(key=lambda item: (item[0], item[1]))
    results: list[tuple[CommandSpec, str | None]] = []
    for _, _, spec in ranked:
        reason = blocked_reason(spec, ctx) if ctx is not None else None
        results.append((spec, reason))
    return results


def group_commands(
    items: Iterable[tuple[CommandSpec, str | None]],
) -> list[tuple[str, list[tuple[CommandSpec, str | None]]]]:
    """Group filtered items by their command group, preserving group order."""
    grouped: dict[str, list[tuple[CommandSpec, str | None]]] = {}
    for spec, reason in items:
        grouped.setdefault(spec.group, []).append((spec, reason))
    ordered: list[tuple[str, list[tuple[CommandSpec, str | None]]]] = []
    for group in GROUP_ORDER:
        if group in grouped:
            ordered.append((group, grouped.pop(group)))
    for group, group_items in grouped.items():
        ordered.append((group, group_items))
    return ordered


# ---------------------------------------------------------------------------
# Executor (M1 surface)
# ---------------------------------------------------------------------------
Handler = Callable[[Any, ParsedCommand, Any], "str | None"]


def _spawn(app: Any, coro: Any) -> None:
    """Schedule a coroutine on the app when an event loop is running."""
    spawn = getattr(app, "spawn", None)
    if callable(spawn):
        spawn(coro)
        return
    try:
        import asyncio

        asyncio.get_running_loop().create_task(coro)
    except RuntimeError:  # pragma: no cover - no loop, nothing to run
        close = getattr(coro, "close", None)
        if callable(close):
            close()


def _joined(parsed: ParsedCommand) -> str:
    return " ".join(parsed.args).strip()


def _h_help(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    app.action_show_help()
    return None


def _h_quit(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    app.request_quit()
    return None


def _focus(panel: str) -> Handler:
    def handler(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
        app.focus_panel(panel)
        return None

    return handler


def _h_tab(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    if not parsed.args:
        raise CommandError("missing <plan|agents|trace|usage|notes>")
    tab = parsed.args[0].lower()
    if tab not in INSPECTOR_TABS:
        raise CommandError(
            f"unknown inspector tab: {tab} — use plan, agents, trace, usage or notes"
        )
    app.store.set_inspector_tab(tab)
    app.focus_panel("inspector")
    return None


def _toggle(method: str) -> Handler:
    def handler(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
        getattr(app, method)()
        return None

    return handler


def _h_new(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    name = _joined(parsed)
    if not name:
        modal = getattr(app, "action_new_session", None)
        if callable(modal):
            modal()
            return None
        raise CommandError("missing <name>")
    project_path = parsed.flags.get("path")
    project_id = parsed.flags.get("project")
    kwargs: dict[str, Any] = {}
    if isinstance(project_path, str) and project_path:
        kwargs["project_path"] = project_path
    if isinstance(project_id, str) and project_id:
        kwargs["project_id"] = project_id
    _spawn(app, app.create_session(name, **kwargs))
    return None


def _find_session(sessions: Iterable[Any], target: str) -> Any | None:
    sessions = list(sessions)
    for session in sessions:
        if session.id == target:
            return session
    lowered = target.lower()
    for session in sessions:
        if session.name.lower() == lowered:
            return session
    for session in sessions:
        if session.name.lower().startswith(lowered):
            return session
    for session in sessions:
        if lowered in session.name.lower() or lowered in session.id.lower():
            return session
    return None


def _h_switch(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    target = _joined(parsed)
    if not target:
        raise CommandError("missing <session>")
    match = _find_session(getattr(state, "sessions", []) or [], target)
    if match is None:
        raise CommandError(f"session not found: {target}")
    _spawn(app, app.switch_session(match.id))
    return None


def _h_session_step(app: Any, parsed: ParsedCommand, state: Any, delta: int) -> str | None:
    sessions = list(getattr(state, "sessions", []) or [])
    if not sessions:
        raise CommandError("no sessions")
    active = getattr(state, "active_session_id", None)
    index = next((i for i, session in enumerate(sessions) if session.id == active), 0)
    target = sessions[(index + delta) % len(sessions)]
    _spawn(app, app.switch_session(target.id))
    return None


def _h_bn(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    return _h_session_step(app, parsed, state, 1)


def _h_bp(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    return _h_session_step(app, parsed, state, -1)


def _h_clear(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    app.store.clear_timeline()
    return "view cleared"


def _show_center(mode: str) -> Handler:
    """Switch the center pane to ``mode`` and focus it."""

    def handler(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
        app.store.set_center_mode(mode)
        app.focus_panel("timeline")
        return f"view: {mode}"

    return handler


def _h_filter(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    text = _joined(parsed)
    app.store.set_text_filter(text)
    return f"filter: {text}" if text else "filter cleared"


def _h_agent(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    if not parsed.args:
        raise CommandError("missing <agentId>")
    agent = parsed.args[0]
    app.store.set_agent_filter(agent)
    return f"agent filter: {agent}"


def _h_all_agents(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    app.store.set_agent_filter(None)
    return "agent filter cleared"


def _h_retry(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    retry = getattr(app, "retry_startup", None)
    if not callable(retry):
        raise CommandError(NOT_AVAILABLE_MESSAGE)
    retry()
    return "retrying host connection"


def _h_status(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    _spawn(app, app.refresh_status())
    return None


def _h_send(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    text = _joined(parsed)
    if not text:
        raise CommandError("missing <text>")
    _spawn(app, app.send_message(text))
    return None


def _h_stop(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    _spawn(app, app.stop_run(force=False))
    return None


def _h_force_stop(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    confirm = getattr(app, "action_confirm_force_stop", None)
    if callable(confirm):
        confirm()
        return None
    _spawn(app, app.stop_run(force=True))
    return None


def _h_steer(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    text = _joined(parsed)
    if not text:
        raise CommandError("missing <text>")
    _spawn(app, app.steer(text))
    return None


def _h_version(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    _spawn(app, app.show_version())
    return None


def _h_approvals(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    opener = getattr(app, "action_open_approvals", None)
    if callable(opener):
        opener()
        return None
    raise CommandError(NOT_AVAILABLE_MESSAGE)


def _h_approve(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    if not parsed.args:
        raise CommandError("missing <approval-id>")
    resolver = getattr(app, "resolve_approval", None)
    if not callable(resolver):
        raise CommandError(NOT_AVAILABLE_MESSAGE)
    remember = bool(parsed.flags.get("remember", False))
    _spawn(app, resolver(parsed.args[0], "allow", remember=remember))
    return None


def _h_reject(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
    if not parsed.args:
        raise CommandError("missing <approval-id>")
    resolver = getattr(app, "resolve_approval", None)
    if not callable(resolver):
        raise CommandError(NOT_AVAILABLE_MESSAGE)
    _spawn(app, resolver(parsed.args[0], "reject"))
    return None


def _open_tab(tab: str) -> Handler:
    def handler(app: Any, parsed: ParsedCommand, state: Any) -> str | None:
        app.store.set_inspector_tab(tab)
        app.focus_panel("inspector")
        return None

    return handler


_M1_HANDLERS: dict[str, Handler] = {
    # Help
    "help": _h_help,
    "keys": _h_help,
    "quit": _h_quit,
    "exit": _h_quit,
    "version": _h_version,
    # Go
    "sessions": _focus("rail"),
    "chat": _show_center("chat"),
    "timeline": _focus("timeline"),
    "inspector": _focus("inspector"),
    "composer": _focus("composer"),
    "tab": _h_tab,
    "zoom": _toggle("action_toggle_zoom"),
    "rail": _toggle("action_toggle_rail"),
    "follow": _toggle("action_toggle_follow"),
    "retry": _h_retry,
    # Session
    "new": _h_new,
    "switch": _h_switch,
    "bn": _h_bn,
    "bp": _h_bp,
    "clear": _h_clear,
    "filter": _h_filter,
    "agent": _h_agent,
    "all-agents": _h_all_agents,
    # Run
    "status": _h_status,
    "send": _h_send,
    "stop": _h_stop,
    "force-stop": _h_force_stop,
    "steer": _h_steer,
    "approvals": _h_approvals,
    "approve": _h_approve,
    "reject": _h_reject,
    # View
    "plan": _open_tab("plan"),
    "agents": _open_tab("agents"),
    "trace": _open_tab("trace"),
    "usage": _open_tab("usage"),
    "notes": _open_tab("notes"),
    "events": _show_center("activity"),
}

#: Commands the registry knows but M1 does not implement yet.
NOT_AVAILABLE_MESSAGE = "not available in this milestone"


def execute_command(app: Any, line: str) -> str | None:
    """Parse and execute one command line against ``app``.

    The line may carry a leading ``:`` or ``/`` (composer and command line) or
    be bare command text.  Returns an optional English feedback
    message for the caller to toast.

    Raises:
        CommandError: For unknown commands, unmet requirements, missing
            arguments or commands scheduled for a later milestone.
    """
    raw = (line or "").strip()
    if not raw or raw.startswith("//"):
        raise CommandError(f"unknown command: {raw or line} — try :help")
    parsed = parse_command_line(raw)
    if parsed is None:
        body = raw[1:].strip() if raw[0] in ":/" else raw
        parsed = _parse_body(body, raw) if body else None
    if parsed is None:
        raise CommandError(f"unknown command: {raw} — try :help")
    spec = _BY_NAME.get(parsed.name)
    if spec is None:
        raise CommandError(f"unknown command: {parsed.name} — try :help")
    ctx = context_from_state(app.store.state)
    reason = blocked_reason(spec, ctx)
    if reason:
        raise CommandError(reason)
    handler = _M1_HANDLERS.get(spec.name)
    if handler is None:
        raise CommandError(NOT_AVAILABLE_MESSAGE)
    return handler(app, parsed, app.store.state)


__all__ = [
    "COMMANDS",
    "GROUP_ORDER",
    "INSPECTOR_TABS",
    "NOT_AVAILABLE_MESSAGE",
    "REQUIRES_BADGE",
    "CommandContext",
    "CommandError",
    "CommandSpec",
    "ParsedCommand",
    "blocked_reason",
    "composer_commands",
    "context_from_state",
    "execute_command",
    "filter_commands",
    "get_spec",
    "group_commands",
    "parse_command_line",
    "resolve_command",
]
