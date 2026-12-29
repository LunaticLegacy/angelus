/* Slash-command parsing for the Angelus chat composer.
 *
 * Pure, DOM-free module so the parser and the palette's matching logic can be
 * unit-tested with `node --test` while also loading as a plain browser script
 * (no bundler).  The grammar is a small shell-style subset:
 *
 *   /command arg1 "arg with spaces" 'literal' --flag --key=value
 *
 * - whitespace separates tokens; quotes group tokens
 * - `"` supports `\"` and `\\` escapes; `'` is a literal group (no escapes)
 * - outside quotes a backslash escapes the next character (`\ ` -> space)
 * - `--flag` sets a boolean flag; `--key=value` sets a string flag
 * - tokens that are not flags are positional args
 * - lines that do not start with a single `/` (including `//`) return null,
 *   so ordinary chat and literal slash text pass straight through
 *
 * The same file owns the command catalog: `SLASH_COMMANDS` is the single
 * source of truth for what the composer's palette and `/help` show, while
 * `app.js` keeps the handlers that actually run them.  Because this file also
 * loads as a classic `<script>` with no module graph, it stays locale-neutral:
 * every field is a stable token or a `slash.*` locale key, and the callers
 * (`components/slash-palette.js`, the `/help` table in the session pane) do
 * the `t()` lookup.
 */
"use strict";

function isWhitespace(ch) {
  return ch === " " || ch === "\t" || ch === "\n" || ch === "\r";
}

/** Split a shell-style command string into tokens (quote/escape aware). */
function tokenize(input) {
  const tokens = [];
  let i = 0;
  const n = input.length;
  while (i < n) {
    while (i < n && isWhitespace(input[i])) i += 1;
    if (i >= n) break;
    let token = "";
    let quote = null; // null | '"' | "'"
    while (i < n) {
      const ch = input[i];
      if (quote === null && (ch === '"' || ch === "'")) {
        quote = ch;
        i += 1;
        continue;
      }
      if (quote !== null && ch === quote) {
        quote = null;
        i += 1;
        continue;
      }
      if (quote === null && isWhitespace(ch)) break;
      if (ch === "\\" && i + 1 < n && quote !== "'") {
        token += input[i + 1];
        i += 2;
        continue;
      }
      token += ch;
      i += 1;
    }
    tokens.push(token);
  }
  return tokens;
}

/**
 * Parse one composer line into a slash command descriptor.
 *
 * @param {string} line
 * @returns {{command: string, args: string[], flags: Record<string, string|boolean>} | null}
 *   null when the line is not a slash command (or is the literal `//` escape).
 */
function parseSlashCommand(line) {
  if (typeof line !== "string") return null;
  if (!line.startsWith("/") || line.startsWith("//")) return null;
  const rest = line.slice(1);
  if (!rest.trim()) return null;
  const tokens = tokenize(rest);
  if (!tokens.length) return null;
  const command = tokens[0].toLowerCase();
  const args = [];
  const flags = {};
  for (const token of tokens.slice(1)) {
    if (token.startsWith("--")) {
      const body = token.slice(2);
      const eq = body.indexOf("=");
      if (eq === -1) flags[body] = true;
      else flags[body.slice(0, eq)] = body.slice(eq + 1);
    } else {
      args.push(token);
    }
  }
  return { command, args, flags };
}

/**
 * Every command the composer accepts, in the order a palette should show it.
 *
 * `requires` names the session state the command needs in order to act, so a
 * palette can badge a row instead of letting the user pick one and read an
 * error: `"running"` needs a run in flight, `"idle"` needs none, `"session"`
 * needs a selected session, and `null` always works. `flags` describes the
 * named parameters the command accepts.
 *
 * `descriptionKey`, `groupKey`, `argsKey` and a flag's `valueKey` /
 * `descriptionKey` are locale keys (`slash.*`); `command`, `requires` and
 * `flags[].name` are protocol tokens and never change with the locale.  An
 * entry without `argsKey` takes no positional arguments.
 */
const SLASH_COMMANDS = [
  { command: "help", descriptionKey: "slash.cmd.help.description", groupKey: "slash.group.commands", requires: null },
  { command: "new", argsKey: "slash.cmd.new.args", descriptionKey: "slash.cmd.new.description", groupKey: "slash.group.session", requires: null },
  { command: "switch", argsKey: "slash.cmd.switch.args", descriptionKey: "slash.cmd.switch.description", groupKey: "slash.group.session", requires: "session" },
  { command: "delete", argsKey: "slash.cmd.delete.args", descriptionKey: "slash.cmd.delete.description", groupKey: "slash.group.session", requires: "session" },
  { command: "clear", descriptionKey: "slash.cmd.clear.description", groupKey: "slash.group.session", requires: null },
  { command: "plan", descriptionKey: "slash.cmd.plan.description", groupKey: "slash.group.view", requires: null },
  { command: "agents", descriptionKey: "slash.cmd.agents.description", groupKey: "slash.group.view", requires: null },
  { command: "usage", descriptionKey: "slash.cmd.usage.description", groupKey: "slash.group.view", requires: null },
  { command: "trace", descriptionKey: "slash.cmd.trace.description", groupKey: "slash.group.view", requires: null },
  { command: "agent", argsKey: "slash.cmd.agent.args", descriptionKey: "slash.cmd.agent.description", groupKey: "slash.group.view", requires: "session" },
  { command: "stop", descriptionKey: "slash.cmd.stop.description", groupKey: "slash.group.run", requires: "running" },
  { command: "force-stop", descriptionKey: "slash.cmd.force-stop.description", groupKey: "slash.group.run", requires: "running" },
  {
    command: "compact",
    argsKey: "slash.cmd.compact.args",
    descriptionKey: "slash.cmd.compact.description",
    groupKey: "slash.group.context",
    requires: "idle",
    flags: [
      {
        name: "agent",
        valueKey: "slash.cmd.compact.flag.agent.value",
        descriptionKey: "slash.cmd.compact.flag.agent.description",
      },
    ],
  },
  { command: "connectors", descriptionKey: "slash.cmd.connectors.description", groupKey: "slash.group.settings", requires: null },
  {
    command: "settings",
    argsKey: "slash.cmd.settings.args",
    descriptionKey: "slash.cmd.settings.description",
    groupKey: "slash.group.settings",
    requires: null,
    flags: [
      {
        name: "panel",
        valueKey: "slash.cmd.settings.flag.panel.value",
        descriptionKey: "slash.cmd.settings.flag.panel.description",
      },
    ],
  },
];

/** The closed palette, shared so callers can compare fields cheaply. */
const SLASH_PALETTE_CLOSED = {
  open: false,
  mode: "commands",
  matches: [],
  replaceFrom: 0,
  replaceTo: 0,
  command: "",
  query: "",
};

/**
 * Explain why a command cannot act right now.
 *
 * @param {object} entry Catalog entry carrying `requires`.
 * @param {{running?: boolean, hasSession?: boolean}} state Live composer state.
 * @returns {string} Empty when the command is available, else a stable token
 *   (`needsRunning`, `needsIdle`, `needsSession`) whose `slash.badge.<token>`
 *   locale key carries the badge copy for the active locale.
 */
function slashAvailability(entry, state) {
  if (!entry) return "";
  const running = Boolean(state && state.running);
  const hasSession = Boolean(state && state.hasSession);
  if (entry.requires === "running" && !running) return "needsRunning";
  if (entry.requires === "idle" && running) return "needsIdle";
  if (entry.requires === "session" && !hasSession) return "needsSession";
  return "";
}

/**
 * Describe what the composer palette should offer for the text before a caret.
 *
 * The newline handling mirrors `parseSlashCommand`, which treats every
 * whitespace character (newlines included) as a separator, so a shifted-Enter
 * continuation of a command still offers that command's parameters.
 *
 * @param {string} value Whole textarea value.
 * @param {number} [caret] Caret offset; defaults to the end of the value.
 * @returns {{open: boolean, mode: string, matches: object[], replaceFrom: number,
 *   replaceTo: number, command: string, query: string}} Palette state, with
 *   absolute offsets ready to slice `value`.
 */
function slashPaletteState(value, caret) {
  if (typeof value !== "string") return { ...SLASH_PALETTE_CLOSED };
  const at = typeof caret === "number" ? Math.max(0, Math.min(caret, value.length)) : value.length;
  const prefix = value.slice(0, at);
  if (!prefix.startsWith("/") || prefix.startsWith("//")) return { ...SLASH_PALETTE_CLOSED };

  // Accepting a match replaces the whole word under the caret, including the
  // part the caret sits inside, so midway completion never leaves a tail.
  const breakAt = value.slice(at).search(/\s/);
  const wordEnd = breakAt === -1 ? value.length : at + breakAt;

  const firstBreak = prefix.search(/\s/);
  if (firstBreak === -1) {
    // Still typing the command word itself.
    const query = prefix.slice(1).toLowerCase();
    const matches = SLASH_COMMANDS.filter((entry) => entry.command.startsWith(query));
    return { open: matches.length > 0, mode: "commands", matches, replaceFrom: 0, replaceTo: wordEnd, command: "", query };
  }

  const command = prefix.slice(1, firstBreak).toLowerCase();
  const entry = SLASH_COMMANDS.find((item) => item.command === command);
  if (!entry || !Array.isArray(entry.flags) || !entry.flags.length) return { ...SLASH_PALETTE_CLOSED };

  const tokenStart = prefix.search(/\S+\s*$/);
  const token = value.slice(tokenStart, wordEnd);
  // A parameter is only completed while its name is being typed: once `=` is
  // in, the value belongs to the user and the panel steps aside.
  if (!token.startsWith("-") || token.includes("=")) return { ...SLASH_PALETTE_CLOSED };
  const query = token.replace(/^--?/, "").toLowerCase();
  const matches = entry.flags.filter((flag) => flag.name.startsWith(query));
  return {
    open: matches.length > 0,
    mode: "flags",
    matches,
    replaceFrom: tokenStart,
    replaceTo: wordEnd,
    command,
    query,
  };
}

/**
 * Rewrite the composer text to accept one palette match.
 *
 * @param {string} value Whole textarea value.
 * @param {object} state Palette state the match came from.
 * @param {object} match Chosen command entry or flag descriptor.
 * @returns {{value: string, caret: number} | null} The rewritten text and the
 *   caret to restore, or null when there is nothing to apply.
 */
function applySlashSuggestion(value, state, match) {
  if (!state || !state.open || !match) return null;
  const text = state.mode === "flags" ? `--${match.name}=` : `/${match.command} `;
  return {
    value: value.slice(0, state.replaceFrom) + text + value.slice(state.replaceTo),
    caret: state.replaceFrom + text.length,
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    tokenize,
    parseSlashCommand,
    SLASH_COMMANDS,
    slashAvailability,
    slashPaletteState,
    applySlashSuggestion,
  };
}
