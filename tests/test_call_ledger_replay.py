"""Calls replay from durable execution journals without reviving runtime attempts."""
from __future__ import annotations
from trace_fixtures import dispatch, usage

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.console_module import ConsoleDomainError
from angelus.modules.execution_module import ExecutionJournal, ExecutionState


class CallLedgerReplayTests(unittest.TestCase):
    def setUp(self):
        self.temporary=TemporaryDirectory()
        self.root=Path(self.temporary.name)
        self.state=self.root/'state'
        self.core=AngelusCore(state_root=self.state)
        self.core.session_service.create('demo','Demo',self.root)
        self.session=self.core.sessions.get('demo')
        self.execution_root=self.core.workspaces.get('demo').state_path/'executions'

    def tearDown(self):
        self.temporary.cleanup()

    def persisted(self, identity='old', started=1, agent='coordinator'):
        directory=self.execution_root/identity
        directory.mkdir(parents=True)
        (directory/'execution-manifest.json').write_text(json.dumps({
            'execution_id':identity,'attempt':1,'state':'completed','started_at':started,'finished_at':started+1}))
        journal=ExecutionJournal(directory/'execution.events.ndjson',identity)
        ids=dispatch(journal,agent=agent)
        journal.append('agent:model_response',{**ids,'assistant_content':'Evidence found','usage':{'input':10,'output':3,'total':13,'cached':4,'reasoning':1}},agent=agent)
        usage(journal,ids,{'input':10,'output':3,'total':13,'cached':4,'reasoning':1},agent)
        internal=dispatch(journal,'internal',agent=agent,internal=True)
        usage(journal,internal,{'input':2,'output':1,'total':3},agent,internal=True)
        return journal

    def fingerprint(self):
        return {str(path.relative_to(self.state)):hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.state.rglob('*') if path.is_file() and not path.name.endswith(('-wal','-shm'))}

    def test_restart_replays_identical_records_and_config_without_writes(self):
        journal=self.persisted()
        before=self.core.console_service.calls('demo','coordinator').as_wire()
        restarted=AngelusCore(state_root=self.state)
        snapshot=self.fingerprint()
        with (patch.object(restarted.execution_service,'start',side_effect=AssertionError('no model run')),
              patch.object(restarted.execution_service,'recover',side_effect=AssertionError('no recovery'))):
            after=restarted.console_service.calls('demo','coordinator').as_wire()
            self.assertEqual(after,restarted.console_service.calls('demo','coordinator').as_wire())
        self.assertEqual(before,after)
        self.assertEqual(2,after['stats']['total'])
        self.assertEqual(16,after['stats']['usage']['total'])
        self.assertIsNone(after['request_config'])
        detail=restarted.console_service.trace_call('demo',after['calls'][0]['id'])
        self.assertEqual('Be precise',detail['request_messages'][0]['text'])
        self.assertEqual('old',after['execution_id'])
        self.assertIsNone(restarted.sessions.get('demo').execution.attempt)
        self.assertEqual(ExecutionState.IDLE,restarted.sessions.get('demo').execution.snapshot().state)
        self.assertEqual(snapshot,self.fingerprint())
        self.assertTrue(journal.path.is_file())

    def test_actual_live_attempt_survives_repeat_reads_then_replays_after_restart(self):
        executor=self.session.execution
        def record(attempt):
            ids=dispatch(attempt.journal,internal=True)
            usage(attempt.journal,ids,{'input':8,'output':2,'total':10},internal=True)
        attempt=executor.start(lambda controller:None,before_start=record)
        self.assertTrue(executor.wait(5))
        before=self.core.console_service.calls('demo','coordinator').as_wire()
        self.assertEqual(1,before['stats']['total'])
        self.assertEqual(before,self.core.console_service.calls('demo','coordinator').as_wire())
        restarted=AngelusCore(state_root=self.state)
        self.assertEqual(before,restarted.console_service.calls('demo','coordinator').as_wire())
        self.assertIsNone(restarted.sessions.get('demo').execution.attempt)

    def test_newest_manifest_not_directory_name_selects_default(self):
        self.persisted('z-old',1)
        self.persisted('a-new',50)
        self.assertEqual('a-new',self.core.console_service.calls('demo','coordinator').execution_id)
        self.assertEqual('z-old',self.core.console_service.calls('demo','coordinator',execution_id='z-old').execution_id)

    def test_live_attempt_takes_precedence_and_explicit_history_does_not_replace_it(self):
        self.persisted('history',9999999999)
        executor=self.session.execution
        attempt=executor.start(lambda controller:None)
        self.assertTrue(executor.wait(5))
        self.assertEqual(attempt.execution_id,self.core.console_service.calls('demo','coordinator').execution_id)
        self.assertEqual('history',self.core.console_service.calls('demo','coordinator',execution_id='history').execution_id)
        self.assertIs(attempt,executor.attempt)

    def test_missing_execution_is_empty_without_creating_files(self):
        before=self.fingerprint()
        payload=self.core.console_service.calls('demo','coordinator').as_wire()
        self.assertEqual([],payload['calls'])
        self.assertIsNone(payload['execution_id'])
        self.assertEqual(before,self.fingerprint())

    def test_selected_attempt_without_journal_is_honest_empty(self):
        directory=self.execution_root/'empty'
        directory.mkdir(parents=True)
        payload=self.core.console_service.calls('demo','coordinator',execution_id='empty')
        self.assertEqual('empty',payload.execution_id)
        self.assertEqual([],payload.calls)
        self.assertFalse((directory/'execution.events.ndjson').exists())

    def test_agent_filter_and_window_stats_remain_intact(self):
        journal=self.persisted()
        self.session.console.add_worker('worker','Inspect sources')
        ids=dispatch(journal,'query',agent='worker',internal=True)
        usage(journal,ids,{'total':5},agent='worker',internal=True)
        payload=self.core.console_service.calls('demo','coordinator',limit=1)
        self.assertEqual(1,len(payload.calls))
        self.assertTrue(payload.has_more)
        self.assertEqual(2,payload.stats.total)
        worker=self.core.console_service.calls('demo','worker')
        self.assertEqual(1,worker.stats.total)
        self.assertEqual(5,worker.stats.usage.total)

    def test_replayed_cache_observes_appended_events(self):
        journal=self.persisted()
        self.assertEqual(2,self.core.console_service.calls('demo','coordinator').stats.total)
        dispatch(journal,'query',internal=True)
        self.assertEqual(3,self.core.console_service.calls('demo','coordinator').stats.total)

    def test_invalid_and_cross_directory_execution_ids_are_rejected(self):
        self.persisted()
        for identity in ('','..','.','../outside','/tmp','a/b','a\\b'):
            with self.subTest(identity=identity),self.assertRaises(ConsoleDomainError):
                self.core.console_service.calls('demo','coordinator',execution_id=identity)
        outside=self.root/'outside'
        outside.mkdir()
        (self.execution_root/'linked').symlink_to(outside,target_is_directory=True)
        with self.assertRaises(ConsoleDomainError):
            self.core.console_service.calls('demo','coordinator',execution_id='linked')
        (self.execution_root/'old'/'execution.events.ndjson').symlink_to(outside/'data')
        with self.assertRaises(ConsoleDomainError):
            self.core.console_service.calls('demo','coordinator',execution_id='old')

    def test_api_defaults_replays_and_honors_execution_query(self):
        self.persisted('old',1)
        self.persisted('new',2)
        restarted=AngelusCore(state_root=self.state)
        app=FastAPI();include_api_routes(app,restarted)
        with TestClient(app) as client:
            url='/api/sessions/demo/agents/coordinator/calls'
            response=client.get(url)
            self.assertEqual(200,response.status_code,response.text)
            self.assertEqual('new',response.json()['execution_id'])
            self.assertEqual(2,response.json()['stats']['total'])
            selected=client.get(url,params={'execution_id':'old','limit':1})
            self.assertEqual(200,selected.status_code)
            self.assertEqual('old',selected.json()['execution_id'])
            self.assertTrue(selected.json()['has_more'])
            missing=client.get(url,params={'execution_id':'missing'})
            self.assertEqual(404,missing.status_code)
            self.assertEqual('Unknown execution',missing.json()['detail'])
            self.assertEqual(409,client.get(url,params={'execution_id':'..'}).status_code)
