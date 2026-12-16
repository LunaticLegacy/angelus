/** Pure, accessible Agent DAG view. No network, persistence or scheduling. */
import { agentIdentity } from "./agent-identity.js";
import { t } from "../i18n.js";
const ns="http://www.w3.org/2000/svg";
let sequence=0;
export function createAgentGraphView({container,onSelect}) {
  const markerId=`agent-arrow-${++sequence}`;
  const events=new AbortController();
  let pressed=false,pending=null,frame=null;
  container.addEventListener("pointerdown",event=>{
    if(event.button===0&&event.target.closest("[data-agent-node],.agent-graph-edge"))pressed=true;
  },{signal:events.signal});
  const release=()=>{
    pressed=false;
    // The native click follows pointerup. Keep its original target alive.
    if(frame!==null)cancelAnimationFrame(frame);
    frame=requestAnimationFrame(()=>{frame=null;if(!pressed&&pending){const next=pending;pending=null;render(next);}});
  };
  window.addEventListener("pointerup",release,{signal:events.signal});
  window.addEventListener("pointercancel",release,{signal:events.signal});
  window.addEventListener("blur",release,{signal:events.signal});
  function render({nodes=[],edges=[],selection=null,query="",runtime=false}) {
    if(pressed){pending={nodes,edges,selection,query,runtime};return;}
    pending=null;
    container.replaceChildren();
    const agents=nodes.filter(node=>node?.id && (!node.kind || node.kind==="agent"));
    const ids=new Set(agents.map(node=>node.id));
    const normalized=edges.map(edge=>({...edge,source:edge.source??edge.source_id,target:edge.target??edge.target_id,kind:edge.kind||"dependency"}))
      .filter(edge=>ids.has(edge.source)&&ids.has(edge.target));
    // Delegation is explicit; dependency edges never invent parenthood.
    if(runtime) for(const node of agents) {
      const parent=node.parent_id||node.parent;
      if(ids.has(parent)&&parent!==node.id&&!normalized.some(e=>e.kind==="delegation"&&e.source===parent&&e.target===node.id))
        normalized.push({source:parent,target:node.id,kind:"delegation"});
    }
    if(!agents.length) {const empty=document.createElement("p");empty.className="agent-workspace-empty";empty.textContent=t("agentEditor.noGraph");container.appendChild(empty);return;}
    const ranks=Object.fromEntries(agents.map(node=>[node.id,0]));
    const dependencies=normalized.filter(edge=>edge.kind==="dependency");
    for(let pass=0;pass<agents.length;pass++) {
      let changed=false;
      for(const edge of dependencies) if(ranks[edge.target]<ranks[edge.source]+1) {
        ranks[edge.target]=Math.min(agents.length,ranks[edge.source]+1);changed=true;
      }
      if(!changed)break;
    }
    const columns={};
    for(const node of agents)(columns[ranks[node.id]]??=[]).push(node);
    const max=Math.max(...Object.values(ranks)),width=Math.max(container.clientWidth || 700,(max+1)*220+60),height=Math.max(460,...Object.values(columns).map(rows=>rows.length*125+60));
    const stage=document.createElement("div");stage.className="agent-graph-stage";stage.style.width=`${width}px`;stage.style.height=`${height}px`;container.appendChild(stage);
    const positions={};
    for(const [rank,rows]of Object.entries(columns)) rows.forEach((node,index)=>positions[node.id]=[110+Number(rank)*(width-220)/Math.max(1,max),(index+1)*height/(rows.length+1)]);
    const svg=document.createElementNS(ns,"svg");svg.setAttribute("width",String(width));svg.setAttribute("height",String(height));svg.setAttribute("aria-label",t("agentEditor.edges"));
    const defs=document.createElementNS(ns,"defs"),marker=document.createElementNS(ns,"marker");
    for(const [key,value]of Object.entries({id:markerId,viewBox:"0 0 10 10",refX:"9",refY:"5",markerWidth:"6",markerHeight:"6",orient:"auto-start-reverse"}))marker.setAttribute(key,value);
    const triangle=document.createElementNS(ns,"path");triangle.setAttribute("d","M0 0 L10 5 L0 10z");triangle.classList.add("agent-arrow-head");marker.appendChild(triangle);defs.appendChild(marker);svg.appendChild(defs);
    for(const edge of normalized) {
      const [x,y]=positions[edge.source],[tx,ty]=positions[edge.target],mid=(x+tx)/2;
      const path=document.createElementNS(ns,"path");path.setAttribute("d",`M${x+80},${y} C${mid},${y} ${mid},${ty} ${tx-80},${ty}`);
      path.setAttribute("class",`agent-graph-edge ${edge.kind==="delegation"?"delegation":"dependency"}${selection?.kind==="edge"&&selection.source===edge.source&&selection.target===edge.target&&selection.edgeKind===edge.kind?" selected":""}`);
      path.setAttribute("marker-end",`url(#${markerId})`);path.setAttribute("tabindex","0");path.setAttribute("role","button");
      path.setAttribute("aria-label",`${edge.source} → ${edge.target} · ${t(edge.kind==="delegation"?"agentEditor.delegation":"agentEditor.dependency")}`);
      const pick=()=>onSelect({kind:"edge",source:edge.source,target:edge.target,edgeKind:edge.kind});path.addEventListener("click",pick);path.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();pick();}});svg.appendChild(path);
    }
    stage.appendChild(svg);
    for(const node of agents) {
      const button=document.createElement("button");button.type="button";button.className=`agent-graph-node${selection?.kind==="node"&&selection.id===node.id?" selected":""}`;
      button.dataset.agentNode=node.id;button.style.left=`${positions[node.id][0]}px`;button.style.top=`${positions[node.id][1]}px`;
      button.setAttribute("aria-pressed",String(selection?.kind==="node"&&selection.id===node.id));
      const heading=document.createElement("strong");heading.textContent=node.id;button.appendChild(heading);
      const role=document.createElement("small");const identity=agentIdentity(node,normalized);role.textContent=`${identity.roleLabel} · ${identity.originLabel}`;button.appendChild(role);
      const status=document.createElement("span");
      const state=typeof node.state==="object" ? node.state?.status : node.state;
      status.textContent=runtime ? t(`agentEditor.state.${state||"unknown"}`) : node.mapper ? `${t("agentEditor.mapper")}: ${node.mapper}` : t("agentEditor.defaultInput");
      if(status.textContent.startsWith("agentEditor.state."))status.textContent=String(state || t("agentEditor.unknown"));
      if(!runtime&&node.id!=="coordinator"&&!normalized.some(edge=>edge.source===node.id||edge.target===node.id))status.textContent=t("agentEditor.unconnected");
      status.className="agent-graph-node-status";button.appendChild(status);
      if(node.task_id){const task=document.createElement("small");task.textContent=String(node.task_id);button.appendChild(task);}
      if(query&&!node.id.toLowerCase().includes(query.toLowerCase()))button.classList.add("dimmed");
      button.addEventListener("click",()=>onSelect({kind:"node",id:node.id}));stage.appendChild(button);
    }
  }
  function focusNode(id){const node=[...container.querySelectorAll("[data-agent-node]")].find(node=>node.dataset.agentNode===id);node?.scrollIntoView({block:"nearest",inline:"nearest"});node?.focus();}
  return {render,focusNode,destroy(){events.abort();if(frame!==null)cancelAnimationFrame(frame);pending=null;pressed=false;}};
}
