import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js";

export function renderConnectorSelect(select, connectors, selectedId) {
  select.innerHTML = `<option value="">${escapeHtml(t("composer.unsaved"))}</option>${connectors
    .map((connector) => `<option value="${escapeHtml(connector.id)}">${escapeHtml(connector.name)}</option>`)
    .join("")}`;
  select.value = selectedId;
}
