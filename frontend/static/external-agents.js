/** Read-only external-history importer for independent Angelus workspaces. */
import { request as transportRequest } from "./runtime/backend-bridge.js";
import { applyTranslations, initI18n, onLocaleChange, t } from "./i18n.js";

const state = { providers: [], selectedProvider: null, sessions: [], candidate: null };
const $ = (id) => document.getElementById(id);

/** Request JSON and expose only the server's browser-safe error detail. */
async function request(path, options = {}) { const response = await transportRequest(path, options); const payload = await response.json().catch(() => ({})); if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`); return payload; }
/** Update the live status without interpreting external source material as HTML. */
function feedback(message = "", kind = "") { const node = $("hub-feedback"); node.textContent = message; node.dataset.kind = kind; }
/** Make a text-only button with one fixed local action. */
function button(label, handler, disabled = false) { const node = document.createElement("button"); node.type = "button"; node.textContent = label; node.disabled = disabled; node.addEventListener("click", handler); return node; }
/** Render source cards according to their actual direct-import capability. */
function renderProviders() {
  const root = $("provider-list"); root.replaceChildren();
  for (const provider of state.providers) {
    const card = document.createElement("button"); card.type = "button"; card.className = "external-provider-card"; card.classList.toggle("selected", provider.id === state.selectedProvider?.id);
    const direct = (provider.capabilities || []).includes("import_history");
    card.append(Object.assign(document.createElement("strong"), { textContent: provider.label }), Object.assign(document.createElement("small"), { textContent: provider.runtime_available ? t("externalHub.providers.readable") : t("externalHub.providers.unavailable") }), Object.assign(document.createElement("span"), { textContent: direct ? t("externalHub.providers.direct") : t("externalHub.providers.transcriptOnly") }));
    card.addEventListener("click", () => selectProvider(provider.id)); root.append(card);
  }
  if (!state.providers.length) root.textContent = t("externalHub.providers.empty");
}
/** Load metadata only; discovery and transcript reading remain explicit actions. */
async function loadProviders() { state.providers = (await request("/api/external-agents/providers")).providers || []; renderProviders(); }
/** Probe local providers and focus the first usable source. */
async function autoDetectProviders() { const result = await request("/api/external-agents/providers/auto-detect", { method: "POST" }); await loadProviders(); const found = (result.providers || []).find((item) => item.available); if (found) selectProvider(found.id); feedback(found ? t("externalHub.providers.detected") : t("externalHub.providers.noneDetected"), found ? "success" : "warning"); }
/** Select one provider and reset any old discovery result. */
function selectProvider(providerId) {
  state.selectedProvider = state.providers.find((item) => item.id === providerId) || null; state.sessions = []; renderProviders(); const provider = state.selectedProvider; $("source-detail").hidden = !provider; if (provider) paintSourceDetail(provider);
}
/** Repaint provider-owned copy after a locale change without discarding discovery state. */
function paintSourceDetail(provider) {
  const direct = (provider.capabilities || []).includes("import_history"); $("source-title").textContent = t("externalHub.source.title", { provider: provider.label }); $("source-help").textContent = direct ? t("externalHub.source.directHelp") : t("externalHub.source.fileOnlyHelp"); $("discover-sessions").disabled = !direct; if (state.sessions.length) renderSessions(); else $("external-session-list").textContent = direct ? t("externalHub.source.readHint") : t("externalHub.source.directUnavailable");
}
/** Discover only sessions exposed by the provider's read-only interface. */
async function discoverSessions() { const provider = state.selectedProvider; if (!provider) return; state.sessions = (await request(`/api/external-agents/providers/${encodeURIComponent(provider.id)}/sessions`)).sessions || []; renderSessions(); feedback(t("externalHub.sessions.found", { count: state.sessions.length }), "success"); }
/** Offer one explicit import action per source session—no control lease UI. */
function renderSessions() { const root = $("external-session-list"); root.replaceChildren(); for (const session of state.sessions) { const row = document.createElement("article"); row.className = "external-session-row"; const copy = document.createElement("div"); copy.append(Object.assign(document.createElement("strong"), { textContent: session.title || session.id }), Object.assign(document.createElement("small"), { textContent: `${session.status || "unknown"} · ${session.project_path || t("externalHub.sessions.noProject")}` })); row.append(copy, button(t("externalHub.sessions.importAction"), () => reviewDiscoveredSession(session))); root.append(row); } if (!state.sessions.length) root.textContent = t("externalHub.sessions.noneImportable"); }
/** Prepare a direct session import; the source is converted server-side at commit. */
function reviewDiscoveredSession(session) { state.candidate = { kind: "discovered", provider: state.selectedProvider.id, session }; $("review-summary").textContent = t("externalHub.review.discoveredSummary", { provider: state.selectedProvider.label, name: session.title || session.id }); $("import-name").value = `${session.title || state.selectedProvider.label} · import`; $("import-project-path").value = session.project_path || ""; renderReport({ preserved: [t("externalHub.report.preservedHistory"), t("externalHub.report.preservedSource")], degraded: [t("externalHub.report.degradedToolCalls")] }); $("import-review").hidden = false; $("import-review").scrollIntoView({ behavior: "smooth", block: "start" }); }
/** Read a JSON array/object or JSONL transcript without uploading it before preview. */
async function readTranscriptFile() { const file = $("transcript-file").files?.[0]; if (!file) throw new Error(t("externalHub.error.selectTranscript")); const text = await file.text(); try { return JSON.parse(text); } catch (_) { return { events: text.split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line)) }; } }
/** Preview canonicalization before a file import can create any persistent workspace. */
async function previewFileImport() { const provider = state.selectedProvider; if (!provider) throw new Error(t("externalHub.error.selectProvider")); const transcript = await readTranscriptFile(); const preview = await request("/api/external-agents/import/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ provider: provider.id, transcript }) }); state.candidate = { kind: "file", provider: provider.id, transcript }; $("review-summary").textContent = t("externalHub.review.fileSummary", { count: preview.event_count || 0 }); $("import-name").value = `${provider.label} transcript · import`; $("import-project-path").value = ""; renderReport(preview.conversion_report || {}); $("import-review").hidden = false; }
/** Render only generated conversion metadata as text. */
function renderReport(report) { const root = $("conversion-report"); root.replaceChildren(); for (const [label, values] of [[t("externalHub.report.preserved"), report.preserved], [t("externalHub.report.degraded"), report.degraded], [t("dialogs.statOmitted"), report.omitted]]) { if (Array.isArray(values) && values.length) { const item = document.createElement("p"); item.textContent = t("externalHub.format.pair", { label, value: values.join(t("externalHub.format.list")) }); root.append(item); } } }
/** Commit an import and ask the parent workbench to open the new session. */
async function commitImport() { const candidate = state.candidate; if (!candidate) throw new Error(t("externalHub.error.needCandidate")); const name = $("import-name").value.trim(); const project_path = $("import-project-path").value.trim(); if (!project_path) throw new Error(t("externalHub.error.needProjectDirectory")); const options = { method: "POST", headers: { "Content-Type": "application/json" } }; let imported; if (candidate.kind === "discovered") { options.body = JSON.stringify({ name, project_path }); imported = await request(`/api/external-agents/providers/${encodeURIComponent(candidate.provider)}/sessions/${encodeURIComponent(candidate.session.id)}/import`, options); } else { options.body = JSON.stringify({ provider: candidate.provider, transcript: candidate.transcript, name, project_path }); imported = await request("/api/external-agents/import", options); } feedback(t("externalHub.import.created"), "success"); window.parent.postMessage({ type: "angelus:imported-session", sessionId: imported.id }, window.location.origin); }
/** Open the host directory picker and keep the chosen project in the import review. */
async function chooseImportDirectory() { const control = $("choose-import-directory"); control.disabled = true; feedback(t("sidebarEditor.choosingDirectory")); try { const result = await request("/api/workspace-directory/pick", { method: "POST" }); const path = result.cancelled ? "" : String(result.path || ""); if (path) { $("import-project-path").value = path; feedback(t("externalHub.import.directoryChosen"), "success"); } } finally { control.disabled = false; } }
$("refresh-providers").addEventListener("click", () => loadProviders().catch((error) => feedback(error.message, "error")));
$("auto-detect-providers").addEventListener("click", () => autoDetectProviders().catch((error) => feedback(error.message, "error")));
$("discover-sessions").addEventListener("click", () => discoverSessions().catch((error) => feedback(error.message, "error")));
$("preview-file-import").addEventListener("click", () => previewFileImport().catch((error) => feedback(error.message, "error")));
$("choose-import-directory").addEventListener("click", () => chooseImportDirectory().catch((error) => feedback(t("externalHub.error.directoryPickFailed", { message: error.message }), "error")));
$("commit-import").addEventListener("click", () => commitImport().catch((error) => feedback(error.message, "error")));
$("cancel-import").addEventListener("click", () => { state.candidate = null; $("import-review").hidden = true; });
onLocaleChange(() => { applyTranslations(); renderProviders(); if (state.selectedProvider) paintSourceDetail(state.selectedProvider); });
/** Resolve locale messages before the first render so data-i18n markup resolves. */
async function boot() {
  await initI18n();
  applyTranslations();
  await loadProviders().catch((error) => feedback(t("externalHub.error.providersLoadFailed", { message: error.message }), "error"));
}
boot().catch((error) => feedback(t("externalHub.error.providersLoadFailed", { message: error.message }), "error"));
