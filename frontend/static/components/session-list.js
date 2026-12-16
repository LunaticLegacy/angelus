import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js";

export function renderSessionList({ select, recent, sessions, selectedId, onSelect, onOpen, onDelete, hydrateIcons }) {
  select.disabled = false;
  select.innerHTML = sessions
    .map((session) => `<option value="${escapeHtml(session.id)}">${escapeHtml(session.name)}</option>`)
    .join("");
  select.value = selectedId;

  const previous = recent.querySelector(".recent-session.active");
  const collapsed = previous?.dataset.sessionId === selectedId && previous.querySelector(".session-agent-nav")?.hidden;
  const query = previous?.dataset.sessionId === selectedId ? previous.querySelector("#agent-search")?.value || "" : "";
  recent.innerHTML = sessions
    .map((session) => sessionMarkup(session, selectedId))
    .join("");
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

  // Bind the selectable button directly. The row listener used to rely on
  // bubbling through several nested controls, which made a click appear to
  // select the row without reliably entering the Session loading path.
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
  recent.querySelector(".active")?.scrollIntoView({ block: "nearest" });
}

function sessionMarkup(session, selectedId) {
  const id = escapeHtml(session.id);
  const name = escapeHtml(session.name);
  const active = session.id === selectedId ? "active" : "";
  const status = escapeHtml(session.status || "idle");
  return `<article class="recent-session ${active}" data-session-id="${id}" data-status="${status}"><div class="recent-session-header">${active ? `<button class="session-expand" type="button" data-session-expand aria-controls="session-agent-nav" aria-expanded="true" aria-label="${escapeHtml(t("agentNav.toggle"))}">⌄</button>` : ""}<button class="recent-session-select" type="button" data-session-select="${id}" title="切换到 ${name}"><span>${name}</span></button><div class="recent-session-actions"><button class="recent-session-action" type="button" data-session-open="${id}" title="打开该会话的工作目录" aria-label="打开该会话的工作目录" data-icon="external"></button><button class="recent-session-action danger" type="button" data-session-delete="${id}" data-session-name="${name}" title="删除该会话" aria-label="删除该会话" data-icon="trash"></button></div></div>${active ? '<nav id="session-agent-nav" class="session-agent-nav" aria-label="'+escapeHtml(t("agentNav.navigation"))+'"><label class="session-agent-search"><span class="sr-only">'+escapeHtml(t("agentNav.search"))+'</span><input id="agent-search" type="search" placeholder="'+escapeHtml(t("agentNav.search"))+'" aria-controls="agent-row" autocomplete="off" /></label><div id="agent-row" class="session-agent-list"></div></nav>' : ""}</article>`;
}
