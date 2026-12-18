/** Plugin lifecycle/settings console and managed-MCP console.
 *
 * This factory owns the plugin and MCP settings state that used to live in
 * app.js. It keeps the existing settings dialog markup and Chinese feedback
 * text, and reaches the backend only through runtime/* (plus the plugin asset
 * loader) so the composition root can stay a coordinator.
 */
import { $, escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { createPluginController } from "./plugin-controller.js";
import { createMcpController } from "./mcp-controller.js";
import { loadPlugins, unloadPlugin } from "../plugins.js?v=plugin-tab-5";
import { connectMcpOauth, disconnectMcpOauth } from "../runtime/mcp-api.js";

export function createPluginMcpSettings({ getActivePane, shell = {} } = {}) {
 const lookup = (id) => (shell.element ? shell.element(id) : $(id));
 const value = (id) => lookup(id)?.value?.trim() ?? "";
 const activePane = () => getActivePane?.() || null;
 const hasSelectedSession = () => {
 const pane = activePane();
 return Boolean(pane?.hasSelectedSession ? pane.hasSelectedSession() : pane?.getSessionId?.());
 };

 let pluginStatuses = [];
 let selectedPluginKey = "";
 let mcpServersState = [];
 let mcpBindingsState = [];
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
 getSessionId: () => activePane()?.getSessionId?.() ?? "",
 hasSession: hasSelectedSession,
 });

 function setPluginFeedback(text = "", state = "") {
 const target = lookup("plugin-settings-feedback");
 if (!target) return;
 target.textContent = text;
 target.className = state ? `plugin-settings-feedback ${state}` : "plugin-settings-feedback";
 }

 function pluginStateLabel(state) {
 return ({ active: "已加载", discovered: "已发现", blocked: "已阻塞", error: "错误", inactive: "未加载" })[state] || state || "未知";
 }

 function pluginSettingsRegistration(name) {
 const bridge = globalThis.window?.Angelus ?? globalThis.Angelus;
 return bridge?.getRegisteredSettings?.().find((item) => item?.plugin === name) || null;
 }

 function pluginKey(plugin) { return plugin.id || plugin.name || ""; }

 function renderPluginStatusList() {
 const list = lookup("plugin-status-list");
 if (!list) return;
 if (!pluginStatuses.length) {
 list.innerHTML = '<p class="empty">未发现插件。</p>';
 lookup("plugin-settings-detail").innerHTML = '<p class="empty">将插件放入受控目录后会在这里显示状态与可用操作。</p>';
 return;
 }
 if (!pluginStatuses.some((item) => pluginKey(item) === selectedPluginKey)) selectedPluginKey = pluginKey(pluginStatuses[0]);
 list.innerHTML = pluginStatuses.map((plugin) => {
 const key = pluginKey(plugin);
 const selected = key === selectedPluginKey;
 const detail = [pluginStateLabel(plugin.state), plugin.registered ? (plugin.enabled ? "已启用" : "未启用") : "未加入工作台"].join(" · ");
 return `<button type="button" class="plugin-status-card ${selected ? "selected" : ""}" data-plugin-key="${escapeHtml(key)}"><i class="plugin-status-dot ${escapeHtml(plugin.state || "")}"></i><span><strong>${escapeHtml(plugin.name || "未命名插件")}</strong><small>${escapeHtml(detail)} · v${escapeHtml(plugin.version || "—")}</small></span></button>`;
 }).join("");
 list.querySelectorAll("[data-plugin-key]").forEach((button) => button.addEventListener("click", () => selectPluginSettings(button.dataset.pluginKey)));
 if (selectedPluginKey) selectPluginSettings(selectedPluginKey);
 }

 async function loadPluginStatuses() {
 await pluginController.loadStatuses();
 renderPluginStatusList();
 const active = pluginStatuses.filter((item) => item.state === "active" && item.enabled).length;
 setPluginFeedback(pluginStatuses.length ? `${pluginStatuses.length} 个已发现 · ${active} 个已加载` : "未发现插件");
 }

 function pluginPermissionLabel(permission) {
 return typeof permission === "object" && permission ? `${permission.action}:${permission.scope}` : String(permission);
 }

 function pluginPermissionsNote(plugin) {
 const requested = Array.isArray(plugin.permissions_requested) ? plugin.permissions_requested : [];
 const granted = Array.isArray(plugin.permissions_granted) ? plugin.permissions_granted : [];
 if (!requested.length) return "该插件未声明额外能力。";
 const grantedKeys = new Set(granted.map(pluginPermissionLabel));
 const missing = requested.filter((item) => !grantedKeys.has(pluginPermissionLabel(item)));
 return missing.length
 ? `加载时需要确认 ${missing.map(pluginPermissionLabel).join("、")} 权限。`
 : `已授予权限：${requested.map(pluginPermissionLabel).join("、")}。`;
 }

 function pluginLifecycleControls(plugin) {
 if (plugin.state === "error") return `<div class="plugin-lifecycle"><p>此插件的 manifest 未通过校验，不能加入或加载。请先修复上方显示的验证错误。</p></div>`;
 if (!plugin.id) return `<div class="plugin-lifecycle"><p>此插件已在受控目录中发现，但尚未加入本机工作台。加入不会执行代码；之后可查看设置并按权限确认加载。</p><button type="button" class="plugin-lifecycle-button register" data-plugin-action="register">加入工作台</button></div>`;
 const active = plugin.state === "active" && plugin.enabled;
 const action = active ? "unload" : "load";
 const label = active ? "卸载插件" : "加载插件";
 const hint = active ? "卸载会停止插件并移除其前端面板；源码和设置会保留。" : pluginPermissionsNote(plugin);
 return `<div class="plugin-lifecycle"><p>${escapeHtml(hint)}</p><button type="button" class="plugin-lifecycle-button ${action}" data-plugin-action="${action}">${label}</button></div>`;
 }

 function bindPluginLifecycleControls(plugin) {
 const button = document.querySelector("[data-plugin-action]");
 if (button) button.addEventListener("click", () => changePluginLifecycle(plugin, button.dataset.pluginAction));
 }

 function pluginThemeControls(plugin) {
 const themes = Array.isArray(plugin.themes) ? plugin.themes : [];
 if (plugin.kind !== "theme_pack" || !themes.length) return "";
 const selected = localStorage.getItem("angelusPluginTheme") || "";
 return `<div class="plugin-theme-controls"><label>皮肤<select id="plugin-theme-choice">${themes.map((theme) => {
 const key = `plugin:${plugin.name}:${theme.id}`;
 return `<option value="${escapeHtml(theme.id)}" ${key === selected ? "selected" : ""}>${escapeHtml(theme.title)} · ${escapeHtml(theme.mode)}</option>`;
 }).join("")}</select></label><button id="apply-plugin-theme" type="button">应用皮肤</button></div>`;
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
 link.addEventListener("error", () => { link.remove(); setPluginFeedback("皮肤资源加载失败，已保留当前主题。", "error"); });
 document.head.append(link);
 document.documentElement.dataset.theme = theme.mode;
 localStorage.setItem("angelusPluginTheme", `plugin:${plugin.name}:${theme.id}`);
 setPluginFeedback(`${theme.title} 已应用。`, "success");
 });
 }

 function renderPluginDetail(plugin, payload = {}) {
 const detail = lookup("plugin-settings-detail");
 if (!detail) return;
 const registration = pluginSettingsRegistration(plugin.name);
 const title = registration?.title || `${plugin.display_name || plugin.name} 设置`;
 const description = registration?.description || "设置保存在本机插件注册表；工具插件在下次加载时读取。";
 const heading = `<div class="plugin-detail-heading"><div><h4>${escapeHtml(title)}</h4><p>${escapeHtml(plugin.name || "插件")} · v${escapeHtml(plugin.version || "—")}</p></div><span class="plugin-state-badge ${escapeHtml(plugin.state || "")}">${escapeHtml(pluginStateLabel(plugin.state))}</span></div>`;
 const themes = pluginThemeControls(plugin);
 const lifecycle = pluginLifecycleControls(plugin);
 if (!plugin.settings_available || !plugin.id) {
 const reason = plugin.error || (plugin.kind === "theme_pack" ? "选择皮肤后即可应用；主题包不执行 Python 代码。" : plugin.settings_available ? "插件尚未写入注册表，无法保存设置。" : "该插件没有声明可配置设置。");
 detail.innerHTML = `${heading}<p class="plugin-settings-note">${escapeHtml(reason)}</p>${themes}${lifecycle}`;
 bindPluginLifecycleControls(plugin);
 bindPluginTheme(plugin);
 return;
 }
 const schema = Array.isArray(payload.settings_schema) ? payload.settings_schema : Object.values(payload.settings_schema || {});
 detail.innerHTML = `${heading}<p class="plugin-settings-note">${escapeHtml(description)}</p>${themes}${lifecycle}<form id="plugin-settings-form" class="plugin-settings-editor">${renderPluginSettingsFields(schema, payload.settings || {})}<div class="plugin-settings-actions"><button type="submit">保存插件设置</button></div></form>`;
 lookup("plugin-settings-form").addEventListener("submit", (event) => savePluginSettings(event, plugin, schema));
 bindPluginLifecycleControls(plugin);
 bindPluginTheme(plugin);
 }

 async function selectPluginSettings(key) {
 selectedPluginKey = key;
 const plugin = pluginStatuses.find((item) => pluginKey(item) === key);
 if (!plugin) return;
 document.querySelectorAll(".plugin-status-card").forEach((card) => card.classList.toggle("selected", card.dataset.pluginKey === key));
 if (!plugin.settings_available || !plugin.id) { renderPluginDetail(plugin, {}); return; }
 try {
 const payload = await pluginController.settings(plugin.id);
 renderPluginDetail(plugin, payload);
 } catch (error) {
 lookup("plugin-settings-detail").innerHTML = `<p class="empty">无法读取设置：${escapeHtml(error.message)}</p>`;
 }
 }

 async function savePluginSettings(event, plugin, schema) {
 event.preventDefault();
 const settings = {};
 for (const field of schema) {
 const input = document.querySelector(`[data-plugin-setting="${CSS.escape(field.key)}"]`);
 if (!input) continue;
 let value = field.type === "boolean" ? input.checked : input.value;
 if (field.type === "integer") value = Number.parseInt(value,10);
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
 }

 /** Show a local outcome for managed MCP operations. */
 function setMcpFeedback(text = "", state = "") {
 const target = lookup("mcp-feedback");
 if (!target) return;
 target.textContent = text;
 target.className = state ? `plugin-settings-feedback ${state}` : "plugin-settings-feedback";
 }

 /** Parse one NAME=VALUE-per-line credential field without using raw JSON. */
 function mcpKeyValues(id) {
 const result = {};
 (lookup(id)?.value ?? "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean).forEach((line) => {
 const split = line.indexOf("=");
 if (split <1) throw new Error(`${id} 必须使用 NAME=VALUE 格式`);
 result[line.slice(0, split).trim()] = line.slice(split +1);
 });
 return result;
 }

 /** Toggle fields whose shape depends on the selected MCP transport. */
 function updateMcpTransportFields() {
 const stdio = lookup("mcp-transport")?.value === "stdio";
 const auth = lookup("mcp-auth-type")?.value;
 document.querySelectorAll("[data-mcp-stdio]").forEach((element) => element.hidden = !stdio);
 document.querySelectorAll("[data-mcp-http]").forEach((element) => element.hidden = stdio);
 document.querySelectorAll("[data-mcp-bearer]").forEach((element) => element.hidden = auth !== "bearer");
 document.querySelectorAll("[data-mcp-oauth]").forEach((element) => element.hidden = auth !== "oauth");
 }

 /** Reset the structured MCP editor for a new global server. */
 function resetMcpForm() {
 lookup("mcp-server-form").reset();
 lookup("mcp-server-id").value = "";
 lookup("delete-mcp-server").hidden = true;
 lookup("probe-mcp-server").hidden = true;
 lookup("mcp-tool-preview").innerHTML = '<p class="empty">保存并测试连接后可选择工具。</p>';
 updateMcpTransportFields();
 }

 /** Render one server plus this session's role and tool authorization. */
 function selectMcpServer(serverId) {
 const server = mcpServersState.find((item) => item.id === serverId);
 if (!server) { resetMcpForm(); return; }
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
 lookup("mcp-bearer").value = "";
 lookup("mcp-bearer").placeholder = server.has_bearer_token ? "••••••••（留空保留）" : "可选";
 lookup("mcp-oauth-authorize-url").value = server.oauth_authorize_url || "";
 lookup("mcp-oauth-token-url").value = server.oauth_token_url || "";
 lookup("mcp-oauth-client-id").value = server.oauth_client_id || "";
 lookup("mcp-oauth-client-secret").value = "";
 lookup("mcp-oauth-scopes").value = server.oauth_scopes || "";
 lookup("mcp-oauth-status").textContent = server.oauth_connected ? "已连接" : "未连接";
 lookup("mcp-role-coordinator").checked = binding.roles.includes("coordinator");
 lookup("mcp-role-worker").checked = binding.roles.includes("worker");
 lookup("delete-mcp-server").hidden = false;
 lookup("probe-mcp-server").hidden = false;
 const tools = server.capabilities?.tools || [];
 lookup("mcp-tool-preview").innerHTML = tools.length
 ? `<strong>工具白名单</strong>${tools.map((tool) => `<label><input type="checkbox" data-mcp-tool="${escapeHtml(tool)}" ${!binding.tools.length || binding.tools.includes(tool) ? "checked" : ""} /> ${escapeHtml(tool)}</label>`).join("")}`
 : '<p class="empty">尚无能力缓存，请测试连接。</p>';
 updateMcpTransportFields();
 }

 /** Load global server metadata and current-session authorization together. */
 async function loadMcpConsole() {
 if (!hasSelectedSession()) { resetMcpForm(); return; }
 const state = await mcpController.load();
 mcpServersState = state.servers;
 mcpBindingsState = state.bindings;
 lookup("mcp-server-list").innerHTML = mcpServersState.length
 ? mcpServersState.map((server) => `<button type="button" class="plugin-status-card" data-mcp-server="${escapeHtml(server.id)}"><i class="plugin-status-dot ${server.probe?.ok ? "active" : server.probe?.checked_at ? "error" : "discovered"}"></i><span><strong>${escapeHtml(server.name)}</strong><small>${escapeHtml(server.transport)} · ${server.probe?.ok ? "已连接" : "未验证"}</small></span></button>`).join("")
 : '<p class="empty">尚未配置服务器。</p>';
 document.querySelectorAll("[data-mcp-server]").forEach((button) => button.addEventListener("click", () => selectMcpServer(button.dataset.mcpServer)));
 if (mcpServersState.length) selectMcpServer(mcpServersState[0].id);
 else resetMcpForm();
 }

 /** Persist the current session's roles and checked tool allowlist. */
 function mcpBindingPayload(serverId) {
 const roles = [];
 if (lookup("mcp-role-coordinator").checked) roles.push("coordinator");
 if (lookup("mcp-role-worker").checked) roles.push("worker");
 const tools = [...document.querySelectorAll("[data-mcp-tool]:checked")].map((input) => input.dataset.mcpTool);
 const bindings = mcpBindingsState.filter((item) => item.server_id !== serverId);
 if (serverId && roles.length) bindings.push({ server_id: serverId, roles, tools });
 return bindings;
 }

 /** Save structured server fields, keeping masked credentials server-side. */
 async function saveMcpServer(event) {
 event.preventDefault();
 const id = lookup("mcp-server-id").value;
 const payload = {
 name: value("mcp-name"),
 transport: value("mcp-transport"),
 command: value("mcp-command"),
 args: lookup("mcp-args").value.split(/\r?\n/).map((item) => item.trim()).filter(Boolean),
 cwd: value("mcp-cwd"),
 url: value("mcp-url"),
 headers: mcpKeyValues("mcp-headers"),
 env: mcpKeyValues("mcp-env"),
 auth_type: value("mcp-auth-type"),
 bearer_token: lookup("mcp-bearer").value,
 oauth_authorize_url: value("mcp-oauth-authorize-url"),
 oauth_token_url: value("mcp-oauth-token-url"),
 oauth_client_id: value("mcp-oauth-client-id"),
 oauth_client_secret: lookup("mcp-oauth-client-secret").value,
 oauth_scopes: value("mcp-oauth-scopes"),
 };
 const server = await mcpController.save(id, payload);
 const bindings = mcpBindingPayload(id || server.id);
 await mcpController.saveBindings(bindings);
 await loadMcpConsole();
 selectMcpServer(server.id);
 setMcpFeedback(`${server.name} 已安全保存。`, "success");
 }

 /** React to a settings tab selection; app.js only shows the panel. */
 function onSettingsSection(section) {
 if (shell.legacyIntegrationApisAvailable === false && (section === "plugins" || section === "mcp")) {
 const panel = document.querySelector(`[data-settings-panel="${section}"]`);
 panel?.querySelectorAll("button,input,select,textarea").forEach((control) => { control.disabled = true; });
 if (section === "plugins") setPluginFeedback("插件 API 尚未接入当前 Session 后端。", "error");
 else setMcpFeedback("MCP API 尚未接入当前 Session 后端。", "error");
 return;
 }
 if (section === "plugins") loadPluginStatuses().catch((error) => setPluginFeedback(`加载插件状态失败：${error.message}`, "error"));
 if (section === "mcp") loadMcpConsole().catch((error) => setMcpFeedback(`加载失败：${error.message}`, "error"));
 }

 function init() {
 if (initialized) return;
 initialized = true;

 lookup("refresh-plugins")?.addEventListener("click", async () => {
 const button = lookup("refresh-plugins");
 if (button) button.disabled = true;
 try {
 const { summary } = await pluginController.rescan();
 renderPluginStatusList();
 const parts = [];
 if (summary?.added?.length) parts.push(`新发现 ${summary.added.length} 个`);
 if (summary?.loaded?.length) parts.push(`新加载 ${summary.loaded.length} 个`);
 if (summary?.removed?.length) parts.push(`移除 ${summary.removed.length} 个`);
 setPluginFeedback(parts.length ? `已重新扫描：${parts.join("，")}。` : "已重新扫描，无变化。", "success");
 } catch (error) {
 setPluginFeedback(`重新扫描失败：${error.message}`, "error");
 } finally {
 if (button) button.disabled = false;
 }
 });

 lookup("mcp-transport")?.addEventListener("change", updateMcpTransportFields);
 lookup("mcp-auth-type")?.addEventListener("change", updateMcpTransportFields);
 lookup("new-mcp-server")?.addEventListener("click", resetMcpForm);
 lookup("mcp-server-form")?.addEventListener("submit", (event) => saveMcpServer(event).catch((error) => setMcpFeedback(`保存失败：${error.message}`, "error")));
 lookup("probe-mcp-server")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id").value;
 if (!id) return;
 setMcpFeedback("正在测试连接…");
 try {
 const server = await mcpController.probe(id);
 await loadMcpConsole();
 selectMcpServer(id);
 setMcpFeedback(server.probe?.ok ? "连接成功，能力缓存已更新。" : `连接失败：${server.probe?.error || "未知错误"}`, server.probe?.ok ? "success" : "error");
 } catch (error) {
 setMcpFeedback(`连接失败：${error.message}`, "error");
 }
 });
 lookup("connect-mcp-oauth")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id").value;
 if (!id) return;
 try {
 const redirect_uri = `${location.origin}/api/mcp/oauth/callback`;
 const payload = await connectMcpOauth(id, redirect_uri);
 window.open(payload.authorization_url, "mcp-oauth", "popup,width=680,height=760");
 setMcpFeedback("已打开 OAuth 授权窗口；完成后重新载入此页。", "success");
 } catch (error) {
 setMcpFeedback(`OAuth 连接失败：${error.message}`, "error");
 }
 });
 lookup("disconnect-mcp-oauth")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id").value;
 if (!id) return;
 try {
 await disconnectMcpOauth(id);
 await loadMcpConsole();
 selectMcpServer(id);
 setMcpFeedback("OAuth token 已删除。", "success");
 } catch (error) {
 setMcpFeedback(`OAuth 断开失败：${error.message}`, "error");
 }
 });
 lookup("delete-mcp-server")?.addEventListener("click", async () => {
 const id = lookup("mcp-server-id").value;
 if (!id || !confirm("删除这个全局 MCP 服务器及其加密凭据？")) return;
 try {
 await mcpController.remove(id);
 await loadMcpConsole();
 setMcpFeedback("服务器已删除。", "success");
 } catch (error) {
 setMcpFeedback(`删除失败：${error.message}`, "error");
 }
 });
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
 selectPluginSettings,
 selectMcpServer,
 saveMcpServer,
 updateMcpTransportFields,
 resetMcpForm,
 mcpBindingPayload,
 confirmPluginLifecycle,
 changePluginLifecycle,
 getPluginStatuses: () => pluginStatuses,
 getMcpServersState: () => mcpServersState,
 getMcpBindingsState: () => mcpBindingsState,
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
