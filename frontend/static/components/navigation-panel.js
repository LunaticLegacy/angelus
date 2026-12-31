/** Shared temporary navigation panel shown beside the collapsed sidebar rail.
 *
 * Pinned, Project, Session and Agent entries are views over the canonical
 * workspace snapshot; opening, switching or closing a view never changes the
 * persisted sidebar collapse state.
 */
import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js?v=dom-selectors-1";
import { agentIdentity } from "./agent-identity.js?v=agent-semantics-1";
import { hydrateIcons } from "../ui/icons.js?v=icon-9";
import { UNASSIGNED_GROUP, groupKeyForSession } from "../state/workspace-model.js?v=projects-3";

const VIEWS = new Set(["pinned", "projects", "sessions", "agent"]);

function viewTitle(view) {
 return ({
 pinned: t("nav.pinned"),
 projects: t("nav.projects"),
 sessions: t("navRail.sessions"),
 agent: t("navRail.agent"),
 })[view] || "";
}

function searchPlaceholder(view) {
 return ({
 pinned: t("navPanel.searchPinned"),
 projects: t("navPanel.searchProjects"),
 sessions: t("navPanel.searchSessions"),
 agent: t("agentNav.search"),
 })[view] || "";
}

function emptyMarkup(message) {
 return `<p class="navigation-panel-empty" role="status">${escapeHtml(message)}</p>`;
}

function localized(key, fallback) {
 const value = t(key);
 return value === key ? fallback : value;
}

export function createNavigationPanel({
 root,
 backdrop,
 getSnapshot,
 onSelectSession,
 onSplitSession,
 onSplitAgent,
 onFocusPane,
 onSelectProject,
 onSelectAgent,
 onNewSession,
 onNewProject,
 onOpenHub,
 onOpenSettings,
 onToggleTheme,
}) {
 if (!root || !backdrop) return null;

 const state = {
 view: null,
 trigger: null,
 queries: {},
 scroll: {},
 sessionScope: "current",
 subagentScroll:0,
 };

 function railButtons() {
 return [...document.querySelectorAll("[data-rail-view]")];
 }

 function groupName(snapshot, groupId) {
 if (groupId === UNASSIGNED_GROUP) return t("nav.unassigned");
 return (snapshot.projects || []).find((project) => project.id === groupId)?.name || groupId;
 }

 function projectGroups(snapshot) {
 const projects = Array.isArray(snapshot.projects) ? snapshot.projects : [];
 const sessions = Array.isArray(snapshot.sessions) ? snapshot.sessions : [];
 const groups = projects.map((project) => ({
 id: project.id,
 name: project.name,
 archived: Boolean(project.archived_at),
 kind: "project",
 }));
 const known = new Set(groups.map((group) => group.id));
 for (const session of sessions) {
 const key = groupKeyForSession(session);
 if (known.has(key)) continue;
 groups.push({
 id: key,
 name: key === UNASSIGNED_GROUP ? t("nav.unassigned") : key,
 archived: false,
 kind: key === UNASSIGNED_GROUP ? "unassigned" : "project",
 });
 known.add(key);
 }
 return groups;
 }

 function optionMarkup({ type, id, name, meta, active, search = "", icon = "" }) {
 const activeMarkup = active ? ' aria-current="true"' : "";
 const iconMarkup = icon ? `<i class="navigation-option-icon ${escapeHtml(icon)}" aria-hidden="true"></i>` : "";
 const option = `<button class="navigation-option ${active ? "active" : ""}" type="button" data-panel-pick="${escapeHtml(type)}" data-target-id="${escapeHtml(id)}" data-search-text="${escapeHtml(search || `${name} ${id} ${meta}`)}"${activeMarkup}>${iconMarkup}<span class="navigation-option-main"><strong>${escapeHtml(name)}</strong><small>${escapeHtml(meta)}</small></span></button>`;
 if (type !== "session") return option;
 return `<div class="navigation-panel-option-row">${option}<button class="navigation-option-split" type="button" data-panel-split="${escapeHtml(id)}" data-icon="split" title=t("pane.openRight") aria-label=t("pane.openRight")></button></div>`;
 }

 function pinnedMarkup(snapshot, query) {
 const pins = Array.isArray(snapshot.pins) ? snapshot.pins : [];
 if (!pins.length) return emptyMarkup(t("navPanel.emptyPinned"));
 const sessions = new Map((snapshot.sessions || []).map((session) => [session.id, session]));
 const projects = new Map((snapshot.projects || []).map((project) => [project.id, project]));
 const entries = [];
 for (const pin of pins) {
 if (pin.target_type === "project") {
 const project = projects.get(pin.target_id);
 if (!project) continue;
 entries.push({
 type: "project",
 id: project.id,
 name: project.name,
 meta: t("nav.projectMeta"),
 active: project.id === snapshot.activeGroupId,
 search: `${project.name} ${project.id} ${t("nav.projectMeta")}`,
 });
 } else if (pin.target_type === "session") {
 const session = sessions.get(pin.target_id);
 if (!session) continue;
 const meta = groupName(snapshot, groupKeyForSession(session));
 entries.push({
 type: "session",
 id: session.id,
 name: session.name,
 meta,
 active: session.id === snapshot.selectedSessionId,
 search: `${session.name} ${session.id} ${meta}`,
 });
 }
 }
 const filtered = query
 ? entries.filter((entry) => entry.search.toLocaleLowerCase().includes(query))
 : entries;
 if (!filtered.length) return emptyMarkup(t("navPanel.noMatches"));
 return `<div class="navigation-panel-list">${filtered.map(optionMarkup).join("")}</div>`;
 }

 function projectsMarkup(snapshot, query) {
 const groups = projectGroups(snapshot);
 const sessions = snapshot.sessions || [];
 const newButton = `<button class="navigation-panel-action" type="button" data-panel-new-project data-icon="plus">${escapeHtml(t("navPanel.newProject"))}</button>`;
 const entries = groups.map((group) => {
 const count = sessions.filter((session) => groupKeyForSession(session) === group.id).length;
 return {
 type: "project",
 id: group.id,
 name: group.name,
 meta: group.archived ? t("nav.archived") : t("navPanel.sessionCount", { count }),
 active: group.id === snapshot.activeGroupId,
 search: `${group.name} ${group.id}`,
 };
 });
 const filtered = query
 ? entries.filter((entry) => entry.search.toLocaleLowerCase().includes(query))
 : entries;
 const body = !groups.length
 ? emptyMarkup(t("navPanel.emptyProjects"))
 : (!filtered.length ? emptyMarkup(t("navPanel.noMatches")) : `<div class="navigation-panel-list">${filtered.map(optionMarkup).join("")}</div>`);
 return `${newButton}${body}`;
 }

 function sessionsMarkup(snapshot, query) {
 const sessions = Array.isArray(snapshot.sessions) ? snapshot.sessions : [];
 if (!sessions.length) return emptyMarkup(t("navPanel.emptySessions"));
 const currentGroup = snapshot.activeGroupId ?? UNASSIGNED_GROUP;
 const matches = (session, groupId) => {
 if (!query) return true;
 const text = `${session.name || ""} ${session.id || ""} ${groupName(snapshot, groupId)}`.toLocaleLowerCase();
 return text.includes(query);
 };
 if (state.sessionScope !== "all") {
 const groupId = currentGroup;
 const scoped = sessions.filter((session) => groupKeyForSession(session) === groupId);
 const visible = scoped.filter((session) => matches(session, groupId));
 if (!scoped.length) return emptyMarkup(t("navPanel.emptySessions"));
 if (!visible.length) return emptyMarkup(t("navPanel.noMatches"));
 const options = visible.map((session) => optionMarkup({
 type: "session",
 id: session.id,
 name: session.name,
 meta: groupName(snapshot, groupId),
 active: session.id === snapshot.selectedSessionId,
 search: `${session.name} ${session.id} ${groupName(snapshot, groupId)}`,
 })).join("");
 return `<div class="navigation-panel-section-title">${escapeHtml(groupName(snapshot, groupId))}</div><div class="navigation-panel-list">${options}</div>`;
 }
 const groups = projectGroups(snapshot)
 .map((group) => {
 const visible = sessions
 .filter((session) => groupKeyForSession(session) === group.id)
 .filter((session) => matches(session, group.id));
 return { group, visible };
 })
 .filter(({ visible }) => visible.length);
 if (!groups.length) return emptyMarkup(t("navPanel.noMatches"));
 return groups.map(({ group, visible }) => `<section class="navigation-panel-group"><h3>${escapeHtml(group.name)}</h3><div class="navigation-panel-list">${visible.map((session) => optionMarkup({
 type: "session",
 id: session.id,
 name: session.name,
 meta: group.name,
 active: session.id === snapshot.selectedSessionId,
 search: `${session.name} ${session.id} ${group.name}`,
 })).join("")}</div></section>`).join("");
 }

 function agentMarkup(snapshot, query) {
 if (!snapshot.currentSessionId) return emptyMarkup(t("navRail.agentDisabled"));
 const agents = Array.isArray(snapshot.agents) ? snapshot.agents.filter(Boolean) : [];
 const byId = new Map(agents.map((agent) => [agent.id, agent]));
 const allAgent = byId.get("all") || { id: "all", name: t("agentNav.all"), kind: "filter" };
 const coordinator = byId.get("coordinator") || { id: "coordinator", name: "Coordinator", kind: "coordinator" };
 const others = agents.filter((agent) => !["all", "coordinator"].includes(agent.id));
 const edges = snapshot.graphEdges || [];
 const roleOf = (agent) => (typeof snapshot.agentRole === "function"
 ? snapshot.agentRole(agent)
 : agentIdentity(agent, edges).role);
 const matches = (agent) => {
 if (!query) return true;
 if (["all", "coordinator"].includes(agent.id)) return true;
 return `${agent.id || ""} ${agent.name || ""}`.toLocaleLowerCase().includes(query);
 };
 const workers = others.filter((agent) => roleOf(agent) !== "subagent").filter(matches);
 const subagents = others.filter((agent) => roleOf(agent) === "subagent").filter(matches);
 const option = (agent) => {
 const view = typeof snapshot.agentState === "function" ? snapshot.agentState(agent.id) : {};
 const ui = view?.ui || "";
 const message = view?.message || "";
 const selected = agent.id === snapshot.selectedAgent;
 const peer = (snapshot.paneViews || []).find((view) => !view.active && view.sessionId === snapshot.currentSessionId && view.agentId === agent.id);
 const marker = peer ? `<button class="pane-peer-marker" type="button" data-panel-focus-pane="${escapeHtml(peer.id)}" title="${escapeHtml(t("pane.focusOther"))}" aria-label="${escapeHtml(t("pane.focusOther"))}">${escapeHtml(t(selected ? "pane.bothViews" : "pane.otherView"))}</button>` : "";
 return `<div class="navigation-panel-option-row ${peer ? "other-pane-view" : ""}"><button class="navigation-option navigation-agent-option ${selected ? "active" : ""}" type="button" data-panel-pick="agent" data-target-id="${escapeHtml(agent.id)}" aria-current="${selected ? "true" : "false"}"><i class="navigation-agent-state ${escapeHtml(ui)}" title="${escapeHtml(message)}" aria-hidden="true"></i><span class="navigation-option-main"><strong>${escapeHtml(agent.name || agent.id)}</strong>${agent.id !== "all" ? `<small>${escapeHtml(agent.id)}</small>` : ""}</span></button>${marker}<button class="navigation-agent-split" type="button" data-panel-agent-split="${escapeHtml(agent.id)}" ${window.matchMedia("(max-width:1020px)").matches ? "disabled" : ""} title="${escapeHtml(t(window.matchMedia("(max-width:1020px)").matches ? "pane.splitUnavailable" : "pane.openAgentRight"))}" aria-label="${escapeHtml(t("pane.openAgentRight") + ": " + (agent.name || agent.id))}"><span aria-hidden="true">◫</span></button></div>`;
 };
 const fixed = [allAgent, coordinator];
 const workflow = workers.length
 ? `<section class="navigation-agent-group"><h3>${escapeHtml(t("agentNav.workflow"))}</h3><div class="navigation-panel-list">${workers.map(option).join("")}</div></section>`
 : "";
 const subagent = subagents.length
 ? `<section class="navigation-agent-group"><h3>${escapeHtml(t("agentIdentity.subagent"))} · <span data-agent-count>${subagents.length}</span></h3><div class="navigation-subagent-list" tabindex="0" role="region" aria-label="${escapeHtml(t("agentNav.subagents"))}"><div class="navigation-panel-list">${subagents.map(option).join("")}</div></div></section>`
 : "";
 const noMatches = query && !workers.length && !subagents.length
 ? `<p class="navigation-panel-empty" role="status">${escapeHtml(t("agentNav.noMatches"))}</p>`
 : "";
 return `<div class="navigation-agent-fixed"><div class="navigation-panel-list">${fixed.map(option).join("")}</div></div>${workflow}${subagent}${noMatches}`;
 }

 function syncRail(snapshot = getSnapshot() || {}) {
 railButtons().forEach((button) => {
 if (button.dataset.railView === "agent") {
 const hasSession = Boolean(snapshot.currentSessionId);
 button.disabled = !hasSession;
 const label = hasSession
 ? localized("navRail.agent", t("agentNav.navigation"))
 : localized("navRail.agentDisabled", t("navRail.agentDisabled"));
 button.title = label;
 button.setAttribute("aria-label", label);
 if (hasSession) delete button.dataset.disabledReason;
 else button.dataset.disabledReason = label;
 }
 const active = state.view === button.dataset.railView;
 button.classList.toggle("active", active);
 button.setAttribute("aria-expanded", String(active));
 });
 }

 function saveScroll() {
 if (!state.view) return;
 const body = root.querySelector("[data-panel-body]");
 if (body) state.scroll[state.view] = body.scrollTop;
 const subagentList = root.querySelector(".navigation-subagent-list");
 if (subagentList) state.subagentScroll = subagentList.scrollTop;
 }

 function renderResults() {
 const view = state.view;
 if (!view) return;
 const snapshot = getSnapshot() || {};
 const body = root.querySelector("[data-panel-body]");
 if (!body) return;
 const query = (state.queries[view] || "").trim().toLocaleLowerCase();
 switch (view) {
 case "pinned":
 body.innerHTML = pinnedMarkup(snapshot, query);
 break;
 case "projects":
 body.innerHTML = projectsMarkup(snapshot, query);
 break;
 case "sessions":
 body.innerHTML = sessionsMarkup(snapshot, query);
 break;
 case "agent":
 body.innerHTML = agentMarkup(snapshot, query);
 break;
 default:
 body.innerHTML = "";
 }
 hydrateIcons(body);
 const subagentList = body.querySelector(".navigation-subagent-list");
 if (subagentList) {
 subagentList.scrollTop = state.subagentScroll ||0;
 subagentList.addEventListener("scroll", () => {
 state.subagentScroll = subagentList.scrollTop;
 });
 }
 body.scrollTop = state.scroll[view] ||0;
 syncRail(snapshot);
 }

 function renderShell() {
 const view = state.view;
 if (!view) return;
 const scope = view === "sessions"
 ? `<div class="navigation-panel-scope" role="group" aria-label="${escapeHtml(t("navPanel.scopeLabel"))}">
 <button type="button" data-session-scope="current" aria-pressed="${state.sessionScope === "current"}">${escapeHtml(t("navPanel.scopeCurrent"))}</button>
 <button type="button" data-session-scope="all" aria-pressed="${state.sessionScope === "all"}">${escapeHtml(t("navPanel.scopeAll"))}</button>
 </div>`
 : "";
 root.dataset.view = view;
 root.innerHTML = `<header class="navigation-panel-header">
 <div><h2 id="navigation-panel-title">${escapeHtml(viewTitle(view))}</h2></div>
 <button class="navigation-panel-close" type="button" data-panel-close data-icon="close" title="${escapeHtml(t("navPanel.close"))}" aria-label="${escapeHtml(t("navPanel.close"))}"></button>
 </header>
 <div class="navigation-panel-controls">
 <label class="navigation-panel-search"><span class="sr-only">${escapeHtml(t("navPanel.searchLabel"))}</span><input type="search" data-panel-search autocomplete="off" placeholder="${escapeHtml(searchPlaceholder(view))}" aria-label="${escapeHtml(searchPlaceholder(view))}" /></label>
 ${scope}
 </div>
 <div class="navigation-panel-body" data-panel-body></div>`;
 const input = root.querySelector("[data-panel-search]");
 if (input) input.value = state.queries[view] || "";
 const body = root.querySelector("[data-panel-body]");
 body?.addEventListener("scroll", () => {
 if (state.view) state.scroll[state.view] = body.scrollTop;
 });
 hydrateIcons(root);
 renderResults();
 }

 function open(view, trigger) {
 if (!VIEWS.has(view)) return;
 const snapshot = getSnapshot() || {};
 if (view === "agent" && !snapshot.currentSessionId) {
 syncRail(snapshot);
 return;
 }
 saveScroll();
 state.view = view;
 state.trigger = trigger || state.trigger;
 root.hidden = false;
 backdrop.hidden = false;
 document.body.classList.add("navigation-panel-open");
 renderShell();
 const input = root.querySelector("[data-panel-search]");
 if (input) {
 input.focus({ preventScroll: true });
 try {
 const length = input.value.length;
 input.setSelectionRange(length, length);
 } catch { /* search inputs support selection in browsers */ }
 } else {
 root.querySelector("[data-panel-close]")?.focus({ preventScroll: true });
 }
 syncRail(snapshot);
 }

 function close({ restoreFocus = true } = {}) {
 if (!state.view) return;
 saveScroll();
 const trigger = state.trigger;
 state.view = null;
 state.trigger = null;
 root.hidden = true;
 backdrop.hidden = true;
 root.innerHTML = "";
 delete root.dataset.view;
 document.body.classList.remove("navigation-panel-open");
 syncRail();
 if (restoreFocus) {
 const fallback = trigger && trigger.isConnected && !trigger.disabled
 ? trigger
 : (document.getElementById("toggle-sidebar") || railButtons()[0]);
 fallback?.focus?.({ preventScroll: true });
 }
 }

 function refresh() {
 const snapshot = getSnapshot() || {};
 if (state.view === "agent" && !snapshot.currentSessionId) {
 close({ restoreFocus: false });
 return;
 }
 syncRail(snapshot);
 if (state.view) renderResults();
 }

 function localeChanged() {
 const active = root.contains(document.activeElement) ? document.activeElement : null;
 const wasSearch = Boolean(active?.matches?.("[data-panel-search]"));
 const view = state.view;
 if (!view) {
 syncRail();
 return;
 }
 saveScroll();
 renderShell();
 if (wasSearch) root.querySelector("[data-panel-search]")?.focus({ preventScroll: true });
 }

 document.querySelectorAll("[data-rail-view]").forEach((button) => {
 button.addEventListener("click", () => {
 if (button.disabled) return;
 const view = button.dataset.railView;
 if (state.view === view) {
 close({ restoreFocus: true });
 return;
 }
 open(view, button);
 });
 });

 document.querySelectorAll("[data-rail-action]").forEach((button) => {
 button.addEventListener("click", () => {
 const action = button.dataset.railAction;
 if (action === "theme") {
 onToggleTheme?.();
 return;
 }
 close({ restoreFocus: false });
 if (action === "new-session") onNewSession?.();
 else if (action === "hub") onOpenHub?.();
 else if (action === "settings") onOpenSettings?.();
 });
 });

 backdrop.addEventListener("click", () => close({ restoreFocus: true }));

 root.addEventListener("click", (event) => {
 const target = event.target.closest?.("[data-panel-close], [data-panel-new-project], [data-session-scope], [data-panel-pick], [data-panel-split], [data-panel-agent-split], [data-panel-focus-pane]");
 if (!target) return;
 if (target.matches("[data-panel-close]")) {
 close({ restoreFocus: true });
 return;
 }
 if (target.matches("[data-panel-focus-pane]")) {
 const paneId = target.dataset.panelFocusPane;
 close({ restoreFocus: false });
 onFocusPane?.(paneId);
 return;
 }
 if (target.matches("[data-panel-agent-split]")) {
 if (target.disabled) return;
 const snapshot = getSnapshot();
 const agentId = target.dataset.panelAgentSplit;
 close({ restoreFocus: false });
 onSplitAgent?.(snapshot.currentSessionId, agentId);
 return;
 }
 if (target.matches("[data-panel-split]")) {
 const splitId = target.dataset.panelSplit;
 close({ restoreFocus: false });
 if (splitId) onSplitSession?.(splitId);
 return;
 }
 if (target.matches("[data-panel-new-project]")) {
 close({ restoreFocus: false });
 onNewProject?.();
 return;
 }
 if (target.matches("[data-session-scope]")) {
 state.sessionScope = target.dataset.sessionScope === "all" ? "all" : "current";
 root.querySelectorAll("[data-session-scope]").forEach((button) => {
 button.setAttribute("aria-pressed", String(button.dataset.sessionScope === state.sessionScope));
 });
 renderResults();
 return;
 }
 const option = target;
 const type = option.dataset.panelPick;
 const id = option.dataset.targetId;
 if (!type || !id) return;
 close({ restoreFocus: true });
 if (type === "project") onSelectProject?.(id);
 else if (type === "session") onSelectSession?.(id);
 else if (type === "agent") onSelectAgent?.(id);
 });

 root.addEventListener("input", (event) => {
 const input = event.target.closest?.("[data-panel-search]");
 if (!input || !state.view) return;
 state.queries[state.view] = input.value;
 renderResults();
 });

 // Esc belongs to the topmost surface: open dialogs keep their native
 // cancellation, the temporary panel closes before the Inspector listener.
 window.addEventListener("keydown", (event) => {
 if (event.key !== "Escape" || !state.view) return;
 if (document.querySelector("dialog[open]")) return;
 event.preventDefault();
 event.stopImmediatePropagation();
 close({ restoreFocus: true });
 }, { capture: true });

 // Any other floating window takes focus and closes this panel first.
 const observer = new MutationObserver(() => {
 if (!state.view) return;
 if (document.querySelector("dialog[open]") || !document.body.classList.contains("sidebar-collapsed")) {
 close({ restoreFocus: false });
 }
 });
 observer.observe(document.body, {
 subtree: true,
 childList: true,
 attributes: true,
 attributeFilter: ["open", "class"],
 });

 syncRail();
 return {
 open,
 close,
 refresh,
 localeChanged,
 isOpen: () => Boolean(state.view),
 getView: () => state.view,
 };
}
