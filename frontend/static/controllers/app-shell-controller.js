/** Shared workbench shell: projects, session navigation, Inspector and global actions.
 *
 * Session-owned state lives in SessionPane. This controller coordinates the
 * single shared sidebar/inspector/dialog chrome and routes session actions to
 * the active pane through getActivePane().
 */
import { $, escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { createExternalAgentHubView } from "../components/external-agent-hub-view.js?v=context-exchange-1";
import { createInspectorController } from "./inspector-controller.js?v=inspector-tabs-2";
import { createNavigationPanel } from "../components/navigation-panel.js?v=nav-panel-5";
import { createNotesView } from "../components/notes-view.js?v=notes-7";
import { createSessionController } from "./session-controller.js?v=session-archive-1";
import { UNASSIGNED_GROUP, groupKeyForSession } from "../state/workspace-model.js?v=projects-3";
import { createSession as createSessionRequest, deleteSession as deleteSessionRequest, exportSession as exportSessionRequest, previewSessionImport, commitSessionImport, discardSessionImport } from "../runtime/session-api.js?v=session-archive-2";
import { openSessionWorkspace as openSessionWorkspaceRequest, pickWorkspaceDirectory as pickWorkspaceDirectoryRequest } from "../runtime/settings-api.js";
import { hydrateIcons } from "../ui/icons.js?v=icon-9";
import { refreshShellLabels } from "../ui/shell.js?v=shell-panel-4";
import { initPlugins } from "../plugins.js?v=plugin-tab-7";
import { t } from "../i18n.js";

export function createAppShell({
 workspaceController,
 settingsShell,
 dialogs,
 traceView,
 getActivePane,
 getPanes,
 getPaneViews,
 onFocusPane,
 onSplitSession,
 trace,
} = {}) {
 const activePane = () => getActivePane?.() || null;
 const allPanes = () => {
 const panes = getPanes?.();
 if (Array.isArray(panes) && panes.length) return panes;
 const active = activePane();
 return active ? [active] : [];
 };
 const traceLog = typeof trace === "function" ? trace : (...args) => traceView?.append?.(...args);
 const notesView = createNotesView($("inspector-notes"));
 const externalAgentHubView = createExternalAgentHubView($("external-agent-hub-dialog"), $("external-agent-hub-root"));
 let activeInspectorPanel = "inspector-plan";
 try { activeInspectorPanel = localStorage.getItem("llmfetcherInspectorPanel") || "inspector-plan"; } catch {}
 const runtimeStatuses = new Map();
 function getSessionRuntimeStatus(sessionId) {
 if (!sessionId) return "idle";
 return runtimeStatuses.get(sessionId) || "idle";
 }
 function setSessionRuntimeStatus(sessionId, status) {
 if (!sessionId) return;
 const value = String(status || "idle");
 runtimeStatuses.set(sessionId, value);
 document.querySelectorAll(`[data-session-id="${CSS.escape(sessionId)}"]`).forEach((item) => {
 item.dataset.status = value;
 item.title = t("shell.sessionState", { state: ({ idle: t("agentEditor.state.idle"), running: t("agentEditor.state.running"), error: t("pane.statusError"), done: t("runtime.completed") })[value] || t("agentEditor.state.idle") });
 });
 }

 function setStatus(text, state = "idle") {
 const el = $("status");
 if (!el) return;
 el.dataset.runtimeText = String(text ?? "");
 el.textContent = text;
 el.className = `status ${state}`;
 }

 function selectProject(projectId) {
 if (!workspaceController.selectGroup(projectId)) return;
 sessionController.render();
 const project = workspaceController.getProjects().find((item) => item.id === projectId);
 traceLog(t("shell.switchedProjectGroup"), project ? project.name : (projectId === UNASSIGNED_GROUP ? t("nav.unassigned") : projectId));
 }
 function toggleProject(projectId) {
 workspaceController.toggleGroup(projectId);
 sessionController.render();
 }
 async function toggleNavigationPin(targetType, targetId, pinned = true) {
 try { await workspaceController.setPin(targetType, targetId, pinned); sessionController.render(); }
 catch (error) { setStatus(t("shell.pinFailed", { message: error.message }), "error"); traceLog(t("shell.pinFailedLog"), error.message); }
 }
 async function reorderNavigationPins(items) {
 try { await workspaceController.reorderPins(items); sessionController.render(); }
 catch (error) { setStatus(t("shell.pinReorderFailed", { message: error.message }), "error"); traceLog(t("shell.pinReorderFailedLog"), error.message); }
 }
 async function deleteProject(projectId, projectName = "") {
 if (!projectId || projectId === UNASSIGNED_GROUP) return;
 if (!window.confirm(t("shell.deleteProjectGroupConfirm", { name: projectName || projectId }))) return;
 try {
 await workspaceController.deleteProject(projectId);
 sessionController.render();
 traceLog(t("shell.projectGroupDeleted"), projectName || projectId);
 } catch (error) {
 setStatus(t("shell.deleteProjectGroupFailed", { message: error.message }), "error");
 traceLog(t("shell.deleteProjectGroupFailedLog"), error.message);
 }
 }
 function openProjectNotes() {
 notesView.setScope?.("project");
 selectInspectorPanel("inspector-notes", false, true);
 }
 function filterRecentSessions(query = "") {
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

 const sessionController = createSessionController({
 workspace: workspaceController,
 onSplitSession: (id) => onSplitSession?.(id),
 onRenameSession: (id, name) => openRenameSessionDialog(id, name),
 onExportSession: (id, name) => exportSession(id, name).catch((error) => {
 setStatus(t("session.exportFailed", { detail: error.message }), "error");
 traceLog(t("session.exportFailed", { detail: error.message }));
 }),
 statusFor: (session) => runtimeStatuses.get(session.id) || session.status || "idle",
 getElements: () => ({ select: $("workspace"), recent: $("recent-sessions"), pinned: $("pinned-items") }),
 hydrateIcons,
 renderMemorySessionPicker: () => settingsShell.renderMemorySessionPicker(),
 onListRendered: () => {
 $("agent-search")?.addEventListener("input", () => activePane()?.filterAgentNavigation?.());
 activePane()?.refreshAgentSelector?.();
 filterRecentSessions($("session-filter")?.value || "");
 navigationPanel?.refresh();
 },
 onSelectProject: (projectId) => selectProject(projectId),
 onToggleProject: (projectId) => toggleProject(projectId),
 onPin: (type, id, pinned) => toggleNavigationPin(type, id, pinned),
 onReorderPins: (items) => reorderNavigationPins(items),
 onOpenProjectNotes: () => openProjectNotes(),
 onDeleteProject: (projectId, projectName) => deleteProject(projectId, projectName),
 onMoveSession: (sessionId, sessionName) => openMoveSessionEditor(sessionId, sessionName),
 onSelect: (id) => activePane()?.switchSession(id).catch((error) => {
 setStatus(t("shell.switchSessionFailed", { message: error.message }), "error");
 traceLog(t("shell.switchSessionFailedLog"), error.message);
 }),
 onOpen: (id) => openSessionWorkspace(id).catch((error) => traceLog(t("shell.openWorkdirFailed"), error.message)),
 onDelete: (id, name) => deleteSession(id, name).catch((error) => {
 setStatus(t("shell.deleteFailed", { message: error.message }), "error");
 traceLog(t("pane.deleteFailed"), error.message);
 }),
 });

 let navigationPanel = null;
 navigationPanel = createNavigationPanel({
 root: $("navigation-panel"),
 backdrop: $("navigation-panel-backdrop"),
 getSnapshot: () => {
 const pane = activePane();
 return {
 sessions: workspaceController.getSessions(),
 projects: workspaceController.getProjects(),
 pins: workspaceController.getPins(),
 selectedSessionId: workspaceController.getSelectedSessionId(),
 activeGroupId: workspaceController.getActiveGroupId(),
 currentSessionId: pane?.getSessionId?.() || null,
 agents: pane?.getCurrentAgents?.() || [],
 selectedAgent: pane?.getSelectedAgent?.() || "all",
 paneViews: getPaneViews?.() || [],
 graphEdges: pane?.getCurrentRunGraph?.()?.edges || [],
 agentState: (agentId) => pane?.agentStateView?.(agentId) || { canonical: "idle", ui: "idle", message: "" },
 };
 },
 onSelectProject: (projectId) => selectProject(projectId),
 onSplitSession: (id) => onSplitSession?.(id),
 onSelectSession: (id) => activePane()?.switchSession(id).catch((error) => {
 setStatus(t("shell.switchSessionFailed", { message: error.message }), "error");
 traceLog(t("shell.switchSessionFailedLog"), error.message);
 }),
 onSplitAgent: (sessionId, agentId) => onSplitSession?.(sessionId, agentId),
 onFocusPane: (paneId) => onFocusPane?.(paneId),
 onSelectAgent: (agentId) => activePane()?.selectAgent(agentId)?.catch((error) => traceLog(t("pane.agentSessionLoadFailed"), error.message)),
 onNewSession: () => $("new-workspace")?.click(),
 onNewProject: () => $("new-project")?.click(),
 onOpenHub: () => $("open-external-agent-hub")?.click(),
 onOpenSettings: () => $("open-settings")?.click(),
 onToggleTheme: () => $("theme-toggle")?.click(),
 });

 const inspectorController = createInspectorController({
 activity: $(".activity"),
 initialPanel: activeInspectorPanel,
 loaders: {
 "inspector-plan": () => activePane()?.loadPlan(),
 "inspector-agents": () => activePane()?.loadInspectorAgents(),
 "inspector-trace": () => activePane()?.loadTrace(true),
 "inspector-usage": () => activePane()?.loadUsage(),
 "inspector-notes": () => notesView.refresh(),
 },
 onChange: (panel) => { activeInspectorPanel = panel; },
 onError: (error) => traceLog(t("shell.inspectorLoadFailed"), error.message),
 });
 function selectInspectorPanel(panel, refresh = true, open = true) { inspectorController.select(panel, refresh, open); }
 function initInspectorTabs() { inspectorController.init(); }
 function refreshActiveInspector() { inspectorController.select(inspectorController.getActive(), true, "keep"); }
 function loadGraphEditInfo() { return activePane()?.loadGraphEditInfo?.(); }

 async function openSessionWorkspace(targetId) {
 await openSessionWorkspaceRequest(targetId);
 traceLog("Workspace directory opened", targetId);
 }

 async function deleteSession(targetId, name = "") {
 if (!confirm(t("shell.deleteSessionConfirm", { name: name || targetId }))) return;
 const result = await deleteSessionRequest(targetId);
 await workspaceController.refresh();
 for (const pane of allPanes()) {
 const current = pane?.getSessionId?.();
 const valid = Boolean(current) && workspaceController.getSessions().some((session) => session.id === current);
 if (!valid) {
 const next = workspaceController.getSelectedSessionId() || workspaceController.getSessions()[0]?.id || null;
 if (next) await pane.switchSession?.(next);
 else await pane.loadWorkspaces?.(null);
 }
 }
 sessionController.render();
 const pane = activePane();
 if (pane?.hasSelectedSession?.()) await pane.loadHistory?.();
 if (result.missing) {
 traceLog(t("shell.sessionMissing"), t("shell.sessionMissingDetail", { name: name || targetId }));
 return;
 }
 setStatus(t("shell.sessionDeleted", { name: name || targetId }));
 traceLog(t("shell.sessionDeletedLog"), name || targetId);
 }

 async function pickWorkspaceDirectory() {
 const payload = await pickWorkspaceDirectoryRequest();
 return payload.cancelled ? null : String(payload.path || "");
 }
 async function createAndSwitchSession(name, projectPath = null, projectId = null, { onError } = {}) {
 if (!name?.trim()) return;
 const pane = activePane();
 try {
 const selectedPath = projectPath || null;
 const targetProjectId = projectId === UNASSIGNED_GROUP ? null : (projectId || null);
 const session = await createSessionRequest({ name, projectPath: selectedPath, projectId: targetProjectId });
 if (pane) {
 await pane.loadWorkspaces?.(session.id);
 await pane.switchSession?.(session.id);
 }
 traceLog(t("shell.sessionCreated"), session.name);
 return session;
 } catch (error) {
 if (pane) await pane.loadWorkspaces?.().catch(() => {});
 traceLog(t("shell.createSessionFailed"), error.message);
 setStatus(t("sidebarEditor.createFailed", { detail: error.message }), "error");
 onError?.(error);
 return null;
 }
 }
 let inlineEditor = null;
 let editorReturnFocus = null;
 let editorRestoreCollapsed = false;
 let editorBusy = false;

 /** Expand a stable sidebar form outside the frequently rendered Session tree. */
 function openSidebarEditor(id, focusId) {
 if (editorBusy) return;
 if (!inlineEditor) {
 editorReturnFocus = document.activeElement;
 editorRestoreCollapsed = document.body.classList.contains("sidebar-collapsed");
 }
 navigationPanel?.close?.({ restoreFocus: false });
 if (document.body.classList.contains("sidebar-collapsed")) $("toggle-sidebar")?.click();
 document.querySelectorAll(".sidebar-editor").forEach((editor) => { editor.hidden = editor.id !== id; });
 inlineEditor = $(id);
 inlineEditor?.scrollIntoView({ block: "nearest" });
 $(focusId)?.focus();
 }

 function closeSidebarEditor() {
 if (editorBusy) return;
 document.querySelectorAll(".sidebar-editor").forEach((editor) => { editor.hidden = true; });
 inlineEditor = null;
 if (editorRestoreCollapsed && !document.body.classList.contains("sidebar-collapsed")) $("toggle-sidebar")?.click();
 editorRestoreCollapsed = false;
 if (editorReturnFocus?.isConnected && editorReturnFocus.getClientRects().length) editorReturnFocus.focus();
 else if (document.body.classList.contains("sidebar-collapsed")) document.querySelector('[data-rail-action="new-session"]')?.focus();
 else $("new-workspace")?.focus();
 editorReturnFocus = null;
 }

 function setEditorBusy(editor, busy) {
 editorBusy = busy;
 const fields = editor?.querySelector("fieldset");
 if (fields) fields.disabled = busy;
 editor?.setAttribute("aria-busy", String(busy));
 }

 function populateNewSessionProjects() {
 const select = $("new-session-project");
 if (!select) return;
 const allProjects = workspaceController.getProjects();
 const active = allProjects.filter((project) => !project.archived_at);
 const options = active.length ? active : allProjects;
 const unassigned = `<option value="${UNASSIGNED_GROUP}">${escapeHtml(t("nav.unassigned"))}</option>`;
 select.innerHTML = unassigned + options.map((project) => `<option value="${escapeHtml(project.id)}">${escapeHtml(project.name)}（${escapeHtml(project.id)}）</option>`).join("");
 select.value = workspaceController.getDefaultNewSessionProjectId() || UNASSIGNED_GROUP;
 }
 function moveSessionGroupLabel(groupId) {
 if (groupId === UNASSIGNED_GROUP) return t("nav.unassigned");
 return workspaceController.getProjects().find((item) => item.id === groupId)?.name || groupId;
 }
 function updateMoveSessionSubmit() {
 const dialog = $("move-session-editor"), submit = $("move-session-submit");
 if (!dialog || !submit) return;
 const target = $("move-session-target")?.value || "";
 submit.disabled = !target || target === dialog.dataset.currentGroup;
 }
 function refreshPaneSessionMetadata() {
 allPanes().forEach((pane) => {
 try { pane?.refreshAgentSelector?.(); } catch {}
 });
 }
 function openRenameSessionDialog(targetSessionId, sessionName = "") {
 const dialog = $("rename-session-dialog"), input = $("rename-session-name");
 const session = workspaceController.getSessions().find((item) => item.id === targetSessionId);
 if (!dialog || !input || !session) return;
 dialog.dataset.sessionId = targetSessionId;
 input.value = sessionName || session.name || "";
 $("rename-session-feedback").textContent = "";
 dialog.showModal();
 input.focus();
 input.select();
 }
 function openMoveSessionEditor(targetSessionId, sessionName = "") {
 if (editorBusy) return;
 const dialog = $("move-session-editor");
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
 openSidebarEditor("move-session-editor", "move-session-target");
 }

 async function exportSession(targetId, sessionName = "") {
 if (!targetId) return;
 const { blob, filename } = await exportSessionRequest(targetId);
 const url = URL.createObjectURL(blob);
 try {
 const anchor = document.createElement("a");
 anchor.href = url;
 anchor.download = filename;
 document.body.appendChild(anchor);
 anchor.click();
 anchor.remove();
 } finally {
 setTimeout(() => URL.revokeObjectURL(url), 1000);
 }
 const message = t("session.exported", { name: sessionName || targetId });
 setStatus(message);
 traceLog(t("session.exported", { name: sessionName || targetId }));
 }

 let importPreview = null;
 let importPreviewToken = 0;

 function formatByteSize(value) {
 const bytes = Number(value || 0);
 if (bytes < 1024) return `${bytes} B`;
 if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
 return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
 }

 function importWarningLabel(code) {
 const labels = {
 "external_workspace_omitted": t("session.importWarningWorkspaceOmitted"),
 "legacy_trace_layout": t("session.importWarningLegacyTrace"),
 "session_preferences_unreadable": t("session.importWarningPreferences"),
 "preferences_credentials_redacted": t("session.importWarningPreferencesRedacted"),
 };
 if (labels[code]) return labels[code];
 if (code.startsWith("symlink_or_unsupported_omitted:") || code.startsWith("unsafe_path_omitted:") || code.startsWith("unreadable_file_omitted:")) {
 return t("session.importWarningOmittedFile");
 }
 return code;
 }

 function renderImportPreview() {
 const preview = $("import-session-preview"), summary = $("import-session-summary"), warnings = $("import-session-warnings"), submit = $("import-session-submit");
 if (!preview || !summary || !warnings || !importPreview) return;
 const data = importPreview;
 const counts = data.summary || data.counts || {};
 const target = data.target || {};
 const summaryRows = [
 [t("session.importSummarySource"), data.source_session_id || "—"],
 [t("session.importSummaryTarget"), target.session_id || data.target_session_id || "—"],
 [t("session.importSummaryFiles"), t("session.importSummaryFilesValue", { files: Number(counts.files || 0), size: formatByteSize(counts.uncompressed_bytes || 0) })],
 [t("session.importSummaryAgents"), Array.isArray(counts.agents) && counts.agents.length ? counts.agents.join(", ") : t("session.importSummaryNone")],
 [t("session.importSummaryExecutions"), String(Array.isArray(counts.executions) ? counts.executions.length : Number(counts.executions || 0))],
 [t("session.importSummaryAttachments"), t("session.importSummaryAttachmentsValue", { images: Number(counts.images || 0), workspace: Number(counts.workspace_files || 0) })],
 [t("session.importSummaryTrace"), counts.has_trace ? t("session.importSummaryTraceIncluded") : t("session.importSummaryNone")],
 [t("session.importSummaryRedactions"), String(Number(counts.redactions || 0))],
 ];
 summary.innerHTML = summaryRows.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(String(value))}</dd></div>`).join("");
 const notes = [];
 if (target.conflict || data.conflict) notes.push(t("session.importSummaryConflict"));
 if (!data.manifest?.workspace_included) notes.push(t("session.importSummaryWorkspaceOmitted"));
 const warningList = Array.isArray(data.warnings) ? data.warnings : [];
 warningList.forEach((code) => { const label = importWarningLabel(String(code)); if (label && !notes.includes(label)) notes.push(label); });
 warnings.textContent = notes.join(" ");
 warnings.hidden = notes.length === 0;
 preview.hidden = false;
 if (submit) submit.disabled = false;
 }

 function resetImportDialog() {
 importPreviewToken += 1;
 importPreview = null;
 const dialog = $("import-session-dialog");
 if (dialog) delete dialog.dataset.importId;
 ["import-session-file", "import-session-name"].forEach((id) => { const input = $(id); if (input) input.value = ""; });
 const preview = $("import-session-preview"), feedback = $("import-session-feedback"), submit = $("import-session-submit");
 if (preview) preview.hidden = true;
 if (feedback) feedback.textContent = "";
 if (submit) { submit.disabled = true; submit.textContent = t("session.importSubmit"); }
 }

 function openImportSessionDialog() {
 const dialog = $("import-session-dialog");
 if (!dialog) return;
 resetImportDialog();
 dialog.showModal();
 $("import-session-file")?.focus();
 }

 async function closeImportDialog(discard = true) {
 const dialog = $("import-session-dialog");
 const importId = importPreview?.import_id || dialog?.dataset.importId || "";
 importPreviewToken += 1;
 importPreview = null;
 if (discard && importId) {
 try { await discardSessionImport(importId); } catch (error) { traceLog(t("shell.discardImportFailed"), error.message); }
 }
 resetImportDialog();
 if (dialog?.open) dialog.close();
 }

 async function previewImportFile(file) {
 const feedback = $("import-session-feedback"), preview = $("import-session-preview"), submit = $("import-session-submit"), nameInput = $("import-session-name");
 const previousId = importPreview?.import_id;
 const token = ++importPreviewToken;
 importPreview = null;
 if (previousId) {
 try { await discardSessionImport(previousId); } catch (error) { traceLog(t("shell.discardImportFailed"), error.message); }
 }
 if (token !== importPreviewToken) return;
 if (preview) preview.hidden = true;
 if (submit) submit.disabled = true;
 if (feedback) feedback.textContent = t("session.importPreviewing");
 try {
 const payload = await previewSessionImport(file);
 if (token !== importPreviewToken) {
 await discardSessionImport(payload.import_id);
 return;
 }
 importPreview = payload;
 if (nameInput) nameInput.value = payload.name || "";
 const dialog = $("import-session-dialog");
 if (dialog) dialog.dataset.importId = payload.import_id || "";
 if (feedback) feedback.textContent = "";
 renderImportPreview();
 } catch (error) {
 if (token !== importPreviewToken) return;
 if (feedback) feedback.textContent = t("session.importPreviewFailed", { detail: error.message });
 }
 }

 async function submitImportSession(event) {
 event?.preventDefault();
 if (!importPreview) return;
 const dialog = $("import-session-dialog"), submit = $("import-session-submit"), feedback = $("import-session-feedback"), nameInput = $("import-session-name");
 const name = nameInput?.value.trim() || "";
 if (!name) {
 if (feedback) feedback.textContent = t("session.importNameRequired");
 nameInput?.focus();
 return;
 }
 const importId = importPreview.import_id;
 if (submit) { submit.disabled = true; submit.textContent = t("session.importPending"); }
 if (feedback) feedback.textContent = t("session.importPending");
 try {
 const result = await commitSessionImport(importId, name);
 importPreview = null;
 importPreviewToken += 1;
 if (dialog) delete dialog.dataset.importId;
 resetImportDialog();
 if (dialog?.open) dialog.close();
 await workspaceController.refresh(result.id);
 const pane = activePane();
 if (pane) {
 await pane.loadWorkspaces?.(result.id);
 await pane.switchSession?.(result.id);
 }
 sessionController.render();
 const message = t("session.imported", { name: result.name || result.id });
 setStatus(message);
 traceLog(t("session.imported", { name: result.name || result.id }));
 } catch (error) {
 importPreview = null;
 importPreviewToken += 1;
 if (dialog) delete dialog.dataset.importId;
 const preview = $("import-session-preview"), fileInput = $("import-session-file"), submitButton = $("import-session-submit");
 if (preview) preview.hidden = true;
 if (fileInput) fileInput.value = "";
 if (submitButton) submitButton.disabled = true;
 if (feedback) feedback.textContent = t("session.importFailed", { detail: error.message });
 setStatus(t("session.importFailed", { detail: error.message }), "error");
 traceLog(t("session.importFailed", { detail: error.message }));
 } finally {
 if (submit) { submit.disabled = true; submit.textContent = t("session.importSubmit"); }
 }
 }

 function localeChanged() {
 refreshShellLabels();
 if (importPreview) renderImportPreview();
 if ($("agent-search")) {
 $("agent-search").placeholder = t("agentNav.search");
 $("agent-search").previousElementSibling.textContent = t("agentNav.search");
 }
 sessionController.render();
 // The settings shell re-derives the tool catalog labels first: the panes
 // rebuild the composer tool panel from that catalog on their own refresh.
 settingsShell.localeChanged();
 activePane()?.localeChanged?.();
 notesView.localeChanged?.();
 dialogs?.localeChanged?.();
 loadGraphEditInfo();
 }

 let bound = false;
 function init() {
 if (bound) return;
 bound = true;
 dialogs?.init?.();
 $("workspace")?.addEventListener("change", (event) => {
 const nextWorkspaceId = event.target.value;
 activePane()?.switchSession(nextWorkspaceId)
 .then(() => traceLog(t("pane.sessionSwitched"), event.target.options[event.target.selectedIndex].text))
 .catch((error) => traceLog(t("shell.switchSessionFailedLog"), error.message));
 });
 $("session-filter")?.addEventListener("input", (event) => filterRecentSessions(event.target.value));
 $("new-workspace")?.addEventListener("click", () => {
 if (editorBusy) return;
 const input = $("new-session-name"), path = $("new-session-path");
 if (!input || !path) return;
 input.value = ""; path.value = "";
 populateNewSessionProjects();
 $("new-session-feedback").textContent = "";
 openSidebarEditor("new-session-editor", "new-session-name");
 });
 $("cancel-new-session")?.addEventListener("click", closeSidebarEditor);
 $("import-session")?.addEventListener("click", () => openImportSessionDialog());
 $("cancel-import-session")?.addEventListener("click", () => { void closeImportDialog(true); });
 $("import-session-dialog")?.addEventListener("cancel", (event) => { event.preventDefault(); void closeImportDialog(true); });
 $("import-session-file")?.addEventListener("change", (event) => {
 const file = event.target.files?.[0];
 if (file) void previewImportFile(file);
 });
 $("import-session-form")?.addEventListener("submit", (event) => { void submitImportSession(event); });
 $("choose-session-directory")?.addEventListener("click", async () => {
 const editor = $("new-session-editor"), feedback = $("new-session-feedback");
 if (editorBusy) return;
 setEditorBusy(editor, true);
 feedback.textContent = t("sidebarEditor.choosingDirectory");
 try {
 const path = await pickWorkspaceDirectory();
 if (path) $("new-session-path").value = path;
 feedback.textContent = path ? t("sidebarEditor.directorySelected") : "";
 } catch (error) { feedback.textContent = t("sidebarEditor.directoryFailed", { detail: error.message }); }
 finally { setEditorBusy(editor, false); }
 });
 $("new-session-form")?.addEventListener("submit", async (event) => {
 event.preventDefault();
 if (editorBusy) return;
 const editor = $("new-session-editor"), input = $("new-session-name"), feedback = $("new-session-feedback");
 const name = input?.value.trim();
 if (!name) { input?.focus(); return; }
 const projectPath = $("new-session-path")?.value.trim() || "";
 const projectId = $("new-session-project")?.value || UNASSIGNED_GROUP;
 feedback.textContent = t("sidebarEditor.creating");
 setEditorBusy(editor, true);
 try {
 const session = await createAndSwitchSession(name, projectPath, projectId, {
 onError: (error) => { feedback.textContent = t("sidebarEditor.createFailed", { detail: error.message }); },
 });
 setEditorBusy(editor, false);
 if (session) closeSidebarEditor();
 } finally { setEditorBusy(editor, false); }
 });
 $("new-project")?.addEventListener("click", () => {
 if (editorBusy) return;
 $("new-project-name").value = "";
 $("new-project-id").value = "";
 $("new-project-feedback").textContent = "";
 openSidebarEditor("new-project-editor", "new-project-name");
 });
 $("cancel-new-project")?.addEventListener("click", closeSidebarEditor);
 $("new-project-form")?.addEventListener("submit", async (event) => {
 event.preventDefault();
 if (editorBusy) return;
 const editor = $("new-project-editor"), name = $("new-project-name").value.trim(), projectId = $("new-project-id").value.trim(), feedback = $("new-project-feedback");
 if (!name) { $("new-project-name").focus(); return; }
 feedback.textContent = t("sidebarEditor.creating");
 setEditorBusy(editor, true);
 try {
 const created = await workspaceController.createProject(name, projectId || null);
 sessionController.render();
 traceLog(
    t("shell.projectGroupCreated"),
    t("shell.projectGroupDetail", { name: created?.name || name, id: created?.id || "" }),
  );
 setEditorBusy(editor, false);
 closeSidebarEditor();
 } catch (error) { feedback.textContent = t("sidebarEditor.projectFailed", { detail: error.message }); }
 finally { setEditorBusy(editor, false); }
 });
 $("move-session-target")?.addEventListener("change", updateMoveSessionSubmit);
 $("cancel-move-session")?.addEventListener("click", closeSidebarEditor);
 document.querySelectorAll(".sidebar-editor").forEach((editor) => editor.addEventListener("keydown", (event) => {
 if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
 event.preventDefault(); event.stopPropagation();
 closeSidebarEditor();
 }));
 $("cancel-rename-session")?.addEventListener("click", () => $("rename-session-dialog")?.close());
 $("rename-session-form")?.addEventListener("submit", async (event) => {
 event.preventDefault();
 const dialog = $("rename-session-dialog"), input = $("rename-session-name"), feedback = $("rename-session-feedback"), submit = $("rename-session-submit");
 const targetSessionId = dialog?.dataset.sessionId || "";
 const nextName = input?.value.trim() || "";
 if (!dialog || !targetSessionId || !nextName) { input?.focus(); return; }
 const idleLabel = submit?.textContent || "";
 if (submit) { submit.disabled = true; submit.textContent = t("session.renamePending"); }
 if (feedback) feedback.textContent = "";
 try {
 await workspaceController.renameSession(targetSessionId, nextName);
 dialog.close();
 refreshPaneSessionMetadata();
 sessionController.render();
 setStatus(t("session.renamed"));
 traceLog(t("session.renamed"), nextName);
 } catch (error) {
 if (feedback) feedback.textContent = t("session.renameFailed", { detail: error.message });
 setStatus(t("session.renameFailed", { detail: error.message }), "error");
 traceLog(t("session.renameFailed", { detail: error.message }));
 } finally {
 if (submit) { submit.disabled = false; submit.textContent = idleLabel; }
 }
 });

 $("move-session-form")?.addEventListener("submit", async (event) => {
 event.preventDefault();
 if (editorBusy) return;
 const dialog = $("move-session-editor");
 const targetSessionId = dialog?.dataset.sessionId || "";
 const targetGroupId = $("move-session-target")?.value || "";
 const feedback = $("move-session-feedback"), submit = $("move-session-submit");
 if (!dialog || !targetSessionId || !targetGroupId || targetGroupId === dialog.dataset.currentGroup) return;
 setEditorBusy(dialog, true);
 const idleLabel = submit?.textContent || "";
 if (submit) { submit.disabled = true; submit.textContent = t("session.movePending"); }
 if (feedback) feedback.textContent = "";
 try {
 await workspaceController.moveSession(targetSessionId, targetGroupId);
 setEditorBusy(dialog, false);
 closeSidebarEditor();
 sessionController.render();
 const pane = activePane();
 if (targetSessionId === pane?.getSessionId?.()) notesView.setSession?.(pane.getSessionId());
 const message = t("session.moved");
 setStatus(message, "idle");
 traceLog(message, moveSessionGroupLabel(targetGroupId));
 } catch (error) {
 if (feedback) feedback.textContent = t("session.moveFailed", { detail: error.message });
 setStatus(t("session.moveFailed", { detail: error.message }), "error");
 traceLog(t("session.moveFailed", { detail: error.message }));
 } finally {
 setEditorBusy(dialog, false);
 if (submit) submit.textContent = idleLabel;
 updateMoveSessionSubmit();
 }
 });
 $("open-external-agent-hub")?.addEventListener("click", () => externalAgentHubView.open().catch((error) => traceLog(t("shell.hubLoadFailed"), error.message)));
 $("close-external-agent-hub")?.addEventListener("click", () => externalAgentHubView.close());
 $("refresh-plan")?.addEventListener("click", () => activePane()?.loadPlan?.().catch((error) => traceLog(t("pane.planLoadFailed"), error.message)));
 $("refresh-graph")?.addEventListener("click", () => activePane()?.loadInspectorAgents?.().catch((error) => traceLog(t("pane.graphLoadFailed"), error.message)));
 $("refresh-trace")?.addEventListener("click", () => activePane()?.loadTrace?.(true).catch((error) => traceLog(t("shell.traceLoadFailed"), error.message)));
 $("load-more-trace")?.addEventListener("click", () => activePane()?.loadTrace?.(false).catch((error) => traceLog(t("shell.traceLoadFailed"), error.message)));
 $("refresh-usage")?.addEventListener("click", () => activePane()?.loadUsage?.().catch((error) => traceLog(t("pane.usageLoadFailed"), error.message)));
 }

 async function initializeConsole() {
 settingsShell.init();
 settingsShell.getModelPicker()?.refresh();
 dialogs?.prepareLocale?.();
 loadGraphEditInfo();
 settingsShell.getConnectorWorkspace()?.refresh();
 const pane = activePane();
 pane?.refreshComposer?.();
 initInspectorTabs();
 await settingsShell.loadProviders();
 await settingsShell.loadContextHandlers();
 await pane?.loadWorkspaces?.();
 loadGraphEditInfo();
 const toolsReady = settingsShell.loadToolRegistry().catch((error) => traceLog(t("shell.toolRegistryLoadFailed"), error.message));
 await settingsShell.restoreSettings(pane).catch((error) => traceLog(t("pane.profileLoadFailed"), error.message));
 await settingsShell.loadConnectors(pane?.getConnectorId?.() || "", pane).catch((error) => traceLog(t("pane.connectorListLoadFailed"), error.message));
 await toolsReady;
 if (pane?.hasSelectedSession?.()) {
 await pane.loadAgents();
 await pane.loadHistory();
 await pane.restoreRunState();
 pane.refreshActiveInspector?.();
 }
 settingsShell.updateModelSummary();
 await initPlugins().catch((error) => traceLog(t("shell.pluginsLoadFailed"), error.message));
 }

 return {
 init,
 initializeConsole,
 localeChanged,
 setStatus,
 notesView,
 externalAgentHubView,
 sessionController,
 navigationPanel,
 inspectorController,
 renderSessions: () => sessionController.render(),
 renderEmptySessions: () => sessionController.renderEmpty(),
 filterRecentSessions,
 deleteSession,
 exportSession,
 openImportSessionDialog,
 createAndSwitchSession,
 setSessionRuntimeStatus,
 getSessionRuntimeStatus,
 openSessionWorkspace,
 selectInspectorPanel,
 initInspectorTabs,
 refreshActiveInspector,
 loadGraphEditInfo,
 };
}
