/** Session-bound workflow draft and read-only execution history workspace. */
import { agentIdentity } from "./agent-identity.js?v=agent-semantics-1";
import { createAgentTaskHistory } from "./agent-task-history.js?v=agent-semantics-1";
import { t } from "../i18n.js";
import { createAgentGraphView } from "./agent-graph-view.js?v=creation-tree-3";
import { getWorkflow, saveWorkflow, getExecutionGraph, getExecutionAttempts } from "../runtime/inspector-api.js";
const copy=value=>JSON.parse(JSON.stringify(value));
const a=(key,variables)=>t(`agentEditor.${key}`,variables);
const content=doc=>JSON.stringify({nodes:doc?.nodes||[],edges:doc?.edges||[],mappers:doc?.mappers||{},routers:doc?.routers||{}});

export function createAgentWorkspace({dialog,unsavedDialog,readSession,onSaved,onContext,onSettings}) {
  const taskHistory=createAgentTaskHistory();
  let session=null,base=null,draft=null,mode="config",selection={kind:"node",id:"coordinator"};
  let creating=null,connecting=null,attempts=[],executionId="",runtimeGraph=null,loading=false,saving=false;
  let available=false,remoteChanged=false,feedback="",feedbackKind="",timer=null,serial=0,runtimeSerial=0,polling=false,view=null;
  const q=id=>dialog.querySelector(`[data-aw="${id}"]`);
  const dirty=()=>!!draft&&(content(draft)!==content(base)||!!creating||!!connecting?.target);
  const editable=()=>mode==="config"&&available&&!saving&&!loading;
  const runtime=()=>mode==="run";
  function setFeedback(text,kind="") {feedback=text;feedbackKind=kind;const node=q("feedback");if(node){node.textContent=text;node.dataset.state=kind;}}
  function shell() {
    view?.destroy();
    dialog.innerHTML=`<div class="agent-workspace-shell"><header class="agent-workspace-header"><div><p class="eyebrow">AGENT WORKSPACE</p><h2>${a("title")} <small data-aw="session"></small></h2></div><div class="agent-workspace-actions"><button type="button" data-aw="reload">${a("reload")}</button><button type="button" data-aw="discard">${a("discard")}</button><button type="button" class="primary" data-aw="save">${a("save")}</button><button type="button" data-aw="close" aria-label="${a("close")}">×</button></div></header><div class="agent-workspace-tabs" role="tablist"><button type="button" data-aw="config-tab" role="tab">${a("config")}</button><button type="button" data-aw="run-tab" role="tab">${a("runs")}</button><select data-aw="attempt" aria-label="${a("execution")}"></select><span data-aw="lock"></span><span data-aw="dirty"></span></div><div data-aw="feedback" class="agent-workspace-feedback" role="status" aria-live="polite"></div><div class="agent-workspace-body"><section class="agent-workspace-stage"><div class="agent-workspace-toolbar"><button type="button" data-aw="add">${a("add")}</button><button type="button" data-aw="connect">${a("addEdge")}</button><button type="button" data-aw="layout">${a("layout")}</button><details data-aw="changes" class="agent-workspace-changes"><summary data-aw="changes-title"></summary><ul data-aw="changes-list"></ul></details><input type="search" data-aw="search" placeholder="${a("search")}" aria-label="${a("search")}"></div><div data-aw="search-results" class="agent-workspace-search-results"></div><div data-aw="graph" class="agent-graph-viewport" aria-label="${a("graph")}"></div><p class="agent-workspace-legend">${a("legend")}</p></section><aside data-aw="detail" class="agent-workspace-detail"></aside></div><footer data-aw="summary" class="agent-workspace-summary"></footer></div>`;
    q("session").textContent=session?.name||"";
    view=createAgentGraphView({container:q("graph"),onSelect:object=>{if(creating||connecting){setFeedback(a("finishForm"),"error");return;}selection=object;render();if(object.kind==="node")view.focusNode(object.id);}});
    q("close").addEventListener("click",requestClose);
    q("save").addEventListener("click",save);
    q("discard").addEventListener("click",()=>transition(()=>{draft=copy(base);creating=null;connecting=null;render();}));
    q("reload").addEventListener("click",()=>transition(()=>loadSession()));
    q("config-tab").addEventListener("click",()=>switchMode("config"));
    q("run-tab").addEventListener("click",()=>switchMode("run"));
    q("attempt").addEventListener("change",()=>{executionId=q("attempt").value;loadRuntime();});
    q("add").addEventListener("click",()=>{if(!editable())return;creating={id:"",system_prompt:""};connecting=null;renderDetail();chrome();q("new-id")?.focus();});
    q("connect").addEventListener("click",()=>{if(!editable())return;connecting={source:selection?.id||"coordinator",target:""};creating=null;renderDetail();chrome();});
    q("layout").addEventListener("click",renderGraph);
    q("search").addEventListener("input",()=>{renderGraph();renderSearch();});
  }
  function changes() {
    if(!base||!draft)return [];
    const result=[],before=new Map(base.nodes.map(node=>[node.id,node])),after=new Map(draft.nodes.map(node=>[node.id,node]));
    for(const [id,node]of after) {
      if(!before.has(id))result.push(a("changeAdded",{id}));
      else if(node.system_prompt!==before.get(id).system_prompt)result.push(a("changePrompt",{id}));
    }
    for(const id of before.keys())if(!after.has(id))result.push(a("changeRemoved",{id}));
    const edgeKey=edge=>`${edge.source} → ${edge.target}`;
    const previous=new Set(base.edges.map(edgeKey)),current=new Set(draft.edges.map(edgeKey));
    for(const edge of current)if(!previous.has(edge))result.push(a("changeEdgeAdded",{edge}));
    for(const edge of previous)if(!current.has(edge))result.push(a("changeEdgeRemoved",{edge}));
    for(const key of ["mappers","routers"])for(const id of new Set([...Object.keys(base[key]),...Object.keys(draft[key])]))
      if(JSON.stringify(base[key][id])!==JSON.stringify(draft[key][id]))result.push(a(key==="mappers"?"changeMapper":"changeRouter",{id}));
    if(creating||connecting?.target)result.push(a("pendingForm"));
    return result;
  }
  function chrome() {
    if(!q("save"))return;
    q("save").disabled=!editable()||!dirty();q("save").textContent=a(saving?"saving":"save");
    q("discard").disabled=saving||!dirty();q("reload").disabled=loading||saving;
    q("add").disabled=q("connect").disabled=!editable();
    q("config-tab").classList.toggle("active",!runtime());q("run-tab").classList.toggle("active",runtime());
    q("config-tab").setAttribute("aria-selected",String(!runtime()));q("run-tab").setAttribute("aria-selected",String(runtime()));
    q("attempt").hidden=!runtime();q("attempt").disabled=loading||!attempts.length;
    const pendingChanges=changes();
    q("changes").hidden=!pendingChanges.length||runtime();
    q("changes-title").textContent=a("changes",{count:pendingChanges.length});
    q("changes-list").replaceChildren();for(const text of pendingChanges)el("li",text,q("changes-list"));
    q("dirty").textContent=dirty()?a("unsavedCount",{count:pendingChanges.length}):a("saved");q("dirty").classList.toggle("unsaved",dirty());
    q("lock").textContent=a(loading?"loading":runtime()?"readonly":available?"idle":"locked");
    const graph=runtime()?runtimeGraph:draft;const count=graph?.nodes?.filter(node=>!node.kind||node.kind==="agent").length||0;
    q("summary").textContent=a(runtime()?"runSummary":"summary",{nodes:count,edges:graph?.edges?.length||0});
    if(remoteChanged)setFeedback(a("remoteChanged"),"error");
  }
  function renderGraph() {
    const graph=runtime()?runtimeGraph:draft;
    const nodes=(graph?.nodes||[]).map(node=>({...node,mapper:!runtime()?draft?.mappers?.[node.id]:undefined}));
    view?.render({nodes,edges:graph?.edges||[],selection,query:q("search")?.value||"",runtime:runtime()});
  }
  function renderSearch() {
    const out=q("search-results");out.replaceChildren();const query=q("search").value.trim().toLowerCase();if(!query)return;
    const nodes=(runtime()?runtimeGraph:draft)?.nodes||[];
    for(const node of nodes.filter(node=>node.id?.toLowerCase().includes(query)))makeButton(node.id,()=>{selection={kind:"node",id:node.id};render();view.focusNode(node.id);},out);
  }
  function el(tag,text,parent){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;parent?.appendChild(node);return node;}
  function makeButton(text,callback,parent){const button=el("button",text,parent);button.type="button";button.addEventListener("click",callback);return button;}
  function label(text,control,parent){const node=el("label",undefined,parent);el("span",text,node);node.appendChild(control);return control;}
  function input(value,area=false){const node=document.createElement(area?"textarea":"input");node.value=value||"";node.disabled=!editable();return node;}
  function select(options,value){const control=document.createElement("select");for(const [id,name]of options){const option=el("option",name,control);option.value=id;}control.value=value;control.disabled=!editable();return control;}
  function nodes(){return draft?.nodes||[];}
  function touch(){setFeedback("");chrome();}
  function failure(error){const code=error?.code;setFeedback(code&&["revision_conflict","workflow_locked","materialization_failed","rollback_failed"].includes(code)?a(code):error?.message||a("failed"),"error");}
  function renderDetail() {
    const panel=q("detail");panel.replaceChildren();
    if(!draft){el("p",a(loading?"loading":"loadFailed"),panel);return;}
    if(creating) {
      el("h3",a("newTitle"),panel);
      const id=label(a("id"),input(creating.id),panel);id.dataset.aw="new-id";id.maxLength=64;id.addEventListener("input",()=>{creating.id=id.value;touch();});
      el("p",a("idHint"),panel).className="agent-workspace-note";
      const prompt=label(a("prompt"),input(creating.system_prompt,true),panel);prompt.addEventListener("input",()=>{creating.system_prompt=prompt.value;touch();});
      makeButton(a("addDraft"),()=>{if(commitCreating()){render();view.focusNode(selection.id);}},panel).disabled=!editable();
      makeButton(a("cancelForm"),()=>{creating=null;render();},panel);return;
    }
    if(connecting) {
      el("h3",a("addEdge"),panel);el("p",a("edgeExplanation"),panel);
      const options=nodes().map(node=>[node.id,node.id]);
      const from=label(a("source"),select(options,connecting.source),panel);from.addEventListener("change",()=>{connecting.source=from.value;touch();});
      const to=label(a("target"),select([["",a("chooseTarget")],...options],connecting.target),panel);to.addEventListener("change",()=>{connecting.target=to.value;touch();});
      makeButton(a("addDraft"),()=>{if(commitConnecting())render();},panel).disabled=!editable();
      makeButton(a("cancelForm"),()=>{connecting=null;render();},panel);return;
    }
    const graph=runtime()?runtimeGraph:draft;
    if(selection?.kind==="edge") {
      el("small",a(selection.edgeKind==="creation"?"creation":selection.edgeKind==="report"?"reportRelation":selection.edgeKind==="delegation"?"delegation":"dependency"),panel);el("h3",`${selection.source} → ${selection.target}`,panel);el("p",a(selection.edgeKind==="creation"?"creationHelp":selection.edgeKind==="report"?"reportRelationHelp":selection.edgeKind==="delegation"?"delegationHelp":"edgeExplanation"),panel);
      if(!runtime()&&selection.edgeKind==="dependency"){const remove=makeButton(a("removeEdge"),()=>{
        if(!editable())return;
        const targets=draft.routers[selection.source];
        if(targets?.includes(selection.target)&&!confirm(a("routerEdgeRemove")))return;
        draft.edges=draft.edges.filter(edge=>edge.source!==selection.source||edge.target!==selection.target);
        if(targets)draft.routers[selection.source]=targets.filter(target=>target!==selection.target);
        selection={kind:"node",id:selection.source};touch();render();
      },panel);remove.disabled=!editable();remove.dataset.aw="delete-selection";}return;
    }
    const node=graph?.nodes?.find(node=>node.id===selection?.id);
    if(!node){el("p",a(runtime()?"noGraph":"chooseNode"),panel);return;}
    el("small",a(runtime()?"executionNode":"nodeDetail"),panel);el("h3",node.id,panel);
    const identity=agentIdentity(node,graph.edges||[]);
    el("p",`${identity.roleLabel} · ${identity.originLabel}`,panel);
    if(identity.createdBy)el("p",t("agentIdentity.createdBy",{agent:identity.createdBy}),panel);
    if(runtime()) {
      if(identity.dispatchedBy)el("p",t("agentIdentity.dispatchedBy",{agent:identity.dispatchedBy}),panel);
      if(identity.reportTo)el("p",t("agentIdentity.reportTo",{agent:identity.reportTo}),panel);
      if(identity.planTaskId)el("p",t("agentIdentity.planTask",{task:identity.planTaskId}),panel);
      if(identity.role==="subagent")el("p",t("agentIdentity.taskInput"),panel).className="agent-workspace-note";
      const state=typeof node.state==="object"?node.state?.status:node.state;
      const translated=a(`state.${state||"unknown"}`);el("p",translated.startsWith("agentEditor.state.")?String(state||a("unknown")):translated,panel);
      if(node.task_id)el("p",`${a("task")}: ${node.task_id}`,panel);
      el("p",a("historyContext"),panel).className="agent-workspace-note";
      const history=el("section",undefined,panel);history.className="agent-task-history";
      taskHistory.render({container:history,sessionId:session.id,agentId:node.id,executionId:runtimeGraph.execution_id||executionId});
      return;
    }
    const identifier=label(a("id"),input(node.id),panel);identifier.readOnly=true;identifier.disabled=false;
    if(node.id==="coordinator") {
      el("p",a("coordinatorHelp"),panel);makeButton(a("settings"),()=>transition(async()=>{close();onSettings();}),panel);
    } else {
      const prompt=label(a("prompt"),input(node.system_prompt,true),panel);prompt.addEventListener("input",()=>{node.system_prompt=prompt.value;touch();});
    }
    el("p",t("agentIdentity.mappingHelp"),panel).className="agent-workspace-note";
    const predecessors=draft.edges.filter(edge=>edge.target===node.id).map(edge=>edge.source),successors=draft.edges.filter(edge=>edge.source===node.id).map(edge=>edge.target);
    const mapper=label(a("mapper"),select([["default",a("default")],["labelled",a("mapperLabelled")],["concat",a("mapperConcat")],["json","JSON"]],draft.mappers[node.id]||"default"),panel);
    mapper.addEventListener("change",()=>{if(mapper.value==="default")delete draft.mappers[node.id];else draft.mappers[node.id]=mapper.value;touch();render();});
    el("p",a(predecessors.length?"mapperPreview":"noPredecessors"),panel).className="agent-workspace-note";
    if(mapper.value!=="default")el("pre",mapper.value==="json"?'{"researcher":"…", "reviewer":"…"}':mapper.value==="labelled"?'[researcher]\n…\n[reviewer]\n…':'…\n\n…',panel).className="agent-workspace-example";
    const hasRouter=Object.hasOwn(draft.routers,node.id);
    const router=label(a("router"),select([["default",a("routerDefault")],["custom",a("routerCustom")]],hasRouter?"custom":"default"),panel);
    router.addEventListener("change",()=>{if(router.value==="default")delete draft.routers[node.id];else draft.routers[node.id]=[...successors];touch();render();});
    if(hasRouter) {
      for(const target of successors){const control=input("");control.type="checkbox";control.checked=draft.routers[node.id].includes(target);label(target,control,panel).parentElement.classList.add("agent-workspace-check");control.addEventListener("change",()=>{draft.routers[node.id]=successors.filter(id=>id===target?control.checked:draft.routers[node.id].includes(id));touch();renderGraph();});}
      el("p",a("routerEmpty"),panel).className="agent-workspace-note";
    }
    el("hr","",panel);el("p",`${a("upstream")}: ${predecessors.join(", ")||a("none")}`,panel);el("p",`${a("downstream")}: ${successors.join(", ")||a("none")}`,panel);
    const contextButton=makeButton(a("context"),()=>transition(async()=>{close();onContext(node.id);}),panel);
    contextButton.disabled=!base.nodes.some(saved=>saved.id===node.id);
    if(contextButton.disabled)contextButton.title=a("saveForContext");
    if(node.id!=="coordinator"){const remove=makeButton(a("removeNode"),()=>{
      if(!editable())return;const count=draft.edges.filter(edge=>edge.source===node.id||edge.target===node.id).length;
      if(!confirm(a("removeConfirm",{id:node.id,count})))return;
      draft.nodes=draft.nodes.filter(item=>item.id!==node.id);draft.edges=draft.edges.filter(edge=>edge.source!==node.id&&edge.target!==node.id);
      delete draft.mappers[node.id];delete draft.routers[node.id];for(const name of Object.keys(draft.routers))draft.routers[name]=draft.routers[name].filter(id=>id!==node.id);
      selection={kind:"node",id:"coordinator"};touch();render();
    },panel);remove.disabled=!editable();remove.dataset.aw="delete-selection";}
  }
  function commitCreating(){
    const id=creating.id.trim();if(!/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(id)||nodes().some(node=>node.id===id)||!creating.system_prompt.trim()){setFeedback(a("invalidNode"),"error");return false;}
    draft.nodes.push({id,kind:"agent",role:"worker",system_prompt:creating.system_prompt});creating=null;selection={kind:"node",id};touch();return true;
  }
  function commitConnecting(){
    const {source,target}=connecting;
    if(!target||source===target||draft.edges.some(edge=>edge.source===source&&edge.target===target)){setFeedback(a("invalidEdge"),"error");return false;}
    const visited=new Set(),stack=[target];while(stack.length){const id=stack.pop();if(id===source){setFeedback(a("cycle"),"error");return false;}if(visited.has(id))continue;visited.add(id);for(const edge of draft.edges)if(edge.source===id)stack.push(edge.target);}
    draft.edges.push({source,target,kind:"dependency"});connecting=null;selection={kind:"edge",source,target,edgeKind:"dependency"};touch();return true;
  }
  function render(){if(!q("graph"))return;chrome();renderGraph();renderDetail();setFeedback(feedback,feedbackKind);}
  async function loadSession(){
    if(saving)return;const ticket=++serial;runtimeSerial++;loading=true;available=false;setFeedback("");chrome();
    try {
      const workflow=await getWorkflow(session.id);if(ticket!==serial||!dialog.open)return;
      base=copy(workflow);draft=copy(workflow);available=workflow.editable;remoteChanged=false;creating=null;connecting=null;
      if(!nodes().some(node=>node.id===selection?.id))selection={kind:"node",id:"coordinator"};
      const response=await getExecutionAttempts(session.id);if(ticket!==serial||!dialog.open)return;
      attempts=response.attempts||[];paintAttempts();if(runtime())await loadRuntime();
    }catch(error){if(ticket===serial)failure(error);}finally{if(ticket===serial){loading=false;render();}}
  }
  function paintAttempts(){const picker=q("attempt");picker.replaceChildren();const latest=el("option",a("latest"),picker);latest.value="";
    for(const attempt of attempts){const date=attempt.started_at?new Date(attempt.started_at*1000).toLocaleString():attempt.execution_id.slice(0,8);const option=el("option",`${date} · ${attempt.state}`,picker);option.value=attempt.execution_id;}
    if(executionId&&!attempts.some(attempt=>attempt.execution_id===executionId))executionId="";picker.value=executionId;
  }
  async function loadRuntime(){const ticket=++runtimeSerial,owner=serial;setFeedback("");
    if(!attempts.length){runtimeGraph=null;render();return;}
    try {const graph=await getExecutionGraph(session.id,executionId);if(ticket!==runtimeSerial||owner!==serial||!dialog.open||!runtime())return;runtimeGraph=graph;render();}
    catch(error){if(ticket===runtimeSerial&&owner===serial){runtimeGraph=null;failure(error);render();}}
  }
  async function poll(){if(polling||loading||saving||!dialog.open||!session)return;polling=true;const ticket=serial;
    try {
      const latest=await getWorkflow(session.id);if(ticket!==serial||!dialog.open)return;
      const oldAvailable=available;available=latest.editable;
      if(draft&&latest.revision!==base.revision){if(dirty()){remoteChanged=true;}else{base=copy(latest);draft=copy(latest);render();}}
      if(oldAvailable!==available)renderDetail();chrome();
      if(mode==="run"){const response=await getExecutionAttempts(session.id);if(ticket!==serial||!dialog.open)return;attempts=response.attempts||[];paintAttempts();await loadRuntime();}
    } catch(error){if(ticket===serial){available=false;chrome();failure(error);}}
    finally {polling=false;}
  }
  async function save(){
    if(!editable())return false;if(creating&&!commitCreating())return false;if(connecting?.target&&!commitConnecting())return false;
    if(nodes().some(node=>node.id!=="coordinator"&&!node.system_prompt?.trim())){setFeedback(a("invalidNode"),"error");return false;}
    const ticket=++serial;runtimeSerial++;saving=true;render();
    try {
      const result=await saveWorkflow(session.id,draft);if(ticket!==serial||!dialog.open)return false;
      base=copy(result);draft=copy(result);available=result.editable;remoteChanged=false;creating=null;connecting=null;
      setFeedback(a("saveSuccess"),"success");onSaved?.(session.id);return true;
    } catch(error){if(ticket===serial){if(error.code==="workflow_locked")available=false;failure(error);}return false;}
    finally {if(ticket===serial){saving=false;render();}}
  }
  function askLeave(){if(unsavedDialog.open)return Promise.resolve("cancel");
    unsavedDialog.innerHTML=`<h3>${a("unsavedTitle")}</h3><p>${a("unsavedBody")}</p><div class="agent-workspace-actions"><button type="button" data-choice="cancel">${a("keepEditing")}</button><button type="button" data-choice="discard">${a("discard")}</button><button type="button" data-choice="save">${a("saveContinue")}</button></div>`;
    unsavedDialog.querySelector('[data-choice="save"]').disabled=!editable();
    return new Promise(resolve=>{const finish=choice=>{unsavedDialog.close();unsavedDialog.removeEventListener("click",click);unsavedDialog.removeEventListener("cancel",cancel);resolve(choice);};const click=event=>{const choice=event.target.closest("[data-choice]")?.dataset.choice;if(choice)finish(choice);};const cancel=event=>{event.preventDefault();finish("cancel");};unsavedDialog.addEventListener("click",click);unsavedDialog.addEventListener("cancel",cancel);unsavedDialog.showModal();});
  }
  async function transition(action){if(saving)return false;if(dirty()){const choice=await askLeave();if(choice==="cancel")return false;if(choice==="save"&&!await save())return false;if(choice==="discard"){draft=copy(base);creating=null;connecting=null;}}await action();return true;}
  function close(){serial++;runtimeSerial++;clearInterval(timer);timer=null;dialog.close();}
  async function requestClose(){return transition(close);}
  async function switchMode(next){if(mode===next)return;await transition(async()=>{mode=next;creating=null;connecting=null;selection={kind:"node",id:"coordinator"};render();if(runtime())await loadRuntime();});}
  async function open(){const next=readSession();if(!next?.id)return;
    if(dialog.open){if(session?.id===next.id)return;if(!await requestClose())return;}
    session=next;base=null;draft=null;attempts=[];runtimeGraph=null;executionId="";mode="config";selection={kind:"node",id:"coordinator"};creating=null;connecting=null;feedback="";feedbackKind="";remoteChanged=false;
    shell();dialog.showModal();await loadSession();clearInterval(timer);if(dialog.open)timer=setInterval(poll,2000);
  }
  dialog.addEventListener("cancel",event=>{event.preventDefault();if(connecting&&!connecting.target){connecting=null;render();return;}requestClose();});
  dialog.addEventListener("keydown",event=>{
    if(event.key==="Delete"&&event.target.closest('[data-aw="graph"]')&&!runtime()) {
      event.preventDefault();const remove=q("delete-selection");if(remove&&!remove.disabled)remove.click();
    }
  });
  return {open,beforeSessionChange:()=>dialog.open?requestClose():Promise.resolve(true),
    refresh:()=>{if(dialog.open)poll();},localeChanged:()=>{if(dialog.open&&!saving&&!loading){shell();paintAttempts();render();}},
    isOpen:()=>dialog.open};
}
