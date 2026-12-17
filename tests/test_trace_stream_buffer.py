"""Batch timer, bounded backpressure and concurrent stream isolation."""
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from angelus.modules.execution_module.trace_store import TraceStore
from angelus.modules.execution_module.trace_buffer import TraceBuffer

class TraceBufferTests(unittest.TestCase):
    def test_timer_flushes_without_another_delta(self):
        with TemporaryDirectory() as directory:
            store=TraceStore(Path(directory),create=True);store.register_execution('e')
            ids={'invocation_id':'i','trace_call_id':'c','trace_attempt_id':'a','round':1}
            store.append('e','agent:remote_request',ids,agent='a')
            buffer=TraceBuffer(store,'e',flush_interval=.01)
            record={'data':{**ids,'delta':'尾部','channel':'content'}}
            buffer.append(record)
            try:
                deadline=time.monotonic()+2
                while time.monotonic()<deadline:
                    if store.stream(record['data']['stream_id'])['text']=='尾部':break
                    time.sleep(.01)
                else:self.fail('timer did not flush tail')
            finally:buffer.close()

    def test_concurrent_agents_keep_isolated_ordered_bodies(self):
        with TemporaryDirectory() as directory:
            store=TraceStore(Path(directory),create=True);store.register_execution('e')
            ids=[]
            for worker in range(8):
                value={'invocation_id':f'i{worker}','trace_call_id':f'c{worker}','trace_attempt_id':f'a{worker}','round':1}
                store.append('e','agent:remote_request',value,agent=str(worker));ids.append(value)
            buffer=TraceBuffer(store,'e',flush_interval=60,flush_at=64)
            def write(worker):
                for index in range(20):buffer.append({'data':{**ids[worker],'channel':'content','delta':f'{worker}:{index}🙂'}})
            with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(write,range(8)))
            buffer.close()
            for header in store.stream_headers('e'):
                worker=int(header['agent_id']);expected=''.join(f'{worker}:{index}🙂' for index in range(20))
                self.assertEqual(expected,store.stream(header['stream_id'])['text'])
