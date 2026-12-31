import { $, escapeHtml } from "./dom.js";
import { isRuntimeWarning, runtimeWarningPresentation } from "./runtime-notice.js?v=runtime-notice-1";
import { t } from "../i18n.js";

/**
 * Create the expandable event Trace view.
 *
 * Returns:
 *   Functions that classify event records and mutate only `#trace`.
 */
export function createTraceView() {
  function kindFor(event) {
    const type = String(event?.type || event?.event || "event");
    if (event?.event === "error") return "error";
    if (isRuntimeWarning(event)) return "warning";
    if (event?.event === "result") return "result";
    if (event?.event === "stopped") return "stopped";
    return type.includes("tool") ? "tool" : "status";
  }

  function formatTime(timestamp) {
    if (!timestamp) return "";
    const date = new Date(timestamp * 1000);
    return Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString("zh-CN", {
      hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
  }

  function build(title, message = "", data = null, kind = "status", meta = {}) {
    const element = document.createElement("article");
    element.className = `trace-event kind-${kind || "status"}`;
    const labels = { status: t("trace.kindStatus"), tool: t("callReader.tools"), result: t("trace.kindResult"), warning: t("trace.kindWarning"), error: t("pane.statusError"), stopped: t("runtime.stopped") };
    const detail = data ? `<pre>${escapeHtml(JSON.stringify(data, null, 2))}</pre>` : "";
    const agent = meta.agent ? `<span class="trace-agent">${escapeHtml(meta.agent)}</span>` : "";
    const time = meta.time ? `<time class="trace-time">${escapeHtml(meta.time)}</time>` : "";
    element.innerHTML = `<button class="trace-toggle" type="button" aria-expanded="false"><span class="trace-summary"><span class="trace-title"><strong>${escapeHtml(title)}</strong>${agent}</span><small class="trace-label">${labels[kind] || t("trace.kindStatus")}</small></span>${time}<span class="trace-chevron">⌄</span></button><div class="trace-details"><p>${escapeHtml(message)}</p>${detail}</div>`;
    element.querySelector(".trace-toggle").addEventListener("click", () => {
      const expanded = element.classList.toggle("expanded");
      element.querySelector(".trace-toggle").setAttribute("aria-expanded", String(expanded));
    });
    return element;
  }

  // Live events arrive far faster than anyone reads them: the panel keeps the
  // newest nodes and drops the oldest, so one long run cannot grow the DOM
  // without bound the way the in-memory event list is already capped.
  const MAX_EVENT_NODES = 300;

  function trim(target) {
    while (target.childElementCount > MAX_EVENT_NODES) target.lastElementChild.remove();
  }

  function append(title, message = "", data = null, kind = "") {
    const target = $("trace");
    target.querySelector(".empty")?.remove();
    target.prepend(build(title, message, data, kind));
    trim(target);
  }

  function appendEvent(event, position = "prepend") {
    const lifecycle = event.event === "lifecycle";
    const type = String(event.type || event.event || "event");
    const warning = isRuntimeWarning(event) ? runtimeWarningPresentation(event) : null;
    const title = warning ? warning.title : lifecycle ? type.replace("agent:", "").replaceAll("_", " ") : type;
    const node = build(title, event.message || "", event.data || event.usage || null,
      kindFor(event), { time: formatTime(event.timestamp), agent: lifecycle ? event.agent : "" });
    const target = $("trace");
    target.querySelector(".empty")?.remove();
    target[position](node);
    // Only a prepend puts the newest node first, so the tail is always the oldest.
    if (position === "prepend") trim(target);
  }

  return { append, appendEvent, build, formatTime, kindFor };
}
