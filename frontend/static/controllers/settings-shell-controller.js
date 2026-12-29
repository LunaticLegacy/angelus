/** Shared settings shell: run profile, tool permissions, connectors and providers.
 *
 * The composition root supplies the active SessionPane and a small shell bag.
 * Connector/profile choice belongs to the pane; the settings dialog, connector
 * workspace and provider/context-handler presentation belong here. Plugin and
 * MCP console state live in plugin-mcp-settings-controller.js, which this
 * module imports and initializes together with its own DOM bindings.
 */
import { $, escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { t } from "../i18n.js";
import { renderLanguageCoverage } from "../components/language-settings.js?v=i18n-coverage-1";
import { renderConnectorSelect } from "../components/connector-select.js";
import { createConnectorWorkspace } from "../components/connector-workspace.js";
import { createModelPicker } from "../components/model-picker.js";
import { createConnector as saveNewConnector, updateConnector, deleteConnector as removeSavedConnector, testConnector, fetchModels } from "../runtime/connector-api.js";
import { deleteRunProfile, loadProviders as loadProvidersRequest, saveSessionPreferences } from "../runtime/settings-api.js";
import { createConnectorController } from "./connector-controller.js?v=split-routing-2";
import { createSettingsController } from "./settings-controller.js?v=split-routing-2";
import { createPluginMcpSettings } from "./plugin-mcp-settings-controller.js?v=mcp-agent-targets-1";

const KIMI_CODE_PROVIDER = "kimi-code";
const KIMI_CODE_BASE_URL = "https://api.kimi.com/coding/v1";
const KIMI_CODE_DEFAULT_MODEL = "kimi-for-coding";
const KIMI_CODE_TEMPERATURE =1;
const TOOL_ICONS = { knowledge: "⌘", planning: "✓", file_discovery: "⌕", shell: "›_", swarm: "⋈", turn_control: "■" };
const agentSettingsIds = ["system-prompt", "temperature", "max-tokens", "thinking-mode", "reasoning-effort", "max-rounds", "max-retries", "request-timeout-seconds", "max-context-threshold", "compaction-output-max-tokens", "context-keep-recent", "context-handler", "max-swarm-agents", "session-memory-sessions"];
/** Fields that describe the selected connector, not the run profile. */
const connectorFieldIds = ["provider", "model", "api-url"];

export function createSettingsShell({ getActivePane, shell = {} } = {}) {
 const lookup = (id) => (shell.element ? shell.element(id) : $(id));
 const value = (id) => lookup(id)?.value?.trim() ?? "";
 const trace = shell.trace || (() => {});
 const workspaceController = shell.workspaceController;
 const activePane = () => getActivePane?.() || null;
 const resolvePane = (pane = null) => pane || activePane();
 const isPaneActive = (pane = null) => {
 if (!pane) return true;
 if (typeof pane.isActive === "function") return Boolean(pane.isActive());
 return resolvePane(pane) === activePane();
 };
 const getSessionId = (pane = null) => resolvePane(pane)?.getSessionId?.() ?? "";
 const getConnectorId = (pane = null) => resolvePane(pane)?.getConnectorId?.() ?? "";
 const setConnectorId = (next, pane = null) => { resolvePane(pane)?.setConnectorId?.(next); };
 const getCurrentProfile = (pane = null) => resolvePane(pane)?.getCurrentProfile?.() ?? null;
 const setCurrentProfile = (profile, pane = null) => { resolvePane(pane)?.setCurrentProfile?.(profile); };
 const hasSelectedSession = (pane = null) => {
 const target = resolvePane(pane);
 return Boolean(target?.hasSelectedSession ? target.hasSelectedSession() : target?.getSessionId?.());
 };
 const refreshComposer = (pane = null) => { resolvePane(pane)?.refreshComposer?.(); };

 let connectorChoices = [];
 let connectorsLoading = true;
 let pendingConnectorLoads =0;
 const paneConnectorLoading = new Set();
 let profileWorkspaceId = "";
 let toolRegistryGroups = [];
 let toolRegistryCatalog = [];
 let contextHandlerSpecs = [];
 let connectorWorkspace = null;
 let modelPicker = null;
 let persistenceBound = false;
 let settingsBound = false;

 const pluginMcp = createPluginMcpSettings({ getActivePane, shell });

 const connectorController = createConnectorController({
 getSelectedId: (pane) => getConnectorId(pane),
 setSelectedId: (next, pane) => { setConnectorId(next, pane); },
 setChoices: (next) => { connectorChoices = next; },
 getSelect: () => lookup("connector"),
 buildPayload: (name) => connectorPayload(name),
 renderSelect: (connectors, selectedId, pane) => {
 if (isPaneActive(pane)) renderConnectorSelect(lookup("connector"), connectors, selectedId);
 },
 applyConnector: (connector, pane) => {
 if (isPaneActive(pane)) { updateModelSummary(); connectorWorkspace?.refresh(); }
 },
 clearConnectorFields: (pane) => {
 if (isPaneActive(pane)) { updateModelSummary(); connectorWorkspace?.refresh(); }
 },
 savePreference: (id, pane) => saveSessionConnectorPreference(id, getSessionId(pane)),
 refreshComposer: (pane) => { refreshComposer(pane); if (isPaneActive(pane)) connectorWorkspace?.refresh(); },
 });

 const settingsController = createSettingsController({
 getProfileUrl: (context = {}) => profileUrl(context.pane, context.targetSessionId, Boolean(context.explicitPane)),
 getProfilePayload: (overrides, context = {}) => profilePayload(overrides, context.pane),
 applyProfile: (profile, context = {}) => applyProfile(profile, context.pane, context.targetSessionId, Boolean(context.explicitPane)),
 applySessionConnector: async (_profile, context = {}) => {
 const targetPane = context.pane || null;
 if (isPaneActive(targetPane)) renderContextHandlerOptions();
 const target = context.targetSessionId || (context.explicitPane ? getSessionId(targetPane) : (profileWorkspaceId || getSessionId(targetPane)));
 const expectedSession = context.targetSessionId || (context.explicitPane ? target : null);
 if (target && lookup("profile-scope")?.value !== "global") {
 try {
 const preferences = await settingsController.loadPreferences(target);
 if (!expectedSession || getSessionId(targetPane) === expectedSession) setConnectorId(preferences.default_connector_id || "", targetPane);
 } catch (error) {
 trace(t("settings.connectorPrefsLoadFailed"), error.message);
 }
 }
 return target;
 },
 onContextHandlers: ({ handlers } = {}) => {
 contextHandlerSpecs = Array.isArray(handlers) ? handlers : [];
 renderContextHandlerOptions();
 },
 });

 function getRunConfig(pane = null) {
 const targetPane = resolvePane(pane);
 const connectorId = getConnectorId(targetPane);
 const currentProfile = getCurrentProfile(targetPane);
 const connector = connectorChoices.find((row) => row.id === connectorId);
 return {
 provider: connector?.provider || "openai",
 model: connector?.model || "",
 api_key: "",
 connector_id: connectorId,
 api_url: connector?.api_url || "",
 system_prompt: lookup("system-prompt")?.value ?? "",
 temperature: Number(lookup("temperature")?.value),
 max_tokens: Number(lookup("max-tokens")?.value),
 thinking_mode: value("thinking-mode") || "auto",
 reasoning_effort: value("reasoning-effort") || "auto",
 max_rounds: Number(lookup("max-rounds")?.value),
 max_retries: Number(lookup("max-retries")?.value),
 request_timeout_seconds: Number(lookup("request-timeout-seconds")?.value),
 max_context_threshold: Number(lookup("max-context-threshold")?.value),
 compaction_output_max_tokens: Number(lookup("compaction-output-max-tokens")?.value),
 // Shell and Swarm are enabled exclusively by their permission categories.
 enable_shell: Boolean(currentProfile?.effective?.enable_shell),
 enable_swarm: Boolean(currentProfile?.effective?.enable_swarm),
 max_swarm_agents: Number(lookup("max-swarm-agents")?.value),
 session_memory_search_sessions: selectedMemorySessions(targetPane),
 session_memory_read_sessions: selectedMemorySessions(targetPane),
 session_artifact_search_sessions: selectedMemorySessions(targetPane),
 session_artifact_open_sessions: selectedMemorySessions(targetPane),
 };
 }

 function persistedFields(ids) {
 return Object.fromEntries(ids.map((id) => [id.replaceAll("-", "_"), lookup(id)?.value]));
 }

 /* Provider, model and endpoint are the selected connector's own fields:
 saving writes them into the connector record. The per-session default
 connector is stored through /preferences, so it never leaks into the
 run-profile schema. */
 function profileSettings(overrides = {}, pane = null) {
 const currentProfile = getCurrentProfile(pane);
 const effective = { ...(currentProfile?.effective || {}) };
 delete effective.connector_id;
 delete effective.provider;
 delete effective.model;
 delete effective.api_url;
 delete effective.api_key;
 delete effective.context_settings;
 delete effective.enable_shell;
 delete effective.enable_swarm;
 return {
 ...effective,
 system_prompt: lookup("system-prompt")?.value ?? "",
 temperature: Number(lookup("temperature")?.value),
 max_tokens: Number(lookup("max-tokens")?.value),
 thinking_mode: value("thinking-mode") || "auto",
 reasoning_effort: value("reasoning-effort") || "auto",
 max_rounds: Number(lookup("max-rounds")?.value),
 max_retries: Number(lookup("max-retries")?.value),
 request_timeout_seconds: Number(lookup("request-timeout-seconds")?.value),
 max_context_threshold: Number(lookup("max-context-threshold")?.value),
 compaction_output_max_tokens: Number(lookup("compaction-output-max-tokens")?.value),
 context_keep_recent: Number(lookup("context-keep-recent")?.value),
 max_swarm_agents: Number(lookup("max-swarm-agents")?.value),
 // Falls back to the stored value so a save raised before the handler
 // catalog is rendered cannot overwrite the user's choice with an empty string.
 context_handler: value("context-handler") || currentProfile?.effective?.context_handler || "",
 context_handler_settings: collectContextSettings(),
 session_memory_search_sessions: selectedMemorySessions(pane),
 session_memory_read_sessions: selectedMemorySessions(pane),
 session_artifact_search_sessions: selectedMemorySessions(pane),
 session_artifact_open_sessions: selectedMemorySessions(pane),
 ...overrides,
 };
 }

 function profilePayload(overrides = {}, pane = null) { return { settings: profileSettings(overrides, pane) }; }

 function profileUrl(pane = null, targetSessionId = null, explicitPane = false) {
 const targetPane = resolvePane(pane);
 const paneSession = getSessionId(targetPane);
 const target = explicitPane
 ? (targetSessionId || paneSession)
 : (profileWorkspaceId || paneSession);
 return lookup("profile-scope")?.value === "global"
 ? "/api/settings/run-profile"
 : `/api/sessions/${encodeURIComponent(target)}/run-profile`;
 }

 async function saveSessionConnectorPreference(id, target = getSessionId()) {
 if (!target || lookup("profile-scope")?.value === "global") return;
 await saveSessionPreferences(target, { default_connector_id: id || null });
 }

 function applyProfile(profile, pane = null, targetSessionId = null, explicitPane = false) {
 const settings = profile.effective || {};
 const targetPane = resolvePane(pane);
 if (targetSessionId && getSessionId(targetPane) !== targetSessionId) return profile;
 setCurrentProfile(profile, targetPane);
 if (!isPaneActive(pane)) return profile;
 agentSettingsIds.forEach((id) => {
 const key = id.replaceAll("-", "_");
 const target = lookup(id);
 if (target && settings[key] !== undefined) target.value = settings[key];
 });
 const status = lookup("profile-status");
 const scope = lookup("profile-scope");
 const target = (explicitPane ? getSessionId(targetPane) : profileWorkspaceId) || getSessionId(targetPane);
 const targetName = workspaceController?.getSessions?.().find((item) => item.id === target)?.name || target;
 if (status) status.innerHTML = scope?.value === "global"
 ? `<b>${t("settings.agentProfileGlobal")}</b> · ${t("settings.profileGlobalScopeHint")}`
 : profile.inherits_default
 ? `<b>${escapeHtml(targetName)} · ${t("settings.profileInheritGlobalLabel")}</b> · ${t("settings.profileInheritGlobalHint")}`
 : `<b>${escapeHtml(targetName)} · ${t("settings.profileCoordinatorOverrideLabel")}</b> · ${t("settings.profileCoordinatorOverrideHint")}`;
 renderToolPermissions(settings.tool_permissions || {});
 renderMemorySessionPicker(targetPane);
 refreshComposer(targetPane);
 return profile;
 }

 async function persistSettings(overrides = {}, pane = null) {
 const targetPane = resolvePane(pane);
 const targetSessionId = getSessionId(targetPane);
 return settingsController.persist(overrides, { pane: targetPane, targetSessionId, explicitPane: Boolean(pane) });
 }

 async function restoreSettings(pane = null, { targetSessionId = null } = {}) {
 if (!lookup("profile-scope")) return;
 const targetPane = resolvePane(pane);
 const target = targetSessionId || (pane && !isPaneActive(pane) ? getSessionId(targetPane) : (profileWorkspaceId || getSessionId(targetPane)));
 if (lookup("profile-scope").value !== "global" && !target) return;
 const guardSession = targetSessionId || (pane ? getSessionId(targetPane) : null);
 return settingsController.restore({ pane: targetPane, targetSessionId: guardSession, explicitPane: Boolean(pane) });
 }

 function bindSettingsPersistence() {
 if (persistenceBound) return;
 persistenceBound = true;
 /** Persist only completed field changes, leaving live typing responsive. */
 agentSettingsIds.forEach((id) => {
 lookup(id)?.addEventListener("change", () => {
 persistSettings().catch((error) => trace(t("pane.runProfileSaveFailed"), error.message));
 });
 });
 // A completed edit of the connector's own fields is a pending connector
 // change rather than a profile change: it reaches disk through Save alone.
 connectorFieldIds.forEach((id) => lookup(id)?.addEventListener("change", markConnectorDirty));
 }

 async function loadToolRegistry() {
 /** Load backend-registered capabilities instead of maintaining UI-only tools. */
 const catalog = await settingsController.loadTools();
 toolRegistryCatalog = catalog.categories || [];
 rebuildToolRegistryGroups();
 const currentProfile = getCurrentProfile();
 if (currentProfile) renderToolPermissions(currentProfile.effective?.tool_permissions || {});
 refreshComposer();
 }

 /**
  * Read one catalog label in the current locale.
  *
  * The backend owns which categories and Tools exist and exposes their stable
  * ids, so the visible copy is looked up by that identity instead of by the
  * backend wording: `tools.category.<id>.<field>` / `tools.tool.<id>.<field>`.
  * An id without a host entry (plugin and MCP Tools) keeps the backend text,
  * which is the author's own wording and must not be dropped.
  */
 function catalogLabel(kind, id, field, fallback) {
 const key = `tools.${kind}.${id}.${field}`;
 const value = t(key);
 return value === key ? fallback : value;
 }

 /** Derive the rendered catalog from the backend records and the locale. */
 function rebuildToolRegistryGroups() {
 toolRegistryGroups = toolRegistryCatalog.map((category) => ({
 id: category.id,
 icon: TOOL_ICONS[category.id] || "◇",
 title: catalogLabel("category", category.id, "title", category.title),
 note: catalogLabel("category", category.id, "description", category.description),
 tools: (category.tools || []).map((tool) => [
 tool.id,
 catalogLabel("tool", tool.id, "title", tool.title),
 catalogLabel("tool", tool.id, "description", tool.description),
 ]),
 }));
 }

 function renderToolPermissions(policy) {
 /** Render readable category cards while retaining the category-and-tool policy contract. */
 const target = lookup("tool-permissions");
 if (!target) return;
 const categories = policy.categories || {};
 const tools = policy.tools || {};
 target.className = "permission-cards";
 const availableGroups = toolRegistryGroups;
 target.innerHTML = `<aside class="permission-summary"><span>${t("settings.permissionSummaryTitle")}</span><p>${t("settings.permissionSummaryHint")}</p></aside>${availableGroups.map((group) => {
 const enabled = categories[group.id] === true;
 return `<section class="permission-card ${enabled ? "is-enabled" : "is-disabled"}"><header><span class="permission-icon">${group.icon}</span><div><h4>${group.title}</h4><p>${group.note}</p></div><label class="permission-master"><input type="checkbox" data-permission-category="${group.id}" ${enabled ? "checked" : ""}/><span>${t("settings.permissionEnableCategory")}</span></label></header><div class="permission-tool-list">${group.tools.map(([id, title, note]) => `<label class="permission-tool"><span><strong>${title}</strong><small>${note}</small></span><input type="checkbox" data-permission-tool="${id}" ${tools[id] === true ? "checked" : ""} aria-label="${title}"/></label>`).join("")}</div></section>`;
 }).join("")}`;
 target.querySelectorAll("input").forEach((input) => input.addEventListener("change", () => {
 const patch = input.dataset.permissionCategory
 ? { category: input.dataset.permissionCategory, enabled: input.checked }
 : { tool: input.dataset.permissionTool, enabled: input.checked };
 applyToolPermission(patch).catch((error) => trace(t("pane.toolPermissionSaveFailed"), error.message));
 }));
 }

 /**
 * Write one permission change into the session's run profile.
 *
 * The Agent settings grid and the composer's tool panel are two editors for one
 * value, so both hand their change here and the applied profile re-renders
 * whichever surface is on screen. Each call reads the stored policy rather than
 * a render-time snapshot, so two quick toggles cannot drop one another.
 */
 async function applyToolPermission({ category = "", tool = "", enabled = false } = {}, pane = null) {
 const targetPane = resolvePane(pane);
 const targetSessionId = getSessionId(targetPane);
 const stored = getCurrentProfile(targetPane)?.effective?.tool_permissions || {};
 const next = { categories: { ...(stored.categories || {}) }, tools: { ...(stored.tools || {}) } };
 if (category) {
 next.categories[category] = enabled;
 for (const [toolId] of toolRegistryGroups.find((group) => group.id === category)?.tools || []) next.tools[toolId] = enabled;
 } else if (tool) next.tools[tool] = enabled;
 const overrides = { tool_permissions: next };
 if (pane) {
 await settingsController.persist(overrides, { pane: targetPane, targetSessionId, explicitPane: true });
 return;
 }
 await settingsController.persist(overrides, { pane: targetPane, targetSessionId, explicitPane: false });
 }

 function providerLabel(provider) { return provider === KIMI_CODE_PROVIDER ? "Kimi Code" : provider; }

 function updateProviderHint() {
 const hint = lookup("provider-hint");
 const provider = lookup("provider");
 if (!hint || !provider) return;
 const isKimi = provider.value === KIMI_CODE_PROVIDER;
 hint.hidden = !isKimi;
 hint.textContent = isKimi
 ? t("settings.kimiCodeHint")
 : "";
 }

 function applyProviderPreset() {
 const provider = lookup("provider");
 if (!provider) return;
 const isKimi = provider.value === KIMI_CODE_PROVIDER;
 if (!isKimi) { updateProviderHint(); return; }
 const apiUrl = lookup("api-url");
 const model = lookup("model");
 if (apiUrl && (!apiUrl.value.trim() || apiUrl.value.trim() === "https://api.openai.com/v1")) apiUrl.value = KIMI_CODE_BASE_URL;
 if (model && (!model.value.trim() || model.value.trim() === "gpt-4.1-mini")) model.value = KIMI_CODE_DEFAULT_MODEL;
 updateProviderHint();
 }

 function updateModelSummary() {
 const model = lookup("model");
 const provider = lookup("provider");
 const modelLabel = lookup("model-label");
 const providerLabelTarget = lookup("provider-label");
 if (modelLabel) modelLabel.textContent = model?.value.trim() || t("settings.modelConfig");
 if (providerLabelTarget) providerLabelTarget.textContent = provider?.options?.[provider.selectedIndex]?.text || "OpenAI compatible";
 updateProviderHint();
 }

 /** Return explicitly selected, non-current session IDs for run-scoped memory grants. */
 function selectedMemorySessions(pane = null) {
 const raw = lookup("session-memory-sessions")?.value || "";
 const currentSession = getSessionId(pane);
 return [...new Set(raw.split(",").map((item) => item.trim()).filter((item) => item && item !== currentSession))];
 }

 /** Render searchable session choices and removable selections without exposing session content. */
 function renderMemorySessionPicker(pane = null) {
 const options = lookup("session-memory-options");
 const selected = lookup("session-memory-selected");
 const search = lookup("session-memory-search");
 if (!options || !selected || !search) return;
 const chosen = selectedMemorySessions(pane);
 const query = search.value.trim().toLowerCase();
 const sessions = workspaceController?.getSessions?.() || [];
 const sessionId = getSessionId(pane);
 const candidates = sessions.filter((item) => item.id !== sessionId && (`${item.name} ${item.id}`).toLowerCase().includes(query));
 selected.innerHTML = chosen.length
 ? chosen.map((id) => {
 const item = sessions.find((candidate) => candidate.id === id);
 return `<button type="button" class="memory-session-chip" data-memory-session="${escapeHtml(id)}">${escapeHtml(item?.name || id)} ×</button>`;
 }).join("")
 : '<span class="memory-session-empty">${t("settings.memoryNoOtherSessions")}</span>';
 options.innerHTML = candidates.length
 ? candidates.map((item) => `<button type="button" class="memory-session-option ${chosen.includes(item.id) ? "selected" : ""}" data-memory-session="${escapeHtml(item.id)}"><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.id)}</small></button>`).join("")
 : '<p class="memory-session-empty">${t("settings.memoryNoMatches")}</p>';
 document.querySelectorAll("[data-memory-session]").forEach((button) => button.addEventListener("click", () => {
 const id = button.dataset.memorySession;
 const next = chosen.includes(id) ? chosen.filter((item) => item !== id) : [...chosen, id];
 const input = lookup("session-memory-sessions");
 if (input) input.value = next.join(",");
 persistSettings({}, pane);
 renderMemorySessionPicker(pane);
 }));
 }

 /** Mark the connector editor as carrying changes Save has not written yet. */
 function markConnectorDirty() { connectorWorkspace?.markDirty(); }

 /** Binding a saved connector never replaces the independent editor draft. */
 async function selectConnector(id, { persist = true, pane = null } = {}) {
 const targetPane = resolvePane(pane);
 const targetSessionId = getSessionId(targetPane);
 if (persist) await saveSessionConnectorPreference(id || "", targetSessionId);
 if (targetSessionId && getSessionId(targetPane) !== targetSessionId) return;
 setConnectorId(id || "", targetPane);
 if (isPaneActive(targetPane)) {
 const select = lookup("connector");
 if (select) select.value = id || "";
 refreshComposer(targetPane);
 connectorWorkspace?.refresh();
 } else {
 refreshComposer(targetPane);
 }
 }

 async function loadConnectors(selected = null, pane = null) {
 const targetPane = resolvePane(pane);
 const requested = selected ?? getConnectorId(targetPane);
 pendingConnectorLoads +=1;
 connectorsLoading = true;
 paneConnectorLoading.add(targetPane);
 refreshComposer(targetPane);
 try { return await connectorController.load(requested, targetPane); }
 finally {
 pendingConnectorLoads = Math.max(0, pendingConnectorLoads -1);
 connectorsLoading = pendingConnectorLoads >0;
 paneConnectorLoading.delete(targetPane);
 refreshComposer(targetPane);
 if (isPaneActive(targetPane)) connectorWorkspace?.refresh();
 }
 }

 function connectorPayload(name) {
 return { name, provider: value("provider"), model: value("model"), api_url: value("api-url"), api_key: lookup("api-key")?.value ?? "" };
 }

 /** Open the connector workspace without overwriting any unsaved draft. */
 function openSettings(section = "connection") {
 const dialog = lookup("settings-dialog");
 const pane = resolvePane();
 showSettingsSection(section);
 if (dialog && !dialog.open) dialog.showModal();
 restoreSettings(pane).then(() => loadConnectors(getConnectorId(pane), pane)).catch((error) => trace(t("settings.loadFailed"), error.message));
 }

 function openConnectorDialog() { openSettings("connection"); connectorWorkspace?.newDraft(); }

 async function openAgentProfile(targetSessionId) {
 profileWorkspaceId = targetSessionId;
 const scope = lookup("profile-scope");
 if (scope) scope.value = "agent";
 await restoreSettings();
 await loadConnectors(getConnectorId());
 openSettings("agent");
 }

 function showSettingsSection(section) {
 document.querySelectorAll("[data-settings-panel]").forEach((panel) => panel.classList.toggle("active", panel.dataset.settingsPanel === section));
 document.querySelectorAll("[data-settings-section]").forEach((button) => {
 const active = button.dataset.settingsSection === section;
 button.classList.toggle("active", active);
 button.setAttribute("aria-selected", String(active));
 });
 pluginMcp.onSettingsSection(section);
 }

 async function loadProviders() {
 try {
 const { providers } = await loadProvidersRequest();
 const select = lookup("provider");
 if (!select) return;
 const chosen = select.value;
 select.innerHTML = providers.map((item) => `<option value="${escapeHtml(item)}">${escapeHtml(providerLabel(item))}</option>`).join("");
 select.value = providers.includes(chosen) ? chosen : providers[0];
 } catch {}
 }

 function contextHandlerLabel(spec) {
 const key = `settings.contextHandlers.${spec.id}`;
 const label = t(key);
 return label === key ? spec.title : label;
 }

 function contextSettingValue(handlerId, key, fallback) {
 return getCurrentProfile()?.effective?.context_handler_settings?.[handlerId]?.[key] ?? fallback;
 }

 function renderContextHandlerSettings(spec) {
 const root = lookup("context-handler-settings");
 if (!root) return;
 const fields = Array.isArray(spec?.settings) ? spec.settings : [];
 root.innerHTML = fields.map((field) => {
 const settingValue = contextSettingValue(spec.id, field.key, field.default);
 const title = escapeHtml(field.title || field.key);
 const desc = field.description ? `<em>${escapeHtml(field.description)}</em>` : "";
 if (field.type === "boolean") return `<label>${title} ${desc}<input data-context-setting="${escapeHtml(field.key)}" type="checkbox" ${settingValue === true ? "checked" : ""}></label>`;
 if (field.type === "enum") return `<label>${title} ${desc}<select data-context-setting="${escapeHtml(field.key)}">${(field.enum || []).map((item) => `<option value="${escapeHtml(String(item))}" ${String(item) === String(settingValue) ? "selected" : ""}>${escapeHtml(String(item))}</option>`).join("")}</select></label>`;
 return `<label>${title} ${desc}<input data-context-setting="${escapeHtml(field.key)}" type="${field.type === "number" || field.type === "integer" ? "number" : "text"}" value="${escapeHtml(String(settingValue ?? ""))}" ${field.minimum != null ? `min="${field.minimum}"` : ""} ${field.maximum != null ? `max="${field.maximum}"` : ""}></label>`;
 }).join("");
 }

 function collectContextSettings() {
 const currentProfile = getCurrentProfile();
 const handler = value("context-handler") || currentProfile?.effective?.context_handler || "";
 const existing = JSON.parse(JSON.stringify(currentProfile?.effective?.context_handler_settings || {}));
 const spec = contextHandlerSpecs.find((item) => item.id === handler);
 if (!spec?.settings?.length) return existing;
 const values = { ...(existing[handler] || {}) };
 spec.settings.forEach((field) => {
 const input = document.querySelector(`[data-context-setting="${CSS.escape(field.key)}"]`);
 if (!input) return;
 let settingValue = field.type === "boolean" ? input.checked : input.value;
 if (field.type === "integer") settingValue = Number.parseInt(settingValue,10);
 if (field.type === "number") settingValue = Number(settingValue);
 values[field.key] = settingValue;
 });
 existing[handler] = values;
 return existing;
 }

 function renderContextHandlerOptions() {
 const select = lookup("context-handler");
 if (!select) return;
 const currentProfile = getCurrentProfile();
 const chosen = select.value || currentProfile?.effective?.context_handler || "";
 select.innerHTML = contextHandlerSpecs.map((spec) => `<option value="${escapeHtml(spec.id)}">${escapeHtml(contextHandlerLabel(spec))}</option>`).join("");
 select.value = contextHandlerSpecs.some((spec) => spec.id === chosen) ? chosen : contextHandlerSpecs[0]?.id || "";
 const spec = contextHandlerSpecs.find((item) => item.id === select.value);
 const tools = lookup("context-handler-tools");
 if (tools) tools.textContent = spec?.exposed_tools?.length ? `Tools: ${spec.exposed_tools.join(", ")}` : "No context-specific tools";
 renderContextHandlerSettings(spec);
 }

 /** Load the selectable context handlers once; the labels follow the locale. */
 async function loadContextHandlers() {
 try { await settingsController.loadContextCatalog(); }
 catch (error) { trace(t("settings.contextHandlersLoadFailed"), error.message); }
 }

 function confirmConnectorLeave() {
 const dialog = lookup("connector-unsaved-dialog");
 if (!dialog || dialog.open) return Promise.resolve("cancel");
 return new Promise((resolve) => {
 const finish = (choice) => { dialog.close(); cleanup(); resolve(choice); };
 const save = () => finish("save");
 const discard = () => finish("discard");
 const cancel = () => finish("cancel");
 const escape = (event) => { event.preventDefault(); cancel(); };
 const cleanup = () => {
 lookup("connector-save-continue").removeEventListener("click", save);
 lookup("connector-discard").removeEventListener("click", discard);
 lookup("connector-keep-editing").removeEventListener("click", cancel);
 dialog.removeEventListener("cancel", escape);
 };
 lookup("connector-save-continue").addEventListener("click", save);
 lookup("connector-discard").addEventListener("click", discard);
 lookup("connector-keep-editing").addEventListener("click", cancel);
 dialog.addEventListener("cancel", escape);
 dialog.showModal();
 });
 }

 async function closeConnectorSettings() {
 if (!connectorWorkspace || await connectorWorkspace.canLeave()) lookup("settings-dialog")?.close();
 }

 function ensureConnectorWorkspace() {
 const required = ["connector-list", "connector-search", "connector-name", "provider", "model", "api-url", "api-key", "save-connector", "delete-connector", "test-connector", "use-connector", "connector-editor-title", "connector-editor-subtitle", "connector-draft-status", "connector-shared-warning", "connector-key-status", "connector-binding-status", "connector-editor-feedback"];
 if (connectorWorkspace || !required.every((id) => lookup(id))) return;
 connectorWorkspace = createConnectorWorkspace({
 elements: {
 name: lookup("connector-name"), provider: lookup("provider"), model: lookup("model"), apiUrl: lookup("api-url"), apiKey: lookup("api-key"),
 modelsUrl: lookup("models-url"), title: lookup("connector-editor-title"), subtitle: lookup("connector-editor-subtitle"),
 status: lookup("connector-draft-status"), save: lookup("save-connector"), remove: lookup("delete-connector"),
 warning: lookup("connector-shared-warning"), keyStatus: lookup("connector-key-status"), test: lookup("test-connector"),
 use: lookup("use-connector"), binding: lookup("connector-binding-status"), feedback: lookup("connector-editor-feedback"),
 search: lookup("connector-search"), list: lookup("connector-list"),
 },
 readState: () => ({ connectors: connectorChoices, activeId: getConnectorId(), loading: connectorsLoading }),
 readTemporary: () => ({ provider: "openai", model: "", api_url: "", api_key: "" }),
 onDraftChange: () => modelPicker?.invalidate(),
 onSave: async (id, draft) => {
 const pane = resolvePane();
 const row = id ? await updateConnector(id, draft) : await saveNewConnector(draft);
 await loadConnectors(getConnectorId(pane), pane);
 return row;
 },
 onRemove: async (id) => {
 const pane = resolvePane();
 await removeSavedConnector(id);
 if (getConnectorId(pane) === id) setConnectorId("", pane);
 await loadConnectors(getConnectorId(pane), pane);
 },
 onUse: async (id) => {
 const pane = resolvePane();
 if (!getSessionId(pane)) throw new Error(t("connectors.needSession"));
 await selectConnector(id, { pane });
 },
 onTest: testConnector,
 confirmLeave: confirmConnectorLeave,
 confirmDelete: (name) => confirm(t("connectors.deleteConfirm", { name })),
 });
 }

 function ensureModelPicker() {
 const required = ["model", "remote-models", "fetch-models", "model-discovery-feedback"];
 if (modelPicker || !connectorWorkspace || !required.every((id) => lookup(id))) return;
 modelPicker = createModelPicker({
 input: lookup("model"), list: lookup("remote-models"), button: lookup("fetch-models"),
 feedback: lookup("model-discovery-feedback"),
 readDraft: () => connectorWorkspace.discoveryDraft(),
 fetchModels,
 sources: [lookup("provider"), lookup("api-url"), lookup("api-key"), lookup("models-url")],
 onSelect: () => { connectorWorkspace.markDirty(); updateModelSummary(); },
 });
 }

 function init() {
 renderLanguageCoverage();
 ensureConnectorWorkspace();
 ensureModelPicker();
 bindSettingsPersistence();
 if (settingsBound) { pluginMcp.init(); return; }
 settingsBound = true;

 // Desktop sidecars can briefly serve a cached template while a fresh script
 // is loaded. Optional profile controls must not prevent every later event
 // binding in that mixed-version window.
 lookup("profile-scope")?.addEventListener("change", () => {
 const pane = resolvePane();
 restoreSettings(pane).then(() => loadConnectors(getConnectorId(pane), pane)).catch((error) => trace(t("pane.profileLoadFailed"), error.message));
 });
 lookup("restore-profile-inheritance")?.addEventListener("click", async () => {
 if (lookup("profile-scope")?.value === "global") return;
 const pane = resolvePane();
 try {
 const target = profileWorkspaceId || getSessionId(pane);
 const profile = await deleteRunProfile(target);
 if (getSessionId(pane) === target) applyProfile(profile, pane, target);
 await loadConnectors(getConnectorId(pane), pane);
 } catch (error) {
 trace(t("settings.profileResetFailed"), error.message);
 }
 });
 lookup("new-connector")?.addEventListener("click", openConnectorDialog);
 lookup("open-settings")?.addEventListener("click", () => openSettings());
 lookup("close-settings")?.addEventListener("click", closeConnectorSettings);
 lookup("settings-dialog")?.addEventListener("cancel", (event) => { event.preventDefault(); closeConnectorSettings(); });
 document.querySelectorAll("[data-settings-section]").forEach((button) => button.addEventListener("click", () => showSettingsSection(button.dataset.settingsSection)));
 lookup("session-memory-search")?.addEventListener("input", renderMemorySessionPicker);
 lookup("cancel-new-connector")?.addEventListener("click", () => lookup("new-connector-dialog")?.close());
 lookup("context-handler")?.addEventListener("change", () => renderContextHandlerOptions());
 lookup("context-handler-settings")?.addEventListener("change", () => persistSettings().catch((error) => trace(t("settings.contextSettingsSaveFailed"), error.message)));
 lookup("model")?.addEventListener("input", updateModelSummary);
 lookup("provider")?.addEventListener("change", () => { applyProviderPreset(); updateModelSummary(); });

 pluginMcp.init();
 }

 function localeChanged() {
 rebuildToolRegistryGroups();
 const currentProfile = getCurrentProfile();
 if (currentProfile) renderToolPermissions(currentProfile.effective?.tool_permissions || {});
 renderLanguageCoverage();
 renderContextHandlerOptions();
 modelPicker?.refresh();
 connectorWorkspace?.refresh();
 const select = lookup("connector");
 if (select) renderConnectorSelect(select, connectorChoices, getConnectorId());
 }

 function prepareLocale() { localeChanged(); }

 return {
 init,
 prepareLocale,
 localeChanged,
 bindSettingsPersistence,
 loadProviders,
 loadContextHandlers,
 loadToolRegistry,
 restoreSettings,
 persistSettings,
 applyProfile,
 applyToolPermission,
 updateModelSummary,
 updateProviderHint,
 applyProviderPreset,
 renderToolPermissions,
 renderMemorySessionPicker,
 markConnectorDirty,
 selectConnector,
 loadConnectors,
 connectorPayload,
 getRunConfig,
 openSettings,
 openConnectorDialog,
 openAgentProfile,
 showSettingsSection,
 getConnectorChoices: () => connectorChoices,
 isConnectorsLoading: (pane = null) => {
 if (!pane) return connectorsLoading;
 return paneConnectorLoading.has(resolvePane(pane)) || (isPaneActive(pane) && connectorsLoading);
 },
 setConnectorsLoading: (loading, pane = null) => {
 if (!pane) { connectorsLoading = Boolean(loading); return; }
 const targetPane = resolvePane(pane);
 if (loading) paneConnectorLoading.add(targetPane);
 else paneConnectorLoading.delete(targetPane);
 },
 getProfileWorkspaceId: () => profileWorkspaceId,
 setProfileWorkspaceId: (id) => { profileWorkspaceId = id || ""; },
 getToolRegistryGroups: () => toolRegistryGroups,
 getContextHandlerSpecs: () => contextHandlerSpecs,
 renderContextHandlerOptions,
 profileSettings,
 profilePayload,
 profileUrl,
 persistedFields,
 selectedMemorySessions,
 connectorController,
 settingsController,
 pluginMcp,
 confirmConnectorLeave,
 closeConnectorSettings,
 saveSessionConnectorPreference,
 renderContextHandlerSettings,
 collectContextSettings,
 contextHandlerLabel,
 contextSettingValue,
 providerLabel,
 value,
 getSessionId,
 getConnectorId,
 setConnectorId,
 hasSelectedSession,
 getConnectorWorkspace: () => connectorWorkspace,
 getModelPicker: () => modelPicker,
 get connectorWorkspace() { return connectorWorkspace; },
 get modelPicker() { return modelPicker; },
 get profileWorkspaceId() { return profileWorkspaceId; },
 };
}
