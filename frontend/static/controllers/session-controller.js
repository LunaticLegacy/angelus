import { t } from "../i18n.js";
import { renderSessionList } from "../components/session-list.js?v=session-archive-1";

/** Render the Session/project tree from canonical workspace state. */
export function createSessionController({
    workspace,
    getElements,
    hydrateIcons,
    renderMemorySessionPicker,
    onListRendered = () => {},
    onSelect, onOpen, onDelete,
    onSelectProject, onToggleProject, onPin, onReorderPins,
    onOpenProjectNotes, onDeleteProject, onMoveSession, onRenameSession,
 onSplitSession, onExportSession, statusFor,
}) {
    function render() {
        const sessions = workspace.getSessions();
        if (!sessions.length) return;
        const { select, recent, pinned } = getElements();
        renderSessionList({
            select, recent, pinned,
            sessions,
            projects: workspace.getProjects(),
            pins: workspace.getPins(),
            selectedId: workspace.getSelectedSessionId(),
            currentProjectId: workspace.getActiveGroupId(),
            expandedProjects: workspace.getExpandedGroups(),
            hydrateIcons,
            statusFor,
            onSelect, onOpen, onDelete,
            onSelectProject, onToggleProject, onPin, onReorderPins,
            onOpenProjectNotes, onDeleteProject, onMoveSession, onRenameSession, onSplitSession, onExportSession,
        });
        onListRendered();
        renderMemorySessionPicker();
    }

    function renderEmpty() {
        const { select, recent, pinned } = getElements();
        select.innerHTML = `<option value="" data-i18n="session.noSessions">${t("session.noSessions")}</option>`;
        select.disabled = true;
        recent.innerHTML = `<p class="empty" data-i18n="session.none">${t("session.none")}</p>`;
        if (pinned) pinned.innerHTML = "";
        pinned?.closest(".pinned-section")?.setAttribute("hidden", "");
        onListRendered();
        renderMemorySessionPicker();
    }

    return { render, renderEmpty };
}
