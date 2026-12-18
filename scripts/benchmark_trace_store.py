"""Synthetic repeated-history disk comparison. Temporary data, no model/network."""
import json
import random
import string
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from angelus.modules.execution_module.trace_store import TraceStore
from angelus.modules.execution_module.trace_buffer import TraceBuffer


def main():
    rng=random.Random(17)
    def text(size):return ''.join(rng.choices(string.ascii_letters+' 中文',k=size))
    history=[{'role':'system','content':text(10000)},{'role':'user','content':text(2000)}]
    tools=[{'type':'function','function':{'name':'read','description':text(500),'parameters':{}}}]
    legacy_bytes=0;deltas=0;rounds=80
    def count(value):
        nonlocal legacy_bytes
        legacy_bytes+=len((json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n').encode())
    with tempfile.TemporaryDirectory(prefix='trace-benchmark-') as directory:
        root=Path(directory);store=TraceStore(root,'benchmark',create=True);store.register_execution('e')
        buffer=TraceBuffer(store,'e');started=time.perf_counter()
        for index in range(rounds):
            ids={'invocation_id':'i','trace_call_id':f'c{index}','trace_attempt_id':f'a{index}','round':index+1}
            request={'model':'fake','messages':list(history),'tools':tools,'stream':True}
            store.append('e','agent:llm_request',{**{k:v for k,v in ids.items() if k!='trace_attempt_id'},'system_prompt':history[0]['content'],'tools':tools},agent='coordinator')
            store.append('e','agent:remote_request',{**ids,'request_snapshot':request},agent='coordinator')
            count({'execution_id':'e','type':'agent:remote_request','agent':'coordinator','timestamp':1234,
                   'data':{'round':index+1,'request_content':{'model':'fake','messages':request['messages']}}})
            response=text(2000)
            for start in range(0,len(response),20):
                data={**ids,'channel':'content','delta':response[start:start+20]}
                record={'event':'lifecycle','type':'agent:stream_delta','agent':'coordinator','message':'Streamed model delta','usage':{},'data':data,'ephemeral':True,'ephemeral_sequence':deltas+1,'stream_sequence':deltas+1,'stream_timestamp':1234}
                buffer.append(record);count(record);deltas+=1
            buffer.flush()
            tool={'trace_tool_id':f't{index}','call_id':f'provider{index}','name':'read','args':{'path':str(index)}}
            store.append('e','agent:model_response',{**ids,'assistant_content':response,'reasoning_content':'','tool_calls':[tool],'usage':{'input':10,'output':20,'total':30}},agent='coordinator')
            completed={**tool,'result':text(1000),'ok':True}
            store.append('e','agent:tools_completed',{**ids,'tool_calls':[completed]},agent='coordinator')
            count({'execution_id':'e','type':'agent:tools_completed','data':{'round':index+1,'tool_calls':[completed]}})
            count({'execution_id':'e','type':'agent:llm_request','data':{'round':index+1,'system_prompt':history[0]['content'],'tools':tools}})
            count({'execution_id':'e','type':'agent:round','data':{'round':index+1,'assistant_content':response,'tool_calls':[tool]}})
            store.append('e','agent:round',{**ids,'assistant_content':response,'tool_calls':[tool]},agent='coordinator')
            history.append({'role':'assistant','content':response})
        buffer.close();store.append('e','agent:complete',{'invocation_id':'i'},agent='coordinator');store.append('e','execution_completed',{})
        assert store.request('a0')['request']['messages'][0]==history[0]
        elapsed=time.perf_counter()-started
        with store.connection() as db:
            blocks=db.execute('SELECT COUNT(*) FROM content_blocks').fetchone()[0]
            events=db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
            nodes=db.execute('SELECT COUNT(*) FROM request_nodes').fetchone()[0]
            event_contents=db.execute('SELECT COUNT(*) FROM event_contents').fetchone()[0]
            chunks=db.execute('SELECT COUNT(*) FROM stream_chunks').fetchone()[0]
            assert not db.execute('PRAGMA foreign_key_check').fetchall()
        size=sum(path.stat().st_size for path in root.iterdir() if path.is_file())
        print(json.dumps({'fixture':'80 rounds, repeated growing history, 8000 streamed deltas, tool results',
                          'legacy_envelopes_bytes':legacy_bytes,'trace_v2_all_files_bytes':size,
                          'reduction_percent':round(100*(1-size/legacy_bytes),2),'elapsed_seconds':round(elapsed,3),
                          'content_blocks':blocks,'events':events,'request_nodes':nodes,
                          'event_contents':event_contents,'remaining_stream_chunks':chunks},ensure_ascii=False))

if __name__=='__main__':main()
