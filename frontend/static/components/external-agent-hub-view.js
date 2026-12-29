/** External Agent Hub configuration and capability-gated context inspection workbench. */

import { request as transportRequest } from "../runtime/backend-bridge.js";
import { t } from "../i18n.js";

const ADAPTERS = [
  ["codex_app_server", "Codex App Server"],
  ["claude_sdk", "Claude Agent SDK"],
  ["coze", "Coze"],
  ["opencode", "OpenCode"],
  ["workbuddy", "WorkBuddy"],
  ["custom", "Custom adapter"],
];

/** Create the host-owned view for global External Agent Hub configuration. */
export function createExternalAgentHubView(dialog, root) {
  let agents = [];
  let selectedId = "";
  let candidates = [];
  let createDraft = null;

  /** Open the dialog and refresh durable Agent definitions. */
  async function open() {
    if (!dialog.open) dialog.showModal();
    await refresh();
  }

  /** Close the host dialog without changing durable configuration. */
  function close() {
    dialog.close();
  }

  /** Reload the global Hub list and retain a valid selected item. */
  async function refresh() {
    setBusy(t("externalHub.loading"));
    try {
      const payload = await request("/api/external-agents");
      agents = Array.isArray(payload.agents) ? payload.agents : [];
      if (!agents.some((agent) => agent.id === selectedId)) selectedId = agents[0]?.id || "";
      render();
    } catch (error) {
      root.replaceChildren(message(t("externalHub.loadFailed", { message: error.message }), "error"));
    }
  }

  /** Render the list rail and either an Agent detail pane or creation form. */
  function render() {
    const layout = element("div", "external-hub-layout");
    const rail = element("aside", "external-hub-list");
    const actions = element("div", "external-hub-list-actions");
    actions.append(
      button(t("composer.add"), () => { selectedId = ""; createDraft = null; render(); }, "primary"),
      button(t("externalHub.scanLocal"), () => discoverLocalProcesses(), "secondary"),
      button("↻", () => refresh(), "icon", t("composer.refreshOrder")),
    );
    rail.append(actions);
    if (!agents.length) rail.append(message(t("externalHub.empty"), "empty"));
    for (const agent of agents) rail.append(agentCard(agent));
    const detail = element("section", "external-hub-detail");
    detail.append(selectedId ? detailView(agents.find((agent) => agent.id === selectedId)) : createView());
    layout.append(rail, detail);
    root.replaceChildren(layout);
  }

  /** Render a selectable concise definition card. */
  function agentCard(agent) {
    const active = agent.id === selectedId;
    const card = button("", () => { selectedId = agent.id; render(); }, `external-hub-agent-card${active ? " selected" : ""}`);
    const dot = element("i", `external-hub-dot ${agent.enabled ? "enabled" : "disabled"}`);
    const text = element("span");
    text.append(element("strong", "", agent.title || agent.id), element("small", "", `${adapterLabel(agent.adapter_kind)} · ${agent.enabled ? t("externalHub.status.enabled") : t("externalHub.status.disabled")}`));
    card.append(dot, text);
    return card;
  }

  /** Render the full creation form with a generated stable ID. */
  function createView() {
    const view = element("div", "external-hub-create");
    view.append(heading(t("externalHub.create.title"), t("externalHub.create.note")));
    if (candidates.length) view.append(candidateSection());
    const form = definitionForm(createDraft || defaultDefinition(), t("externalHub.create.submit"));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = readDefinition(form);
      await mutate(t("externalHub.create.failed"), async () => {
        await request("/api/external-agents", { method: "POST", body });
        selectedId = body.id;
        createDraft = null;
      });
    });
    view.append(form);
    return view;
  }

  /** Render process candidates that require a separate definition create action. */
  function candidateSection() {
    const sectionNode = section(t("externalHub.candidates.title"), t("externalHub.candidates.note"), "", "external-hub-candidates");
    const body = sectionNode.querySelector(".external-hub-section-body");
    const rows = candidates.map((candidate) => {
      const row = element("article", "external-hub-candidate");
      const copy = element("div");
      copy.append(
        element("strong", "", candidate.title || t("externalHub.candidates.unknown")),
        element("small", "", t("externalHub.candidates.meta", { pid: candidate.process_id, adapter: adapterLabel(candidate.adapter_kind) })),
        element("p", "", candidate.working_directory ? t("externalHub.candidates.workingDirectory", { path: candidate.working_directory }) : candidate.command || candidate.detail || t("externalHub.candidates.noProcessDetail")),
      );
      row.append(copy, button(t("externalHub.candidates.useForDefinition"), () => { createDraft = definitionFromCandidate(candidate); render(); }, "secondary"));
      return row;
    });
    body.replaceChildren(...rows);
    return sectionNode;
  }

  /** Perform an explicit read-only local process scan. */
  async function discoverLocalProcesses() {
    try {
      const payload = await request("/api/external-agents/discover", { method: "POST" });
      candidates = Array.isArray(payload.candidates) ? payload.candidates : [];
      selectedId = "";
      createDraft = null;
      render();
    } catch (error) {
      window.alert(t("externalHub.candidates.scanFailed", { message: error.message }));
    }
  }

  /** Render one definition editor plus inspection controls and data. */
  function detailView(agent) {
    if (!agent) return message(t("externalHub.detail.missing"), "error");
    const view = element("div", "external-hub-agent-detail");
    view.append(heading(agent.title || agent.id, `${adapterLabel(agent.adapter_kind)} · ${agent.enabled ? t("externalHub.detail.enabledNote") : t("externalHub.status.disabled")}`));
    const form = definitionForm(agent, t("connectors.save"));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = readDefinition(form);
      await mutate(t("externalHub.detail.saveFailed"), async () => request(`/api/external-agents/${encodeURIComponent(agent.id)}`, { method: "PUT", body }));
    });
    const tools = element("div", "external-hub-actions");
    tools.append(button(t("externalHub.detail.healthCheck"), () => loadHealth(agent.id, view), "secondary"), button(t("integrations.delete"), async () => {
      if (!window.confirm(t("externalHub.deleteConfirm", { name: agent.title || agent.id }))) return;
      await mutate(t("pane.deleteFailed"), async () => { await request(`/api/external-agents/${encodeURIComponent(agent.id)}`, { method: "DELETE" }); selectedId = ""; });
    }, "danger"));
    const health = element("div", "external-hub-health", t("externalHub.health.idle"));
    health.dataset.hubHealth = agent.id;
    const capabilities = section("Capabilities", t("externalHub.capabilities.note"), t("contextReader.loading"), "external-hub-capabilities");
    const sessions = section("External Sessions", t("externalHub.sessions.note"), t("contextReader.loading"), "external-hub-sessions");
    const contexts = section("External Contexts", t("externalHub.contexts.note"), t("contextReader.loading"), "external-hub-contexts");
    view.append(form, tools, health, capabilities, sessions, contexts);
    loadCapabilities(agent.id, capabilities).catch((error) => renderError(capabilities, error));
    loadSessions(agent.id, sessions).catch((error) => renderError(sessions, error));
    loadContexts(agent.id, contexts).catch((error) => renderError(contexts, error));
    return view;
  }

  /** Build a strict definition form shared by create and edit paths. */
  function definitionForm(agent, submitLabel) {
    const form = element("form", "external-hub-form");
    const identifier = field("ID", "id", "text", agent.id, t("externalHub.form.idPlaceholder"));
    identifier.input.pattern = "[a-z][a-z0-9_-]{1,63}";
    identifier.input.required = true;
    identifier.input.disabled = Boolean(agent.id);
    const title = field(t("connectors.name"), "title", "text", agent.title, t("externalHub.form.titlePlaceholder"));
    title.input.required = true;
    const adapter = element("label", "external-hub-field");
    adapter.append(element("span", "", t("externalHub.form.adapterLabel")));
    const select = element("select");
    select.name = "adapter_kind";
    for (const [value, label] of ADAPTERS) {
      const option = element("option", "", label);
      option.value = value;
      option.selected = value === agent.adapter_kind;
      select.append(option);
    }
    adapter.append(select);
    const endpoint = field("Endpoint", "endpoint", "text", agent.endpoint, t("externalHub.form.endpointPlaceholder"));
    const connector = field(t("externalHub.form.connectorLabel"), "connector_id", "text", agent.connector_id, t("externalHub.form.connectorPlaceholder"));
    const description = element("label", "external-hub-field full");
    description.append(element("span", "", t("pane.slashHelpColumnDescription")));
    const textarea = element("textarea");
    textarea.name = "description";
    textarea.rows = 3;
    textarea.value = agent.description || "";
    description.append(textarea);
    const enabled = element("label", "external-hub-enabled");
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.name = "enabled";
    checkbox.checked = agent.enabled !== false;
    enabled.append(checkbox, element("span", "", t("externalHub.form.enabledLabel")));
    const grid = element("div", "external-hub-fields");
    grid.append(identifier.label, title.label, adapter, endpoint.label, connector.label, description, enabled);
    const submit = button(submitLabel, () => {}, "primary");
    submit.type = "submit";
    form.append(grid, submit);
    return form;
  }

  /** Read a complete form body that matches the strict Hub API payload. */
  function readDefinition(form) {
    const get = (name) => form.elements.namedItem(name);
    return {
      id: get("id").value.trim(), title: get("title").value.trim(), adapter_kind: get("adapter_kind").value,
      endpoint: get("endpoint").value.trim(), connector_id: get("connector_id").value.trim(),
      enabled: get("enabled").checked, description: get("description").value.trim(),
    };
  }

  /** Execute a mutation, preserve domain errors, then refresh durable state. */
  async function mutate(prefix, operation) {
    try {
      await operation();
      await refresh();
    } catch (error) {
      window.alert(t("externalHub.format.pair", { label: prefix, value: error.message }));
    }
  }

  /** Render a health result after a deliberate non-executing probe. */
  async function loadHealth(agentId, view) {
    const target = view.querySelector(`[data-hub-health="${CSS.escape(agentId)}"]`);
    target.textContent = t("externalHub.health.checking");
    try {
      const payload = await request(`/api/external-agents/${encodeURIComponent(agentId)}/health`, { method: "POST" });
      const health = payload.health || {};
      target.className = `external-hub-health ${health.status || "unknown"}`;
      target.textContent = `${health.status || "unknown"} · ${health.message || t("externalHub.health.noDetail")}`;
    } catch (error) {
      target.className = "external-hub-health unavailable";
      target.textContent = t("externalHub.health.failed", { message: error.message });
    }
  }

  /** Populate capability declarations without issuing an external run. */
  async function loadCapabilities(agentId, container) {
    const payload = await request(`/api/external-agents/${encodeURIComponent(agentId)}/capabilities`);
    const body = container.querySelector(".external-hub-section-body");
    const values = Array.isArray(payload.capabilities) ? payload.capabilities : [];
    const rows = values.length
      ? values.map((item) => element("p", "external-hub-row", `${item.title || item.id} · ${item.invocation_mode} — ${item.description || ""}`))
      : [message(t("externalHub.capabilities.empty"), "empty")];
    body.replaceChildren(...rows);
  }

  /** Populate external session summaries without importing them into Angelus. */
  async function loadSessions(agentId, container) {
    const payload = await request(`/api/external-agents/${encodeURIComponent(agentId)}/sessions?limit=50`);
    const body = container.querySelector(".external-hub-section-body");
    const values = Array.isArray(payload.sessions) ? payload.sessions : [];
    const rows = values.length
      ? values.map((item) => element("p", "external-hub-row", `${item.title || item.external_id} · ${item.status || "—"} · ${item.external_id}`))
      : [message(t("externalHub.sessions.empty"), "empty")];
    body.replaceChildren(...rows);
  }

  /** Populate readable external contexts and render an explicit package preview action. */
  async function loadContexts(agentId, container) {
    const payload = await request(`/api/external-agents/${encodeURIComponent(agentId)}/contexts?limit=50`);
    const body = container.querySelector(".external-hub-section-body");
    const values = Array.isArray(payload.contexts) ? payload.contexts : [];
    const rows = values.length ? values.map((item) => {
      const row = element("div", "external-hub-row external-hub-context-row");
      row.append(
        element("span", "", `${item.title || item.external_id} · ${t("dialogs.messageCount", { count: item.message_count ?? "?" })}`),
        button(t("externalHub.contexts.preview"), () => previewContext(agentId, item.external_id, container), "secondary"),
      );
      return row;
    }) : [message(t("externalHub.contexts.empty"), "empty")];
    body.replaceChildren(...rows);
  }

  /** Read one explicitly selected context and show its redacted portable envelope. */
  async function previewContext(agentId, contextId, container) {
    try {
      const payload = await request(`/api/external-agents/${encodeURIComponent(agentId)}/contexts/${encodeURIComponent(contextId)}`);
      const packageValue = payload.package || {};
      const preview = element("pre", "external-hub-context-preview", JSON.stringify(packageValue, null, 2));
      const body = container.querySelector(".external-hub-section-body");
      body.append(preview);
    } catch (error) {
      window.alert(t("externalHub.contexts.readFailed", { message: error.message }));
    }
  }

  return { open, close, refresh };
}

async function request(path, options = {}) {
  const init = { ...options };
  if (options.body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body);
  }
  const response = await transportRequest(path, init);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
  return payload;
}
function element(tag, className = "", text = "") { const node = document.createElement(tag); node.className = className; if (text) node.textContent = text; return node; }
function button(text, handler, className = "", title = "") { const node = element("button", `external-hub-button ${className}`, text); node.type = "button"; if (title) node.title = title; node.addEventListener("click", handler); return node; }
function message(text, className) { return element("p", `external-hub-message ${className}`, text); }
function heading(title, note) { const node = element("header", "external-hub-detail-heading"); node.append(element("h3", "", title), element("p", "", note)); return node; }
function section(title, note, loading, className) { const node = element("section", `external-hub-section ${className}`); node.append(heading(title, note), element("div", "external-hub-section-body", loading)); return node; }
function field(label, name, type, current, placeholder) { const input = element("input"); input.name = name; input.type = type; input.value = current || ""; input.placeholder = placeholder; const labelNode = element("label", "external-hub-field"); labelNode.append(element("span", "", label), input); return { label: labelNode, input }; }
function adapterLabel(kind) { return ADAPTERS.find(([id]) => id === kind)?.[1] || kind || t("externalHub.unknownAdapter"); }
function defaultDefinition() { return { id: "", title: "", adapter_kind: "codex_app_server", endpoint: "stdio://", connector_id: "", enabled: true, description: "" }; }
function definitionFromCandidate(candidate) { return { id: `${String(candidate.adapter_kind || "agent").replace(/[^a-z0-9_-]/g, "-")}-${candidate.process_id}`, title: candidate.title || "Detected external Agent", adapter_kind: candidate.adapter_kind || "custom", endpoint: candidate.endpoint || "", connector_id: "", enabled: true, description: `${candidate.detail || "Detected local process."}${candidate.working_directory ? ` Working directory: ${candidate.working_directory}` : ""}`.slice(0, 2000) }; }
function setBusy(text) { const root = document.getElementById("external-agent-hub-root"); root.replaceChildren(message(text, "loading")); }
function renderError(container, error) { const body = container.querySelector(".external-hub-section-body"); body.replaceChildren(message(t("externalHub.section.readFailed", { message: error.message }), "error")); }
