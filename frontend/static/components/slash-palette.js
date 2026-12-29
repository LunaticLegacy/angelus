/** Composer slash-command palette: what `/` offers, and how it is chosen.
 *
 * The catalog and the matching rules live in the global `slash.js` module
 * (loaded as a plain script before the shell), so this component only renders
 * their answer and owns the keyboard and pointer interaction. Every piece of
 * copy (group heading, args hint, description, availability badge) comes from
 * a `slash.*` locale key, so a language switch only has to repaint open rows.
 */
import { escapeHtml } from "./dom.js";
import { t } from "../i18n.js";

/** Row label for one command entry or one flag descriptor. */
function label(state, match) {
  if (state.mode === "flags") return `--${match.name}=${match.valueKey ? t(match.valueKey) : ""}`;
  const args = match.argsKey ? ` ${t(match.argsKey)}` : "";
  return `/${match.command}${args}`;
}

/** Group heading for a row: the command's group, or the flag list's title. */
function heading(state, match) {
  if (state.mode === "flags") return t("slash.palette.flagsHeading", { command: state.command });
  return match.groupKey ? t(match.groupKey) : "";
}

/**
 * Badge copy for a command that cannot act right now.
 *
 * The catalog answers with a stable token (`needsRunning` and friends) so the
 * copy can follow the active locale; an empty token means "available".
 */
function badgeText(token) {
  return token ? t(`slash.badge.${token}`) : "";
}

/** Stable identity of a match list, used to decide when to reset the cursor. */
function signature(state, matches) {
  if (!state) return "";
  return matches.map((match) => `${match.command || ""}${match.name || ""}`).join("|");
}

/**
 * Bind a palette to one composer input.
 *
 * @param {object} options
 * @param {HTMLTextAreaElement} options.input Composer textarea.
 * @param {HTMLElement} options.root Panel container, hidden while closed.
 * @param {(entry: object) => string} options.describeAvailability Returns a
 *   badge token (`needsRunning` / `needsIdle` / `needsSession`) for a command
 *   that cannot act right now, else an empty string. The palette maps the token
 *   to its `slash.badge.<token>` copy in the active locale.
 * @returns {{refresh: Function, handleKeydown: Function, close: Function,
 *   localeChanged: Function}} `handleKeydown` reports whether it consumed the
 *   key, so the composer's own Enter-to-send handler can stay last in line.
 */
export function createSlashPalette({ input, root, describeAvailability }) {
  let state = null;
  let matches = [];
  let active = 0;
  let open = false;

  function close() {
    if (!open) return;
    open = false;
    state = null;
    matches = [];
    active = 0;
    root.hidden = true;
    root.replaceChildren();
  }

  function highlight() {
    for (const row of root.querySelectorAll("[data-index]")) {
      const selected = Number(row.dataset.index) === active;
      row.classList.toggle("active", selected);
      row.setAttribute("aria-selected", String(selected));
    }
    root.querySelector(".slash-palette-row.active")?.scrollIntoView({ block: "nearest" });
  }

  function render() {
    const parts = [];
    let group = "";
    matches.forEach((match, index) => {
      const next = heading(state, match);
      if (next && next !== group) {
        group = next;
        parts.push(`<p class="slash-palette-group">${escapeHtml(next)}</p>`);
      }
      const badge = state.mode === "flags" ? "" : badgeText(describeAvailability(match));
      const row = [
        `class="slash-palette-row${badge ? " unavailable" : ""}"`,
        `data-index="${index}"`,
        'role="option"',
        `aria-selected="false"`,
      ].join(" ");
      parts.push(
        `<button type="button" ${row}><code>${escapeHtml(label(state, match))}</code>` +
          `<span>${escapeHtml(match.descriptionKey ? t(match.descriptionKey) : "")}</span>` +
          (badge ? `<em>${escapeHtml(badge)}</em>` : "") +
          "</button>"
      );
    });
    root.innerHTML = parts.join("");
    root.hidden = false;
    highlight();
  }

  /** Accept one match, leaving the caret ready for the next token. */
  function accept(index) {
    const match = matches[index];
    const applied = applySlashSuggestion(input.value, state, match);
    if (!applied) {
      close();
      return;
    }
    input.value = applied.value;
    input.setSelectionRange(applied.caret, applied.caret);
    input.focus();
    input.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText" }));
    refresh();
  }

  /**
   * Recompute the palette from the composer's current text and caret.
   *
   * @returns {void}
   */
  function refresh() {
    const caret = input.selectionStart ?? input.value.length;
    const next = slashPaletteState(input.value, caret);
    if (!next.open) {
      close();
      return;
    }
    if (signature(state, matches) !== signature(next, next.matches)) active = 0;
    state = next;
    matches = next.matches;
    active = Math.max(0, Math.min(active, matches.length - 1));
    open = true;
    render();
  }

  /** Repaint the visible rows so their copy follows a locale switch. */
  function localeChanged() {
    if (open) render();
  }

  /** Enter only completes an unfinished word; a finished command still sends. */
  function enterCompletes() {
    const match = matches[active];
    if (!match) return false;
    if (state.mode === "flags") return true;
    return input.value.slice(state.replaceFrom, state.replaceTo).toLowerCase() !== `/${match.command}`;
  }

  /**
   * Handle one composer keydown.
   *
   * @param {KeyboardEvent} event
   * @returns {boolean} True when the palette consumed the event.
   */
  function handleKeydown(event) {
    if (!open) return false;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return true;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (matches.length) {
        const step = event.key === "ArrowDown" ? 1 : -1;
        active = (active + step + matches.length) % matches.length;
        highlight();
      }
      return true;
    }
    if (event.key === "Tab" || event.key === "Enter") {
      if (event.key === "Enter" && !enterCompletes()) return false;
      event.preventDefault();
      accept(active);
      return true;
    }
    return false;
  }

  // A pointer press on a row must not blur the composer, or the caret the
  // suggestion is computed from would be gone before the click arrives.
  root.addEventListener("pointerdown", (event) => event.preventDefault());
  root.addEventListener("pointerover", (event) => {
    const row = event.target.closest?.("[data-index]");
    if (!row) return;
    active = Number(row.dataset.index);
    highlight();
  });
  root.addEventListener("click", (event) => {
    const row = event.target.closest?.("[data-index]");
    if (row) accept(Number(row.dataset.index));
  });
  input.addEventListener("input", refresh);
  input.addEventListener("click", refresh);
  input.addEventListener("blur", close);

  return { refresh, handleKeydown, close, localeChanged };
}
