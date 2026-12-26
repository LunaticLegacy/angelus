/** Plugin lifecycle/settings console and managed-MCP console.
 *
 * This factory owns the plugin and MCP settings state that used to live in
 * app.js. It renders the settings dialog from the shared locale dictionaries,
 * and reaches the backend only through runtime/* (plus the plugin asset loader)
 * so the composition root can stay a coordinator.
 */
import { $, escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { t } from "../i18n.js";
import { createPluginController } from "./plugin-controller.js";
import { createMcpController } from "./mcp-controller.js?v=mcp-agent-targets-1";
import { loadPlugins, unloadPlugin } from "../plugins.js?v=plugin-tab-7";
import { connectMcpOauth, disconnectMcpOauth } from "../runtime/mcp-api.js";

export function createPluginMcpSettings({ getActivePane, shell = {} } = {}) {
 const lookup = (id) => (shell.element ? shell.element(id) : $(id));
 const value = (id) => lookup(id)?.value?.trim() ?? "";
 const activePane = () => getActivePane?.() || null;
 const hasSelectedSession = () => {
 const pane = activePane();
 return Boolean(pane?.hasSelectedSession ? pane.hasSelectedSession() : pane?.getSessionId?.());
 };
 const consoleRoot = (kind) => document.querySelector(`[data-console="${kind}"]`);

 let pluginStatuses = [];
 let selectedPluginKey = "";
 let pluginQuery = "";
 let pluginDetailTicket = 0;
 let detailPluginKey = "";
 let mcpServersState = [];
 let mcpBindingsState = [];
 let mcpAgentsState = [];
 let mcpSessionId = null;
 let selectedMcpServerId = "";
 let mcpQuery = "";
 let mcpLoadTicket = 0;
 let mcpTab = "connection";
 let pluginTab = "settings";
 let mcpSaving = false;
 let initialized = false;

 const pluginController = createPluginController({
 getStatuses: () => pluginStatuses,
 setStatuses: (next) => { pluginStatuses = next; },
 getSelectedKey: () => selectedPluginKey,
 setSelectedKey: (next) => { selectedPluginKey = next; },
 keyForPlugin: pluginKey,
 labelPermission: pluginPermissionLabel,
 confirm: confirmPluginLifecycle,
 loadPluginAssets: () => loadPlugins(),
 unloadPluginAsset: (name) => unloadPlugin(name),
 });

 const mcpController = createMcpController({
 getSessionId: () => mcpSessionId || "",
 hasSession: () => Boolean(mcpSessionId),
 });

 /** Capture the Session once when the MCP settings section is opened. */
 function captureMcpSession() {
 const pane = activePane();
 const sessionId = hasSelectedSession() ? pane?.getSessionId?.() : null;
 mcpSessionId = sessionId ? String(sessionId) : null;
 return mcpSessionId;
 }

 function setMobileView(kind, view) {
 consoleRoot(kind)?.setAttribute("data-mobile-view", view);
 }

 /** Tabs preserve their mounted form fields; switching never resets a draft. */
 function selectSubtab(kind, tab) {
 const root = consoleRoot(kind);
 if (!root) return;
 const attribute = kind === "mcp" ? "data-mcp-tab" : "data-plugin-tab";
 const panel = kind === "mcp" ? "data-integration-panel" : "data-plugin-panel";
 const buttons = [...root.querySelectorAll(`[${attribute}]`)];
 if (!buttons.length) return;
 const active = buttons.some((button) => button.getAttribute(attribute) === tab) ? tab : buttons[0].getAttribute(attribute);
 if (kind === "mcp") mcpTab = active; else pluginTab = active;
 buttons.forEach((button) => {
 const selected = button.getAttribute(attribute) === active;
 button.setAttribute("aria-selected", String(selected));
 button.tabIndex = selected ? 0 : -1;
 });
 root.querySelectorAll(`[${panel}]`).forEach((element) => { element.hidden = element.getAttribute(panel) !== active; });
 }

 function subtabInfo(element) {
 if (element.hasAttribute("data-mcp-tab")) return { kind: "mcp", tab: element.getAttribute("data-mcp-tab") };
 if (element.hasAttribute("data-plugin-tab")) return { kind: "plugins", tab: element.getAttribute("data-plugin-tab") };
 return null;
 }

 function setPluginFeedback(text = "", state = "", { detail = false } = {}) {
 const target = (detail && lookup("plugin-detail-feedback")) || lookup("plugin-settings-feedback");
 if (!target) return;
 target.textContent = text;
 target.className = state ? `plugin-settings-feedback integration-feedback ${state}` : "plugin-settings-feedback integration-feedback";
 }

 function pluginStateLabel(state) {
 const keys = {
 active: "integrations.stateActive",
 discovered: "integrations.stateDiscovered",
 blocked: "integrations.stateBlocked",
 error: "integrations.stateError",
 inactive: "integrations.stateInactive",
 };
 return t(keys[state] || "integrations.stateUnknown");
 }

 function visiblePluginStatuses() {
 const query = pluginQuery.trim().toLowerCase();
 if (!query) return pluginStatuses;
 return pluginStatuses.filter((plugin) => [
 plugin.name, plugin.display_name, plugin.id, pluginKey(plugin), pluginStateLabel(plugin.state), plugin.kind, plugin.version,
 ].filter(Boolean).join(" ").toLowerCase().includes(query));
 }

 function pluginSettingsRegistration(name) {
 const bridge = globalThis.window?.Angelus ?? globalThis.Angelus;
 return bridge?.getRegisteredSettings?.().find((item) => item?.plugin === name) || null;
 }

 function pluginKey(plugin) { return plugin.id || plugin.name || ""; }

 function renderPluginStatusList({ reloadDetail = true } = {}) {
 const list = lookup("plugin-status-list");
 if (!list) return Promise.resolve();
 const detail = lookup("plugin-settings-detail");
 const count = lookup("plugin-status-count");
 const visible = visiblePluginStatuses();
 if (count) count.textContent = String(visible.length);
 if (!pluginStatuses.length) {
 detailPluginKey = "";
 list.innerHTML = `<div class="settings-empty-state"><span class="empty-glyph">✦</span><strong>${escapeHtml(t("integrations.noPluginsTitle"))}</strong><p>${escapeHtml(t("integrations.noPluginsHint"))}</p></div>`;
 if (detail) detail.innerHTML = `<div class="settings-empty-state"><strong>${escapeHtml(t("integrations.noPluginsDetailTitle"))}</strong><p>${escapeHtml(t("integrations.noPluginsDetailHint"))}</p></div>`;
 return Promise.resolve();
 }
 if (!visible.length) {
 pluginDetailTicket += 1;
 detailPluginKey = "";
 list.innerHTML = `<div class="settings-empty-state"><strong>${escapeHtml(t("integrations.noPluginMatchTitle"))}</strong><p>${escapeHtml(t("integrations.noPluginMatchHint"))}</p></div>`;
 if (detail) detail.innerHTML = `<div class="settings-empty-state"><strong>${escapeHtml(t("integrations.noPluginSelectedTitle"))}</strong><p>${escapeHtml(t("integrations.noPluginSelectedHint"))}</p></div>`;
 return Promise.resolve();
 }
 const previousKey = selectedPluginKey;
 if (!visible.some((item) => pluginKey(item) === selectedPluginKey)) selectedPluginKey = pluginKey(visible[0]);
 list.innerHTML = visible.map((plugin) => {
 const key = pluginKey(plugin);
 const selected = key === selectedPluginKey;
 const detailLine = plugin.id ? pluginStateLabel(plugin.state) : t("integrations.notAdded");
 return `<button type="button" class="plugin-status-card ${selected ? "selected" : ""}" data-plugin-key="${escapeHtml(key)}" aria-pressed="${selected}"><i class="plugin-status-dot ${escapeHtml(plugin.state || "")}"></i><span><strong>${escapeHtml(plugin.display_name || plugin.name || t("integrations.unnamedPlugin"))}</strong><small>${escapeHtml(detailLine)}</small></span></button>`;
 }).join("");
 list.querySelectorAll("[data-plugin-key]").forEach((button) => button.addEventListener("click", () => selectPluginSettings(button.dataset.pluginKey, { reveal: true })));
 const selectionChanged = selectedPluginKey !== previousKey;
 if (selectedPluginKey && (reloadDetail || selectionChanged || detailPluginKey !== selectedPluginKey)) return selectPluginSettings(selectedPluginKey);
 return Promise.resolve();
 }

 async function loadPluginStatuses() {
 await pluginController.loadStatuses();
 await renderPluginStatusList();
 setPluginFeedback();
 }

 function pluginPermissionLabel(permission) {
 return typeof permission === "object" && permission ? `${permission.action}:${permission.scope}` : String(permission);
 }

 function pluginPermissionList(permissions) {
 return permissions.map(pluginPermissionLabel).join(t("integrations.permissionSeparator"));
 }

 function pluginPermissionsNote(plugin) {
 const requested = Array.isArray(plugin.permissions_requested) ? plugin.permissions_requested : [];
 const granted = Array.isArray(plugin.permissions_granted) ? plugin.permissions_granted : [];
 if (!requested.length) return t("integrations.permissionsNone");
 const grantedKeys = new Set(granted.map(pluginPermissionLabel));
 const missing = requested.filter((item) => !grantedKeys.has(pluginPermissionLabel(item)));
 return missing.length
 ? t("integrations.permissionsMissing", { permissions: pluginPermissionList(missing) })
 : t("integrations.permissionsGranted", { permissions: pluginPermissionList(requested) });
 }

 function pluginLifecycleControls(plugin) {
 if (plugin.state === "error") return "";
 const action = !plugin.id ? "register" : plugin.state === "active" && plugin.enabled ? "unload" : "load";
 const key = action === "register" ? "integrations.addPlugin" : action === "load" ? "integrations.loadPlugin" : "integrations.stopPlugin";
 return `<button type="button" class="plugin-lifecycle-button ${action}" data-plugin-action="${action}">${escapeHtml(t(key))}</button>`;
 }

 function bindPluginLifecycleControls(plugin) {
 const button = lookup("plugin-settings-detail")?.querySelector("[data-plugin-action]");
 if (button) button.addEventListener("click", () => changePluginLifecycle(plugin, button.dataset.pluginAction));
 }

 function pluginThemeControls(plugin) {
 const themes = Array.isArray(plugin.themes) ? plugin.themes : [];
 if (plugin.kind !== "theme_pack" || !themes.length) return "";
 const selected = localStorage.getItem("angelusPluginTheme") || "";
 return `<div class="plugin-theme-controls"><label>${escapeHtml(t("integrations.themeLabel"))}<select id="plugin-theme-choice">${themes.map((theme) => {
 const key = `plugin:${plugin.name}:${theme.id}`;
 return `<option value="${escapeHtml(theme.id)}" ${key === selected ? "selected" : ""}>${escapeHtml(theme.title)} · ${escapeHtml(theme.mode)}</option>`;
 }).join("")}</select></label><button id="apply-plugin-theme" type="button">${escapeHtml(t("integrations.applyTheme"))}</button></div>`;
 }

 function renderPluginSettingsFields(schema, settings) {
 return schema.map((field) => {
 const current = settings[field.key] ?? field.default ?? "";
 const key = escapeHtml(field.key);
 const title = escapeHtml(field.title || field.key);
 const desc = field.description ? `<em>${escapeHtml(field.description)}</em>` : "";
 const placeholder = field.placeholder ? `placeholder="${escapeHtml(field.placeholder)}"` : "";
 if (field.type === "boolean") return `<label class="plugin-setting-field"><input data-plugin-setting="${key}" type="checkbox" ${current === true ? "checked" : ""} /> ${title}${desc}</label>`;
 if (Array.isArray(field.enum) && field.enum.length) return `<label class="plugin-setting-field">${title}${desc}<select data-plugin-setting="${key}">${field.enum.map((item) => `<option value="${escapeHtml(String(item))}" ${String(item) === String(current) ? "selected" : ""}>${escapeHtml(String(item))}</option>`).join("")}</select></label>`;
 if (field.type === "string" && field.format === "textarea") return `<label class="plugin-setting-field">${title}${desc}<textarea data-plugin-setting="${key}" ${placeholder}>${escapeHtml(String(current))}</textarea></label>`;
 const type = field.type === "string" ? (field.format === "uri" ? "url" : "text") : "number";
 return `<label class="plugin-setting-field">${title}${desc}<input data-plugin-setting="${key}" type="${type}" value="${escapeHtml(String(current))}" ${placeholder} ${field.minimum !== null && field.minimum !== undefined ? `min="${field.minimum}"` : ""} ${field.maximum !== null && field.maximum !== undefined ? `max="${field.maximum}"` : ""} ${field.type === "number" ? "step=\"any\"" : ""} /></label>`;
 }).join("");
 }

 function bindPluginTheme(plugin) {
 const button = lookup("apply-plugin-theme");
 const choice = lookup("plugin-theme-choice");
 if (!button || !choice) return;
 button.addEventListener("click", () => {
 const theme = (plugin.themes || []).find((item) => item.id === choice.value);
 if (!theme) return;
 const linkId = "angelus-plugin-theme";
 document.getElementById(linkId)?.remove();
 const link = document.createElement("link");
 link.id = linkId;
 link.rel = "stylesheet";
 link.href = `/plugins/${encodeURIComponent(plugin.name)}/static/${encodeURIComponent(theme.asset)}`;
 link.addEventListener("error", () => { link.remove(); setPluginFeedback(t("integrations.themeLoadFailed"), "error", { detail: true }); });
 document.head.append(link);
 document.documentElement.dataset.theme = theme.mode;
 localStorage.setItem("angelusPluginTheme", `plugin:${plugin.name}:${theme.id}`);
 setPluginFeedback(t("integrations.themeApplied", { title: theme.title }), "success", { detail: true });
 });
 }

 function renderPluginDetail(plugin, payload = {}) {
 const detail = lookup("plugin-settings-detail");
 if (!detail) return;
 const registration = pluginSettingsRegistration(plugin.name);
 const title = registration?.title || plugin.display_name || plugin.name || t("integrations.unnamedPlugin");
 const description = registration?.description || plugin.description || t("integrations.pluginLocal");
 const label = !plugin.id && plugin.state !== "error" ? t("integrations.notAdded") : pluginStateLabel(plugin.state);
 const heading = `<button class="integration-back" type="button" data-console-back="plugins">${escapeHtml(t("integrations.backPlugins"))}</button><header class="plugin-detail-heading settings-detail-heading"><div><h4>${escapeHtml(title)}</h4><p>${escapeHtml(description)}</p></div><div class="integration-heading-actions"><span class="plugin-state-badge ${escapeHtml(plugin.state || "")}">${escapeHtml(label)}</span>${pluginLifecycleControls(plugin)}</div></header>`;
 const tabs = `<div class="integration-tabs" role="tablist" aria-label="${escapeHtml(t("integrations.pluginSections"))}"><button id="plugin-tab-settings" type="button" role="tab" data-plugin-tab="settings" aria-controls="plugin-settings-panel">${escapeHtml(t("integrations.settings"))}</button><button id="plugin-tab-info" type="button" role="tab" data-plugin-tab="info" aria-controls="plugin-info-panel">${escapeHtml(t("integrations.infoPermissions"))}</button></div>`;
 const schema = Array.isArray(payload.settings_schema) ? payload.settings_schema : Object.values(payload.settings_schema || {});
 const reason = plugin.error || (!plugin.id ? t("integrations.addFirst") : t("integrations.noSettings"));
 const settings = plugin.settings_available && plugin.id && schema.length
 ? `<form id="plugin-settings-form" class="plugin-settings-editor integration-form"><div class="plugin-settings-fields integration-form-body">${renderPluginSettingsFields(schema, payload.settings || {})}</div><footer class="plugin-settings-actions integration-actions"><span class="settings-form-hint">${escapeHtml(t("integrations.nextLoad"))}</span><button class="primary" type="submit">${escapeHtml(t("integrations.saveSettings"))}</button></footer></form>`
 : `<div class="settings-empty-state"><strong>${escapeHtml(reason)}</strong></div>`;
 const permissions = (plugin.permissions_requested || []).map((permission) => `<li>${escapeHtml(pluginPermissionLabel(permission))}</li>`).join("");
 const info = `<dl class="integration-facts"><dt>${escapeHtml(t("integrations.identifier"))}</dt><dd>${escapeHtml(plugin.name || "—")}</dd><dt>${escapeHtml(t("integrations.version"))}</dt><dd>${escapeHtml(plugin.version || "—")}</dd><dt>${escapeHtml(t("integrations.location"))}</dt><dd>${escapeHtml(plugin.directory || plugin.path || plugin.source || "—")}</dd></dl><h5>${escapeHtml(t("integrations.permissions"))}</h5><p class="settings-form-hint">${escapeHtml(pluginPermissionsNote(plugin))}</p>${permissions ? `<ul class="integration-permissions">${permissions}</ul>` : ""}${plugin.error ? `<p class="integration-error">${escapeHtml(plugin.error)}</p>` : ""}`;
 detail.innerHTML = `${heading}${tabs}<section id="plugin-settings-panel" class="integration-plugin-settings" role="tabpanel" aria-labelledby="plugin-tab-settings" data-plugin-panel="settings">${pluginThemeControls(plugin)}${settings}</section><section id="plugin-info-panel" class="integration-info" role="tabpanel" aria-labelledby="plugin-tab-info" data-plugin-panel="info">${info}</section><p id="plugin-detail-feedback" class="plugin-settings-feedback integration-feedback" role="status" aria-live="polite"></p>`;
 detailPluginKey = pluginKey(plugin);
 lookup("plugin-settings-form")?.addEventListener("submit", (event) => savePluginSettings(event, plugin, schema));
 bindPluginLifecycleControls(plugin);
 bindPluginTheme(plugin);
 selectSubtab("plugins", pluginTab);
 }

 async function selectPluginSettings(key, { reveal = false } = {}) {
 if (reveal) setMobileView("plugins", "detail");
 if (key !== selectedPluginKey) pluginTab = "settings";
 selectedPluginKey = key;
 const ticket = ++pluginDetailTicket;
 const plugin = pluginStatuses.find((item) => pluginKey(item) === key);
 if (!plugin) { detailPluginKey = ""; return; }
 document.querySelectorAll(".plugin-status-card").forEach((card) => {
 const selected = card.dataset.pluginKey === key;
 card.classList.toggle("selected", selected);
 card.setAttribute("aria-pressed", String(selected));
 });
 if (!plugin.settings_available || !plugin.id) { renderPluginDetail(plugin, {}); return; }
 try {
 const payload = await pluginController.settings(plugin.id);
 if (ticket !== pluginDetailTicket) return;
 renderPluginDetail(plugin, payload);
 } catch (error) {
 if (ticket !== pluginDetailTicket) return;
 detailPluginKey = "";
 lookup("plugin-settings-detail").innerHTML = `<div class="settings-empty-state"><strong>${escapeHtml(t("integrations.detailLoadFailed"))}</strong><p>${escapeHtml(error.message)}</p></div>`;
 }
 }

 async function savePluginSettings(event, plugin, schema) {
 event?.preventDefault?.();
 const settings = {};
 for (const field of schema) {
 const input = document.querySelector(`[data-plugin-setting="${CSS.escape(field.key)}"]`);
 if (!input) continue;
 let next = field.type === "boolean" ? input.checked : input.value;
 if (field.type === "integer") next = Number.parseInt(next, 10);
 if (field.type === "number") next = Number(next);
 if ((field.type === "integer" || field.type === "number") && !Number.isFinite(next)) {
 setPluginFeedback(t("integrations.numberRequired", { field: field.title || field.key }), "error", { detail: true });
 return;
 }
 settings[field.key] = next;
 }
 try {
 await pluginController.saveSettings(plugin.id, settings);
 setPluginFeedback(t("integrations.settingsSaved", { name: plugin.name }), "success", { detail: true });
 } catch (error) {
 setPluginFeedback(t("integrations.saveFailed", { detail: error.message }), "error", { detail: true });
 }
 }

 function confirmPluginLifecycle(plugin, action, missing) {
 const registering = action === "register";
 const loading = action === "load";
 const message = registering
 ? t("integrations.confirmRegister", { name: plugin.name })
 : loading
 ? missing.length
 ? t("integrations.confirmLoadWithMissing", { name: plugin.name, permissions: missing.map((item) => `• ${pluginPermissionLabel(item)}`).join("\n") })
 : t("integrations.confirmLoad", { name: plugin.name })
 : t("integrations.confirmUnload", { name: plugin.name });
 return window.confirm(message);
 }

 async function changePluginLifecycle(plugin, action) {
 const registering = action === "register";
 const loading = action === "load";
 const verb = registering ? t("integrations.actionRegister") : loading ? t("integrations.actionLoad") : t("integrations.actionUnload");
 const button = lookup("plugin-settings-detail")?.querySelector("[data-plugin-action]");
 if (button) button.disabled = true;
 try {
 const outcome = await pluginController.changeLifecycle(plugin, action);
 if (!outcome) { if (button) button.disabled = false; return; }
 await renderPluginStatusList();
 setPluginFeedback(
 registering ? t("integrations.registerSuccess", { name: plugin.name }) : loading ? t("integrations.loadSuccess", { name: plugin.name }) : t("integrations.unloadSuccess", { name: plugin.name }),
 "success",
 { detail: true },
 );
 } catch (error) {
 setPluginFeedback(t("integrations.actionFailed", { action: verb, detail: error.message }), "error", { detail: true });
 if (button) button.disabled = false;
 }
 }

 /** Show a local outcome for managed MCP operations. */
 function setMcpFeedback(text = "", state = "") {
 const target = lookup("mcp-feedback");
 if (!target) return;
 target.textContent = text;
 target.className = state ? `plugin-settings-feedback integration-feedback ${state}` : "plugin-settings-feedback integration-feedback";
 }

 /** Parse one NAME=VALUE-per-line credential field without using raw JSON. */
 function mcpKeyValues(id) {
 const result = {};
 (lookup(id)?.value ?? "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean).forEach((line) => {
 const split = line.indexOf("=");
 if (split < 1) throw new Error(t("integrations.keyValueFormat", { id }));
 result[line.slice(0, split).trim()] = line.slice(split + 1);
 });
 return result;
 }

 /** Toggle fields whose shape depends on the selected MCP transport. */
 function updateMcpTransportFields() {
 const stdio = lookup("mcp-transport")?.value === "stdio";
 const auth = lookup("mcp-auth-type")?.value;
 document.querySelectorAll("[data-mcp-stdio]").forEach((element) => { element.hidden = !stdio; });
 document.querySelectorAll("[data-mcp-http]").forEach((element) => { element.hidden = stdio; });
 document.querySelectorAll("[data-mcp-bearer]").forEach((element) => { element.hidden = auth !== "bearer"; });
 document.querySelectorAll("[data-mcp-oauth]").forEach((element) => { element.hidden = auth !== "oauth"; });
 }

 function mcpStatusInfo(server) {
 if (server?.probe?.ok) return { label: t("integrations.connected"), state: "active" };
 if (server?.probe?.checked_at) return { label: t("integrations.connectionFailed"), state: "warning" };
 return { label: t("integrations.unverified"), state: "" };
 }

 function updateMcpEditorState(server) {
 const title = lookup("mcp-editor-title");
 const badge = lookup("mcp-editor-badge");
 if (!server) {
 if (title) title.textContent = t("integrations.newServer");
 if (badge) { badge.textContent = t("integrations.unsaved"); badge.className = "plugin-state-badge"; }
 return;
 }
 if (title) title.textContent = server.name || server.id || t("integrations.unnamedServer");
 if (badge) {
 const status = mcpStatusInfo(server);
 badge.textContent = status.label;
 badge.className = ["plugin-state-badge", status.state].filter(Boolean).join(" ");
 }
 }

 function syncMcpAvailability() {
 const hasServer = Boolean(selectedMcpServerId && lookup("mcp-server-id")?.value);
 const canBind = hasServer && Boolean(mcpSessionId);
 const connectionSave = lookup("save-mcp-server");
 if (connectionSave) connectionSave.disabled = mcpSaving;
 const bindingSave = lookup("save-mcp-binding");
 if (bindingSave) bindingSave.disabled = mcpSaving || !canBind;
 const fields = lookup("mcp-binding-fields");
 if (fields) fields.disabled = mcpSaving || !canBind;
 const { roles, agent_ids } = mcpSelectedTargets();
 const hasTargets = roles.length > 0 || agent_ids.length > 0;
 const access = lookup("mcp-binding-access");
 if (access) access.hidden = !canBind || hasTargets;
 fields?.querySelectorAll("[data-mcp-tool]").forEach((input) => {
 input.disabled = !canBind || mcpSaving || !hasTargets;
 });
 }

 function updateMcpBindingEditor(server, binding = { roles: [], tools: [] }) {
 const sessionLabel = lookup("mcp-binding-session");
 const hint = lookup("mcp-binding-hint");
 const toolsHost = lookup("mcp-tool-preview");
 const hasServer = Boolean(server?.id);
 const hasSession = Boolean(mcpSessionId);
 if (sessionLabel) sessionLabel.textContent = hasSession
 ? t("integrations.targetSession", { name: shell.workspaceController?.getSessions?.().find(item => item.id === mcpSessionId)?.name || mcpSessionId })
 : t("integrations.bindingNeedsSession");
 if (hint) hint.textContent = !hasServer
 ? t("integrations.bindingNeedsServer")
 : !hasSession
 ? t("integrations.bindingNeedsSession")
 : t("integrations.bindingReadyHint");
 const roles = binding.roles || [];
 lookup("mcp-binding-fields")?.querySelectorAll("[data-mcp-role]").forEach((input) => {
 const role = input.dataset.mcpRole;
 input.checked = hasServer && (roles.includes(role) || (role !== "coordinator" && roles.includes("worker")));
 });
 const targets = lookup("mcp-agent-targets");
 if (targets) {
 const selected = new Set(binding.agent_ids || []);
 const agents = hasSession && hasServer ? [...mcpAgentsState] : [];
 const listed = new Set(agents.map((agent) => agent.id));
 for (const id of selected) {
 if (!listed.has(id)) agents.push({ id, kind: "missing" });
 }
 const labels = { coordinator: "agentIdentity.coordinator", workflow: "agentNav.workflow", subagent: "agentIdentity.subagent", unknown: "agentIdentity.unclassified", missing: "integrations.agentUnavailable" };
 targets.innerHTML = agents.length ? agents.map(({ id, kind }) =>
 `<label><input type="checkbox" data-mcp-agent="${escapeHtml(id)}"${selected.has(id) ? " checked" : ""} /> <span>${escapeHtml(id)} <small>· ${escapeHtml(t(labels[kind] || labels.missing))}</small></span></label>`
 ).join("") : `<p class="empty">${escapeHtml(t("integrations.noAgentTargets"))}</p>`;
 targets.closest("details").open = selected.size > 0;
 }
 if (toolsHost) {
 const tools = Array.isArray(server?.capabilities?.tools) ? server.capabilities.tools : [];
 if (!hasServer) {
 toolsHost.innerHTML = `<p class="empty">${escapeHtml(t("integrations.bindingNeedsServer"))}</p>`;
 } else if (!tools.length) {
 toolsHost.innerHTML = `<p class="empty">${escapeHtml(t("integrations.noCapabilities"))}</p>`;
 } else {
 const allow = Array.isArray(binding.tools) ? binding.tools : [];
 toolsHost.innerHTML = `<strong>${escapeHtml(t("integrations.toolAllowlist"))}</strong>${tools.map((tool) => `<label><input type="checkbox" data-mcp-tool="${escapeHtml(tool)}" ${!allow.length || allow.includes(tool) ? "checked" : ""} /> ${escapeHtml(tool)}</label>`).join("")}`;
 }
 }
 syncMcpAvailability();
 }

 /** Reset the structured MCP editor for a new global server. */
 function resetMcpForm({ reveal = false } = {}) {
 if (reveal) setMobileView("mcp", "detail");
 lookup("mcp-server-form")?.reset();
 lookup("mcp-binding-form")?.reset();
 lookup("mcp-server-id").value = "";
 selectedMcpServerId = "";
 lookup("delete-mcp-server").hidden = true;
 lookup("probe-mcp-server").hidden = true;
 const bearer = lookup("mcp-bearer");
 if (bearer) bearer.placeholder = t("integrations.keepSecret");
 const oauthStatus = lookup("mcp-oauth-status");
 if (oauthStatus) oauthStatus.textContent = "";
 document.querySelectorAll("[data-mcp-server]").forEach((button) => { button.classList.remove("selected"); button.setAttribute("aria-pressed", "false"); });
 mcpTab = "connection";
 selectSubtab("mcp", "connection");
 updateMcpEditorState(null);
 updateMcpBindingEditor(null);
 updateMcpTransportFields();
 }

 /** Render one server plus this session's role and tool authorization. */
 function selectMcpServer(serverId, { reveal = false } = {}) {
 const server = mcpServersState.find((item) => item.id === serverId);
 if (!server) { resetMcpForm({ reveal }); return; }
 if (reveal) setMobileView("mcp", "detail");
 selectedMcpServerId = server.id;
 document.querySelectorAll("[data-mcp-server]").forEach((button) => {
 const selected = button.dataset.mcpServer === server.id;
 button.classList.toggle("selected", selected);
 button.setAttribute("aria-pressed", String(selected));
 });
 updateMcpEditorState(server);
 const binding = mcpBindingsState.find((item) => item.server_id === server.id) || { roles: [], tools: [] };
 lookup("mcp-server-id").value = server.id;
 lookup("mcp-name").value = server.name;
 lookup("mcp-transport").value = server.transport;
 lookup("mcp-command").value = server.command || "";
 lookup("mcp-args").value = (server.args || []).join("\n");
 lookup("mcp-cwd").value = server.cwd || "";
 lookup("mcp-url").value = server.url || "";
 lookup("mcp-headers").value = (server.headers || []).map((name) => `${name}=`).join("\n");
 lookup("mcp-env").value = (server.env || []).map((name) => `${name}=`).join("\n");
 lookup("mcp-auth-type").value = server.auth_type || "none";
 const bearer = lookup("mcp-bearer");
 if (bearer) {
 bearer.value = "";
 bearer.placeholder = server.has_bearer_token ? t("integrations.keepBearer") : t("integrations.bearerOptional");
 }
 lookup("mcp-oauth-authorize-url").value = server.oauth_authorize_url || "";
 lookup("mcp-oauth-token-url").value = server.oauth_token_url || "";
 lookup("mcp-oauth-client-id").value = server.oauth_client_id || "";
 lookup("mcp-oauth-client-secret").value = "";
 lookup("mcp-oauth-scopes").value = server.oauth_scopes || "";
 lookup("mcp-oauth-status").textContent = server.oauth_connected ? t("integrations.connected") : t("integrations.notConnected");
 lookup("delete-mcp-server").hidden = false;
 lookup("probe-mcp-server").hidden = false;
 updateMcpBindingEditor(server, binding);
 updateMcpTransportFields();
 }

 function visibleMcpServers() {
 const query = mcpQuery.trim().toLowerCase();
 if (!query) return mcpServersState;
 return mcpServersState.filter((server) => [
 server.name, server.id, server.transport, mcpStatusInfo(server).label,
 ].filter(Boolean).join(" ").toLowerCase().includes(query));
 }

 function renderMcpServerList() {
 const list = lookup("mcp-server-list");
 const count = lookup("mcp-server-count");
 const visible = visibleMcpServers();
 if (count) count.textContent = String(visible.length);
 if (!list) return;
 if (!mcpServersState.length) {
 list.innerHTML = `<div class="settings-empty-state"><span class="empty-glyph">MCP</span><strong>${escapeHtml(t("integrations.noServersTitle"))}</strong><p>${escapeHtml(t("integrations.noServersHint"))}</p></div>`;
 return;
 }
 if (!visible.length) {
 list.innerHTML = `<div class="settings-empty-state"><strong>${escapeHtml(t("integrations.noServerMatch"))}</strong><p>${escapeHtml(t("integrations.noServerMatchHint"))}</p></div>`;
 return;
 }
 list.innerHTML = visible.map((server) => {
 const selected = server.id === selectedMcpServerId;
 const status = mcpStatusInfo(server);
 const dot = status.state || "discovered";
 return `<button type="button" class="plugin-status-card ${selected ? "selected" : ""}" data-mcp-server="${escapeHtml(server.id)}" aria-pressed="${selected}"><i class="plugin-status-dot ${dot}"></i><span><strong>${escapeHtml(server.name || server.id)}</strong><small>${escapeHtml(server.transport)} · ${escapeHtml(status.label)}</small></span></button>`;
 }).join("");
 list.querySelectorAll("[data-mcp-server]").forEach((button) => button.addEventListener("click", () => selectMcpServer(button.dataset.mcpServer, { reveal: true })));
 }

 /** Load global server metadata and the captured session's authorization. */
 async function loadMcpConsole() {
 const ticket = ++mcpLoadTicket;
 const state = await mcpController.load();
 if (ticket !== mcpLoadTicket) return;
 mcpServersState = state.servers;
 mcpBindingsState = state.bindings;
 mcpAgentsState = state.agents;
 renderMcpServerList();
 const current = mcpServersState.some((server) => server.id === selectedMcpServerId) ? selectedMcpServerId : mcpServersState[0]?.id || "";
 if (current) selectMcpServer(current);
 else resetMcpForm();
 if (!mcpServersState.length) setMcpFeedback();
 }

 function mcpSelectedTargets() {
 const fields = lookup("mcp-binding-fields");
 return {
 roles: Array.from(fields?.querySelectorAll("[data-mcp-role]:checked") || [], input => input.dataset.mcpRole),
 agent_ids: Array.from(fields?.querySelectorAll("[data-mcp-agent]:checked") || [], input => input.dataset.mcpAgent),
 };
 }

 /** Build the captured Session's binding set from selected targets and tools. */
 function mcpBindingPayload(serverId) {
 const targets = mcpSelectedTargets();
 const tools = [...document.querySelectorAll("[data-mcp-tool]:checked")].map((input) => input.dataset.mcpTool);
 const bindings = mcpBindingsState.filter((item) => item.server_id !== serverId);
 if (serverId && (targets.roles.length || targets.agent_ids.length)) {
 bindings.push({ server_id: serverId, ...targets, tools });
 }
 return bindings;
 }

 function mcpConnectionPayload() {
 const id = lookup("mcp-server-id")?.value || "";
 return {
 id,
 payload: {
 name: value("mcp-name"),
 transport: value("mcp-transport"),
 command: value("mcp-command"),
 args: (lookup("mcp-args")?.value || "").split(/\r?\n/).map((item) => item.trim()).filter(Boolean),
 cwd: value("mcp-cwd"),
 url: value("mcp-url"),
 headers: mcpKeyValues("mcp-headers"),
 env: mcpKeyValues("mcp-env"),
 auth_type: value("mcp-auth-type"),
 bearer_token: lookup("mcp-bearer")?.value || "",
 oauth_authorize_url: value("mcp-oauth-authorize-url"),
 oauth_token_url: value("mcp-oauth-token-url"),
 oauth_client_id: value("mcp-oauth-client-id"),
 oauth_client_secret: lookup("mcp-oauth-client-secret")?.value || "",
 oauth_scopes: value("mcp-oauth-scopes"),
 },
 };
 }

 /** Save global connection fields only; session bindings have their own form. */
 async function saveMcpServer(event) {
 event?.preventDefault?.();
 if (mcpSaving) return;
 mcpSaving = true;
 syncMcpAvailability();
 try {
 const { id, payload } = mcpConnectionPayload();
 const server = await mcpController.save(id, payload);
 await loadMcpConsole();
 selectMcpServer(server.id);
 setMcpFeedback(t("integrations.connectionSaved", { name: server.name || server.id }), "success");
 } catch (error) {
 setMcpFeedback(t("integrations.saveFailedShort", { detail: error.message }), "error");
 } finally {
 mcpSaving = false;
 syncMcpAvailability();
 }
 }

 /** Save captured-session bindings only; connection drafts stay untouched. */
 async function saveMcpBinding(event) {
 event?.preventDefault?.();
 if (mcpSaving) return;
 const serverId = selectedMcpServerId || lookup("mcp-server-id")?.value || "";
 const server = mcpServersState.find((item) => item.id === serverId);
 const sessionId = mcpSessionId;
 if (!server) { setMcpFeedback(t("integrations.noSavedServer"), "error"); return; }
 if (!sessionId) { setMcpFeedback(t("integrations.bindingNeedsSession"), "error"); return; }
 const bindings = mcpBindingPayload(serverId);
 const binding = bindings.find((item) => item.server_id === serverId);
 const discovered = Array.isArray(server.capabilities?.tools) ? server.capabilities.tools : [];
 if (binding && discovered.length && !binding.tools.length) {
 setMcpFeedback(t("integrations.minimumTool"), "error");
 return;
 }
 mcpSaving = true;
 syncMcpAvailability();
 try {
 const result = await mcpController.saveBindings(bindings, sessionId);
 if (sessionId !== mcpSessionId) return;
 mcpBindingsState = result.bindings;
 setMcpFeedback(binding ? t("integrations.bindingSaved") : t("integrations.bindingDisabled"), "success");
 } catch (error) {
 setMcpFeedback(t("integrations.bindingSaveFailed", { detail: error.message }), "error");
 } finally {
 mcpSaving = false;
 syncMcpAvailability();
 }
 }

 /** React to a settings tab selection; app.js only shows the panel. */
 function onSettingsSection(section) {
 if (section === "mcp") captureMcpSession();
 if (shell.legacyIntegrationApisAvailable === false && (section === "plugins" || section === "mcp")) {
 const panel = document.querySelector(`[data-settings-panel="${section}"]`);
 panel?.querySelectorAll("button,input,select,textarea").forEach((control) => { control.disabled = true; });
 if (section === "plugins") setPluginFeedback(t("integrations.pluginApiUnavailable"), "error");
 else setMcpFeedback(t("integrations.mcpApiUnavailable"), "error");
 return;
 }
 if (section === "plugins") loadPluginStatuses().catch((error) => setPluginFeedback(t("integrations.loadPluginsFailed", { detail: error.message }), "error"));
 if (section === "mcp") loadMcpConsole().catch((error) => setMcpFeedback(t("integrations.loadFailed", { detail: error.message }), "error"));
 }

 function init() {
 if (initialized) return;
 initialized = true;

 document.addEventListener("click", (event) => {
 const back = event.target?.closest?.("[data-console-back]");
 if (back) { setMobileView(back.dataset.consoleBack, "list"); return; }
 const tab = event.target?.closest?.("[data-mcp-tab],[data-plugin-tab]");
 if (!tab) return;
 const info = subtabInfo(tab);
 if (info) selectSubtab(info.kind, info.tab);
 });
 document.addEventListener("keydown", (event) => {
 const tab = event.target?.closest?.("[data-mcp-tab],[data-plugin-tab]");
 if (!tab || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
 const tablist = tab.closest("[role=tablist]");
 if (!tablist) return;
 const tabs = [...tablist.querySelectorAll("[data-mcp-tab],[data-plugin-tab]")];
 const index = tabs.indexOf(tab);
 if (index < 0) return;
 let nextIndex = index;
 if (event.key === "Home") nextIndex = 0;
 else if (event.key === "End") nextIndex = tabs.length - 1;
 else nextIndex = (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
 event.preventDefault();
 tabs[nextIndex]?.focus();
 tabs[nextIndex]?.click();
 });

 lookup("plugin-search")?.addEventListener("input", (event) => {
 pluginQuery = event.target.value || "";
 renderPluginStatusList({ reloadDetail: false });
 });
 lookup("mcp-search")?.addEventListener("input", (event) => {
 mcpQuery = event.target.value || "";
 renderMcpServerList();
 });

 lookup("refresh-plugins")?.addEventListener("click", async () => {
 const button = lookup("refresh-plugins");
 if (button) button.disabled = true;
 try {
 const { summary } = await pluginController.rescan();
 await renderPluginStatusList();
 const parts = [];
 if (summary?.added?.length) parts.push(t("integrations.rescanAdded", { count: summary.added.length }));
 if (summary?.loaded?.length) parts.push(t("integrations.rescanLoaded", { count: summary.loaded.length }));
 if (summary?.removed?.length) parts.push(t("integrations.rescanRemoved", { count: summary.removed.length }));
 setPluginFeedback(parts.length ? t("integrations.rescanSummary", { summary: parts.join(t("integrations.listSeparator")) }) : t("integrations.rescanNoChanges"), "success");
 } catch (error) {
 setPluginFeedback(t("integrations.rescanFailed", { detail: error.message }), "error");
 } finally {
 if (button) button.disabled = false;
 }
 });

 lookup("mcp-transport")?.addEventListener("change", updateMcpTransportFields);
 lookup("mcp-auth-type")?.addEventListener("change", updateMcpTransportFields);
 lookup("new-mcp-server")?.addEventListener("click", () => resetMcpForm({ reveal: true }));
 lookup("mcp-server-form")?.addEventListener("submit", (event) => saveMcpServer(event));
 lookup("mcp-binding-form")?.addEventListener("submit", (event) => saveMcpBinding(event));
 lookup("mcp-binding-fields")?.addEventListener("change", (event) => {
 if (event.target.matches("[data-mcp-role],[data-mcp-agent]")) syncMcpAvailability();
 });
 lookup("probe-mcp-server")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id")?.value || "";
 if (!id) return;
 setMcpFeedback(t("integrations.probeRunning"));
 try {
 const server = await mcpController.probe(id);
 await loadMcpConsole();
 selectMcpServer(id);
 setMcpFeedback(server.probe?.ok ? t("integrations.probeOk") : t("integrations.probeFailed", { detail: server.probe?.error || t("integrations.unknownError") }), server.probe?.ok ? "success" : "warning");
 } catch (error) {
 setMcpFeedback(t("integrations.probeFailed", { detail: error.message }), "warning");
 }
 });
 lookup("connect-mcp-oauth")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id")?.value || "";
 if (!id) return;
 try {
 const redirect_uri = `${location.origin}/api/mcp/oauth/callback`;
 const payload = await connectMcpOauth(id, redirect_uri);
 window.open(payload.authorization_url, "mcp-oauth", "popup,width=680,height=760");
 setMcpFeedback(t("integrations.oauthOpened"), "success");
 } catch (error) {
 setMcpFeedback(t("integrations.oauthFailed", { detail: error.message }), "error");
 }
 });
 lookup("disconnect-mcp-oauth")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id")?.value || "";
 if (!id) return;
 try {
 await disconnectMcpOauth(id);
 await loadMcpConsole();
 selectMcpServer(id);
 setMcpFeedback(t("integrations.oauthRemoved"), "success");
 } catch (error) {
 setMcpFeedback(t("integrations.oauthDisconnected", { detail: error.message }), "error");
 }
 });
 lookup("delete-mcp-server")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id")?.value || "";
 if (!id || !confirm(t("integrations.deleteConfirm"))) return;
 try {
 await mcpController.remove(id);
 selectedMcpServerId = "";
 await loadMcpConsole();
 setMcpFeedback(t("integrations.serverDeleted"), "success");
 } catch (error) {
 setMcpFeedback(t("integrations.deleteFailed", { detail: error.message }), "error");
 }
 });

 selectSubtab("mcp", mcpTab);
 updateMcpEditorState(null);
 updateMcpBindingEditor(null);
 updateMcpTransportFields();
 syncMcpAvailability();
 }

 return {
 init,
 loadPluginStatuses,
 loadMcpConsole,
 onSettingsSection,
 setPluginFeedback,
 setMcpFeedback,
 pluginController,
 mcpController,
 renderPluginStatusList,
 renderMcpServerList,
 selectPluginSettings,
 selectMcpServer,
 saveMcpServer,
 saveMcpBinding,
 selectSubtab,
 setMobileView,
 captureMcpSession,
 updateMcpTransportFields,
 resetMcpForm,
 mcpBindingPayload,
 confirmPluginLifecycle,
 changePluginLifecycle,
 getPluginStatuses: () => pluginStatuses,
 getMcpServersState: () => mcpServersState,
 getMcpBindingsState: () => mcpBindingsState,
 getMcpSessionId: () => mcpSessionId,
 get pluginStatuses() { return pluginStatuses; },
 get selectedPluginKey() { return selectedPluginKey; },
 get mcpServersState() { return mcpServersState; },
 get mcpBindingsState() { return mcpBindingsState; },
 pluginKey,
 pluginStateLabel,
 pluginSettingsRegistration,
 pluginPermissionsNote,
 pluginLifecycleControls,
 pluginThemeControls,
 renderPluginSettingsFields,
 bindPluginTheme,
 renderPluginDetail,
 savePluginSettings,
 mcpKeyValues,
 hasSelectedSession,
 };
}
