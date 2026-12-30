/** Safe Markdown projection shared by historical and streamed Agent messages. */
import { marked } from "../vendor/marked/marked.esm.js";
// The version query also invalidates browsers that cached this module while
// the Windows MIME table still served `.mjs` as `text/plain`.
import DOMPurify from "../vendor/dompurify/purify.es.mjs?v=mjs-mime-1";

const MARKDOWN_SANITIZE_OPTIONS = Object.freeze({
  ALLOWED_TAGS: [
    "a", "blockquote", "br", "code", "del", "details", "div", "em",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "kbd", "li",
    "ol", "p", "pre", "s", "span", "strong", "summary", "table",
    "tbody", "td", "th", "thead", "tr", "ul",
  ],
  ALLOWED_ATTR: ["class", "colspan", "href", "start", "title"],
  ALLOWED_URI_REGEXP: /^(?:(?:https?|mailto):|[^a-z]|[a-z+.-]+(?:[^a-z+.-:]|$))/i,
  FORBID_ATTR: ["style"],
});

/**
 * Return whether a sanitized Markdown link uses one browser-safe protocol.
 *
 * Args:
 *   href: Link destination retained by the sanitizer.
 *
 * Returns:
 *   Whether the destination is an HTTP(S) page or an email link.
 */
function isAllowedLink(href) {
  try {
    return ["http:", "https:", "mailto:"].includes(new URL(href).protocol);
  } catch {
    return false;
  }
}

/**
 * Parse Agent Markdown and remove every executable or style-bearing HTML path.
 *
 * Args:
 *   source: Untrusted model text retained as the durable message source.
 *
 * Returns:
 *   Sanitized HTML suitable only for insertion into a host-owned message body.
 */
export function renderMarkdown(source) {
  const parsed = marked.parse(String(source ?? ""), {
    breaks: true,
    gfm: true,
  });
  return DOMPurify.sanitize(parsed, MARKDOWN_SANITIZE_OPTIONS);
}

/**
 * Replace one host-owned element with the safe Markdown projection of raw text.
 *
 * Args:
 *   target: Existing message-body element owned by the workbench.
 *   source: Untrusted Markdown source to project into the element.
 *
 * Returns:
 *   None. The target receives only sanitized parser output.
 */
export function renderMarkdownInto(target, source) {
  target.innerHTML = renderMarkdown(source);
  for (const anchor of target.querySelectorAll("a[href]")) {
    if (!isAllowedLink(anchor.href)) {
      anchor.removeAttribute("href");
      continue;
    }
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
  }
}

// A streaming parse costs O(accumulated length), so projecting the whole reply
// on every animation frame turns one answer into O(n²) work. Full projections
// are throttled; between them only the unparsed tail is written as plain text
// so the reader still sees progress.
const STREAM_RENDER_INTERVAL_MS = 120;
const STREAM_RENDER_CHAR_STEP = 600;

/**
 * Create a throttled renderer for one streaming message field.
 *
 * Args:
 *   target: Existing message body that receives the safe Markdown projection.
 *   afterRender: Optional host callback invoked after a scheduled update.
 *
 * Returns:
 *   Mutable stream view accepting raw cumulative content and a final flush.
 */
export function createMarkdownStream(target, afterRender = () => {}) {
  let source = "";
  let frame = 0;
  let timer = null;
  let disposed = false;
  // Length of `source` already projected by a full parse. Streaming sources are
  // append-only, so the remainder is exactly the not-yet-rendered tail.
  let renderedLength = 0;
  let renderedAt = 0;
  let tail = null;

  function clearTail() {
    if (!tail) return;
    tail.remove();
    tail = null;
  }

  function clearTimer() {
    if (timer === null) return;
    try { clearTimeout(timer); } catch {}
    timer = null;
  }

  /** Project the unparsed tail as text so deltas stay visible between parses. */
  function projectTail() {
    const pending = source.slice(renderedLength);
    if (!pending) { clearTail(); return; }
    if (!tail) {
      tail = document.createElement("span");
      tail.className = "plain-text";
      tail.dataset.streamTail = "";
      target.append(tail);
    }
    tail.textContent = pending;
  }

  /** Project the whole accumulated source through the sanitizing parser. */
  function renderNow() {
    clearTimer();
    clearTail();
    renderMarkdownInto(target, source);
    renderedLength = source.length;
    renderedAt = Date.now();
    afterRender();
  }

  function flush() {
    frame = 0;
    if (disposed) return;
    if (source.length === renderedLength) return;
    const due = !renderedAt || Date.now() - renderedAt >= STREAM_RENDER_INTERVAL_MS;
    if (due || source.length - renderedLength >= STREAM_RENDER_CHAR_STEP) {
      renderNow();
      return;
    }
    projectTail();
    afterRender();
    // A quiet stream must still finish its projection without another delta.
    if (timer === null) timer = setTimeout(() => { timer = null; if (!disposed && !frame) renderNow(); }, STREAM_RENDER_INTERVAL_MS);
  }

  return {
    /**
     * Schedule one latest-value Markdown projection for the next frame.
     *
     * Args:
     *   nextSource: Complete accumulated raw text received so far.
     *
     * Returns:
     *   None. Earlier queued values are coalesced into the latest source.
     */
    update(nextSource) {
      source = String(nextSource ?? "");
      if (!frame && !disposed) frame = requestAnimationFrame(flush);
    },

    /**
     * Immediately project the latest source, including terminal stream text.
     *
     * Returns:
     *   None. A pending animation-frame update is cancelled first.
     */
    flush() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      if (disposed) return;
      renderNow();
    },

    /**
     * Stop pending rendering after the owning message card is removed.
     *
     * Returns:
     *   None. No future DOM mutation occurs for this stream view.
     */
    dispose() {
      disposed = true;
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      clearTimer();
      clearTail();
    },
  };
}
