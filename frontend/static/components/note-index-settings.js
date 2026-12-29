/** UI-only four-layer note index preferences; no model or persistence ownership. */
import {request} from "../runtime/backend-bridge.js";
import { t } from "../i18n.js";
const SCOPES=[
  ["agent","notes.indexScopeAgent"],
  ["session","notes.indexScopeSession"],
  ["project","notes.indexScopeProject"],
  ["global","notes.indexScopeGlobal"],
];

export function initNoteIndexSettings(readSession,readAgent=()=>""){
 const root=document.createElement("section");root.className="note-index-settings";
 document.querySelector('[data-settings-panel="agent"]').append(root);
 let ticket=0;let target="";
 async function json(url,options){const response=await request(url,options);const value=await response.json();if(!response.ok)throw new Error(value.detail||t("dialogs.readFailed"));return value;}
 function policyUrl(id){
 if(target&&target!=="__project__")return `/api/sessions/${encodeURIComponent(id)}/note-index?agent=${encodeURIComponent(target)}`;
 return `/api/sessions/${encodeURIComponent(id)}/note-index`;
 }
 async function refresh(next){
 const id=readSession();if(!id){root.textContent=t("notes.indexNoSession");return;}
 if(next!==undefined)target=next;
 const stamp=++ticket;
 try{
 const [agents,policy,projects]=await Promise.all([
 json(`/api/sessions/${encodeURIComponent(id)}/agents`),
 json(policyUrl(id)),
 json("/api/projects"),
 ]);
 if(stamp!==ticket)return;
 root.replaceChildren();const title=document.createElement("h3");title.textContent=t("notes.contextTitle");root.append(title);
 const select=document.createElement("select");select.setAttribute("aria-label",t("notes.indexTargetLabel"));root.append(select);
 const targets=[{id:"",name:t("settings.agentProfileGlobal")}];
 if(policy.project_id)targets.push({id:"__project__",name:t("dialog.projectGroup")});
 for(const row of (agents.agents||[]).filter(row=>row.id&&row.id!=="all"))targets.push({id:row.id,name:row.name||row.id});
 for(const row of targets){const option=document.createElement("option");option.value=row.id;option.textContent=row.name;select.append(option);}
 target=targets.some(row=>row.id===target)?target:"";
 select.value=target;select.onchange=()=>refresh(select.value);
 const projectLayer=target==="__project__";const agentLayer=!!target&&!projectLayer;
 for(const [scope,nameKey] of SCOPES){
 const label=document.createElement("label");label.dataset.noteScope=scope;label.textContent=`${t("notes.indexScopeLabel",{name:t(nameKey)})} `;
 const control=document.createElement("select");label.append(control);root.append(label);
 const inherited=policy.project_overrides?.[scope]??policy.defaults[scope];
 let options;let current;
 if(projectLayer){options=[["inherit",t("notes.inheritGlobalDefault",{state:policy.defaults[scope]?t("settings.thinkingOn"):t("settings.thinkingOff")})],["true",t("settings.thinkingOn")],["false",t("settings.thinkingOff")]];current=policy.project_overrides[scope]===null?"inherit":String(policy.project_overrides[scope]);}
 else if(agentLayer){options=[["inherit",t("notes.inheritDefault",{state:inherited?t("settings.thinkingOn"):t("settings.thinkingOff")})],["true",t("settings.thinkingOn")],["false",t("settings.thinkingOff")]];current=policy.overrides[scope]===null?"inherit":String(policy.overrides[scope]);}
 else{options=[["true",t("settings.thinkingOn")],["false",t("settings.thinkingOff")]];current=String(policy.defaults[scope]);}
 for(const [value,text] of options){const option=document.createElement("option");option.value=value;option.textContent=text;control.append(option);}
 control.value=current;
 control.onchange=async()=>{
 control.disabled=true;
 try{
 const url=projectLayer?`/api/projects/${encodeURIComponent(policy.project_id)}/note-index`:`/api/sessions/${encodeURIComponent(id)}/note-index${agentLayer?`?agent=${encodeURIComponent(target)}`:"?global_default=true"}`;
 await json(url,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({[scope]:control.value==="inherit"?null:control.value==="true"})});
 document.dispatchEvent(new Event("angelus:note-index-updated"));
 await refresh();
 }catch(error){control.disabled=false;status.textContent=error.message;}
 };
 }
 const project=(projects.projects||[]).find(item=>item.id===policy.project_id);
 if(project){
 const group=document.createElement("div");group.className="note-index-access";
 const heading=document.createElement("p");heading.textContent=t("notes.globalAccessHeading");group.append(heading);
 for(const [key,name] of [["global_notes_read",t("notes.globalRead")],["global_notes_write",t("notes.globalWrite")]]){
 const label=document.createElement("label");label.textContent=`${name} `;
 const input=document.createElement("input");input.type="checkbox";input.checked=!!project[key];label.append(input);group.append(label);
 input.onchange=async()=>{
 input.disabled=true;
 try{
 await json(`/api/projects/${encodeURIComponent(project.id)}/global-notes-access`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({[key]:input.checked})});
 document.dispatchEvent(new Event("angelus:note-index-updated"));
 await refresh();
 }catch(error){input.disabled=false;heading.textContent=error.message;}
 };
 }
 root.append(group);
 }
 const status=document.createElement("p");status.textContent=t("notes.contextStatus");root.append(status);
 }catch(error){if(stamp===ticket)root.textContent=error.message;}
 }
 new MutationObserver(()=>{if(document.getElementById("settings-dialog").open)refresh(readAgent()==="all"?"":readAgent());}).observe(document.getElementById("settings-dialog"),{attributes:true,attributeFilter:["open"]});
 return {refresh};
}
