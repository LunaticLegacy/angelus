"""Trace v2 contract tests: temporary databases, no network or real Session data."""
import concurrent.futures
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from angelus.modules.execution_module.trace_store import TraceStore, TEXT, JSON, canonical
from angelus.modules.execution_module.trace_buffer import TraceBuffer
from angelus.modules.execution_module.execution_attempt import ExecutionAttempt
from angelus.modules.execution_module.reconcile import reconcile_interrupted_attempts


class TraceStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=TraceStore(self.root,'session',create=True);self.store.register_execution('e')
        self.ids={'invocation_id':'i','trace_call_id':'c','trace_attempt_id':'a','round':1}
        self.request={'model':'m','messages':[{'role':'system','content':'系统'}, {'role':'user','content':'你好'}], 'tools':[{'type':'function','function':{'name':'read','parameters':{}}}], 'stream':True}
    def tearDown(self):self.tmp.cleanup()
    def dispatch(self,ids=None,request=None):
        self.store.append('e','agent:remote_request',{**(ids or self.ids),'request_snapshot':request or self.request},agent='agent')
    def scalar(self,sql):
        with self.store.connection() as db:return db.execute(sql).fetchone()[0]
    def buffer(self,**options):return TraceBuffer(self.store,'e',**options)
    def delta(self,text='你好',**extra):return {'data':{**self.ids,'channel':'content','delta':text,**extra}}

    def test_read_missing_does_not_create_and_legacy_is_explicit(self):
        root=self.root/'empty';root.mkdir()
        self.assertFalse(TraceStore(root).available);self.assertEqual([],list(root.iterdir()))
        old=root/'executions'/'old';old.mkdir(parents=True);(old/'execution.events.ndjson').write_text('{}\n')
        with self.assertRaisesRegex(ValueError,'legacy'):TraceStore(root)
    def test_owner_and_version_are_checked(self):
        with self.assertRaisesRegex(ValueError,'another Session'):TraceStore(self.root,'other')
        with self.store.connection(write=True) as db:db.execute('PRAGMA user_version=999')
        with self.assertRaisesRegex(ValueError,'version'):TraceStore(self.root)
    def test_request_roundtrip_order_and_cross_round_dedup(self):
        self.dispatch()
        next_ids={**self.ids,'trace_call_id':'c2','trace_attempt_id':'a2','round':2}
        self.dispatch(next_ids)
        self.assertEqual(self.request,self.store.request('a')['request'])
        self.assertEqual(3,self.scalar('SELECT COUNT(*) FROM request_nodes'))
        self.assertEqual(4,self.scalar('SELECT COUNT(*) FROM content_blocks'))
        self.assertEqual(1,self.scalar('SELECT COUNT(*) FROM invocations'))
        with self.store.connection() as db:
            rows=db.execute("SELECT attempt_id,messages_count,tools_count,messages_head_id,tools_head_id FROM call_attempts WHERE attempt_id IN ('a','a2') ORDER BY attempt_id").fetchall()
            self.assertEqual([(2,1),(2,1)],[(row['messages_count'],row['tools_count']) for row in rows])
            self.assertEqual(rows[0]['messages_head_id'],rows[1]['messages_head_id'])
            self.assertEqual(rows[0]['tools_head_id'],rows[1]['tools_head_id'])
    def test_request_chain_shares_prefix_and_appends_suffix(self):
        self.dispatch()
        longer={**self.request,'messages':self.request['messages']+[{'role':'assistant','content':'ok'}]}
        self.dispatch({**self.ids,'trace_call_id':'c2','trace_attempt_id':'a2','round':2},longer)
        self.assertEqual(self.request,self.store.request('a')['request'])
        self.assertEqual(longer,self.store.request('a2')['request'])
        self.assertEqual(4,self.scalar('SELECT COUNT(*) FROM request_nodes'))
        with self.store.connection() as db:
            first=db.execute("SELECT messages_head_id,tools_head_id FROM call_attempts WHERE attempt_id='a'").fetchone()
            second=db.execute("SELECT messages_head_id,tools_head_id FROM call_attempts WHERE attempt_id='a2'").fetchone()
            self.assertNotEqual(first['messages_head_id'],second['messages_head_id'])
            self.assertEqual(first['tools_head_id'],second['tools_head_id'])
    def test_empty_request_sections_and_unavailable_counts(self):
        self.dispatch(request={'model':'m','messages':[],'tools':[]})
        self.assertEqual({'model':'m','messages':[],'tools':[]},self.store.request('a')['request'])
        self.assertEqual(0,self.scalar('SELECT COUNT(*) FROM request_nodes'))
        self.assertEqual({},self.store.call_rows('e')[0]['attempts'][0]['counts'])
    def test_request_chain_corruption_is_explicit(self):
        self.dispatch()
        with self.store.connection(write=True) as db:
            head=db.execute("SELECT messages_head_id FROM call_attempts WHERE attempt_id='a'").fetchone()[0]
            db.execute('UPDATE request_nodes SET depth=99 WHERE node_id=?',(head,))
        with self.assertRaisesRegex(ValueError,'chain integrity'):
            self.store.request('a')
    def test_request_count_mismatch_is_explicit(self):
        self.dispatch()
        with self.store.connection(write=True) as db:
            db.execute("UPDATE call_attempts SET messages_count=1 WHERE attempt_id='a'")
        with self.assertRaisesRegex(ValueError,'chain integrity'):
            self.store.request('a')
    def test_v1_database_is_rejected(self):
        db=sqlite3.connect(self.root/'trace.sqlite3')
        db.execute('PRAGMA user_version=1');db.commit();db.close()
        with self.assertRaisesRegex(ValueError,'version'):
            TraceStore(self.root,'session')
        with TemporaryDirectory() as directory:
            root=Path(directory);db=sqlite3.connect(root/'trace.sqlite3')
            db.execute('CREATE TABLE marker(x)');db.execute('PRAGMA user_version=1');db.commit();db.close()
            with self.assertRaisesRegex(ValueError,'version'):
                TraceStore(root,'session',create=True)
            self.assertFalse((root/'trace.json').exists())
    def test_same_agent_repeated_invocation_round_one_stays_distinct(self):
        self.dispatch();self.dispatch({'invocation_id':'i2','trace_call_id':'c2','trace_attempt_id':'a2','round':1})
        self.assertEqual(2,len(self.store.call_rows('e',agent='agent')))
    def test_retry_has_separate_attempt_and_stream(self):
        self.dispatch();buffer=self.buffer();record=self.delta('partial');buffer.append(record);buffer.flush()
        self.store.append('e','agent:retry',self.ids,agent='agent')
        self.dispatch({**self.ids,'trace_attempt_id':'a2'})
        self.assertEqual(2,len(self.store.call_detail('c')['attempts']))
        self.assertEqual('interrupted',self.store.stream(record['data']['stream_id'])['state']);buffer.close()
    def test_stream_coalesces_utf8_seals_and_reuses_final_content(self):
        self.dispatch();buffer=self.buffer(flush_interval=60)
        record=self.delta('你');buffer.append(record);buffer.append(self.delta('好🙂'));buffer.flush()
        self.assertEqual(1,self.scalar('SELECT COUNT(*) FROM stream_chunks'))
        stream_id=record['data']['stream_id'];first=self.store.stream(stream_id,max_bytes=4)
        self.assertEqual('你',first['text']);self.assertEqual(3,first['next_byte'])
        with self.assertRaises(ValueError):self.store.stream(stream_id,after_byte=1)
        self.store.append('e','agent:model_response',{**self.ids,'assistant_content':'你好🙂','reasoning_content':'','usage':{'total':3}},agent='agent')
        buffer.close();sealed=self.store.stream(stream_id,after_byte=3)
        self.assertEqual('好🙂',sealed['text']);self.assertEqual(0,self.scalar('SELECT COUNT(*) FROM stream_chunks'))
        attempt=self.store.call_detail('c')['attempts'][0];self.assertEqual(sealed['body_id'],attempt['assistant_id'])
        with self.assertRaises(ValueError):self.store.append_chunk(stream_id,b'x',expected_revision=sealed['revision'])
    def test_stream_cas_and_foreign_keys(self):
        self.dispatch();buffer=self.buffer();record=self.delta();buffer.append(record);buffer.flush()
        sid=record['data']['stream_id']
        with self.assertRaises(ValueError):self.store.append_chunk(sid,b'x',expected_revision=0)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.connection(write=True) as db:db.execute("INSERT INTO request_nodes(node_id,section,parent_id,content_id,depth) VALUES(?,'messages',NULL,'missing',1)",('a'*64,))
        buffer.close()
    def test_event_seq_concurrent_and_idempotent(self):
        def write(index):self.store.append('e','fact',{'count':index},event_id=str(index))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(write,range(50)))
        values=self.store.events('e',limit=100)
        self.assertEqual(list(range(1,51)),[v['seq'] for v in values])
        self.store.append('e','fact',{'count':0},event_id='0');self.assertEqual(50,self.store.last_seq('e'))
        with self.assertRaisesRegex(ValueError,'conflict'):self.store.append('e','fact',{'count':999},event_id='0')
        page=self.store.events('e',reverse=True,limit=10);older=self.store.events('e',before=page[-1]['seq'],reverse=True,limit=10)
        self.assertEqual(40,older[0]['seq'])
    def test_invalid_payload_rolls_back_whole_event(self):
        with self.assertRaises((ValueError,TypeError)):self.store.append('e','bad',{'bad':float('nan')})
        self.assertEqual(0,self.store.last_seq('e'))
        broken={**self.ids,'request_snapshot':{'messages':None}}
        with self.assertRaises(ValueError):self.store.append('e','agent:remote_request',broken,agent='agent')
        self.assertEqual(0,self.scalar('SELECT COUNT(*) FROM calls'))
    def test_content_integrity_compression_and_media_type_identity(self):
        with self.store.connection(write=True) as db:
            one=self.store.put(db,'x'*10000,TEXT);two=self.store.put(db,'x'*10000,TEXT);other=self.store.put(db,'x'*10000,JSON)
            self.assertEqual(one,two);self.assertNotEqual(one,other)
            self.assertEqual('zlib',db.execute('SELECT codec FROM content_blocks WHERE content_id=?',(one,)).fetchone()[0])
            db.execute('UPDATE content_blocks SET payload=?,stored_bytes=1 WHERE content_id=?',(b'x',one))
        with self.assertRaises((ValueError, __import__("zlib").error)):
            with self.store.connection() as db:self.store.get(db,one)
    def test_short_scalars_stay_in_metadata_and_long_values_use_bodies(self):
        self.store.append('e','sample',{'stream_call_id':'s','started_at':12.5,'temperature':0.4,'max_tokens':128,'thinking_mode':'auto','summary':'short'})
        self.assertEqual(0,self.scalar('SELECT COUNT(*) FROM event_contents'))
        event=self.store.events('e',hydrate=True)[0]
        self.assertEqual('s',event['data']['stream_call_id'])
        self.assertEqual(0.4,event['data']['temperature'])
        self.assertEqual('short',event['data']['summary'])
        self.store.append('e','long',{'report':'x'*1000})
        self.assertEqual(1,self.scalar('SELECT COUNT(*) FROM event_contents'))
        self.assertEqual('x'*1000,self.store.events('e',hydrate=True)[-1]['data']['report'])
    def test_metadata_overflow_uses_single_metadata_body(self):
        payload={f'k{index:03d}':'x'*200 for index in range(100)}
        self.store.append('e','wide',payload)
        self.assertEqual('{}',self.scalar("SELECT metadata_json FROM events WHERE type='wide'"))
        self.assertEqual(1,self.scalar('SELECT COUNT(*) FROM event_contents'))
        full=self.store.events('e',hydrate=True)[0]
        self.assertEqual(100,len([key for key in full['data'] if key.startswith('k')]))
        self.assertEqual(payload['k099'],full['data']['k099'])
    def test_event_large_body_separate_and_late_terminal_write_rejected(self):
        self.store.append('e','task:reported',{'report':'x'*20000,'status':'completed'},message='x'*1000)
        slim=self.store.events('e')[0];full=self.store.events('e',hydrate=True)[0]
        self.assertNotIn('report',slim['data']);self.assertEqual('x'*20000,full['data']['report'])
        self.assertLess(len(canonical(slim)),1000)
        self.store.append('e','execution_interrupted',{})
        with self.assertRaisesRegex(ValueError,'terminal'):self.store.append('e','execution_completed',{})
    def test_restart_seals_only_committed_prefix_and_marks_attempt(self):
        state=self.root/'state';session=state/'sessions'/'s';attempt=ExecutionAttempt('s',1,session)
        attempt.journal.append('execution_started',{})
        attempt.journal.append('agent:remote_request',{**self.ids,'request_snapshot':self.request},agent='agent')
        buffer=attempt._stream;record=self.delta('已提交');buffer.append(record);buffer.flush()
        buffer.append(self.delta('未提交'))
        attempt.root.mkdir(parents=True,exist_ok=True)
        (attempt.root/'execution-manifest.json').write_text(json.dumps({'execution_id':attempt.execution_id,'attempt':1,'state':'running'}))
        # Simulated hard crash: do not invoke flush/close on the discarded buffer.
        buffer._stop.set();buffer._thread.join()
        self.assertEqual((attempt.execution_id,),reconcile_interrupted_attempts(state))
        stored=attempt.trace.stream(record['data']['stream_id'])
        self.assertEqual('已提交',stored['text']);self.assertEqual('interrupted',stored['state'])
        self.assertEqual('interrupted',attempt.trace.call_detail('c')['attempts'][0]['state'])
        self.assertEqual((),reconcile_interrupted_attempts(state))
    def test_background_write_error_is_visible_and_execution_becomes_failed(self):
        attempt=ExecutionAttempt('demo',1,self.root/'error')
        def run(_controller):
            attempt.journal.append('agent:remote_request',{**self.ids,'request_snapshot':self.request},agent='agent')
            attempt.publish_ephemeral('agent:stream_delta',self.delta()['data'],agent='agent')
        # The store refuses the stream batch the delta belongs to: the failure is
        # retryable in TraceBuffer, so it must still reach this attempt instead of
        # being swallowed by a background flush.
        with patch.object(attempt.trace,'append_chunk',side_effect=OSError('disk full')):
            attempt.start(run);self.assertTrue(attempt.wait(3))
        self.assertEqual('failed',attempt.snapshot().state)
        self.assertIn('TraceFlushError',attempt.snapshot().error)
        self.assertEqual('execution_failed',list(attempt.journal.events())[-1]['type'])

class AgentTraceIntegrationTests(unittest.TestCase):
    def test_real_agent_stream_tools_and_repeated_run_persist_without_ndjson(self):
        from llmfetcher.agent import Agent
        from llmfetcher.context_handlers.linear import ContextHandlerLinear
        from llmfetcher.llm_types import RemoteRequestSnapshot, LLMBackendConfig, Tool, ToolSchema, ToolParameter
        class Fetcher:
            default_backend_config=LLMBackendConfig(name='fake',provider='fake',model='test')
            count=0
            def fetch_stream(self,**kwargs):
                self.count+=1
                kwargs['on_request'](RemoteRequestSnapshot(model='test',messages=[{'role':'system','content':'System'},{'role':'user','content':'Read'}],temperature=0,max_tokens=10,stream=True,tools=[]))
                if self.count==1:
                    yield '\n<think>\n';yield 'think';yield '\n</think>\n'
                    yield '\n<tool_call>\n';yield '{"name":"read","call_id":"provider-id","arguments":{"path":"x"}}';yield '\n</tool_call>\n'
                else:yield '答案'
        with TemporaryDirectory() as directory:
            root=Path(directory);attempt=ExecutionAttempt('s',1,root)
            fetcher=Fetcher();handler=ContextHandlerLinear(compacting_llmfetcher_handler=fetcher,max_context_threshold=262144)
            agent=Agent(fetcher,system_prompt='System',context_handler=handler,context_path=None,context_providers=())
            agent.add_tool(Tool('read','Read',ToolSchema(properties=[ToolParameter('path','string')]),lambda path:'result '+path))
            def hook(event):
                if event.event_type=='agent:stream_delta':attempt.publish_ephemeral(event.event_type,event.data,agent=event.agent_name)
                else:
                    if event.event_type in ('agent:model_response','agent:model_failed','agent:retry'):attempt.flush_trace()
                    attempt.journal.append(event.event_type,event.data,agent=event.agent_name,message=event.message)
            agent.add_hook(hook)
            def operation(_controller):
                agent.run('Read',max_rounds=3,stream=True)
                agent.run('Again',max_rounds=1,stream=True)
            attempt.start(operation);self.assertTrue(attempt.wait(5))
            self.assertEqual('completed',attempt.snapshot().state,attempt.snapshot().error)
            rows=attempt.trace.call_rows(attempt.execution_id)
            self.assertEqual(3,len(rows));self.assertEqual(2,len({r['invocation_id'] for r in rows}))
            first=next(r for r in rows if r['ordinal']==1 and r['invocation_ordinal']==1)
            detail=attempt.trace.call_detail(first['call_id']);tool=detail['attempts'][0]['tools'][0]
            self.assertEqual('result x',tool['result']);self.assertEqual('provider-id',tool['provider_call_id'])
            self.assertEqual('succeeded',tool['state']);self.assertEqual(1,len(detail['attempts'][0]['tools']))
            self.assertFalse(list(root.rglob('*.ndjson')))
            self.assertTrue(all(s['state']=='completed' for s in attempt.trace.stream_headers(attempt.execution_id)))

    def test_required_hook_failure_reaches_caller(self):
        from llmfetcher.agent import Agent
        from llmfetcher.context_handlers.linear import ContextHandlerLinear
        from llmfetcher.events import TracePersistenceError
        from llmfetcher.llm_types import LLMBackendConfig, LLMOutput
        class Fetcher:
            default_backend_config=LLMBackendConfig(name='fake',provider='fake',model='test')
            def fetch(self,**kwargs):return LLMOutput(content='done')
        fetcher=Fetcher();agent=Agent(fetcher,system_prompt='System',context_handler=ContextHandlerLinear(compacting_llmfetcher_handler=fetcher),context_path=None,context_providers=())
        agent.add_hook(lambda event:(_ for _ in ()).throw(TracePersistenceError('disk full')))
        with self.assertRaises(TracePersistenceError):agent.run('test')

class TraceFailureBoundaryTests(unittest.TestCase):
    def test_terminal_commit_failure_is_failed_in_manifest(self):
        with TemporaryDirectory() as directory:
            attempt=ExecutionAttempt('s',1,Path(directory));original=attempt.journal.append
            def append(event,*args,**kwargs):
                if event=='execution_completed':raise OSError('disk full at terminal commit')
                return original(event,*args,**kwargs)
            with patch.object(attempt.journal,'append',side_effect=append):
                attempt.start(lambda _controller:'result');self.assertTrue(attempt.wait(3))
            manifest=json.loads(attempt.checkpoints.manifest_path.read_text())
            self.assertEqual('failed',manifest['state']);self.assertIn('TraceCommitError',manifest['error'])

    def test_deadline_interruption_survives_background_flush_failure(self):
        with TemporaryDirectory() as directory:
            attempt=ExecutionAttempt('s',1,Path(directory))
            # A failing tail flush must not stop the interruption from landing.
            with patch.object(attempt._stream,'flush',side_effect=OSError('disk full')):
                attempt.mark_interrupted('deadline')
            self.assertEqual('interrupted',attempt.snapshot().state)
            self.assertEqual('execution_interrupted',list(attempt.journal.events())[-1]['type'])
            self.assertIn('TraceFlushError',attempt.snapshot().error)

    def test_inline_image_is_partial_and_never_persisted(self):
        with TemporaryDirectory() as directory:
            store=TraceStore(Path(directory),'s',create=True);store.register_execution('e')
            ids={'invocation_id':'i','trace_call_id':'c','trace_attempt_id':'a','round':1}
            secret='data:image/png;base64,PRIVATE-BYTES'
            store.append('e','agent:remote_request',{**ids,'request_snapshot':{'model':'m','tools':[],'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':secret}}]}]}},agent='a')
            value=store.request('a');self.assertEqual('partial',value['completeness']);self.assertNotIn(secret,json.dumps(value))
            with store.connection() as db:
                for row in db.execute('SELECT content_id FROM content_blocks'):
                    self.assertNotIn(secret,str(store.get(db,row[0])))

    def test_mismatched_final_stream_rolls_back_seal(self):
        with TemporaryDirectory() as directory:
            store=TraceStore(Path(directory),'s',create=True);store.register_execution('e')
            ids={'invocation_id':'i','trace_call_id':'c','trace_attempt_id':'a','round':1}
            store.append('e','agent:remote_request',ids,agent='a')
            buffer=TraceBuffer(store,'e');record={'data':{**ids,'channel':'content','delta':'prefix'}}
            buffer.append(record);buffer.flush()
            with self.assertRaisesRegex(ValueError,'does not match'):
                store.append('e','agent:model_response',{**ids,'assistant_content':'different'},agent='a')
            self.assertEqual('open',store.stream(record['data']['stream_id'])['state']);buffer.close()

    def test_attempt_cannot_be_rebound_across_agents(self):
        with TemporaryDirectory() as directory:
            store=TraceStore(Path(directory),'s',create=True);store.register_execution('e')
            ids={'invocation_id':'i','trace_call_id':'c','trace_attempt_id':'a','round':1}
            store.append('e','agent:remote_request',ids,agent='one')
            with self.assertRaisesRegex(ValueError,'ownership'):
                store.append('e','agent:usage',ids,agent='two')
            self.assertEqual(1,store.last_seq('e'))


class GraphFailureTracePersistenceTests(unittest.TestCase):
    def test_graph_agent_failure_event_is_json_persistable(self):
        from llmfetcher.events import TracePersistenceError
        from llmfetcher.swarm_module.execution_graph import ExecutionGraph

        class FailingAgent:
            def __init__(self):
                self.hooks = []
                self.system_prompt = "fail"

            def add_hook(self, hook):
                self.hooks.append(hook)

            def run(self, message, **kwargs):
                raise RuntimeError("empty response")

        with TemporaryDirectory() as directory:
            attempt = ExecutionAttempt('s',1, Path(directory))
            graph = ExecutionGraph()
            graph.add_agent('coordinator', FailingAgent())

            def journal_hook(event):
                try:
                    attempt.journal.append(
                        event.event_type, event.data,
                        agent=event.agent_name, message=event.message,
                    )
                except Exception as exc:
                    raise TracePersistenceError('cannot persist execution trace') from exc

            graph.add_hook(journal_hook)

            def operation(_controller):
                outputs = graph.run('hello')
                root = outputs['coordinator']
                raise RuntimeError(f"{root.agent_name} failed: {root.error}")

            attempt.start(operation)
            self.assertTrue(attempt.wait(3))
            snapshot = attempt.snapshot()
            self.assertEqual('failed', snapshot.state)
            self.assertEqual('RuntimeError: coordinator failed: empty response', snapshot.error)
            self.assertNotIn('TracePersistenceError', snapshot.error)
            failed = [
                event for event in attempt.trace.events(attempt.execution_id, limit=100, hydrate=True)
                if event['type'] == 'agent:failed'
            ]
            self.assertEqual(1, len(failed))
            self.assertEqual({'error': 'empty response'}, failed[0]['data'])
