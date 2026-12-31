import { t } from "../i18n.js";
import {
  createConnector as createConnectorRequest,
  deleteConnector as deleteConnectorRequest,
  listConnectors,
  updateConnector as updateConnectorRequest,
} from "../runtime/connector-api.js";
import { renderConnectorSelect } from "../components/connector-select.js";

export function createConnectorController({
  getSelectedId,
  setSelectedId,
  setChoices,
  getSelect,
  buildPayload,
  applyConnector,
  clearConnectorFields,
  savePreference,
  refreshComposer,
  renderSelect = renderConnectorSelect,
}) {
  let fallbackTicket = 0;
  const loadTickets = new WeakMap();
  function nextTicket(context) {
    if (context && typeof context === "object") {
      const next = (loadTickets.get(context) || 0) + 1;
      loadTickets.set(context, next);
      return next;
    }
    return ++fallbackTicket;
  }
  function currentTicket(context) {
    return context && typeof context === "object" ? (loadTickets.get(context) || 0) : fallbackTicket;
  }
  async function load(selected = getSelectedId(), context = null) {
    const ticket = nextTicket(context);
    const { connectors } = await listConnectors();
    if (ticket !== currentTicket(context)) return;
    setChoices(connectors);
    const selectedId = connectors.find((item) => item.id === selected)?.id || "";
    setSelectedId(selectedId, context);
    renderSelect(connectors, selectedId, context);
    const connector = connectors.find((item) => item.id === selectedId);
    if (connector) applyConnector(connector, context);
    else clearConnectorFields(context);
    refreshComposer(context);
    return { connectors, selectedId, connector };
  }

  async function create(name, context = null) {
    const connector = await createConnectorRequest(buildPayload(name));
    await load(connector.id, context);
    await savePreference(connector.id, context);
    return connector;
  }

  async function save(context = null) {
    const id = getSelectedId(context);
    if (!id) return null;
    const name = getSelect()?.selectedOptions?.[0]?.text || t("connectors.current");
    await updateConnectorRequest(id, buildPayload(name));
    await load(id, context);
    await savePreference(id, context);
    return id;
  }

  async function remove(context = null) {
    const id = getSelectedId(context);
    if (!id) return;
    await deleteConnectorRequest(id);
    setSelectedId("", context);
    await savePreference("", context);
    await load(undefined, context);
  }

  return { load, create, save, remove };
}
