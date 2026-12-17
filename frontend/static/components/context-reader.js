/** Read-only navigation of a composed request; composition and transport stay outside. */
import { t } from "../i18n.js";
import { escapeHtml } from "./dom.js?v=dom-selectors-1";

const label = key => t(`contextReader.${key}`);
function text(value) {
  if (typeof value === "string") return value;
  if (value === undefined) return "";
  return JSON.stringify(value, null, 2);
}
function messageTitle(message) {
  return ({system:label("system"),user:label("user"),assistant:label("assistant"),tool:label("toolResult")})[message.role] || String(message.role || label("message"));
}

/** Copy within the active dialog, including browsers without Clipboard API access. */
export async function copyText(value, root) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return;
    }
  } catch { /* Fall back when the browser denies asynchronous clipboard access. */ }
  const focus=document.activeElement, selection=window.getSelection();
  const ranges=selection?Array.from({length:selection.rangeCount},(_,index)=>selection.getRangeAt(index).cloneRange()):[];
  const input=document.createElement("textarea");input.value=value;input.readOnly=true;
  input.style.cssText="position:fixed;opacity:0;pointer-events:none;left:0;top:0";
  root.appendChild(input);
  try {
    input.focus({preventScroll:true});input.select();
    if(!document.execCommand("copy"))throw new Error("copy failed");
  } finally {
    input.remove();focus?.focus({preventScroll:true});
    if(selection){selection.removeAllRanges();for(const range of ranges)selection.addRange(range);}
  }
}

export function createContextReader({ root, load }) {
  let serial = 0, payload = null, entries = [], selected = "", query = "", loading = false, updated = false, updateSequence = 0, copying = false;
  const q = name => root.querySelector(`[data-cr="${name}"]`);
  root.innerHTML = `<header class="context-reader-head"><div><h3 data-cr="heading"></h3><p data-cr="note"></p></div><button type="button" data-cr="refresh"></button></header>
    <div data-cr="stats" class="context-request-stats"></div><p data-cr="feedback" class="context-reader-feedback" role="status"></p>
    <div class="context-reader-columns"><nav class="context-reader-nav"><input type="search" data-cr="search" /><div data-cr="list" class="context-reader-list"></div></nav>
    <article class="context-reader-detail"><header><h4 data-cr="title"></h4><p data-cr="meta"></p></header><div data-cr="body" class="context-reader-body" tabindex="0"></div></article></div>
    <footer class="context-reader-footer"><details data-cr="parameters"><summary></summary><pre></pre></details><details data-cr="raw"><summary></summary><div class="context-reader-copy"><button type="button" data-cr="copy"></button><span data-cr="copy-status" role="status"></span></div><pre id="context-prompt-preview"></pre></details><details data-cr="metadata"><summary></summary><pre></pre></details></footer>`;
  function chrome() {
    q("heading").textContent=label("heading");q("note").textContent=label("note");
    q("refresh").textContent=label(loading?"loading":updated?"refreshUpdated":"refresh");q("refresh").disabled=loading||copying;
    q("search").placeholder=label("search");q("search").setAttribute("aria-label",label("search"));
    q("list").setAttribute("aria-label",label("directory"));
    for (const name of ["parameters","raw","metadata"]) q(name).querySelector("summary").textContent=label(name);
    q("copy").textContent=label(copying?"copying":"copy");q("copy").disabled=copying||loading||!payload?.request;
  }
  function buildEntries() {
    const request=payload?.request;
    entries=Array.isArray(request?.messages)?request.messages.map((message,index)=>({
      key:`message:${index}`,title:messageTitle(message),value:message,index,
      source:payload.message_metadata?.find(row=>Number(row.index)===index)?.source || `request.messages[${index}]`,
    })):[];
    if(Array.isArray(request?.tools)&&request.tools.length) {
      // Tool schemas are a separate request field, alongside ordered messages.
      const firstMessage=entries.findIndex(entry=>entry.value.role!=="system");
      entries.splice(firstMessage<0?entries.length:firstMessage,0,{key:"tools",title:`${label("tools")} · ${request.tools.length}`,value:request.tools,source:"request.tools"});
    }
  }
  function renderList() {
    const needle=query.trim().toLocaleLowerCase();q("list").replaceChildren();
    const matches=entries.filter(entry=>`${entry.title} ${entry.source} ${text(entry.value)}`.toLocaleLowerCase().includes(needle));
    for(const entry of matches){
      const button=document.createElement("button");button.type="button";button.dataset.contextEntry=entry.key;
      button.className="context-reader-item";button.setAttribute("aria-pressed",String(entry.key===selected));
      const title=document.createElement("strong");title.textContent=`${entry.index===undefined?"":`${entry.index+1}. `}${entry.title}`;
      const preview=document.createElement("span");preview.textContent=text(entry.value.content ?? entry.value).replace(/\s+/g," ").slice(0,100);
      const size=document.createElement("small");size.textContent=`${text(entry.value).length.toLocaleString()} ${label("characters")}`;
      button.append(title,preview,size);button.addEventListener("click",()=>{selected=entry.key;renderList();renderBody(false);});q("list").appendChild(button);
    }
    if(!matches.length){const empty=document.createElement("p");empty.className="empty";empty.textContent=label(entries.length?"noMatches":"empty");q("list").appendChild(empty);}
  }
  function renderBody(preserve) {
    const body=q("body"),scroll=preserve?body.scrollTop:0,entry=entries.find(item=>item.key===selected);
    q("title").textContent=entry?.title||label("empty");q("meta").textContent=entry?`${entry.source} · ${text(entry.value).length.toLocaleString()} ${label("characters")}`:"";
    body.replaceChildren();
    function block(title,value){const section=document.createElement("section"),heading=document.createElement("h5"),pre=document.createElement("pre");heading.textContent=title;pre.textContent=text(value);section.append(heading,pre);body.appendChild(section);}
    if(entry?.key==="tools"){
      for(const tool of entry.value)block(tool.function?.name||tool.name||label("toolSchema"),tool);
    }else if(entry){
      const message=entry.value;
      if(Array.isArray(message.content)){
        for(const part of message.content)block(part.type||label("content"),part.text??part);
      }else if(message.content!==undefined&&message.content!==null)block(label("content"),message.content);
      for(const [key,value] of Object.entries(message)) if(!["role","content"].includes(key)&&value!==null&&value!==undefined)block(key,value);
      if(!body.childElementCount)block(label("content"),label("emptyContent"));
    }
    body.scrollTop=scroll;
  }
  function render(preserve=true) {
    chrome();buildEntries();if(!entries.some(entry=>entry.key===selected))selected=entries[0]?.key||"";
    renderList();renderBody(preserve);
    const request=payload?.request,stats=payload?.stats;
    q("stats").innerHTML=request?`<span>${escapeHtml(label("messages"))} <b>${request.messages?.length||0}</b></span><span>${escapeHtml(label("tools"))} <b>${request.tools?.length||0}</b></span><span>${escapeHtml(label("requestLength"))} <b>${Number(stats?.characters||0).toLocaleString()}</b> ${escapeHtml(label("characters"))}</span>`:"";
    q("parameters").querySelector("pre").textContent=request?text(Object.fromEntries(Object.entries(request).filter(([key])=>!["messages","tools"].includes(key)))):"";
    q("raw").querySelector("pre").textContent=request?text(request):"";
    q("metadata").querySelector("pre").textContent=text(payload?.metadata||[]);
    q("feedback").textContent=updated?label("updated"):"";
    q("copy-status").textContent="";
  }
  async function refresh() {
    if(loading||copying)return;
    const ticket=++serial, updatesAtStart=updateSequence;loading=true;chrome();q("feedback").textContent=label("loading");
    const positions={body:q("body").scrollTop,list:q("list").scrollTop,raw:q("raw").querySelector("pre").scrollTop};
    try{
      const result=await load();if(ticket!==serial)return;
      if(!result?.request)throw new Error(label("unavailable"));
      payload=result;updated=updateSequence!==updatesAtStart;render();q("body").scrollTop=positions.body;q("list").scrollTop=positions.list;q("raw").querySelector("pre").scrollTop=positions.raw;
    }catch(error){if(ticket===serial)q("feedback").textContent=`${label("failed")}${error.message}`;
    }finally{if(ticket===serial){loading=false;chrome();}}
  }
  function reset(){serial++;loading=false;copying=false;payload=null;entries=[];selected="";query="";updated=false;q("search").value="";q("copy-status").textContent="";for(const name of ["parameters","raw","metadata"])q(name).open=false;render(false);q("list").scrollTop=0;}
  q("copy").addEventListener("click",async()=>{
    if(!payload?.request||copying||loading)return;
    const ticket=serial,value=text(payload.request);copying=true;q("copy-status").textContent="";chrome();
    try{await copyText(value,root);if(ticket===serial)q("copy-status").textContent=label("copied");}
    catch{if(ticket===serial)q("copy-status").textContent=label("copyFailed");}
    finally{if(ticket===serial){copying=false;chrome();}}
  });
  q("search").addEventListener("input",()=>{query=q("search").value;renderList();});
  q("refresh").addEventListener("click",refresh);
  reset();
  return {reset,refresh,markUpdated(){updateSequence++;updated=true;chrome();q("feedback").textContent=label("updated");},localeChanged(){render();}};
}
