/** Pane manager: owns the workspace stage, primary/secondary Session panes,
 * split persistence, draggable ratio and active-pane routing.
 *
 * The shared sidebar, Inspector and dialogs stay single-instance. Each pane is
 * an independent SessionPane controller rooted at its own element; the second
 * pane is cloned from <template id="session-pane-template"> with scoped
 * data-pane-field attributes and no duplicate IDs.
 */
import { createSessionPane } from "./session-pane-controller.js?v=pane-agent-first-1";
import { hydrateIcons } from "../ui/icons.js?v=icon-9";
import { applyTranslations, t } from "../i18n.js";

const SPLIT_KEY = "angelus.dualPane";
const RATIO_KEY = "angelus.paneSplitRatio";
const PRIMARY_SESSION_KEY = "angelus.panePrimarySession";
const SECONDARY_SESSION_KEY = "angelus.paneSecondarySession";
const PRIMARY_AGENT_KEY = "angelus.panePrimaryAgent";
const SECONDARY_AGENT_KEY = "angelus.paneSecondaryAgent";
const NARROW_QUERY = "(max-width:1020px)";
const DEFAULT_RATIO =0.5;
const MIN_RATIO =0.2;
const MAX_RATIO =0.8;

function clampRatio(value) {
 if (value === null || value === undefined || value === "") return DEFAULT_RATIO;
 const number = Number(value);
 if (!Number.isFinite(number)) return DEFAULT_RATIO;
 return Math.min(MAX_RATIO, Math.max(MIN_RATIO, number));
}

function createStorageFacade(storage) {
 const target = storage || (() => { try { return globalThis.localStorage; } catch { return null; } })();
 return {
 get(key) { try { return target?.getItem?.(key) ?? null; } catch { return null; } },
 set(key, value) { try { target?.setItem?.(key, String(value)); } catch { /* private mode */ } },
 };
}

export function createPaneManager({
 stage = null,
 primaryElement = null,
 template = null,
 resizer = null,
 shell = {},
 dependencies = {},
 onActiveChange = () => {},
 storage = null,
 win = null,
} = {}) {
 const view = win || globalThis.window;
 const store = createStorageFacade(storage);
 const lookup = shell.element || ((id) => document.getElementById(id));
 const stageEl = stage || lookup("workspace-stage");
 const primaryEl = primaryElement || lookup("session-pane-primary") || stageEl?.querySelector?.('[data-pane="primary"]') || stageEl?.querySelector?.(".session-pane");
 const templateEl = template || lookup("session-pane-template");
 const resizerEl = resizer || lookup("pane-resizer");

 const entries = [];
 let activeId = "primary";
 let desiredSplit = store.get(SPLIT_KEY) === "true";
 let ratio = clampRatio(store.get(RATIO_KEY));
 let initialized = false;
 let readyForSplit = false;
 let destroyed = false;
 let narrowQuery = null;
 let savedActiveBeforeNarrow = null;
 const abort = new AbortController();

 function readPrimarySession() {
 return store.get(PRIMARY_SESSION_KEY) || null;
 }
 function readSecondarySession() {
 return store.get(SECONDARY_SESSION_KEY) || null;
 }

 function entryById(id) { return entries.find((entry) => entry.id === id) || null; }
 function activeEntry() { return entryById(activeId) || entries[0] || null; }
 function isActiveEntry(entry) { return !entry.destroyed && entryById(activeId) === entry; }
 function isNarrow() { return Boolean(narrowQuery?.matches); }

 /** Derive visible pane identities from their controllers, never cached copies. */
 function getPaneViews() {
 return entries.filter((entry) => !entry.destroyed && (!isNarrow() || entry.id === "primary"))
 .map((entry) => ({ id: entry.id, sessionId: entry.controller?.getSessionId?.() || null,
 agentId: entry.controller?.getSelectedAgent?.() || "all", active: entry === activeEntry() }));
 }

 function refreshViewIndicators() {
 const views = getPaneViews();
 entries.forEach((entry) => entry.controller?.updatePaneIndicators?.(views));
 dependencies.navigationPanel?.refresh?.();
 }

 function applyRatio() {
 ratio = clampRatio(ratio);
 if (stageEl) {
 stageEl.style.setProperty("--pane-split-ratio", String(ratio));
 stageEl.dataset.splitRatio = ratio.toFixed(4);
 }
 if (resizerEl) {
 resizerEl.setAttribute("aria-valuemin", String(Math.round(MIN_RATIO *100)));
 resizerEl.setAttribute("aria-valuemax", String(Math.round(MAX_RATIO *100)));
 resizerEl.setAttribute("aria-valuenow", String(Math.round(ratio *100)));
 }
 }

 function persistRatio() {
 store.set(RATIO_KEY, ratio.toFixed(4));
 }

 function updateSplitButtons() {
 if (!stageEl) return;
 const splitOpen = Boolean(entryById("secondary"));
 const narrow = stageEl.dataset.narrowFallback === "true";
 stageEl.querySelectorAll('[data-pane-field="split-pane"]').forEach((button) => {
 button.setAttribute("aria-pressed", String(splitOpen));
 button.classList.toggle("is-split", splitOpen);
 button.disabled = narrow;
 const label = narrow
 ? t("pane.narrowSinglePane")
 : splitOpen ? t("pane.closeSplit") : t("pane.openRightTitle");
 button.title = label;
 button.setAttribute("aria-label", label);
 });
 document.querySelectorAll("[data-agent-split], [data-panel-agent-split]").forEach((button) => {
 button.disabled = narrow;
 button.title = t(narrow ? "pane.splitUnavailable" : "pane.openAgentRight");
 });
 }

 function applyActiveVisuals() {
 const active = activeEntry();
 entries.forEach((entry) => {
 const selected = entry === active;
 entry.element.dataset.active = String(selected);
 entry.element.classList.toggle("active", selected);
 });
 updateSplitButtons();
 refreshViewIndicators();
 }

 function activate(id, { notify = true } = {}) {
 const entry = entryById(id);
 if (!entry || entry.destroyed) return;
 const changed = activeId !== id;
 activeId = id;
 applyActiveVisuals();
 if (changed && notify) onActiveChange(entry.controller, entry);
 }

 function createEntry(id, element, { initialSessionId, initialAgentId } = {}) {
 const entry = { id, element, controller: null, destroyed: false, ready: null, pendingSwitch: null };
 element.dataset.pane = id;
 element.dataset.active = entryById(activeId) ? "false" : "true";
 element.classList.add("session-pane");
 const controller = createSessionPane({
 settingsShell: dependencies.settingsShell,
 workspaceController: dependencies.workspaceController,
 dialogs: dependencies.dialogs,
 inspectorController: dependencies.inspectorController,
 traceView: dependencies.traceView,
 notesView: dependencies.notesView,
 navigationPanel: dependencies.navigationPanel,
 initialSessionId,
 initialAgentId,
 shell: {
 ...shell,
 root: element,
 isActive: () => isActiveEntry(entry),
 onSessionChange: (value) => {
 const sessionKey = id === "secondary" ? SECONDARY_SESSION_KEY : PRIMARY_SESSION_KEY;
 const agentKey = id === "secondary" ? SECONDARY_AGENT_KEY : PRIMARY_AGENT_KEY;
 if (value && store.get(sessionKey) !== value) store.set(agentKey, "all");
 if (value) store.set(sessionKey, value);
 refreshViewIndicators();
 if (!isActiveEntry(entry)) return;
 shell.onSessionChange?.(value, id);
 },
 onAgentChange: (agentId) => {
 store.set(id === "secondary" ? SECONDARY_AGENT_KEY : PRIMARY_AGENT_KEY, agentId);
 refreshViewIndicators();
 },
 onViewChange: refreshViewIndicators,
 onFocusPane: (paneId) => activate(paneId),
 },
 });
 entry.controller = controller;
 entries.push(entry);
 controller.init?.();
 return entry;
 }

 function cloneSecondaryElement() {
 if (!templateEl?.content) return null;
 const fragment = templateEl.content.cloneNode(true);
 const element = fragment.querySelector('[data-pane="secondary"]') || fragment.querySelector(".session-pane") || fragment.firstElementChild;
 if (!element) return null;
 // The template is written without IDs; this guard keeps the invariant even
 // if a future template edit accidentally reintroduces one.
 element.removeAttribute("id");
 element.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
 // Cloned controls cannot reference the primary pane's legacy IDs.
 element.querySelectorAll("[aria-controls]").forEach((node) => node.removeAttribute("aria-controls"));
 element.dataset.pane = "secondary";
 hydrateIcons(element);
 return element;
 }

 function pickSecondarySession(preferred = null) {
 const sessions = dependencies.workspaceController?.getSessions?.() || [];
 const known = new Set(sessions.map((session) => session.id));
 const primarySession = entryById("primary")?.controller?.getSessionId?.() || null;
 const candidates = [preferred, readSecondarySession(), primarySession, sessions[0]?.id || null];
 for (const candidate of candidates) {
 if (candidate && known.has(candidate)) return candidate;
 }
 return sessions[0]?.id || null;
 }

 async function loadSecondary(entry, target, agentId = "all") {
 const controller = entry.controller;
 let loaded = false;
 try {
 if (target) loaded = await controller.switchSession(target, { agentId }) !== false;
 else {
 await controller.loadWorkspaces(null);
 loaded = true;
 }
 if (!entry.destroyed && loaded && controller.getSessionId?.() === target) await controller.selectAgent(agentId);
 } catch (error) {
 shell.trace?.(t("pane.rightPaneLoadFailed"), error.message);
 }
 if (entry.destroyed) return;
 // A brand-new secondary pane that could not load a Session must not stay
 // active with an empty controller: the shared sidebar/Inspector still
 // describe the primary pane, so sends or Agent clicks would route there.
 if (!loaded && !controller.getSessionId?.() && isActiveEntry(entry)) {
 activate("primary");
 return;
 }
 if (isActiveEntry(entry)) onActiveChange(controller, entry);
 }

 function openSecondary({ sessionId = null, agentId = null, activatePane = true } = {}) {
 if (destroyed || !stageEl) return null;
 if (stageEl.dataset.narrowFallback === "true" || isNarrow()) return null;
 const existing = entryById("secondary");
 if (existing) {
 if (activatePane) activate("secondary");
 return existing;
 }
 const element = cloneSecondaryElement();
 if (!element) return null;
 const target = pickSecondarySession(sessionId);
 const targetAgent = agentId ?? (target === readSecondarySession() ? store.get(SECONDARY_AGENT_KEY) || "all" : "all");
 const entry = createEntry("secondary", element, { initialSessionId: null });
 stageEl.append(element);
 // The <template> keeps the source language, so localize the clone explicitly.
 applyTranslations();
 stageEl.dataset.paneCount = "2";
 if (resizerEl) resizerEl.hidden = false;
 applyRatio();
 desiredSplit = true;
 store.set(SPLIT_KEY, "true");
 if (activatePane) {
 // Notify synchronously as soon as the active pane changes. The pane's
 // switchSession guard blocks sends until the target Session is ready, so
 // shared sidebar/Inspector/settings can never remain bound to the old pane.
 activate("secondary");
 } else {
 updateSplitButtons();
 }
 entry.ready = loadSecondary(entry, target, targetAgent);
 return entry;
 }

 function closeSecondary() {
 const entry = entryById("secondary");
 if (entry?.controller?.hasUnsavedDraft?.()) {
 const confirm = typeof view?.confirm === "function" ? view.confirm.bind(view) : null;
 if (confirm && !confirm(t("pane.closeConfirm"))) return;
 }
 if (!entry) {
 desiredSplit = false;
 store.set(SPLIT_KEY, "false");
 updateSplitButtons();
 return;
 }
 entry.destroyed = true;
 try { entry.controller?.destroy?.(); } catch { /* pane already torn down */ }
 entry.element.remove();
 const index = entries.indexOf(entry);
 if (index >=0) entries.splice(index,1);
 desiredSplit = false;
 store.set(SPLIT_KEY, "false");
 if (stageEl) stageEl.dataset.paneCount = "1";
 if (resizerEl) resizerEl.hidden = true;
 updateSplitButtons();
 if (activeId === "secondary") {
 activeId = "secondary"; // activate() sees the change and notifies listeners.
 activate("primary");
 } else {
 applyActiveVisuals();
 }
 }

 function toggleSplit() {
 if (entryById("secondary")) {
 closeSecondary();
 return;
 }
 if (stageEl?.dataset.narrowFallback === "true" || isNarrow()) return;
 openSecondary();
 }

 function openSessionInSecondary(sessionId, { agentId = "all" } = {}) {
 if (!sessionId || destroyed) return null;
 if (stageEl?.dataset.narrowFallback === "true" || isNarrow()) {
 if (agentId !== "all") return null;
 const active = activeEntry();
 active?.controller?.switchSession?.(sessionId).catch((error) => shell.trace?.(t("pane.switchSessionFailedLog"), error.message));
 return active;
 }
 let entry = entryById("secondary");
 if (!entry) {
 entry = openSecondary({ sessionId, agentId, activatePane: true });
 return entry;
 }
 if (activeId !== "secondary") activate("secondary");
 const target = sessionId;
 const run = async () => {
 if (entry.destroyed) return;
 try {
 if (entry.controller.getSessionId?.() !== target) {
 const switched = await entry.controller.switchSession(target, { agentId });
 if (switched === false) return;
 }
 if (entry.destroyed || entry.controller.getSessionId?.() !== target) return;
 await entry.controller.selectAgent(agentId);
 }
 catch (error) { shell.trace?.(t("pane.switchRightPaneFailed"), error.message); }
 finally {
 if (!entry.destroyed && isActiveEntry(entry)) onActiveChange(entry.controller, entry);
 }
 };
 entry.pendingSwitch = (entry.pendingSwitch || entry.ready || Promise.resolve()).then(run, run);
 return entry;
 }

 function applyViewportFallback() {
 if (!stageEl) return;
 const narrow = isNarrow();
 stageEl.dataset.narrowFallback = String(narrow);
 if (narrow) {
 if (activeId === "secondary" && entryById("secondary")) {
 savedActiveBeforeNarrow = "secondary";
 activate("primary");
 }
 } else if (desiredSplit && !entryById("secondary") && readyForSplit) {
 openSecondary();
 } else if (savedActiveBeforeNarrow && entryById(savedActiveBeforeNarrow)) {
 const restoreId = savedActiveBeforeNarrow;
 savedActiveBeforeNarrow = null;
 activate(restoreId);
 }
 updateSplitButtons();
 refreshViewIndicators();
 }

 function bindStageEvents() {
 if (!stageEl) return;
 const signal = abort.signal;
 const activateFromEvent = (event) => {
 const pane = event.target?.closest?.(".session-pane");
 if (!pane || pane.closest(".pane-resizer")) return;
 const entry = entries.find((candidate) => candidate.element === pane);
 if (entry && !entry.destroyed && entry.id !== activeId) activate(entry.id);
 };
 stageEl.addEventListener("pointerdown", activateFromEvent, { capture: true, signal });
 stageEl.addEventListener("focusin", activateFromEvent, { signal });
 stageEl.addEventListener("click", (event) => {
 const splitButton = event.target?.closest?.('[data-pane-field="split-pane"]');
 if (splitButton) {
 event.preventDefault();
 toggleSplit();
 return;
 }
 const closeButton = event.target?.closest?.('[data-pane-field="close-pane"]');
 if (closeButton) {
 event.preventDefault();
 closeSecondary();
 }
 }, { signal });
 }

 function bindResizer() {
 if (!resizerEl || !stageEl) return;
 const signal = abort.signal;
 let dragging = false;
 const updateFromClientX = (clientX) => {
 const rect = stageEl.getBoundingClientRect();
 if (!rect.width) return;
 ratio = clampRatio((clientX - rect.left) / rect.width);
 applyRatio();
 };
 const stop = () => {
 if (!dragging) return;
 dragging = false;
 resizerEl.classList.remove("dragging");
 document.body.classList.remove("pane-resizing");
 persistRatio();
 };
 resizerEl.addEventListener("pointerdown", (event) => {
 if (event.button !== undefined && event.button !==0) return;
 event.preventDefault();
 dragging = true;
 resizerEl.classList.add("dragging");
 document.body.classList.add("pane-resizing");
 try { resizerEl.setPointerCapture?.(event.pointerId); } catch { /* synthetic pointer */ }
 }, { signal });
 view?.addEventListener?.("pointermove", (event) => {
 if (!dragging) return;
 updateFromClientX(event.clientX);
 }, { signal });
 view?.addEventListener?.("pointerup", stop, { signal });
 view?.addEventListener?.("pointercancel", stop, { signal });
 resizerEl.addEventListener("keydown", (event) => {
 if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
 event.preventDefault();
 const step = event.shiftKey ?0.1 :0.03;
 if (event.key === "Home") ratio = MIN_RATIO;
 else if (event.key === "End") ratio = MAX_RATIO;
 else ratio = clampRatio(ratio + (event.key === "ArrowLeft" ? -step : step));
 applyRatio();
 persistRatio();
 }, { signal });
 }

 function init() {
 if (initialized || destroyed) return;
 initialized = true;
 if (!stageEl || !primaryEl) return;
 stageEl.dataset.paneCount = "1";
 stageEl.dataset.narrowFallback = "false";
 if (resizerEl) resizerEl.hidden = true;
 applyRatio();
 narrowQuery = view?.matchMedia?.(NARROW_QUERY) || null;
 if (narrowQuery) {
 const onChange = () => applyViewportFallback();
 if (narrowQuery.addEventListener) narrowQuery.addEventListener("change", onChange, { signal: abort.signal });
 else narrowQuery.addListener?.(onChange);
 }
 primaryEl.dataset.pane = "primary";
 const storedPrimary = readPrimarySession();
 const primaryEntry = createEntry("primary", primaryEl, { ...(storedPrimary ? { initialSessionId: storedPrimary } : {}), initialAgentId: store.get(PRIMARY_AGENT_KEY) || "all" });
 activeId = primaryEntry.id;
 applyActiveVisuals();
 applyViewportFallback();
 bindStageEvents();
 bindResizer();
 }

 async function restoreSplit() {
 readyForSplit = true;
 if (destroyed || !initialized) return null;
 const primary = entryById("primary");
 if (primary) await primary.controller.selectAgent(store.get(PRIMARY_AGENT_KEY) || "all");
 if (!desiredSplit || stageEl?.dataset.narrowFallback === "true") return null;
 const entry = openSecondary({ activatePane: true });
 if (entry?.ready) await entry.ready;
 return entry;
 }

 function destroy() {
 if (destroyed) return;
 destroyed = true;
 abort.abort();
 entries.forEach((entry) => {
 entry.destroyed = true;
 try { entry.controller?.destroy?.(); } catch { /* best effort */ }
 if (entry.id === "secondary") entry.element?.remove?.();
 });
 entries.length =0;
 if (stageEl) {
 stageEl.dataset.paneCount = "1";
 stageEl.dataset.narrowFallback = "false";
 }
 if (resizerEl) resizerEl.hidden = true;
 }

 return {
 init,
 restoreSplit,
 destroy,
 activate,
 toggleSplit,
 openSecondary,
 closeSecondary,
 openSessionInSecondary,
 getPaneViews,
 getActivePane: () => activeEntry()?.controller || null,
 getActivePaneId: () => activeId,
 getPanes: () => entries.map((entry) => entry.controller),
 getPaneElements: () => entries.map((entry) => entry.element),
 getRatio: () => ratio,
 isSplit: () => Boolean(entryById("secondary")),
 isNarrowFallback: () => stageEl?.dataset.narrowFallback === "true",
 };
}
