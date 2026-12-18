/** Attachment menu lifecycle; existing image/file handlers own picker actions. */
export function initComposerAdd({button,panel,onOpen}) {
 const close=(focus=false)=>{panel.hidden=true;button.setAttribute("aria-expanded","false");if(focus)button.focus();};
 const pointerClose=event=>{if(!panel.hidden&&!panel.contains(event.target)&&!button.contains(event.target))close();};
 const keyClose=event=>{
 if(panel.hidden)return;
 if(event.key==="Escape"){event.preventDefault();event.stopPropagation();close(true);}
 else if(["ArrowDown","ArrowUp","Home","End"].includes(event.key)&&panel.contains(event.target)){
 const items=[...panel.querySelectorAll("button:not(:disabled)")];if(!items.length)return;
 event.preventDefault();const index=items.indexOf(document.activeElement);
 const next=event.key==="Home"?0:event.key==="End"?items.length-1:(index+(event.key==="ArrowDown"?1:-1)+items.length)%items.length;
 items[next].focus();
 }else if(event.key==="Tab")close(true);
 };
 button.addEventListener("click",()=>{const open=panel.hidden;close();if(open){onOpen?.();panel.hidden=false;button.setAttribute("aria-expanded","true");panel.querySelector("button:not(:disabled)")?.focus();}});
 panel.querySelectorAll("button").forEach(item=>{item.setAttribute("role","menuitem");item.addEventListener("click",()=>close());});
 document.addEventListener("pointerdown",pointerClose);
 document.addEventListener("keydown",keyClose,true);
 const destroy=()=>{document.removeEventListener("pointerdown",pointerClose);document.removeEventListener("keydown",keyClose,true);};
 return {close,destroy};
}
