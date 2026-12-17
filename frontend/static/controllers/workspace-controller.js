import { listSessions, moveSessionProject, renameSession as renameSessionRequest } from "../runtime/session-api.js?v=project-membership-2";
import {
    createProject as createProjectRequest,
    deleteProject as deleteProjectRequest,
    listNavigationPins,
    listProjects,
    reorderNavigationPins as reorderNavigationPinsRequest,
    setNavigationPin as setNavigationPinRequest,
} from "../runtime/navigation-api.js";
import {
    UNASSIGNED_GROUP,
    defaultNewSessionProjectId,
    groupKeyForSession,
    reconcileActiveGroup,
} from "../state/workspace-model.js?v=projects-2";

/**
 * Own the canonical workspace snapshot and every navigation intent.
 *
 * The controller never writes membership optimistically: mutations call the
 * runtime API and then re-read the canonical Sessions, Projects and pins.
 */
export function createWorkspaceController() {
    let sessions = [];
    let projects = [];
    let pins = [];
    let selectedSessionId = null;
    let activeGroupId = null;
    let expandedGroups = null;
    let loadTicket =0;

    function groupExists(groupId) {
        if (groupId === UNASSIGNED_GROUP) return sessions.some((session) => !session.project_id);
        return projects.some((project) => project.id === groupId);
    }

    function defaultExpandedGroups() {
        const set = new Set();
        if (activeGroupId) set.add(activeGroupId);
        const session = sessions.find((item) => item.id === selectedSessionId);
        if (session) set.add(groupKeyForSession(session));
        return set;
    }

    function materializeExpanded() {
        if (!expandedGroups) expandedGroups = defaultExpandedGroups();
        return expandedGroups;
    }

    function reconcile(desiredSelectedId) {
        const previousSelected = selectedSessionId;
        const nextSelected = sessions.some((session) => session.id === desiredSelectedId)
            ? desiredSelectedId
            : (sessions[0]?.id ?? null);
        selectedSessionId = nextSelected;
        activeGroupId = reconcileActiveGroup({
            projects, sessions, selectedSessionId: nextSelected, activeGroupId,
            selectionChanged: nextSelected !== previousSelected,
        });
        if (expandedGroups) {
            for (const id of [...expandedGroups]) {
                if (id === UNASSIGNED_GROUP ? !groupExists(id) : !projects.some((project) => project.id === id)) {
                    expandedGroups.delete(id);
                }
            }
            const selected = sessions.find((session) => session.id === nextSelected);
            if (selected) expandedGroups.add(groupKeyForSession(selected));
        }
    }

    async function refresh(desiredSelectedId = selectedSessionId) {
        const ticket = ++loadTicket;
        const [sessionPayload, projectPayload, pinPayload] = await Promise.all([
            listSessions(), listProjects(), listNavigationPins(),
        ]);
        if (ticket !== loadTicket) {
            return { stale: true, sessions, selectedId: selectedSessionId };
        }
        sessions = sessionPayload.sessions || [];
        projects = projectPayload.projects || [];
        pins = pinPayload.pins || [];
        reconcile(desiredSelectedId);
        return { stale: false, sessions, selectedId: selectedSessionId };
    }

    /** Highlight an existing Session without re-fetching canonical state. */
 function selectSession(sessionId) {
 const session = sessions.find((item) => item.id === sessionId);
 if (!session) return false;
 selectedSessionId = session.id;
 activeGroupId = groupKeyForSession(session);
 materializeExpanded().add(activeGroupId);
 return true;
 }

 function selectGroup(groupId) {
        if (groupId === UNASSIGNED_GROUP) {
            if (!sessions.some((session) => !session.project_id)) return false;
        } else if (!projects.some((project) => project.id === groupId)) {
            return false;
        }
        activeGroupId = groupId;
        materializeExpanded().add(groupId);
        return true;
    }

    function toggleGroup(groupId) {
        const next = materializeExpanded();
        if (next.has(groupId)) next.delete(groupId); else next.add(groupId);
    }

    async function createProject(name, projectId = null) {
        const payload = await createProjectRequest({ name, projectId });
        const created = payload.project;
        await refresh();
        if (created?.id) {
            activeGroupId = created.id;
            materializeExpanded().add(created.id);
        }
        return created;
    }

    async function deleteProject(projectId) {
        if (!projectId || projectId === UNASSIGNED_GROUP) return false;
        await deleteProjectRequest(projectId);
        await refresh();
        return true;
    }

    async function renameSession(sessionId, name) {
 const payload = await renameSessionRequest(sessionId, name);
 await refresh(selectedSessionId);
 return payload;
 }

 async function moveSession(sessionId, targetGroupId) {
        const targetProjectId = targetGroupId === UNASSIGNED_GROUP ? null : targetGroupId;
        const payload = await moveSessionProject(sessionId, targetProjectId);
        const movedSelected = sessionId === selectedSessionId;
        await refresh(selectedSessionId);
        if (movedSelected) {
            activeGroupId = payload?.project_id ? payload.project_id : UNASSIGNED_GROUP;
            materializeExpanded().add(activeGroupId);
        }
        return payload;
    }

    async function setPin(targetType, targetId, pinned) {
        const payload = await setNavigationPinRequest(targetType, targetId, pinned);
        pins = payload.pins || [];
        return pins;
    }

    async function reorderPins(items) {
        const payload = await reorderNavigationPinsRequest(items);
        pins = payload.pins || [];
        return pins;
    }

    function getSessions() { return sessions; }
    function getProjects() { return projects; }
    function getPins() { return pins; }
    function getSelectedSessionId() { return selectedSessionId; }
    function getActiveGroupId() { return activeGroupId; }
    function getExpandedGroups() { return expandedGroups ? new Set(expandedGroups) : defaultExpandedGroups(); }
    function getDefaultNewSessionProjectId() { return defaultNewSessionProjectId(projects, activeGroupId); }
    function isKnownGroup(groupId) { return groupExists(groupId); }

    return {
        refresh,
        selectSession,
 selectGroup, toggleGroup,
        createProject, deleteProject, moveSession, renameSession,
        setPin, reorderPins,
        getSessions, getProjects, getPins,
        getSelectedSessionId, getActiveGroupId, getExpandedGroups,
        getDefaultNewSessionProjectId, isKnownGroup,
    };
}
