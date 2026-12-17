/** Read-only call ledger navigation; APIs and execution ownership stay outside. */
import { copyText } from "./context-reader.js?v=trace-1";
import { t, currentLocale } from "../i18n.js";

const l = (key, values) => t(`callReader.${key}`, values);
const number = value => Number(value || 0).toLocaleString(currentLocale());
const show = value => typeof value === "string" ? value : JSON.stringify(value, null, 2);
function timestamp(value) {
  return Number(value)>0 ? new Date(Number(value)*1000).toLocaleString(currentLocale()) : "—";
}
function duration(record) {
  const value=record.round_duration_ms ?? record.model_duration_ms;
  return typeof value === "number" ? `${number(Math.round(value))} ms` : "—";
}
function title(record) {
  if(record.kind!=="internal") return l("round",{round:record.round});
  const kind=String(record.internal_kind||"");
  return ({compaction:l("compaction"),query:l("query"),extraction:l("extraction")})[kind] || kind || l("internal");
}

export function createCallReader({root, load, loadDetail, loadRequest}) {
  let serial=0, updateSequence=0, executionId="", ledger=null, attempts=[], selected="", pane="input", filter="all", query="", loading=false, updated=false, error="";
  let detailSerial=0; const details=new Map(), pending=new Set();
  const q=name=>root.querySelector(`[data-cl="${name}"]`);
  root.innerHTML=`<header class="call-reader-head"><label><span data-cl="execution-label"></span><select data-cl="execution"></select></label><button data-cl="refresh" type="button"></button></header>
    <div class="call-reader-summary"><p data-cl="counts"></p><p data-cl="usage"></p><small data-cl="scope"></small></div>
    <p data-cl="feedback" class="context-reader-feedback" role="status"></p>
    <div class="call-reader-controls"><div data-cl="filters" role="group"></div><input data-cl="search" type="search" /></div>
    <div class="context-reader-columns"><nav class="context-reader-nav"><div data-cl="list" class="context-reader-list"></div></nav>
    <article class="context-reader-detail"><header><h4 data-cl="title"></h4><p data-cl="meta"></p><div class="call-reader-tabs" data-cl="tabs" role="tablist"></div></header><div data-cl="body" class="context-reader-body" tabindex="0"></div></article></div>
    <footer class="context-reader-footer"><details data-cl="config"><summary></summary><div data-cl="config-body"></div></details></footer>`;
  function matching() {
    const needle=query.trim().toLocaleLowerCase();
    return (ledger?.calls||[]).slice().reverse().filter(record=>
      (filter==="all"||record.kind===filter) && `${title(record)} ${record.round??""} ${record.model||""} ${(record.tool_names||[]).join(" ")} ${(record.tool_calls||[]).map(tool=>tool.name).join(" ")} ${record.internal_kind||""} ${record.message||""}`.toLocaleLowerCase().includes(needle));
  }
  function chrome() {
    q("execution-label").textContent=l("execution");q("execution").setAttribute("aria-label",l("execution"));
    const select=q("execution");select.replaceChildren(new Option(l("current"),""));
    for(const attempt of attempts)select.add(new Option(`${l("attempt",{attempt:attempt.attempt??"—"})} · ${timestamp(attempt.started_at)} · ${attempt.execution_id}`,attempt.execution_id));
    if(executionId&&![...select.options].some(option=>option.value===executionId))select.add(new Option(executionId,executionId));
    select.value=executionId;
    q("refresh").textContent=l(loading?"loading":updated?"refreshUpdated":"refresh");q("refresh").disabled=loading;
    q("search").placeholder=l("search");q("search").setAttribute("aria-label",l("search"));
    q("list").setAttribute("aria-label",l("directory"));q("filters").setAttribute("aria-label",l("filter"));
    q("filters").replaceChildren();
    for(const kind of ["all","primary","internal"]){
      const button=document.createElement("button");button.type="button";button.dataset.callFilter=kind;button.textContent=l(kind);button.setAttribute("aria-pressed",String(kind===filter));
      button.addEventListener("click",()=>{filter=kind;render();q("filters").querySelector(`[data-call-filter="${kind}"]`).focus();});q("filters").appendChild(button);
    }
    q("config").querySelector("summary").textContent=l("config");
  }
  function renderSummary() {
    const stats=ledger?.stats,usage=stats?.usage;
    q("counts").textContent=stats?l("counts",{primary:number(stats.primary),internal:number(stats.internal),retries:number(stats.retries)}):"";
    q("usage").textContent=usage?l("usage",{input:number(usage.input),output:number(usage.output),cached:number(usage.cached),reasoning:number(usage.reasoning),total:number(usage.total)}):"";
    q("scope").textContent=ledger?`${l("scope")} · ${ledger.execution_id||l("noExecution")}${ledger.has_more?` · ${l("window",{shown:ledger.calls.length,total:stats?.total||0})}`:""}`:"";
    q("feedback").textContent=error|| (loading?l("loading"):updated?l("updated"):"");
  }
  function renderList() {
    const previous=selected,records=matching();if(!records.some(record=>record.id===selected))selected=records[0]?.id||"";
    q("list").replaceChildren();
    for(const record of records){
      const button=document.createElement("button");button.type="button";button.className="context-reader-item";button.dataset.callId=record.id;button.dataset.callKind=record.kind;
      button.setAttribute("aria-pressed",String(record.id===selected));
      const heading=document.createElement("strong"),summary=document.createElement("span"),info=document.createElement("small");
      heading.textContent=`${title(record)}${record.model?` · ${record.model}`:""}`;
      summary.textContent=record.kind==="internal"?record.message||l("internal"):l("row",{duration:duration(record),usage:record.usage?number(record.usage.total):"—",tools:record.tool_names?.length||record.tool_calls?.length||0});
      info.textContent=timestamp(record.timestamp);button.append(heading,summary,info);
      button.addEventListener("click",()=>{selected=record.id;renderList();renderBody(false);});q("list").appendChild(button);
    }
    if(!records.length){const empty=document.createElement("p");empty.className="empty";empty.textContent=l(ledger?.calls?.length?"noMatches":"empty");q("list").appendChild(empty);}
    return previous===selected;
  }
  function block(target, heading, value) {
    const section=document.createElement("section"),h=document.createElement("h5"),pre=document.createElement("pre");
    h.textContent=heading;pre.textContent=show(value)??"";section.append(h,pre);target.appendChild(section);
  }
  function preview(target,heading,value) {
    if(!value)return false;
    const meta=[value.truncated?l("truncated",{characters:number(value.characters)}):value.characters?l("characters",{characters:number(value.characters)}):"",value.image_count?l("images",{count:value.image_count}):""].filter(Boolean).join(" · ");
    block(target,`${heading}${meta?` · ${meta}`:""}`,value.text||l("emptyText"));return true;
  }
  function renderBody(preserve=true) {
    const base=(ledger?.calls||[]).find(item=>item.id===selected);
    const record=base?{...base,...details.get(base.id)}:null;
    const body=q("body"),scroll=preserve?body.scrollTop:0;
    if(base && loadDetail && !details.has(base.id) && !pending.has(base.id)) {
      const id=base.id, ticket=detailSerial; pending.add(id);
      loadDetail(id).then(value=>{if(ticket!==detailSerial)return;details.set(id,value);if(selected===id)renderBody();})
        .catch(failure=>{if(ticket===detailSerial&&selected===id){error=`${l("loadFailed")}${failure.message}`;renderSummary();}})
        .finally(()=>{if(ticket===detailSerial)pending.delete(id);});
    }
    q("title").textContent=record?`${title(record)} · ${l(record.kind==="internal"?"internal":"primary")}`:l("choose");
    q("meta").textContent=record?[record.model,timestamp(record.timestamp),record.kind!=="internal"?l("attempts",{attempts:record.attempts||0,retries:record.retries||0}):""].filter(Boolean).join(" · "):"";
    q("tabs").replaceChildren();
    for(const kind of ["input","output","tools","details"]){
      const button=document.createElement("button");button.type="button";button.role="tab";button.id=`call-pane-${kind}`;button.dataset.callPane=kind;button.textContent=l(kind);button.setAttribute("aria-selected",String(pane===kind));button.tabIndex=pane===kind?0:-1;
      button.setAttribute("aria-controls","call-reader-body");button.addEventListener("click",()=>{pane=kind;renderBody(false);q("tabs").querySelector(`[data-call-pane="${kind}"]`).focus();});
      button.addEventListener("keydown",event=>{if(!["ArrowLeft","ArrowRight","Home","End"].includes(event.key))return;event.preventDefault();const tabs=[...q("tabs").children],index=tabs.indexOf(button);tabs[event.key==="Home"?0:event.key==="End"?3:(index+(event.key==="ArrowRight"?1:3))%4].click();});q("tabs").appendChild(button);
    }
    body.id="call-reader-body";body.role="tabpanel";body.setAttribute("aria-labelledby",`call-pane-${pane}`);body.replaceChildren();
    if(record){
      if(pane==="details"){
        const omitted=["input_message","request_messages","assistant_content","reasoning_content","tool_calls","tool_results"];
        block(body,l("details"),Object.fromEntries(Object.entries(record).filter(([key])=>!omitted.includes(key))));
      }else if(record.kind==="internal" && !record.dispatches){
        block(body,l("internal"),record.message||title(record));block(body,l("notRecorded"),l("internalNote"));
      }else if(pane==="input"){
        if(record.request_omitted_messages)block(body,l("omittedTitle"),l("omitted",{count:record.request_omitted_messages}));
        if(record.request_messages?.length)record.request_messages.forEach((message,index)=>preview(body,`${index+1}. ${message.role}`,message));
        else preview(body,l("input"),record.input_message);
      }else if(pane==="output"){
        preview(body,l("assistant"),record.assistant_content);preview(body,l("reasoning"),record.reasoning_content);
        for(const part of record.stream_previews||[])block(body,`${l('interruptedPrefix')} · ${part.channel}`,part.text);
      }else{
        for(const tool of record.tool_calls||[])preview(body,`${l("arguments")} · ${tool.name}`,tool.args);
        for(const tool of record.tool_results||[])preview(body,`${l("result")} · ${tool.name}${tool.ok===false?` · ${l("failed")}`:""}`,tool.result);
        if(!body.childElementCount&&record.tool_names?.length)block(body,l("tools"),record.tool_names.join("\n"));
      }
      if(record.request_id && loadRequest && pane==='input') {
        const button=document.createElement('button');button.type='button';button.textContent=l('copyRequest');
        button.addEventListener('click',async()=>{
          const ticket=detailSerial;button.disabled=true;
          try {
            const value=await loadRequest(record.request_id);
            if(ticket!==detailSerial)return;
            if(value.completeness!=='complete')throw new Error(l('partialRequest'));
            await copyText(JSON.stringify(value.request,null,2),root);button.textContent=l('copied');
          } catch(failure){if(ticket===detailSerial){error=`${l('loadFailed')}${failure.message}`;renderSummary();}}
          finally{button.disabled=false;}
        });body.append(button);
      }
      if(!body.childElementCount)block(body,l("notRecorded"),pending.has(record.id)?l('loading'):l("missingContent"));
    }
    body.scrollTop=scroll;
  }
  function renderConfig() {
    const target=q("config-body"),config=ledger?.request_config;target.replaceChildren();
    if(!config){block(target,l("config"),l("noConfig"));return;}
    const {system_prompt,message,tools,...parameters}=config;block(target,l("parameters"),parameters);
    preview(target,l("system"),system_prompt);preview(target,l("firstMessage"),message);
    for(const tool of tools||[])preview(target,`${l("toolDescription")} · ${tool.name}`,tool.description);
  }
  function render() {chrome();renderSummary();const preserve=renderList();renderBody(preserve);renderConfig();}
  async function refresh() {
    const ticket=++serial, requested=executionId, updatesAtStart=updateSequence;
    loading=true;error="";chrome();renderSummary();
    const positions={list:q("list").scrollTop,body:q("body").scrollTop};
    try{
      const result=await load(requested);if(ticket!==serial)return;
      detailSerial++;details.clear();pending.clear();ledger=result.ledger;attempts=result.attempts||[];updated=updateSequence!==updatesAtStart;render();
      q("list").scrollTop=positions.list;q("body").scrollTop=positions.body;
    }catch(failure){if(ticket===serial){error=`${l("loadFailed")}${failure.message}`;renderSummary();}}
    finally{if(ticket===serial){loading=false;chrome();renderSummary();}}
  }
  function reset(){serial++;detailSerial++;details.clear();pending.clear();executionId="";ledger=null;attempts=[];selected="";pane="input";filter="all";query="";loading=false;updated=false;error="";q("search").value="";q("config").open=false;render();q("list").scrollTop=0;q("body").scrollTop=0;}
  q("execution").addEventListener("change",()=>{detailSerial++;details.clear();pending.clear();executionId=q("execution").value;ledger=null;selected="";updated=false;error="";render();q("list").scrollTop=0;q("body").scrollTop=0;refresh();});
  q("refresh").addEventListener("click",refresh);
  q("search").addEventListener("input",()=>{query=q("search").value;const preserve=renderList();renderBody(preserve);});
  reset();
  return {reset,refresh,markUpdated(){if(!executionId){updateSequence++;updated=true;chrome();renderSummary();}},localeChanged:render};
}
