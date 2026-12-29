import { request } from "../runtime/backend-bridge.js";
import { escapeHtml } from "./dom.js";
import { renderMarkdownInto } from "./markdown-renderer.js";
import { t } from "../i18n.js";

async function jsonRequest(url, options = {}) {
 const response = await request(url, options);
 const payload = await response.json().catch(() => ({}));
 if (!response.ok) { const error = new Error(typeof payload?.detail === "string" ? payload.detail : `${response.status} ${response.statusText}`); error.status = response.status; throw error; }
 return payload;
}
const draft = (scope) => ({ note_id: "", scope, title: "", content: "", tags: [], status: "active", revision:0 });
const formatDate = (value) => { const date = new Date(Number(value ||0) *1000); return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString(undefined, { month: "short", day: "numeric" }); };

/** Agent/Session/Global note browser. Editing is deliberately handled by a modal. */
export function createNotesView(root) {
 if (!root) return { setSession() {}, setAgent() {}, setScope() {}, refresh() {} };
 let agent="", navAgent="", generation=0, pins=[];
 let sessionId = ""; let scope = "session"; let query = ""; let notes = []; let selected = null; let loading = false;
 let editorTarget = null; let pendingListRefresh = false;
 const dialog = document.getElementById("notes-edit-dialog");
 const form = document.getElementById("notes-edit-form"); const title = document.getElementById("notes-edit-title-input"); const editor = document.getElementById("notes-edit-content"); const tags = document.getElementById("notes-edit-tags"); const preview = document.querySelector("[data-notes-pane=preview]"); const feedback = document.getElementById("notes-edit-feedback"); const count = document.getElementById("notes-edit-count");
 root.innerHTML = `<div class="notes-heading inspector-heading"><div><h3>${t("inspector.notes")}</h3></div><button type="button" class="notes-new inspector-action" title="${t("notes.new")}">${t("notes.newButton")}</button></div><div class="notes-toolbar"><div class="notes-scope-tabs" role="tablist" aria-label="${t("notes.scopeTabs")}"><button type="button" class="notes-scope-tab active" data-scope="session" role="tab" aria-selected="true">${t("notes.scopeSession")}</button><button type="button" class="notes-scope-tab" data-scope="project" role="tab" aria-selected="false">${t("notes.scopeProject")}</button><button type="button" class="notes-scope-tab" data-scope="agent" role="tab" aria-selected="false">${t("notes.scopeAgent")}</button><button type="button" class="notes-scope-tab" data-scope="global" role="tab" aria-selected="false">${t("notes.scopeGlobal")}</button></div><label class="notes-search-wrap"><span aria-hidden="true">⌕</span><input class="notes-search" type="search" placeholder="${t("notes.searchPlaceholder")}" aria-label="${t("notes.searchLabel")}" /></label></div><div class="notes-list-wrap"><div class="notes-list" role="list"></div></div><p class="notes-error" role="alert" hidden></p>`;
 const owner=document.createElement("select");owner.setAttribute("aria-label",t("notes.ownerAgentLabel"));owner.id="notes-current-agent";
 const ownerLabel=document.createElement("label");ownerLabel.className="notes-agent-owner";
 const ownerCaption=document.createElement("span");ownerCaption.textContent=t("notes.currentAgent");ownerLabel.append(ownerCaption,owner);
 root.querySelector(".notes-toolbar").prepend(ownerLabel);
 const indexStatus=document.createElement("p");indexStatus.className="notes-index-status";root.querySelector(".notes-toolbar").after(indexStatus);
 owner.onchange=()=>{agent=owner.value==="all"?"":owner.value;selected=null;closeEditor();load();};
 const pinButton=document.createElement("button");pinButton.id="notes-pin";pinButton.className="notes-pin";pinButton.type="button";pinButton.textContent=t("notes.pin");document.querySelector(".notes-footer").insertBefore(pinButton,document.getElementById("notes-edit-save"));
 const pinHint=document.createElement("p");pinHint.id="notes-pin-hint";pinHint.className="notes-pin-hint";pinHint.setAttribute("role","status");
 document.querySelector(".notes-footer").before(pinHint);pinButton.setAttribute("aria-describedby",pinHint.id);
 const urlFor = (targetSessionId, suffix = "") => `/api/sessions/${encodeURIComponent(targetSessionId)}/notes${suffix}`;
 const url = (suffix = "") => urlFor(sessionId, suffix);
 function editorTargetAgent() { return editorTarget ? editorTarget.agent : agent; }
 function updatePinState(){
 const reasons=[];
 if(!editorTargetAgent())reasons.push(t("notes.pinNeedsAgent"));
 if(!selected?.note_id)reasons.push(t("notes.pinNeedsSaved"));
 const reason=reasons.join(t("notes.pinReasonSeparator"));
 pinButton.disabled=!!reason;pinHint.textContent=reason;pinHint.hidden=!reason;
 pinButton.title=reason||(pinButton.dataset.pinned==="true"?t("notes.unpinHint"):t("notes.pinHint"));
 }
 pinButton.onclick=async()=>{
 const target=editorTarget;
 if(!target||!selected?.note_id||!target.agent)return;
 try{
 await jsonRequest(urlFor(target.sessionId,`/${selected.scope}/${selected.note_id}/pin?agent=${encodeURIComponent(target.agent)}&pinned=${pinButton.dataset.pinned!=="true"}`),{method:"POST"});
 feedback.textContent=t("notes.pinUpdated");
 if(sessionId===target.sessionId&&agent===target.agent&&scope===selected.scope)await load();
 else pendingListRefresh=true;
 }catch(err){feedback.textContent=err.message;}
 };
 const list = root.querySelector(".notes-list"); const error = root.querySelector(".notes-error");
 const setError = (message = "") => { error.textContent = message; error.hidden = !message; };
 const updateCount = () => { count.textContent = t("notes.charCount", { count: editor.value.length.toLocaleString() }); };
 const syncScopeTabs=()=>{root.querySelectorAll(".notes-scope-tab").forEach((tab)=>{const active=tab.dataset.scope===scope;tab.classList.toggle("active",active);tab.setAttribute("aria-selected",String(active));});};
 const pinnedAgentsOf = (note) => Array.isArray(note?.pinned_agents) ? note.pinned_agents.map((value) => String(value)).filter(Boolean) : [];
 function pinBadge(note) {
 const targets = pinnedAgentsOf(note);
 if (!targets.length) return "";
 const label = targets.join(t("notes.pinAgentSeparator"));
 const current = Boolean(agent && targets.includes(agent));
 const text = current ? (targets.length ===1 ? t("notes.pinCurrent") : t("notes.pinCurrentCount",{count:targets.length})) : (targets.length ===1 ? t("notes.pinTarget",{agent:targets[0]}) : t("notes.pinTargetCount",{count:targets.length}));
 const tone = current ? "is-current" : "is-target";
 return `<span class="notes-item-pin ${tone}" title="${escapeHtml(t("notes.pinTargetTitle",{label}))}" aria-label="${escapeHtml(t("notes.pinTargetTitle",{label}))}"><span class="notes-item-pin-icon" aria-hidden="true">📌</span><span class="notes-item-pin-label">${escapeHtml(text)}</span></span>`;
 }
 function renderList() {
 root.querySelector(".notes-new").disabled=scope==="agent"&&!agent;
 if(scope==="agent"&&!agent){list.textContent=t("notes.agentRequired");return;}
 if (!sessionId) { list.innerHTML = `<div class="notes-empty"><strong>${t("integrations.noSession")}</strong><small>${t("notes.noSessionHint")}</small></div>`; return; }
 if (!notes.length) { list.innerHTML = `<div class="notes-empty"><strong>${query ? t("notes.emptySearch") : t("notes.empty")}</strong><small>${query ? t("notes.emptySearchHint") : t("notes.emptyHint")}</small></div>`; return; }
 list.innerHTML = notes.map((note) => {
 const pin = pinBadge(note);
 const tags = note.tags?.length ? `<span class="notes-item-tags">${note.tags.slice(0,3).map((tag) => `<em>${escapeHtml(tag)}</em>`).join("")}</span>` : "";
 const meta = pin || tags ? `<span class="notes-item-meta">${pin}${tags}</span>` : "";
 return `<button type="button" class="notes-item ${selected?.note_id === note.note_id ? "selected" : ""}" data-note-id="${escapeHtml(note.note_id)}" role="listitem"><span class="notes-item-top"><strong>${escapeHtml(note.title)}</strong><time>${escapeHtml(formatDate(note.updated_at))}</time></span><span class="notes-item-preview">${escapeHtml(note.content.slice(0,120))}</span>${meta}</button>`;
 }).join("");
 list.querySelectorAll("[data-note-id]").forEach((button) => button.addEventListener("click", () => openEditor(notes.find((note) => note.note_id === button.dataset.noteId))));
 }
 function updatePreview() { if (!preview) return; const heading = title.value.trim() ? `# ${title.value.trim()}\n\n` : ""; renderMarkdownInto(preview, `${heading}${editor.value || `_${t("notes.previewEmpty")}_`}`); }
 function openEditor(note = draft(scope)) {
 editorTarget = { sessionId, agent, scope: note.scope || scope };
 selected = note; title.value = note.title; editor.value = note.content; tags.value = note.tags.join(", "); pinButton.dataset.pinned=String(pins.some(pin=>pin[0]===note.scope&&pin[1]===note.note_id));pinButton.textContent=pinButton.dataset.pinned==="true"?t("notes.unpin"):t("notes.pin");updatePinState(); feedback.textContent = `${note.scope} · ${editorTarget.agent||t("notes.agentUnset")} · ` + (note.note_id ? t("notes.version",{revision:note.revision}) : t("notes.new")); updateCount(); updatePreview(); root.ownerDocument.querySelectorAll("[data-notes-tab]").forEach((item) => { const active = item.dataset.notesTab === "write"; item.classList.toggle("active", active); item.setAttribute("aria-selected", String(active)); }); root.ownerDocument.querySelectorAll("[data-notes-pane]").forEach((pane) => { pane.hidden = pane.dataset.notesPane !== "write"; pane.classList.toggle("active", pane.dataset.notesPane === "write"); }); dialog?.showModal(); setTimeout(() => title.focus(),0); renderList();
 }
 function finishDialogClosed() {
 editorTarget = null;
 if (pendingListRefresh) { pendingListRefresh = false; owners(); load(); }
 }
 function closeEditor() {
 if (dialog?.open) dialog.close();
 finishDialogClosed();
 }
 dialog?.addEventListener("close", finishDialogClosed);
 async function load() {
 if (!sessionId) { notes = []; selected = null; renderList(); return; }
 if (dialog?.open && editorTarget) { pendingListRefresh = true; return; }
 const ticket=++generation;
 if(scope==="agent"&&!agent){notes=[];renderList();return;}
 loading = true; setError("");
 try { const params = new URLSearchParams({ scope }); if(agent)params.set("agent",agent); if (query.trim()) params.set("query", query.trim()); const payload = await jsonRequest(`${url()}?${params}`); if(ticket!==generation)return;
 const indexState=payload.index_enabled?t("settings.thinkingOn"):t("settings.thinkingOff");indexStatus.textContent=scope==="global"?(agent?t("notes.indexGlobalAgent",{state:indexState}):t("notes.indexGlobalDefault",{state:indexState})):scope==="project"?t("notes.indexProject",{state:indexState}):"";
 pins=payload.pins||[];pinButton.dataset.pinned=String(pins.some(pin=>pin[0]===selected?.scope&&pin[1]===selected?.note_id));pinButton.textContent=pinButton.dataset.pinned==="true"?t("notes.unpin"):t("notes.pin");
 notes = Array.isArray(payload.notes) ? payload.notes : []; if (selected && !notes.some((note) => note.note_id === selected.note_id)) selected = null; updatePinState(); renderList(); }
 catch (err) { if(ticket===generation)setError(scope==="project"&&err.status===422?t("notes.projectScopeUnavailable"):t("notes.loadFailed",{message:err.message})); } finally { if(ticket===generation)loading = false; }
 }
 async function save(event) {
 event?.preventDefault();
 const target=editorTarget;
 if (!target || !target.sessionId || !selected || loading) return;
 const titleValue = title.value.trim(); const contentValue = editor.value.trim(); if (!titleValue || !contentValue) { feedback.textContent = t("notes.titleAndContentRequired"); return; }
 const ownerKey=JSON.stringify([target.sessionId,target.agent]);
 loading = true; feedback.textContent = t("agentEditor.saving");
 const payload = { scope: selected.scope, title: titleValue, content: contentValue, tags: tags.value.split(",").map((item) => item.trim()).filter(Boolean), ...(selected.note_id ? { revision: selected.revision } : {}) };
 try {
 const saved = selected.note_id
 ? await jsonRequest(urlFor(target.sessionId, `/${encodeURIComponent(selected.scope)}/${encodeURIComponent(selected.note_id)}?agent=${encodeURIComponent(target.agent)}`), { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })
 : await jsonRequest(urlFor(target.sessionId, `?agent=${encodeURIComponent(target.agent)}`), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
 if (target !== editorTarget) return;
 feedback.textContent = t("notes.savedWithRevision",{revision:saved.revision});
 if (ownerKey === JSON.stringify([sessionId,agent]) && scope === saved.scope) { selected = saved; await load(); }
 else pendingListRefresh = true;
 setTimeout(closeEditor,180);
 }
 catch (err) { feedback.textContent = err.status ===409 ? t("notes.saveConflict") : t("integrations.saveFailed",{detail:err.message}); } finally { loading = false; }
 }
 async function remove() {
 const target=editorTarget;
 if (!target || !selected?.note_id || loading || !window.confirm(t("notes.confirmDelete",{title:selected.title}))) return;
 loading = true; feedback.textContent = t("notes.deleting");
 try {
 await jsonRequest(urlFor(target.sessionId, `/${encodeURIComponent(selected.scope)}/${encodeURIComponent(selected.note_id)}?revision=${selected.revision}&agent=${encodeURIComponent(target.agent)}`), { method: "DELETE" });
 selected = null; closeEditor();
 if (sessionId === target.sessionId && agent === target.agent) await load(); else pendingListRefresh = true;
 }
 catch (err) { feedback.textContent = err.status ===409 ? t("notes.deleteConflict") : t("integrations.deleteFailed",{detail:err.message}); } finally { loading = false; }
 }
 root.querySelector(".notes-new").addEventListener("click", () => openEditor());
 root.querySelectorAll(".notes-scope-tab").forEach((button) => button.addEventListener("click", () => setScope(button.dataset.scope)));
 function setScope(next) { if (!next || next === scope) { syncScopeTabs(); return; } scope = next; selected = null; closeEditor(); syncScopeTabs(); load(); }
 root.querySelector(".notes-search").addEventListener("input", (event) => { query = event.target.value; clearTimeout(root._notesSearchTimer); root._notesSearchTimer = setTimeout(load,220); });
 form?.addEventListener("submit", save); document.getElementById("close-notes-edit")?.addEventListener("click", closeEditor); document.getElementById("notes-edit-delete")?.addEventListener("click", remove); [title, editor].forEach((field) => field?.addEventListener("input", () => { updateCount(); updatePreview(); }));
 root.ownerDocument.querySelectorAll("[data-notes-tab]").forEach((tab) => tab.addEventListener("click", () => { const mode = tab.dataset.notesTab; root.ownerDocument.querySelectorAll("[data-notes-tab]").forEach((item) => { const active = item === tab; item.classList.toggle("active", active); item.setAttribute("aria-selected", String(active)); }); root.ownerDocument.querySelectorAll("[data-notes-pane]").forEach((pane) => { pane.hidden = pane.dataset.notesPane !== mode; pane.classList.toggle("active", pane.dataset.notesPane === mode); }); if (mode === "preview") updatePreview(); }));
 dialog?.addEventListener("click", (event) => { if (event.target === dialog) closeEditor(); });
 document.addEventListener("angelus:note-index-updated",()=>load());
 async function owners(){if(!sessionId)return;const current=sessionId;try{const result=await jsonRequest(`/api/sessions/${encodeURIComponent(current)}/agents`);if(current!==sessionId)return;owner.innerHTML=`<option value="">${t("notes.agentFilterAll")}</option>`+(result.agents||[]).filter(row=>row.id&&row.id!=="all").map(row=>`<option value="${escapeHtml(row.id)}">${escapeHtml(row.name||row.id)}</option>`).join("");owner.value=agent;}catch(err){setError(err.message);}}
 function relabel(){
  const heading=root.querySelector(".notes-heading h3");
  if(heading)heading.textContent=t("inspector.notes");
  const newButton=root.querySelector(".notes-new");
  if(newButton){newButton.title=t("notes.new");newButton.textContent=t("notes.newButton");}
  const tabs=root.querySelector(".notes-scope-tabs");
  if(tabs)tabs.setAttribute("aria-label",t("notes.scopeTabs"));
  const scopeLabels={session:t("notes.scopeSession"),project:t("notes.scopeProject"),agent:t("notes.scopeAgent"),global:t("notes.scopeGlobal")};
  root.querySelectorAll(".notes-scope-tab").forEach(tab=>{tab.textContent=scopeLabels[tab.dataset.scope]||tab.textContent;});
  const search=root.querySelector(".notes-search");
  if(search){search.placeholder=t("notes.searchPlaceholder");search.setAttribute("aria-label",t("notes.searchLabel"));}
  owner.setAttribute("aria-label",t("notes.ownerAgentLabel"));
  ownerCaption.textContent=t("notes.currentAgent");
  pinButton.textContent=t("notes.pin");
  updatePinState();
  syncScopeTabs();
 }
 return {
 setSession(nextSessionId) {
 generation++;
 sessionId = nextSessionId || "";
 agent=""; navAgent="";
 if (dialog?.open && editorTarget) { pendingListRefresh = true; return; }
 selected = null; closeEditor(); owners(); load();
 },
 setAgent(next) {
 next=next==="all"?"":next;
 if(next===navAgent)return;
 navAgent=next;agent=next;owner.value=agent;
 if (dialog?.open && editorTarget) { pendingListRefresh = true; return; }
 selected=null;closeEditor();load();
 },
 setScope,
 refresh() {owners();load();},
 localeChanged() {relabel();owners();load();}
 };
}
