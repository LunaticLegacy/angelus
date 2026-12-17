import { createTraceStreamReader } from "./runtime/trace-stream-reader.js?v=trace-1";
import {initComposerAdd} from "./components/composer-add.js?v=composer-1";
import {initNoteIndexSettings} from "./components/note-index-settings.js?v=notes-3";
import { agentIdentity } from "./components/agent-identity.js?v=agent-semantics-1";
import { createCallReader } from "./components/call-reader.js?v=trace-1";
import { createContextReader } from "./components/context-reader.js?v=trace-1";
import { createAgentWorkspace } from "./components/agent-workspace.js?v=creation-tree-3";
import { createConnectorWorkspace } from "./components/connector-workspace.js";
import { createConnector as saveNewConnector, updateConnector, deleteConnector as removeSavedConnector, testConnector } from "./runtime/connector-api.js";
import { createModelPicker } from "./components/model-picker.js";
import { fetchModels } from "./runtime/connector-api.js";
/** Workbench composition root: coordinates feature state, REST calls, and views. */
import { renderConnectorSelect } from "./components/connector-select.js";
import { $, escapeHtml } from "./components/dom.js?v=dom-selectors-1";
import { createChatView } from "./components/chat-view.js?v=all-agents-8";
import { createSlashPalette } from "./components/slash-palette.js?v=slash-palette-1";
import { createComposerScope } from "./components/composer-scope.js?v=composer-scope-5";
import { createImageComposer } from "./components/image-composer.js";
import { createFileComposer } from "./components/file-composer.js";
import { createTraceView } from "./components/trace-view.js";
import { renderTaskPlanItem } from "./components/task-plan-view.js?v=task-plan-1";
import { createExternalAgentHubView } from "./components/external-agent-hub-view.js?v=context-exchange-1";
import { createNotesView } from "./components/notes-view.js?v=notes-6";
import { createSessionController } from "./controllers/session-controller.js?v=projects-5";
import { createWorkspaceController } from "./controllers/workspace-controller.js?v=projects-3";
import { createNavigationPanel } from "./components/navigation-panel.js?v=nav-panel-1";
import { UNASSIGNED_GROUP, groupKeyForSession } from "./state/workspace-model.js?v=projects-2";
import { createConnectorController } from "./controllers/connector-controller.js";
import { createStreamController } from "./controllers/stream-controller.js";
import { createRunStreamController } from "./controllers/run-stream-controller.js";
import { createPluginController } from "./controllers/plugin-controller.js";
import { createMcpController } from "./controllers/mcp-controller.js";
import { createSettingsController } from "./controllers/settings-controller.js";
import { createRunController } from "./controllers/run-controller.js";
import { createInspectorController } from "./controllers/inspector-controller.js?v=inspector-init-1";
import { createAgentStateController } from "./controllers/agent-state-controller.js";
import { initPlugins, loadPlugins, unloadPlugin } from "./plugins.js?v=plugin-tab-5";
import { createEventStream, EVENT_STREAM_CLOSED } from "./runtime/backend-bridge.js";
import { createSession as createSessionRequest, deleteSession as deleteSessionRequest, listMessages, uploadSessionImage, uploadSessionArtifact } from "./runtime/session-api.js?v=project-membership-1";
import { deleteRunProfile, loadRunProfile, loadProviders as loadProvidersRequest, saveRunProfile, openSessionWorkspace as openSessionWorkspaceRequest, pickWorkspaceDirectory as pickWorkspaceDirectoryRequest, saveSessionPreferences } from "./runtime/settings-api.js";
import { connectMcpOauth, disconnectMcpOauth } from "./runtime/mcp-api.js";
import { getAgents, getGraph, getGraphOptional, getWorkflow, getPlan, getTrace, getUsage, getContext, previewContext, getCompactionInput, getCalls, getContextGraph, getExecutionAttempts, getTraceCall, getTraceRequest, getTraceStreams, getTraceStream } from "./runtime/inspector-api.js?v=trace-1";
import { getRunStatus } from "./runtime/run-api.js";
import { element as shellElement, initShellLayout, refreshShellLabels } from "./ui/shell.js?v=shell-panel-2";
import { hydrateIcons, setIcon } from "./ui/icons.js?v=icon-7";
import { initI18n, t, onLocaleChange, translateRuntime, currentLocale } from "./i18n.js";

/* ================================================================
 *  Theme (light / dark) — wired to the ☾ sidebar-footer button.
 *  Persisted in localStorage["llmfetcherTheme"]; the inline <head>
 *  script applies the saved theme before first paint.
 * ================================================================ */
const THEME_KEY = "llmfetcherTheme";
function applyTheme(theme) {
 document.documentElement.dataset.theme = theme;
 const light = theme === "light";
 document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
 setIcon(btn, light ? "sun" : "moon");
 const label = light
 ? (currentLocale() === "zh-CN" ? "切换到深色主题" : "Switch to dark theme")
 : (currentLocale() === "zh-CN" ? "切换到浅色主题" : "Switch to light theme");
 btn.title = label;
 btn.setAttribute("aria-label", label);
 });
 try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* private mode etc. */ }
}
function initTheme() {
  let theme = "dark";
  try { theme = localStorage.getItem(THEME_KEY) || "dark"; } catch (e) {}
  applyTheme(theme);
  const btn = shellElement("theme-toggle");
  if (btn) btn.addEventListener("click", () =>
    applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));
}
initTheme();
initShellLayout();
hydrateIcons();

const storedSessionId = localStorage.llmfetcherSession || null;
let sessionId = storedSessionId || null;
let connectorId = "";
let currentProfile = null;
// Settings may target a sidebar session without changing the visible chat.
let profileWorkspaceId = "";
/** Composer slash palette; assigned once the composer exists. */
let slashPalette = null;
/** Composer connector/toolset controls; assigned once the composer exists. */
let composerScope = null;
let modelPicker = null;
let connectorWorkspace = null;
/** Context blocks of the next request, in the order it will compose them. */
let contextOrder = { sessionId: "", rows: [], handler: "", error: "", busy: false };
/** Ticket that retires an order read still in flight across a session switch. */
let contextOrderTicket = 0;
/** Connector choices last read from the backend, shared by both selectors. */
let connectorChoices = [];
let connectorsLoading = true;
let pendingConnectorLoads = 0;
let selectedAgent = "all";
let activeInspectorPanel = localStorage.llmfetcherInspectorPanel || "inspector-plan";
let traceBefore = null;
let messagesBefore = null;
let messageLoadPending = false;
/** Initial/older chat page size; the server caps /messages limit at 200. */
const MESSAGES_PAGE_SIZE = 60;
let historyGeneration = 0;
let traceEvents = [];
// Newest lifecycle/error event per Agent id, kept in sync with traceEvents so
// agentStateView resolves a state in O(1) instead of scanning the whole trace.
let traceEventIndex = new Map();
let durableEventCount = 0;
let durableEventOffset = 0;
const legacyIntegrationApisAvailable = true;
const externalAgentHubView = createExternalAgentHubView(
  $("external-agent-hub-dialog"),
  $("external-agent-hub-root"),
);
const notesView = createNotesView($("inspector-notes"));
const noteIndexSettings=initNoteIndexSettings(()=>sessionId,()=>selectedAgent);
let steeringRecords = new Map();
let renderedRoundEvents = new Set();
let currentAgents = [];
let currentRunGraph = {kind:"angelus.run-graph",state:"idle",nodes:[],edges:[]};
let agentWorkspace = null;
let selectedPlanAgent = localStorage.llmfetcherPlanAgent || "coordinator";
let switchTicket =0;
let navigationPanel = null;
let runActive = false;
let runRetryCount = 0;
let pendingRoundTools = new Map();
let pluginStatuses = [];
let selectedPluginKey = "";
let mcpServersState = [];
let mcpBindingsState = [];
let contextDialogAgent = "";
const contextDialogLoaded = new Set();
let contextDialogTab = "prompt";
try { contextDialogTab = localStorage.getItem("angelus.contextTab") || "prompt"; } catch {}

const KIMI_CODE_PROVIDER = "kimi-code";
const KIMI_CODE_BASE_URL = "https://api.kimi.com/coding/v1";
const KIMI_CODE_DEFAULT_MODEL = "kimi-for-coding";
const KIMI_CODE_TEMPERATURE = 1;

const value = (id) => $(id)?.value?.trim() ?? "";
const config = () => ({
  provider: connectorChoices.find(row => row.id === connectorId)?.provider || "openai", model: connectorChoices.find(row => row.id === connectorId)?.model || "", api_key: "", connector_id: connectorId,
  api_url: connectorChoices.find(row => row.id === connectorId)?.api_url || "", system_prompt: $("system-prompt").value,
  temperature: Number($("temperature").value), max_tokens: Number($("max-tokens").value),
  thinking_mode: value("thinking-mode") || "auto", reasoning_effort: value("reasoning-effort") || "auto",
  max_rounds: Number($("max-rounds").value), max_retries: Number($("max-retries").value), request_timeout_seconds: Number($("request-timeout-seconds").value), max_context_threshold: Number($("max-context-threshold").value),
  compaction_output_max_tokens: Number($("compaction-output-max-tokens").value),
  // Shell and Swarm are enabled exclusively by their permission categories.
  enable_shell: Boolean(currentProfile?.effective?.enable_shell), enable_swarm: Boolean(currentProfile?.effective?.enable_swarm),
  max_swarm_agents: Number($("max-swarm-agents").value),
  session_memory_search_sessions: selectedMemorySessions(), session_memory_read_sessions: selectedMemorySessions(),
  session_artifact_search_sessions: selectedMemorySessions(), session_artifact_open_sessions: selectedMemorySessions(),
});
const agentSettingsIds = ["system-prompt", "temperature", "max-tokens", "thinking-mode", "reasoning-effort", "max-rounds", "max-retries", "request-timeout-seconds", "max-context-threshold", "compaction-output-max-tokens", "context-keep-recent", "context-handler", "max-swarm-agents", "session-memory-sessions"];
/** Fields that describe the selected connector, not the run profile. */
const connectorFieldIds = ["provider", "model", "api-url"];
function persistedFields(ids) { return Object.fromEntries(ids.map(id=>[id.replaceAll("-","_"), $(id).value])); }
/* Provider, model and endpoint are the selected connector's own fields: 保存
   writes them into the connector record. The per-session default connector is
   stored through /preferences, so it never leaks into the run-profile schema. */
function profileSettings(overrides={}) {
  const effective={...(currentProfile?.effective || {})};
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
  system_prompt: $("system-prompt").value,
  temperature: Number($("temperature").value), max_tokens: Number($("max-tokens").value),
  thinking_mode: value("thinking-mode") || "auto", reasoning_effort: value("reasoning-effort") || "auto",
  max_rounds: Number($("max-rounds").value), max_retries: Number($("max-retries").value), request_timeout_seconds: Number($("request-timeout-seconds").value),
  max_context_threshold: Number($("max-context-threshold").value), compaction_output_max_tokens: Number($("compaction-output-max-tokens").value), context_keep_recent: Number($("context-keep-recent").value), max_swarm_agents: Number($("max-swarm-agents").value),
  // Falls back to the stored value so a save raised before the handler catalog
  // is rendered cannot overwrite the user's choice with an empty string.
  context_handler: value("context-handler") || currentProfile?.effective?.context_handler || "",
  context_handler_settings: collectContextSettings(),
  session_memory_search_sessions: selectedMemorySessions(), session_memory_read_sessions: selectedMemorySessions(),
  session_artifact_search_sessions: selectedMemorySessions(), session_artifact_open_sessions: selectedMemorySessions(),
  ...overrides,
}; }function profilePayload(overrides={}) { return {settings: profileSettings(overrides)}; }
function profileUrl() { const target=profileWorkspaceId||sessionId; return $("profile-scope")?.value==="global"?"/api/settings/run-profile":`/api/sessions/${encodeURIComponent(target)}/run-profile`; }
async function saveSessionConnectorPreference(id, target=sessionId) {
  if(!target || $("profile-scope")?.value==="global") return;
  await saveSessionPreferences(target, {default_connector_id: id || null});
}
function applyProfile(profile) { const settings=profile.effective||{}; currentProfile=profile; agentSettingsIds.forEach(id=>{const key=id.replaceAll("-","_");const element=$(id);if(element&&settings[key]!==undefined)element.value=settings[key];}); const status=$("profile-status"),scope=$("profile-scope"),target=profileWorkspaceId||sessionId,targetName=workspaceController.getSessions().find(item=>item.id===target)?.name||target; if(status)status.innerHTML=scope?.value==="global"?"<b>全局默认</b> · 新 Agent 会继承这些值。":profile.inherits_default?`<b>${escapeHtml(targetName)} · 继承全局默认</b> · 有效值由默认档案提供。`:`<b>${escapeHtml(targetName)} · Coordinator 覆盖</b> · 正在编辑该会话的完整 Agent 档案。`; renderToolPermissions(settings.tool_permissions||{}); renderMemorySessionPicker(); composerScope?.refresh(); }
async function persistSettings(overrides={}) { return settingsController.persist(overrides); }
async function restoreSettings() { if(!$("profile-scope"))return; if($("profile-scope").value!=="global" && !(profileWorkspaceId||sessionId))return; return settingsController.restore(); }function bindSettingsPersistence() {
  /** Persist only completed field changes, leaving live typing responsive. */
  agentSettingsIds.forEach((id) => {
    $(id)?.addEventListener("change", () => {
      persistSettings().catch((error) => trace("保存运行档案失败", error.message));
    });
  });
  // A completed edit of the connector's own fields is a pending connector
  // change rather than a profile change: it reaches disk through 保存 alone.
  connectorFieldIds.forEach((id) => $(id).addEventListener("change", markConnectorDirty));
}
let toolRegistryGroups = [];
const TOOL_ICONS = { knowledge:"⌘", planning:"✓", file_discovery:"⌕", shell:"›_", swarm:"✦", turn_control:"■" };

async function loadToolRegistry() {
  /** Load backend-registered capabilities instead of maintaining UI-only tools. */
  const catalog = await settingsController.loadTools();
  toolRegistryGroups = (catalog.categories || []).map((category) => ({
    id: category.id, icon: TOOL_ICONS[category.id] || "◇", title: category.title,
    note: category.description,
    tools: (category.tools || []).map((tool) => [tool.id, tool.title, tool.description]),
  }));
  if (currentProfile) renderToolPermissions(currentProfile.effective?.tool_permissions || {});
  composerScope?.refresh();
}

function renderToolPermissions(policy) {
  /** Render readable category cards while retaining the category-and-tool policy contract. */
  const target = $("tool-permissions");
  if (!target) return;
  const categories = policy.categories || {};
  const tools = policy.tools || {};
  target.className = "permission-cards";
  const availableGroups = toolRegistryGroups;
  target.innerHTML = `<aside class="permission-summary"><span>权限规则</span><p>类别和单工具必须同时开启。此列表只显示当前后端已注册的工具。</p></aside>${availableGroups.map((group) => {
    const enabled = categories[group.id] === true;
    return `<section class="permission-card ${enabled ? "is-enabled" : "is-disabled"}"><header><span class="permission-icon">${group.icon}</span><div><h4>${group.title}</h4><p>${group.note}</p></div><label class="permission-master"><input type="checkbox" data-permission-category="${group.id}" ${enabled ? "checked" : ""}/><span>启用类别</span></label></header><div class="permission-tool-list">${group.tools.map(([id, title, note]) => `<label class="permission-tool"><span><strong>${title}</strong><small>${note}</small></span><input type="checkbox" data-permission-tool="${id}" ${tools[id] === true ? "checked" : ""} aria-label="${title}"/></label>`).join("")}</div></section>`;
  }).join("")}`;
  target.querySelectorAll("input").forEach((input) => input.addEventListener("change", () => {
    const patch = input.dataset.permissionCategory ? { category: input.dataset.permissionCategory, enabled: input.checked } : { tool: input.dataset.permissionTool, enabled: input.checked };
    applyToolPermission(patch).catch((error) => trace("保存工具权限失败", error.message));
  }));
}

/**
 * Write one permission change into the session's run profile.
 *
 * The Agent settings grid and the composer's tool panel are two editors for one
 * value, so both hand their change here and the applied profile re-renders
 * whichever surface is on screen. Each call reads the stored policy rather than
 * a render-time snapshot, so two quick toggles cannot drop one another.
 *
 * @param {{category?: string, tool?: string, enabled: boolean}} patch Change to
 *   apply; a category also aligns every tool it owns, since a tool is allowed
 *   only while its category is.
 * @returns {Promise<void>} Resolves once the profile round-trip is applied.
 */
async function applyToolPermission({ category = "", tool = "", enabled = false } = {}) {
  const stored = currentProfile?.effective?.tool_permissions || {};
  const next = { categories: { ...(stored.categories || {}) }, tools: { ...(stored.tools || {}) } };
  if (category) {
    next.categories[category] = enabled;
    for (const [toolId] of toolRegistryGroups.find((group) => group.id === category)?.tools || []) next.tools[toolId] = enabled;
  } else if (tool) next.tools[tool] = enabled;
  await settingsController.persist({ tool_permissions: next });
}
function setStatus(text, state="idle") { const el=$("status"); el.dataset.runtimeText=String(text ?? ""); el.textContent=translateRuntime(text); el.className=`status ${state}`; }
function providerLabel(provider) { return provider===KIMI_CODE_PROVIDER ? "Kimi Code" : provider; }
function updateProviderHint() { const hint=$("provider-hint"); const isKimi=$("provider").value===KIMI_CODE_PROVIDER; hint.hidden=!isKimi; hint.textContent=isKimi ? "已使用 Kimi Code 的 OpenAI 兼容接口。请填写 Kimi Code Console 创建的 API Key；它不能与 Kimi 开放平台 Key 混用。该模型只接受温度 1，已自动锁定。" : ""; }
function applyProviderPreset() { const isKimi=$("provider").value===KIMI_CODE_PROVIDER; if(!isKimi) { updateProviderHint(); return; } const apiUrl=$("api-url"), model=$("model"); if(!apiUrl.value.trim() || apiUrl.value.trim()==="https://api.openai.com/v1") apiUrl.value=KIMI_CODE_BASE_URL; if(!model.value.trim() || model.value.trim()==="gpt-4.1-mini") model.value=KIMI_CODE_DEFAULT_MODEL; updateProviderHint(); }
function updateModelSummary() { $("model-label").textContent=$("model").value.trim() || t("settings.modelConfig"); $("provider-label").textContent=$("provider").options[$("provider").selectedIndex]?.text || "OpenAI compatible"; updateProviderHint(); }
/** Return explicitly selected, non-current session IDs for run-scoped memory grants. */
function selectedMemorySessions() { return [...new Set($("session-memory-sessions").value.split(",").map(value=>value.trim()).filter(value=>value && value !== sessionId))]; }
/** Render searchable session choices and removable selections without exposing session content. */
function renderMemorySessionPicker() { const options=$("session-memory-options"), selected=$("session-memory-selected"), search=$("session-memory-search"); if(!options || !selected || !search) return; const chosen=selectedMemorySessions(), query=search.value.trim().toLowerCase(); const candidates=workspaceController.getSessions().filter(item=>item.id !== sessionId && (`${item.name} ${item.id}`).toLowerCase().includes(query)); selected.innerHTML=chosen.length ? chosen.map(id=>{const item=workspaceController.getSessions().find(candidate=>candidate.id===id); return `<button type="button" class="memory-session-chip" data-memory-session="${escapeHtml(id)}">${escapeHtml(item?.name || id)} ×</button>`;}).join("") : '<span class="memory-session-empty">未授权其他会话</span>'; options.innerHTML=candidates.length ? candidates.map(item=>`<button type="button" class="memory-session-option ${chosen.includes(item.id)?"selected":""}" data-memory-session="${escapeHtml(item.id)}"><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.id)}</small></button>`).join("") : '<p class="memory-session-empty">没有匹配的会话</p>'; document.querySelectorAll("[data-memory-session]").forEach(button=>button.addEventListener("click",()=>{const id=button.dataset.memorySession; const next=chosen.includes(id) ? chosen.filter(value=>value!==id) : [...chosen,id]; $("session-memory-sessions").value=next.join(","); persistSettings(); renderMemorySessionPicker();})); }
const imageComposer = createImageComposer({
  input: $("message"), picker: $("image-picker"), button: $("attach-image"),
  previews: $("image-previews"), feedback: $("image-feedback"), dropTarget: $("composer"),
  isRunning: () => runActive, resize: resizeComposer,
  upload: async (id, file) => {
    return uploadSessionImage(id, file);
  },
});
const fileComposer = createFileComposer({ picker: $("file-picker"), button: $("attach-file"), previews: $("image-previews"), feedback: $("image-feedback"), isRunning: () => runActive });
const composerAdd=initComposerAdd({button:$("composer-add"),panel:$("composer-add-panel"),onOpen:()=>{slashPalette?.close();composerScope?.close();}});

const chatView = createChatView({ getAgentLabel: () => selectedAgent, getSessionId: () => sessionId, onFollowChange: setScrollToBottomVisible });
const traceView = createTraceView();
const streamController = createStreamController({ chatView });
const runStreamController = createRunStreamController({
  getSessionId: () => sessionId,
  isRunActive: () => runActive,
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
const workspaceController = createWorkspaceController();
const sessionController = createSessionController({
    workspace: workspaceController,
    getElements: () => ({ select: $("workspace"), recent: $("recent-sessions"), pinned: $("pinned-items") }),
    hydrateIcons,
    renderMemorySessionPicker: () => renderMemorySessionPicker(),
    onListRendered: () => { $("agent-search")?.addEventListener("input",filterAgentNavigation); renderAgentSelector(currentAgents); filterRecentSessions($("session-filter").value); navigationPanel?.refresh(); },
    onSelectProject: (projectId) => selectProject(projectId),
    onToggleProject: (projectId) => toggleProject(projectId),
    onPin: (type, id, pinned) => toggleNavigationPin(type, id, pinned),
    onReorderPins: (items) => reorderNavigationPins(items),
    onOpenProjectNotes: () => openProjectNotes(),
    onDeleteProject: (projectId, projectName) => deleteProject(projectId, projectName),
    onMoveSession: (sessionId, sessionName) => openMoveSessionDialog(sessionId, sessionName),
    onSelect: (id) => switchSession(id).catch((error) => {
        setStatus(`会话切换失败：${error.message}`, "error");
        trace("会话切换失败", error.message);
    }),
    onOpen: (id) => openSessionWorkspace(id).catch((error) => trace("无法打开工作目录", error.message)),
    onDelete: (id, name) => deleteSession(id, name).catch((error) => {
        setStatus(`删除失败：${error.message}`, "error");
        trace("删除失败", error.message);
    }),
});
navigationPanel = createNavigationPanel({
 root: $("navigation-panel"),
 backdrop: $("navigation-panel-backdrop"),
 getSnapshot: () => ({
 sessions: workspaceController.getSessions(),
 projects: workspaceController.getProjects(),
 pins: workspaceController.getPins(),
 selectedSessionId: workspaceController.getSelectedSessionId(),
 activeGroupId: workspaceController.getActiveGroupId(),
 currentSessionId: sessionId,
 agents: currentAgents,
 selectedAgent,
 graphEdges: currentRunGraph.edges || [],
 agentState: (agentId) => agentStateView(agentId),
 }),
 onSelectProject: (projectId) => selectProject(projectId),
 onSelectSession: (id) => switchSession(id).catch((error) => {
 setStatus(`会话切换失败：${error.message}`, "error");
 trace("会话切换失败", error.message);
 }),
 onSelectAgent: (agentId) => selectAgent(agentId).catch((error) => trace("Agent会话加载失败", error.message)),
 onNewSession: () => $("new-workspace")?.click(),
 onNewProject: () => $("new-project")?.click(),
 onOpenHub: () => $("open-external-agent-hub")?.click(),
 onOpenSettings: () => $("open-settings")?.click(),
 onToggleTheme: () => $("theme-toggle")?.click(),
});
const connectorController = createConnectorController({
  getSelectedId: () => connectorId,
  setSelectedId: (value) => { connectorId = value; },
  setChoices: (value) => { connectorChoices = value; },
  getSelect: () => $("connector"),
  buildPayload: (name) => connectorPayload(name),
  applyConnector: () => updateModelSummary(),
  clearConnectorFields: () => updateModelSummary(),
  savePreference: (id) => saveSessionConnectorPreference(id),
  refreshComposer: () => { composerScope?.refresh(); connectorWorkspace?.refresh(); },
});
const pluginController = createPluginController({
  getStatuses: () => pluginStatuses,
  setStatuses: (value) => { pluginStatuses = value; },
  getSelectedKey: () => selectedPluginKey,
  setSelectedKey: (value) => { selectedPluginKey = value; },
  keyForPlugin: pluginKey,
  labelPermission: pluginPermissionLabel,
  confirm: confirmPluginLifecycle,
  loadPluginAssets: () => loadPlugins(),
  unloadPluginAsset: (name) => unloadPlugin(name),
});
const mcpController = createMcpController({
  getSessionId: () => sessionId,
  hasSession: hasSelectedSession,
});
const settingsController = createSettingsController({
  getProfileUrl: () => profileUrl(),
  getProfilePayload: (overrides) => profilePayload(overrides),
  applyProfile,
  applySessionConnector: async () => {
    renderContextHandlerOptions();
    const target = profileWorkspaceId || sessionId;
    if (target && $("profile-scope")?.value !== "global") {
      try {
        const preferences = await settingsController.loadPreferences(target);
        connectorId = preferences.default_connector_id || "";
      } catch (error) {
        trace("加载会话连接器偏好失败", error.message);
      }
    }
    return target;
  },
  onContextHandlers: ({ handlers } = {}) => {
    contextHandlerSpecs = Array.isArray(handlers) ? handlers : [];
    renderContextHandlerOptions();
  },
});
const runController = createRunController({ getSessionId: () => sessionId });
const inspectorController = createInspectorController({
  activity: $(".activity"),
  initialPanel: activeInspectorPanel,
  loaders: {
    "inspector-plan": loadPlan,
    "inspector-agents": loadInspectorAgents,
    "inspector-trace": () => loadTrace(true),
    "inspector-usage": loadUsage,
    "inspector-notes": () => notesView.refresh(),
  },
  onChange: (panel) => { activeInspectorPanel = panel; },
  onError: (error) => trace("检查器加载失败", error.message),
});
const agentStateController = createAgentStateController({
  getSessionId: () => sessionId,
  getGraph: () => currentRunGraph,
  getRunActive: () => runActive,
});
/** Append a single transcript turn live (real-time path). */
/** Normalize live tool lifecycle data while preserving structured results for chat rendering. */
function liveTools(data) { const calls=data?.tool_calls||[]; if(!Array.isArray(calls)) return []; return calls.filter(item=>item && typeof item==="object").map(item=>({call_id:item.call_id,stream_call_id:item.stream_call_id,name:String(item.name||"unknown"), arguments:item.args??item.arguments??{}, result:item.result??item.output??"", duration_ms:Number.isFinite(Number(item.duration_ms)) ? Number(item.duration_ms) : null})); }
/** Append one completed turn with its per-round observation metadata intact. */
function appendMessage(role, content, reasoning="", tools=[], agentName="", usage=null, modelDurationMs=null, roundDurationMs=null, timestamp=null) { if(role === "steer") return appendSteerMessage(content); chatView.append({role,content,reasoning,tools,usage,model_duration_ms:modelDurationMs,round_duration_ms:roundDurationMs,duration_ms:roundDurationMs,timestamp},agentName); }
const renderStreamDelta = (agent, data) => streamController.updateDelta(agent, data);
const renderStreamTool = (agent, data, status) => streamController.updateTool(agent, data, status);
const discardStream = (agent, round) => streamController.discard(agent, round);
const settleStream = (agent, round) => streamController.settle(agent, round);
const discardAgentStreams = (agent) => streamController.discardAgent(agent);
/** Display a durable run failure in the chat pane without hiding prior work. */
function appendRunErrorBlock(title, message, rawContent="") { chatView.appendError(title, message, rawContent); }
/** Render one durably applied steering message beside the original user input. */
function upsertSteering(record) { if(!record?.id)return; steeringRecords.set(record.id,record); chatView.upsertSteer(record); }
/** Load the canonical session transcript using the same detailed message UI. */
/** Bulk-render a transcript into #chat in a single layout pass. */
function messageForChat(message) {
  // Durable history names its completion time `created_at`; live lifecycle
  // events name it `timestamp`.  The renderer intentionally receives one
  // stable shape regardless of where the message came from.
  return {
    ...message,
    timestamp: message.timestamp ?? message.created_at ?? null,
    duration_ms: message.duration_ms ?? message.round_duration_ms ?? null,
  };
}
function renderMessagesInto(messages, assistantLabel="coordinator") { chatView.render(messages.map(messageForChat), assistantLabel); }
/** Restore the accessible history control if an older cached view removed it. */
function ensureLoadMoreMessagesButton() { let button=$("load-more-messages"); if(button)return button; button=document.createElement("button"); button.id="load-more-messages"; button.className="load-more-messages"; button.type="button"; button.textContent="加载更早消息"; $("chat").prepend(button); return button; }
/** Show the transcript "scroll to bottom" button only while the reader is above the end. */
function setScrollToBottomVisible(following) { const button=$("scroll-to-bottom"); if(button) button.hidden=following; }
function setMessageHistoryButton(hasMore, text="加载更早消息") { const button=ensureLoadMoreMessagesButton(); button.hidden=!hasMore; button.textContent=text; return button; }
async function loadAllAgentBehavior(snapshot) {
  // Replace the template welcome immediately so a slow history request cannot
  // make a selected Session look unopened.
  renderMessagesInto([] , "coordinator");
  try {
    const page=await listMessages(snapshot.session,{agent:snapshot.agent});
    if(snapshot.generation!==historyGeneration||snapshot.session!==sessionId||snapshot.agent!==selectedAgent)return;
    messagesBefore=page.next_cursor ?? null;
    steeringRecords.clear();
    renderedRoundEvents.clear();
    pendingRoundTools.clear();
    renderMessagesInto(page.messages || [], "coordinator");
    (page.steering||[]).forEach(upsertSteering);
    setMessageHistoryButton(Boolean(page.has_more));
  } catch (error) {
    if(snapshot.generation===historyGeneration&&snapshot.session===sessionId) {
      chatView.appendError("历史加载失败", error.message);
    }
    throw error;
  }
}
function trace(title, message="", data=null, kind="") { traceView.append(title, message, data, kind); }
function tracePayload(event, position="prepend") { traceView.appendEvent(event, position); }
/** Present one server-initiated sampling or elicitation request for approval. */
function openMcpApproval(event) { $("mcp-approval-id").value=event.id; $("mcp-approval-remember").checked=false; const details=event.details||{}; $("mcp-approval-summary").textContent=`${event.server} 请求 ${event.capability} · Agent ${event.agent}${details.max_tokens?` · 最多 ${details.max_tokens} tokens`:""}`; const fields=Array.isArray(details.fields)?details.fields:[]; $("mcp-approval-fields").innerHTML=fields.map(name=>`<label>${escapeHtml(name)}<input data-mcp-elicit-field="${escapeHtml(name)}" autocomplete="off" /></label>`).join(""); $("mcp-approval-dialog").showModal(); }
/** Submit a decision; elicited values travel only in this response body. */
async function answerMcpApproval() { throw new Error("MCP approval is not available in the Session console"); }
function updateHeaderMetrics(data) { if (!data) return; $("header-tokens").textContent=data.usage?.total ?? data.total ?? "—"; if(data.duration_ms) $("header-duration").textContent=`${(data.duration_ms/1000).toFixed(1)}s`; }
function setRunning(running) { runActive=running; updateStopAvailability(); slashPalette?.close(); const composer=$("composer"), input=$("message"), hint=$("steer-hint"); composer.classList.toggle("steer-mode", running); if(hint) hint.hidden=!running; input.placeholder=running ? t("runtime.adjustPlaceholder") : t("composer.placeholder"); if(running){ resizeComposer(); setSteerStatus(t("runtime.steering")); input.focus(); } const guidance=$("run-guidance"); if(running && !guidance){const panel=document.createElement("aside");panel.id="run-guidance";panel.className="run-guidance";panel.innerHTML="<strong>Agent 正在执行</strong><span>可在右侧查看工具调用与用量。</span><span>停止会在当前模型与工具步骤完成后生效。</span><span>强行停止会中断当前模型请求，并立即终止已注册的 Shell 工具进程。</span><span>切换工作空间不会中断后台任务，结果会保存在原会话。</span><span>运行中可直接在输入框发送调整指令，Agent 会在安全的轮次边界应用。</span>"; $("chat").append(panel);} if(!running) guidance?.remove(); }
let steerStatusTimer = null;
let steerHintText = "运行中 — 指令会在安全的轮次边界生效";
onLocaleChange(() => { steerHintText = t("runtime.steering"); if (runActive) setSteerStatus(steerHintText); });
function setSteerStatus(text, state="") { const el=$("steer-status"); if(!el) return; const hint=el.closest(".steer-hint"); el.textContent=text; el.className=state ? `steer-status ${state}` : "steer-status"; if(hint) hint.className=`steer-hint ${state || ""}`.trim(); clearTimeout(steerStatusTimer); if(state) steerStatusTimer=setTimeout(()=>{ el.textContent=steerHintText; el.className="steer-status"; if(hint) hint.className="steer-hint"; }, 6000); }
async function sendSteer(message) { const receipt=await runController.control({agent_id:selectedAgent,action:"steer",message,reason:"user_steer"}); const target=selectedAgent==="all"?"全部活跃 Agent":selectedAgent; setSteerStatus(`已发送给 ${target}（${(receipt.target_agents||[]).length} 个目标）`,"applied"); }
/** Load every session into the select and independently scrollable quick list. */
function setWorkspaceIndicator(id,status) { const item=document.querySelector(`[data-session-id="${CSS.escape(id)}"]`); if(!item)return; item.dataset.status=status; item.title=`会话状态：${({idle:"待机",running:"运行中",error:"错误",done:"已完成"})[status]||"待机"}`; }
async function loadWorkspaces(selected=sessionId) {
    const result = await workspaceController.refresh(selected);
    if (result.stale) return result;
    if (!result.sessions.length) {
        applySelectedSession(null);
        localStorage.removeItem("llmfetcherSession");
        sessionController.renderEmpty();
        imageComposer.setSession(null);
        return result;
    }
    applySelectedSession(result.selectedId);
    if (!profileWorkspaceId) profileWorkspaceId = result.selectedId;
    localStorage.llmfetcherSession = result.selectedId;
    imageComposer.setSession(result.selectedId);
    sessionController.render();
    return result;
}
function applySelectedSession(value) {
    if (sessionId !== value) {
        selectedAgent = "all";
        currentAgents = [];
        currentRunGraph = {kind:"angelus.run-graph",state:"idle",nodes:[],edges:[]};
    }
    sessionId = value;
    notesView.setSession(value);
}
function selectProject(projectId) {
    if (!workspaceController.selectGroup(projectId)) return;
    sessionController.render();
    const project = workspaceController.getProjects().find((item) => item.id === projectId);
    trace("已切换项目组", project ? project.name : (projectId === UNASSIGNED_GROUP ? t("nav.unassigned") : projectId));
}
function toggleProject(projectId) {
    workspaceController.toggleGroup(projectId);
    sessionController.render();
}
async function toggleNavigationPin(targetType, targetId, pinned = true) {
    try {
        await workspaceController.setPin(targetType, targetId, pinned);
        sessionController.render();
    } catch(error) {
        setStatus(`置顶操作失败：${error.message}`, "error");
        trace("置顶失败", error.message);
    }
}
async function reorderNavigationPins(items) {
    try {
        await workspaceController.reorderPins(items);
        sessionController.render();
    } catch(error) {
        setStatus(`调整置顶顺序失败：${error.message}`, "error");
        trace("调整置顶顺序失败", error.message);
    }
}
async function deleteProject(projectId, projectName="") {
    if (!projectId || projectId === UNASSIGNED_GROUP) return;
    if (!window.confirm(`删除项目组「${projectName || projectId}」？项目组笔记等 Angelus数据会被移除；会话工作目录不受影响。此操作不可恢复。`)) return;
    try {
        await workspaceController.deleteProject(projectId);
        sessionController.render();
        trace("已删除项目组", projectName || projectId);
    } catch (error) {
        setStatus(`删除项目组失败：${error.message}`, "error");
        trace("删除项目组失败", error.message);
    }
}
function openProjectNotes() {
  notesView.setScope?.("project");
  selectInspectorPanel("inspector-notes", false, true);
}
function filterRecentSessions(query="") {
  const normalized = query.trim().toLocaleLowerCase();
  document.querySelectorAll("#recent-sessions .project-group").forEach((group) => {
    const projectMatches = Boolean(normalized) && (group.dataset.projectName || "").toLocaleLowerCase().includes(normalized);
    let visibleSessions =0;
    group.querySelectorAll(".recent-session").forEach((row) => {
      const sessionText = `${row.dataset.sessionName || ""} ${row.dataset.sessionId || ""}`.toLocaleLowerCase();
      const matched = !normalized || projectMatches || sessionText.includes(normalized);
      row.hidden = !matched;
      if (matched) visibleSessions +=1;
    });
    const notesLink = group.querySelector(".project-notes-link");
    if (notesLink) notesLink.hidden = Boolean(normalized) && !projectMatches;
    group.hidden = Boolean(normalized) && !projectMatches && visibleSessions ===0;
  });
  const pinned = $("pinned-items");
  if (!pinned) return;
  let visiblePins =0;
  pinned.querySelectorAll(".pinned-item").forEach((item) => {
    const matched = !normalized || (item.dataset.searchText || "").toLocaleLowerCase().includes(normalized);
    item.hidden = !matched;
    if (matched) visiblePins +=1;
  });
  const section = pinned.closest(".pinned-section");
  const totalPins = pinned.querySelectorAll(".pinned-item").length;
  if (section) section.hidden = totalPins ===0 || (Boolean(normalized) && visiblePins ===0);
}
/** Mark the connector editor as carrying changes 保存 has not written yet. */
function markConnectorDirty() { connectorWorkspace?.markDirty(); }
/** Binding a saved connector never replaces the independent editor draft. */
async function selectConnector(id, {persist=true}={}) {
  if(persist) await saveSessionConnectorPreference(id || "");
  connectorId=id || "";
  const select=$("connector"); if(select) select.value=connectorId;
  composerScope?.refresh(); connectorWorkspace?.refresh();
}
async function loadConnectors(selected=connectorId) {
  pendingConnectorLoads += 1;
  connectorsLoading = true;
  composerScope?.refresh();
  try { return await connectorController.load(selected); }
  finally { connectorsLoading = --pendingConnectorLoads > 0; composerScope?.refresh(); connectorWorkspace?.refresh(); }
}
function connectorPayload(name) { return {name, provider:value("provider"), model:value("model"), api_url:value("api-url"), api_key:$("api-key").value}; }
/** Open the connector workspace without overwriting any unsaved draft. */
function openSettings(section="connection") { const dialog=$("settings-dialog"); showSettingsSection(section); if(!dialog.open) dialog.showModal(); restoreSettings().then(()=>loadConnectors(connectorId)).catch(error=>trace("加载设置失败",error.message)); }
function openConnectorDialog() { openSettings("connection"); connectorWorkspace?.newDraft(); }
async function openAgentProfile(targetSessionId) { profileWorkspaceId=targetSessionId; $("profile-scope").value="agent"; await restoreSettings(); await loadConnectors(connectorId); openSettings("agent"); }
function showSettingsSection(section) { document.querySelectorAll("[data-settings-panel]").forEach(panel=>panel.classList.toggle("active",panel.dataset.settingsPanel===section)); document.querySelectorAll("[data-settings-section]").forEach(button=>{const active=button.dataset.settingsSection===section; button.classList.toggle("active",active); button.setAttribute("aria-selected",String(active));}); if(!legacyIntegrationApisAvailable && (section==="plugins" || section==="mcp")){ const panel=document.querySelector(`[data-settings-panel="${section}"]`); panel?.querySelectorAll("button,input,select,textarea").forEach(control=>{control.disabled=true;}); if(section==="plugins") setPluginFeedback("插件 API 尚未接入当前 Session 后端。","error"); else setMcpFeedback("MCP API 尚未接入当前 Session 后端。","error"); return; } if(section==="plugins") loadPluginStatuses().catch(error=>setPluginFeedback(`加载插件状态失败：${error.message}`,"error")); if(section==="mcp") loadMcpConsole().catch(error=>setMcpFeedback(`加载失败：${error.message}`,"error")); }
function setPluginFeedback(text="", state="") { const el=$("plugin-settings-feedback"); if(!el)return; el.textContent=text; el.className=state ? `plugin-settings-feedback ${state}` : "plugin-settings-feedback"; }
function pluginStateLabel(state) { return ({active:"已加载", discovered:"已发现", blocked:"已阻塞", error:"错误", inactive:"未加载"})[state] || state || "未知"; }
function pluginSettingsRegistration(name) { return window.Angelus?.getRegisteredSettings?.().find(item=>item?.plugin===name) || null; }
function pluginKey(plugin) { return plugin.id || plugin.name || ""; }
function renderPluginStatusList() { const list=$("plugin-status-list"); if(!list)return; if(!pluginStatuses.length) { list.innerHTML='<p class="empty">未发现插件。</p>'; $("plugin-settings-detail").innerHTML='<p class="empty">将插件放入受控目录后会在这里显示状态与可用操作。</p>'; return; } if(!pluginStatuses.some(item=>pluginKey(item)===selectedPluginKey)) selectedPluginKey=pluginKey(pluginStatuses[0]); list.innerHTML=pluginStatuses.map(plugin=>{ const key=pluginKey(plugin); const selected=key===selectedPluginKey; const detail=[pluginStateLabel(plugin.state), plugin.registered ? (plugin.enabled ? "已启用" : "未启用") : "未加入工作台"].join(" · "); return `<button type="button" class="plugin-status-card ${selected?"selected":""}" data-plugin-key="${escapeHtml(key)}"><i class="plugin-status-dot ${escapeHtml(plugin.state||"")}"></i><span><strong>${escapeHtml(plugin.name||"未命名插件")}</strong><small>${escapeHtml(detail)} · v${escapeHtml(plugin.version||"—")}</small></span></button>`; }).join(""); list.querySelectorAll("[data-plugin-key]").forEach(button=>button.addEventListener("click",()=>selectPluginSettings(button.dataset.pluginKey))); if(selectedPluginKey) selectPluginSettings(selectedPluginKey); }
async function loadPluginStatuses() { await pluginController.loadStatuses(); renderPluginStatusList(); const active=pluginStatuses.filter(item=>item.state==="active" && item.enabled).length; setPluginFeedback(pluginStatuses.length ? `${pluginStatuses.length} 个已发现 · ${active} 个已加载` : "未发现插件"); }
function pluginPermissionLabel(permission) { return typeof permission==="object"&&permission ? `${permission.action}:${permission.scope}` : String(permission); }
function pluginPermissionsNote(plugin) { const requested=Array.isArray(plugin.permissions_requested)?plugin.permissions_requested:[]; const granted=Array.isArray(plugin.permissions_granted)?plugin.permissions_granted:[]; if(!requested.length)return "该插件未声明额外能力。"; const grantedKeys=new Set(granted.map(pluginPermissionLabel)); const missing=requested.filter(item=>!grantedKeys.has(pluginPermissionLabel(item))); return missing.length ? `加载时需要确认 ${missing.map(pluginPermissionLabel).join("、")} 权限。` : `已授予权限：${requested.map(pluginPermissionLabel).join("、")}。`; }
function pluginLifecycleControls(plugin) { if(plugin.state==="error")return `<div class="plugin-lifecycle"><p>此插件的 manifest 未通过校验，不能加入或加载。请先修复上方显示的验证错误。</p></div>`; if(!plugin.id)return `<div class="plugin-lifecycle"><p>此插件已在受控目录中发现，但尚未加入本机工作台。加入不会执行代码；之后可查看设置并按权限确认加载。</p><button type="button" class="plugin-lifecycle-button register" data-plugin-action="register">加入工作台</button></div>`; const active=plugin.state==="active" && plugin.enabled; const action=active ? "unload" : "load"; const label=active ? "卸载插件" : "加载插件"; const hint=active ? "卸载会停止插件并移除其前端面板；源码和设置会保留。" : pluginPermissionsNote(plugin); return `<div class="plugin-lifecycle"><p>${escapeHtml(hint)}</p><button type="button" class="plugin-lifecycle-button ${action}" data-plugin-action="${action}">${label}</button></div>`; }
function bindPluginLifecycleControls(plugin) { const button=document.querySelector("[data-plugin-action]"); if(button) button.addEventListener("click",()=>changePluginLifecycle(plugin,button.dataset.pluginAction)); }
function pluginThemeControls(plugin) { const themes=Array.isArray(plugin.themes)?plugin.themes:[]; if(plugin.kind!=="theme_pack"||!themes.length)return ""; const selected=localStorage.getItem("angelusPluginTheme")||""; return `<div class="plugin-theme-controls"><label>皮肤<select id="plugin-theme-choice">${themes.map(theme=>{const key=`plugin:${plugin.name}:${theme.id}`;return `<option value="${escapeHtml(theme.id)}" ${key===selected?"selected":""}>${escapeHtml(theme.title)} · ${escapeHtml(theme.mode)}</option>`;}).join("")}</select></label><button id="apply-plugin-theme" type="button">应用皮肤</button></div>`; }
function renderPluginSettingsFields(schema, settings) { return schema.map(field=>{const current=settings[field.key]??field.default??"", key=escapeHtml(field.key), title=escapeHtml(field.title||field.key), desc=field.description?`<em>${escapeHtml(field.description)}</em>`:"", placeholder=field.placeholder?`placeholder="${escapeHtml(field.placeholder)}"`:""; if(field.type==="boolean")return `<label class="plugin-setting-field"><input data-plugin-setting="${key}" type="checkbox" ${current===true?"checked":""} /> ${title}${desc}</label>`; if(Array.isArray(field.enum)&&field.enum.length)return `<label class="plugin-setting-field">${title}${desc}<select data-plugin-setting="${key}">${field.enum.map(item=>`<option value="${escapeHtml(String(item))}" ${String(item)===String(current)?"selected":""}>${escapeHtml(String(item))}</option>`).join("")}</select></label>`; if(field.type==="string"&&field.format==="textarea")return `<label class="plugin-setting-field">${title}${desc}<textarea data-plugin-setting="${key}" ${placeholder}>${escapeHtml(String(current))}</textarea></label>`; const type=field.type==="string"?(field.format==="uri"?"url":"text"):"number"; return `<label class="plugin-setting-field">${title}${desc}<input data-plugin-setting="${key}" type="${type}" value="${escapeHtml(String(current))}" ${placeholder} ${field.minimum!==null&&field.minimum!==undefined?`min="${field.minimum}"`:""} ${field.maximum!==null&&field.maximum!==undefined?`max="${field.maximum}"`:""} ${field.type==="number"?"step=\"any\"":""} /></label>`; }).join(""); }
function bindPluginTheme(plugin) { const button=$("apply-plugin-theme"), choice=$("plugin-theme-choice"); if(!button||!choice)return; button.addEventListener("click",()=>{const theme=(plugin.themes||[]).find(item=>item.id===choice.value);if(!theme)return; const linkId="angelus-plugin-theme"; document.getElementById(linkId)?.remove();const link=document.createElement("link");link.id=linkId;link.rel="stylesheet";link.href=`/plugins/${encodeURIComponent(plugin.name)}/static/${encodeURIComponent(theme.asset)}`;link.addEventListener("error",()=>{link.remove();setPluginFeedback("皮肤资源加载失败，已保留当前主题。","error");});document.head.append(link);document.documentElement.dataset.theme=theme.mode;localStorage.setItem("angelusPluginTheme",`plugin:${plugin.name}:${theme.id}`);setPluginFeedback(`${theme.title} 已应用。`,`success`);}); }
function renderPluginDetail(plugin, payload={}) { const detail=$("plugin-settings-detail"); if(!detail)return; const registration=pluginSettingsRegistration(plugin.name); const title=registration?.title || `${plugin.display_name||plugin.name} 设置`; const description=registration?.description || "设置保存在本机插件注册表；工具插件在下次加载时读取。"; const heading=`<div class="plugin-detail-heading"><div><h4>${escapeHtml(title)}</h4><p>${escapeHtml(plugin.name||"插件")} · v${escapeHtml(plugin.version||"—")}</p></div><span class="plugin-state-badge ${escapeHtml(plugin.state||"")}">${escapeHtml(pluginStateLabel(plugin.state))}</span></div>`; const themes=pluginThemeControls(plugin), lifecycle=pluginLifecycleControls(plugin); if(!plugin.settings_available || !plugin.id) { const reason=plugin.error || (plugin.kind==="theme_pack" ? "选择皮肤后即可应用；主题包不执行 Python 代码。" : plugin.settings_available ? "插件尚未写入注册表，无法保存设置。" : "该插件没有声明可配置设置。") ; detail.innerHTML=`${heading}<p class="plugin-settings-note">${escapeHtml(reason)}</p>${themes}${lifecycle}`; bindPluginLifecycleControls(plugin);bindPluginTheme(plugin);return; } const schema=Array.isArray(payload.settings_schema)?payload.settings_schema:Object.values(payload.settings_schema||{}); detail.innerHTML=`${heading}<p class="plugin-settings-note">${escapeHtml(description)}</p>${themes}${lifecycle}<form id="plugin-settings-form" class="plugin-settings-editor">${renderPluginSettingsFields(schema,payload.settings||{})}<div class="plugin-settings-actions"><button type="submit">保存插件设置</button></div></form>`; $("plugin-settings-form").addEventListener("submit",event=>savePluginSettings(event,plugin,schema)); bindPluginLifecycleControls(plugin);bindPluginTheme(plugin); }
async function selectPluginSettings(key) { selectedPluginKey=key; const plugin=pluginStatuses.find(item=>pluginKey(item)===key); if(!plugin)return; document.querySelectorAll(".plugin-status-card").forEach(card=>card.classList.toggle("selected",card.dataset.pluginKey===key)); if(!plugin.settings_available || !plugin.id) { renderPluginDetail(plugin,{}); return; } try { const payload=await pluginController.settings(plugin.id); renderPluginDetail(plugin,payload); } catch(error) { $("plugin-settings-detail").innerHTML=`<p class="empty">无法读取设置：${escapeHtml(error.message)}</p>`; } }
async function savePluginSettings(event, plugin, schema) {
  event.preventDefault();
  const settings = {};
  for (const field of schema) {
    const input = document.querySelector(`[data-plugin-setting="${CSS.escape(field.key)}"]`);
    if (!input) continue;
    let value = field.type === "boolean" ? input.checked : input.value;
    if (field.type === "integer") value = Number.parseInt(value, 10);
    if (field.type === "number") value = Number(value);
    if ((field.type === "integer" || field.type === "number") && !Number.isFinite(value)) {
      setPluginFeedback(`${field.title || field.key} 必须是数字。`, "error");
      return;
    }
    settings[field.key] = value;
  }
  try {
    await pluginController.saveSettings(plugin.id, settings);
    setPluginFeedback(`${plugin.name} 的设置已保存；下次插件加载时生效。`, "success");
  } catch (error) {
    setPluginFeedback(`无法保存：${error.message}`, "error");
  }
}
function confirmPluginLifecycle(plugin, action, missing) {
  const registering = action === "register";
  const loading = action === "load";
  const message = registering
    ? `将“${plugin.name}”加入本机工作台注册表不会执行代码。之后仍需确认权限才能加载。\n\n继续吗？`
    : loading
      ? `加载“${plugin.name}”会执行插件代码。${missing.length ? `\n\n同时授予声明权限：\n${missing.map((item) => `• ${pluginPermissionLabel(item)}`).join("\n")}` : ""}\n\n继续吗？`
      : `卸载“${plugin.name}”会停止插件并移除前端贡献；源码和设置保留。\n\n继续吗？`;
  return window.confirm(message);
}
async function changePluginLifecycle(plugin, action) {
  const registering = action === "register";
  const loading = action === "load";
  const button = document.querySelector("[data-plugin-action]");
  if (button) button.disabled = true;
  try {
    await pluginController.changeLifecycle(plugin, action);
    setPluginFeedback(registering ? `${plugin.name} 已加入工作台，可继续加载。` : loading ? `${plugin.name} 已加载。` : `${plugin.name} 已卸载；插件文件和设置已保留。`, "success");
  } catch (error) {
    const verb = registering ? "加入" : loading ? "加载" : "卸载";
    setPluginFeedback(`${verb}失败：${error.message}`, "error");
    if (button) button.disabled = false;
  }
}/** Show a local outcome for managed MCP operations. */
function setMcpFeedback(text="", state="") { const el=$("mcp-feedback"); el.textContent=text; el.className=state?`plugin-settings-feedback ${state}`:"plugin-settings-feedback"; }
/** Parse one NAME=VALUE-per-line credential field without using raw JSON. */
function mcpKeyValues(id) { const result={}; $(id).value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean).forEach(line=>{const split=line.indexOf("=");if(split<1)throw new Error(`${id} 必须使用 NAME=VALUE 格式`);result[line.slice(0,split).trim()]=line.slice(split+1);});return result; }
/** Toggle fields whose shape depends on the selected MCP transport. */
function updateMcpTransportFields() { const stdio=$("mcp-transport").value==="stdio",auth=$("mcp-auth-type").value; document.querySelectorAll("[data-mcp-stdio]").forEach(el=>el.hidden=!stdio); document.querySelectorAll("[data-mcp-http]").forEach(el=>el.hidden=stdio); document.querySelectorAll("[data-mcp-bearer]").forEach(el=>el.hidden=auth!=="bearer"); document.querySelectorAll("[data-mcp-oauth]").forEach(el=>el.hidden=auth!=="oauth"); }
/** Reset the structured MCP editor for a new global server. */
function resetMcpForm() { $("mcp-server-form").reset(); $("mcp-server-id").value=""; $("delete-mcp-server").hidden=true; $("probe-mcp-server").hidden=true; $("mcp-tool-preview").innerHTML='<p class="empty">保存并测试连接后可选择工具。</p>'; updateMcpTransportFields(); }
/** Render one server plus this session's role and tool authorization. */
function selectMcpServer(serverId) { const server=mcpServersState.find(item=>item.id===serverId); if(!server){resetMcpForm();return;} const binding=mcpBindingsState.find(item=>item.server_id===server.id)||{roles:[],tools:[]}; $("mcp-server-id").value=server.id; $("mcp-name").value=server.name; $("mcp-transport").value=server.transport; $("mcp-command").value=server.command||""; $("mcp-args").value=(server.args||[]).join("\n"); $("mcp-cwd").value=server.cwd||""; $("mcp-url").value=server.url||""; $("mcp-headers").value=(server.headers||[]).map(name=>`${name}=`).join("\n"); $("mcp-env").value=(server.env||[]).map(name=>`${name}=`).join("\n"); $("mcp-auth-type").value=server.auth_type||"none"; $("mcp-bearer").value=""; $("mcp-bearer").placeholder=server.has_bearer_token?"••••••••（留空保留）":"可选"; $("mcp-oauth-authorize-url").value=server.oauth_authorize_url||""; $("mcp-oauth-token-url").value=server.oauth_token_url||""; $("mcp-oauth-client-id").value=server.oauth_client_id||""; $("mcp-oauth-client-secret").value=""; $("mcp-oauth-scopes").value=server.oauth_scopes||""; $("mcp-oauth-status").textContent=server.oauth_connected?"已连接":"未连接"; $("mcp-role-coordinator").checked=binding.roles.includes("coordinator"); $("mcp-role-worker").checked=binding.roles.includes("worker"); $("delete-mcp-server").hidden=false; $("probe-mcp-server").hidden=false; const tools=server.capabilities?.tools||[]; $("mcp-tool-preview").innerHTML=tools.length?`<strong>工具白名单</strong>${tools.map(tool=>`<label><input type="checkbox" data-mcp-tool="${escapeHtml(tool)}" ${!binding.tools.length||binding.tools.includes(tool)?"checked":""} /> ${escapeHtml(tool)}</label>`).join("")}`:'<p class="empty">尚无能力缓存，请测试连接。</p>'; updateMcpTransportFields(); }
/** Load global server metadata and current-session authorization together. */
async function loadMcpConsole() { if(!hasSelectedSession()) { resetMcpForm(); return; } const state=await mcpController.load();mcpServersState=state.servers;mcpBindingsState=state.bindings;$("mcp-server-list").innerHTML=mcpServersState.length?mcpServersState.map(server=>`<button type="button" class="plugin-status-card" data-mcp-server="${escapeHtml(server.id)}"><i class="plugin-status-dot ${server.probe?.ok?"active":server.probe?.checked_at?"error":"discovered"}"></i><span><strong>${escapeHtml(server.name)}</strong><small>${escapeHtml(server.transport)} · ${server.probe?.ok?"已连接":"未验证"}</small></span></button>`).join(""):'<p class="empty">尚未配置服务器。</p>';document.querySelectorAll("[data-mcp-server]").forEach(button=>button.addEventListener("click",()=>selectMcpServer(button.dataset.mcpServer)));if(mcpServersState.length)selectMcpServer(mcpServersState[0].id);else resetMcpForm(); }
/** Persist the current session's roles and checked tool allowlist. */
function mcpBindingPayload(serverId) { const roles=[];if($("mcp-role-coordinator").checked)roles.push("coordinator");if($("mcp-role-worker").checked)roles.push("worker");const tools=[...document.querySelectorAll("[data-mcp-tool]:checked")].map(input=>input.dataset.mcpTool);const bindings=mcpBindingsState.filter(item=>item.server_id!==serverId);if(serverId&&roles.length)bindings.push({server_id:serverId,roles,tools});return bindings; }
/** Save structured server fields, keeping masked credentials server-side. */
async function saveMcpServer(event) { event.preventDefault();const id=$("mcp-server-id").value;const payload={name:value("mcp-name"),transport:value("mcp-transport"),command:value("mcp-command"),args:$("mcp-args").value.split(/\r?\n/).map(v=>v.trim()).filter(Boolean),cwd:value("mcp-cwd"),url:value("mcp-url"),headers:mcpKeyValues("mcp-headers"),env:mcpKeyValues("mcp-env"),auth_type:value("mcp-auth-type"),bearer_token:$("mcp-bearer").value,oauth_authorize_url:value("mcp-oauth-authorize-url"),oauth_token_url:value("mcp-oauth-token-url"),oauth_client_id:value("mcp-oauth-client-id"),oauth_client_secret:$("mcp-oauth-client-secret").value,oauth_scopes:value("mcp-oauth-scopes")};const server=await mcpController.save(id,payload);const bindings=mcpBindingPayload(id||server.id);await mcpController.saveBindings(bindings);await loadMcpConsole();selectMcpServer(server.id);setMcpFeedback(`${server.name} 已安全保存。`,"success"); }
function sessionApi(path, selectedSession=sessionId) { if(!selectedSession) throw new Error("尚未选择会话"); return `/api/sessions/${encodeURIComponent(selectedSession)}${path}`; }
function planUrl() { return selectedPlanAgent === "coordinator" ? sessionApi("/plan") : `${sessionApi("/plan")}?agent=${encodeURIComponent(selectedPlanAgent)}`; }
function graphUrl() { return sessionApi("/graph"); }
function graphEventsUrl(cursor=0) { const params=new URLSearchParams({cursor:String(cursor)}); return `${sessionApi("/graph/events")}?${params}`; }
function lifecycleEventsUrl(cursor=0) { const params=new URLSearchParams({cursor:String(cursor)}); return `${sessionApi("/events/stream")}?${params}`; }
function workflowUrl() { return sessionApi("/workflow"); }
function agentStateView(agentId, agents=currentAgents) { return agentStateController.stateFor(agentId, agents); }
function agentRunState(agentId, agents=currentAgents) { return agentStateController.runState(agentId, agents); }
function agentNode(agentId) { return agentStateController.nodeFor(agentId); }
function updateStopAvailability() { const state=agentStateView(selectedAgent).canonical; const actionable=runActive && (selectedAgent==="all" || ["running","queued"].includes(state)); $("stop").disabled=!actionable; $("force-stop").disabled=!actionable; const label=selectedAgent==="all"?"整个运行":selectedAgent; $("stop").title=`停止 ${label}`; $("force-stop").title=`强行停止 ${label}`; }
function acknowledgeAgent(agentId) { agentStateController.acknowledge(agentId, currentAgents); renderAgentSelector(currentAgents); }
function agentCard(agent, selected, view, title) {
  const identity = agent.id === "all" ? null : agentIdentity(agent,currentRunGraph.edges||[]);
  const tooltip = identity ? `${identity.originLabel}${identity.reportTo ? ` · ${t("agentIdentity.reportTo",{agent:identity.reportTo})}` : ""}` : "";
  return `<div class="session-agent-item ${selected?"selected":""}"><button class="session-agent-select" type="button" data-agent="${escapeHtml(agent.id)}" aria-pressed="${selected}" title="${escapeHtml(tooltip)}"><strong>${escapeHtml(agent.name||agent.id)}</strong>${identity?`<small>${escapeHtml(identity.roleLabel)}</small>`:""}</button><button class="session-agent-status agent-state ${view.ui}" type="button" data-ack-agent="${escapeHtml(agent.id)}" title="${escapeHtml(title)}" aria-label="${escapeHtml((agent.name||agent.id)+": "+title)}"></button></div>`;
}
function renderAgentSelector(agents=[]) {
  const row=$("agent-row");
  const concrete=agents.filter(agent=>agent.id!=="all").map(agent=>({...agent,...(agentNode(agent.id)||{})}));
  if(hasSelectedSession() && !concrete.some(agent=>agent.id==="coordinator")) concrete.unshift({id:"coordinator",name:"Coordinator",kind:"coordinator"});
  concrete.sort((left,right)=>Number(right.id==="coordinator")-Number(left.id==="coordinator"));
  const visible=hasSelectedSession()?[{id:"all",name:t("agentNav.all"),kind:"filter"},...concrete]:[];
  currentAgents=visible;
  notesView.setAgent?.(selectedAgent);
  if(!visible.some(agent=>agent.id===selectedAgent)) selectedAgent="all";
  const breadcrumb=$("agent-location");
  const session=workspaceController.getSessions().find(item=>item.id===sessionId);
  const active=visible.find(agent=>agent.id===selectedAgent);
  breadcrumb.textContent=session && active ? `${session.name} / ${active.name||active.id}${active.id!=="all"?` · ${agentIdentity(active,currentRunGraph.edges||[]).roleLabel}`:""}` : "";
  breadcrumb.hidden=!session;
  if(row) {
    const scrollTop=row.querySelector(".session-subagent-list")?.scrollTop||0;
    const focusAgent=row.contains(document.activeElement)?document.activeElement.dataset.agent:null;
    const cards=items=>items.map(agent=>{const view=agentStateView(agent.id,visible);return agentCard(agent,agent.id===selectedAgent,view,view.canonical==="succeeded"?t("agentNav.acknowledge"):view.message);}).join("");
    const fixed=visible.filter(agent=>["all","coordinator"].includes(agent.id));
    const others=visible.filter(agent=>!["all","coordinator"].includes(agent.id));
    const subagents=others.filter(agent=>agentIdentity(agent,currentRunGraph.edges||[]).role==="subagent");
    const workers=others.filter(agent=>agentIdentity(agent,currentRunGraph.edges||[]).role!=="subagent");
    row.innerHTML=`<div class="session-agent-fixed">${cards(fixed)}</div>${workers.length?`<section class="session-agent-group" data-agent-group="workflow" aria-label="${escapeHtml(t("agentNav.workflow"))}"><h3>${escapeHtml(t("agentNav.workflow"))}</h3>${cards(workers)}</section>`:""}${subagents.length?`<section class="session-agent-group" data-agent-group="subagent" aria-label="Subagent"><h3>Subagent · <span data-agent-count>${subagents.length}</span></h3><div class="session-subagent-list" tabindex="0" role="region" aria-label="${escapeHtml(t("agentNav.subagents"))}">${cards(subagents)}</div></section>`:""}<p class="session-agent-empty" role="status" hidden>${escapeHtml(t("agentNav.noMatches"))}</p>`;
    filterAgentNavigation();
    const scroller=row.querySelector(".session-subagent-list");
    if(scroller)scroller.scrollTop=scrollTop;
    if(focusAgent) row.querySelector(`[data-agent="${CSS.escape(focusAgent)}"]`)?.focus({preventScroll:true});
    row.querySelectorAll("[data-agent]").forEach(control=>control.addEventListener("click",()=>selectAgent(control.dataset.agent)));
    row.querySelectorAll("[data-ack-agent]").forEach(dot=>dot.addEventListener("click",event=>{event.stopPropagation();const agentId=dot.dataset.ackAgent;if(agentStateView(agentId).canonical==="succeeded") acknowledgeAgent(agentId);}));
  }
  renderPlanAgentPicker(); updateStopAvailability();
 if (navigationPanel?.getView?.() === "agent") navigationPanel.refresh();
}

/** Filter navigation without changing the selected Agent or execution scope. */
function filterAgentNavigation() {
  const row=$("agent-row");
  if(!row)return;
  const query=($("agent-search")?.value||"").trim().toLocaleLowerCase();
  let matches=0;
  row.querySelectorAll("[data-agent]").forEach(control=>{
    const id=control.dataset.agent;
    const matched=`${id} ${control.querySelector("strong").textContent}`.toLocaleLowerCase().includes(query);
    if(id!=="all" && matched)matches++;
    control.closest(".session-agent-item").hidden=Boolean(query && !["all","coordinator"].includes(id) && !matched);
  });
  row.querySelectorAll("[data-agent-group]").forEach(group=>{
    const items=[...group.querySelectorAll(".session-agent-item")];
    const count=items.filter(item=>!item.hidden).length;
    group.hidden=count===0;
    const label=group.querySelector("[data-agent-count]");
    if(label)label.textContent=query?`${count} / ${items.length}`:String(items.length);
  });
  row.querySelector(".session-agent-empty").hidden=!query||matches>0;
}

/** Map untrusted entity types to the finite visual palette used by the graph. */
function contextNodeTone(type) { return ({file:"blue",tool:"amber",person:"pink",decision:"green",module:"purple",framework:"purple"})[String(type).toLowerCase()] || "slate"; }
/** Render the selected entity and its in-graph relationships into the dialog detail pane. */
function renderContextGraphDetail(graph, nodeId) {
  const node=(graph.nodes||[]).find(item=>item.id===nodeId); const target=$("context-graph-detail");
  if(!node){target.innerHTML='<p class="empty">选择一个实体查看详情。</p>';return;}
  const relations=(graph.edges||[]).filter(edge=>edge.source_id===nodeId||edge.target_id===nodeId);
  const names=Object.fromEntries((graph.nodes||[]).map(item=>[item.id,item.name]));
  const aliases=(node.aliases||[]).length ? `<p><b>别名</b>${escapeHtml(node.aliases.join("、"))}</p>` : "";
  const summary=node.summary ? `<p><b>摘要</b>${escapeHtml(node.summary)}</p>` : '<p class="muted">尚无实体摘要。</p>';
  const rows=relations.length ? relations.map(edge=>{const other=edge.source_id===nodeId?edge.target_id:edge.source_id;return `<li>${escapeHtml(edge.relation)} <span>· ${escapeHtml(names[other]||other)} · 时间线 ${edge.last_seen}</span></li>`;}).join("") : '<li class="muted">尚无可展示的内部关系。</li>';
  target.innerHTML=`<header><span class="context-entity-dot ${contextNodeTone(node.entity_type)}"></span><div><strong>${escapeHtml(node.name)}</strong><small>${escapeHtml(node.entity_type)} · 出现 ${Number(node.freq||0)} 次</small></div></header>${summary}${aliases}<p><b>时间线</b>${Number(node.first_seen||0)} — ${Number(node.last_seen||0)}</p><h4>关联</h4><ul>${rows}</ul>`;
}
/** Compute a deterministic, bounded force layout for the entity canvas. */
function contextGraphForceLayout(nodes, edges, width, height) {
  const margin=48, count=nodes.length;
  const positions=Object.fromEntries(nodes.map((node,index)=>{
    // A grid seed prevents disconnected nodes from collapsing into one orbit.
    const columns=Math.max(1,Math.ceil(Math.sqrt(count*width/height)));
    const rows=Math.max(1,Math.ceil(count/columns));
    const col=index%columns, row=Math.floor(index/columns);
    return [node.id,{x:margin+(col+.5)*(width-2*margin)/columns,y:margin+(row+.5)*(height-2*margin)/rows,vx:0,vy:0}];
  }));
  const degree=Object.fromEntries(nodes.map(node=>[node.id,0]));
  const links=[];
  for(const edge of edges){const a=positions[edge.source_id],b=positions[edge.target_id];if(!a||!b)continue;links.push([a,b]);degree[edge.source_id]=(degree[edge.source_id]||0)+1;degree[edge.target_id]=(degree[edge.target_id]||0)+1;}
  const minDistance=count>36?38:46;
  for(let iteration=0;iteration<100;iteration++){
    for(const node of nodes){const p=positions[node.id];p.vx*=.72;p.vy*=.72;}
    for(let i=0;i<nodes.length;i++) for(let j=i+1;j<nodes.length;j++){
      const a=positions[nodes[i].id],b=positions[nodes[j].id];let dx=a.x-b.x,dy=a.y-b.y;const d=Math.max(1,Math.hypot(dx,dy));
      const force=(minDistance*minDistance)/(d*d)*1.8;dx/=d;dy/=d;a.vx+=dx*force;a.vy+=dy*force;b.vx-=dx*force;b.vy-=dy*force;
    }
    for(const [a,b] of links){let dx=b.x-a.x,dy=b.y-a.y;const d=Math.max(1,Math.hypot(dx,dy));const force=(d-105)*.012;dx/=d;dy/=d;a.vx+=dx*force;a.vy+=dy*force;b.vx-=dx*force;b.vy-=dy*force;}
    for(const node of nodes){const p=positions[node.id];const centerPull=(degree[node.id]?0.002:0.009);p.vx+=(width/2-p.x)*centerPull;p.vy+=(height/2-p.y)*centerPull;p.x=Math.max(margin,Math.min(width-margin,p.x+p.vx));p.y=Math.max(margin,Math.min(height-margin,p.y+p.vy));}
  }
  return positions;
}
/** Build the bounded relationship view, then bind entity selections for the current graph. */
function renderContextGraph(payload) {
  const graph=payload.graph||{}; const nodes=graph.nodes||[]; const edges=graph.edges||[];
  const ctx=payload.context||{};
  $("context-graph-summary").innerHTML=`<span>实体 <b>${Number(graph.node_count||0)}</b></span><span>关系 <b>${Number(graph.edge_count||0)}</b></span><span>社区 <b>${Number(graph.community_count||0)}</b></span><span>上下文 <b>${Number(ctx.messages||0)}</b> 条</span>${graph.stale?'<small>图等待重建</small>':graph.truncated?'<small>仅显示最近的 60 个实体</small>':""}`;
  const canvas=$("context-graph-canvas"), list=$("context-graph-nodes");
  $("context-panel-graph").classList.toggle("context-graph-empty",!graph.available || !nodes.length);
  if(!graph.available || !nodes.length){canvas.innerHTML='<p class="empty">尚无实体。图会在 Agent 处理消息并完成 checkpoint 后出现。</p>';list.innerHTML="";$("context-graph-detail").innerHTML='<p class="empty">没有可检查的实体。</p>';return;}
  // A force layout keeps related entities near each other and distributes
  // isolated entities across the canvas. The old single-ring layout caused
  // labels and edges to overlap as soon as the graph grew.
  const width=900,height=320;
  const positions=contextGraphForceLayout(nodes,edges,width,height);
  // Each point is the visual center of its absolutely positioned entity
  // button, so a relation starts and ends at the center of its two entities.
  const lines=edges.map(edge=>{const source=positions[edge.source_id],target=positions[edge.target_id];if(!source||!target)return "";return `<line x1="${source.x}" y1="${source.y}" x2="${target.x}" y2="${target.y}" class="${edge.valid===false?"invalid":""}"><title>${escapeHtml(edge.relation)}</title></line>`;}).join("");
  const points=nodes.map(node=>{const point=positions[node.id];return `<button type="button" class="context-graph-point ${contextNodeTone(node.entity_type)}" data-context-node="${escapeHtml(node.id)}" style="left:${(point.x/width)*100}%;top:${(point.y/height)*100}%" title="${escapeHtml(node.name)} · ${escapeHtml(node.entity_type)}">${escapeHtml(node.name.slice(0,18))}</button>`;}).join("");
  // Stretch the SVG to the canvas instead of preserving its intrinsic ratio.
  // This gives SVG endpoints the same percentage coordinate system as buttons.
  canvas.innerHTML=`<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">${lines}</svg>${points}`;
  list.innerHTML=nodes.map(node=>`<button type="button" class="context-graph-list-item" data-context-node="${escapeHtml(node.id)}"><span class="context-entity-dot ${contextNodeTone(node.entity_type)}"></span><span><strong>${escapeHtml(node.name)}</strong><small>${escapeHtml(node.entity_type)} · ${Number(node.freq||0)} 次</small></span></button>`).join("");
  document.querySelectorAll("[data-context-node]").forEach(control=>control.addEventListener("click",()=>renderContextGraphDetail(graph,control.dataset.contextNode)));
  renderContextGraphDetail(graph,nodes[0].id);
}
/**
 * Return the page-specific chrome for the Agent context inspector.
 *
 * Args:
 *   tab: Requested inspector tab identifier.
 *
 * Returns:
 *   Normalized tab identifier plus its human-readable title and description.
 */
function contextDialogChrome(tab) {
  const selected=tab==="prompt"?"prompt":tab==="compaction"?"compaction":tab==="calls"?"calls":"graph";
  const pages={
    graph:{title:"实体图",subtitle:"实体、关系与社区来自最近一次持久化 checkpoint 的长期记忆索引。"},
    prompt:{title:"上下文",subtitle:"按实际消息顺序检查当前请求预览；此预览尚未发送。"},
    compaction:{title:"压缩输入",subtitle:"压缩触发时会发送给压缩模型的当前线性上下文输入。"},
    calls:{title:"调用",subtitle:"选择执行记录，检查已记录的主调用轮次、内部调用及用量。"},
  };
  return {selected,...pages[selected]};
}
/**
 * Switch the inspector without allowing one panel's asynchronous data to alter another panel's chrome.
 *
 * Args:
 *   tab: Requested graph, prompt, or compaction tab identifier.
 *
 * Returns:
 *   None.
 */
function selectContextDialogTab(tab) {
  const chrome=contextDialogChrome(tab);
  contextDialogTab=chrome.selected;
  try { localStorage.setItem("angelus.contextTab", contextDialogTab); } catch {}
  document.querySelectorAll("[data-context-dialog-tab]").forEach(button=>{const tab=button.dataset.contextDialogTab,active=tab===chrome.selected;button.textContent=t(`context.${tab}`);button.setAttribute("aria-selected",String(active));button.classList.toggle("active",active);});
  $("context-panel-graph").hidden=chrome.selected!=="graph";
  $("context-panel-prompt").hidden=chrome.selected!=="prompt";
  $("context-panel-compaction").hidden=chrome.selected!=="compaction";
  $("context-panel-calls").hidden=chrome.selected!=="calls";
  $("context-dialog-title").textContent=`${contextDialogAgent || "Agent"} · ${chrome.title}`;
  $("context-dialog-subtitle").textContent=chrome.subtitle;
}
/**
 * Decode complete JSON-string layers for the context preview without touching raw text.
 *
 * Actual line feeds remain line feeds. A literal ``\\n`` is converted only after a
 * complete JSON string has been verified and parsed, so copied stdout and code keep
 * their byte-level meaning.
 *
 * @param {*} value Provider-neutral scalar prompt value.
 * @returns {string} Human-readable text with verified JSON escapes decoded.
 */
function decodePromptText(value) { let text=String(value??""); for(let depth=0;depth<3;depth+=1){const trimmed=text.trim();if(!(trimmed.startsWith('"')&&trimmed.endsWith('"')))break;try{const parsed=JSON.parse(trimmed);if(typeof parsed!=="string")break;text=parsed;}catch(_error){break;}} return text; }
/** Render one provider-neutral value without JSON escaping its human-readable strings. */
function readablePromptValue(value,indent="") { if(value===null)return "null"; if(Array.isArray(value))return value.map((item,index)=>`${indent}- [${index}] ${readablePromptValue(item,`${indent}  `)}`).join("\n"); if(typeof value==="object")return Object.entries(value).map(([key,item])=>`${indent}${key}: ${typeof item==="object"&&item!==null?`\n${readablePromptValue(item,`${indent}  `)}`:decodePromptText(item)}`).join("\n"); return decodePromptText(value); }
/** Own presentation state while the composition root supplies API data. */
const contextReader = createContextReader({
  root: $("context-panel-prompt"),
  load: async () => {
    const targetSession=sessionId, targetAgent=contextDialogAgent;
    const [context,preview]=await Promise.all([getContext(targetSession,targetAgent),previewContext(targetSession,targetAgent)]);
    return {...context,...preview,metadata:context.metadata};
  },
});
function loadContextPrompt() { return contextReader.refresh(); }
/** Render one Agent's live compaction-input preview in the dialog's third tab. */
function renderCompactionInput(payload) {
  const text=String(payload.text||""), characters=Number(payload.characters||0), threshold=Number(payload.threshold||0), round=Number(payload.round||0), messages=Number(payload.messages||0), omitted=Number(payload.omitted||0), estimatedTokens=Number(payload.estimated_tokens||0), preview=$("context-compaction-preview"), request=payload.request&&typeof payload.request==="object"?payload.request:null;
  preview.textContent=request?readablePromptValue(request):"压缩请求尚不可用。";
  $("context-compaction-note").textContent=text ? "压缩触发时，这段文本会作为摘要请求发送给压缩模型；下方完整请求同样只在内存中拼接，绝不发送。" : "压缩触发时，这段文本会作为摘要请求发送给压缩模型；当前 checkpoint 为空。";
  $("context-compaction-status").textContent=text ? `${messages} 条消息` : "无输入";
  const ratio=threshold>0 ? `${Math.round(Math.min(1,characters/threshold)*100)}%` : "—";
  $("context-compaction-stats").innerHTML=`<span>输入 <b>${characters.toLocaleString()}</b> 字符</span><span>预算 <b>${threshold.toLocaleString()}</b> 字符</span><span>占用 <b>${ratio}</b></span><span>省略 <b>${omitted}</b> 条</span><span>估算 <b>≈${estimatedTokens.toLocaleString()}</b> tokens</span><span>轮次 <b>${round}</b></span>`;
}
/** Fetch the exact compaction input the compactor would send for one Agent. */
async function loadCompactionInput(agentId) { const payload=await getCompactionInput(sessionId, agentId);renderCompactionInput(payload); }

/** Session/Agent-bound transport for the independently stateful call reader. */
const callReader = createCallReader({
  root: $("context-panel-calls"),
  loadDetail: callId=>getTraceCall(sessionId,callId),
  loadRequest: attemptId=>getTraceRequest(sessionId,attemptId),
  load: async executionId => {
    const targetSession=sessionId, targetAgent=contextDialogAgent;
    const [ledger,history]=await Promise.all([getCalls(targetSession,targetAgent,{executionId}),getExecutionAttempts(targetSession)]);
    return {ledger,attempts:history.attempts};
  },
});
function loadCalls() { return callReader.refresh(); }
function refreshOpenContextCalls() {
  if($("context-graph-dialog").open && contextDialogAgent && contextDialogLoaded.has("calls")) callReader.markUpdated();
}
/** Reload the graph tab from the live handler/checkpoint, bypassing browser cache. */
function loadContextGraph(agentId=contextDialogAgent) {
  if(!agentId) return Promise.resolve();
  return getContextGraph(sessionId, agentId, true).then(payload=>{
    if(contextDialogAgent===agentId) renderContextGraph(payload);
  });
}
function refreshOpenContextGraph() {
  const dialog=$("context-graph-dialog");
  if(!dialog||!dialog.open||!contextDialogAgent||!contextDialogLoaded.has("graph")) return;
  loadContextGraph().catch(error=>trace("实体图刷新失败",error.message));
}
/**
 * Hydrate one context-dialog tab on demand, once per dialog opening.
 *
 * The graph, prompt, compaction and call payloads each rehydrate a full Agent
 * context server-side, so they are fetched lazily only when the matching tab
 * becomes active instead of all four in parallel on open.
 *
 * Args:
 *   tab: Requested graph, prompt, or compaction tab identifier.
 *
 * Returns:
 *   None.
 */
function ensureContextDialogTab(tab) {
  const agentId=contextDialogAgent;
  if(!agentId||contextDialogLoaded.has(tab))return;
  contextDialogLoaded.add(tab);
  if(tab==="graph") loadContextGraph(agentId).catch(error=>{ if(contextDialogAgent===agentId) $("context-graph-canvas").innerHTML=`<p class="empty">${escapeHtml(error.message)}</p>`; });
  else if(tab==="prompt") loadContextPrompt();
  else if(tab==="compaction") loadCompactionInput(agentId).catch(error=>{ if(contextDialogAgent===agentId){ $("context-compaction-preview").textContent=error.message; $("context-compaction-status").textContent="读取失败"; } });
  else if(tab==="calls") loadCalls();
}
async function openAgentContextInspector(agentId) {
  const dialog=$("context-graph-dialog"); if(!dialog) return;
  contextDialogAgent=agentId;
  contextDialogLoaded.clear();
  $("context-graph-summary").innerHTML=""; $("context-graph-canvas").innerHTML='<p class="empty">正在加载…</p>'; $("context-graph-nodes").innerHTML=""; $("context-graph-detail").innerHTML="";
  contextReader.reset();$("context-compaction-preview").textContent="正在拼接完整压缩请求…";$("context-compaction-status").textContent="读取中…";
  callReader.reset();
  if(!dialog.open) dialog.showModal();
  selectContextDialogTab(contextDialogTab);
  ensureContextDialogTab(contextDialogTab);
}
function hasSelectedSession() { return Boolean(sessionId); }
function renderInspectorEmpty(message) { const target=$("trace"); if(target) target.innerHTML=`<p class="empty">${escapeHtml(message)}</p>`; }
async function loadAgents() {
  if(!hasSelectedSession()) { renderAgentSelector(); return; }
  const requestedSession=sessionId;
  try {
    const payload=await getAgents(requestedSession);
    if(sessionId===requestedSession) renderAgentSelector(payload.agents);
  } catch(error) {
    if(sessionId!==requestedSession)return;
    trace("Agent 列表加载失败",error.message); renderAgentSelector();
  }
}
async function selectAgent(agentId) { if(!agentId || agentId===selectedAgent) return; selectedAgent=agentId; renderAgentSelector(currentAgents); try { await rehydrateSelectedView({reloadAgents:true}); } catch(error) { trace("Agent 会话加载失败",error.message); } }
/** Refresh the graph data used by the selector, topology, and usage views. */
async function loadGraph() { if(!hasSelectedSession()) { currentRunGraph={kind:"angelus.run-graph",state:"idle",nodes:[],edges:[]}; renderAgentSelector(currentAgents); return; } const requestedSession=sessionId; const payload=await getGraphOptional(requestedSession); if(sessionId!==requestedSession)return; if(!payload){currentRunGraph={kind:"angelus.run-graph",state:"idle",nodes:[],edges:[]};renderAgentSelector(currentAgents);return;} if(payload?.kind!=="angelus.run-graph") throw new Error("执行图响应 schema 无效"); currentRunGraph=payload;renderAgentSelector(currentAgents);if(currentAgents.length)renderAgentTopology(currentAgents.filter(agent=>agent.id!=="all"),currentRunGraph); }
/** Build the cursor-paginated durable Trace request for the selected session. */
function traceUrl(cursor=null) { const params=new URLSearchParams({limit:"200"}); if(cursor !== null) params.set("cursor",String(cursor)); return `${sessionApi("/events")}?${params}`; }
/** Streaming deltas are transport-only; the completed round remains the trace record. */
function isTraceVisible(event) { return !(event?.event === "lifecycle" && event?.type === "agent:stream_delta"); }
/** Debounced graph+plan reload so a burst of SSE events coalesces into one. */
const scheduleGraphPlanReload = debounce(() => {
  loadInspectorAgents().catch(error=>trace("执行图加载失败",error.message));
  loadPlan().catch(error=>trace("任务规划加载失败",error.message));
}, 150, {maxWait: 1200});
async function loadTrace(reset=true) { if(!hasSelectedSession()) { traceEvents=[]; traceBefore=null; durableEventOffset=0; renderInspectorEmpty("请先创建或选择一个会话。"); $("load-more-trace").hidden=true; return; } const page=await getTrace(sessionId, reset ? null : traceBefore); const events=(page.events || []).filter(isTraceVisible); const target=$("trace"); durableEventOffset=Number(page.durable_offset||0); if(reset){ traceEvents=events; traceBefore=page.next_before??null; target.innerHTML=""; } else { traceEvents.push(...events); traceBefore=page.next_before??null; } rebuildTraceEventIndex(); if(!traceEvents.length){target.innerHTML=`<p class="empty">当前 session 尚无事件。</p>`;} else { const fragment=document.createDocumentFragment(); for(const event of events) { const lifecycle=event.event === "lifecycle"; const type=String(event.type || event.event || "event"); const title=lifecycle ? type.replace("agent:","").replaceAll("_"," ") : type; fragment.append(traceView.build(title,event.message || "",event.data || event.usage || null,traceView.kindFor(event),{time:traceView.formatTime(event.timestamp),agent:lifecycle && event.agent ? event.agent : ""})); } target.append(fragment); } $("load-more-trace").hidden=!page.has_more; }
function agentContextStats(agent) {
  const ctx = agent.context || {};
  const messages = Number(ctx.messages || 0);
  const chars = Number(ctx.characters || 0);
  const abstractChars = Number(ctx.abstract_characters || 0);
  const threshold = Number(ctx.threshold || 0);
  const compacted = Boolean(ctx.compacted);
  const ratio = Number(ctx.ratio || 0);
  const estimatedTokens = Number(ctx.estimated_tokens || 0);

  if (!messages && !chars && !abstractChars) {
    return `<small class="agent-context">上下文：—</small>`;
  }

  const charsLabel = `${chars.toLocaleString()}`;
  const ratioLabel = threshold > 0 ? ` · ${Math.round(ratio * 100)}%` : "";
  const compactLabel = compacted ? ` · 已压缩` : "";
  const thresholdLabel = threshold > 0 ? ` / 阈值 ${threshold.toLocaleString()}` : "";
  const tokensLabel = estimatedTokens > 0 ? ` · 估算 ${estimatedTokens.toLocaleString()} tokens` : "";
  return `<small class="agent-context" title="消息 ${messages} 条 · 字符 ${chars + abstractChars} · 压缩阈值 ${threshold}${estimatedTokens > 0 ? ` · 估算 ${estimatedTokens.toLocaleString()} tokens` : ""}">上下文：${messages} 条 · ${charsLabel} 字符${thresholdLabel}${ratioLabel}${compactLabel}${tokensLabel}</small>`;
}

/** Render the delegation tree; activating one Agent opens its context graph. */
function renderAgentTopology(agents, graph) {
  const target=$("inspector-agents-list");
  if(!agents.length){target.innerHTML=`<p class="empty">当前 session 尚未创建 Agent。</p>`;return;}
  const byId=Object.fromEntries(agents.map(agent=>[agent.id,agent])); const parent={}; const children={};
  // One node index shared by the parent scan and the recursive render.
  const nodeById=Object.fromEntries((graph.nodes||[]).filter(node=>node&&node.id).map(node=>[node.id,node]));
  // Flat Agent list: dispatch and reporting are separate directed relations.
  const taskByAgent={}; for(const node of graph.nodes||[]) if(node.task_id) (taskByAgent[node.id]??=[]).push(node.task_id);
  const rendered=new Set(); const render=(id,depth=0,path=new Set())=>{const agent=byId[id];if(!agent||path.has(id))return "";rendered.add(id);const node=nodeById[id];const identity=agentIdentity({...agent,...node},graph.edges||[]);const view=agentStateView(id,[...agents,{id:"all"}]);const tasks=(taskByAgent[id]||[]).map(task=>`<span class="agent-task">${escapeHtml(task)}</span>`).join("");const descendants=(children[id]||[]).sort().map(child=>render(child,depth+1,new Set(path).add(id))).join("");return `<div class="agent-topology-branch"><article class="inspector-agent ${escapeHtml(view.ui)}" data-context-agent="${escapeHtml(id)}" role="button" tabindex="0" aria-label="查看 ${escapeHtml(agent.name||id)} 的上下文" style="--agent-depth:${depth}"><i class="${escapeHtml(view.ui)}"></i><div><header><strong>${escapeHtml(agent.name||id)}</strong><small>${escapeHtml(identity.roleLabel)} · ${escapeHtml(identity.originLabel)}</small></header><p>${escapeHtml(view.message)}</p>${identity.createdBy?`<p class="agent-report-to">${escapeHtml(t("agentIdentity.createdBy",{agent:identity.createdBy}))}</p>`:""}${identity.dispatchedBy?`<p class="agent-report-to">${escapeHtml(t("agentIdentity.dispatchedBy",{agent:identity.dispatchedBy}))}</p>`:""}${identity.reportTo?`<p class="agent-report-to">${escapeHtml(t("agentIdentity.reportTo",{agent:identity.reportTo}))}</p>`:""}${tasks?`<div class="agent-tasks">${tasks}</div>`:""}${agentContextStats(agent)}</div></article>${descendants?`<div class="agent-topology-children">${descendants}</div>`:""}</div>`;};
  const roots=agents.filter(agent=>!parent[agent.id]).map(agent=>agent.id).sort((a,b)=>a==="coordinator"?-1:b==="coordinator"?1:a.localeCompare(b)); const parts=roots.map(id=>render(id)); for(const agent of agents) if(!rendered.has(agent.id)) parts.push(render(agent.id)); const html=parts.join(""); target.innerHTML=html;
  target.querySelectorAll("[data-context-agent]").forEach(control=>{
    control.addEventListener("click",()=>openAgentContextInspector(control.dataset.contextAgent));
    control.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();openAgentContextInspector(control.dataset.contextAgent);}});
  });
}
async function loadInspectorAgents() { if(!hasSelectedSession()) { currentRunGraph={kind:"angelus.run-graph",state:"idle",nodes:[],edges:[]}; renderAgentTopology([],currentRunGraph); renderAgentSelector(); return; } const requestedSession=sessionId; const [agentPayload,graphPayload]=await Promise.all([getAgents(requestedSession),getGraph(requestedSession)]); if(sessionId!==requestedSession)return; if(graphPayload?.kind==="angelus.run-graph") currentRunGraph=graphPayload;const agents=(agentPayload.agents||[]).filter(agent=>agent.id!=="all");renderAgentTopology(agents,currentRunGraph);renderAgentSelector(agentPayload.agents); loadGraphEditInfo(); }
/** Sidebar entry reflects durable configuration, independently of runtime nodes. */
async function loadGraphEditInfo() {
  const button=$("open-agent-workspace"),summary=$("agent-workspace-entry-summary");
  if(!sessionId){button.disabled=true;summary.textContent=t("agentEditor.needSession");return;}
  button.disabled=false;
  try {const target=sessionId;const workflow=await getWorkflow(target);if(target!==sessionId)return;summary.textContent=t(workflow.editable?"agentEditor.entryCounts":"agentEditor.entryLocked",{nodes:workflow.nodes.length,edges:workflow.edges.length});}
  catch(error){summary.textContent=t("agentEditor.entryHint");}
}
function usageCells(usage={}, run=null) {
  const value=(key)=>Math.max(0,Number(usage[key] || 0));
  const cells=[["Input","input"],["Output","output"],["Total","total"],["Cached","cached"],["Reasoning","reasoning"]]
    .map(([label,key])=>`<span>${run ? `<i class="usage-round">+${Number(run[key] || 0).toLocaleString()}</i>` : ""}<small>${label}</small><b>${value(key).toLocaleString()}</b></span>`);
  const input=value("input"), cached=value("cached");
  const rate=input > 0 ? `${Math.min(100,(cached / input) * 100).toFixed(1)}%` : "—";
  cells.push(`<span><small>缓存命中率</small><b>${rate}</b></span>`);
  return cells.join("");
}
/** Render per-Agent token totals with the same reconciled state lights as other Agent surfaces. */
async function loadUsage() { if(!hasSelectedSession()) { $("usage-total").innerHTML=`<p class="empty">请先创建或选择一个会话。</p>`; $("usage-agents").innerHTML=""; return; } const [payload,graphPayload]=await Promise.all([getUsage(sessionId),getGraph(sessionId).catch(()=>null)]); if(graphPayload?.kind==="angelus.run-graph") currentRunGraph=graphPayload; const usage=payload.usage || {}; $("usage-total").innerHTML=Number(usage.total || 0) ? usageCells(usage, payload.run).replaceAll("<span>","<div>").replaceAll("</span>","</div>") : `<p class="empty">尚无已完成的模型调用。</p>`; $("usage-agents").innerHTML=(payload.agents || []).map(agent=>{const view=agentStateView(agent.id); return `<article class="usage-agent"><header><span class="usage-agent-title"><i class="agent-state ${escapeHtml(view.ui)}" title="${escapeHtml(view.message)}"></i><strong>${escapeHtml(agent.id)}</strong></span><span>${Number(agent.usage.total || 0).toLocaleString()} tokens</span></header><div class="usage-agent-grid">${usageCells(agent.usage, agent.run)}</div></article>`;}).join(""); }
function selectInspectorPanel(panel, refresh=true, open=true) { inspectorController.select(panel, refresh, open); }
function initInspectorTabs() { inspectorController.init(); }
/** Rehydrate the visible Inspector after Session identity or history changes. */
function refreshActiveInspector() {
  // "keep" reloads the visible panel without collapsing the Inspector that the
  // user had opened; only an explicit tab click may toggle it.
  inspectorController.select(inspectorController.getActive(), true, "keep");
}
function knownPlanAgents() { const known=new Map([["coordinator",{id:"coordinator",name:"协调者（总计划）"}]]); for(const agent of currentAgents||[]) if(agent?.id && agent.id!=="all") known.set(agent.id,agent); for(const node of currentRunGraph.nodes||[]) if(node?.id) known.set(node.id,{id:node.id,name:node.id,origin:node.origin}); return [...known.values()]; }
function renderPlanAgentPicker() { const select=$("plan-agent"); if(!select)return; const agents=knownPlanAgents(); if(!agents.some(agent=>agent.id===selectedPlanAgent)) selectedPlanAgent="coordinator"; select.innerHTML=agents.map(agent=>`<option value="${escapeHtml(agent.id)}">${escapeHtml(agent.id==="coordinator"?"协调者（总计划）":agent.name||agent.id)}</option>`).join(""); select.value=selectedPlanAgent; }
async function loadPlan() { renderPlanAgentPicker(); if(!hasSelectedSession()) { $("plan-summary").textContent="请先创建或选择一个会话。"; $("task-plan").innerHTML=`<p class="empty">尚无会话。</p>`; return; } const payload=await getPlan(sessionId, selectedPlanAgent); const tasks=Array.isArray(payload.tasks) ? payload.tasks : (Array.isArray(payload.plan) ? payload.plan : []); const agentLabel=selectedPlanAgent==="coordinator"?"协调者":selectedPlanAgent; const goal=payload.goal?` · ${payload.goal}`:""; $("plan-summary").textContent=tasks.length ? `${agentLabel} · ${tasks.length} 项根任务${goal}` : `${agentLabel} 尚未建立任务计划。`; $("task-plan").innerHTML=tasks.map(task=>renderTaskPlanItem(task)).join("") || `<p class="empty">尚未建立任务计划。</p>`; }
/** Rehydrate the aggregate view or one Agent's durable trajectory and transcript. */
async function loadHistory() {
  streamController.clear();
  traceStreamReader.reset();
  const snapshot={session:sessionId,agent:selectedAgent,generation:++historyGeneration};
  messageLoadPending=false;
  if (selectedAgent === "all") return loadAllAgentBehavior(snapshot);
  const page=await listMessages(snapshot.session,{agent:snapshot.agent,limit:MESSAGES_PAGE_SIZE});
  if(snapshot.generation!==historyGeneration||snapshot.session!==sessionId||snapshot.agent!==selectedAgent)return;
  const messages = page.messages || [];
  messagesBefore = page.next_cursor ?? null;
  steeringRecords.clear();
  renderedRoundEvents.clear();
  pendingRoundTools.clear();
  const chat = $("chat");
  const wasFollowing = chatView.isFollowing();
  const previousTop = chat.scrollTop;
  const loadMore=ensureLoadMoreMessagesButton();
  chat.replaceChildren(loadMore);
  if (!messages.length && !(page.steering||[]).length) {
    loadMore.insertAdjacentHTML("afterend",`<div class="welcome"><div class="welcome-symbol">✦</div><h2>暂无 ${escapeHtml(selectedAgent)} 的轨迹</h2><p>此视图会展示该 Agent 的回复、思考和工具调用详情。</p></div>`);
    loadMore.hidden = true;
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const message of messages) {
    fragment.append(chatView.buildMessage(messageForChat(message), selectedAgent));
  }
  loadMore.after(fragment);
  (page.steering||[]).forEach(upsertSteering);
  if (wasFollowing) chat.scrollTop = chat.scrollHeight;
  else chat.scrollTop = previousTop;
  loadMore.hidden = !page.has_more;
}

/** Prepend one older page of messages above the current transcript. */
async function loadOlderMessages() {
  if (messagesBefore === null || messageLoadPending) return;
  const chat = $("chat");
  const button=ensureLoadMoreMessagesButton();
  const snapshot={session:sessionId,agent:selectedAgent,cursor:messagesBefore,generation:historyGeneration};
  const previousHeight = chat.scrollHeight;
  const previousTop=chat.scrollTop;
  messageLoadPending=true;
  button.disabled=true;
  button.textContent="正在加载…";
  let failed=false;
  try {
    const page = await listMessages(snapshot.session,{agent:snapshot.agent,before:snapshot.cursor,limit:MESSAGES_PAGE_SIZE});
    if(snapshot.generation!==historyGeneration||snapshot.session!==sessionId||snapshot.agent!==selectedAgent)return;
    const older = page.messages || [];
    messagesBefore = page.next_cursor ?? null;
    if (!older.length) { button.hidden = true; return; }
    const fragment = document.createDocumentFragment();
    for (const message of older) fragment.append(chatView.buildMessage(messageForChat(message), message.agent || (snapshot.agent === "all" ? "coordinator" : snapshot.agent)));
    button.after(fragment);
    chat.scrollTop = chat.scrollHeight - previousHeight + previousTop;
    button.hidden = !page.has_more;
  } catch(error) {
    failed=true;
    button.hidden=false;
    button.textContent="加载失败，点击重试";
    throw error;
  } finally {
    messageLoadPending=false;
    button.disabled=false;
    if(!failed) button.textContent="加载更早消息";
  }
}
/** Rebuild the selected filter from durable state, then safely reconnect its run. */
async function rehydrateSelectedView({reloadAgents=false}={}) { if(reloadAgents) await loadAgents(); await loadHistory(); await restoreRunState(); }
async function switchSession(selected) {
  if(agentWorkspace && !await agentWorkspace.beforeSessionChange()){ $("workspace").value=sessionId || ""; return; }
  const ticket = ++switchTicket;
  if (!workspaceController.getSessions().some((item) => item.id === selected)) {
    await loadWorkspaces(selected);
    if (ticket !== switchTicket) return;
    if (!workspaceController.getSessions().some((item) => item.id === selected)) throw new Error("未知会话");
  }
  clearCompactStatus();
  slashPalette?.close();
  profileWorkspaceId = selected;
  connectorsLoading = true;
  composerScope?.refresh();
  // The previous session's blocks describe the previous session: drop them and
  // retire any read still in flight instead of painting them for this one.
  contextOrderTicket +=1;
  contextOrder = { sessionId: "", rows: [], handler: "", error: "", busy: false };
  historyGeneration +=1;
  runStreamController.reset();
  // Settled rounds describe the session being left; keep them out of the new one.
  streamController.reset();
  setRunning(false);
  setStatus("正在打开会话", "running");
  selectedAgent = "all";
  selectedPlanAgent = "coordinator";
  traceBefore = null;
  messagesBefore = null;
  traceEvents = [];
  durableEventCount =0;
  durableEventOffset =0;
  await loadWorkspaces(selected);
  if (ticket !== switchTicket) return;

  // History is the primary Session surface. Start it immediately after the
  // identity changes; optional profile, connector, and Agent resources must
  // not prevent the transcript from opening.
  const history = loadHistory();
  await Promise.all([
    restoreSettings().catch((error) => trace("加载运行档案失败", error.message)).then(() => loadConnectors(connectorId)).catch((error) => trace("加载连接列表失败", error.message)),
    loadAgents().catch((error) => trace("Agent列表加载失败", error.message)),
  ]);
  if (ticket !== switchTicket) return;
  await history;
  if (ticket !== switchTicket) return;
  await restoreRunState();
  if (ticket !== switchTicket) return;
  refreshActiveInspector();
  if (!runActive) setStatus("准备就绪");
}

async function start(message, images=[], targetSession=sessionId, files=[]) {
  let runConfig;
  try { runConfig=config(); } catch(error) { setStatus("MCP 配置无效", "error"); trace("MCP 配置无效", error.message); alert(error.message); return false; }
  // Show the submitted prompt immediately in every filter; the durable reload
  // after a result will replace this optimistic turn with canonical history.
  runStreamController.reset(); runRetryCount = 0; setStatus("正在提交", "running");
  try {
    const references = [];
    for (const file of files) {
      const artifact = await uploadSessionArtifact(targetSession, file);
      references.push(`[附件：${artifact.logical_name || file.name} (${artifact.relative_path})]`);
    }
    if (references.length) message = [message, ...references].filter(Boolean).join("\n");
    const targetAgent=selectedAgent === "all" ? null : selectedAgent;
    // apiPost turns a non-JSON failure body into its HTTP status; a bare
    // response.json() would report a plain-text 500 as a parse error instead.
    await runController.start({session_id:targetSession, connector_id:connectorId || null, message, images:images.map(({attachment_id,media_type})=>({attachment_id,media_type,detail:"auto"})), target_agent:targetAgent});
    setWorkspaceIndicator(targetSession,"running");
    if (targetSession === sessionId) {
      streamController.reset();
      setRunning(true); setStatus("正在执行", "running"); chatView.append({role:"user",content:message,images});
      connectRunGraphEvents(); connectLifecycleEvents(); loadAgents().catch(error=>trace("Agent 列表刷新失败",error.message));
    }
    return true;
  } catch(error) { if(targetSession === sessionId){ const message=error.message==="Model is required"?"尚未配置可用模型。请打开设置 → 连接器，选择或新建连接器后再运行。":error.message; trace("请求失败", message, null); appendRunErrorBlock("发送失败，草稿已保留", message); setStatus("请求失败", "error"); setRunning(false); } return false; }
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
function compactCardEvent(event, manual=false) {
  const data = event.data || event;
  const agent = String(event.agent || data.agent || "coordinator");
  // Compaction belongs to one Agent's context.  In swarm mode a selected
  // worker view must never receive another worker's compaction card.
  if (selectedAgent !== "all" && selectedAgent !== agent) return;
  const key = String(data.compaction_id || `${agent}:${data.round || "manual"}`);
  const previous = compactionCards.get(key) || {id:key, agent, manual, stages:[]};
  const state = event.type?.endsWith("success") || data.stage === "done" ? "success" : event.type?.endsWith("failed") || data.kind === "error" ? "failed" : event.type?.endsWith("cancelled") ? "cancelled" : "running";
  const stageLabel = event.message || data.detail || (state === "running" ? "处理中…" : "");
  const stages = previous.stages.slice();
  /* Streamed summary chunks carry no stage of their own; without this guard
     every chunk would append a "处理中…" step to the card's step list. */
  const isDelta = data.kind === "delta" || event.type === "context:compact_delta";
  if(!isDelta && stageLabel && !stages.some(item => item.label === stageLabel)) stages.push({label:stageLabel, state});
  const preview = `${previous.preview || ""}${data.delta || ""}`.slice(-12000);
  const next = {...previous, state, detail:stageLabel, error:data.error || event.error || "", stages, preview, manual};
  compactionCards.set(key, next);
  if (event.type === "context:compact_delta") scheduleCompactionRender(key);
  else chatView.upsertCompaction(next);
}
/** Coalesce a burst of SSE-driven refreshes into one trailing call. */
function debounce(fn, wait=150, { maxWait = 0 } = {}) {
  let timer = null;
  let deadline = 0;
  return function(...args) {
    const now = Date.now();
    // A trailing-only debounce can starve under a continuous SSE burst; maxWait
    // forces a flush at least once per window while still coalescing.
    if (!timer && maxWait > 0) deadline = now + maxWait;
    const delay = deadline ? Math.min(wait, Math.max(0, deadline - now)) : wait;
    clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      deadline = 0;
      fn.apply(this, args);
    }, delay);
  };
}
/** Trailing-debounced inspector refreshes: SSE bursts coalesce into one call. */
const scheduleInspectorAgentsRefresh = debounce(() => loadInspectorAgents().catch(error=>trace("Agent 检查器加载失败",error.message)), 1000, {maxWait: 2000});
const scheduleUsageRefresh = debounce(() => loadUsage().catch(error=>trace("用量加载失败",error.message)), 1000, {maxWait: 2000});
/** Cap the in-memory trace ring so a long run never grows the tab unbounded. */
function pushTraceEvent(event) {
  traceEvents.unshift(event);
  if(traceEvents.length > 2000) traceEvents.length = 2000;
}
/** Record the newest matching event for an Agent in the O(1) state index. */
function indexTraceEvent(event) {
  if(!event) return;
  if(event.event === "lifecycle") traceEventIndex.set(event.agent || "coordinator", event);
  else if(event.event === "error") traceEventIndex.set("coordinator", event);
}
/** Rebuild the index from traceEvents (newest-first); first match wins. */
function rebuildTraceEventIndex() {
  traceEventIndex = new Map();
  for(const event of traceEvents) {
    if(event.event === "lifecycle") {
      const agent = event.agent || "coordinator";
      if(!traceEventIndex.has(agent)) traceEventIndex.set(agent, event);
    } else if(event.event === "error" && !traceEventIndex.has("coordinator")) {
      traceEventIndex.set("coordinator", event);
    }
  }
}
function handleEvent(event) {
  if(event.event === "mcp_approval_requested") { openMcpApproval(event); trace("MCP 请求审批",`${event.server} · ${event.capability} · ${event.agent}`); return; }
  if(event.event === "mcp_trace") { tracePayload({...event,message:`${event.server} · ${event.kind}`}); return; }
  if(!event.ephemeral) durableEventCount+=1;
  // A captured preflight snapshot is durable before its SSE event arrives,
  // so an open inspector can safely refresh to the exact newest request.
  if(event.event === "lifecycle" && ["agent:remote_request","agent:llm_request","agent:round","agent:tools_completed"].includes(event.type) && $("context-graph-dialog").open && contextDialogAgent === (event.agent || "coordinator")) contextReader.markUpdated();
  if(event.event === "lifecycle" && ["agent:remote_request","agent:llm_request","agent:retry","agent:usage","agent:internal_usage","agent:round","agent:tools_requested","agent:tools_completed"].includes(event.type) && $("context-graph-dialog").open && contextDialogAgent === (event.agent || "coordinator")) refreshOpenContextCalls();
  if(event.event === "lifecycle") { if(event.type === "agent:stream_delta") { const streamAgent=event.agent||"coordinator"; if(selectedAgent === "all" || selectedAgent === streamAgent) traceStreamReader.receive(streamAgent,event.data||{}); return; } if(event.type === "context:compact_delta") { compactCardEvent(event); return; } pushTraceEvent(event); indexTraceEvent(event); tracePayload(event); renderAgentSelector(currentAgents);
  if(event.type.startsWith("context:compact_")) { const cd=event.data||{}; const cagent=event.agent||"coordinator"; compactCardEvent(event);
    if(event.type==="context:compact_started") setStatus(`正在压缩 ${cagent} 的上下文…`, "running");
    else if(event.type==="context:compact_success") setStatus(`上下文压缩完成（${cagent}）`, "idle");
    else if(event.type==="context:compact_failed") setStatus(`上下文压缩失败（${cagent}）`, "error");
    else if(event.type==="context:compact_skipped") setStatus("上下文压缩已跳过", "idle"); }
  if(event.type === "agent:retry") { const retryAgent=event.agent||"coordinator"; runRetryCount+=1; const attempt=event.data?.attempt ?? runRetryCount; setStatus(`正在重试（${retryAgent} 第 ${attempt} 次）…`, "running"); }
  if(event.type === "agent:failed") { const agent=event.agent||"coordinator"; appendRunErrorBlock(`Agent ${agent} 运行失败`, String(event.data?.error || event.message || "未知错误")); scheduleGraphPlanReload(); }
  if(event.type === "agent:control" && event.data?.action === "steer") { const data=event.data; upsertSteering({id:data.steer_id,text:event.message||"",scope:data.agent_id||"all",recipients:data.target_agents||[],applied_agents:[],submitted_at:event.timestamp}); }
  if(event.type === "agent:steer_applied") { const ids=event.data?.steer_ids||[]; const agent=event.agent||"coordinator"; ids.forEach(id=>{const current=steeringRecords.get(id); if(!current)return; const applied=new Set(current.applied_agents||[]); applied.add(agent); upsertSteering({...current,applied_agents:[...applied]});}); setSteerStatus(`已应用 ${(event.data?.messages||[]).length || 1} 条调整指令 ✓`,"applied"); }
  if(event.type === "agent:tool_call_started") { const agent=event.agent||"coordinator"; if(selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent,event.data||{},"参数生成中"); }
  if(event.type === "agent:tool_call_ready") { const agent=event.agent||"coordinator"; if(selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent,event.data||{},"准备执行"); }
  if(event.type === "agent:tool_started") { const agent=event.agent||"coordinator"; if(selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent,event.data||{},"执行中"); }
  if(event.type === "agent:tools_requested") { pendingRoundTools.set(`${event.agent||"coordinator"}:${event.data?.round||""}`, liveTools(event.data)); }
  if(event.type === "agent:tools_completed") { pendingRoundTools.set(`${event.agent||"coordinator"}:${event.data?.round||""}`, liveTools(event.data)); const agent=event.agent||"coordinator"; for(const tool of (event.data?.tool_calls||[])){ if(selectedAgent === "all" || selectedAgent === agent) renderStreamTool(agent,{...tool,arguments:tool.args,status:tool.ok===false?"失败":"已完成"},tool.ok===false?"失败":"已完成"); } if((event.data?.tool_calls||[]).some(tool=>String(tool?.name||"").startsWith("graph_")) && contextDialogAgent===agent) refreshOpenContextGraph(); }
  if(event.type === "agent:round") { const roundAgent=event.agent || "coordinator"; settleStream(roundAgent,(event.data||{}).round||""); if(selectedAgent === "all" || selectedAgent === roundAgent){ const roundData=event.data||{}; const roundContent=String(roundData.assistant_content||""); const roundReasoning=String(roundData.reasoning_content||""); const roundKey=roundData.round||""; settleStream(roundAgent,roundKey); const roundTools=pendingRoundTools.get(`${roundAgent}:${roundKey}`) || liveTools(roundData); if(roundKey) pendingRoundTools.delete(`${roundAgent}:${roundKey}`); if(roundContent || roundReasoning || roundTools.length){ const dedupeKey=`${event.timestamp||""}:${roundAgent}:${roundKey}:${roundContent}`; if(!renderedRoundEvents.has(dedupeKey)){ renderedRoundEvents.add(dedupeKey); appendMessage("assistant", roundContent, roundReasoning, roundTools, roundAgent, roundData.round_usage, roundData.model_duration_ms, roundData.round_duration_ms ?? roundData.duration_ms, event.timestamp); } } } } if(event.type === "agent:complete") { discardAgentStreams(event.agent || "coordinator"); updateHeaderMetrics(event.data); } if(activeInspectorPanel === "inspector-usage" && event.type === "agent:round") scheduleUsageRefresh(); if(activeInspectorPanel === "inspector-agents") scheduleInspectorAgentsRefresh(); if(event.source === "graph" || event.source === "plan" || event.type.includes("task:") || event.type.startsWith("plan:")){ scheduleGraphPlanReload(); } return; }
  if(event.event === "result") { const resultAgent=event.agent || "coordinator"; discardAgentStreams(resultAgent); if(selectedAgent === "all" || selectedAgent === resultAgent) loadHistory().catch(error=>trace("聚合会话加载失败",error.message)); updateHeaderMetrics(event); refreshOpenContextGraph(); scheduleGraphPlanReload(); pushTraceEvent(event); indexTraceEvent(event); tracePayload({...event,message:`${event.provider} · ${event.model}`,data:event.usage}); return; }
  if(event.event === "error") { setWorkspaceIndicator(sessionId,"error"); const errorEvent={...event,type:"agent:error",agent:event.agent || "coordinator"}; pushTraceEvent(errorEvent); indexTraceEvent(errorEvent); tracePayload(errorEvent); renderAgentSelector(currentAgents); const retryNote = runRetryCount > 0 ? `（已重试 ${runRetryCount} 次后失败）` : ""; appendRunErrorBlock("运行失败", `${event.message}${retryNote}`); setStatus("运行失败", "error"); finish(); return; }
  if(event.event === "stopped") { setWorkspaceIndicator(sessionId,"done"); pushTraceEvent(event); indexTraceEvent(event); tracePayload(event); }
  if(event.event === "done") { setWorkspaceIndicator(sessionId,"done"); finish(); refreshOpenContextGraph(); scheduleGraphPlanReload(); }
}
const traceStreamReader=createTraceStreamReader({
  loadHeaders:()=>getTraceStreams(sessionId),
  loadRange:(streamId,cursor)=>getTraceStream(sessionId,streamId,cursor),
  onDelta:(agent,data)=>{if(selectedAgent==='all'||selectedAgent===agent)renderStreamDelta(agent,data);},
  onError:error=>trace('Trace',error.message),
});
function finish() { clearCompactStatus(); streamController.clear(); runStreamController.closeGraph(); /* lifecycle SSE drains committed tail and closes itself */ setRunning(false); runRetryCount = 0; if(!$("status").classList.contains("error")) setStatus("准备就绪"); }
/* ---- Slash commands -------------------------------------------------- */
function showSlashHelp() {
  chatView.removeWelcome();
  // Rendered from the catalog so `/help` and the composer palette cannot drift.
  const body=SLASH_COMMANDS.map((entry,index)=>{
    const previous=SLASH_COMMANDS[index-1];
    const heading=!previous || previous.group!==entry.group ? `<tr class="slash-help-group"><td colspan="2">${escapeHtml(entry.group)}</td></tr>` : "";
    const command=`/${escapeHtml(entry.command)}${entry.args?` ${escapeHtml(entry.args)}`:""}`;
    return `${heading}<tr><td>${command}</td><td>${escapeHtml(entry.description)}</td></tr>`;
  }).join("");
  const el=document.createElement("article"); el.className="message assistant";
  el.innerHTML=`<div class="message-meta"><div class="role role-agent"><i></i><span>斜杠指令</span></div><small>帮助 · 输入 / 唤起面板</small></div><div class="bubble markdown"><table><thead><tr><th>指令</th><th>说明</th></tr></thead><tbody>${body}</tbody></table><p>参数支持引号分组、反斜杠转义与 <code>--key=value</code> 命名参数。</p></div>`;
  $("chat").append(el); chatView.scrollToLatestIfFollowing();
}
function sessionByName(name) { return workspaceController.getSessions().find(item=>item.name===name || item.id===name); }
async function switchSessionByName(name) { const target=sessionByName(name); if(!target){ setStatus(`未找到会话「${name}」`,"error"); return; } await switchSession(target.id); trace("已切换会话", target.name); }
async function deleteSessionByName(name) { const target=sessionByName(name); if(!target){ setStatus(`未找到会话「${name}」`,"error"); return; } await deleteSession(target.id, target.name); }

/** Open one session's workspace directory in the OS file browser. */
async function openSessionWorkspace(targetId) { await openSessionWorkspaceRequest(targetId); trace("Workspace directory opened", targetId); }

/**
 * Delete one session, whichever row or command asked for it.
 *
 * The session may already be gone (another window, or a stale list), which is
 * not a failure: the list is reloaded either way so the row disappears.
 */
async function deleteSession(targetId, name="") { if(!confirm(`删除会话「${name||targetId}」及其所有数据？此操作不可恢复。`)) return; const result=await deleteSessionRequest(targetId); await loadWorkspaces(); if(hasSelectedSession()) await loadHistory(); if(result.missing){ trace("会话已不存在",`${name||targetId} 已被移除，已切换到有效会话。`); return; } setStatus(`已删除会话「${name||targetId}」`); trace("会话已删除", name||targetId); }
async function runStop() { const receipt=await runController.control({agent_id:selectedAgent,action:"stop",reason:"user_requested"}); $("stop").disabled=true; setStatus(selectedAgent==="all"?"等待全部 Agent 安全停止":`等待 ${selectedAgent} 安全停止`, "running"); return receipt; }
async function runForceStop() { const label=selectedAgent==="all"?"整个运行":selectedAgent;if(!confirm(`强行停止 ${label}？`)) return; $("force-stop").disabled=true; $("stop").disabled=true; return runController.control({agent_id:selectedAgent,action:"force_stop",reason:"user_requested"}); }
let compacting=false;
async function runCompact(agent="coordinator") {
  if(compacting){ setStatus("压缩已在进行中…", "running"); return; }
  if($("composer").hidden){ setStatus("运行结束后才能压缩上下文", "error"); return; }
  compacting=true; $("message").disabled=true;
  const startedSession=sessionId;
  try {
    setStatus("正在压缩上下文…", "running"); trace("上下文压缩", `开始压缩 ${agent} 的上下文…`);
    const response=await runController.compact(agent);
    if(!response.ok || !response.body){ const payload=await response.json().catch(()=>({})); const detail=payload.detail||`${response.status} ${response.statusText}`; setStatus(`压缩失败：${detail}`, "error"); trace("压缩失败", detail); return; }
    const reader=response.body.getReader(); const decoder=new TextDecoder(); let buffer="";
    while(true){ const {done, value}=await reader.read(); if(done) break; buffer+=decoder.decode(value,{stream:true}); const lines=buffer.split("\n"); buffer=lines.pop()||""; for(const line of lines){ if(!line.trim()) continue; let record; try{ record=JSON.parse(line); }catch{ continue; } handleCompactStage(record, startedSession, agent); } }
  } catch(error){ setStatus(`压缩失败：${error.message}`,"error"); trace("压缩失败", error.message); }
  finally { compacting=false; if(sessionId===startedSession) $("message").disabled=false; }
}
function handleCompactStage(record, startedSession, requestedAgent="coordinator") {
  if(sessionId!==startedSession) return; /* 切换会话后忽略旧压缩流 */
  const {stage, detail, kind, error="", delta="", raw_content:rawContent=""}=record;
  const eventAgent=record.agent||requestedAgent||"coordinator";
  const compactionId=`manual:${startedSession}:${eventAgent}`;
  if(kind==="delta"){
    /* The compactor streams its summary; route chunks through the same
       coalesced path the automatic (in-run) events already use so the card is
       not rebuilt once per chunk. */
    compactCardEvent({type:"context:compact_delta", agent:eventAgent, data:{stage, detail, kind, error, delta, compaction_id:compactionId}}, true);
    return;
  }
  compactCardEvent({agent:eventAgent, data:{stage, detail, kind, error, compaction_id:compactionId}}, true);
  if(kind==="error"){ const diagnostic=error ? `${detail}\n原因：${error}` : detail; setStatus(detail,"error"); trace("压缩失败", diagnostic); appendRunErrorBlock("上下文压缩失败", diagnostic, rawContent); }
  else if(stage==="done"){ setStatus(detail,"idle"); trace("上下文压缩", detail); loadInspectorAgents().catch(()=>{}); }
  else setStatus(detail,"running");
}
const slashHandlers = {
  help: ()=> showSlashHelp(),
  "new": (args)=> args.length ? createAndSwitchSession(args.join(" "), null, workspaceController.getDefaultNewSessionProjectId()) : setStatus("用法：/new <会话名>", "error"),
  "switch": (args)=> args.length ? switchSessionByName(args.join(" ")).catch(error=>setStatus(`切换失败：${error.message}`,"error")) : setStatus("用法：/switch <会话名>", "error"),
  clear: ()=> { renderMessagesInto([]); trace("聊天区已清空","仅清空当前视图，会话记录仍会保留。"); },
  connectors: ()=> openConnectorDialog(),
  settings: (args,flags)=> openSettings(flags.panel || "connection"),
  plan: ()=> selectInspectorPanel("inspector-plan"),
  agents: ()=> selectInspectorPanel("inspector-agents"),
  usage: ()=> selectInspectorPanel("inspector-usage"),
  trace: ()=> selectInspectorPanel("inspector-trace"),
  stop: ()=> runStop().catch(error=>trace("停止失败",error.message)),
  "force-stop": ()=> runForceStop().catch(error=>trace("强行停止失败",error.message)),
  agent: (args)=> args.length ? selectAgent(args[0]) : setStatus("用法：/agent <agentId>，可用 /agents 查看", "error"),
  delete: (args)=> args.length ? deleteSessionByName(args.join(" ")).catch(error=>{ setStatus(`删除失败：${error.message}`,"error"); trace("删除失败",error.message); }) : setStatus("用法：/delete <会话名>", "error"),
  compact: (args,flags)=> runCompact(String(flags.agent || "coordinator")),
};
function dispatchSlashCommand(parsed) {
  const { command, args, flags } = parsed;
  const handler = slashHandlers[command];
  if(!handler){ setStatus(`未知指令 /${command}，输入 /help 查看可用指令`, "error"); return; }
  handler(args, flags);
}

/** Resize the composer to its content, restoring the compact size when empty. */
function resizeComposer() { const el=$("message"); el.style.height="auto"; if(el.value) el.style.height=`${Math.min(el.scrollHeight,230)}px`; }
function applyRunGraphEvent(event) { if(event?.kind!=="angelus.run-graph-event") return; const data=event.data||{}; if(event.type==="run.state_changed" && data.to) currentRunGraph={...currentRunGraph,state:data.to,error:data.error||currentRunGraph.error,stop_reason:data.reason||currentRunGraph.stop_reason}; if(event.node_id){const nodes=[...(currentRunGraph.nodes||[])];let node=nodes.find(item=>item.id===event.node_id);if(!node){node={id:event.node_id,kind:"agent",origin:data.origin||"runtime",parent_id:data.parent_id||data.parent||data.reply_to||null,state:"pending",task_id:data.task_id||null,plan_task_id:data.plan_task_id||null,message:"",error:null,reason:null,updated_at:null};nodes.push(node);}const declaredParent=data.parent_id||data.parent||data.reply_to||null;if(declaredParent && declaredParent!==event.node_id) node.parent_id=declaredParent;if(data.task_id) node.task_id=data.task_id;if(event.type==="node.state_changed"&&data.to){node.state=data.to;node.error=data.error||null;node.reason=data.reason||null;}if(data.message)node.message=data.message;node.updated_at=event.occurred_at||node.updated_at;currentRunGraph={...currentRunGraph,nodes};}renderAgentSelector(currentAgents);if(currentAgents.length)renderAgentTopology(currentAgents.filter(agent=>agent.id!=="all"),currentRunGraph); }
function handleRunGraphEvent(event) { applyRunGraphEvent(event); scheduleGraphPlanReload(); if(event.type==="node.state_changed" && event.data?.to==="failed") appendRunErrorBlock(`Agent ${event.node_id||"未知"} 运行失败`,String(event.data?.error||event.data?.message||"未知错误")); if(event.type==="run.state_changed" && ["completed","failed","stopped","interrupted"].includes(event.data?.to)){ loadHistory().catch(error=>trace("会话历史刷新失败",error.message)); loadTrace(true).catch(error=>trace("Trace 刷新失败",error.message)); setWorkspaceIndicator(sessionId,event.data.to==="failed"?"error":"done"); finish(); } }
function connectRunGraphEvents() { runStreamController.connectGraph(); }
function connectLifecycleEvents() { runStreamController.connectLifecycle(); }
async function restoreRunState() { if(!hasSelectedSession()) return; try { const [status,graph]=await Promise.all([getRunStatus(sessionId),getGraph(sessionId).catch(()=>null)]); if(graph?.kind==="angelus.run-graph") currentRunGraph=graph; const runState=String(status?.status||currentRunGraph.state||"idle"); const active=Boolean(status?.active)||["queued","preparing","materializing_tools","connecting_mcp","materializing_swarm","loading_context","running","stopping","force_stopping"].includes(runState); if(active){ setWorkspaceIndicator(sessionId,"running"); setRunning(true); setStatus("正在执行", "running"); connectRunGraphEvents(); connectLifecycleEvents(); void traceStreamReader.refresh(); return; } if(["failed","interrupted"].includes(runState)){ setWorkspaceIndicator(sessionId,"error"); setStatus("上次运行失败","error"); appendRunErrorBlock("上次运行失败",status?.error||currentRunGraph.error||""); } else if(runState === "completed"){ setWorkspaceIndicator(sessionId,"done"); setStatus("已完成"); } else if(runState === "stopped"){ setWorkspaceIndicator(sessionId,"done"); setStatus("已停止"); } else { setWorkspaceIndicator(sessionId,"idle"); setRunning(false); } } catch(error) { appendRunErrorBlock("运行状态加载失败",error.message); trace("运行状态加载失败", error.message); } }
slashPalette = createSlashPalette({
  input: $("message"),
  root: $("slash-palette"),
  describeAvailability: (entry) => slashAvailability(entry, { running: runActive, hasSession: hasSelectedSession() }),
});
/* ---- Context block order -------------------------------------------------
   The order lives in the session's run profile, so this side owns no copy of
   the list: it reads the backend's own composition preview and reports moves,
   then re-reads the preview to paint what is actually saved. */

/** Read the next run's context blocks, in the order it will compose them. */
async function loadContextOrder() {
  const target = sessionId;
  if (!target) {
    contextOrder = { sessionId: "", rows: [], handler: "", error: "尚未选择会话，无法读取上下文块。", busy: false };
    composerScope?.refresh();
    return;
  }
  const ticket = ++contextOrderTicket;
  contextOrder = { ...contextOrder, sessionId: target, busy: true, error: "" };
  composerScope?.refresh();
  try {
    const preview = await previewContext(target, "coordinator");
    if (ticket !== contextOrderTicket) return;
    contextOrder = {
      sessionId: target,
      rows: preview.blocks || [],
      handler: preview.context_handler || "",
      error: "",
      busy: false,
    };
  } catch (error) {
    if (ticket !== contextOrderTicket) return;
    contextOrder = { sessionId: target, rows: [], handler: "", error: contextOrderFailure(error.message), busy: false };
  }
  composerScope?.refresh();
}

/** Turn the backend's precondition failure into an actionable sentence. */
function contextOrderFailure(message) {
  const text = String(message || "");
  if (/api key/i.test(text)) return "需要先为本会话的连接器保存密钥，才能读取上下文块的来源与顺序。";
  if (text.includes("尚未选择会话")) return text;
  return `读取上下文块失败：${text}`;
}

/** Replace this session's ordering table, sparing every other profile field. */
async function persistContextOrder(priorities) {
  const target = sessionId;
  if (!target) throw new Error("尚未选择会话");
  const url = `/api/sessions/${encodeURIComponent(target)}/run-profile`;
  // Read-modify-write against the session's own profile. A body built from the
  // settings form would copy whatever scope that page is editing - the global
  // defaults, or another session - into this session's profile.
  const profile = await loadRunProfile(url);
  const settings = { ...(profile.effective || {}), context_block_order: priorities };
  // Connector-owned and derived keys are never part of a profile document.
  ["connector_id", "provider", "model", "api_url", "api_key", "context_settings", "enable_shell", "enable_swarm"]
    .forEach((key) => delete settings[key]);
  const saved = await saveRunProfile(url, { settings });
  // Both editors read `currentProfile`; repaint it only while the settings page
  // is showing this same session, so another scope is never overwritten.
  if (currentProfile && (profileWorkspaceId || sessionId) === target && $("profile-scope")?.value !== "global") {
    applyProfile(saved);
  }
  return saved;
}

/** Store the visible order as sparse priorities: equal values would fall back
    to declaration order and disagree with what the list shows. */
async function saveContextOrder(rows) {
  const priorities = {};
  rows.forEach((row, index) => { priorities[row.source] = (index + 1) * 10; });
  return persistContextOrder(priorities);
}

/** Move one block, then repaint from a fresh preview rather than the guess. */
async function reorderContextBlocks(from, to) {
  const rows = contextOrder.rows || [];
  if (!sessionId || contextOrder.busy) return;
  if (!Number.isInteger(from) || !Number.isInteger(to)) return;
  if (from < 0 || to < 0 || from >= rows.length || to >= rows.length) return;
  const next = [...rows];
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  const previous = rows;
  contextOrder = { ...contextOrder, rows: next, busy: true, error: "" };
  composerScope?.refresh();
  try {
    await saveContextOrder(next);
  } catch (error) {
    trace("保存上下文块顺序失败", error.message);
    // The list must not keep showing an order that was never stored.
    contextOrder = { ...contextOrder, rows: previous, busy: false, error: `保存顺序失败：${error.message}` };
    composerScope?.refresh();
    return;
  }
  await loadContextOrder();
}

/** Forgetting the table returns every block to its own default position. */
async function resetContextOrder() {
  if (!sessionId || contextOrder.busy) return;
  contextOrder = { ...contextOrder, busy: true, error: "" };
  composerScope?.refresh();
  try {
    await persistContextOrder({});
  } catch (error) {
    trace("重置上下文块顺序失败", error.message);
    contextOrder = { ...contextOrder, busy: false, error: `重置顺序失败：${error.message}` };
    composerScope?.refresh();
    return;
  }
  await loadContextOrder();
}

// The composer's own connector and toolset. Both write through the session's
// run profile - the same keys the Agent settings page edits - so this component
// only ever reads a snapshot and reports changes.
agentWorkspace = createAgentWorkspace({
  dialog:$("agent-workspace-dialog"),unsavedDialog:$("agent-workspace-unsaved"),
  readSession:()=>sessionId?{id:sessionId,name:workspaceController.getSessions().find(row=>row.id===sessionId)?.name||sessionId}:null,
  onSaved:()=>{loadInspectorAgents().catch(error=>trace("执行图加载失败",error.message));},
  onContext:id=>openAgentContextInspector(id).catch(error=>trace("上下文加载失败",error.message)),
  onSettings:()=>openSettings("agent"),
});
$("open-agent-workspace").addEventListener("click",()=>agentWorkspace.open());

function confirmConnectorLeave() {
  const dialog=$("connector-unsaved-dialog");
  if(dialog.open) return Promise.resolve("cancel");
  return new Promise(resolve => {
    const finish = choice => { dialog.close(); cleanup(); resolve(choice); };
    const save = () => finish("save"), discard = () => finish("discard"), cancel = () => finish("cancel");
    const escape = event => { event.preventDefault();cancel(); };
    const cleanup = () => {
      $("connector-save-continue").removeEventListener("click",save);
      $("connector-discard").removeEventListener("click",discard);
      $("connector-keep-editing").removeEventListener("click",cancel);
      dialog.removeEventListener("cancel",escape);
    };
    $("connector-save-continue").addEventListener("click",save);
    $("connector-discard").addEventListener("click",discard);
    $("connector-keep-editing").addEventListener("click",cancel);
    dialog.addEventListener("cancel",escape);dialog.showModal();
  });
}
connectorWorkspace = createConnectorWorkspace({
  elements: {name:$("connector-name"),provider:$("provider"),model:$("model"),apiUrl:$("api-url"),apiKey:$("api-key"),
    modelsUrl:$("models-url"),title:$("connector-editor-title"),subtitle:$("connector-editor-subtitle"),
    status:$("connector-draft-status"),save:$("save-connector"),remove:$("delete-connector"),
    warning:$("connector-shared-warning"),keyStatus:$("connector-key-status"),test:$("test-connector"),
    use:$("use-connector"),binding:$("connector-binding-status"),feedback:$("connector-editor-feedback"),
    search:$("connector-search"),list:$("connector-list")},
  readState:()=>({connectors:connectorChoices,activeId:connectorId,loading:connectorsLoading}),
  readTemporary:()=>({provider:"openai",model:"",api_url:"",api_key:""}),
  onDraftChange:()=>modelPicker?.invalidate(),
  onSave:async(id,draft)=>{const row=id?await updateConnector(id,draft):await saveNewConnector(draft);await loadConnectors(connectorId);return row;},
  onRemove:async id=>{await removeSavedConnector(id);if(connectorId===id)connectorId="";await loadConnectors(connectorId);},
  onUse:async id=>{if(!sessionId)throw new Error(t("connectors.needSession"));await selectConnector(id);},
  onTest:testConnector,
  confirmLeave:confirmConnectorLeave,
  confirmDelete:name=>confirm(t("connectors.deleteConfirm",{name})),
});
modelPicker = createModelPicker({
  input: $("model"), list: $("remote-models"), button: $("fetch-models"),
  feedback: $("model-discovery-feedback"),
  readDraft: () => connectorWorkspace.discoveryDraft(),
  fetchModels,
  sources: [$("provider"), $("api-url"), $("api-key"), $("models-url")],
  onSelect:()=>{connectorWorkspace.markDirty();updateModelSummary();},
});
async function closeConnectorSettings() { if(await connectorWorkspace.canLeave()) $("settings-dialog").close(); }
$("close-settings").addEventListener("click",closeConnectorSettings);
$("settings-dialog").addEventListener("cancel",event=>{event.preventDefault();closeConnectorSettings();});

composerScope = createComposerScope({
  connectorChip: $("composer-connector"),
  connectorPanel: $("composer-connector-panel"),
  chip: $("composer-tools"),
  summary: $("composer-tools-summary"),
  panel: $("composer-tool-panel"),
  readState: () => ({ connectors: connectorChoices, connectorId, connectorsLoading, policy: currentProfile?.effective?.tool_permissions || {}, catalog: toolRegistryGroups, systemPrompt: $("system-prompt")?.value ?? "", order: contextOrder }),
  onConnector: (id) => { selectConnector(id).catch((error) => trace("切换连接器失败", error.message)); },
  onPermission: (patch) => applyToolPermission(patch).catch((error) => trace("保存工具权限失败", error.message)),
  onSystemPrompt: (text) => { const field = $("system-prompt"); if (field) field.value = text; persistSettings().catch((error) => trace("保存运行档案失败", error.message)); },
  onReorder: (from, to) => { reorderContextBlocks(from, to).catch((error) => trace("保存上下文块顺序失败", error.message)); },
  onResetOrder: () => { resetContextOrder().catch((error) => trace("重置上下文块顺序失败", error.message)); },
  onOpen: (target) => { composerAdd.close(); slashPalette?.close(); if (target === "tools") loadContextOrder().catch((error) => trace("读取上下文块失败", error.message)); },
});
composerScope.refresh();
$("composer").addEventListener("submit", async event=>{
  event.preventDefault();
  const snapshot=imageComposer.beginSend(); const files=fileComposer.beginSend(); if(!snapshot && !files.length)return;
  const draft=snapshot || {sessionId, message: $("message").value, images: []};
  let accepted=false;
  try {
    if(runActive){ await sendSteer(draft.message); accepted=true; }
    else {
      const parsed=draft.images.length || files.length ? null : parseSlashCommand(draft.message);
      if(parsed){ dispatchSlashCommand(parsed); accepted=true; }
      else accepted=await start(draft.message,draft.images,draft.sessionId,files);
    }
  } catch(error){ if(draft.sessionId===sessionId)setSteerStatus(`发送失败：${error.message}`,"error"); }
  finally { if(snapshot) imageComposer.finishSend(snapshot,accepted); fileComposer.finishSend(accepted); slashPalette?.refresh(); }
});
$("message").addEventListener("keydown", (event)=>{
  // The palette owns ↑↓/Tab/Esc while it is open, and consumes Enter only
  // while it has something left to complete.
  if(slashPalette?.handleKeydown(event)) return;
  // Plain Enter submits; Shift/Alt+Enter insert a newline in the textarea.
  if(event.key !== "Enter" || event.shiftKey || event.altKey || event.isComposing) return;
  event.preventDefault();
  $("composer").requestSubmit();
});
$("message").addEventListener("input", resizeComposer);
$("model").addEventListener("input",updateModelSummary); $("provider").addEventListener("change",()=>{applyProviderPreset(); updateModelSummary();});
$("stop").addEventListener("click", ()=>runStop().catch(error=>trace("停止失败",error.message)));
$("force-stop").addEventListener("click", ()=>runForceStop().catch(error=>trace("强行停止失败",error.message)));
$("context-graph-dialog").addEventListener("close",()=>{if(!$("context-graph-dialog").open){contextReader.reset();callReader.reset();}});
$("close-context-graph").addEventListener("click", ()=>{contextDialogAgent="";contextDialogLoaded.clear();$("context-graph-dialog").close();});
document.querySelectorAll("[data-context-dialog-tab]").forEach(button=>button.addEventListener("click",()=>{const tab=button.dataset.contextDialogTab;selectContextDialogTab(tab);ensureContextDialogTab(tab);}));
$("workspace").addEventListener("change", event=>{const nextWorkspaceId=event.target.value;switchSession(nextWorkspaceId).then(()=>trace("已切换会话", event.target.options[event.target.selectedIndex].text)).catch(error=>trace("会话切换失败",error.message));});
$("session-filter")?.addEventListener("input", (event)=>filterRecentSessions(event.target.value));
/** Ask the loopback backend to show the host operating system's folder picker. */
async function pickWorkspaceDirectory() { const payload=await pickWorkspaceDirectoryRequest(); return payload.cancelled ? null : String(payload.path||""); }
async function createAndSwitchSession(name, projectPath=null, projectId=null) {
  if(!name?.trim()) return;
  try {
    const selectedPath=projectPath || null;
    const session=await createSessionRequest({name,projectPath:selectedPath,projectId:projectId || null});
    // Refresh before switchSession validates membership. The old list is a
    // snapshot from before POST, so validating first falsely reported a
    // successfully created Session as unknown.
    await loadWorkspaces(session.id);
    await switchSession(session.id);
    trace("已创建并切换会话",session.name);
  } catch(error) {
    // The record may have been created before a later view-rehydration request failed.
    await loadWorkspaces().catch(()=>{});
    trace("创建或切换会话失败",error.message);
    alert(`无法创建或切换会话：${error.message}`);
  }
}
function populateNewSessionProjects() {
    const select=$("new-session-project");
    if(!select) return;
    const allProjects=workspaceController.getProjects();
    const active=allProjects.filter((project)=>!project.archived_at);
    const options=active.length ? active : allProjects;
    select.innerHTML=options.map((project)=>`<option value="${escapeHtml(project.id)}">${escapeHtml(project.name)}（${escapeHtml(project.id)}）</option>`).join("");
    select.value=workspaceController.getDefaultNewSessionProjectId() || "";
}
/** Open an in-page dialog so session creation does not depend on browser prompts. */
$("new-workspace").addEventListener("click", ()=>{
  const dialog=$("new-session-dialog");
  const input=$("new-session-name");
  const path=$("new-session-path");
  input.value="";
  path.value="";
  populateNewSessionProjects();
  $("new-session-feedback").textContent="";
  dialog.showModal();
  input.focus();
});
$("cancel-new-session").addEventListener("click", ()=>$("new-session-dialog").close());
$("choose-session-directory").addEventListener("click",async()=>{const button=$("choose-session-directory"),feedback=$("new-session-feedback");button.disabled=true;feedback.textContent="正在打开目录选择器…";try{const path=await pickWorkspaceDirectory();if(!path){$("new-session-dialog").close();return;}$("new-session-path").value=path;feedback.textContent="已选择项目目录。";}catch(error){feedback.textContent=`无法选择目录：${error.message}`;}finally{button.disabled=false;}});
$("new-session-form").addEventListener("submit", async event=>{
  event.preventDefault();
  const input=$("new-session-name");
  const name=input.value.trim();
  if(!name) { input.focus(); return; }
  const projectPath=$("new-session-path").value.trim();
  const projectId=$("new-session-project")?.value || null;
  $("new-session-dialog").close();
  await createAndSwitchSession(name,projectPath,projectId);
});
$("new-project")?.addEventListener("click", ()=>{
  const dialog=$("new-project-dialog");
  $("new-project-name").value="";
  $("new-project-id").value="";
  $("new-project-feedback").textContent="";
  dialog.showModal();
  $("new-project-name").focus();
});
$("cancel-new-project")?.addEventListener("click", ()=>$("new-project-dialog").close());
$("new-project-form")?.addEventListener("submit", async event=>{
    event.preventDefault();
    const name=$("new-project-name").value.trim();
    const projectId=$("new-project-id").value.trim();
    const feedback=$("new-project-feedback");
    if(!name){ $("new-project-name").focus(); return; }
    try{
        const created=await workspaceController.createProject(name, projectId || null);
        $("new-project-dialog").close();
        sessionController.render();
        trace("已创建项目组",`${created?.name || name}（${created?.id || ""}）`);
    }catch(error){
        feedback.textContent=`无法创建项目组：${error.message}`;
    }
});
function moveSessionGroupLabel(groupId) {
    if (groupId === UNASSIGNED_GROUP) return t("nav.unassigned");
    return workspaceController.getProjects().find((item) => item.id === groupId)?.name || groupId;
}
function updateMoveSessionSubmit() {
    const dialog = $("move-session-dialog");
    const submit = $("move-session-submit");
    if (!dialog || !submit) return;
    const target = $("move-session-target")?.value || "";
    submit.disabled = !target || target === dialog.dataset.currentGroup;
}
function openMoveSessionDialog(targetSessionId, sessionName = "") {
    const dialog = $("move-session-dialog");
    const session = workspaceController.getSessions().find((item) => item.id === targetSessionId);
    if (!dialog || !session) return;
    const currentGroup = groupKeyForSession(session);
    const projects = workspaceController.getProjects().filter((project) => !project.archived_at);
    const options = projects.map((project) => ({ id: project.id, label: project.name }));
    options.push({ id: UNASSIGNED_GROUP, label: t("nav.unassigned") });
    const select = $("move-session-target");
    select.innerHTML = options.map((option) => `<option value="${escapeHtml(option.id)}">${escapeHtml(option.label)}</option>`).join("");
    select.value = options.some((option) => option.id === currentGroup) ? currentGroup : (options[0]?.id || "");
    dialog.dataset.sessionId = targetSessionId;
    dialog.dataset.currentGroup = currentGroup;
    $("move-session-summary").textContent = t("session.moveSummary", { name: sessionName || session.name, group: moveSessionGroupLabel(currentGroup) });
    $("move-session-feedback").textContent = "";
    updateMoveSessionSubmit();
    dialog.showModal();
    select.focus();
}
$("move-session-target")?.addEventListener("change", updateMoveSessionSubmit);
$("cancel-move-session")?.addEventListener("click", () => $("move-session-dialog").close());
$("move-session-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const dialog = $("move-session-dialog");
    const targetSessionId = dialog.dataset.sessionId || "";
    const targetGroupId = $("move-session-target").value || "";
    const feedback = $("move-session-feedback");
    const submit = $("move-session-submit");
    if (!targetSessionId || !targetGroupId || targetGroupId === dialog.dataset.currentGroup) return;
    const idleLabel = submit?.textContent || "";
    if (submit) { submit.disabled = true; submit.textContent = t("session.movePending"); }
    feedback.textContent = "";
    try {
        await workspaceController.moveSession(targetSessionId, targetGroupId);
        dialog.close();
        sessionController.render();
        if (targetSessionId === sessionId) notesView.setSession(sessionId);
        const message = t("session.moved");
        setStatus(message, "idle");
        trace(message, moveSessionGroupLabel(targetGroupId));
    } catch (error) {
        feedback.textContent = t("session.moveFailed", { detail: error.message });
        setStatus(t("session.moveFailed", { detail: error.message }), "error");
        trace("移动会话失败", error.message);
    } finally {
        if (submit) submit.textContent = idleLabel;
        updateMoveSessionSubmit();
    }
});
// Desktop sidecars can briefly serve a cached template while a fresh script
// is loaded. Optional profile controls must not prevent every later event
// binding in that mixed-version window.
$("profile-scope")?.addEventListener("change",()=>restoreSettings().then(()=>loadConnectors(connectorId)).catch(error=>trace("加载运行档案失败",error.message)));
$("restore-profile-inheritance")?.addEventListener("click",async()=>{if($("profile-scope")?.value==="global")return;try{const target=profileWorkspaceId||sessionId;const profile=await deleteRunProfile(target);applyProfile(profile);await loadConnectors(connectorId);}catch(error){trace("恢复默认档案失败",error.message);}});
$("new-connector").addEventListener("click", openConnectorDialog);
$("open-settings").addEventListener("click", ()=>openSettings());
$("close-settings").addEventListener("click", ()=>$("settings-dialog").close());
$("open-external-agent-hub").addEventListener("click", () => externalAgentHubView.open().catch((error) => trace("External Agent Hub 加载失败", error.message)));
$("close-external-agent-hub").addEventListener("click", () => externalAgentHubView.close());
document.querySelectorAll("[data-settings-section]").forEach(button=>button.addEventListener("click",()=>showSettingsSection(button.dataset.settingsSection)));
$("refresh-plugins").addEventListener("click",async()=>{const button=$("refresh-plugins");if(button)button.disabled=true;try{const {summary}=await pluginController.rescan();renderPluginStatusList();const parts=[];if(summary?.added?.length)parts.push(`新发现 ${summary.added.length} 个`);if(summary?.loaded?.length)parts.push(`新加载 ${summary.loaded.length} 个`);if(summary?.removed?.length)parts.push(`移除 ${summary.removed.length} 个`);setPluginFeedback(parts.length?`已重新扫描：${parts.join("，")}。`:"已重新扫描，无变化。","success");}catch(error){setPluginFeedback(`重新扫描失败：${error.message}`,"error");}finally{if(button)button.disabled=false;}});
$("mcp-transport").addEventListener("change",updateMcpTransportFields);
$("mcp-auth-type").addEventListener("change",updateMcpTransportFields);
$("new-mcp-server").addEventListener("click",resetMcpForm);
$("mcp-server-form").addEventListener("submit",event=>saveMcpServer(event).catch(error=>setMcpFeedback(`保存失败：${error.message}`,"error")));
$("probe-mcp-server").addEventListener("click",async()=>{const id=$("mcp-server-id").value;if(!id)return;setMcpFeedback("正在测试连接…");try{const server=await mcpController.probe(id);await loadMcpConsole();selectMcpServer(id);setMcpFeedback(server.probe?.ok?"连接成功，能力缓存已更新。":`连接失败：${server.probe?.error||"未知错误"}`,server.probe?.ok?"success":"error");}catch(error){setMcpFeedback(`连接失败：${error.message}`,"error");}});
$("connect-mcp-oauth").addEventListener("click",async()=>{const id=$("mcp-server-id").value;if(!id)return;try{const redirect_uri=`${location.origin}/api/mcp/oauth/callback`;const payload=await connectMcpOauth(id,redirect_uri);window.open(payload.authorization_url,"mcp-oauth","popup,width=680,height=760");setMcpFeedback("已打开 OAuth 授权窗口；完成后重新载入此页。","success");}catch(error){setMcpFeedback(`OAuth 连接失败：${error.message}`,"error");}});
$("disconnect-mcp-oauth").addEventListener("click",async()=>{const id=$("mcp-server-id").value;if(!id)return;try{await disconnectMcpOauth(id);await loadMcpConsole();selectMcpServer(id);setMcpFeedback("OAuth token 已删除。","success");}catch(error){setMcpFeedback(`OAuth 断开失败：${error.message}`,"error");}});
$("delete-mcp-server").addEventListener("click",async()=>{const id=$("mcp-server-id").value;if(!id||!confirm("删除这个全局 MCP 服务器及其加密凭据？"))return;try{await mcpController.remove(id);await loadMcpConsole();setMcpFeedback("服务器已删除。","success");}catch(error){setMcpFeedback(`删除失败：${error.message}`,"error");}});
$("mcp-approval-form").addEventListener("submit",event=>{event.preventDefault();answerMcpApproval("allow").catch(error=>trace("MCP 审批失败",error.message));});
$("reject-mcp-approval").addEventListener("click",()=>answerMcpApproval("reject").catch(error=>trace("MCP 审批失败",error.message)));
$("session-memory-search").addEventListener("input", renderMemorySessionPicker);
$("cancel-new-connector").addEventListener("click", ()=>$("new-connector-dialog").close());
$("refresh-plan").addEventListener("click",()=>loadPlan().catch(error=>trace("任务规划加载失败",error.message)));
$("plan-agent").addEventListener("change",event=>{selectedPlanAgent=event.target.value||"coordinator";localStorage.llmfetcherPlanAgent=selectedPlanAgent;loadPlan().catch(error=>trace("任务规划加载失败",error.message));});
$("refresh-graph").addEventListener("click",()=>loadInspectorAgents().catch(error=>trace("执行图加载失败",error.message)));
$("refresh-trace").addEventListener("click",()=>loadTrace(true).catch(error=>trace("Trace 加载失败",error.message)));
$("load-more-trace").addEventListener("click",()=>loadTrace(false).catch(error=>trace("Trace 加载失败",error.message)));
$("chat").addEventListener("click",event=>{if(event.target.closest("#load-more-messages"))loadOlderMessages().catch(error=>trace("消息加载失败",error.message));});
$("chat").addEventListener("scroll",()=>{if($("chat").scrollTop<=24&&messagesBefore!==null&&!messageLoadPending)loadOlderMessages().catch(error=>trace("消息加载失败",error.message));});
$("scroll-to-bottom")?.addEventListener("click",()=>chatView.followLatest());
$("refresh-usage").addEventListener("click",()=>loadUsage().catch(error=>trace("用量加载失败",error.message)));
if(location.protocol === "file:") trace("服务未启动", "请通过 llmfetcher web 启动控制台，而不是直接打开 HTML 文件。");
async function loadProviders() { try { const {providers}=await loadProvidersRequest(); const select=$("provider"), chosen=select.value; select.innerHTML=providers.map(x=>`<option value="${escapeHtml(x)}">${escapeHtml(providerLabel(x))}</option>`).join(""); select.value=providers.includes(chosen)?chosen:providers[0]; } catch {} }
let contextHandlerSpecs = [];
function contextHandlerLabel(spec) { const key=`settings.contextHandlers.${spec.id}`; const label=t(key); return label===key ? spec.title : label; }
function contextSettingValue(handlerId, key, fallback) { return currentProfile?.effective?.context_handler_settings?.[handlerId]?.[key] ?? fallback; }
function renderContextHandlerSettings(spec) {
  const root=$("context-handler-settings"); if(!root) return;
  const fields=Array.isArray(spec?.settings)?spec.settings:[];
  root.innerHTML=fields.map(field=>{
    const value=contextSettingValue(spec.id, field.key, field.default);
    const title=escapeHtml(field.title||field.key), desc=field.description?`<em>${escapeHtml(field.description)}</em>`:"";
    if(field.type==="boolean") return `<label>${title} ${desc}<input data-context-setting="${escapeHtml(field.key)}" type="checkbox" ${value===true?"checked":""}></label>`;
    if(field.type==="enum") return `<label>${title} ${desc}<select data-context-setting="${escapeHtml(field.key)}">${(field.enum||[]).map(item=>`<option value="${escapeHtml(String(item))}" ${String(item)===String(value)?"selected":""}>${escapeHtml(String(item))}</option>`).join("")}</select></label>`;
    return `<label>${title} ${desc}<input data-context-setting="${escapeHtml(field.key)}" type="${field.type==="number"||field.type==="integer"?"number":"text"}" value="${escapeHtml(String(value??""))}" ${field.minimum!=null?`min="${field.minimum}"`:""} ${field.maximum!=null?`max="${field.maximum}"`:""}></label>`;
  }).join("");
}
function collectContextSettings() {
  const handler=value("context-handler")||currentProfile?.effective?.context_handler||"";
  const existing=JSON.parse(JSON.stringify(currentProfile?.effective?.context_handler_settings||{}));
  const spec=contextHandlerSpecs.find(item=>item.id===handler);
  if(!spec?.settings?.length) return existing;
  const values={...(existing[handler]||{})};
  spec.settings.forEach(field=>{const input=document.querySelector(`[data-context-setting="${CSS.escape(field.key)}"]`); if(!input)return; let value=field.type==="boolean"?input.checked:input.value; if(field.type==="integer")value=Number.parseInt(value,10); if(field.type==="number")value=Number(value); values[field.key]=value;});
  existing[handler]=values; return existing;
}
function renderContextHandlerOptions() { const select=$("context-handler"); if(!select) return; const chosen=select.value||currentProfile?.effective?.context_handler||""; select.innerHTML=contextHandlerSpecs.map(spec=>`<option value="${escapeHtml(spec.id)}">${escapeHtml(contextHandlerLabel(spec))}</option>`).join(""); select.value=contextHandlerSpecs.some(spec=>spec.id===chosen)?chosen:contextHandlerSpecs[0]?.id||""; const spec=contextHandlerSpecs.find(item=>item.id===select.value); const tools=$("context-handler-tools"); if(tools) tools.textContent=spec?.exposed_tools?.length?`Tools: ${spec.exposed_tools.join(", ")}`:"No context-specific tools"; renderContextHandlerSettings(spec); }
/** Load the selectable context handlers once; the labels follow the locale. */
async function loadContextHandlers() { try { await settingsController.loadContextCatalog(); } catch(error) { trace("上下文管理器列表加载失败", error.message); } }
onLocaleChange(() => {
 refreshShellLabels();
 navigationPanel?.localeChanged();
  if($("agent-search")) { $("agent-search").placeholder=t("agentNav.search"); $("agent-search").previousElementSibling.textContent=t("agentNav.search"); }
  sessionController.render();
  renderAgentSelector(currentAgents);
  renderContextHandlerOptions();
  modelPicker?.refresh();
  agentWorkspace?.localeChanged();
  contextReader.localeChanged();
  callReader.localeChanged();
  if($("context-graph-dialog").open) selectContextDialogTab(contextDialogTab);
  loadGraphEditInfo();
  connectorWorkspace?.refresh();
  composerScope?.refresh();
  renderConnectorSelect($("connector"), connectorChoices, connectorId);
});
$("context-handler")?.addEventListener("change", () => renderContextHandlerOptions());
$("context-handler-settings")?.addEventListener("change", () => persistSettings().catch(error => trace("上下文设置保存失败", error.message)));
async function initializeConsole() {
  await initI18n();
 refreshShellLabels();
 navigationPanel?.refresh();
  modelPicker?.refresh();
  agentWorkspace?.localeChanged();
  contextReader.localeChanged();
  callReader.localeChanged();
  if($("context-graph-dialog").open) selectContextDialogTab(contextDialogTab);
  loadGraphEditInfo();
  connectorWorkspace?.refresh();
  composerScope?.refresh();
  initInspectorTabs();
  bindSettingsPersistence();
  // The rebuilt backend currently owns only provider discovery and durable
  // session identity. Plugins, connectors, profiles, graph inspection, and
  // transcript projections are not mounted until their new services exist.
  await loadProviders();
  await loadContextHandlers();
  await loadWorkspaces();
  loadGraphEditInfo();
  // Load durable sessions before optional plugin assets. A broken or slow
  // plugin must not leave the workspace sidebar empty.
  const toolsReady = loadToolRegistry().catch(error => trace("工具目录加载失败，已继续加载工作区", error.message));
  // 启动时先恢复运行档案与连接列表，保证 composer 芯片在直接刷新后也有值。
  await restoreSettings().catch((error) => trace("加载运行档案失败", error.message));
  await loadConnectors(connectorId).catch((error) => trace("加载连接列表失败", error.message));
  await toolsReady;
  if(hasSelectedSession()) { await loadAgents(); await loadHistory(); await restoreRunState(); refreshActiveInspector(); }
  updateModelSummary();
  await initPlugins().catch(error => trace("插件加载失败，已继续加载工作区", error.message));
}
initializeConsole().catch(error=>trace("工作空间/会话加载失败", error.message));





