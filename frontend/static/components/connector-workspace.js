/** Saved connectors, editor draft and session binding are independent states. */
import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js";

export function createConnectorWorkspace({ elements: el, readState, readTemporary,
  onSave, onRemove, onUse, onTest, onDraftChange, confirmLeave, confirmDelete }) {
  // null is a new saved connector; "" is the session's temporary connection.
  let editorId;
  let baseline = "";
  let busy = false;
  let feedback = "";
  let feedbackKind = "";
  let testTicket = 0;
  let testedFingerprint = "";
  const fields = {name:el.name,provider:el.provider,model:el.model,api_url:el.apiUrl,api_key:el.apiKey};
  const draft = () => Object.fromEntries(Object.entries(fields).map(([key,field]) => [key, key === "api_key" ? field.value : field.value.trim()]));
  const dirty = () => baseline !== JSON.stringify(draft());
  const saved = () => readState().connectors.find(row => row.id === editorId);

  function paintEditor() {
    const row = saved();
    Object.values(fields).forEach(field => { field.disabled = busy; });
    el.title.textContent = editorId === null ? t("connectors.newTitle") : row?.name || t("composer.temporary");
    el.subtitle.textContent = `${draft().provider} · ${draft().model || t("connectors.noModel")}`;
    el.status.textContent = dirty() ? t("connectors.dirty") : editorId === null ? t("connectors.notSaved") : t("connectors.saved");
    el.status.dataset.dirty = String(dirty());
    el.save.textContent = t(editorId && editorId !== null ? "connectors.save" : "connectors.saveNew");
    el.save.disabled = busy || !draft().name || (!!editorId && !dirty());
    el.remove.hidden = !editorId;
    el.remove.disabled = busy;
    el.warning.hidden = !editorId;
    el.keyStatus.textContent = el.apiKey.value ? t("connectors.keyDraft") : row?.has_api_key ? t("connectors.keySaved") : t("connectors.keyEmpty");
    el.apiKey.placeholder = t(row?.has_api_key ? "connectors.keyPlaceholder" : "connectors.keyEnter");
    el.test.disabled = busy || !draft().model;
    el.test.textContent = t(busy && feedbackKind === "testing" ? "connectors.testing" : "connectors.test");
    const active = readState().activeId;
    const current = !!editorId && editorId === active;
    el.use.disabled = busy || !editorId || !draft().model || (!!editorId && dirty()) || (current && !dirty());
    el.use.textContent = t(current && !dirty() ? "connectors.inUse" : "connectors.use");
    el.binding.textContent = t(!editorId ? "connectors.saveFirst" : editorId && dirty() ? "connectors.saveBeforeUse" : "connectors.useHint");
    el.feedback.textContent = feedback;
    el.feedback.dataset.state = feedbackKind;
  }
  function paintList() {
    const state = readState();
    const query = el.search.value.trim().toLowerCase();
    const rows = [{id:"",name:t("composer.temporary"),provider:"",model:""},...state.connectors];
    el.list.innerHTML = rows.filter(row => `${row.name} ${row.provider} ${row.model}`.toLowerCase().includes(query)).map(row =>
      `<button type="button" class="connector-card${row.id === editorId ? " selected" : ""}" data-edit-connector="${escapeHtml(row.id)}" aria-pressed="${row.id === editorId}"><strong>${escapeHtml(row.name)}</strong><small>${escapeHtml(row.id ? `${row.provider} · ${row.model || t("connectors.noModel")}` : t("connectors.temporaryHint"))}</small>${row.id && row.id === state.activeId ? `<span class="connector-current">${t("connectors.inUse")}</span>` : ""}</button>`
    ).join("") || `<p class="empty">${t("connectors.noMatches")}</p>`;
  }
  function fill(id) {
    editorId = id;
    const row = saved();
    const values = id === "" ? readTemporary() : row || {name:"",provider:"openai",model:"",api_url:"",api_key:""};
    for (const [key,field] of Object.entries(fields)) field.value = values[key] || (key === "provider" ? "openai" : "");
    if (id === "") el.name.value = t("composer.temporary");
    el.modelsUrl.value = "";
    baseline = JSON.stringify(draft());
    feedback = ""; feedbackKind = "";
    testTicket += 1;
    onDraftChange();
    paintList();paintEditor();
  }
  function refresh() {
    if (editorId === undefined && readState().loading) return;
    if (editorId === undefined) fill(readState().activeId || readState().connectors[0]?.id || "");
    else { paintList();paintEditor(); }
  }
  async function save() {
    if (busy) return false;
    busy = true;paintEditor();
    try {
      const row = await onSave(editorId || null, draft());
      fill(row.id);
      feedback = t("connectors.savedFeedback");feedbackKind = "success";
      return true;
    } catch(error) { feedback = error.message;feedbackKind = "failed";return false; }
    finally { busy = false;refresh(); }
  }
  async function canLeave() {
    if (busy) return false;
    if (!dirty()) return true;
    const choice = await confirmLeave();
    if (choice === "save") return save();
    if (choice === "discard") { fill(editorId);return true; }
    return false;
  }
  async function choose(id) { if (id !== editorId && await canLeave()) fill(id); }
  async function newDraft() { if (await canLeave()) { fill(null);el.name.focus(); } }
  function markDirty() {
    // Completed test results describe one immutable draft only.
    if (testedFingerprint && testedFingerprint !== JSON.stringify(draft())) { feedback="";feedbackKind="";testedFingerprint=""; }
    paintEditor();
  }
  async function test() {
    if (busy || !draft().model) return;
    const ticket = ++testTicket;
    const snapshot = JSON.stringify(draft());
    busy = true;feedback=t("connectors.testing");feedbackKind="testing";paintEditor();
    try {
      await onTest({connector_id:editorId || null,...draft()});
      if (ticket === testTicket && snapshot === JSON.stringify(draft())) { feedback=t("connectors.testPassed");feedbackKind="success";testedFingerprint=snapshot; }
    } catch(error) {
      if (ticket === testTicket && snapshot === JSON.stringify(draft())) { feedback=error.message;feedbackKind="failed";testedFingerprint=snapshot; }
    } finally {
      if (snapshot !== JSON.stringify(draft())) {feedback="";feedbackKind="";}
      busy=false;paintEditor();
    }
  }
  async function use() {
    if (el.use.disabled) return;
    busy=true;paintEditor();
    try { await onUse(editorId, draft());feedback=t("connectors.applied");feedbackKind="success"; }
    catch(error) { feedback=error.message;feedbackKind="failed"; }
    finally {busy=false;refresh();}
  }
  async function remove() {
    if (!editorId || busy || !await confirmDelete(saved()?.name || "")) return;
    busy=true;paintEditor();
    try {await onRemove(editorId);fill(readState().activeId || readState().connectors[0]?.id || "");}
    catch(error){feedback=error.message;feedbackKind="failed";}
    finally {busy=false;refresh();}
  }
  el.list.addEventListener("click", event => {const button=event.target.closest("[data-edit-connector]");if(button) choose(button.dataset.editConnector);});
  el.search.addEventListener("input",paintList);
  Object.values(fields).forEach(field => field.addEventListener("input",markDirty));
  el.provider.addEventListener("change",markDirty);
  el.save.addEventListener("click",save);el.use.addEventListener("click",use);
  el.test.addEventListener("click",test);el.remove.addEventListener("click",remove);
  return {refresh,choose,newDraft,save,remove,canLeave,markDirty,
    discoveryDraft:()=>({connector_id:editorId || null,provider:el.provider.value,api_url:el.apiUrl.value.trim(),api_key:el.apiKey.value,models_url:el.modelsUrl.value.trim()})};
}
