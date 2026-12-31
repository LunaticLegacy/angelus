/** Reconcile immediate deltas with durable UTF-8 byte ranges across reconnects. */
export function createTraceStreamReader({loadHeaders,loadRange,onDelta,onError}) {
  let generation=0;
  const cursors=new Map(), pending=new Map(), recovering=new Set();
  const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
  function emit(agent,data) {
    const cursor=cursors.get(data.stream_id)||0;
    if(data.byte_end<=cursor)return true;
    if(data.byte_start>cursor)return false;
    const raw=encoder.encode(data.delta||'');
    if(raw.length!==data.byte_end-data.byte_start)throw new Error('Invalid trace byte range');
    const delta=decoder.decode(raw.slice(cursor-data.byte_start));
    cursors.set(data.stream_id,data.byte_end);
    onDelta(agent,{...data,delta,byte_start:cursor});return true;
  }
  function drain(streamId) {
    const queue=(pending.get(streamId)||[]).sort((a,b)=>a.data.byte_start-b.data.byte_start);
    while(queue.length && emit(queue[0].agent,queue[0].data))queue.shift();
    if(!queue.length)pending.delete(streamId);
  }
  async function recover(streamId) {
    if(recovering.has(streamId))return;
    recovering.add(streamId);const ticket=generation;
    try {
      for(;;) {
        const cursor=cursors.get(streamId)||0;
        const value=await loadRange(streamId,cursor);
        if(ticket!==generation)return;
        if(value.next_byte>cursor)emit(value.agent_id,{stream_id:streamId,byte_start:cursor,
          byte_end:value.next_byte,delta:value.text,channel:value.channel,round:value.round,
          invocation_id:value.invocation_id,tool_id:value.tool_id,
          call_id:value.provider_call_id||value.tool_id});
        drain(streamId);
        if(value.next_byte>=value.committed_bytes || value.next_byte===cursor)return;
      }
    } catch(error){if(ticket===generation)onError(error);}
    finally{if(ticket===generation)recovering.delete(streamId);}
  }
  function receive(agent,data) {
    if(!data.stream_id){onDelta(agent,data);return;}
    try {
      if(emit(agent,data)){drain(data.stream_id);return;}
      const queue=pending.get(data.stream_id)||[];
      if(!queue.some(item=>item.data.byte_start===data.byte_start))queue.push({agent,data:{...data}});
      // Bound queued transport memory; a later range read recovers dropped data.
      if(queue.length>256)queue.splice(0,queue.length-256);
      pending.set(data.stream_id,queue);void recover(data.stream_id);
    } catch(error){onError(error);}
  }
  async function refresh() {
    const ticket=generation;
    try {
      const value=await loadHeaders();if(ticket!==generation)return;
      await Promise.all((value.streams||[]).filter(stream=>stream.state==='open').map(stream=>recover(stream.stream_id)));
    } catch(error){if(ticket===generation)onError(error);}
  }
  return {receive,refresh,reset(){generation++;cursors.clear();pending.clear();recovering.clear();}};
}
