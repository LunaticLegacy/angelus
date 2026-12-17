/** UI-only note index preferences; no model or persistence ownership. */
import {request} from "../runtime/backend-bridge.js";
export function initNoteIndexSettings(readSession,readAgent=()=>""){
 const root=document.createElement("section");root.className="note-index-settings";
 document.querySelector('[data-settings-panel="agent"]').append(root);
 let ticket=0;
 async function json(url,options){const response=await request(url,options);const value=await response.json();if(!response.ok)throw new Error(value.detail||"读取失败");return value;}
 async function refresh(chosen=""){
  const id=readSession();if(!id){root.textContent="选择会话后配置笔记上下文。";return;}
  const stamp=++ticket;
  try{
   const [agents,policy]=await Promise.all([json(`/api/sessions/${encodeURIComponent(id)}/agents`),json(`/api/sessions/${encodeURIComponent(id)}/note-index${chosen?`?agent=${encodeURIComponent(chosen)}`:""}`)]);
   if(stamp!==ticket)return;
   root.replaceChildren();const title=document.createElement("h3");title.textContent="笔记上下文";root.append(title);
   const target=document.createElement("select");target.setAttribute("aria-label","笔记索引设置对象");root.append(target);
   for(const row of [{id:"",name:"全局默认"},...(agents.agents||[]).filter(row=>row.id&&row.id!=="all")]){const option=document.createElement("option");option.value=row.id;option.textContent=row.name||row.id;target.append(option);}target.value=chosen;target.onchange=()=>refresh(target.value);
   for(const [scope,name] of [["agent","Agent"],["session","Session"],["global","Global"]]){
    const label=document.createElement("label");label.textContent=`${name} 笔记索引 `;const select=document.createElement("select");label.append(select);root.append(label);
    const options=chosen?[["inherit",`跟随默认：${policy.defaults[scope]?"开启":"关闭"}`],["true","开启"],["false","关闭"]]:[["true","开启"],["false","关闭"]];
    for(const [value,text] of options){const option=document.createElement("option");option.value=value;option.textContent=text;select.append(option);}
    select.value=chosen?(policy.overrides[scope]===null?"inherit":String(policy.overrides[scope])):String(policy.defaults[scope]);
    select.onchange=async()=>{select.disabled=true;try{await json(`/api/sessions/${encodeURIComponent(id)}/note-index?${chosen?`agent=${encodeURIComponent(chosen)}`:"global_default=true"}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({[scope]:select.value==="inherit"?null:select.value==="true"})});document.dispatchEvent(new Event("angelus:note-index-updated"));await refresh(chosen);}catch(error){select.disabled=false;status.textContent=error.message;}};
   }
   const status=document.createElement("p");status.textContent="下一次模型请求生效。索引仅含标题、标签和标识；正文仅主动读取或固定后注入。固定正文独立于索引开关。";root.append(status);
  }catch(error){if(stamp===ticket)root.textContent=error.message;}
 }
 new MutationObserver(()=>{if(document.getElementById("settings-dialog").open)refresh(readAgent()==="all"?"":readAgent());}).observe(document.getElementById("settings-dialog"),{attributes:true,attributeFilter:["open"]});
 return {refresh};
}
