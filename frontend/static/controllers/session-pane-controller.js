/** Session pane: one independent Session surface inside the shared workbench.
 *
 * The pane owns Session-scoped state (transcript, Agent filter, run/SSE
 * lifecycle, composer draft/scope, Inspector queries and context order).
 * Shared shell modules supply navigation, settings, global dialogs and the
 * single Inspector; this controller must never read state from another pane.
 */
import { createTraceStreamReader } from "../runtime/trace-stream-reader.js?v=round-stream-1";
import { initComposerAdd } from "../components/composer-add.js?v=composer-2";
import { agentIdentity } from "../components/agent-identity.js?v=agent-semantics-1";
import { escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { createChatView } from "../components/chat-view.js?v=stream-throttle-1";
import { createSlashPalette } from "../components/slash-palette.js?v=slash-palette-1";
import { createComposerScope } from "../components/composer-scope.js?v=composer-scope-8";
import { createImageComposer } from "../components/image-composer.js?v=pane-drafts-2";
import { createFileComposer } from "../components/file-composer.js?v=pane-drafts-1";
import { renderTaskPlan, renderTaskPlanEmpty, renderTaskPlanOverview } from "../components/task-plan-view.js?v=task-plan-2";
import { isRuntimeWarning, runtimeWarningPresentation } from "../components/runtime-notice.js?v=runtime-notice-1";
import { createStreamController, streamRoundKey } from "./stream-controller.js?v=round-stream-2";
import { createRunStreamController } from "./run-stream-controller.js?v=frame-batch-1";
import { createRunController } from "./run-controller.js?v=split-routing-2";
import { createAgentStateController } from "./agent-state-controller.js";
import { createEventStream, EVENT_STREAM_CLOSED } from "../runtime/backend-bridge.js";
import { listMessages, uploadSessionImage, uploadSessionArtifact } from "../runtime/session-api.js?v=session-archive-2";
import { loadRunProfile, saveRunProfile } from "../runtime/settings-api.js";
import { getAgents, getGraph, getGraphOptional, getWorkflow, getPlan, getTrace, getUsage, getContextBlocks, getTraceStreams, getTraceStream } from "../runtime/inspector-api.js?v=blocks-2";
import { getRunStatus } from "../runtime/run-api.js?v=mcp-approval-1";
import { t, translateRuntime } from "../i18n.js";

const MESSAGES_PAGE_SIZE =60;
const DEFAULT_GRAPH = () => ({ kind: "angelus.run-graph", state: "idle", nodes: [], edges: [] });
const INSPECTOR_REFRESH_EVENTS = ["agent:remote_request", "agent:llm_request", "agent:round", "agent:tools_completed"];

export function createSessionPane({
 settingsShell,
 workspaceController,
 dialogs,
 inspectorController,
 traceView,
 notesView,
 navigationPanel = null,
 initialSessionId,
 initialAgentId,
 shell = {},
} = {}) {
 const lookup = shell.element || ((id) => document.getElementById(id));
 const el = (id) => lookup(id);
 const trace = (...args) => (shell.trace ? shell.trace(...args) : traceView?.append?.(...args));
 const root = shell.root || null;
 const isActivePane = () => (typeof shell.isActive === "function" ? shell.isActive() : true);
 // Elements deliberately shared by the whole shell (sidebar and Inspector).
 const SHARED_FIELDS = new Set([
 "agent-row", "agent-search", "agent-workspace-entry-summary", "inspector-agents-list",
 "load-more-trace", "open-agent-workspace", "plan-summary", "plan-target-agent", "profile-scope", "refresh-plan",
 "system-prompt", "task-plan", "trace", "usage-agents", "usage-total", "workspace",
 ]);
 // Every pane resolves its own fields first. The secondary template carries
 // data-pane-field attributes and no IDs; shared Inspector/sidebar fields
 // fall back to the document because they are outside both pane roots. A
 // secondary pane never falls back to a primary-pane element by ID.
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
 let destroyed = false;

 const isSecondaryPane = () => root?.dataset?.pane === "secondary";
 let sessionId = initialSessionId !== undefined
 ? (initialSessionId || null)
 : (isSecondaryPane() ? null : (() => { try { return localStorage.getItem("llmfetcherSession") || null; } catch { return null; } })());
 let connectorId = "";
 let currentProfile = null;

 let selectedAgent = initialAgentId || "all";
 let currentAgents = [];
 // The Agent a session switch should land on. switchSession sets it before
 // the pane reloads, so the first paint is already the target Agent instead
 // of showing the aggregate view and jumping a moment later.
 let pendingAgent = null;
 let currentRunGraph = DEFAULT_GRAPH();
 let activeInspectorPanel = localStorage.llmfetcherInspectorPanel || "inspector-plan";
 let traceBefore = null;
 let messagesBefore = null;
 let messageLoadPending = false;
 let historyGeneration =0;
 let traceEvents = [];
 let traceEventIndex = new Map();
 let durableEventCount =0;
 let durableEventOffset =0;
 let steeringRecords = new Map();
 let renderedRoundEvents = new Set();
 let renderedTerminatedRounds = new Set();
 let renderedWarningEvents = new Set();
 let pendingRoundTools = new Map();
 let planTicket =0;
 let switchTicket =0;
 let sessionSwitching = false;
 let switchingTarget = null;
 let runActive = false;
 let runRetryCount =0;
 let contextOrderTicket =0;
 let contextOrder = { sessionId: "", rows: [], handler: "", error: "", busy: false, dirty: false };
 let compacting = false;
 let steerStatusTimer = null;
 let steerHintText = t("pane.steeringHint");

 const composedEl = (id) => query(id);

 function hasSelectedSession() { return Boolean(sessionId); }
 function setStatus(text, state = "idle") {
 const target = composedEl("status");
 if (!target) return;
 target.dataset.runtimeText = String(text ?? "");
 target.textContent = translateRuntime(text);
 target.className = `status ${state}`;
 }
 function setWorkspaceIndicator(id, status) {
 if (!id) return;
 if (typeof shell.setSessionRuntimeStatus === "function") { shell.setSessionRuntimeStatus(id, status); return; }
 const items = document.querySelectorAll(`[data-session-id="${CSS.escape(id)}"]`);
 items.forEach((item) => {
 item.dataset.status = status;
 item.title = t("shell.sessionState", { state: ({ idle: t("agentEditor.state.idle"), running: t("agentEditor.state.running"), error: t("pane.statusError"), done: t("runtime.completed") })[status] || t("agentEditor.state.idle") });
 });
 }
 function resizeComposer() {
 const input = composedEl("message");
 if (!input) return;
 input.style.height = "auto";
 if (input.value) input.style.height = `${Math.min(input.scrollHeight,230)}px`;
 }

 const imageComposer = createImageComposer({
 input: composedEl("message"), picker: composedEl("image-picker"), button: composedEl("attach-image"),
 previews: composedEl("image-previews"), feedback: composedEl("image-feedback"), dropTarget: composedEl("composer"),
 resize: resizeComposer,
 upload: async (id, file) => uploadSessionImage(id, file),
 });
 const fileComposer = createFileComposer({
 picker: composedEl("file-picker"), button: composedEl("attach-file"),
 previews: composedEl("image-previews"), feedback: composedEl("image-feedback"), isRunning: () => runActive,
 });
 const composerAdd = initComposerAdd({
 button: composedEl("composer-add"), panel: composedEl("composer-add-panel"),
 onOpen: () => { slashPalette?.close(); composerScope?.close(); },
 });

 const chatView = createChatView({
 getAgentLabel: () => selectedAgent,
 getSessionId: () => sessionId,
 onFollowChange: setScrollToBottomVisible,
 root,
 });
 const streamController = createStreamController({ chatView });
 const runController = createRunController({ getSessionId: () => sessionId });
 let slashPalette = null;
 let composerScope = null;
 let traceStreamReader = null;
 let runStreamController = null;
 const paneScope = {
 isActive: () => isActivePane(),
 getSessionId: () => sessionId,
 hasSelectedSession: () => Boolean(sessionId),
 getConnectorId: () => connectorId,
 setConnectorId: (value) => { connectorId = value || ""; },
 isSwitchingSession: () => sessionSwitching,
 getCurrentProfile: () => currentProfile,
 setCurrentProfile: (profile) => { currentProfile = profile || null; },
 refreshComposer: () => { composerScope?.refresh(); },
 };

 const agentStateController = createAgentStateController({
 getSessionId: () => sessionId,
 getGraph: () => currentRunGraph,
 getRunActive: () => runActive,
 });

 function sessionApi(path, selectedSession = sessionId) {
 if (!selectedSession) throw new Error(t("integrations.noSession"));
 return `/api/sessions/${encodeURIComponent(selectedSession)}${path}`;
 }
 function graphEventsUrl(cursor =0) {
 const params = new URLSearchParams({ cursor: String(cursor) });
 return `${sessionApi("/graph/events")}?${params}`;
 }
 function lifecycleEventsUrl(cursor =0) {
 const params = new URLSearchParams({ cursor: String(cursor) });
 return `${sessionApi("/events/stream")}?${params}`;
 }
 function combinedEventsUrl(cursors = {}) {
 const params = new URLSearchParams();
 if (cursors.graph) params.set("graph_cursor", String(cursors.graph));
 if (cursors.event) params.set("event_cursor", String(cursors.event));
 if (cursors.ephemeral !== null && cursors.ephemeral !== undefined) params.set("ephemeral_cursor", String(cursors.ephemeral));
 const query = params.toString();
 return `${sessionApi("/events/combined")}${query ? `?${query}` : ""}`;
 }
 function traceUrl(cursor = null) {
 const params = new URLSearchParams({ limit: "200" });
 if (cursor !== null) params.set("cursor", String(cursor));
 return `${sessionApi("/events")}?${params}`;
 }
 function agentStateView(agentId, agents = currentAgents) { return agentStateController.stateFor(agentId, agents); }
 function agentNode(agentId) { return agentStateController.nodeFor(agentId); }

 function updateStopAvailability() {
 const state = agentStateView(selectedAgent).canonical;
 const actionable = runActive && (selectedAgent === "all" || ["running", "queued"].includes(state));
 const stop = composedEl("stop"), force = composedEl("force-stop");
 if (stop) stop.disabled = !actionable;
 if (force) force.disabled = !actionable;
 const label = selectedAgent === "all" ? t("pane.wholeRun") : selectedAgent;
 if (stop) stop.title = t("pane.stopTarget", { target: label });
 if (force) force.title = t("pane.forceStopTarget", { target: label });
 }

 function agentCard(agent, selected, view, title) {
 const identity = agent.id === "all" ? null : agentIdentity(agent, currentRunGraph.edges || []);
 const tooltip = identity ? `${identity.originLabel}${identity.reportTo ? ` · ${t("agentIdentity.reportTo", { agent: identity.reportTo })}` : ""}` : "";
 return `<div class="session-agent-item ${selected ? "selected" : ""}"><button class="session-agent-select" type="button" data-agent="${escapeHtml(agent.id)}" aria-pressed="${selected}" title="${escapeHtml(tooltip)}"><strong>${escapeHtml(agent.name || agent.id)}</strong>${identity ? `<small>${escapeHtml(identity.roleLabel)}</small>` : ""}</button><button class="session-agent-split" type="button" data-agent-split="${escapeHtml(agent.id)}" ${window.matchMedia("(max-width:1020px)").matches ? "disabled" : ""} title="${escapeHtml(t(window.matchMedia("(max-width:1020px)").matches ? "pane.splitUnavailable" : "pane.openAgentRight"))}" aria-label="${escapeHtml(t("pane.openAgentRight") + ": " + (agent.name || agent.id))}"><span aria-hidden="true">◫</span></button><button class="session-agent-status agent-state ${view.ui}" type="button" data-ack-agent="${escapeHtml(agent.id)}" title="${escapeHtml(title)}" aria-label="${escapeHtml((agent.name || agent.id) + ": " + title)}"></button></div>`;
 }

 function filterAgentNavigation() {
 const row = composedEl("agent-row");
 if (!row) return;
 const search = composedEl("agent-search");
 const queryText = (search?.value || "").trim().toLocaleLowerCase();
 let matches =0;
 row.querySelectorAll("[data-agent]").forEach((control) => {
 const id = control.dataset.agent;
 const matched = `${id} ${control.querySelector("strong").textContent}`.toLocaleLowerCase().includes(queryText);
 if (id !== "all" && matched) matches +=1;
 control.closest(".session-agent-item").hidden = Boolean(queryText && !["all", "coordinator"].includes(id) && !matched);
 });
 row.querySelectorAll("[data-agent-group]").forEach((group) => {
 const items = [...group.querySelectorAll(".session-agent-item")];
 const count = items.filter((item) => !item.hidden).length;
 group.hidden = count ===0;
 const label = group.querySelector("[data-agent-count]");
 if (label) label.textContent = queryText ? `${count} / ${items.length}` : String(items.length);
 });
 const empty = row.querySelector(".session-agent-empty");
 if (empty) empty.hidden = !queryText || matches >0;
 }

 function knownPlanAgents() {
 const known = new Map([["coordinator", { id: "coordinator", name: t("plan.agentCoordinator") }]]);
 for (const agent of currentAgents || []) if (agent?.id && agent.id !== "all") known.set(agent.id, agent);
 for (const node of currentRunGraph.nodes || []) if (node?.id) known.set(node.id, { id: node.id, name: node.id, origin: node.origin });
 return [...known.values()];
 }
 /**
 * The Agent whose plan the Inspector shows.
 *
 * A plan is stored per Agent, so the panel follows the Agent this pane is
 * viewing instead of remembering a target of its own. "all" is the whole run
 * rather than an owner, and the coordinator holds the overall plan.
 */
 function planTarget() {
 return selectedAgent && selectedAgent !== "all" ? selectedAgent : "coordinator";
 }
 function planAgentLabel(agentId) {
 if (agentId === "coordinator") return t("plan.agentCoordinator");
 return knownPlanAgents().find((agent) => agent.id === agentId)?.name || agentId;
 }
 function renderPlanTarget() {
 if (!isActivePane()) return;
 const node = composedEl("plan-target-agent");
 if (node) node.textContent = planAgentLabel(planTarget());
 }

 /** Show pane ownership without changing either controller's Agent filter. */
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
 position.textContent = t(paneId === "primary" ? "pane.left" : "pane.right");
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
 focus.textContent = t("pane.focused");
 breadcrumb.append(focus);
 }
 }
 if (!isActivePane()) return;
 const peer = views.find((view) => view.id !== paneId && view.sessionId === sessionId);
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
 marker.textContent = t(agentId === selectedAgent ? "pane.bothViews" : "pane.otherView");
 marker.title = t("pane.focusOther");
 marker.setAttribute("aria-label", t("pane.focusOther"));
 marker.addEventListener("click", (event) => {
 event.stopPropagation();
 if (!isActivePane() || sessionSwitching) return;
 shell.onFocusPane?.(peer.id);
 });
 item.querySelector("[data-agent-split]")?.before(marker);
 });
 }

 function renderAgentSelector(agents = []) {
 const row = composedEl("agent-row");
 const concrete = agents.filter((agent) => agent.id !== "all").map((agent) => ({ ...agent, ...(agentNode(agent.id) || {}) }));
 if (hasSelectedSession() && !concrete.some((agent) => agent.id === "coordinator")) concrete.unshift({ id: "coordinator", name: "Coordinator", kind: "coordinator" });
 concrete.sort((left, right) => Number(right.id === "coordinator") - Number(left.id === "coordinator"));
 const visible = hasSelectedSession() ? [{ id: "all", name: t("agentNav.all"), kind: "filter" }, ...concrete] : [];
 currentAgents = visible;
 if (isActivePane()) notesView?.setAgent?.(selectedAgent);
 if (!visible.some((agent) => agent.id === selectedAgent)) selectedAgent = "all";
 const breadcrumb = composedEl("agent-location");
 const session = workspaceController?.getSessions?.().find((item) => item.id === sessionId);
 const active = visible.find((agent) => agent.id === selectedAgent);
 if (breadcrumb) {
 breadcrumb.textContent = session && active ? `${session.name} / ${active.name || active.id}${active.id !== "all" ? ` · ${agentIdentity(active, currentRunGraph.edges || []).roleLabel}` : ""}` : "";
 breadcrumb.dataset.viewLabel = breadcrumb.textContent;
 breadcrumb.hidden = !session;
 }
 if (row && isActivePane()) {
 const cards = (items) => items.map((agent) => {
 const view = agentStateView(agent.id, visible);
 return agentCard(agent, agent.id === selectedAgent, view, view.canonical === "succeeded" ? t("agentNav.acknowledge") : view.message);
 }).join("");
 const fixed = visible.filter((agent) => ["all", "coordinator"].includes(agent.id));
 const others = visible.filter((agent) => !["all", "coordinator"].includes(agent.id));
 const subagents = others.filter((agent) => agentIdentity(agent, currentRunGraph.edges || []).role === "subagent");
 const workers = others.filter((agent) => agentIdentity(agent, currentRunGraph.edges || []).role !== "subagent");
 const html = `<div class="session-agent-fixed">${cards(fixed)}</div>${workers.length ? `<section class="session-agent-group" data-agent-group="workflow" aria-label="${escapeHtml(t("agentNav.workflow"))}"><h3>${escapeHtml(t("agentNav.workflow"))}</h3>${cards(workers)}</section>` : ""}${subagents.length ? `<section class="session-agent-group" data-agent-group="subagent" aria-label="Subagent"><h3>Subagent · <span data-agent-count>${subagents.length}</span></h3><div class="session-subagent-list" tabindex="0" role="region" aria-label="${escapeHtml(t("agentNav.subagents"))}">${cards(subagents)}</div></section>` : ""}<p class="session-agent-empty" role="status" hidden>${escapeHtml(t("agentNav.noMatches"))}</p>`;
 // Both panes paint this one shared row from every live event, so what is
 // painted is recorded on the element itself: an unchanged Agent list keeps
 // its DOM, listeners, focus and scroll instead of being rebuilt each frame.
 if (row.dataset.agentRowSignature !== html) {
 row.dataset.agentRowSignature = html;
 const scrollTop = row.querySelector(".session-subagent-list")?.scrollTop ||0;
 const focusAgent = row.contains(document.activeElement) ? document.activeElement.dataset.agent : null;
 row.innerHTML = html;
 filterAgentNavigation();
 const scroller = row.querySelector(".session-subagent-list");
 if (scroller) scroller.scrollTop = scrollTop;
 if (focusAgent) row.querySelector(`[data-agent="${CSS.escape(focusAgent)}"]`)?.focus({ preventScroll: true });
 row.querySelectorAll("[data-agent]").forEach((control) => control.addEventListener("click", () => {
 if (!isActivePane()) return;
 if (sessionSwitching && sessionId !== switchingTarget) return;
 selectAgent(control.dataset.agent);
 }));
 row.querySelectorAll("[data-agent-split]").forEach((button) => button.addEventListener("click", (event) => {
 event.stopPropagation();
 if (!isActivePane() || sessionSwitching || button.disabled) return;
 shell.onSplitAgent?.(sessionId, button.dataset.agentSplit);
 }));
 row.querySelectorAll("[data-ack-agent]").forEach((dot) => dot.addEventListener("click", (event) => {
 event.stopPropagation();
 if (!isActivePane() || sessionSwitching) return;
 const agentId = dot.dataset.ackAgent;
 if (agentStateView(agentId).canonical === "succeeded") acknowledgeAgent(agentId);
 }));
 }
 }
 renderPlanTarget();
 updateStopAvailability();
 refreshSteerMode();
 shell.onViewChange?.();
 if (isActivePane() && navigationPanel?.getView?.() === "agent") navigationPanel.refresh();
 }
 let agentRenderFrame = null;
 let topologyRenderPending = false;
 function scheduleLiveAgentRender(includeTopology = false) {
 topologyRenderPending ||= includeTopology;
 if (agentRenderFrame !== null) return;
 agentRenderFrame = requestAnimationFrame(() => {
 agentRenderFrame = null;
 if (destroyed) return;
 const renderTopology = topologyRenderPending;
 topologyRenderPending = false;
 renderAgentSelector(currentAgents);
 if (renderTopology && currentAgents.length) renderAgentTopology(currentAgents.filter((agent) => agent.id !== "all"), currentRunGraph);
 });
 }
 function acknowledgeAgent(agentId) {
 agentStateController.acknowledge(agentId, currentAgents);
 renderAgentSelector(currentAgents);
 }

 function updateHeaderMetrics(data) {
 if (!data) return;
 const tokens = composedEl("header-tokens"), duration = composedEl("header-duration");
 if (tokens) tokens.textContent = data.usage?.total ?? data.total ?? "—";
 if (duration && data.duration_ms) duration.textContent = `${(data.duration_ms /1000).toFixed(1)}s`;
 }
 function setSteerStatus(text, state = "") {
 const statusEl = composedEl("steer-status");
 if (!statusEl) return;
 const hint = statusEl.closest(".steer-hint");
 statusEl.textContent = text;
 statusEl.className = state ? `steer-status ${state}` : "steer-status";
 if (hint) hint.className = `steer-hint ${state || ""}`.trim();
 clearTimeout(steerStatusTimer);
 if (state) steerStatusTimer = setTimeout(() => {
 statusEl.textContent = steerHintText;
 statusEl.className = "steer-status";
 if (hint) hint.className = "steer-hint";
 },6000);
 }
 function setRunning(running) {
 runActive = running;
 updateStopAvailability();
 slashPalette?.close();
 const composer = composedEl("composer"), input = composedEl("message"), hint = composedEl("steer-hint");
 composer?.classList.toggle("steer-mode", running);
 if (hint) hint.hidden = !running;
 if (input) input.placeholder = running ? t("runtime.adjustPlaceholder") : t("composer.placeholder");
 if (running) {
 resizeComposer();
 setSteerStatus(t("runtime.steering"));
 refreshSteerMode();
 input?.focus();
 } else {
 steerHintText = t("runtime.steering");
 }
 const chat = composedEl("chat");
 const guidance = composedEl("run-guidance");
 if (running && !guidance && chat) {
 const panel = document.createElement("aside");
 panel.dataset.paneField = "run-guidance";
 if (root?.dataset?.pane !== "secondary" && !document.getElementById("run-guidance")) panel.id = "run-guidance";
 panel.className = "run-guidance";
 panel.innerHTML = `<strong>${t("pane.busyTitle")}</strong><span>${t("pane.busyInspectHint")}</span><span>${t("pane.busyStopHint")}</span><span>${t("pane.busyForceStopHint")}</span><span>${t("pane.busySwitchHint")}</span><span>${t("pane.busySteerHint")}</span>`;
 chat.append(panel);
 chatView.scrollToLatestIfFollowing?.();
 }
 if (!running) guidance?.remove();
 }
 function imageReferences(images = []) {
 return (images || []).map(({ attachment_id, media_type }) => ({ attachment_id, media_type, detail: "auto" }));
 }
 function controlTarget(target = {}) {
 const targetSession = target.sessionId || sessionId;
 const targetAgent = target.agentId || selectedAgent;
 if (!targetSession) throw new Error(t("integrations.noSession"));
 if (!targetAgent) throw new Error(t("pane.noAgentSelected"));
 return { targetSession, targetAgent };
 }
 async function sendSteer(message, images = [], target = {}) {
 const { targetSession, targetAgent } = controlTarget(target);
 const payload = { agent_id: targetAgent, action: "steer", message, reason: "user_steer" };
 if (images.length) payload.images = imageReferences(images);
 const receipt = await runController.control(payload, targetSession);
 if (targetSession === sessionId) {
 const label = targetAgent === "all" ? t("pane.allActiveAgents") : targetAgent;
 setSteerStatus(t("pane.steerSent", { target: label, count: (receipt.target_agents || []).length }), "applied");
 }
 }
 async function sendInvoke(message, images = [], target = {}) {
 const { targetSession, targetAgent } = controlTarget(target);
 const payload = { agent_id: targetAgent, action: "invoke", message, reason: "user_invoke" };
 if (images.length) payload.images = imageReferences(images);
 await runController.control(payload, targetSession);
 if (targetSession === sessionId) setSteerStatus(t("pane.agentWoken", { agent: targetAgent }), "applied");
 }
 function targetControlMode(agentId = selectedAgent) {
 if (!runActive) return "start";
 if (agentId === "all") return "steer";
 const state = agentStateView(agentId).canonical;
 return ["running", "queued"].includes(state) ? "steer" : "invoke";
 }
 function refreshSteerMode() {
 if (!runActive) return;
 const mode = targetControlMode();
 const invoking = mode === "invoke";
 const composer = composedEl("composer"), input = composedEl("message"), hint = composedEl("steer-hint");
 steerHintText = invoking
 ? t("pane.selectedIdleHint", { agent: selectedAgent })
 : t("runtime.steering");
 composer?.classList.toggle("steer-mode", !invoking);
 if (hint) hint.hidden = false;
 if (input) input.placeholder = invoking ? t("pane.wakePlaceholder") : t("runtime.adjustPlaceholder");
 const status = composedEl("steer-status");
 if (status && !status.classList.contains("error") && !status.classList.contains("applied")) status.textContent = steerHintText;
 }
 async function sendActiveMessage(message, images = [], target = {}) {
 const { targetSession, targetAgent } = controlTarget(target);
 if (targetSession !== sessionId) throw new Error(t("pane.draftKeptOnSwitch"));
 if (targetControlMode(targetAgent) === "invoke") return sendInvoke(message, images, { sessionId: targetSession, agentId: targetAgent });
 return sendSteer(message, images, { sessionId: targetSession, agentId: targetAgent });
 }

 function liveTools(data) {
 const calls = data?.tool_calls || [];
 if (!Array.isArray(calls)) return [];
 return calls.filter((item) => item && typeof item === "object").map((item) => ({
 call_id: item.call_id,
 stream_call_id: item.stream_call_id,
 trace_tool_id: item.trace_tool_id,
 name: String(item.name || "unknown"),
 arguments: item.args ?? item.arguments ?? {},
 result: item.result ?? item.output ?? "",
 status: item.status || undefined,
 ok: item.ok,
 duration_ms: Number.isFinite(Number(item.duration_ms)) ? Number(item.duration_ms) : null,
 }));
 }
 /** Turn an error value (object, exception shape, string) into readable text. */
 function terminalErrorText(value, fallback = "") {
 if (value === undefined || value === null || value === "") return fallback;
 if (typeof value === "string") return value;
 if (typeof value === "object") {
 const inner = value.message ?? value.detail ?? value.reason ?? value.error;
 if (inner !== undefined && inner !== null && inner !== "") return terminalErrorText(inner, fallback);
 if (value.type) return String(value.type);
 try { return JSON.stringify(value); } catch { return fallback; }
 }
 return String(value);
 }
 function terminatedCardFromEvent(event) {
 const data = event.data || {};
 const agent = event.agent || "coordinator";
 return {
 role: "assistant",
 kind: "terminated_round",
 terminated: true,
 agent,
 content: String(data.assistant_content || ""),
 reasoning: String(data.reasoning_content || ""),
 tool_arguments: String(data.tool_arguments || ""),
 images: [],
 tools: liveTools(data),
 round: data.round,
 round_id: String(data.round_id || `${data.invocation_id || ""}:${data.round || ""}`),
 invocation_id: data.invocation_id || event.invocation_id,
 execution_id: event.execution_id,
 phase: data.phase || "unknown",
 outcome: data.outcome || "interrupted",
 reason: data.reason || "",
 error: data.error || null,
 stop_requested: Boolean(data.stop_requested),
 force_stopped: Boolean(data.force_stopped),
 committed: false,
 save_failed: Boolean(data.save_failed),
 save_error: data.save_error || null,
 context_timeline: data.context_timeline,
 timestamp: data.timestamp || event.timestamp,
 event_id: event.event_id,
 termination: {
 outcome: data.outcome || "interrupted",
 phase: data.phase || "unknown",
 reason: data.reason || "",
 error: data.error || null,
 stop_requested: Boolean(data.stop_requested),
 force_stopped: Boolean(data.force_stopped),
 committed: false,
 save_failed: Boolean(data.save_failed),
 save_error: data.save_error || null,
 },
 };
 }
 function terminatedCardKey(card, event = {}) {
 return String(event.event_id || card.round_id || `${card.invocation_id || ""}:${card.round || ""}`);
 }
 function hasTerminatedCard(card) {
 if (!card?.round_id) return false;
 const chat = composedEl("chat");
 return Boolean(chat?.querySelector(`[data-round-id="${CSS.escape(card.round_id)}"]`));
 }
 function trackTerminatedCards(messages) {
 for (const message of messages || []) {
 if (message?.role === "assistant" && (message.kind === "terminated_round" || message.terminated === true)) {
 const key = terminatedCardKey(message);
 if (key) renderedTerminatedRounds.add(key);
 }
 }
 }
 function appendTerminatedRoundCard(card, event = {}) {
 const key = terminatedCardKey(card, event);
 if (!key || renderedTerminatedRounds.has(key) || hasTerminatedCard(card)) return false;
 renderedTerminatedRounds.add(key);
 chatView.append(messageForChat(card), card.agent);
 return true;
 }
 function appendMessage(role, content, reasoning = "", tools = [], agentName = "", usage = null, modelDurationMs = null, roundDurationMs = null, timestamp = null) {
 if (role === "steer") return upsertSteering({ id: `legacy:${Date.now()}`, text: content, applied_agents: [] });
 chatView.append({ role, content, reasoning, tools, usage, model_duration_ms: modelDurationMs, round_duration_ms: roundDurationMs, duration_ms: roundDurationMs, timestamp }, agentName);
 }
 const renderStreamDelta = (agent, data) => streamController.updateDelta(agent, data);
 const renderStreamTool = (agent, data, status) => streamController.updateTool(agent, data, status);
 const settleStream = (agent, data) => streamController.settle(agent, data);
 const discardAgentStreams = (agent) => streamController.discardAgent(agent);
 function appendRunErrorBlock(title, message, rawContent = "") { chatView.appendError(title, message, rawContent); }
 function appendRunWarning(title, message = "") { chatView.appendWarning?.(title, message); }
 function upsertSteering(record) {
 if (!record?.id) return;
 steeringRecords.set(record.id, record);
 chatView.upsertSteer(record);
 }
 function messageForChat(message) {
 return {
 ...message,
 timestamp: message.timestamp ?? message.created_at ?? null,
 duration_ms: message.duration_ms ?? message.round_duration_ms ?? null,
 };
 }
 function renderMessagesInto(messages, assistantLabel = "coordinator") { chatView.render(messages.map(messageForChat), assistantLabel); }
 function ensureLoadMoreMessagesButton() {
 let button = composedEl("load-more-messages");
 if (button) return button;
 button = document.createElement("button");
 button.dataset.paneField = "load-more-messages";
 if (root?.dataset?.pane !== "secondary" && !document.getElementById("load-more-messages")) button.id = "load-more-messages";
 button.className = "load-more-messages";
 button.type = "button";
 button.textContent = t("chat.loadEarlier");
 composedEl("chat")?.prepend(button);
 return button;
 }
 function setScrollToBottomVisible(following) {
 const button = composedEl("scroll-to-bottom");
 if (button) button.hidden = following;
 }
 function setMessageHistoryButton(hasMore, text = t("chat.loadEarlier")) {
 const button = ensureLoadMoreMessagesButton();
 button.hidden = !hasMore;
 button.textContent = text;
 return button;
 }
 function tracePayload(event, position = "prepend") { if (isActivePane()) traceView?.appendEvent?.(event, position); }

 function renderInspectorEmpty(message) {
 if (!isActivePane()) return;
 const target = composedEl("trace");
 if (target) target.innerHTML = `<p class="empty">${escapeHtml(message)}</p>`;
 }

 async function loadAgents() {
 if (!hasSelectedSession()) { renderAgentSelector(); return; }
 const requestedSession = sessionId;
 try {
 const payload = await getAgents(requestedSession);
 if (sessionId === requestedSession) renderAgentSelector(payload.agents);
 } catch (error) {
 if (sessionId !== requestedSession) return;
 trace(t("pane.agentListLoadFailed"), error.message);
 renderAgentSelector();
 }
 }
 async function selectAgent(agentId) {
 if (!agentId || agentId === selectedAgent) return;
 if (sessionSwitching && sessionId !== switchingTarget) return;
 if (!currentAgents.some((agent) => agent.id === agentId)) agentId = "all";
 selectedAgent = agentId;
 renderAgentSelector(currentAgents);
 refreshSteerMode();
 try { await rehydrateSelectedView({ reloadAgents: true }); }
 catch (error) { trace(t("pane.agentSessionLoadFailed"), error.message); }
 if (selectedAgent === agentId) shell.onAgentChange?.(agentId);
 // The plan belongs to this pane's Agent, so picking one re-reads it —
 // only while the plan panel is the one on screen; otherwise its own tab
 // loader reads it when the reader opens it.
 if (selectedAgent === agentId && inspectorController?.getActive?.() === "inspector-plan") {
 loadPlan().catch((error) => trace(t("pane.planLoadFailed"), error.message));
 }
 }

 async function loadGraph() {
 if (!hasSelectedSession()) {
 currentRunGraph = DEFAULT_GRAPH();
 renderAgentSelector(currentAgents);
 return;
 }
 const requestedSession = sessionId;
 const payload = await getGraphOptional(requestedSession);
 if (sessionId !== requestedSession) return;
 if (!payload) {
 currentRunGraph = DEFAULT_GRAPH();
 renderAgentSelector(currentAgents);
 return;
 }
 if (payload?.kind !== "angelus.run-graph") throw new Error(t("pane.graphSchemaInvalid"));
 currentRunGraph = payload;
 renderAgentSelector(currentAgents);
 if (currentAgents.length) renderAgentTopology(currentAgents.filter((agent) => agent.id !== "all"), currentRunGraph);
 }

 function isTraceVisible(event) { return !(event?.event === "lifecycle" && event?.type === "agent:stream_delta"); }
 function debounce(fn, wait =150, { maxWait =0 } = {}) {
 let timer = null, deadline =0;
 return function(...args) {
 const now = Date.now();
 if (!timer && maxWait >0) deadline = now + maxWait;
 const delay = deadline ? Math.min(wait, Math.max(0, deadline - now)) : wait;
 clearTimeout(timer);
 timer = setTimeout(() => { timer = null; deadline =0; fn.apply(this, args); }, delay);
 };
 }
 const scheduleGraphPlanReload = debounce(() => {
 if (!isActivePane()) return;
 loadInspectorAgents().catch((error) => trace(t("pane.graphLoadFailed"), error.message));
 loadPlan().catch((error) => trace(t("pane.planLoadFailed"), error.message));
 },400, { maxWait:1200 });
 const scheduleInspectorAgentsRefresh = debounce(() => {
 if (!isActivePane()) return;
 loadInspectorAgents().catch((error) => trace(t("pane.agentInspectorLoadFailed"), error.message));
 },1000, { maxWait:2000 });
 const scheduleUsageRefresh = debounce(() => {
 if (!isActivePane()) return;
 loadUsage().catch((error) => trace(t("pane.usageLoadFailed"), error.message));
 },1000, { maxWait:2000 });
 // A `result` lands once per finished round and used to re-read the whole
 // transcript each time; the read now waits for that burst to settle.
 const scheduleResultHistoryReload = debounce(() => {
 if (destroyed) return;
 loadHistory().catch((error) => trace(t("pane.aggregateHistoryLoadFailed"), error.message));
 },500, { maxWait:2000 });

 async function loadTrace(reset = true) {
 if (!isActivePane()) return;
 if (!hasSelectedSession()) {
 traceEvents = []; traceBefore = null; durableEventOffset =0;
 renderInspectorEmpty(t("connectors.needSession"));
 if (composedEl("load-more-trace")) composedEl("load-more-trace").hidden = true;
 return;
 }
 const requestedSession = sessionId;
 const page = await getTrace(requestedSession, reset ? null : traceBefore);
 if (requestedSession !== sessionId || !isActivePane()) return;
 const events = (page.events || []).filter(isTraceVisible);
 const target = composedEl("trace");
 durableEventOffset = Number(page.durable_offset ||0);
 if (reset) { traceEvents = events; traceBefore = page.next_before ?? null; if (target) target.innerHTML = ""; }
 else { traceEvents.push(...events); traceBefore = page.next_before ?? null; }
 rebuildTraceEventIndex();
 if (!traceEvents.length) {
 if (target) target.innerHTML = `<p class="empty">${t("pane.noEventsYet")}</p>`;
 } else if (target) {
 const fragment = document.createDocumentFragment();
 for (const event of events) {
 const lifecycle = event.event === "lifecycle";
 const type = String(event.type || event.event || "event");
 const notice = isRuntimeWarning(event) ? runtimeWarningPresentation(event) : null;
 const title = notice ? notice.title : lifecycle ? type.replace("agent:", "").replaceAll("_", " ") : type;
 fragment.append(traceView.build(title, event.message || "", event.data || event.usage || null, traceView.kindFor(event), { time: traceView.formatTime(event.timestamp), agent: lifecycle && event.agent ? event.agent : "" }));
 }
 target.append(fragment);
 }
 const more = composedEl("load-more-trace");
 if (more) more.hidden = !page.has_more;
 }
 function agentContextStats(agent) {
 const ctx = agent.context || {};
 const messages = Number(ctx.messages ||0);
 const chars = Number(ctx.characters ||0);
 const abstractChars = Number(ctx.abstract_characters ||0);
 const threshold = Number(ctx.threshold ||0);
 const compacted = Boolean(ctx.compacted);
 const ratio = Number(ctx.ratio ||0);
 const estimatedTokens = Number(ctx.estimated_tokens ||0);
 if (!messages && !chars && !abstractChars) return `<small class="agent-context">${t("pane.contextEmpty")}</small>`;
 const charsLabel = `${chars.toLocaleString()}`;
 const ratioLabel = threshold >0 ? ` · ${Math.round(ratio *100)}%` : "";
 const compactLabel = compacted ? t("pane.compactedTag") : "";
 const thresholdLabel = threshold >0 ? t("pane.thresholdTag", { value: threshold.toLocaleString() }) : "";
 const tokensLabel = estimatedTokens >0 ? t("pane.estimateTag", { value: estimatedTokens.toLocaleString() }) : "";
 return `<small class="agent-context" title="${t("pane.contextTitleAttr", { messages, characters: chars + abstractChars, threshold })}${estimatedTokens >0 ? t("pane.estimateTag", { value: estimatedTokens.toLocaleString() }) : ""}">${t("pane.contextSummary", { messages, characters: charsLabel })}${thresholdLabel}${ratioLabel}${compactLabel}${tokensLabel}</small>`;
 }
 function renderAgentTopology(agents, graph) {
 if (!isActivePane()) return;
 const target = composedEl("inspector-agents-list");
 if (!target) return;
 if (!agents.length) { target.dataset.topologySignature = ""; target.innerHTML = `<p class="empty">${t("pane.noAgentsYet")}</p>`; return; }
 const byId = Object.fromEntries(agents.map((agent) => [agent.id, agent]));
 const parent = {}, children = {};
 const nodeById = Object.fromEntries((graph.nodes || []).filter((node) => node && node.id).map((node) => [node.id, node]));
 const taskByAgent = {};
 for (const node of graph.nodes || []) if (node.task_id) (taskByAgent[node.id] ??= []).push(node.task_id);
 const rendered = new Set();
 const render = (id, depth =0, path = new Set()) => {
 const agent = byId[id];
 if (!agent || path.has(id)) return "";
 rendered.add(id);
 const node = nodeById[id];
 const identity = agentIdentity({ ...agent, ...node }, graph.edges || []);
 const view = agentStateView(id, [...agents, { id: "all" }]);
 const tasks = (taskByAgent[id] || []).map((task) => `<span class="agent-task">${escapeHtml(task)}</span>`).join("");
 const descendants = (children[id] || []).sort().map((child) => render(child, depth +1, new Set(path).add(id))).join("");
 return `<div class="agent-topology-branch"><article class="inspector-agent ${escapeHtml(view.ui)}" data-context-agent="${escapeHtml(id)}" role="button" tabindex="0" aria-label="${escapeHtml(t("pane.viewContextAria", { agent: agent.name || id }))}" style="--agent-depth:${depth}"><i class="${escapeHtml(view.ui)}"></i><div><header><strong>${escapeHtml(agent.name || id)}</strong><small>${escapeHtml(identity.roleLabel)} · ${escapeHtml(identity.originLabel)}</small></header><p>${escapeHtml(view.message)}</p>${identity.createdBy ? `<p class="agent-report-to">${escapeHtml(t("agentIdentity.createdBy", { agent: identity.createdBy }))}</p>` : ""}${identity.dispatchedBy ? `<p class="agent-report-to">${escapeHtml(t("agentIdentity.dispatchedBy", { agent: identity.dispatchedBy }))}</p>` : ""}${identity.reportTo ? `<p class="agent-report-to">${escapeHtml(t("agentIdentity.reportTo", { agent: identity.reportTo }))}</p>` : ""}${tasks ? `<div class="agent-tasks">${tasks}</div>` : ""}${agentContextStats(agent)}</div></article>${descendants ? `<div class="agent-topology-children">${descendants}</div>` : ""}</div>`;
 };
 const roots = agents.filter((agent) => !parent[agent.id]).map((agent) => agent.id).sort((a, b) => a === "coordinator" ? -1 : b === "coordinator" ?1 : a.localeCompare(b));
 const parts = roots.map((id) => render(id));
 for (const agent of agents) if (!rendered.has(agent.id)) parts.push(render(agent.id));
 const html = parts.join("");
 // The shared Inspector list is repainted from every graph event; a topology
 // that renders to the same markup keeps its nodes and listeners instead.
 if (target.dataset.topologySignature === html) return;
 target.dataset.topologySignature = html;
 target.innerHTML = html;
 target.querySelectorAll("[data-context-agent]").forEach((control) => {
 const open = () => dialogs?.openAgentContextInspector?.(control.dataset.contextAgent, sessionId);
 control.addEventListener("click", open);
 control.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); open(); } });
 });
 }
 async function loadInspectorAgents() {
 if (!hasSelectedSession()) {
 currentRunGraph = DEFAULT_GRAPH();
 renderAgentTopology([], currentRunGraph);
 renderAgentSelector();
 return;
 }
 const requestedSession = sessionId;
 const [agentPayload, graphPayload] = await Promise.all([getAgents(requestedSession), getGraph(requestedSession)]);
 if (sessionId !== requestedSession) return;
 if (graphPayload?.kind === "angelus.run-graph") currentRunGraph = graphPayload;
 const agents = (agentPayload.agents || []).filter((agent) => agent.id !== "all");
 // An inactive pane still owns its cached Agent filter and run graph so a
 // workflow save refreshes both panes showing the same Session. Shared
 // sidebar/Inspector DOM renders only from the active pane inside these calls.
 renderAgentTopology(agents, currentRunGraph);
 renderAgentSelector(agentPayload.agents);
 loadGraphEditInfo();
 }
 async function loadGraphEditInfo() {
 if (!isActivePane()) return;
 const button = composedEl("open-agent-workspace"), summary = composedEl("agent-workspace-entry-summary");
 if (!button || !summary) return;
 if (!sessionId) { button.disabled = true; summary.textContent = t("agentEditor.needSession"); return; }
 button.disabled = false;
 try {
 const target = sessionId;
 const workflow = await getWorkflow(target);
 if (target !== sessionId || !isActivePane()) return;
 summary.textContent = t(workflow.editable ? "agentEditor.entryCounts" : "agentEditor.entryLocked", { nodes: workflow.nodes.length, edges: workflow.edges.length });
 } catch (error) { summary.textContent = t("agentEditor.entryHint"); }
 }
 function usageCells(usage = {}, run = null) {
 const value = (key) => Math.max(0, Number(usage[key] ||0));
 const cells = [["Input", "input"], ["Output", "output"], ["Total", "total"], ["Cached", "cached"], ["Reasoning", "reasoning"]]
 .map(([label, key]) => `<span>${run ? `<i class="usage-round">+${Number(run[key] ||0).toLocaleString()}</i>` : ""}<small>${label}</small><b>${value(key).toLocaleString()}</b></span>`);
 const input = value("input"), cached = value("cached");
 const rate = input >0 ? `${Math.min(100, (cached / input) *100).toFixed(1)}%` : "—";
 cells.push(`<span><small>${t("pane.cacheHitRate")}</small><b>${rate}</b></span>`);
 return cells.join("");
 }
 async function loadUsage() {
 if (!isActivePane()) return;
 const totalEl = composedEl("usage-total"), agentsEl = composedEl("usage-agents");
 if (!hasSelectedSession()) {
 if (totalEl) totalEl.innerHTML = `<p class="empty">${t("pane.selectSessionFirst")}</p>`;
 if (agentsEl) agentsEl.innerHTML = "";
 return;
 }
 const requestedSession = sessionId;
 const [payload, graphPayload] = await Promise.all([getUsage(requestedSession), getGraph(requestedSession).catch(() => null)]);
 if (requestedSession !== sessionId || !isActivePane()) return;
 if (graphPayload?.kind === "angelus.run-graph") currentRunGraph = graphPayload;
 const usage = payload.usage || {};
 if (totalEl) totalEl.innerHTML = Number(usage.total ||0) ? usageCells(usage, payload.run).replaceAll("<span>", "<div>").replaceAll("</span>", "</div>") : `<p class="empty">${t("pane.noCompletedCalls")}</p>`;
 if (agentsEl) agentsEl.innerHTML = (payload.agents || []).map((agent) => {
 const view = agentStateView(agent.id);
 return `<article class="usage-agent"><header><span class="usage-agent-title"><i class="agent-state ${escapeHtml(view.ui)}" title="${escapeHtml(view.message)}"></i><strong>${escapeHtml(agent.id)}</strong></span><span>${Number(agent.usage.total ||0).toLocaleString()} tokens</span></header><div class="usage-agent-grid">${usageCells(agent.usage, agent.run)}</div></article>`;
 }).join("");
 }
 function selectInspectorPanel(panel, refresh = true, open = true) { inspectorController?.select?.(panel, refresh, open); }
 function refreshActiveInspector() { if (isActivePane()) inspectorController?.select?.(inspectorController.getActive(), true, "keep"); }
 async function loadPlan() {
 if (!isActivePane()) return;
 const ticket = ++planTicket;
 renderPlanTarget();
 const summary = composedEl("plan-summary"), planEl = composedEl("task-plan"), refresh = composedEl("refresh-plan");
 // aria-busy tells assistive tech a read is in flight; it must not disable or
 // dim the button, because a background reload would then flicker on every event.
 const setPlanBusy = (busy) => { refresh?.setAttribute("aria-busy", String(busy)); };
 if (!hasSelectedSession()) {
 if (planEl) planEl.dataset.planSignature = "";
 if (summary) summary.innerHTML = `<p class="plan-note">${escapeHtml(t("plan.noSession"))}</p>`;
 if (planEl) planEl.innerHTML = renderTaskPlanEmpty(t("plan.noSessionHint"));
 return;
 }
 const requestedSession = sessionId;
 // The read names the Agent whose plan it wants now: an Agent or pane
 // switch while it is in flight must not be answered with the old target.
 const target = planTarget();
 setPlanBusy(true);
 try {
 const payload = await getPlan(requestedSession, target);
 if (ticket !== planTicket || requestedSession !== sessionId || !isActivePane()) return;
 const tasks = Array.isArray(payload.tasks) ? payload.tasks : (Array.isArray(payload.plan) ? payload.plan : []);
 // Reloads arrive from events, not only from the refresh button, and the
 // inspector DOM is shared by both panes, so what is painted is recorded on
 // the element itself: a read that found the same plan repaints nothing and
 // keeps the reader's scroll position and text selection.
 const signature = JSON.stringify([target, payload.goal || "", payload.summary || "", tasks]);
 if (planEl && planEl.dataset.planSignature === signature) return;
 const scrolled = planEl ? planEl.scrollTop : 0;
 if (summary) summary.innerHTML = renderTaskPlanOverview(payload, tasks);
 if (planEl) { planEl.innerHTML = renderTaskPlan(tasks); planEl.dataset.planSignature = signature; planEl.scrollTop = scrolled; }
 } catch (error) {
 if (ticket !== planTicket || requestedSession !== sessionId || !isActivePane()) return;
 if (planEl) planEl.dataset.planSignature = "";
 if (summary) summary.innerHTML = "";
 if (planEl) planEl.innerHTML = `<p class="empty">${escapeHtml(t("pane.planLoadFailedDetail", { message: error.message }))}</p>`;
 throw error;
 } finally {
 if (ticket === planTicket) setPlanBusy(false);
 }
 }

 async function loadAllAgentBehavior(snapshot) {
 try {
 const page = await listMessages(snapshot.session, { agent: snapshot.agent, limit: MESSAGES_PAGE_SIZE });
 if (snapshot.generation !== historyGeneration || snapshot.session !== sessionId || snapshot.agent !== selectedAgent) return;
 messagesBefore = page.next_cursor ?? null;
 steeringRecords.clear();
 renderedRoundEvents.clear();
 renderedTerminatedRounds.clear();
 renderedWarningEvents.clear();
 pendingRoundTools.clear();
 trackTerminatedCards(page.messages || []);
 renderMessagesInto(page.messages || [], "coordinator");
 (page.steering || []).forEach(upsertSteering);
 setMessageHistoryButton(Boolean(page.has_more));
 } catch (error) {
 if (snapshot.generation === historyGeneration && snapshot.session === sessionId) {
 chatView.appendError(t("pane.historyLoadFailed"), error.message);
 }
 throw error;
 }
 }
 async function loadHistory() {
 streamController.clear();
 traceStreamReader?.reset?.();
 const snapshot = { session: sessionId, agent: selectedAgent, generation: ++historyGeneration };
 messageLoadPending = false;
 if (selectedAgent === "all") return loadAllAgentBehavior(snapshot);
 if (!snapshot.session) { renderMessagesInto([]); setMessageHistoryButton(false); return; }
 const page = await listMessages(snapshot.session, { agent: snapshot.agent, limit: MESSAGES_PAGE_SIZE });
 if (snapshot.generation !== historyGeneration || snapshot.session !== sessionId || snapshot.agent !== selectedAgent) return;
 const messages = page.messages || [];
 messagesBefore = page.next_cursor ?? null;
 steeringRecords.clear();
 renderedRoundEvents.clear();
 renderedTerminatedRounds.clear();
 renderedWarningEvents.clear();
 pendingRoundTools.clear();
 const chat = composedEl("chat");
 if (!chat) return;
 const wasFollowing = chatView.isFollowing();
 const previousTop = chat.scrollTop;
 const loadMore = ensureLoadMoreMessagesButton();
 chat.replaceChildren(loadMore);
 if (!messages.length && !(page.steering || []).length) {
 loadMore.insertAdjacentHTML("afterend", `<div class="welcome"><h2>${t("pane.noTraceTitle", { agent: escapeHtml(selectedAgent) })}</h2><p>${t("pane.noTraceBody")}</p></div>`);
 loadMore.hidden = true;
 return;
 }
 const fragment = document.createDocumentFragment();
 trackTerminatedCards(messages);
 for (const message of messages) fragment.append(chatView.buildMessage(messageForChat(message), selectedAgent));
 loadMore.after(fragment);
 (page.steering || []).forEach(upsertSteering);
 if (wasFollowing) chat.scrollTop = chat.scrollHeight;
 else chat.scrollTop = previousTop;
 loadMore.hidden = !page.has_more;
 }
 async function loadOlderMessages() {
 if (messagesBefore === null || messageLoadPending) return;
 const chat = composedEl("chat");
 if (!chat) return;
 const button = ensureLoadMoreMessagesButton();
 const snapshot = { session: sessionId, agent: selectedAgent, cursor: messagesBefore, generation: historyGeneration };
 const previousHeight = chat.scrollHeight;
 const previousTop = chat.scrollTop;
 messageLoadPending = true;
 button.disabled = true;
 button.textContent = t("agentEditor.loading");
 let failed = false;
 try {
 const page = await listMessages(snapshot.session, { agent: snapshot.agent, before: snapshot.cursor, limit: MESSAGES_PAGE_SIZE });
 if (snapshot.generation !== historyGeneration || snapshot.session !== sessionId || snapshot.agent !== selectedAgent) return;
 const older = page.messages || [];
 messagesBefore = page.next_cursor ?? null;
 if (!older.length) { button.hidden = true; return; }
 trackTerminatedCards(older);
 const fragment = document.createDocumentFragment();
 for (const message of older) fragment.append(chatView.buildMessage(messageForChat(message), message.agent || (snapshot.agent === "all" ? "coordinator" : snapshot.agent)));
 button.after(fragment);
 chat.scrollTop = chat.scrollHeight - previousHeight + previousTop;
 button.hidden = !page.has_more;
 } catch (error) {
 failed = true;
 button.hidden = false;
 button.textContent = t("pane.retryLoad");
 throw error;
 } finally {
 messageLoadPending = false;
 button.disabled = false;
 if (!failed) button.textContent = t("chat.loadEarlier");
 }
 }
 async function rehydrateSelectedView({ reloadAgents = false } = {}) {
 if (reloadAgents) await loadAgents();
 await loadHistory();
 await restoreRunState();
 }

 function applySelectedSession(value) {
 if (sessionId !== value) {
 selectedAgent = pendingAgent || "all";
 currentAgents = [];
 currentRunGraph = DEFAULT_GRAPH();
 }
 sessionId = value;
 if (isActivePane()) notesView?.setSession?.(value);
 shell.onSessionChange?.(value);
 }
 async function loadWorkspaces(selected = sessionId) {
 const result = await workspaceController.refresh(selected);
 if (result.stale) return result;
 if (!result.sessions.length) {
 applySelectedSession(null);
 if (!isSecondaryPane()) localStorage.removeItem("llmfetcherSession");
 shell.renderEmptySessions?.();
 imageComposer.setSession(null);
 fileComposer.setSession(null);
 return result;
 }
 applySelectedSession(result.selectedId);
 if (isActivePane() && settingsShell.getProfileWorkspaceId() !== result.selectedId) settingsShell.setProfileWorkspaceId(result.selectedId);
 if (!isSecondaryPane()) localStorage.llmfetcherSession = result.selectedId;
 imageComposer.setSession(result.selectedId);
 fileComposer.setSession(result.selectedId);
 shell.renderSessions?.();
 return result;
 }

 async function switchSession(selected, { agentId = null } = {}) {
 const ticket = ++switchTicket;
 sessionSwitching = true;
 switchingTarget = selected;
 pendingAgent = agentId || "all";
 settingsShell.setConnectorsLoading(true, paneScope);
 try {
 if (dialogs?.beforeSessionChange && !await dialogs.beforeSessionChange()) {
 const workspace = composedEl("workspace");
 if (workspace) workspace.value = sessionId || "";
 return false;
 }
 if (!workspaceController.getSessions().some((item) => item.id === selected)) {
 await loadWorkspaces(selected);
 if (ticket !== switchTicket) return false;
 if (!workspaceController.getSessions().some((item) => item.id === selected)) throw new Error(t("pane.unknownSession"));
 }
 clearCompactStatus();
 slashPalette?.close();
 if (isActivePane()) settingsShell.setProfileWorkspaceId(selected);
 composerScope?.refresh();
 contextOrderTicket +=1;
 contextOrder = { sessionId: "", rows: [], handler: "", error: "", busy: false, dirty: false };
 historyGeneration +=1;
 runStreamController.reset();
 streamController.reset();
 setRunning(false);
 setStatus(t("pane.openingSession"), "running");
 traceBefore = null;
 messagesBefore = null;
 traceEvents = [];
 renderedWarningEvents.clear();
 durableEventCount =0;
 durableEventOffset =0;
 await loadWorkspaces(selected);
 if (ticket !== switchTicket) return false;
 if (selected && sessionId !== selected) {
 selectedAgent = "all";
 return false;
 }
 selectedAgent = pendingAgent || "all";
 let history = loadHistory();
 await Promise.all([
 settingsShell.restoreSettings(paneScope, { targetSessionId: selected }).catch((error) => trace(t("pane.profileLoadFailed"), error.message))
 .then(() => settingsShell.loadConnectors(connectorId, paneScope)).catch((error) => trace(t("pane.connectorListLoadFailed"), error.message)),
 loadAgents().catch((error) => trace(t("pane.agentListLoadFailed"), error.message)),
 ]);
 if (ticket !== switchTicket) return false;
 if (pendingAgent && pendingAgent !== "all" && selectedAgent !== pendingAgent) {
 // The Agent is not in this Session any more (or never was): the selector
 // already fell back to the aggregate view, so reload that transcript
 // instead of leaving the one that was fetched for the missing Agent.
 selectedAgent = "all";
 history = loadHistory();
 }
 if (pendingAgent) shell.onAgentChange?.(selectedAgent);
 await history;
 if (ticket !== switchTicket) return false;
 await restoreRunState();
 if (ticket !== switchTicket) return false;
 refreshActiveInspector();
 if (!runActive) setStatus(t("status.ready"));
 return true;
 } finally {
 if (ticket === switchTicket) {
 sessionSwitching = false;
 switchingTarget = null;
 pendingAgent = null;
 settingsShell.setConnectorsLoading(false, paneScope);
 }
 }
 }

 async function start(message, images = [], targetSession = sessionId, files = [], targetAgent = selectedAgent) {
 if (!targetSession) {
 setStatus(t("integrations.noSession"), "error");
 return false;
 }
 if (sessionSwitching) {
 if (targetSession === sessionId) setStatus(t("pane.switchingSession"), "running");
 return false;
 }
 let runConfig;
 try { runConfig = settingsShell.getRunConfig(paneScope); } catch (error) {
 setStatus(t("pane.mcpConfigInvalid"), "error"); trace(t("pane.mcpConfigInvalid"), error.message); alert(error.message); return false;
 }
 const submittedAgent = targetAgent || selectedAgent || "all";
 const requestAgent = submittedAgent === "all" ? null : submittedAgent;
 runStreamController.reset(); runRetryCount =0; setStatus(t("pane.submitting"), "running");
 try {
 const references = [];
 for (const file of files) {
 const artifact = await uploadSessionArtifact(targetSession, file);
 references.push(t("pane.attachmentReference", { name: artifact.logical_name || file.name, path: artifact.relative_path }));
 }
 if (references.length) message = [message, ...references].filter(Boolean).join("\n");
 await runController.start({ session_id: targetSession, connector_id: connectorId || null, message, images: imageReferences(images), target_agent: requestAgent });
 setWorkspaceIndicator(targetSession, "running");
 if (targetSession === sessionId) {
 streamController.reset();
 chatView.append({ role: "user", content: message, images });
 setRunning(true); setStatus(t("pane.runningNow"), "running");
 connectRunGraphEvents(); connectLifecycleEvents(); loadAgents().catch((error) => trace(t("pane.agentListRefreshFailed"), error.message));
 }
 return true;
 } catch (error) {
 const detail = String(error?.message || "");
 if (targetSession === sessionId && detail.includes("already has a live attempt")) {
 await restoreRunState();
 if (targetSession !== sessionId || sessionSwitching) return false;
 if (runActive) {
 try {
 await sendActiveMessage(message, images, { sessionId: targetSession, agentId: submittedAgent });
 streamController.reset();
 chatView.append({ role: "user", content: message, images });
 setRunning(true);
 setStatus(t("pane.runningNow"), "running");
 loadAgents().catch((loadError) => trace(t("pane.agentListRefreshFailed"), loadError.message));
 return true;
 } catch (routeError) {
 trace(t("pane.adoptRunFailed"), routeError.message, null);
 appendRunErrorBlock(t("pane.sendFailedDraftKept"), routeError.message);
 setSteerStatus(t("pane.sendFailedDetail", { message: routeError.message }), "error");
 return false;
 }
 }
 }
 if (targetSession === sessionId) {
 const message = detail === "Model is required" ? t("pane.noModelConfigured") : detail;
 trace(t("pane.requestFailed"), message, null);
 appendRunErrorBlock(t("pane.sendFailedDraftKept"), message);
 setStatus(t("pane.requestFailed"), "error");
 setRunning(false);
 }
 return false;
 }
 }

 const compactionCards = new Map();
 const compactionRenderFrames = new Map();
 function clearCompactStatus() { compactionCards.clear(); }
 function scheduleCompactionRender(key) {
 if (compactionRenderFrames.has(key)) return;
 compactionRenderFrames.set(key, requestAnimationFrame(() => {
 compactionRenderFrames.delete(key);
 const state = compactionCards.get(key);
 if (state) chatView.upsertCompaction(state);
 }));
 }
 function compactCardEvent(event, manual = false) {
 const data = event.data || event;
 const agent = String(event.agent || data.agent || "coordinator");
 if (selectedAgent !== "all" && selectedAgent !== agent) return;
 const key = String(data.compaction_id || `${agent}:${data.round || "manual"}`);
 const previous = compactionCards.get(key) || { id: key, agent, manual, stages: [] };
 const state = event.type?.endsWith("success") || data.stage === "done" ? "success" : event.type?.endsWith("failed") || data.kind === "error" ? "failed" : event.type?.endsWith("cancelled") ? "cancelled" : "running";
 const stageLabel = event.message || data.detail || (state === "running" ? t("pane.processing") : "");
 const stages = previous.stages.slice();
 const isDelta = data.kind === "delta" || event.type === "context:compact_delta";
 if (!isDelta && stageLabel && !stages.some((item) => item.label === stageLabel)) stages.push({ label: stageLabel, state });
 const preview = `${previous.preview || ""}${data.delta || ""}`.slice(-12000);
 const next = { ...previous, state, detail: stageLabel, error: data.error || event.error || "", stages, preview, manual };
 compactionCards.set(key, next);
 if (event.type === "context:compact_delta") scheduleCompactionRender(key);
 else chatView.upsertCompaction(next);
 }
 function pushTraceEvent(event) {
 traceEvents.unshift(event);
 if (traceEvents.length >2000) traceEvents.length =2000;
 }
 function indexTraceEvent(event) {
 if (!event || isRuntimeWarning(event)) return;
 if (event.event === "lifecycle") traceEventIndex.set(event.agent || "coordinator", event);
 else if (event.event === "error") traceEventIndex.set("coordinator", event);
 }
 function rebuildTraceEventIndex() {
 traceEventIndex = new Map();
 for (const event of traceEvents) {
 if (isRuntimeWarning(event)) continue;
 if (event.event === "lifecycle") {
 const agent = event.agent || "coordinator";
 if (!traceEventIndex.has(agent)) traceEventIndex.set(agent, event);
 } else if (event.event === "error" && !traceEventIndex.has("coordinator")) {
 traceEventIndex.set("coordinator", event);
 }
 }
 }

 function handleEvent(event) {
 const eventType = event.event === "lifecycle" ? event.type : event.event;
 const approvalEvent = event.event === "lifecycle" && event.type === "mcp_approval_requested"
  ? { ...(event.data || {}), agent: (event.data || {}).agent || event.agent || "coordinator" }
  : event;
 if (eventType === "mcp_approval_requested") {
  dialogs?.openMcpApproval?.(approvalEvent, sessionId);
  trace(t("pane.mcpApprovalRequested"), `${approvalEvent.server} · ${approvalEvent.capability} · ${approvalEvent.agent}`);
  return;
 }
 if (eventType === "mcp_approval_resolved") {
  const resolved = event.event === "lifecycle" && event.data ? event.data : event;
  dialogs?.notifyMcpApprovalResolved?.(resolved, sessionId);
  trace(t("pane.mcpApprovalResolved"), `${resolved.server || ""} · ${resolved.decision || ""}`);
  return;
 }
 if (event.event === "mcp_trace") { tracePayload({ ...event, message: `${event.server} · ${event.kind}` }); return; }
 if (!event.ephemeral) durableEventCount +=1;
 if (event.event === "lifecycle") dialogs?.notifyContextEvent?.(event, sessionId);
 if (event.event === "lifecycle") {
 if (event.type === "agent:stream_delta") {
 const streamAgent = event.agent || "coordinator";
 if (selectedAgent === "all" || selectedAgent === streamAgent) traceStreamReader.receive(streamAgent, event.data || {});
 return;
 }
 if (event.type === "context:compact_delta") { compactCardEvent(event); return; }
 if (!event.ephemeral) { pushTraceEvent(event); indexTraceEvent(event); tracePayload(event); }
 scheduleLiveAgentRender();
 if (isRuntimeWarning(event)) {
  const data = event.data || {};
  const warningKey = event.event_id || `${event.agent || ""}:${event.type || ""}:${data.source || ""}:${data.code || ""}:${data.message || event.message || ""}`;
  if (!renderedWarningEvents.has(warningKey)) {
   renderedWarningEvents.add(warningKey);
   const notice = runtimeWarningPresentation(event);
   appendRunWarning(notice.title, terminalErrorText(notice.message, t("run.warningUnknown")));
   setStatus(t("run.warningTitle"), "warning");
  }
 }
 if (event.type.startsWith("context:compact_")) {
 const cagent = event.agent || "coordinator";
 compactCardEvent(event);
 if (event.type === "context:compact_started") setStatus(t("pane.compactingAgentContext", { agent: cagent }), "running");
 else if (event.type === "context:compact_success") setStatus(t("pane.compactionDoneFor", { agent: cagent }), "idle");
 else if (event.type === "context:compact_failed") setStatus(t("pane.compactionFailedFor", { agent: cagent }), "error");
 else if (event.type === "context:compact_skipped") setStatus(t("pane.compactionSkipped"), "idle");
 }
 if (event.type === "agent:retry") {
 const retryAgent = event.agent || "coordinator";
 runRetryCount +=1;
 const attempt = event.data?.attempt ?? runRetryCount;
 if (event.data?.scope === "round") {
   discardAgentStreams(retryAgent);
   const roundKey = streamRoundKey(retryAgent, event.data || {});
   if (roundKey !== null) pendingRoundTools.delete(roundKey);
 }
 setStatus(t("pane.retryingAgent", { agent: retryAgent, attempt }), "running");
 }
 if (event.type === "agent:failed") {
 const agent = event.agent || "coordinator";
 appendRunErrorBlock(t("pane.agentRunFailed", { agent }), terminalErrorText(event.data?.error ?? event.message, t("runtime.unknownError")));
 scheduleGraphPlanReload();
 }
 if (event.type === "agent:control" && event.data?.action === "steer") {
 const data = event.data;
 upsertSteering({ id: data.steer_id, text: event.message || "", scope: data.agent_id || "all", recipients: data.target_agents || [], images: Array.isArray(data.images) ? data.images : [], applied_agents: [], submitted_at: event.timestamp });
 }
 if (event.type === "agent:steer_applied") {
 const ids = event.data?.steer_ids || [];
 const agent = event.agent || "coordinator";
 ids.forEach((id) => {
 const current = steeringRecords.get(id);
 if (!current) return;
 const applied = new Set(current.applied_agents || []);
 applied.add(agent);
 upsertSteering({ ...current, applied_agents: [...applied] });
 });
 setSteerStatus(t("pane.steerAppliedCount", { count: (event.data?.messages || []).length || 1 }), "applied");
 }
 if (event.type === "agent:tool_call_started") {
 const agent = event.agent || "coordinator";
 if (selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent, event.data || {}, t("pane.generatingArgs"));
 }
 if (event.type === "agent:tool_call_ready") {
 const agent = event.agent || "coordinator";
 if (selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent, event.data || {}, t("pane.readyToRun"));
 }
 if (event.type === "agent:tool_started") {
 const agent = event.agent || "coordinator";
 if (selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent, event.data || {}, t("pane.executing"));
 }
 if (event.type === "agent:tools_requested" || event.type === "agent:tools_completed") {
 const agent = event.agent || "coordinator";
 const data = event.data || {};
 const roundKey = streamRoundKey(agent, data);
 const completed = event.type === "agent:tools_completed";
 if (roundKey !== null && (selectedAgent === "all" || selectedAgent === agent)) {
 pendingRoundTools.set(roundKey, liveTools(data));
 streamController.updateToolBatch(agent, data, completed);
 }
 if (completed && (data.tool_calls || []).some((tool) => String(tool?.name || "").startsWith("graph_"))) dialogs?.refreshOpenContextGraph?.(sessionId);
 }
 if (event.type === "agent:round_terminated") {
 const agent = event.agent || "coordinator";
 const data = event.data || {};
 const roundKey = streamRoundKey(agent, data);
 if (roundKey !== null) pendingRoundTools.delete(roundKey);
 settleStream(agent, data);
 discardAgentStreams(agent);
 const card = terminatedCardFromEvent(event);
 if (selectedAgent === "all" || selectedAgent === agent) appendTerminatedRoundCard(card, event);
 scheduleGraphPlanReload();
 }
 if (event.type === "agent:round") {
 const agent = event.agent || "coordinator";
 const data = event.data || {};
 const roundKey = streamRoundKey(agent, data);
 settleStream(agent, data);
 const tools = pendingRoundTools.get(roundKey) || liveTools(data);
 pendingRoundTools.delete(roundKey);
 if (selectedAgent === "all" || selectedAgent === agent) {
 const content = String(data.assistant_content || "");
 const reasoning = String(data.reasoning_content || "");
 const dedupeKey = event.event_id || roundKey || `${event.timestamp || ""}:${agent}`;
 if ((content || reasoning || tools.length) && !renderedRoundEvents.has(dedupeKey)) {
 renderedRoundEvents.add(dedupeKey);
 appendMessage("assistant", content, reasoning, tools, agent, data.round_usage, data.model_duration_ms, data.round_duration_ms ?? data.duration_ms, event.timestamp);
 }
 }
 }
 if (event.type === "agent:complete") { discardAgentStreams(event.agent || "coordinator"); updateHeaderMetrics(event.data); }
 if (inspectorController?.getActive?.() === "inspector-usage" && event.type === "agent:round") scheduleUsageRefresh();
 if (inspectorController?.getActive?.() === "inspector-agents") scheduleInspectorAgentsRefresh();
 if (event.source === "graph" || event.source === "plan" || event.type.includes("task:") || event.type.startsWith("plan:")) scheduleGraphPlanReload();
 return;
 }
 if (event.event === "result") {
 const resultAgent = event.agent || "coordinator";
 discardAgentStreams(resultAgent);
 if (selectedAgent === "all" || selectedAgent === resultAgent) scheduleResultHistoryReload();
 updateHeaderMetrics(event);
 dialogs?.refreshOpenContextGraph?.(sessionId);
 scheduleGraphPlanReload();
 pushTraceEvent(event); indexTraceEvent(event); tracePayload({ ...event, message: `${event.provider} · ${event.model}`, data: event.usage });
 return;
 }
 if (event.event === "error") {
 setWorkspaceIndicator(sessionId, "error");
 const errorEvent = { ...event, type: "agent:error", agent: event.agent || "coordinator" };
 pushTraceEvent(errorEvent); indexTraceEvent(errorEvent); tracePayload(errorEvent); renderAgentSelector(currentAgents);
 const retryNote = runRetryCount >0 ? t("pane.retriedThenFailed", { count: runRetryCount }) : "";
 appendRunErrorBlock(t("runtime.failed"), `${terminalErrorText(event.message ?? event.data?.error, t("runtime.unknownError"))}${retryNote}`);
 setStatus(t("runtime.failed"), "error");
 finish();
 return;
 }
 if (event.event === "stopped") {
 setWorkspaceIndicator(sessionId, "done");
 pushTraceEvent(event); indexTraceEvent(event); tracePayload(event);
 }
 if (event.event === "done") {
 setWorkspaceIndicator(sessionId, "done");
 finish();
 dialogs?.refreshOpenContextGraph?.(sessionId);
 scheduleGraphPlanReload();
 }
 }

 function finish() {
 traceStreamReader?.reset();
 pendingRoundTools.clear();
 clearCompactStatus();
 streamController.clear();
 runStreamController?.closeAll?.();
 setRunning(false);
 runRetryCount =0;
 if (!composedEl("status")?.classList.contains("error")) setStatus(t("status.ready"));
 }

 function showSlashHelp() {
 chatView.removeWelcome();
 // The catalog ships locale keys only, so every cell is translated here.
 const body = SLASH_COMMANDS.map((entry, index) => {
 const previous = SLASH_COMMANDS[index -1];
 const heading = !previous || previous.groupKey !== entry.groupKey ? `<tr class="slash-help-group"><td colspan="2">${escapeHtml(t(entry.groupKey))}</td></tr>` : "";
 const command = `/${escapeHtml(entry.command)}${entry.argsKey ? ` ${escapeHtml(t(entry.argsKey))}` : ""}`;
 return `${heading}<tr><td>${command}</td><td>${escapeHtml(t(entry.descriptionKey))}</td></tr>`;
 }).join("");
 const node = document.createElement("article");
 node.className = "message assistant";
 node.innerHTML = `<div class="message-meta"><div class="role role-agent"><i></i><span>${t("pane.slashCommandRole")}</span></div><small>${t("pane.slashHelpMeta")}</small></div><div class="bubble markdown"><table><thead><tr><th>${t("pane.slashHelpColumnCommand")}</th><th>${t("pane.slashHelpColumnDescription")}</th></tr></thead><tbody>${body}</tbody></table><p>${t("pane.slashHelpArgsHint")}</p></div>`;
 composedEl("chat")?.append(node);
 chatView.scrollToLatestIfFollowing();
 }
 function sessionByName(name) { return workspaceController.getSessions().find((item) => item.name === name || item.id === name); }
 async function switchSessionByName(name) {
 const target = sessionByName(name);
 if (!target) { setStatus(t("pane.sessionNotFound", { name }), "error"); return; }
 await switchSession(target.id);
 trace(t("pane.sessionSwitched"), target.name);
 }
 async function deleteSessionByName(name) {
 const target = sessionByName(name);
 if (!target) { setStatus(t("pane.sessionNotFound", { name }), "error"); return; }
 await shell.deleteSession?.(target.id, target.name);
 }
 async function runStop() {
 const targetSession = sessionId;
 const targetAgent = selectedAgent;
 if (!targetSession) throw new Error(t("integrations.noSession"));
 const receipt = await runController.control({ agent_id: targetAgent, action: "stop", reason: "user_requested" }, targetSession);
 const stop = composedEl("stop");
 if (stop && targetSession === sessionId) stop.disabled = true;
 if (targetSession === sessionId) setStatus(targetAgent === "all" ? t("pane.waitingAllAgentsStop") : t("pane.waitingAgentStop", { agent: targetAgent }), "running");
 return receipt;
 }
 async function runForceStop() {
 const targetSession = sessionId;
 const targetAgent = selectedAgent;
 if (!targetSession) throw new Error(t("integrations.noSession"));
 const label = targetAgent === "all" ? t("pane.wholeRun") : targetAgent;
 if (!confirm(t("pane.forceStopConfirm", { target: label }))) return;
 const stop = composedEl("stop"), force = composedEl("force-stop");
 if (stop) stop.disabled = true;
 if (force) force.disabled = true;
 return runController.control({ agent_id: targetAgent, action: "force_stop", reason: "user_requested" }, targetSession);
 }
 async function runCompact(agent = "coordinator") {
 if (compacting) { setStatus(t("pane.compactionInProgress"), "running"); return; }
 if (!sessionId) { setStatus(t("integrations.noSession"), "error"); return; }
 const composer = composedEl("composer"), input = composedEl("message");
 if (composer?.hidden) { setStatus(t("pane.compactionNeedsIdle"), "error"); return; }
 compacting = true;
 if (input) input.disabled = true;
 const startedSession = sessionId;
 try {
 setStatus(t("pane.compactingContext"), "running");
 trace(t("callReader.compaction"), t("pane.compactionStartLog", { agent }));
 const response = await runController.compact(agent, startedSession);
 if (sessionId !== startedSession) return;
 if (!response.ok || !response.body) {
 const payload = await response.json().catch(() => ({}));
 const detail = payload.detail || `${response.status} ${response.statusText}`;
 if (sessionId === startedSession) { setStatus(t("pane.compactionFailedDetail", { message: detail }), "error"); trace(t("pane.compactionFailed"), detail); }
 return;
 }
 const reader = response.body.getReader(), decoder = new TextDecoder();
 let buffer = "";
 while (true) {
 const { done, value } = await reader.read();
 if (done) break;
 buffer += decoder.decode(value, { stream: true });
 const lines = buffer.split("\n"); buffer = lines.pop() || "";
 for (const line of lines) {
 if (!line.trim()) continue;
 let record; try { record = JSON.parse(line); } catch { continue; }
 handleCompactStage(record, startedSession, agent);
 }
 }
 } catch (error) { if (sessionId === startedSession) setStatus(t("pane.compactionFailedDetail", { message: error.message }), "error"); trace(t("pane.compactionFailed"), error.message); }
 finally { compacting = false; if (sessionId === startedSession && input) input.disabled = false; }
 }
 function handleCompactStage(record, startedSession, requestedAgent = "coordinator") {
 if (sessionId !== startedSession) return;
 const { stage, detail, kind, error = "", delta = "", raw_content: rawContent = "" } = record;
 const eventAgent = record.agent || requestedAgent || "coordinator";
 const compactionId = `manual:${startedSession}:${eventAgent}`;
 if (kind === "delta") {
 compactCardEvent({ type: "context:compact_delta", agent: eventAgent, data: { stage, detail, kind, error, delta, compaction_id: compactionId } }, true);
 return;
 }
 compactCardEvent({ agent: eventAgent, data: { stage, detail, kind, error, compaction_id: compactionId } }, true);
 if (kind === "error") {
 const diagnostic = error ? `${detail}\n${t("pane.failureReason", { reason: error })}` : detail;
 setStatus(detail, "error"); trace(t("pane.compactionFailed"), diagnostic); appendRunErrorBlock(t("pane.compactionFailedLong"), diagnostic, rawContent);
 } else if (stage === "done") {
 setStatus(detail, "idle"); trace(t("callReader.compaction"), detail); loadInspectorAgents().catch(() => {});
 } else setStatus(detail, "running");
 }
 const slashHandlers = {
 help: () => showSlashHelp(),
 "new": (args) => args.length ? shell.createAndSwitchSession?.(args.join(" "), null, workspaceController.getDefaultNewSessionProjectId()) : setStatus(t("pane.usageNew"), "error"),
 "switch": (args) => args.length ? switchSessionByName(args.join(" ")).catch((error) => setStatus(t("pane.switchFailed", { message: error.message }), "error")) : setStatus(t("pane.usageSwitch"), "error"),
 clear: () => { renderMessagesInto([]); trace(t("pane.transcriptCleared"), t("pane.transcriptClearedNote")); },
 connectors: () => settingsShell.openConnectorDialog(),
 settings: (args, flags) => settingsShell.openSettings(flags.panel || "connection"),
 plan: () => selectInspectorPanel("inspector-plan"),
 agents: () => selectInspectorPanel("inspector-agents"),
 usage: () => selectInspectorPanel("inspector-usage"),
 trace: () => selectInspectorPanel("inspector-trace"),
 stop: () => runStop().catch((error) => trace(t("pane.stopFailed"), error.message)),
 "force-stop": () => runForceStop().catch((error) => trace(t("pane.forceStopFailed"), error.message)),
 agent: (args) => args.length ? selectAgent(args[0]) : setStatus(t("pane.usageAgent"), "error"),
 delete: (args) => args.length ? deleteSessionByName(args.join(" ")).catch((error) => { setStatus(t("shell.deleteFailed", { message: error.message }), "error"); trace(t("pane.deleteFailed"), error.message); }) : setStatus(t("pane.usageDelete"), "error"),
 compact: (args, flags) => runCompact(String(flags.agent || "coordinator")),
 };
 function dispatchSlashCommand(parsed) {
 const { command, args, flags } = parsed;
 const handler = slashHandlers[command];
 if (!handler) { setStatus(t("pane.unknownCommand", { command }), "error"); return; }
 handler(args, flags);
 }

 function applyRunGraphEvent(event) {
 if (event?.kind !== "angelus.run-graph-event") return;
 const data = event.data || {};
 if (event.type === "run.state_changed" && data.to) currentRunGraph = { ...currentRunGraph, state: data.to, error: data.error || currentRunGraph.error, stop_reason: data.reason || currentRunGraph.stop_reason };
 if (event.node_id) {
 const nodes = [...(currentRunGraph.nodes || [])];
 let node = nodes.find((item) => item.id === event.node_id);
 if (!node) {
 node = { id: event.node_id, kind: "agent", origin: data.origin || "runtime", parent_id: data.parent_id || data.parent || data.reply_to || null, state: "pending", task_id: data.task_id || null, plan_task_id: data.plan_task_id || null, message: "", error: null, reason: null, updated_at: null };
 nodes.push(node);
 }
 const declaredParent = data.parent_id || data.parent || data.reply_to || null;
 if (declaredParent && declaredParent !== event.node_id) node.parent_id = declaredParent;
 if (data.task_id) node.task_id = data.task_id;
 if (event.type === "node.state_changed" && data.to) { node.state = data.to; node.error = data.error || null; node.reason = data.reason || null; }
 if (data.message) node.message = data.message;
 node.updated_at = event.occurred_at || node.updated_at;
 currentRunGraph = { ...currentRunGraph, nodes };
 }
 scheduleLiveAgentRender(true);
 }
 function handleRunGraphEvent(event) {
 applyRunGraphEvent(event);
 scheduleGraphPlanReload();
 if (event.type === "node.state_changed" && event.data?.to === "failed") appendRunErrorBlock(t("pane.agentRunFailed", { agent: event.node_id || t("agentEditor.unknown") }), terminalErrorText(event.data?.error ?? event.data?.message, t("runtime.unknownError")));
 if (event.type === "run.state_changed" && ["completed", "failed", "stopped", "interrupted"].includes(event.data?.to)) {
 loadHistory().catch((error) => trace(t("pane.historyRefreshFailed"), error.message));
 loadTrace(true).catch((error) => trace(t("pane.traceRefreshFailed"), error.message));
 setWorkspaceIndicator(sessionId, event.data.to === "failed" ? "error" : "done");
 finish();
 }
 }
 function connectRunGraphEvents() { runStreamController.connectGraph(); }
 function connectLifecycleEvents() { runStreamController.connectLifecycle(); }
 async function restoreRunState() {
 if (!hasSelectedSession()) return;
 const requestedSession = sessionId;
 try {
 const [status, graph] = await Promise.all([getRunStatus(requestedSession), getGraph(requestedSession).catch(() => null)]);
 if (requestedSession !== sessionId) return;
 if (graph?.kind === "angelus.run-graph") currentRunGraph = graph;
 const runState = String(status?.status || currentRunGraph.state || "idle");
 const active = Boolean(status?.active) || ["queued", "preparing", "materializing_tools", "connecting_mcp", "materializing_swarm", "loading_context", "running", "stopping", "force_stopping"].includes(runState);
 if (active) {
 setWorkspaceIndicator(requestedSession, "running");
 setRunning(true); setStatus(t("pane.runningNow"), "running");
 connectRunGraphEvents(); connectLifecycleEvents();
 void traceStreamReader.refresh();
 return;
 }
 if (["failed", "interrupted"].includes(runState)) {
 setWorkspaceIndicator(requestedSession, "error");
 setStatus(t("pane.lastRunFailed"), "error");
 appendRunErrorBlock(t("pane.lastRunFailed"), terminalErrorText(status?.error ?? currentRunGraph.error, ""));
 } else if (runState === "completed") { setWorkspaceIndicator(requestedSession, "done"); setStatus(t("runtime.completed")); }
 else if (runState === "stopped") { setWorkspaceIndicator(requestedSession, "done"); setStatus(t("runtime.stopped")); }
 else { setWorkspaceIndicator(requestedSession, "idle"); setRunning(false); }
 } catch (error) {
 appendRunErrorBlock(t("pane.runStatusLoadFailed"), error.message);
 trace(t("pane.runStatusLoadFailed"), error.message);
 }
 }

 async function loadContextOrder({ fresh = false } = {}) {
 const target = sessionId;
 if (!target) {
 contextOrder = { sessionId: "", rows: [], handler: "", error: t("pane.noSessionForContext"), busy: false, dirty: false };
 composerScope?.refresh();
 return;
 }
 const ticket = ++contextOrderTicket;
 contextOrder = { ...contextOrder, sessionId: target, busy: true, error: "" };
 composerScope?.refresh();
 try {
 const preview = await getContextBlocks(target, "coordinator", { fresh });
 if (ticket !== contextOrderTicket) return;
 contextOrder = { sessionId: target, rows: preview.blocks || [], handler: preview.context_handler || "", error: "", busy: false, dirty: false };
 } catch (error) {
 if (ticket !== contextOrderTicket) return;
 contextOrder = { sessionId: target, rows: [], handler: "", error: contextOrderFailure(error.message), busy: false, dirty: false };
 }
 composerScope?.refresh();
 }
 function contextOrderFailure(message) {
 const text = String(message || "");
 if (/api key/i.test(text)) return t("pane.connectorKeyNeeded");
 if (text === t("integrations.noSession")) return t("pane.noSessionForContext");
 return t("pane.contextBlocksErrorDetail", { message: text });
 }
 async function persistContextOrder(priorities, loaded = null) {
 const target = sessionId;
 if (!target) throw new Error(t("integrations.noSession"));
 const url = `/api/sessions/${encodeURIComponent(target)}/run-profile`;
 const profile = loaded || await loadRunProfile(url);
 const settings = { ...(profile.effective || {}), context_block_order: priorities };
 ["connector_id", "provider", "model", "api_url", "api_key", "context_settings", "enable_shell", "enable_swarm"].forEach((key) => delete settings[key]);
 const saved = await saveRunProfile(url, { settings });
 if (currentProfile && sessionId === target) {
 settingsShell.applyProfile(saved, paneScope, target, true);
 }
 return saved;
 }
 async function saveContextOrder(rows) {
 const target = sessionId;
 if (!target) throw new Error(t("integrations.noSession"));
 const url = `/api/sessions/${encodeURIComponent(target)}/run-profile`;
 const profile = await loadRunProfile(url);
 const priorities = {};
 rows.forEach((row, index) => { priorities[row.source] = (index +1) *10; });
 // The editor lists only rows the composed request can show, while the saved
 // table may also place sources that render nothing right now (plugin skills,
 // notes, ...). Keep those behind the visible rows in their previous relative
 // order instead of deleting them with every save.
 let next = rows.length *10;
 Object.entries((profile.effective || {}).context_block_order || {})
 .filter(([source]) => !(source in priorities))
 .sort((left, right) => (Number(left[1]) - Number(right[1])) || left[0].localeCompare(right[0]))
 .forEach(([source]) => { next += 10; priorities[source] = next; });
 return persistContextOrder(priorities, profile);
 }
 function reorderContextBlocks(from, to) {
 const rows = contextOrder.rows || [];
 if (!sessionId || contextOrder.busy) return;
 if (!Number.isInteger(from) || !Number.isInteger(to)) return;
 if (from <0 || to <0 || from >= rows.length || to >= rows.length) return;
 const next = [...rows];
 const [moved] = next.splice(from,1);
 next.splice(to,0, moved);
 // A move stays local. Every commit re-reads a whole context preview, so an
 // arrangement is committed once instead of once per arrow click.
 contextOrder = { ...contextOrder, rows: next, dirty: true, error: "" };
 composerScope?.refresh();
 }
 async function applyContextOrder() {
 const rows = contextOrder.rows || [];
 const target = sessionId;
 if (!target || contextOrder.busy || !contextOrder.dirty) return;
 contextOrder = { ...contextOrder, busy: true, error: "" };
 composerScope?.refresh();
 try { await saveContextOrder(rows); }
 catch (error) {
 trace(t("pane.contextOrderSaveFailed"), error.message);
 contextOrder = { ...contextOrder, busy: false, error: t("pane.saveOrderFailed", { message: error.message }) };
 composerScope?.refresh();
 return;
 }
 if (sessionId !== target) return;
 // Saved priorities are strictly increasing, so the stored order is exactly
 // this arrangement: drop the pending flags without re-reading the preview.
 contextOrder = { ...contextOrder, busy: false, dirty: false, error: "", rows: rows.map((row) => ({ ...row, unlisted: false })) };
 composerScope?.refresh();
 }
 async function resetContextOrder() {
 if (!sessionId || contextOrder.busy) return;
 const target = sessionId;
 contextOrder = { ...contextOrder, busy: true, error: "" };
 composerScope?.refresh();
 try { await persistContextOrder({}); }
 catch (error) {
 trace(t("pane.contextOrderResetFailed"), error.message);
 contextOrder = { ...contextOrder, busy: false, error: t("pane.resetOrderFailed", { message: error.message }) };
 composerScope?.refresh();
 return;
 }
 if (sessionId !== target) return;
 // Clearing the table makes every source fall back to the default priority
 // its own row already carries, so the arrangement is derivable without
 // rebuilding an Agent just to re-read the same rows in another order.
 const rows = (contextOrder.rows || []).map((row) => ({ ...row, priority: row.default_priority, unlisted: true }));
 rows.sort((left, right) => (left.priority - right.priority) || (left.position_value - right.position_value));
 contextOrder = { ...contextOrder, rows, busy: false, dirty: false, error: "" };
 composerScope?.refresh();
 }

 slashPalette = createSlashPalette({
 input: composedEl("message"),
 root: composedEl("slash-palette"),
 // `slashAvailability` answers with a token (`needsRunning` / `needsIdle` /
 // `needsSession`), which the palette renders as `slash.badge.*` copy.
 describeAvailability: (entry) => slashAvailability(entry, { running: runActive, hasSession: hasSelectedSession() }),
 });
 composerScope = createComposerScope({
 connectorChip: composedEl("composer-connector"),
 connectorPanel: composedEl("composer-connector-panel"),
 chip: composedEl("composer-tools"),
 summary: composedEl("composer-tools-summary"),
 panel: composedEl("composer-tool-panel"),
 readState: () => ({
 connectors: settingsShell.getConnectorChoices(),
 connectorId,
 connectorsLoading: settingsShell.isConnectorsLoading(paneScope),
 policy: currentProfile?.effective?.tool_permissions || {},
 catalog: settingsShell.getToolRegistryGroups(),
 systemPrompt: composedEl("system-prompt")?.value ?? "",
 order: contextOrder,
 }),
 onConnector: (id) => {
 if (sessionSwitching) return;
 settingsShell.selectConnector(id, { pane: paneScope }).catch((error) => trace(t("pane.connectorSwitchFailed"), error.message));
 },
 onPermission: (patch) => {
 if (sessionSwitching) return;
 settingsShell.applyToolPermission(patch, paneScope).catch((error) => trace(t("pane.toolPermissionSaveFailed"), error.message));
 },
 onSystemPrompt: (text) => {
 if (sessionSwitching) return;
 const field = composedEl("system-prompt");
 if (field) field.value = text;
 settingsShell.persistSettings({}, paneScope).catch((error) => trace(t("pane.runProfileSaveFailed"), error.message));
 },
 onReorder: (from, to) => { reorderContextBlocks(from, to); },
 onApplyOrder: () => { applyContextOrder().catch((error) => trace(t("pane.contextOrderSaveFailed"), error.message)); },
 onResetOrder: () => { resetContextOrder().catch((error) => trace(t("pane.contextOrderResetFailed"), error.message)); },
 onRefreshOrder: () => { loadContextOrder({ fresh: true }).catch((error) => trace(t("pane.contextBlocksLoadFailed"), error.message)); },
 onOpen: (target) => { composerAdd.close(); slashPalette?.close(); if (target === "tools" && !contextOrder.dirty) loadContextOrder().catch((error) => trace(t("pane.contextBlocksLoadFailed"), error.message)); },
 });
 composerScope.refresh();

 traceStreamReader = createTraceStreamReader({
 loadHeaders: () => getTraceStreams(sessionId),
 loadRange: (streamId, cursor) => getTraceStream(sessionId, streamId, cursor),
 onDelta: (agent, data) => { if (selectedAgent === "all" || selectedAgent === agent) renderStreamDelta(agent, data); },
 onError: (error) => trace("Trace", error.message),
 });
 runStreamController = createRunStreamController({
 getSessionId: () => sessionId,
 isRunActive: () => runActive,
 combinedUrl: (cursors) => combinedEventsUrl(cursors),
 graphUrl: (cursor) => graphEventsUrl(cursor),
 lifecycleUrl: (cursor) => lifecycleEventsUrl(cursor),
 getRunStatus,
 createEventStream,
 closedState: EVENT_STREAM_CLOSED,
 onGraphEvent: (event) => handleRunGraphEvent(event),
 onLifecycleEvent: (event) => handleEvent(event),
 onStatus: (text, state) => setStatus(text, state),
 onFinish: () => finish(),
 onTrace: (title, message) => trace(title, message),
 });

 let initialized = false;
 function init() {
 if (initialized) return;
 initialized = true;
 const composer = composedEl("composer"), input = composedEl("message"), chat = composedEl("chat");
 composer?.addEventListener("submit", async (event) => {
 event.preventDefault();
 if (sessionSwitching) {
 setSteerStatus(t("pane.switchingSession"), "error");
 return;
 }
 const snapshot = imageComposer.beginSend();
 const fileSnapshot = fileComposer.beginSend();
 const files = fileSnapshot?.files || [];
 if (!snapshot && !files.length) return;
 const draft = snapshot || { sessionId: fileSnapshot?.sessionId || sessionId, message: input?.value || "", images: [] };
 const submission = { sessionId: draft.sessionId, agentId: selectedAgent, message: draft.message, images: draft.images, files };
 let accepted = false;
 try {
 if (runActive) {
   try { await sendActiveMessage(submission.message, submission.images, { sessionId: submission.sessionId, agentId: submission.agentId }); accepted = true; }
   catch (error) {
     const detail = String(error?.message || "");
     if (detail.includes("no active Agent control boundary") || detail.includes("run is finishing")) {
       await restoreRunState();
       if (submission.sessionId !== sessionId || sessionSwitching) accepted = false;
       else if (!runActive) accepted = await start(submission.message, submission.images, submission.sessionId, submission.files, submission.agentId);
       else throw error;
     } else throw error;
   }
 }
 else {
 const parsed = submission.images.length || submission.files.length ? null : parseSlashCommand(submission.message);
 if (parsed) { dispatchSlashCommand(parsed); accepted = true; }
 else accepted = await start(submission.message, submission.images, submission.sessionId, submission.files, submission.agentId);
 }
 } catch (error) { if (submission.sessionId === sessionId) setSteerStatus(t("pane.sendFailedDetail", { message: error.message }), "error"); }
 finally {
 if (snapshot) imageComposer.finishSend(snapshot, accepted);
 fileComposer.finishSend(fileSnapshot, accepted);
 slashPalette?.refresh();
 }
 });
 input?.addEventListener("keydown", (event) => {
 if (slashPalette?.handleKeydown(event)) return;
 if (event.key !== "Enter" || event.shiftKey || event.altKey || event.isComposing) return;
 event.preventDefault();
 composer?.requestSubmit();
 });
 input?.addEventListener("input", resizeComposer);
 composedEl("stop")?.addEventListener("click", () => runStop().catch((error) => trace(t("pane.stopFailed"), error.message)));
 composedEl("force-stop")?.addEventListener("click", () => runForceStop().catch((error) => trace(t("pane.forceStopFailed"), error.message)));
 chat?.addEventListener("click", (event) => {
 if (event.target.closest('[data-pane-field="load-more-messages"], #load-more-messages')) loadOlderMessages().catch((error) => trace(t("pane.messagesLoadFailed"), error.message));
 });
 chat?.addEventListener("scroll", () => {
 if (chat.scrollTop <=24 && messagesBefore !== null && !messageLoadPending) loadOlderMessages().catch((error) => trace(t("pane.messagesLoadFailed"), error.message));
 });
 composedEl("scroll-to-bottom")?.addEventListener("click", () => chatView.followLatest());
 }

 function refreshAgentSelector() { renderAgentSelector(currentAgents); }

 function localeChanged() {
 steerHintText = t("runtime.steering");
 if (runActive) setSteerStatus(steerHintText);
 renderAgentSelector(currentAgents);
 composerScope?.refresh();
 slashPalette?.localeChanged?.();
 loadGraphEditInfo();
 }

 function hasUnsavedDraft() {
 const input = composedEl("message");
 return Boolean(String(input?.value || "").trim()) || Boolean(imageComposer?.hasDraft?.()) || Boolean(fileComposer?.hasDraft?.());
 }
 function destroy() {
 if (destroyed) return;
 destroyed = true;
 if (agentRenderFrame !== null) cancelAnimationFrame(agentRenderFrame);
 // Cancel in-flight session/history/context work before closing transports.
 switchTicket +=1;
 historyGeneration +=1;
 contextOrderTicket +=1;
 runActive = false;
 runStreamController?.destroy?.();
 streamController?.clear?.();
 traceStreamReader?.reset?.();
 imageComposer?.setSession?.(null);
 fileComposer?.destroy?.();
 composerAdd?.destroy?.();
 composerAdd?.close?.();
 slashPalette?.close?.();
 composerScope?.close?.(); composerScope?.destroy?.();
 clearTimeout(steerStatusTimer);
 composedEl("run-guidance")?.remove?.();
 }

 return {
 init,
 destroy,
 localeChanged,
 refreshAgentSelector,
 updatePaneIndicators,
 filterAgentNavigation,
 agentStateView,
 getSessionId: () => sessionId,
 getSelectedAgent: () => selectedAgent,
 getCurrentAgents: () => currentAgents,
 getCurrentRunGraph: () => currentRunGraph,
 getTraceEvents: () => traceEvents,
 isActive: isActivePane,
 hasSelectedSession,
 getConnectorId: () => connectorId,
 setConnectorId: (value) => { connectorId = value || ""; },
 isSwitchingSession: () => sessionSwitching,
 getCurrentProfile: () => currentProfile,
 setCurrentProfile: (profile) => { currentProfile = profile || null; },
 refreshComposer: () => { composerScope?.refresh(); },
 loadWorkspaces,
 switchSession,
 selectAgent,
 loadAgents,
 loadHistory,
 loadOlderMessages,
 start,
 finish,
 restoreRunState,
 refreshActiveInspector,
 loadPlan,
 loadTrace,
 loadUsage,
 loadInspectorAgents,
 loadGraphEditInfo,
 loadContextOrder,
 setStatus,
 hasUnsavedDraft,
 };
}
