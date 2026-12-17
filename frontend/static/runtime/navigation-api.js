import { apiDelete, apiJson, apiPatch, apiPost, apiPut } from "./backend-bridge.js";

/** Project groups and persistent navigation pins; no DOM or local state. */
export function listProjects() {
    return apiJson("/api/projects");
}

export function createProject({ name, projectId = null }) {
    return apiPost("/api/projects", { name, ...(projectId ? { project_id: projectId } : {}) });
}

export function renameProject(projectId, name) {
    return apiPatch(`/api/projects/${encodeURIComponent(projectId)}`, { name });
}

export function archiveProject(projectId) {
    return apiPost(`/api/projects/${encodeURIComponent(projectId)}/archive`, {});
}

export function unarchiveProject(projectId) {
    return apiPost(`/api/projects/${encodeURIComponent(projectId)}/unarchive`, {});
}

export function deleteProject(projectId) {
    return apiDelete(`/api/projects/${encodeURIComponent(projectId)}`, { confirmation: projectId });
}

export function updateProjectGlobalNotesAccess(projectId, patch) {
    return apiPatch(`/api/projects/${encodeURIComponent(projectId)}/global-notes-access`, patch);
}

export function listNavigationPins() {
    return apiJson("/api/navigation/pins");
}

export function setNavigationPin(targetType, targetId, pinned = true) {
    return apiPost("/api/navigation/pins", { target_type: targetType, target_id: targetId, pinned });
}

export function reorderNavigationPins(items) {
    return apiPut("/api/navigation/pins/order", {
        items: items.map(([targetType, targetId]) => ({ target_type: targetType, target_id: targetId })),
    });
}
