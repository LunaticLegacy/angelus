/** Angelus workbench composition root.
 *
 * This file boots shared/ui services and assembles the shared shell with the
 * dual Session pane manager. Session state belongs to each SessionPane;
 * navigation, settings and global dialogs belong to their own controllers.
 */
import { initNoteIndexSettings } from "./components/note-index-settings.js?v=notes-3";
import { createTraceView } from "./components/trace-view.js";
import { createWorkspaceController } from "./controllers/workspace-controller.js?v=projects-5";
import { createSettingsShell } from "./controllers/settings-shell-controller.js?v=mcp-agent-targets-1";
import { createSessionDialogs } from "./controllers/session-dialogs-controller.js?v=workflow-refresh-1";
import { createAppShell } from "./controllers/app-shell-controller.js?v=task-plan-1";
import { createPaneManager } from "./controllers/pane-manager-controller.js?v=split-routing-2";
import { element as shellElement, initShellLayout, refreshShellLabels } from "./ui/shell.js?v=shell-panel-4";
import { hydrateIcons, setIcon } from "./ui/icons.js?v=icon-9";
import { initI18n, onLocaleChange, t } from "./i18n.js";

const THEME_KEY = "llmfetcherTheme";
function applyTheme(theme) {
 document.documentElement.dataset.theme = theme;
 const light = theme === "light";
 document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
 setIcon(btn, light ? "sun" : "moon");
 const label = light
 ? t("footer.theme.dark")
 : t("footer.theme.light");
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
 if (btn) btn.addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));
}

initTheme();
initShellLayout();
hydrateIcons();

const paneManagerRef = { current: null };
const getActivePane = () => paneManagerRef.current?.getActivePane?.() || null;
const traceView = createTraceView();
const workspaceController = createWorkspaceController();
const trace = (...args) => traceView.append(...args);
const settingsShell = createSettingsShell({
 getActivePane,
 shell: { workspaceController, trace, element: shellElement, legacyIntegrationApisAvailable: true },
});
const dialogs = createSessionDialogs({
 getActivePane,
 getPanes: () => paneManagerRef.current?.getPanes?.() || [],
 shell: { trace, workspaceController },
 settings: settingsShell,
});
function handleSplitSession(sessionId, agentId = "all") {
 if (!sessionId) return null;
 const manager = paneManagerRef.current;
 if (!manager) return null;
 if (getActivePane()?.isSwitchingSession?.()) return null;
 if (!manager.isNarrowFallback?.()) {
 workspaceController.selectSession?.(sessionId);
 appShell.renderSessions?.();
 }
 return manager.openSessionInSecondary?.(sessionId, { agentId }) || null;
}
const appShell = createAppShell({
 workspaceController,
 settingsShell,
 dialogs,
 traceView,
 getActivePane,
 getPanes: () => paneManagerRef.current?.getPanes?.() || [],
 getPaneViews: () => paneManagerRef.current?.getPaneViews?.() || [],
 onFocusPane: (paneId) => paneManagerRef.current?.activate?.(paneId),
 onSplitSession: handleSplitSession,
 trace,
});
function onActivePaneSessionChange(value) {
 if (!value) return;
 workspaceController.selectSession?.(value);
 settingsShell.setProfileWorkspaceId?.(value);
 appShell.renderSessions?.();
}
function onActivePaneChange(controller) {
 const value = controller?.getSessionId?.() || "";
 if (value) {
 workspaceController.selectSession?.(value);
 settingsShell.setProfileWorkspaceId?.(value);
 const profile = controller?.getCurrentProfile?.();
 if (profile) settingsShell.applyProfile?.(profile, controller);
 settingsShell.localeChanged?.();
 settingsShell.updateModelSummary?.();
 appShell.renderSessions?.();
 appShell.notesView?.setSession?.(value);
 }
 controller?.refreshAgentSelector?.();
 appShell.refreshActiveInspector?.();
}
const paneManager = createPaneManager({
 shell: {
 trace,
 element: shellElement,
 renderSessions: appShell.renderSessions,
 renderEmptySessions: appShell.renderEmptySessions,
 deleteSession: appShell.deleteSession,
 createAndSwitchSession: appShell.createAndSwitchSession,
 setSessionRuntimeStatus: appShell.setSessionRuntimeStatus,
 onSessionChange: onActivePaneSessionChange,
 onSplitAgent: handleSplitSession,
 },
 dependencies: {
 settingsShell,
 workspaceController,
 dialogs,
 inspectorController: appShell.inspectorController,
 traceView,
 notesView: appShell.notesView,
 navigationPanel: appShell.navigationPanel,
 },
 onActiveChange: onActivePaneChange,
});
paneManagerRef.current = paneManager;
initNoteIndexSettings(
 () => getActivePane()?.getSessionId?.() || "",
 () => getActivePane()?.getSelectedAgent?.() || "",
);

if (location.protocol === "file:") trace(t("app.serviceNotStarted"), t("app.serviceNotStartedDetail"));

onLocaleChange(() => {
 refreshShellLabels();
 appShell.localeChanged();
});

async function initializeConsole() {
 await initI18n();
 refreshShellLabels();
 applyTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
 appShell.init();
 paneManager.init();
 // Components built at module scope rendered before locale messages loaded.
 appShell.localeChanged();
 await appShell.initializeConsole();
 await paneManager.restoreSplit();
}
initializeConsole().catch((error) => {
 console.error("Angelus workbench initialization failed", error);
 appShell.setStatus(t("app.workspaceLoadFailed", { message: error.message }), "error");
 trace(t("app.workspaceLoadFailedLog"), error.message);
});
