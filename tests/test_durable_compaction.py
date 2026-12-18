"""Atomic summaries and historical compaction audit with no real model requests."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from angelus.api import include_api_routes
from angelus.core import AngelusCore
from llmfetcher.context_handlers.durable import DurableContextStore, read_context_metadata
from llmfetcher.context_handlers.linear import ContextHandlerLinear
from llmfetcher.graph_memory import GraphContextHandler
from llmfetcher.llm_fetcher import LLMFetcher
from llmfetcher.llm_types import LLMBackendConfig, TokenUsage


class Compactor:
    default_backend_config=LLMBackendConfig(name='test',provider='test',model='model')
    def __init__(self,raw='<context_abstract>Summary body</context_abstract>',callback=None):
        self.raw=raw;self.callback=callback;self.calls=0
    def fetch_stream(self,**kwargs):
        self.calls+=1
        if self.callback:self.callback()
        if isinstance(self.raw,BaseException):raise self.raw
        kwargs['usage_sink'].input_tokens+=10
        kwargs['usage_sink'].output_tokens+=2
        kwargs['usage_sink'].total_tokens+=12
        yield self.raw


class StreamHandler:
    def __init__(self,failures=0):self.calls=0;self.failures=failures
    def prepare_tools(self,tools):return []
    def create_completion(self,**kwargs):
        self.calls+=1
        if self.calls<=self.failures:raise TimeoutError('request timed out')
        return object()
    def iter_stream_text(self,raw,**kwargs):
        kwargs['usage_capture'].merge({'input_tokens':9,'output_tokens':3,'total_tokens':12})
        yield '<context_abstract>Real dispatcher summary</context_abstract>'
    def normalize_usage(self,usage):return TokenUsage(input_tokens=9,output_tokens=3,total_tokens=12)
    def abort_active_request(self):return 0


def fetcher(handler):
    backend=LLMBackendConfig(name='test',provider='test',model='model',max_retries=1)
    value=object.__new__(LLMFetcher)
    value.backends={'test':backend};value.backend_order=['test'];value.default_backend='test';value.handlers={'test':handler}
    value._sleep_before_retry=lambda *args:None
    return value


class DurableCompactionTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.path=Path(self.temp.name)/'context.json'
    def tearDown(self):self.temp.cleanup()
    def handler(self,compactor=None):
        handler=ContextHandlerLinear(compactor or Compactor());handler.bind_checkpoint(self.path)
        for i in range(5):handler.add_user_message(f'input-{i}')
        return handler
    def history(self,handler):
        return handler._durable.get_compaction(handler._durable.list_compactions()['compactions'][0]['compaction_id'])
    def rows(self,table):
        with sqlite3.connect(self.path.with_suffix('.json.sqlite3')) as connection:
            return connection.execute({'summaries':'SELECT COUNT(*) FROM summaries','archive':'SELECT COUNT(*) FROM archive','messages':'SELECT COUNT(*) FROM messages'}[table]).fetchone()[0]

    def test_atomic_summary_archive_head_and_roundtrip(self):
        handler=self.handler();self.assertTrue(handler.compact(keep_recent=2))
        pointer=json.loads(self.path.read_text())
        self.assertNotIn('abstract',pointer)
        self.assertNotIn('round',pointer)
        self.assertEqual('angelus.context',pointer['format'])
        self.assertEqual(1,self.rows('summaries'));self.assertEqual(3,self.rows('archive'));self.assertEqual(2,self.rows('messages'))
        record=self.history(handler)
        self.assertEqual('committed',record['status']);self.assertEqual('Summary body',record['summary']['abstract'])
        self.assertIn('input-0',record['plan']['text'])
        self.assertEqual('logical_fetch',record['attempts'][0]['request']['_observation'])
        self.assertEqual(12,record['attempts'][0]['usage']['total_tokens'])
        self.assertEqual(pointer['checkpoint_generation'],record['committed_checkpoint_generation'])
        restored=ContextHandlerLinear(Compactor());self.assertTrue(restored.load(self.path))
        self.assertEqual(handler.abstract,restored.abstract)
        self.assertEqual([item.content for item in handler.messages],[item.content for item in restored.messages])

    def test_two_summaries_keep_history_and_sources(self):
        handler=self.handler();handler.compact(keep_recent=2);first=handler.abstract.item_id
        handler.add_user_message('new input');handler.compact(keep_recent=1)
        self.assertEqual(2,self.rows('summaries'));self.assertNotEqual(first,handler.abstract.item_id)
        page=handler._durable.list_compactions(limit=1)
        self.assertTrue(page['has_more']);self.assertIsNotNone(page['next_before'])
        older=handler._durable.list_compactions(before=page['next_before'],limit=1)
        self.assertEqual(1,len(older['compactions']));self.assertFalse(older['has_more'])
        self.assertEqual(first.value,self.history(handler)['base_summary_id'])

    def test_invalid_response_preserves_raw_and_active_context(self):
        handler=self.handler(Compactor('invalid raw response'))
        self.assertFalse(handler.compact())
        record=self.history(handler)
        self.assertEqual('failed',record['status']);self.assertEqual('parse',record['error']['stage'])
        self.assertEqual('invalid raw response',record['attempts'][0]['raw_response'])
        self.assertEqual(5,self.rows('messages'));self.assertEqual(0,self.rows('archive'));self.assertIsNone(handler.abstract)

    def test_network_failure_is_persisted_without_applying_summary(self):
        handler=self.handler(Compactor(RuntimeError('offline')))
        with self.assertRaisesRegex(RuntimeError,'offline'):handler.compact()
        record=self.history(handler)
        self.assertEqual('failed',record['status']);self.assertEqual('failed',record['attempts'][0]['status'])
        self.assertIsNone(record['attempts'][0]['usage']);self.assertEqual(5,self.rows('messages'))

    def test_real_dispatcher_records_each_retry(self):
        network=StreamHandler(failures=1);handler=self.handler(fetcher(network))
        self.assertTrue(handler.compact())
        record=self.history(handler)
        self.assertEqual(['failed','succeeded'],[row['status'] for row in record['attempts']])
        self.assertEqual([1,2],[row['ordinal'] for row in record['attempts']])
        self.assertNotIn('_observation',record['attempts'][1]['request'])
        self.assertEqual(record['attempts'][1]['attempt_id'],record['output_attempt_id'])
        self.assertEqual(2,network.calls)

    def test_observation_failure_does_not_send_provider_request(self):
        network=StreamHandler();handler=self.handler(fetcher(network))
        with patch.object(DurableContextStore,'begin_attempt',side_effect=OSError('disk unavailable')):
            with self.assertRaisesRegex(RuntimeError,'persist request start'):handler.compact()
        self.assertEqual(0,network.calls);self.assertEqual('failed',self.history(handler)['status'])

    def test_commit_failure_rolls_back_archive_and_current_summary(self):
        handler=self.handler();self.assertTrue(handler.save(self.path))
        with sqlite3.connect(handler._durable.database) as connection:
            connection.execute("CREATE TRIGGER fail_archive BEFORE DELETE ON messages BEGIN SELECT RAISE(ABORT,'injected crash'); END")
        with self.assertRaisesRegex(RuntimeError,'injected crash'):handler.compact()
        self.assertEqual(5,self.rows('messages'));self.assertEqual(0,self.rows('archive'))
        self.assertIsNone(handler._durable.head().current_summary_id);self.assertIsNone(handler.abstract)
        self.assertEqual('failed',self.history(handler)['status'])
        self.assertEqual(1,self.rows('summaries'))  # Generated history survives, never activated.

    def test_concurrent_revision_cannot_be_overwritten(self):
        def concurrent():
            writer=ContextHandlerLinear(Compactor());self.assertTrue(writer.load(self.path))
            writer.add_user_message('concurrent change');self.assertTrue(writer.save(self.path))
        handler=self.handler(Compactor(callback=concurrent))
        with self.assertRaisesRegex(RuntimeError,'revision changed'):handler.compact()
        self.assertEqual('superseded',self.history(handler)['status'])
        restored=ContextHandlerLinear(Compactor());self.assertTrue(restored.load(self.path))
        self.assertEqual('concurrent change',restored.messages[-1].content)
        self.assertFalse(handler.save(self.path))

    def test_stale_json_does_not_roll_back_committed_database(self):
        handler=self.handler();self.assertTrue(handler.save(self.path));old=self.path.read_text()
        with patch('llmfetcher.context_handlers.linear.handler.replace_checkpoint',side_effect=OSError('mirror failed')):
            self.assertTrue(handler.compact())
        self.assertEqual(old,self.path.read_text());self.assertIsNotNone(handler.last_mirror_error)
        restored=ContextHandlerLinear(Compactor());self.assertTrue(restored.load(self.path))
        self.assertEqual('Summary body',restored.abstract.abstract)
        self.assertEqual(handler.checkpoint_generation,restored.checkpoint_generation)
        self.assertEqual('committed',self.history(handler)['status'])

    def test_first_json_publish_failure_keeps_recoverable_database(self):
        handler=self.handler()
        with patch('llmfetcher.context_handlers.linear.handler.replace_checkpoint',side_effect=OSError('publish failed')):
            self.assertFalse(handler.save(self.path))
        self.assertFalse(self.path.exists())
        restored=ContextHandlerLinear(Compactor());self.assertTrue(restored.load(self.path))
        self.assertEqual(5,len(restored.messages));self.assertTrue(restored.save(self.path))

    def test_bad_identity_or_missing_database_does_not_erase_retained_memory(self):
        handler=self.handler();handler.save(self.path)
        pointer=json.loads(self.path.read_text());pointer['context_id']='different';self.path.write_text(json.dumps(pointer))
        restored=ContextHandlerLinear(Compactor());restored.add_user_message('retained')
        self.assertFalse(restored.load(self.path));self.assertEqual('retained',restored.messages[0].content)
        self.path.with_suffix('.json.sqlite3').unlink()
        self.assertFalse(restored.load(self.path));self.assertFalse(self.path.with_suffix('.json.sqlite3').exists())

    def test_graph_compaction_loads_canonical_graph_reference(self):
        graph=GraphContextHandler(compacting_fetcher=Compactor());graph.bind_checkpoint(self.path)
        graph.add_user_message('Research Alice in Example City')
        self.assertTrue(graph.compact())
        pointer=json.loads(self.path.read_text())
        self.assertNotIn('graph_checkpoint',pointer)
        metadata=read_context_metadata(self.path)
        self.assertTrue(self.path.with_name(metadata['graph_checkpoint']).is_file())
        restored=GraphContextHandler(compacting_fetcher=Compactor());self.assertTrue(restored.load(self.path))
        self.assertEqual(graph.linear.abstract,restored.linear.abstract)

    def test_api_history_survives_restart_and_reads_do_not_write(self):
        core=AngelusCore(state_root=Path(self.temp.name)/'state')
        core.session_service.create('demo','Demo',Path(self.temp.name))
        self.path=core.workspaces.get('demo').state_path/'agents/coordinator/context.json'
        handler=self.handler();handler.compact();identity=self.history(handler)['compaction_id']
        restarted=AngelusCore(state_root=core.state_root);app=FastAPI();include_api_routes(app,restarted)
        before={str(path):path.read_bytes() for path in self.path.parent.iterdir() if path.is_file()}
        with TestClient(app) as client:
            base='/api/sessions/demo/agents/coordinator/context/compactions'
            page=client.get(base);self.assertEqual(200,page.status_code,page.text)
            self.assertTrue(page.json()['available']);self.assertEqual(identity,page.json()['compactions'][0]['compaction_id'])
            detail=client.get(base+'/'+identity);self.assertEqual(200,detail.status_code,detail.text)
            self.assertEqual('Summary body',detail.json()['summary']['abstract'])
            self.assertEqual(404,client.get(base+'/missing').status_code)
        self.assertEqual(before,{str(path):path.read_bytes() for path in self.path.parent.iterdir() if path.is_file()})
        self.assertIsNone(restarted.sessions.get('demo').execution.attempt)

    def test_dead_execution_reconciliation_is_owned_by_startup_not_readers(self):
        core=AngelusCore(state_root=Path(self.temp.name)/'state')
        core.session_service.create('demo','Demo',Path(self.temp.name))
        session_root=core.workspaces.get('demo').state_path
        self.path=session_root/'agents/coordinator/context.json'
        handler=self.handler();handler.save(self.path)
        identity=handler._durable.begin_compaction({'round':5}, {'archive':[],'retain':[]},'dead-execution')
        request=SimpleNamespace(model='model',to_dict=lambda:{'messages':[]})
        handler._durable.begin_attempt(identity,request,Compactor.default_backend_config)
        generation=handler._durable.head().checkpoint_generation
        self.assertEqual('started',core.console_service.compaction_record('demo','coordinator',identity)['status'])
        directory=session_root/'executions/dead-execution';directory.mkdir(parents=True)
        from angelus.modules.execution_module.journal import ExecutionJournal
        ExecutionJournal(directory/'execution.events.ndjson','dead-execution').append('execution_started',{})
        (directory/'execution-manifest.json').write_text(json.dumps({'execution_id':'dead-execution','state':'running','started_at':1}))
        restarted=AngelusCore(state_root=core.state_root)
        detail=restarted.console_service.compaction_record('demo','coordinator',identity)
        self.assertEqual('interrupted',detail['status'])
        self.assertEqual('interrupted',detail['attempts'][0]['status'])
        self.assertEqual(generation,handler._durable.head().checkpoint_generation)
        self.assertEqual(0,handler.llm_handler.calls)

    def test_repeated_generated_and_commit_notifications_are_idempotent(self):
        handler=self.handler();handler.compact()
        record=self.history(handler);store=handler._durable;head=store.head()
        store.generated(record['compaction_id'],record['output_attempt_id'],record['summary'])
        repeated=store.save_context(expected_revision=record['base_revision'],context_id=head.context_id,
            generation='must-not-be-used',handler_id='linear',round=5,threshold=1000,
            summary=record['summary'],messages=[],archive=[],results=[],handler_state={},compaction_id=record['compaction_id'])
        self.assertEqual(head,repeated);self.assertEqual(1,self.rows('summaries'))
        self.assertEqual(1,len(store.list_compactions()['compactions']))

    def test_prepare_publish_failure_does_not_leave_open_compaction(self):
        handler=self.handler()
        with patch('llmfetcher.context_handlers.linear.handler.replace_checkpoint',side_effect=OSError('publish failed')):
            with self.assertRaisesRegex(RuntimeError,'publish failed'):handler.compact()
        self.assertEqual(0,handler.llm_handler.calls)
        self.assertEqual('failed',self.history(handler)['status'])
        self.assertEqual('prepare',self.history(handler)['error']['stage'])
        restored=ContextHandlerLinear(Compactor());self.assertTrue(restored.load(self.path))
        self.assertTrue(restored.compact())
        self.assertEqual(2,len(restored._durable.list_compactions()['compactions']))

    def test_force_cancel_records_cancellation_without_archiving(self):
        from llmfetcher.llm_types import LLMRequestCancelled
        handler=self.handler(Compactor(LLMRequestCancelled('stopped')))
        with self.assertRaises(LLMRequestCancelled):handler.compact()
        record=self.history(handler)
        self.assertEqual('cancelled',record['status'])
        self.assertEqual('cancelled',record['attempts'][0]['status'])
        self.assertEqual(0,self.rows('archive'))
