import assert from 'node:assert/strict';
import {createTraceStreamReader} from '../frontend/static/runtime/trace-stream-reader.js';
const emitted=[],errors=[];let raw='你好🙂';
const bytes=new TextEncoder().encode(raw);
const reader=createTraceStreamReader({
  loadHeaders:async()=>({streams:[{stream_id:'s',state:'open'}]}),
  loadRange:async(_id,cursor)=>({agent_id:'worker',round:1,channel:'content',text:new TextDecoder().decode(bytes.slice(cursor)),next_byte:bytes.length,committed_bytes:bytes.length}),
  onDelta:(agent,data)=>emitted.push([agent,data.delta]),onError:error=>errors.push(error),
});
reader.receive('worker',{stream_id:'s',byte_start:0,byte_end:3,delta:'你'});
await reader.refresh();
reader.receive('worker',{stream_id:'s',byte_start:3,byte_end:10,delta:'好🙂'});
assert.deepEqual(emitted,[['worker','你'],['worker','好🙂']]);assert.equal(errors.length,0);
reader.reset();emitted.length=0;
reader.receive('worker',{stream_id:'s',byte_start:6,byte_end:10,delta:'🙂'});
await new Promise(resolve=>setTimeout(resolve,0));
assert.deepEqual(emitted,[['worker',raw]]);assert.equal(errors.length,0);
let resolve;const stale=[];
const resetReader=createTraceStreamReader({loadHeaders:()=>new Promise(done=>resolve=done),loadRange:async()=>{throw new Error('stale read');},onDelta:()=>stale.push(1),onError:()=>stale.push(2)});
const read=resetReader.refresh();resetReader.reset();resolve({streams:[{stream_id:'s',state:'open'}]});await read;
assert.deepEqual(stale,[]);
console.log('PASS: UTF-8 offsets, overlap/reconnect dedup, missing prefix recovery, stale Session response rejection');
