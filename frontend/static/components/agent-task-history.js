/** Bounded task history inspector; selection belongs to a Session/Agent/execution. */
import {t} from "../i18n.js";
import {listAgentTasks,getAgentTask} from "../runtime/inspector-api.js?v=agent-semantics-1";

export function createAgentTaskHistory() {
  const cache=new Map();
  let owner=null;
  const tr=key=>t(`agentTasks.${key}`);
  function element(parent,tag,text){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;parent.append(node);return node;}
  function render({container,sessionId,agentId,executionId=""}) {
    const key=JSON.stringify([sessionId,agentId,executionId]);
    let state=cache.get(key);
    if(!state){state={rows:[],selected:"",detail:null,cursor:0,loaded:false,busy:false,error:"",ticket:0};cache.set(key,state);}
    if(cache.size>20)cache.delete(cache.keys().next().value);
    owner={container,key,state,sessionId,agentId,executionId};
    paint();
    if(!state.loaded&&!state.busy)load(false);
  }
  function paint(){
    if(!owner?.container.isConnected)return;
    const {container,state}=owner;container.replaceChildren();
    const header=element(container,"header");element(header,"h4",tr("title"));
    const refresh=element(header,"button",tr("refresh"));refresh.type="button";refresh.disabled=state.busy;
    refresh.onclick=()=>load(false);
    if(state.error){element(container,"p",state.error).className="error";return;}
    if(!state.loaded){element(container,"p",tr("loading"));return;}
    if(!state.rows.length){element(container,"p",tr("empty"));return;}
    const picker=element(container,"select");picker.setAttribute("aria-label",tr("select"));
    for(const row of state.rows){const option=element(picker,"option",`${row.title||row.id} · ${row.state||"?"}`);option.value=row.id;}
    picker.value=state.selected;picker.onchange=()=>{state.selected=picker.value;state.detail=null;detail();};
    if(state.cursor!==null){const more=element(container,"button",tr("more"));more.type="button";more.disabled=state.busy;more.onclick=()=>load(true);}
    const record=state.detail;if(!record){element(container,"p",tr("loading"));return;}
    const facts=element(container,"dl");
    for(const [field,label] of [["id","task"],["execution_id","execution"],["dispatched_by","dispatcher"],["reply_to","reportTo"],["state","state"],["plan_task_id","plan"]]){
      element(facts,"dt",tr(label));element(facts,"dd",String(record[field]||tr("unknown")));
    }
    for(const [field,label] of [["objective","objective"],["handoff","handoff"],["expected_artifacts","artifacts"],["report","report"]]){
      const disclosure=element(container,"details");element(disclosure,"summary",tr(label));
      element(disclosure,"pre",typeof record[field]==="string"?record[field]:JSON.stringify(record[field]??null,null,2));
    }
  }
  async function load(append){
    const snapshot=owner;if(!snapshot)return;
    const {state,sessionId,agentId,executionId,key}=snapshot;
    const ticket=++state.ticket;state.busy=true;state.error="";paint();
    try{
      const result=await listAgentTasks(sessionId,agentId,executionId,append?state.cursor:0);
      if(ticket!==state.ticket)return;
      state.rows=append?[...state.rows,...result.tasks]:result.tasks;
      state.cursor=result.next_cursor;state.loaded=true;
      if(!state.rows.some(row=>row.id===state.selected)){state.selected=state.rows[0]?.id||"";state.detail=null;}
    }catch(error){if(ticket===state.ticket)state.error=error.message;}
    finally{if(ticket===state.ticket)state.busy=false;}
    if(owner?.key===key){paint();if(state.selected)detail();}
  }
  async function detail(){
    const snapshot=owner;if(!snapshot)return;
    const {state,sessionId,agentId,executionId,key}=snapshot;const id=state.selected;
    if(!id)return;
    try{
      const result=await getAgentTask(sessionId,agentId,id,executionId);
      if(state.selected!==id)return;
      state.detail=result.task;
    }catch(error){if(state.selected===id)state.error=error.message;}
    if(owner?.key===key)paint();
  }
  return {render,destroy(){owner=null;cache.clear();}};
}
