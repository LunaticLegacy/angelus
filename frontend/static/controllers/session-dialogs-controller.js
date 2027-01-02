/** Session-bound global dialogs: Agent context inspector, agent workspace and MCP approval.
 *
 * The composition root supplies the active SessionPane, shared shell helpers
 * and the settings facade. Every dialog captures its own target Session when
 * opened so async loads keep reading that Session even if the visible pane
 * switches while a request is in flight.
 */
import { $, escapeHtml } from "../components/dom.js?v=dom-selectors-1";
import { createContextReader } from "../components/context-reader.js?v=trace-1";
import { createCallReader } from "../components/call-reader.js?v=trace-1";
import { createAgentWorkspace } from "../components/agent-workspace.js?v=workflow-refresh-1";
import {
 getContext,
 previewContext,
 getCompactionInput,
 getCalls,
 getExecutionAttempts,
 getTraceCall,
 getTraceRequest,
 getContextGraph,
} from "../runtime/inspector-api.js?v=trace-1";
import { t } from "../i18n.js";
import { resolveMcpApproval } from "../runtime/run-api.js?v=mcp-approval-1";

const CONTEXT_PROMPT_EVENTS = new Set([
 "agent:remote_request",
 "agent:llm_request",
 "agent:round",
 "agent:tools_completed",
]);
const CONTEXT_CALL_EVENTS = new Set([
 "agent:remote_request",
 "agent:llm_request",
 "agent:retry",
 "agent:usage",
 "agent:internal_usage",
 "agent:round",
 "agent:tools_requested",
 "agent:tools_completed",
]);

/** Map untrusted entity types to the finite visual palette used by the graph. */
function contextNodeTone(type) { return ({file:"blue",tool:"amber",person:"pink",decision:"green",module:"purple",framework:"purple"})[String(type).toLowerCase()] || "slate"; }
/** Render the selected entity and its in-graph relationships into the dialog detail pane. */
function renderContextGraphDetail(graph, nodeId) {
  const node=(graph.nodes||[]).find(item=>item.id===nodeId); const target=$("context-graph-detail");
  if(!node){target.innerHTML=`<p class="empty">${t("dialogs.selectEntity")}</p>`;return;}
  const relations=(graph.edges||[]).filter(edge=>edge.source_id===nodeId||edge.target_id===nodeId);
  const names=Object.fromEntries((graph.nodes||[]).map(item=>[item.id,item.name]));
  const aliases=(node.aliases||[]).length ? `<p><b>${t("dialogs.aliases")}</b>${escapeHtml(node.aliases.join("、"))}</p>` : "";
  const summary=node.summary ? `<p><b>${t("dialogs.summary")}</b>${escapeHtml(node.summary)}</p>` : `<p class="muted">${t("dialogs.noSummary")}</p>`;
  const rows=relations.length ? relations.map(edge=>{const other=edge.source_id===nodeId?edge.target_id:edge.source_id;return `<li>${escapeHtml(edge.relation)} <span>· ${escapeHtml(names[other]||other)} · ${t("dialogs.timeline")} ${edge.last_seen}</span></li>`;}).join("") : `<li class="muted">${t("dialogs.noRelations")}</li>`;
  target.innerHTML=`<header><span class="context-entity-dot ${contextNodeTone(node.entity_type)}"></span><div><strong>${escapeHtml(node.name)}</strong><small>${escapeHtml(node.entity_type)} · ${t("dialogs.frequency", { count: Number(node.freq||0) })}</small></div></header>${summary}${aliases}<p><b>${t("dialogs.timeline")}</b>${Number(node.first_seen||0)} — ${Number(node.last_seen||0)}</p><h4>${t("dialogs.relations")}</h4><ul>${rows}</ul>`;
}
/** Compute a deterministic, bounded force layout for the entity canvas. */
function contextGraphForceLayout(nodes, edges, width, height) {
  const margin=48, count=nodes.length;
  const positions=Object.fromEntries(nodes.map((node,index)=>{
    // A grid seed prevents disconnected nodes from collapsing into one orbit.
    const columns=Math.max(1,Math.ceil(Math.sqrt(count*width/height)));
    const rows=Math.max(1,Math.ceil(count/columns));
    const col=index%columns, row=Math.floor(index/columns);
    return [node.id,{x:margin+(col+.5)*(width-2*margin)/columns,y:margin+(row+.5)*(height-2*margin)/rows,vx:0,vy:0}];
  }));
  const degree=Object.fromEntries(nodes.map(node=>[node.id,0]));
  const links=[];
  for(const edge of edges){const a=positions[edge.source_id],b=positions[edge.target_id];if(!a||!b)continue;links.push([a,b]);degree[edge.source_id]=(degree[edge.source_id]||0)+1;degree[edge.target_id]=(degree[edge.target_id]||0)+1;}
  const minDistance=count>36?38:46;
  for(let iteration=0;iteration<100;iteration++){
    for(const node of nodes){const p=positions[node.id];p.vx*=.72;p.vy*=.72;}
    for(let i=0;i<nodes.length;i++) for(let j=i+1;j<nodes.length;j++){
      const a=positions[nodes[i].id],b=positions[nodes[j].id];let dx=a.x-b.x,dy=a.y-b.y;const d=Math.max(1,Math.hypot(dx,dy));
      const force=(minDistance*minDistance)/(d*d)*1.8;dx/=d;dy/=d;a.vx+=dx*force;a.vy+=dy*force;b.vx-=dx*force;b.vy-=dy*force;
    }
    for(const [a,b] of links){let dx=b.x-a.x,dy=b.y-a.y;const d=Math.max(1,Math.hypot(dx,dy));const force=(d-105)*.012;dx/=d;dy/=d;a.vx+=dx*force;a.vy+=dy*force;b.vx-=dx*force;b.vy-=dy*force;}
    for(const node of nodes){const p=positions[node.id];const centerPull=(degree[node.id]?0.002:0.009);p.vx+=(width/2-p.x)*centerPull;p.vy+=(height/2-p.y)*centerPull;p.x=Math.max(margin,Math.min(width-margin,p.x+p.vx));p.y=Math.max(margin,Math.min(height-margin,p.y+p.vy));}
  }
  return positions;
}
/** Build the bounded relationship view, then bind entity selections for the current graph. */
function renderContextGraph(payload) {
  const graph=payload.graph||{}; const nodes=graph.nodes||[]; const edges=graph.edges||[];
  const ctx=payload.context||{};
  $("context-graph-summary").innerHTML=`<span>${t("dialogs.statEntities")} <b>${Number(graph.node_count||0)}</b></span><span>${t("dialogs.statRelations")} <b>${Number(graph.edge_count||0)}</b></span><span>${t("dialogs.statCommunities")} <b>${Number(graph.community_count||0)}</b></span><span>${t("dialogs.statContext")} <b>${Number(ctx.messages||0)}</b></span>${graph.stale?`<small>${t("dialogs.graphStale")}</small>`:graph.truncated?`<small>${t("dialogs.graphTruncated")}</small>`:""}`;
  const canvas=$("context-graph-canvas"), list=$("context-graph-nodes");
  $("context-panel-graph").classList.toggle("context-graph-empty",!graph.available || !nodes.length);
  if(!graph.available || !nodes.length){canvas.innerHTML=`<p class="empty">${t("dialogs.graphEmpty")}</p>`;list.innerHTML="";$("context-graph-detail").innerHTML=`<p class="empty">${t("dialogs.noEntity")}</p>`;return;}
  // A force layout keeps related entities near each other and distributes
  // isolated entities across the canvas. The old single-ring layout caused
  // labels and edges to overlap as soon as the graph grew.
  const width=900,height=320;
  const positions=contextGraphForceLayout(nodes,edges,width,height);
  // Each point is the visual center of its absolutely positioned entity
  // button, so a relation starts and ends at the center of its two entities.
  const lines=edges.map(edge=>{const source=positions[edge.source_id],target=positions[edge.target_id];if(!source||!target)return "";return `<line x1="${source.x}" y1="${source.y}" x2="${target.x}" y2="${target.y}" class="${edge.valid===false?"invalid":""}"><title>${escapeHtml(edge.relation)}</title></line>`;}).join("");
  const points=nodes.map(node=>{const point=positions[node.id];return `<button type="button" class="context-graph-point ${contextNodeTone(node.entity_type)}" data-context-node="${escapeHtml(node.id)}" style="left:${(point.x/width)*100}%;top:${(point.y/height)*100}%" title="${escapeHtml(node.name)} · ${escapeHtml(node.entity_type)}">${escapeHtml(node.name.slice(0,18))}</button>`;}).join("");
  // Stretch the SVG to the canvas instead of preserving its intrinsic ratio.
  // This gives SVG endpoints the same percentage coordinate system as buttons.
  canvas.innerHTML=`<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">${lines}</svg>${points}`;
  list.innerHTML=nodes.map(node=>`<button type="button" class="context-graph-list-item" data-context-node="${escapeHtml(node.id)}"><span class="context-entity-dot ${contextNodeTone(node.entity_type)}"></span><span><strong>${escapeHtml(node.name)}</strong><small>${escapeHtml(node.entity_type)} · ${t("dialogs.frequency", { count: Number(node.freq||0) })}</small></span></button>`).join("");
  document.querySelectorAll("[data-context-node]").forEach(control=>control.addEventListener("click",()=>renderContextGraphDetail(graph,control.dataset.contextNode)));
  renderContextGraphDetail(graph,nodes[0].id);
}
/**
 * Return the page-specific chrome for the Agent context inspector.
 *
 * Args:
 *   tab: Requested inspector tab identifier.
 *
 * Returns:
 *   Normalized tab identifier plus its human-readable title and description.
 */
function contextDialogChrome(tab) {
  const selected=tab==="prompt"?"prompt":tab==="compaction"?"compaction":tab==="calls"?"calls":"graph";
  const pages={
    graph:{title:t("context.graph"),subtitle:t("dialogs.contextGraphNote")},
    prompt:{title:t("context.prompt"),subtitle:t("dialogs.promptPreviewNote")},
    compaction:{title:t("context.compaction"),subtitle:t("dialogs.compactionInputNote")},
    calls:{title:t("context.calls"),subtitle:t("dialogs.callReaderNote")},
  };
  return {selected,...pages[selected]};
}
/**
 * Decode complete JSON-string layers for the context preview without touching raw text.
 *
 * Actual line feeds remain line feeds. A literal ``\\n`` is converted only after a
 * complete JSON string has been verified and parsed, so copied stdout and code keep
 * their byte-level meaning.
 *
 * @param {*} value Provider-neutral scalar prompt value.
 * @returns {string} Human-readable text with verified JSON escapes decoded.
 */
function decodePromptText(value) { let text=String(value??""); for(let depth=0;depth<3;depth+=1){const trimmed=text.trim();if(!(trimmed.startsWith('"')&&trimmed.endsWith('"')))break;try{const parsed=JSON.parse(trimmed);if(typeof parsed!=="string")break;text=parsed;}catch(_error){break;}} return text; }
/** Render one provider-neutral value without JSON escaping its human-readable strings. */
function readablePromptValue(value,indent="") { if(value===null)return "null"; if(Array.isArray(value))return value.map((item,index)=>`${indent}- [${index}] ${readablePromptValue(item,`${indent}  `)}`).join("\n"); if(typeof value==="object")return Object.entries(value).map(([key,item])=>`${indent}${key}: ${typeof item==="object"&&item!==null?`\n${readablePromptValue(item,`${indent}  `)}`:decodePromptText(item)}`).join("\n"); return decodePromptText(value); }
/** Render one Agent's live compaction-input preview in the dialog's third tab. */
function renderCompactionInput(payload) {
  const text=String(payload.text||""), characters=Number(payload.characters||0), threshold=Number(payload.threshold||0), round=Number(payload.round||0), messages=Number(payload.messages||0), omitted=Number(payload.omitted||0), estimatedTokens=Number(payload.estimated_tokens||0), preview=$("context-compaction-preview"), request=payload.request&&typeof payload.request==="object"?payload.request:null;
  preview.textContent=request?readablePromptValue(request):t("dialogs.compactionUnavailable");
  $("context-compaction-note").textContent=text ? t("dialogs.compactionPreviewNote") : t("dialogs.compactionEmptyCheckpoint");
  $("context-compaction-status").textContent=text ? t("dialogs.messageCount", { count: messages }) : t("dialogs.noInput");
  const ratio=threshold>0 ? `${Math.round(Math.min(1,characters/threshold)*100)}%` : "—";
  $("context-compaction-stats").innerHTML=`<span>${t("dialogs.statInput")} <b>${characters.toLocaleString()}</b> ${t("dialogs.unitCharacters")}</span><span>${t("dialogs.statBudget")} <b>${threshold.toLocaleString()}</b> ${t("dialogs.unitCharacters")}</span><span>${t("dialogs.statUsage")} <b>${ratio}</b></span><span>${t("dialogs.statOmitted")} <b>${omitted}</b> ${t("dialogs.unitItems")}</span><span>${t("dialogs.statEstimated")} <b>≈${estimatedTokens.toLocaleString()}</b> tokens</span><span>${t("dialogs.statRounds")} <b>${round}</b></span>`;
}

export function createSessionDialogs({ getActivePane, getPanes, shell = {}, settings = {} } = {}) {
 const trace = typeof shell.trace === "function" ? shell.trace : () => {};
 const workspaceController = shell.workspaceController;
 const activePane = () => getActivePane?.() || null;
 let contextTarget = null;
 let contextDialogToken =0;
 const contextDialogLoaded = new Set();
 let contextDialogTab = "prompt";
 try { contextDialogTab = localStorage.getItem("angelus.contextTab") || "prompt"; } catch {}
 let agentWorkspace = null;
 let agentWorkspaceSessionId = null;
 let initialized = false;
const mcpApprovalQueue=[];
let mcpApprovalActive=null;
let mcpApprovalSubmitting=false;

/**
 * Switch the inspector without allowing one panel's asynchronous data to alter another panel's chrome.
 *
 * Args:
 *   tab: Requested graph, prompt, or compaction tab identifier.
 *
 * Returns:
 *   None.
 */
function selectContextDialogTab(tab) {
  const chrome=contextDialogChrome(tab);
  contextDialogTab=chrome.selected;
  try { localStorage.setItem("angelus.contextTab", contextDialogTab); } catch {}
  document.querySelectorAll("[data-context-dialog-tab]").forEach(button=>{const tab=button.dataset.contextDialogTab,active=tab===chrome.selected;button.textContent=t(`context.${tab}`);button.setAttribute("aria-selected",String(active));button.classList.toggle("active",active);});
  $("context-panel-graph").hidden=chrome.selected!=="graph";
  $("context-panel-prompt").hidden=chrome.selected!=="prompt";
  $("context-panel-compaction").hidden=chrome.selected!=="compaction";
  $("context-panel-calls").hidden=chrome.selected!=="calls";
  $("context-dialog-title").textContent=`${contextTarget?.agent || "Agent"} · ${chrome.title}`;
  $("context-dialog-subtitle").textContent=chrome.subtitle;
}

/** Own presentation state while the composition root supplies API data. */
const contextReader = createContextReader({
  root: $("context-panel-prompt"),
  load: async () => {
    const target=contextTarget;
 if(!target) throw new Error(t("pane.noAgentSelected"));
 const targetSession=target.sessionId, targetAgent=target.agent;
    const [context,preview]=await Promise.all([getContext(targetSession,targetAgent),previewContext(targetSession,targetAgent)]);
    return {...context,...preview,metadata:context.metadata};
  },
});
function loadContextPrompt() { return contextReader.refresh(); }

async function loadCompactionInput(agentId) {
 const target=contextTarget;
 if(!target||!agentId) return;
 const token=contextDialogToken;
 const payload=await getCompactionInput(target.sessionId, agentId);
 if(token!==contextDialogToken||contextTarget!==target) return;
 renderCompactionInput(payload);
}

/** Session/Agent-bound transport for the independently stateful call reader. */
const callReader = createCallReader({
 root: $("context-panel-calls"),
 loadDetail: callId => { const target=contextTarget; return target ? getTraceCall(target.sessionId,callId) : Promise.reject(new Error(t("pane.noAgentSelected"))); },
 loadRequest: attemptId => { const target=contextTarget; return target ? getTraceRequest(target.sessionId,attemptId) : Promise.reject(new Error(t("pane.noAgentSelected"))); },
 load: async executionId => {
 const target=contextTarget;
 if(!target) throw new Error(t("pane.noAgentSelected"));
 const targetSession=target.sessionId, targetAgent=target.agent;
 const [ledger,history]=await Promise.all([getCalls(targetSession,targetAgent,{executionId}),getExecutionAttempts(targetSession)]);
 return {ledger,attempts:history.attempts};
 },
});
function loadCalls() { return callReader.refresh(); }

function refreshOpenContextCalls(sourceSessionId=null) {
 const target=contextTarget;
 if($("context-graph-dialog").open && target?.agent && contextDialogLoaded.has("calls") && (sourceSessionId==null || sourceSessionId===target.sessionId)) callReader.markUpdated();
}

/** Reload the graph tab from the live handler/checkpoint, bypassing browser cache. */
function loadContextGraph(agentId=contextTarget?.agent) {
 const target=contextTarget;
 if(!target||!agentId) return Promise.resolve();
 const token=contextDialogToken;
 return getContextGraph(target.sessionId, agentId, true).then(payload=>{
 if(token===contextDialogToken && contextTarget===target && target.agent===agentId) renderContextGraph(payload);
 });
}

function refreshOpenContextGraph(sourceSessionId=null) {
 const dialog=$("context-graph-dialog"), target=contextTarget;
 if(!dialog||!dialog.open||!target?.agent||!contextDialogLoaded.has("graph")) return;
 if(sourceSessionId!=null && sourceSessionId!==target.sessionId) return;
 loadContextGraph(target.agent).catch(error=>trace(t("dialogs.graphRefreshFailed"),error.message));
}

/**
 * Hydrate one context-dialog tab on demand, once per dialog opening.
 *
 * The graph, prompt, compaction and call payloads each rehydrate a full Agent
 * context server-side, so they are fetched lazily only when the matching tab
 * becomes active instead of all four in parallel on open.
 *
 * Args:
 *   tab: Requested graph, prompt, or compaction tab identifier.
 *
 * Returns:
 *   None.
 */
function ensureContextDialogTab(tab) {
 const target=contextTarget, agentId=target?.agent;
 if(!target||!agentId||contextDialogLoaded.has(tab))return;
 contextDialogLoaded.add(tab);
 const token=contextDialogToken, current=()=>token===contextDialogToken&&contextTarget===target&&contextTarget.agent===agentId;
 if(tab==="graph") loadContextGraph(agentId).catch(error=>{ if(current()) $("context-graph-canvas").innerHTML=`<p class="empty">${escapeHtml(error.message)}</p>`; });
 else if(tab==="prompt") loadContextPrompt();
 else if(tab==="compaction") loadCompactionInput(agentId).catch(error=>{ if(current()){ $("context-compaction-preview").textContent=error.message; $("context-compaction-status").textContent=t("dialogs.readFailed"); } });
 else if(tab==="calls") loadCalls();
}

async function openAgentContextInspector(agentId, sourceSessionId) {
 const dialog=$("context-graph-dialog"); if(!dialog) return;
 const pane=activePane();
 const resolvedSession=sourceSessionId==null ? (pane?.getSessionId?.()||"") : (typeof sourceSessionId==="string" ? sourceSessionId : (sourceSessionId?.getSessionId?.()||""));
 const resolvedAgent=agentId || pane?.getSelectedAgent?.() || "";
 contextDialogToken+=1;
 contextTarget={sessionId:resolvedSession,agent:resolvedAgent};
 contextDialogLoaded.clear();
 $("context-graph-summary").innerHTML=""; $("context-graph-canvas").innerHTML=`<p class="empty">${t("dialogs.loading")}</p>`; $("context-graph-nodes").innerHTML=""; $("context-graph-detail").innerHTML="";
 contextReader.reset();$("context-compaction-preview").textContent=t("dialogs.assemblingRequest");$("context-compaction-status").textContent=t("dialogs.reading");
 callReader.reset();
 if(!dialog.open) dialog.showModal();
 selectContextDialogTab(contextDialogTab);
 ensureContextDialogTab(contextDialogTab);
}

function closeContextDialog() {
 const dialog=$("context-graph-dialog");
 contextTarget=null; contextDialogLoaded.clear(); contextDialogToken+=1;
 contextReader.reset(); callReader.reset();
 if(dialog) dialog.close();
}

function notifyContextEvent(event, sourceSessionId) {
 const dialog=$("context-graph-dialog"), target=contextTarget;
 if(!dialog?.open || !target?.agent) return;
 if(sourceSessionId!=null && sourceSessionId!==target.sessionId) return;
 if((event?.agent||"coordinator")!==target.agent) return;
 if(event?.event!=="lifecycle") return;
 if(CONTEXT_PROMPT_EVENTS.has(event.type)) contextReader.markUpdated();
 if(CONTEXT_CALL_EVENTS.has(event.type)) refreshOpenContextCalls();
}
function isContextTarget(sessionId, agentId) {
 return Boolean(contextTarget && contextTarget.sessionId===sessionId && contextTarget.agent===agentId);
}

function panesShowingSession(savedSessionId) {
 const panes = typeof getPanes === "function" ? (getPanes() || []) : [];
 if (panes.length) return panes.filter((pane) => pane && (!savedSessionId || pane.getSessionId?.() === savedSessionId));
 const fallback = activePane();
 if (!fallback) return [];
 if (savedSessionId && fallback.getSessionId?.() && fallback.getSessionId() !== savedSessionId) return [];
 return [fallback];
}
function refreshWorkflowSurfaces(savedSessionId) {
 const panes = panesShowingSession(savedSessionId);
 return Promise.all(panes.map((pane) => Promise.resolve(pane?.loadInspectorAgents?.())))
 .catch(error=>trace(t("pane.graphLoadFailed"),error.message));
}
function ensureAgentWorkspace() {
 if(agentWorkspace) return agentWorkspace;
 const dialog=$("agent-workspace-dialog"), unsavedDialog=$("agent-workspace-unsaved");
 if(!dialog || !unsavedDialog) return null;
 agentWorkspace = createAgentWorkspace({
 dialog, unsavedDialog,
 readSession:()=>agentWorkspaceSessionId?{id:agentWorkspaceSessionId,name:(workspaceController?.getSessions?.()||[]).find(row=>row.id===agentWorkspaceSessionId)?.name||agentWorkspaceSessionId}:null,
 onSaved:savedSessionId=>refreshWorkflowSurfaces(savedSessionId),
 onContext:id=>Promise.resolve(openAgentContextInspector(id, agentWorkspaceSessionId)).catch(error=>trace(t("dialogs.contextLoadFailed"),error.message)),
 onSettings:()=>settings?.openSettings?.("agent"),
 });
 return agentWorkspace;
}
function getAgentWorkspace() { return ensureAgentWorkspace(); }
function openAgentWorkspace() {
 agentWorkspaceSessionId=activePane()?.getSessionId?.()||null;
 const workspace=ensureAgentWorkspace();
 return workspace ? workspace.open() : Promise.resolve();
}
function beforeSessionChange() {
 const workspace=ensureAgentWorkspace();
 return workspace ? workspace.beforeSessionChange() : Promise.resolve(true);
}

function prepareLocale() {
 agentWorkspace?.localeChanged?.();
 contextReader.localeChanged();
 callReader.localeChanged();
 if($("context-graph-dialog")?.open) selectContextDialogTab(contextDialogTab);
}
function localeChanged() { prepareLocale(); }

function mcpApprovalTargetSession(sourcePane) {
 if(typeof sourcePane==="string") return sourcePane;
 return sourcePane?.getSessionId?.() || activePane()?.getSessionId?.() || null;
}
function showNextMcpApproval() {
 const dialog=$("mcp-approval-dialog");
 if(!dialog || mcpApprovalActive) return;
 const next=mcpApprovalQueue.shift();
 if(!next){ if(dialog.open) dialog.close(); return; }
 mcpApprovalActive=next;
 mcpApprovalSubmitting=false;
 // answerMcpApproval() disables every button while the decision is in flight
 // and only the catch branch restored them, so the second queued approval
 // could never be allowed or rejected. Every shown approval re-arms them.
 dialog.querySelectorAll("button").forEach(button=>{ button.disabled=false; });
 $("mcp-approval-id").value=next.id;
 $("mcp-approval-remember").checked=false;
 const details=next.details||{};
  $("mcp-approval-summary").textContent = t("dialogs.mcpSummary", { server: next.server, capability: next.capability, agent: next.agent })
    + (details.max_tokens ? ` ${t("dialogs.maxTokens", { count: details.max_tokens })}` : "");
 const fields=Array.isArray(details.fields)?details.fields:[];
 $("mcp-approval-fields").innerHTML=fields.map(name=>`<label>${escapeHtml(name)}<input data-mcp-elicit-field="${escapeHtml(name)}" autocomplete="off" /></label>`).join("");
 const rememberLine=$("mcp-approval-remember")?.closest?.(".toggle-line");
 if(rememberLine) rememberLine.hidden=next.capability!=="sampling";
 if(!dialog.open) dialog.showModal();
}
function openMcpApproval(event, sourcePane=null) {
 if(!event?.id) return;
 const sessionId=mcpApprovalTargetSession(sourcePane);
 if(!sessionId){ trace(t("dialogs.mcpApprovalNoSession"),""); return; }
 if(mcpApprovalActive?.id===event.id || mcpApprovalQueue.some(item=>item.id===event.id)) return;
 mcpApprovalQueue.push({ ...event, sessionId });
 showNextMcpApproval();
}
function discardMcpApproval() {
 const dialog=$("mcp-approval-dialog");
 mcpApprovalActive=null;
 mcpApprovalSubmitting=false;
 if(dialog?.open) dialog.close();
 showNextMcpApproval();
}
function notifyMcpApprovalResolved(event, sourceSessionId=null) {
 const id=event?.id || event?.approval_id;
 if(!id) return;
 const index=mcpApprovalQueue.findIndex(item=>item.id===id && (!sourceSessionId || item.sessionId===sourceSessionId));
 if(index>=0) mcpApprovalQueue.splice(index,1);
 if(mcpApprovalActive?.id===id && (!sourceSessionId || mcpApprovalActive.sessionId===sourceSessionId) && !mcpApprovalSubmitting) discardMcpApproval();
}
async function answerMcpApproval(decision="allow") {
 const active=mcpApprovalActive;
 if(!active || mcpApprovalSubmitting) return;
 if(decision!=="allow" && decision!=="reject") throw new Error(t("dialogs.mcpApprovalUnsupported"));
 mcpApprovalSubmitting=true;
 const dialog=$("mcp-approval-dialog");
 const buttons=dialog ? Array.from(dialog.querySelectorAll("button")) : [];
 buttons.forEach(button=>{ button.disabled=true; });
 try {
  const payload={ approval_id:active.id, decision, remember: decision==="allow" && !!$("mcp-approval-remember")?.checked };
  if(decision==="allow" && active.capability==="elicitation"){
   payload.content={};
   dialog?.querySelectorAll("[data-mcp-elicit-field]").forEach(input=>{ payload.content[input.dataset.mcpElicitField]=input.value; });
  }
  await resolveMcpApproval(active.sessionId, payload);
  discardMcpApproval();
 } catch(error) {
  mcpApprovalSubmitting=false;
  buttons.forEach(button=>{ button.disabled=false; });
  if(/expired|unknown|not found|no execution|no active|404|409/i.test(String(error?.message||""))){ discardMcpApproval(); }
  throw error;
 }
}
function init() {
 if(initialized) return;
 initialized=true;
 const dialog=$("context-graph-dialog");
 dialog?.addEventListener("close",()=>{ if(!dialog.open){ contextTarget=null; contextDialogLoaded.clear(); contextDialogToken+=1; contextReader.reset(); callReader.reset(); } });
 $("close-context-graph")?.addEventListener("click", ()=>closeContextDialog());
 document.querySelectorAll("[data-context-dialog-tab]").forEach(button=>button.addEventListener("click",()=>{const tab=button.dataset.contextDialogTab;selectContextDialogTab(tab);ensureContextDialogTab(tab);}));
 $("open-agent-workspace")?.addEventListener("click", ()=>{ openAgentWorkspace(); });
 $("mcp-approval-form")?.addEventListener("submit",event=>{event.preventDefault();answerMcpApproval("allow").catch(error=>trace(t("dialogs.mcpApprovalFailed"),error.message));});
 $("reject-mcp-approval")?.addEventListener("click",()=>answerMcpApproval("reject").catch(error=>trace(t("dialogs.mcpApprovalFailed"),error.message)));
 const approvalDialog=$("mcp-approval-dialog");
 approvalDialog?.addEventListener("cancel",event=>{event.preventDefault();answerMcpApproval("reject").catch(error=>trace(t("dialogs.mcpApprovalFailed"),error.message));});
}

 return {
 init,
 prepareLocale,
 localeChanged,
 openAgentWorkspace,
 beforeSessionChange,
 getAgentWorkspace,
 openAgentContextInspector,
 notifyContextEvent,
 isContextTarget,
 refreshOpenContextGraph,
 refreshOpenContextCalls,
 closeContextDialog,
 selectContextDialogTab,
 openMcpApproval,
 answerMcpApproval,
 notifyMcpApprovalResolved,
 };
}
