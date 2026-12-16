import { t } from "../i18n.js";
import { listSessions } from "../runtime/session-api.js";
import { renderSessionList } from "../components/session-list.js?v=session-agents-2";

/** Coordinate Session identity and list actions without owning page markup. */
export function createSessionController({
  getSessionId,
  setSessionId,
  setAvailableSessions,
  getProfileWorkspaceId,
  setProfileWorkspaceId,
  setStoredSessionId,
  setImageSession,
  renderMemorySessionPicker,
  getElements,
  hydrateIcons,
  onListRendered = () => {},
  onSelect,
  onOpen,
  onDelete,
}) {
  async function load(selected = getSessionId()) {
    const { sessions } = await listSessions();
    setAvailableSessions(sessions);
    const { select, recent } = getElements();

    if (!sessions.length) {
      setSessionId(null);
      setStoredSessionId(null);
      select.innerHTML = `<option value="" data-i18n="session.noSessions">${t("session.noSessions")}</option>`;
      select.disabled = true;
      recent.innerHTML = `<p class="empty" data-i18n="session.none">${t("session.none")}</p>`;
      setImageSession(null);
      onListRendered();
      renderMemorySessionPicker();
      return { sessions, selectedId: null };
    }

    const selectedId = sessions.some((item) => item.id === selected)
      ? selected
      : sessions[0].id;
    setSessionId(selectedId);
    if (!getProfileWorkspaceId()) setProfileWorkspaceId(selectedId);
    setStoredSessionId(selectedId);
    setImageSession(selectedId);
    renderSessionList({
      select,
      recent,
      sessions,
      selectedId,
      hydrateIcons,
      onSelect,
      onOpen,
      onDelete,
    });
    onListRendered();
    renderMemorySessionPicker();
    return { sessions, selectedId };
  }

  return { load };
}
