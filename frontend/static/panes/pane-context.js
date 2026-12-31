/** Pane context: pane identity plus the DOM scope every pane field resolves through.
 *
 * Migrated out of controllers/session-pane-controller.js, same code and same order:
 *   lookup / el / root / isActivePane   46-50
 *   SHARED_FIELDS                       52-56
 *   query                               57-70  (comment 57-60 + resolver 61-70)
 *   isSecondaryPane                     73
 *   composedEl                          113
 *   setStatus                           116-122
 *   setWorkspaceIndicator               123-131
 *   updatePaneIndicators                278-328
 *
 * The only structural edits: the closure variables updatePaneIndicators used to read
 * directly (sessionId, sessionSwitching, selectedAgent) are injected as live
 * accessors, and its `if (!isActivePane()) return;` guard (source line 305) is routed
 * through ifActive(). Judgement points and their timing are unchanged; the DOM writes,
 * i18n keys, null guards and early returns are identical.
 *
 * Both panes (primary/secondary) instantiate this factory. There is no module-level
 * mutable state; SHARED_FIELDS lives per instance because the Set is mutable and one
 * pane must not be able to change the other pane's resolution rules.
 *
 * Concurrency: this module owns no lock, mutex, semaphore, queue or await boundary.
 * It runs on the browser main thread and only reads/writes local DOM, so it adds no
 * entry to the lock-relation documents.
 *
 * Required callbacks (live reads of the owning pane's state, never snapshots):
 *   sessionId()     -> current session id, used to match a peer view
 *   isSwitching()   -> true while a session switch is in flight
 *   selectedAgent() -> current Agent filter id
 */

import { t as i18nT, translateRuntime as i18nTranslateRuntime } from "../i18n.js";

export function createPaneContext({
 root: rootOption = null,
 isActive = null,
 lookup: lookupOption = null,
 shell = {},
 translate = i18nT,
 translateRuntime = i18nTranslateRuntime,
 sessionId: readSessionId,
 isSwitching: readIsSwitching,
 selectedAgent: readSelectedAgent,
} = {}) {
 if (typeof readSessionId !== "function" || typeof readIsSwitching !== "function" || typeof readSelectedAgent !== "function") {
 throw new TypeError("createPaneContext requires the sessionId, isSwitching and selectedAgent accessors (live pane state)");
 }
 const shellRef = shell || {};
 // session-pane-controller.js:46-50
 const lookup = typeof lookupOption === "function"
 ? lookupOption
 : (shellRef.element || ((id) => document.getElementById(id)));
 const el = (id) => lookup(id);
 const root = rootOption || shellRef.root || null;
 const isActivePane = () => (typeof isActive === "function"
 ? isActive()
 : (typeof shellRef.isActive === "function" ? shellRef.isActive() : true));
 // Elements deliberately shared by the whole shell (sidebar and Inspector).
 // session-pane-controller.js:52-56. `agent-row` and `agent-search` match no element
 // in the current DOM; they stay exactly as they are (known dead entries).
 const SHARED_FIELDS = new Set([
 "agent-row", "agent-search", "agent-workspace-entry-summary", "inspector-agents-list",
 "load-more-trace", "open-agent-workspace", "plan-summary", "plan-target-agent", "profile-scope", "refresh-plan",
 "system-prompt", "task-plan", "trace", "usage-agents", "usage-total", "workspace",
 ]);
 // Every pane resolves its own fields first. The secondary template carries
 // data-pane-field attributes and no IDs; shared Inspector/sidebar fields
 // fall back to the document because they are outside both pane roots. A
 // secondary pane never falls back to a primary-pane element by ID.
 // session-pane-controller.js:61-70
 const query = (id) => {
 if (root?.querySelector) {
 const scoped = root.querySelector(`[data-pane-field="${CSS.escape(id)}"]`);
 if (scoped) return scoped;
 const own = root.querySelector(`#${CSS.escape(id)}`);
 if (own) return own;
 if (root.dataset?.pane === "secondary" && !SHARED_FIELDS.has(id)) return null;
 }
 return el(id);
 };
 // session-pane-controller.js:73
 const isSecondaryPane = () => root?.dataset?.pane === "secondary";
 // session-pane-controller.js:113
 const composedEl = (id) => query(id);

 /** The one place that encodes "only the active pane may paint shared DOM".
  * It only answers "active right now?"; every caller keeps its own decision point and
  * timing. A false answer returns undefined and never runs the callback.
  */
 function ifActive(fn) {
 if (!isActivePane()) return undefined;
 return fn();
 }

 /** Status line. session-pane-controller.js:116-122. */
 function setStatus(text, state = "idle") {
 const target = composedEl("status");
 if (!target) return;
 target.dataset.runtimeText = String(text ?? "");
 target.textContent = translateRuntime(text);
 target.className = `status ${state}`;
 }

 /** Sidebar session-state marker. session-pane-controller.js:123-131.
  * The source applies no isActivePane() guard here, so none is added.
  */
 function setWorkspaceIndicator(id, status) {
 if (!id) return;
 if (typeof shellRef.setSessionRuntimeStatus === "function") { shellRef.setSessionRuntimeStatus(id, status); return; }
 const items = document.querySelectorAll(`[data-session-id="${CSS.escape(id)}"]`);
 items.forEach((item) => {
 item.dataset.status = status;
 item.title = translate("shell.sessionState", { state: ({ idle: translate("agentEditor.state.idle"), running: translate("agentEditor.state.running"), error: translate("pane.statusError"), done: translate("runtime.completed") })[status] || translate("agentEditor.state.idle") });
 });
 }

 /** Show pane ownership without changing either controller's Agent filter.
  * session-pane-controller.js:278-328. The breadcrumb half runs unconditionally and
  * the shared-row half (agent-row peer markers) is guarded, exactly as in the source.
  */
 function updatePaneIndicators(views = []) {
 const paneId = root?.dataset.pane || "primary";
 const own = views.find((view) => view.id === paneId);
 const split = views.length > 1;
 const breadcrumb = composedEl("agent-location");
 if (breadcrumb) {
 const label = breadcrumb.dataset.viewLabel || "";
 breadcrumb.replaceChildren();
 if (split) {
 const position = document.createElement("span");
 position.className = "pane-position";
 position.textContent = translate(paneId === "primary" ? "pane.left" : "pane.right");
 breadcrumb.append(position);
 }
 const target = document.createElement("span");
 target.className = "pane-view-target";
 target.textContent = label;
 target.title = label;
 breadcrumb.append(target);
 if (split && own?.active) {
 const focus = document.createElement("span");
 focus.className = "pane-focus-label";
 focus.textContent = translate("pane.focused");
 breadcrumb.append(focus);
 }
 }
 ifActive(() => {
 const peer = views.find((view) => view.id !== paneId && view.sessionId === readSessionId());
 const row = composedEl("agent-row");
 row?.querySelectorAll(".session-agent-item").forEach((item) => {
 const agentId = item.querySelector("[data-agent]")?.dataset.agent;
 const shared = split && peer?.agentId === agentId;
 item.classList.toggle("other-pane-view", Boolean(shared));
 item.querySelector(".pane-peer-marker")?.remove();
 if (!shared) return;
 const marker = document.createElement("button");
 marker.type = "button";
 marker.className = "pane-peer-marker";
 marker.dataset.focusPane = peer.id;
 marker.textContent = translate(agentId === readSelectedAgent() ? "pane.bothViews" : "pane.otherView");
 marker.title = translate("pane.focusOther");
 marker.setAttribute("aria-label", translate("pane.focusOther"));
 marker.addEventListener("click", (event) => {
 event.stopPropagation();
 ifActive(() => {
 if (readIsSwitching()) return;
 shellRef.onFocusPane?.(peer.id);
 });
 });
 item.querySelector("[data-agent-split]")?.before(marker);
 });
 });
 }

 return {
 root,
 lookup,
 el,
 isSecondaryPane,
 isActivePane,
 ifActive,
 query,
 composedEl,
 SHARED_FIELDS,
 setStatus,
 setWorkspaceIndicator,
 updatePaneIndicators,
 };
}
