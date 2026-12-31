import { $, escapeHtml } from "./dom.js?v=dom-selectors-1";
import { createMarkdownStream, renderMarkdownInto } from "./markdown-renderer.js?v=stream-throttle-1";
import { attachmentImageUrl } from "./image-composer.js?v=pane-drafts-2";
import { t } from "../i18n.js";

/**
 * Create the transcript view for the Workbench chat panel.
 *
 * Args:
 *   getAgentLabel: Returns the currently selected Agent label for live messages.
 *
 * Returns:
 *   DOM rendering operations. They mutate only `#chat`; persistent state remains
 *   owned by the Workbench controller.
 */
export function createChatView({ getAgentLabel, getSessionId = () => null, onFollowChange = () => {}, onCompactStop = () => {}, root = null }) {
 const chatRoot = () => root ? (root.querySelector?.(".chat") || root.querySelector?.("#chat")) : $("chat");
 const loadMoreButton = () => {
 if (root) return root.querySelector?.(".load-more-messages") || root.querySelector?.("#load-more-messages") || null;
 return $("load-more-messages");
 };
  // A reader counts as following while the transcript end sits within this many
  // pixels of the viewport. Streaming deltas, momentum scrolling and fractional
  // device pixels routinely leave `scrollTop` a few pixels short of the exact
  // maximum, so a tight window pinned the view just above the end and never
  // resumed auto-scroll ("拉到最下方时并未自动滚动"). This slack absorbs that
  // drift while still letting a deliberate scroll-up stop the follow.
  const followTolerancePixels = 24;
  let followsLatest = true;
  let renderedSessionId = getSessionId();
  // `scroll` is dispatched asynchronously: by the time the handler runs the
  // transcript may have grown (a streaming card revealing its reasoning) or we
  // may have pinned the viewport ourselves. `scrollTop` then still matches the
  // last position we know about, so that event is self-induced rather than a
  // reader scrolling away and must not stop the follow. Remember the position we
  // last observed or set so content growth cannot masquerade as a scroll-up.
  let lastScrollTop = chatRoot().scrollTop;

  /**
   * Return whether the viewport is effectively resting at the transcript end.
   *
   * Returns:
   *   Whether a newly appended message may move the viewport downward.
   */
  function isAtLatest() {
    const chat = chatRoot();
    const distance = chat.scrollHeight - chat.clientHeight - chat.scrollTop;
    return distance <= followTolerancePixels;
  }

  /**
   * Record one follow-state transition and notify the owning controller.
   *
   * Args:
   *   next: Whether the reader should now follow the latest turn.
   *
   * Returns:
   *   None. Notifications are deduplicated so subscribers only see real changes.
   */
  function setFollowState(next) {
    const value = Boolean(next);
    if (value === followsLatest) return;
    followsLatest = value;
    onFollowChange(value);
  }

  /**
   * Keep the follow state in sync with deliberate user scrolling.
   *
   * Returns:
   *   None. Reaching the transcript end resumes following; scrolling up away
   *   from it stops the follow so a new delta no longer moves the viewport.
   */
  function updateFollowState() {
    const chat = chatRoot();
    const top = chat.scrollTop;
    // Content growth and our own `scrollTop` writes do not move the viewport, so
    // an event whose position we already know carries no reader intent. Only a
    // real position change (a wheel/touch/keyboard/drag scroll, or the browser
    // re-clamping after the transcript shrank) may change the follow state.
    if (Math.abs(top - lastScrollTop) < 1) return;
    lastScrollTop = top;
    setFollowState(isAtLatest());
  }

  /**
   * Scroll only when the reader had already chosen to follow the latest turn.
   *
   * Returns:
   *   None. Historical reading position is otherwise preserved exactly.
   */
  function scrollToLatestIfFollowing() {
    if (!followsLatest) return;
    scrollChatTo(chatRoot().scrollHeight);
  }

  /**
   * Move the transcript viewport and record the position as self-induced.
   *
   * Args:
   *   top: Requested scroll offset (clamped by the browser to the real maximum).
   *
   * Returns:
   *   None. `lastScrollTop` mirrors the clamped value so the queued `scroll`
   *   event it produces is recognized as our own and ignored.
   */
  function scrollChatTo(top) {
    const chat = chatRoot();
    chat.scrollTop = top;
    lastScrollTop = chat.scrollTop;
  }

  /**
   * Jump back to the transcript end and resume following.
   *
   * Returns:
   *   None. Backs the transcript "scroll to bottom" affordance.
   */
  function followLatest() {
    setFollowState(true);
    scrollChatTo(chatRoot().scrollHeight);
  }

  /**
   * Report the current follow state so a rebuild can preserve it.
   *
   * Returns:
   *   Whether the reader is currently following the latest turn.
   */
  function isFollowing() {
    return followsLatest;
  }

  chatRoot().addEventListener("scroll", updateFollowState, { passive: true });
  // `scrollend` catches momentum/scrollbar drags whose final frame lands exactly
  // on the end, so following resumes even when no further scroll event queues.
  chatRoot().addEventListener("scrollend", updateFollowState, { passive: true });

  function removeWelcome() {
    chatRoot().querySelector(".welcome")?.remove();
  }

  async function copyResult(text, button) {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = t("callReader.copied");
      setTimeout(() => { button.textContent = t("chat.copyResult"); }, 1200);
    } catch {
      button.textContent = t("chat.copyFailed");
    }
  }

  /**
   * Convert a quoted Python literal into a JSON string without evaluating it.
   *
   * @param {string} source Legacy Python-repr container text.
   * @returns {string|null} Equivalent JSON text, or ``null`` when malformed.
   */
  function legacyPythonContainerToJson(source) {
    let json = "";
    for (let index = 0; index < source.length; index += 1) {
      const current = source[index];
      if (current === "'" || current === '"') {
        const quote = current;
        let value = "";
        let closed = false;
        for (index += 1; index < source.length; index += 1) {
          const next = source[index];
          if (next === quote) { closed = true; break; }
          if (next !== "\\") { value += next; continue; }
          index += 1;
          const escape = source[index];
          if (escape === undefined) return null;
          const simple = { n: "\n", r: "\r", t: "\t", b: "\b", f: "\f", v: "\v" };
          if (Object.hasOwn(simple, escape)) { value += simple[escape]; continue; }
          if (escape === "x" || escape === "u") {
            const width = escape === "x" ? 2 : 4;
            const hex = source.slice(index + 1, index + 1 + width);
            if (!new RegExp(`^[0-9a-fA-F]{${width}}$`).test(hex)) return null;
            value += String.fromCodePoint(Number.parseInt(hex, 16));
            index += width;
            continue;
          }
          value += escape;
        }
        if (!closed) return null;
        json += JSON.stringify(value);
        continue;
      }
      if (source.startsWith("True", index) && !/[A-Za-z0-9_]/.test(source[index - 1] || "") && !/[A-Za-z0-9_]/.test(source[index + 4] || "")) {
        json += "true"; index += 3; continue;
      }
      if (source.startsWith("False", index) && !/[A-Za-z0-9_]/.test(source[index - 1] || "") && !/[A-Za-z0-9_]/.test(source[index + 5] || "")) {
        json += "false"; index += 4; continue;
      }
      if (source.startsWith("None", index) && !/[A-Za-z0-9_]/.test(source[index - 1] || "") && !/[A-Za-z0-9_]/.test(source[index + 4] || "")) {
        json += "null"; index += 3; continue;
      }
      json += current;
    }
    return json;
  }

  /**
   * Decode JSON supplied as an object or as one/more JSON-encoded strings.
   *
   * A tool adapter may serialize its payload before it reaches the event log.
   * Repeatedly unwrapping JSON-looking strings restores quotes, newlines, and
   * Unicode escapes. A constrained non-evaluating fallback also recognizes
   * old Python ``str(dict)`` event values so historical and live cards share
   * the same structured renderer.
   *
   * @param {*} value Tool argument or result payload.
   * @returns {{decoded: *, parsed: boolean}} Decoded JSON and parse status.
   */
  function decodeJson(value) {
    let decoded = value;
    let parsed = false;
    for (let depth = 0; depth < 3 && typeof decoded === "string"; depth += 1) {
      const text = decoded.trim();
      if (!text || !/^(?:\{|\[|\")/.test(text)) break;
      try {
        decoded = JSON.parse(text);
        parsed = true;
      } catch {
        const legacyJson = legacyPythonContainerToJson(text);
        if (!legacyJson) break;
        try {
          decoded = JSON.parse(legacyJson);
          parsed = true;
        } catch {
          break;
        }
      }
    }
    return { decoded, parsed: parsed || (value !== null && typeof value === "object") };
  }

  /**
   * Unwrap only complete JSON-string layers for display.
   *
   * JSON payloads occasionally preserve a nested string such as
   * ``\"line one\\nline two\"``. Parsing that complete string restores its
   * actual newline. This deliberately does not replace arbitrary ``\\n`` text:
   * raw stdout and code snippets may need those two literal characters.
   *
   * @param {*} value JSON scalar value to display.
   * @returns {string} Human-readable scalar text with verified JSON escapes decoded.
   */
  function decodeDisplayString(value) {
    let text = String(value ?? "");
    for (let depth = 0; depth < 3; depth += 1) {
      const candidate = text.trim();
      if (!(candidate.startsWith('"') && candidate.endsWith('"'))) break;
      try {
        const decoded = JSON.parse(candidate);
        if (typeof decoded !== "string") break;
        text = decoded;
      } catch {
        break;
      }
    }
    return text;
  }

  /**
   * Render JSON as a bounded hierarchy instead of a single escaped blob.
   *
   * @param {*} value Parsed JSON value to render.
   * @returns {string} Escaped HTML for a recursive JSON tree.
   */
  function renderJson(value) {
    if (Array.isArray(value)) {
      const children = value.map((item, index) => `<li><span class="json-key">[${index}]</span>${renderJson(item)}</li>`).join("");
      return `<details class="json-node" open><summary>${escapeHtml(t("chat.jsonArraySummary", { count: value.length }))}</summary><ul>${children}</ul></details>`;
    }
    if (value && typeof value === "object") {
      const entries = Object.entries(value);
      const children = entries.map(([key, item]) => `<li><span class="json-key">${escapeHtml(key)}</span>${renderJson(item)}</li>`).join("");
      return `<details class="json-node" open><summary>${escapeHtml(t("chat.jsonObjectSummary", { count: entries.length }))}</summary><ul>${children}</ul></details>`;
    }
    if (value === null) return '<span class="json-value json-null">null</span>';
    if (typeof value === "boolean" || typeof value === "number") return `<span class="json-value">${escapeHtml(String(value))}</span>`;
    return `<span class="json-value json-string">${escapeHtml(decodeDisplayString(value))}</span>`;
  }

  /**
   * Choose the structured JSON view when possible; preserve stdout verbatim otherwise.
   *
   * @param {*} value Tool argument or result payload.
   * @param {string} emptyText Placeholder for an absent payload.
   * @returns {string} Escaped HTML for either JSON or a raw text block.
   */
  function renderToolPayload(value, emptyText) {
    if (value === undefined || value === null || value === "") return `<p class="tool-empty">${escapeHtml(emptyText)}</p>`;
    const { decoded, parsed } = decodeJson(value);
    if (parsed) return `<div class="tool-json">${renderJson(decoded)}</div>`;
    return `<pre class="tool-stdout">${escapeHtml(String(value))}</pre>`;
  }

  /** Convert an error value into readable text instead of ``[object Object]``. */
  function errorText(value, fallback = "") {
    if (value === undefined || value === null || value === "") return fallback;
    if (typeof value === "string") return value;
    if (typeof value === "object") {
      const message = value.message ?? value.detail ?? value.reason ?? value.error;
      if (message !== undefined && message !== null && message !== "") return errorText(message, fallback);
      const type = value.type ?? value.name;
      if (type) return String(type);
      try { return JSON.stringify(value); } catch { return fallback; }
    }
    return String(value);
  }

  const TERMINATED_PHASE_LABELS = {
    preparing: t("chat.phasePreparing"),
    model_generation: t("chat.phaseModelGeneration"),
    tool_arguments: t("chat.phaseToolArguments"),
    tool_execution: t("chat.phaseToolExecution"),
    context_commit: t("chat.phaseContextCommit"),
    round_boundary: t("chat.phaseRoundBoundary"),
  };
  const TERMINATED_OUTCOME_LABELS = {
    stopped: t("runtime.stopped"),
    failed: t("agentEditor.state.failed"),
    interrupted: t("chat.outcomeInterrupted"),
  };
  const TOOL_STATUS_LABELS = {
    completed: t("runtime.completed"),
    failed: t("agentEditor.state.failed"),
    unconfirmed: t("chat.toolStatusUnconfirmed"),
    not_started: t("plan.status.notStarted"),
    running: t("pane.executing"),
    generating: t("pane.generatingArgs"),
  };

  /** Format a wall-clock duration in milliseconds as a compact human label. */
  function formatDuration(durationMs) {
    const ms = Number(durationMs);
    if (!Number.isFinite(ms) || ms < 0) return "";
    if (ms < 1000) return `${Math.round(ms)}ms`;
    return `${(ms / 1000).toFixed(ms < 10000 ? 2 : 1)}s`;
  }

  /** Return a short, useful description for the visible tool event row. */
  function toolPreview(tool = {}) {
    const value = tool.arguments ?? tool.args;
    if (value === undefined || value === null || value === "") return "";
    let parsed = value;
    if (typeof value === "string") {
      try { parsed = JSON.parse(value); } catch { parsed = value; }
    }
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const preferred = ["command", "cmd", "path", "file", "query", "name"];
      const entry = preferred.map(key => [key, parsed[key]]).find(([, item]) => item !== undefined && item !== null && item !== "");
      if (entry) return String(entry[1]);
      const first = Object.values(parsed).find(item => typeof item === "string" && item.trim());
      if (first) return String(first);
    }
    return String(parsed);
  }

  function renderTools(tools = []) {
    if (!tools.length) return "";
    const calls = tools.map((tool) => {
      const duration = formatDuration(tool.duration_ms);
      const badge = duration ? `<span class="tool-duration">${escapeHtml(duration)}</span>` : "";
      const preview = toolPreview(tool);
      const previewMarkup = preview ? `<span class="tool-call-preview">${escapeHtml(preview)}</span>` : "";
      const rawStatus = String(tool.status || (tool.ok === false ? "failed" : "completed"));
      const status = /^[a-z_]+$/.test(rawStatus)
        ? (TOOL_STATUS_LABELS[rawStatus] || rawStatus)
        : rawStatus;
      const hasResult = tool.result !== undefined && tool.result !== null && tool.result !== "";
      const resultBlock = hasResult
        ? `<p>${escapeHtml(t("trace.kindResult"))}</p>${renderToolPayload(tool.result, t("chat.toolNoResult"))}`
        : (rawStatus === "completed" ? `<p>${escapeHtml(t("trace.kindResult"))}</p>${renderToolPayload(tool.result, t("chat.toolNoResult"))}` : "");
      return `
      <article class="tool-call" data-tool-status="${escapeHtml(rawStatus)}">
        <div class="tool-call-summary"><span class="tool-call-icon" aria-hidden="true">↳</span><strong>${escapeHtml(tool.name || t("chat.toolCall"))}</strong><span class="tool-call-status">${escapeHtml(status)}</span>${badge}${previewMarkup}</div>
        <details class="tool-call-details"><summary>${escapeHtml(t("chat.toolDetailsSummary"))}</summary><p>${escapeHtml(t("chat.toolArguments"))}</p>
        ${renderToolPayload(tool.arguments, t("chat.toolNoArguments"))}${resultBlock}</details>
      </article>`;
    }).join("");
    return `<section class="tool-calls" aria-label="${escapeHtml(t("chat.toolCall"))}"><div class="tool-calls-heading"><span>${escapeHtml(t("chat.toolCall"))}</span><b>${tools.length}</b></div><div class="tool-call-list">${calls}</div></section>`;
  }

  /** Format an epoch timestamp (seconds or milliseconds) as local HH:MM:SS. */
  function formatClock(timestamp) {
    let epochSeconds = Number(timestamp);
    if (!Number.isFinite(epochSeconds) || epochSeconds <= 0) return "";
    if (epochSeconds > 10_000_000_000) epochSeconds /= 1000;
    const date = new Date(epochSeconds * 1000);
    const pad = (value) => String(value).padStart(2, "0");
    return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
  }

  /** One-line token accounting footer for one completed model round. */
  function buildTokenStats(usage, modelDurationMs = null, timestamp = null, roundDurationMs = null) {
    if (!usage || typeof usage !== "object") return "";
    const n = (value) => {
      const numeric = Number(value);
      return Number.isFinite(numeric) ? Math.max(0, numeric) : 0;
    };
    const fmt = (value) => n(value).toLocaleString();
    const input = n(usage.input);
    const cached = n(usage.cached);
    const miss = Math.max(0, input - cached);
    const output = n(usage.output);
    const reasoning = n(usage.reasoning);
    const total = n(usage.total);
    // Old checkpoints deliberately have no footer; do not present six zeroes
    // as though their per-turn observation data had been recorded.
    if (![input, cached, output, reasoning, total].some((value) => value > 0)) return "";
    const modelMs = n(modelDurationMs);
    const seconds = modelMs / 1000;
    const cacheRate = input > 0 ? `${((cached / input) * 100).toFixed(1)}%` : "—";
    const details = [
      `↑ ${fmt(input)}`,
      t("chat.tokensCached", { value: fmt(cached) }),
      t("chat.tokensCacheMiss", { value: fmt(miss) }),
      `↓ ${fmt(output)}`,
      `${t("callReader.reasoning")} ${fmt(reasoning)}`,
      t("chat.tokensTotal", { value: fmt(total) }),
      `${t("pane.cacheHitRate")} ${cacheRate}`,
    ];
    if (seconds > 0 && output > 0) {
      details.push(`${(output / seconds).toFixed(1)} tok/s`);
    }
    // The block's end time is the durable round timestamp; the start is end
    // minus the full round duration (fall back to the model duration).
    let end = Number(timestamp);
    if (end > 10_000_000_000) end /= 1000;
    const spanMs = n(roundDurationMs) || modelMs;
    if (Number.isFinite(end) && end > 0) {
      const startText = formatClock(end - spanMs / 1000);
      const endText = formatClock(end);
      if (startText && endText) {
        details.push(t("chat.tokensStart", { time: startText }), t("chat.tokensEnd", { time: endText }));
      }
    }
    return `<footer class="message-tokens" aria-label="${escapeHtml(t("chat.tokensAria"))}">${escapeHtml(details.join(" · "))}</footer>`;
  }

  function buildImageGallery(images) {
    if (!Array.isArray(images) || !images.length) return null;
    const gallery = document.createElement("div"); gallery.className = "message-images";
    for (const image of images) {
      const url = attachmentImageUrl(getSessionId(), image); if (!url) continue;
      const link = document.createElement("a"); link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer";
      const thumb = document.createElement("img"); thumb.src = url; thumb.alt = image.filename || t("chat.imageAttachmentAlt"); thumb.loading = "lazy";
      thumb.addEventListener("error", () => { const missing=document.createElement("span"); missing.textContent=t("chat.imageUnavailable", { name: thumb.alt }); thumb.replaceWith(missing); }, {once:true});
      link.append(thumb); gallery.append(link);
    }
    return gallery.childElementCount ? gallery : null;
  }

  /** Build one transcript card without inserting it into the document. */
  function buildMessage(message, agentName = "") {
    const { role, content, reasoning = "", tools = [], usage = null,
      model_duration_ms = null, round_duration_ms = null, duration_ms = null,
      timestamp = null, created_at = null } = message;
    if (role === "steer") return buildSteer(message);
    if (role === "assistant" && (message.kind === "terminated_round" || message.terminated === true)) {
      return buildTerminatedMessage(message, agentName);
    }

    const element = document.createElement("article");
    element.className = `message ${role}`;
    const isUser = role === "user";
    const isAgentReply = role === "assistant";
    const speaker = isUser ? t("chat.speakerYou") : (agentName || getAgentLabel() || "Coordinator");
    const copy = role === "assistant" && content
      ? `<button class="copy-result" type="button">${escapeHtml(t("chat.copyResult"))}</button>` : "";

    // Reasoning is visible before the formal answer in both live and restored
    // transcript cards, so readers see the model's working context first.
    const contentClass = isAgentReply ? "markdown" : "plain-text";
    const messageTimestamp = timestamp ?? created_at;
    const completeDuration = round_duration_ms ?? duration_ms;
    element.innerHTML = `<div class="message-meta"><div class="role role-${isUser ? "user" : "agent"}"><i></i><span>${escapeHtml(speaker)}</span></div><small>${escapeHtml(isUser ? t("chat.roleUserInput") : t("chat.roleAgentReply"))}</small>${copy}</div>${reasoning ? `<details class="reasoning" aria-label="${escapeHtml(t("chat.reasoning"))}"><summary>${escapeHtml(t("chat.reasoning"))}</summary><div class="markdown" data-message-reasoning></div></details>` : ""}${content ? `<div class="bubble ${contentClass}" data-message-content></div>` : ""}${renderTools(tools)}${role === "assistant" ? buildTokenStats(usage, model_duration_ms, messageTimestamp, completeDuration) : ""}`;
    const contentTarget = element.querySelector("[data-message-content]");
    if (contentTarget) {
      if (isAgentReply) renderMarkdownInto(contentTarget, content);
      else contentTarget.textContent = content;
    }
    const reasoningTarget = element.querySelector("[data-message-reasoning]");
    const gallery = buildImageGallery(message.images);
    if (gallery) element.append(gallery);
    if (reasoningTarget) renderMarkdownInto(reasoningTarget, reasoning);
    element.querySelector(".copy-result")?.addEventListener("click", () =>
      copyResult(content, element.querySelector(".copy-result")));
    return element;
  }

  /** Build one durable card for a round that never committed. */
  function buildTerminatedMessage(message, agentName = "") {
    const content = String(message.content || "");
    const reasoning = String(message.reasoning || "");
    const tools = Array.isArray(message.tools) ? message.tools : [];
    const termination = message.termination && typeof message.termination === "object" ? message.termination : message;
    const phase = String(termination.phase || message.phase || "unknown");
    const outcome = String(termination.outcome || message.outcome || "interrupted");
    const phaseLabel = TERMINATED_PHASE_LABELS[phase] || phase;
    const outcomeLabel = TERMINATED_OUTCOME_LABELS[outcome] || outcome;
    const safeOutcome = ["stopped", "failed", "interrupted"].includes(outcome) ? outcome : "interrupted";
    const reason = errorText(termination.reason ?? message.reason ?? "", "");
    const error = errorText(termination.error ?? message.error, "");
    const saveError = errorText(termination.save_error ?? message.save_error, "");
    const speaker = agentName || getAgentLabel() || "Coordinator";
    const element = document.createElement("article");
    element.className = `message assistant terminated-round ${safeOutcome}`;
    const roundId = String(message.round_id || `${message.invocation_id || ""}:${message.round || ""}`);
    if (roundId) element.dataset.roundId = roundId;
    if (message.event_id) element.dataset.eventId = String(message.event_id);
    const copy = content ? `<button class="copy-result" type="button">${escapeHtml(t("chat.copyContent"))}</button>` : "";
    const details = [
      `<span class="terminated-phase">${escapeHtml(phaseLabel)}</span>`,
      `<span class="terminated-outcome">${escapeHtml(outcomeLabel)}</span>`,
    ].join("");
    const reasonBlock = reason ? `<p class="terminated-reason">${escapeHtml(reason)}</p>` : "";
    const errorBlock = error && error !== reason ? `<p class="terminated-reason">${escapeHtml(error)}</p>` : "";
    const saveBlock = (message.save_failed || termination.save_failed)
      ? `<p class="terminated-save-error">${escapeHtml(t("chat.contextSaveFailed", { error: saveError || t("chat.checkpointSaveFailed") }))}</p>`
      : "";
    const args = String(message.tool_arguments || "");
    const argsBlock = args ? `<details class="terminated-tool-args"><summary>${escapeHtml(t("chat.terminatedToolArgs"))}</summary><pre>${escapeHtml(args)}</pre></details>` : "";
    element.innerHTML = `<div class="message-meta"><div class="role role-agent"><i></i><span>${escapeHtml(speaker)}</span></div><small>${escapeHtml(t("chat.terminatedRoundMeta", { outcome: outcomeLabel }))}</small>${copy}</div><div class="terminated-banner"><div class="terminated-title"><strong>${escapeHtml(t("chat.terminatedTitle", { phase: phaseLabel }))}</strong><span>${details}</span></div>${reasonBlock}${errorBlock}${saveBlock}</div>${reasoning ? `<details class="reasoning" aria-label="${escapeHtml(t("chat.reasoning"))}" open><summary>${escapeHtml(t("chat.reasoning"))}</summary><div class="markdown" data-message-reasoning></div></details>` : ""}${content ? '<div class="bubble markdown" data-message-content></div>' : ""}${argsBlock}${renderTools(tools)}`;
    const contentTarget = element.querySelector("[data-message-content]");
    if (contentTarget) renderMarkdownInto(contentTarget, content);
    const reasoningTarget = element.querySelector("[data-message-reasoning]");
    if (reasoningTarget) renderMarkdownInto(reasoningTarget, reasoning);
    element.querySelector(".copy-result")?.addEventListener("click", () =>
      copyResult(content, element.querySelector(".copy-result")));
    return element;
  }

  function buildSteer(message) {
    const text = String(message.content || "");
    const steering = message.steering || {};
    const images = Array.isArray(message.images) ? message.images : (Array.isArray(steering.images) ? steering.images : []);
    const id = String(steering.id || "");
    const recipients = Array.isArray(steering.recipients) ? steering.recipients : [];
    const applied = new Set(Array.isArray(steering.applied_agents) ? steering.applied_agents : []);
    const scope = steering.scope === "all" ? t("chat.steerScopeAll", { count: recipients.length }) : String(steering.scope || "Agent");
    const appliedCount = [...applied].filter((agent) => recipients.includes(agent)).length;
    const status = recipients.length ? t("chat.steerAppliedCount", { applied: appliedCount, count: recipients.length }) : t("chat.steerNoRecipients");
    const deliveries = recipients.length
      ? `<div class="steer-deliveries">${recipients.map((agent) => `<span class="${applied.has(agent) ? "applied" : "pending"}">${escapeHtml(agent)} ${applied.has(agent) ? "✓" : escapeHtml(t("chat.steerPending"))}</span>`).join("")}</div>`
      : "";
    const element = document.createElement("article");
    element.className = "message steer";
    if (id) element.dataset.steerId = id;
    element.innerHTML = `<div class="message-meta"><div class="role role-steer"><i></i><span>${escapeHtml(t("chat.steerRole"))}</span></div><small>${escapeHtml(scope)} · ${escapeHtml(status)}</small></div>${text ? `<div class="bubble plain-text">${escapeHtml(text)}</div>` : ""}${deliveries}`;
    const gallery = buildImageGallery(images);
    if (gallery) {
      const deliveriesNode = element.querySelector(".steer-deliveries");
      if (deliveriesNode) deliveriesNode.before(gallery); else element.append(gallery);
    }
    return element;
  }

  function append(message, agentName = "") {
    removeWelcome();
    const chat = chatRoot();
    chat.append(buildMessage(message, agentName));
    scrollToLatestIfFollowing();
  }

  function upsertCompaction(event = {}) {
    removeWelcome();
    const chat = chatRoot();
    const id = String(event.id || `${event.agent || "coordinator"}:${event.round || "manual"}`);
    let element = chat.querySelector(`[data-compaction-id="${CSS.escape(id)}"]`);
    if (!element) {
      element = document.createElement("article");
      element.className = "message compaction-card";
      element.dataset.compactionId = id;
      chat.append(element);
    }
    const existingPreview = element.querySelector(".compaction-preview");
    if (existingPreview && event.preview) {
      existingPreview.textContent = String(event.preview);
      scrollToLatestIfFollowing();
      return;
    }
    const state = String(event.state || "running");
    const agent = String(event.agent || "coordinator");
    const title = state === "success" ? t("chat.compactionCompleted") : state === "failed" ? t("pane.compactionFailedLong") : state === "cancelled" ? t("chat.compactionCancelled") : t("chat.compactionRunning");
    const stages = Array.isArray(event.stages) ? event.stages : [];
    const details = stages.map(stage => `<li class="${escapeHtml(String(stage.state || ""))}"><span>${escapeHtml(String(stage.label || stage.detail || ""))}</span>${stage.value ? `<small>${escapeHtml(String(stage.value))}</small>` : ""}</li>`).join("");
    const canStop = state === "running" && typeof onCompactStop === "function";
    // The terminal stage repeats the title ("上下文压缩完成"), so the status chip
    // only renders when it adds something the title does not already say.
    const detail = String(event.detail || "");
    const status = detail && detail !== title ? `<span class="compaction-state ${escapeHtml(state)}">${escapeHtml(detail)}</span>` : "";
    element.innerHTML = `<div class="message-meta"><div class="role role-system"><i></i><span>${escapeHtml(t("chat.compactionAgent", { agent }))}</span></div><small>${escapeHtml(event.manual ? t("chat.compactionManual") : t("chat.compactionAutomatic"))}</small></div><div class="compaction-head"><strong>${escapeHtml(title)}</strong>${status}</div>${details ? `<ul class="compaction-stages">${details}</ul>` : ""}${event.error ? `<p class="compaction-error">${escapeHtml(String(event.error))}</p>` : ""}${canStop ? `<div class="compaction-actions"><button type="button" data-compact-stop>${escapeHtml(t("chat.compactionStop"))}</button></div>` : ""}`;
    if (event.preview) {
      const preview = document.createElement("pre");
      preview.className = "compaction-preview";
      preview.textContent = String(event.preview);
      element.append(preview);
    }
    element.querySelector("[data-compact-stop]")?.addEventListener("click", () => onCompactStop(agent));
    scrollToLatestIfFollowing();
  }

  function upsertSteer(steering) {
    removeWelcome();
    const chat = chatRoot();
    const id = String(steering?.id || "");
    const next = buildSteer({ role: "steer", content: steering?.text || "", images: Array.isArray(steering?.images) ? steering.images : [], steering });
    const existing = id ? chat.querySelector(`[data-steer-id="${CSS.escape(id)}"]`) : null;
    if (existing) existing.replaceWith(next);
    else chat.append(next);
    scrollToLatestIfFollowing();
  }

  function beginStream(agentName = "") {
    /** Create one mutable assistant card for provider text/thinking deltas. */
    removeWelcome();
    const element = document.createElement("article");
    const speaker = agentName || getAgentLabel() || "Coordinator";
    element.className = "message assistant streaming";
    element.innerHTML = `<div class="message-meta"><div class="role role-agent"><i></i><span>${escapeHtml(speaker)}</span></div><small>${escapeHtml(t("chat.streaming"))}</small></div><details class="reasoning" aria-label="${escapeHtml(t("chat.reasoning"))}" hidden open><summary>${escapeHtml(t("chat.reasoning"))}</summary><div class="markdown"></div></details><div class="bubble markdown"></div><section class="tool-calls streaming-tool-calls" hidden aria-label="${escapeHtml(t("chat.toolCall"))}"><div class="tool-calls-heading"><span>${escapeHtml(t("chat.toolCall"))}</span><b data-stream-tool-count>0</b></div><div class="tool-call-list" data-stream-tool-list></div></section>`;
    chatRoot().append(element);
    scrollToLatestIfFollowing();
    const reasoningTarget = element.querySelector(".reasoning .markdown");
    let reasoningFollowsLatest = true;
    const updateReasoningFollow = () => {
      reasoningFollowsLatest = reasoningTarget.scrollHeight - reasoningTarget.clientHeight - reasoningTarget.scrollTop <= followTolerancePixels;
    };
    reasoningTarget.addEventListener("scroll", updateReasoningFollow, { passive: true });
    const afterReasoningRender = () => {
      if (reasoningFollowsLatest) reasoningTarget.scrollTop = reasoningTarget.scrollHeight;
      scrollToLatestIfFollowing();
    };
    const reasoningRenderer = createMarkdownStream(reasoningTarget, afterReasoningRender);
    const contentRenderer = createMarkdownStream(element.querySelector(".bubble"), scrollToLatestIfFollowing);
    const toolTimers = new Map();
    const toolFields = new WeakMap();
    function updateTool(tool = {}) {
      const id = String(tool.call_id || `${tool.round || ""}:${tool.name || "tool"}`);
      const tools = element.querySelector(".streaming-tool-calls");
      const list = element.querySelector("[data-stream-tool-list]");
      tools.hidden = false;
      let card = list.querySelector(`[data-tool-call-id="${CSS.escape(id)}"]`);
      let fields = card ? toolFields.get(card) : null;
      if (!fields) {
        // The card shell and its payload hosts are created once. Streaming then
        // rewrites only the fields that changed instead of rebuilding the whole
        // card, which also kept collapsing a payload the reader had opened.
        if (!card) {
          card = document.createElement("article");
          card.className = "tool-call";
          card.dataset.toolCallId = id;
          list.append(card);
        }
        card.innerHTML = `<div class="tool-call-summary"><span class="tool-call-icon" aria-hidden="true">↳</span><strong data-tool-name></strong><span class="tool-live-status" data-tool-status></span><span class="tool-duration" data-tool-duration hidden></span><span class="tool-call-preview" data-tool-preview hidden></span></div><details class="tool-call-details"><summary>${escapeHtml(t("chat.toolDetailsSummary"))}</summary><p>${escapeHtml(t("chat.toolArguments"))}</p><div data-tool-args></div><div data-tool-result hidden></div></details>`;
        fields = {
          name: card.querySelector("[data-tool-name]"),
          status: card.querySelector("[data-tool-status]"),
          duration: card.querySelector("[data-tool-duration]"),
          preview: card.querySelector("[data-tool-preview]"),
          args: card.querySelector("[data-tool-args]"),
          result: card.querySelector("[data-tool-result]"),
          nameText: null,
          statusText: null,
          durationText: null,
          previewText: null,
          argsValue: null,
          resultValue: null,
        };
        toolFields.set(card, fields);
      }
      element.querySelector("[data-stream-tool-count]").textContent = String(list.children.length);
      const name = String(tool.name || t("chat.toolCall"));
      if (fields.nameText !== name) { fields.nameText = name; fields.name.textContent = name; }
      const status = String(tool.status || t("pane.generatingArgs"));
      if (fields.statusText !== status) { fields.statusText = status; fields.status.textContent = status; }
      const started = Number(tool.started_at || 0);
      const elapsed = started > 0 ? Math.max(0, Date.now() / 1000 - started) * 1000 : null;
      const duration = tool.duration_ms ?? elapsed;
      const durationText = duration == null ? "" : formatDuration(duration);
      if (fields.durationText !== durationText) {
        fields.durationText = durationText;
        fields.duration.textContent = durationText;
        fields.duration.hidden = !durationText;
      }
      const args = tool.arguments ?? tool.raw_arguments ?? "";
      const previewText = toolPreview({ ...tool, arguments: args });
      if (fields.previewText !== previewText) {
        fields.previewText = previewText;
        fields.preview.textContent = previewText;
        fields.preview.hidden = !previewText;
      }
      if (fields.argsValue !== args) {
        fields.argsValue = args;
        fields.args.innerHTML = renderToolPayload(args, t("chat.toolReceivingArgs"));
      }
      const result = tool.result;
      if (fields.resultValue !== result) {
        fields.resultValue = result;
        fields.result.innerHTML = result === undefined ? "" : `<p>${escapeHtml(t("trace.kindResult"))}</p>${renderToolPayload(result, t("chat.toolNoResult"))}`;
        fields.result.hidden = result === undefined;
      }
      if (started > 0 && ["running", t("pane.executing")].includes(status) && !toolTimers.has(id)) {
        // Tick only the duration node. Rebuilding the card on every tick would
        // collapse the payload the reader opened while the tool is still running.
        const timer = setInterval(() => {
          if (!card.isConnected) { clearInterval(timer); toolTimers.delete(id); return; }
          fields.durationText = formatDuration(Math.max(0, Date.now() / 1000 - started) * 1000);
          fields.duration.textContent = fields.durationText;
          fields.duration.hidden = !fields.durationText;
        }, 250);
        toolTimers.set(id, timer);
      }
      if (!["running", t("pane.executing")].includes(status) && toolTimers.has(id)) {
        clearInterval(toolTimers.get(id)); toolTimers.delete(id);
      }
    }
    return {
      update(content, reasoning) {
        const reasoningSection = element.querySelector(".reasoning");
        reasoningSection.hidden = !reasoning;
        reasoningRenderer.update(reasoning);
        contentRenderer.update(content);
      },
      updateTools(tools) {
        for (const tool of tools) updateTool(tool);
        scrollToLatestIfFollowing();
      },
      flush() { reasoningRenderer.flush(); contentRenderer.flush(); },
      remove() { for (const timer of toolTimers.values()) clearInterval(timer); toolTimers.clear(); reasoningTarget.removeEventListener("scroll", updateReasoningFollow); reasoningRenderer.dispose(); contentRenderer.dispose(); element.remove(); },
    };
  }

  function appendError(title, message, rawContent = "") {
    /** Display a user-visible failure and, when supplied, its raw model reply. */
    removeWelcome();
    const element = document.createElement("article");
    element.className = "run-error";
    const raw = rawContent
      ? `<details class="run-error-raw"><summary>${escapeHtml(t("chat.rawAgentReply"))}</summary><pre>${escapeHtml(rawContent)}</pre></details>`
      : "";
    const readable = errorText(message, "");
    element.innerHTML = `<strong>⚠ ${escapeHtml(title)}</strong><p>${escapeHtml(readable || t("chat.noErrorDetail"))}</p>${raw}`;
    chatRoot().append(element);
    scrollToLatestIfFollowing();
  }

  function appendWarning(title, message = "") {
    /** Display a non-fatal run warning without presenting the run as failed. */
    removeWelcome();
    const element = document.createElement("article");
    element.className = "run-warning";
    const readable = errorText(message, "");
    element.innerHTML = `<strong>⚠ ${escapeHtml(title)}</strong><p>${escapeHtml(readable || "—")}</p>`;
    chatRoot().append(element);
    scrollToLatestIfFollowing();
  }

  function render(messages, assistantLabel = "coordinator") {
    const chat = chatRoot();
    const previousTop = chat.scrollTop;
    const wasFollowing = followsLatest;
    const sessionChanged = getSessionId() !== renderedSessionId;
    const applyScroll = () => {
      if (sessionChanged || wasFollowing) {
        setFollowState(true);
        scrollChatTo(chat.scrollHeight);
      } else {
        scrollChatTo(previousTop);
      }
      renderedSessionId = getSessionId();
    };
    let loadMore = loadMoreButton();
    if (!loadMore) {
      loadMore = document.createElement("button");
      loadMore.dataset.paneField = "load-more-messages";
 if (root?.dataset?.pane !== "secondary" && !document.getElementById("load-more-messages")) loadMore.id = "load-more-messages";
      loadMore.className = "load-more-messages";
      loadMore.type = "button";
      loadMore.textContent = t("chat.loadEarlier");
    }
    chat.replaceChildren(loadMore);
    if (!messages.length) {
      loadMore.insertAdjacentHTML("afterend", `<div class="welcome"><h2>${escapeHtml(t("chat.emptyTitle"))}</h2><p>${escapeHtml(t("chat.emptyBody"))}</p></div>`);
      applyScroll();
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const message of messages) {
      fragment.append(buildMessage(message, message.role === "assistant" ? (message.agent || assistantLabel) : ""));
    }
    loadMore.after(fragment);
    // Rehydration replaces the view, so restore the reader's prior position
    // unless they were already following the latest turn (or switched sessions).
    applyScroll();
  }

  return { append, appendError, appendWarning, beginStream, buildMessage, followLatest, isFollowing, removeWelcome, render, scrollToLatestIfFollowing, upsertSteer, upsertCompaction };
}
