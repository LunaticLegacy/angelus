import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js";
import { UNASSIGNED_GROUP, isSessionMovable } from "../state/workspace-model.js?v=projects-3";

/** Render persistent pins, the project tree and the active Session Agent list. */
export function renderSessionList({
    select, recent, pinned,
    sessions, projects, pins, selectedId, currentProjectId, expandedProjects,
    onSelect, onOpen, onDelete,
    onSelectProject, onToggleProject, onPin, onReorderPins, onOpenProjectNotes, onDeleteProject, onMoveSession, onRenameSession, onSplitSession, onExportSession,
    hydrateIcons,
 statusFor = (session) => session.status || "idle",
}) {
    const projectList = Array.isArray(projects) ? projects : [];
    const pinList = Array.isArray(pins) ? pins : [];
    const expanded = expandedProjects instanceof Set ? expandedProjects : new Set();
    select.disabled = false;
    select.innerHTML = sessions
        .map((session) => `<option value="${escapeHtml(session.id)}">${escapeHtml(session.name)}</option>`)
        .join("");
    select.value = selectedId;

    const previous = recent.querySelector(".recent-session.active");
    const collapsed = previous?.dataset.sessionId === selectedId && previous.querySelector(".session-agent-nav")?.hidden;
    const query = previous?.dataset.sessionId === selectedId ? previous.querySelector("#agent-search")?.value || "" : "";

    const projectById = new Map(projectList.map((project) => [project.id, project]));
    const groupsById = new Map(projectList.map((project) => [project.id, {
        id: project.id,
        name: project.name,
        archived: Boolean(project.archived_at),
        kind: "project",
        sessions: [],
    }]));
    for (const session of sessions) {
        const key = session.project_id ?? UNASSIGNED_GROUP;
        if (!groupsById.has(key)) {
            groupsById.set(key, {
                id: key,
                name: t("nav.unassigned"),
                archived: false,
                kind: "unassigned",
                sessions: [],
            });
        }
        groupsById.get(key).sessions.push(session);
    }
    const groups = [...groupsById.values()];
    const pinnedSessionIds = new Set(pinList.filter((pin) => pin.target_type === "session").map((pin) => pin.target_id));
    const pinnedProjectIds = new Set(pinList.filter((pin) => pin.target_type === "project").map((pin) => pin.target_id));

    recent.innerHTML = groups
        .map((group) => projectMarkup(group, {
            selectedId,
            currentProjectId,
            expanded: expanded.has(group.id),
            pinnedSessionIds,
            pinnedProjectIds,
            statusFor,
        }))
        .join("");

    bindSessionMenus(recent);

    if (pinned) {
        pinned.innerHTML = renderPinned(pinList, sessions, projectById, selectedId, currentProjectId);
        const section = pinned.closest(".pinned-section");
        if (section) section.hidden = pinList.length ===0;
    }
    const search = recent.querySelector("#agent-search");
    if (search) search.value = query;
    const nav = recent.querySelector(".session-agent-nav");
    const toggle = recent.querySelector("[data-session-expand]");
    if (nav && toggle) {
        nav.hidden = Boolean(collapsed);
        toggle.setAttribute("aria-expanded", String(!collapsed));
        toggle.addEventListener("click", () => {
            nav.hidden = !nav.hidden;
            toggle.setAttribute("aria-expanded", String(!nav.hidden));
        });
    }
    hydrateIcons(recent);
    if (pinned) hydrateIcons(pinned);

    recent.querySelectorAll("[data-session-select]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onSelect(button.dataset.sessionSelect);
        });
    });
    recent.querySelectorAll("[data-session-open]").forEach((button) => {
        button.addEventListener("click", () => onOpen(button.dataset.sessionOpen));
    });
    recent.querySelectorAll("[data-session-delete]").forEach((button) => {
        button.addEventListener("click", () => onDelete(button.dataset.sessionDelete, button.dataset.sessionName));
    });
    recent.querySelectorAll("[data-session-split]").forEach((button) => {
 button.addEventListener("click", (event) => {
 event.stopPropagation();
 onSplitSession?.(button.dataset.sessionSplit);
 });
 });
 recent.querySelectorAll("[data-session-rename]").forEach((button) => {
 button.addEventListener("click", (event) => {
 event.stopPropagation();
 onRenameSession?.(button.dataset.sessionRename, button.dataset.sessionName);
 });
 });
 recent.querySelectorAll("[data-session-move]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onMoveSession?.(button.dataset.sessionMove, button.dataset.sessionName);
        });
    });
    recent.querySelectorAll("[data-session-export]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onExportSession?.(button.dataset.sessionExport, button.dataset.sessionName);
        });
    });
    recent.querySelectorAll("[data-project-toggle]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onToggleProject?.(button.dataset.projectToggle);
        });
    });
    recent.querySelectorAll("[data-project-select]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onSelectProject?.(button.dataset.projectSelect);
        });
    });
    recent.querySelectorAll("[data-project-notes]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onOpenProjectNotes?.(button.dataset.projectNotes);
        });
    });
    recent.querySelectorAll("[data-project-delete]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onDeleteProject?.(button.dataset.projectDelete, button.dataset.projectName);
        });
    });
    recent.querySelectorAll("[data-pin-toggle]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            const pressed = button.getAttribute("aria-pressed") ?? button.getAttribute("aria-checked");
            onPin?.(button.dataset.pinType, button.dataset.pinId, pressed !== "true");
        });
    });
    if (pinned) bindPinned(pinned, pinList, onSelect, onSelectProject, onPin, onReorderPins);
    recent.querySelector(".recent-session.active")?.scrollIntoView({ block: "nearest" });
}

function projectMarkup(group, { selectedId, currentProjectId, expanded, pinnedSessionIds, pinnedProjectIds, statusFor }) {
    const activeProject = group.id === currentProjectId;
    const pinned = pinnedProjectIds.has(group.id);
    const activeSession = group.sessions.find((session) => session.id === selectedId);
    const notesLink = group.kind === "project" && activeProject && activeSession
        ? `<button class="project-notes-link" type="button" data-project-notes="${escapeHtml(group.id)}">${escapeHtml(t("nav.projectNotes"))}</button>`
        : "";
    const sessions = group.sessions
        .map((session) => sessionMarkup(session, selectedId, group, pinnedSessionIds.has(session.id), statusFor(session)))
        .join("");
    const hasSessions = group.sessions.length >0;
    const deleteDisabled = hasSessions;
    const deleteLabel = hasSessions ? t("nav.deleteProjectDisabled") : t("nav.deleteProject");
    const pinButton = group.kind === "project"
        ? `<button class="pin-toggle ${pinned ? "is-pinned" : ""}" type="button" data-pin-type="project" data-pin-id="${escapeHtml(group.id)}" data-pin-toggle aria-pressed="${pinned}" title="${escapeHtml(pinned ? t("nav.unpin") : t("nav.pin"))}" aria-label="${escapeHtml(pinned ? t("nav.unpin") : t("nav.pin"))}" data-icon="star"></button>`
        : "";
    const deleteButton = group.kind === "project"
        ? `<button class="project-delete" type="button" data-project-delete="${escapeHtml(group.id)}" data-project-name="${escapeHtml(group.name)}" ${deleteDisabled ? "disabled" : ""} title="${escapeHtml(deleteLabel)}" aria-label="${escapeHtml(deleteLabel)}" data-icon="trash"></button>`
        : "";
    return `<section class="project-group ${activeProject ? "current" : ""} ${expanded ? "expanded" : ""} ${group.archived ? "archived" : ""}" data-project-group="${escapeHtml(group.id)}" data-project-id="${escapeHtml(group.id)}" data-project-name="${escapeHtml(group.name)}"><div class="project-header"><button class="project-toggle" type="button" data-project-toggle="${escapeHtml(group.id)}" aria-expanded="${expanded}" aria-label="${escapeHtml(t("nav.toggleProject", { name: group.name }))}">${expanded ? "▾" : "▸"}</button><button class="project-name" type="button" data-project-select="${escapeHtml(group.id)}" title="${escapeHtml(group.name)} · ${escapeHtml(group.id)}"><span>${escapeHtml(group.name)}</span>${group.archived ? `<small>${escapeHtml(t("nav.archived"))}</small>` : ""}</button><div class="project-actions">${pinButton}${deleteButton}</div></div>${expanded ? `<div class="project-sessions">${notesLink}${sessions || (group.kind === "project" ? `<p class="project-empty">${escapeHtml(t("nav.noSessions"))}</p>` : "")}</div>` : ""}</section>`;
}
function sessionMarkup(session, selectedId, group, pinned, statusValue) {
    const id = escapeHtml(session.id), name = escapeHtml(session.name);
    const active = session.id === selectedId ? "active" : "";
    const status = escapeHtml(statusValue || "idle");
    const projectName = escapeHtml(group.name || t("nav.unassigned"));
    const moveDisabled = !isSessionMovable(session);
    const moveLabel = escapeHtml(t(moveDisabled ? "session.moveRunning" : "session.move"));
    const label = (key) => escapeHtml(t(key));
    const actions = `<div class="recent-session-actions"><button class="recent-session-action session-more" type="button" data-session-menu-toggle aria-haspopup="menu" aria-expanded="false" aria-controls="session-actions-${id}" title="${label("session.moreActions")}" aria-label="${label("session.moreActions")}">…</button><div id="session-actions-${id}" class="session-actions-menu" data-session-menu popover="auto" role="menu" aria-label="${label("session.moreActions")}">
      <button type="button" role="menuitem" data-session-split="${id}" data-icon="split">${label("pane.openRight")}</button>
      <button type="button" role="menuitemcheckbox" aria-checked="${pinned}" data-pin-type="session" data-pin-id="${id}" data-pin-toggle data-icon="star">${label(pinned ? "nav.unpin" : "nav.pin")}</button>
      <button type="button" role="menuitem" data-session-rename="${id}" data-session-name="${name}" data-icon="edit">${label("session.rename")}</button>
      <button type="button" role="menuitem" data-session-move="${id}" data-session-name="${name}" ${moveDisabled ? "disabled" : ""} title="${moveLabel}" aria-label="${moveLabel}" data-icon="move">${label("session.move")}</button>
      <button type="button" role="menuitem" data-session-open="${id}" data-icon="external">${label("session.openDirectory")}</button>
      <button type="button" role="menuitem" data-session-export="${id}" data-session-name="${name}" data-icon="download">${label("session.exportAction")}</button>
      <button type="button" role="menuitem" class="danger" data-session-delete="${id}" data-session-name="${name}" data-icon="trash">${label("session.deleteAction")}</button>
    </div></div>`;
    return `<article class="recent-session ${active}" data-session-id="${id}" data-status="${status}" data-session-name="${name}" data-project-name="${projectName}"><div class="recent-session-header">${active ? `<button class="session-expand" type="button" data-session-expand aria-controls="session-agent-nav" aria-expanded="true" aria-label="${escapeHtml(t("agentNav.toggle"))}">⌄</button>` : ""}<button class="recent-session-select" type="button" data-session-select="${id}" title="${name}"><span>${name}</span></button>${actions}</div>${active ? '<nav id="session-agent-nav" class="session-agent-nav" aria-label="' + label("agentNav.navigation") + '"><label class="session-agent-search"><span class="sr-only">' + label("agentNav.search") + '</span><input id="agent-search" type="search" placeholder="' + label("agentNav.search") + '" aria-controls="agent-row" autocomplete="off" /></label><div id="agent-row" class="session-agent-list"></div></nav>' : ""}</article>`;
}

/** Bind top-layer menus to their own row, without document-level listeners. */
function bindSessionMenus(recent) {
    recent.querySelectorAll("[data-session-menu-toggle]").forEach((trigger) => {
        const menu = trigger.parentElement.querySelector("[data-session-menu]");
        const items = () => [...menu.querySelectorAll("button:not(:disabled)")];
        const close = (focus = false) => {
            if (menu.matches(":popover-open")) menu.hidePopover();
            trigger.setAttribute("aria-expanded", "false");
            if (focus && trigger.isConnected) trigger.focus();
        };
        const open = (last = false) => {
            menu.showPopover();
            const rect = trigger.getBoundingClientRect();
            menu.style.left = `${Math.max(8, Math.min(rect.right - menu.offsetWidth, window.innerWidth - menu.offsetWidth - 8))}px`;
            menu.style.top = `${Math.max(8, Math.min(rect.bottom + 4, window.innerHeight - menu.offsetHeight - 8))}px`;
            trigger.setAttribute("aria-expanded", "true");
            (last ? items().at(-1) : items()[0])?.focus();
        };
        trigger.addEventListener("click", (event) => {
            event.stopPropagation();
            if (menu.matches(":popover-open")) close(true); else open();
        });
        trigger.addEventListener("keydown", (event) => {
            if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
            event.preventDefault();
            open(event.key === "ArrowUp");
        });
        menu.addEventListener("toggle", () => trigger.setAttribute("aria-expanded", String(menu.matches(":popover-open"))));
        menu.addEventListener("click", (event) => {
            if (event.target.closest("button:not(:disabled)")) close();
        }, { capture: true });
        menu.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                event.preventDefault(); event.stopPropagation(); close(true); return;
            }
            if (event.key === "Tab") { close(); return; }
            if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const controls = items(), current = controls.indexOf(document.activeElement);
            const index = event.key === "Home" ? 0 : event.key === "End" ? controls.length - 1 : (current + (event.key === "ArrowDown" ? 1 : -1) + controls.length) % controls.length;
            controls[index]?.focus();
        });
    });
}

function renderPinned(pins, sessions, projectById, selectedId, currentProjectId) {
    const sessionById = new Map(sessions.map((session) => [session.id, session]));
    return pins.map((pin, index) => {
        if (pin.target_type === "project") {
            const project = projectById.get(pin.target_id);
            if (!project) return "";
            return pinnedMarkup({ index, type: "project", id: project.id, name: project.name, meta: t("nav.projectMeta"), active: project.id === currentProjectId, search: `${project.name} ${project.id} ${t("nav.projectMeta")}` });
        }
        const session = sessionById.get(pin.target_id);
        if (!session) return "";
        const project = projectById.get(session.project_id);
        const meta = project?.name || t("nav.unassigned");
        return pinnedMarkup({ index, type: "session", id: session.id, name: session.name, meta, active: session.id === selectedId, search: `${session.name} ${session.id} ${meta}` });
    }).join("");
}

function pinnedMarkup({ index, type, id, name, meta, active, search }) {
    return `<div class="pinned-item ${active ? "active" : ""}" data-pin-entry data-pin-index="${index}" data-target-type="${type}" data-target-id="${escapeHtml(id)}" data-search-text="${escapeHtml(search)}" draggable="true"><span class="pinned-star" aria-hidden="true">★</span><button class="pinned-select" type="button" data-pin-select data-target-type="${type}" data-target-id="${escapeHtml(id)}"><strong>${escapeHtml(name)}</strong><small>${escapeHtml(meta)}</small></button><div class="pinned-actions"><button type="button" class="pinned-move" data-pin-move="-1" title="${escapeHtml(t("nav.moveUp"))}" aria-label="${escapeHtml(t("nav.moveUp"))}">↑</button><button type="button" class="pinned-move" data-pin-move="1" title="${escapeHtml(t("nav.moveDown"))}" aria-label="${escapeHtml(t("nav.moveDown"))}">↓</button><button type="button" class="pinned-remove" data-pin-remove data-pin-type="${type}" data-pin-id="${escapeHtml(id)}" title="${escapeHtml(t("nav.unpin"))}" aria-label="${escapeHtml(t("nav.unpin"))}">×</button></div></div>`;
}

function bindPinned(pinned, pins, onSelect, onSelectProject, onPin, onReorderPins) {
    const ordered = pins.map((pin) => [pin.target_type, pin.target_id]);
    let dragIndex = null;
    pinned.querySelectorAll("[data-pin-select]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            if (button.dataset.targetType === "project") onSelectProject?.(button.dataset.targetId);
            else onSelect?.(button.dataset.targetId);
        });
    });
    pinned.querySelectorAll("[data-pin-remove]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            onPin?.(button.dataset.pinType, button.dataset.pinId, false);
        });
    });
    pinned.querySelectorAll("[data-pin-move]").forEach((button) => {
        button.addEventListener("click", (event) => {
            event.stopPropagation();
            const entry = button.closest("[data-pin-entry]");
            const index = Number(entry?.dataset.pinIndex);
            const target = index + Number(button.dataset.pinMove);
            if (!Number.isInteger(index) || target <0 || target >= ordered.length) return;
            const next = ordered.map((item) => [...item]);
            const [moved] = next.splice(index,1);
            next.splice(target,0, moved);
            onReorderPins?.(next);
        });
    });
    pinned.querySelectorAll("[data-pin-entry]").forEach((entry, index) => {
        entry.addEventListener("dragstart", (event) => {
            dragIndex = index;
            event.dataTransfer?.setData("text/plain", String(index));
            if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
        });
        entry.addEventListener("dragover", (event) => event.preventDefault());
        entry.addEventListener("drop", (event) => {
            event.preventDefault();
            const from = dragIndex ?? Number(event.dataTransfer?.getData("text/plain"));
            if (!Number.isInteger(from) || from === index || from <0 || from >= ordered.length) return;
            const next = ordered.map((item) => [...item]);
            const [moved] = next.splice(from,1);
            next.splice(index,0, moved);
            dragIndex = null;
            onReorderPins?.(next);
        });
        entry.addEventListener("dragend", () => { dragIndex = null; });
    });
}
