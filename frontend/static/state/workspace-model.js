/**
 * Pure workspace-navigation selectors shared by the state owner and views.
 *
 * The durable catalog is the only membership truth: a Session belongs to its
 * `project_id` or, when it is null, to the virtual unassigned group below.
 */

export const DEFAULT_PROJECT_ID = "personal";
export const UNASSIGNED_GROUP = "__unassigned__";

/** Session statuses that represent a live or deleting Session; moves are blocked. */
export const ACTIVE_SESSION_STATUSES = new Set([
 "queued", "preparing", "materializing_tools", "connecting_mcp",
 "materializing_swarm", "loading_context", "running", "stopping",
 "force_stopping", "deleting",
]);

/** Return whether one Session may be reassigned across project groups. */
export function isSessionMovable(session) {
 return !ACTIVE_SESSION_STATUSES.has(session?.status || "idle");
}

/** Return the tree group key for one Session record. */
export function groupKeyForSession(session) {
    return session?.project_id ?? UNASSIGNED_GROUP;
}

/** Return whether one group key names a real Project or the unassigned group. */
export function isKnownGroup(projects, groupId) {
    if (groupId === UNASSIGNED_GROUP) return true;
    return (Array.isArray(projects) ? projects : []).some((project) => project.id === groupId);
}

/** Return the active Projects in their catalog order. */
export function activeProjects(projects) {
    return (Array.isArray(projects) ? projects : []).filter((project) => !project.archived_at);
}

/** Return the fallback Project for a user who has not chosen one explicitly. */
export function defaultProjectId(projects) {
    const list = Array.isArray(projects) ? projects : [];
    const preferred = list.find((project) => !project.archived_at && project.id === DEFAULT_PROJECT_ID)
        || list.find((project) => !project.archived_at)
        || list[0];
    return preferred?.id || null;
}

/** Return the Project preselected for a new Session; never the unassigned group. */
export function defaultNewSessionProjectId(projects, activeGroupId) {
    const list = Array.isArray(projects) ? projects : [];
    const active = list.filter((project) => !project.archived_at);
    const options = active.length ? active : list;
    if (activeGroupId && activeGroupId !== UNASSIGNED_GROUP) {
        const current = options.find((project) => project.id === activeGroupId);
        if (current) return current.id;
    }
    const preferred = options.find((project) => project.id === DEFAULT_PROJECT_ID) || options[0];
    return preferred?.id || null;
}

/** Resolve the group shown as active after canonical state is refreshed. */
export function reconcileActiveGroup({ projects, sessions, selectedSessionId, activeGroupId, selectionChanged }) {
    const list = Array.isArray(sessions) ? sessions : [];
    const selected = list.find((session) => session.id === selectedSessionId);
    if (selectionChanged && selected) return groupKeyForSession(selected);
    const projectIds = new Set((Array.isArray(projects) ? projects : []).map((project) => project.id));
    const unassignedExists = list.some((session) => !session.project_id);
    const stillValid = activeGroupId === UNASSIGNED_GROUP ? unassignedExists : projectIds.has(activeGroupId);
    if (activeGroupId && stillValid) return activeGroupId;
    if (selected) return groupKeyForSession(selected);
    return defaultProjectId(projects) ?? UNASSIGNED_GROUP;
}
