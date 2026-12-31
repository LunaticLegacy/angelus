"""Atomic workflow editor contracts, independent of model inference."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.execution_module import ExecutionState, is_active_state
from angelus.modules.console_module.console_state import TaskPlan


def body(workflow):
    return {'nodes':[{'id':n['id'],'system_prompt':n.get('system_prompt','')} for n in workflow['nodes']],
            'edges':[{'source':e['source'],'target':e['target']} for e in workflow['edges']],
            'mappers':workflow['mappers'],'routers':workflow['routers']}


class WorkflowEditorTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.core=AngelusCore(state_root=Path(self.temp.name)/'state')
        self.core.session_service.create('editor','Editor',Path(self.temp.name))
        self.app=FastAPI();include_api_routes(self.app,self.core)
        self.client=TestClient(self.app);self.client.__enter__()
        self.url='/api/sessions/editor/workflow'

    def tearDown(self):
        self.client.__exit__(None,None,None);self.temp.cleanup()

    def get(self):
        response=self.client.get(self.url);self.assertEqual(response.status_code,200,response.text);return response.json()

    def put(self,draft,revision=None):
        return self.client.put(self.url,json=draft,headers={'If-Match':revision or self.get()['revision']})

    def two_nodes(self):
        draft=body(self.get());draft['nodes'].append({'id':'researcher','system_prompt':'Find evidence'})
        draft['edges']=[{'source':'coordinator','target':'researcher'}];return draft

    def test_read_is_durable_configuration_not_runtime_projection(self):
        with patch.object(self.core.swarm_graph,'snapshot',side_effect=AssertionError('must not read runtime')):
            workflow=self.get()
        self.assertEqual([n['id'] for n in workflow['nodes']],['coordinator'])
        self.assertTrue(workflow['editable']);self.assertEqual(len(workflow['revision']),64)

    def test_atomic_create_update_reset_and_restart_projection(self):
        original=self.get();draft=self.two_nodes();draft['mappers']={'researcher':'json'};draft['routers']={'coordinator':['researcher']}
        created=self.put(draft,original['revision']);self.assertEqual(created.status_code,200,created.text)
        workflow=created.json();self.assertNotEqual(original['revision'],workflow['revision'])
        draft=body(workflow);draft['nodes'][1]['system_prompt']='Revised instructions';draft['mappers']={};draft['routers']={'coordinator':[]}
        changed=self.put(draft);self.assertEqual(changed.status_code,200,changed.text)
        self.assertEqual(changed.json()['routers'],{'coordinator':[]})
        self.assertEqual(changed.json()['mappers'],{})
        draft=body(changed.json());draft['routers']={};reset=self.put(draft)
        self.assertEqual(reset.json()['routers'],{})
        # A new console owner reloads the same persisted config without execution.
        from angelus.modules.console_module.console_state import ConsoleState
        console=ConsoleState(self.core.workspaces.get('editor').state_path)
        projected=self.core.swarm_graph._workflow_document(console.blueprint())
        self.assertEqual(projected['revision'],reset.json()['revision'])

    def test_missing_precondition_and_conflict_preserve_current(self):
        initial=self.get();draft=self.two_nodes()
        self.assertEqual(self.client.put(self.url,json=draft).status_code,428)
        self.assertEqual(self.put(draft,initial['revision']).status_code,200)
        committed=self.get()
        conflict=self.put(body(initial),initial['revision'])
        self.assertEqual(conflict.status_code,409);self.assertEqual(conflict.json()['detail']['code'],'revision_conflict')
        self.assertEqual(self.get()['revision'],committed['revision'])

    def test_legacy_single_operation_changes_revision_and_plan_does_not(self):
        initial=self.get()
        self.core.swarm_graph.add_agent('editor','worker','Instructions')
        updated=self.get();self.assertNotEqual(updated['revision'],initial['revision'])
        console=self.core.sessions.get('editor').console;blueprint=console.blueprint();blueprint.plans['coordinator']=TaskPlan(goal='Plan only');console.replace(blueprint)
        self.assertEqual(self.get()['revision'],updated['revision'])

    def test_invalid_complete_drafts_never_partially_write(self):
        original=self.get();valid=self.two_nodes()
        invalid=[]
        bad=json.loads(json.dumps(valid));bad['edges'].append({'source':'researcher','target':'coordinator'});invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['nodes'].append(dict(bad['nodes'][1]));invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['nodes']=bad['nodes'][1:];invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['routers']={'researcher':['coordinator']};invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['mappers']={'researcher':'invalid'};invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['nodes'][1]['system_prompt']=' ';invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['edges']*=2;invalid.append(bad)
        bad=json.loads(json.dumps(valid));bad['nodes'][0]['system_prompt']='Wrong owner';invalid.append(bad)
        for document in invalid:
            with self.subTest(document=document):
                response=self.put(document,original['revision']);self.assertEqual(response.status_code,422,response.text)
                self.assertEqual(self.get()['revision'],original['revision'])

    def test_all_active_execution_phases_lock_commits(self):
        executor=self.core.sessions.get('editor').execution;draft=self.two_nodes()
        for state in ExecutionState:
            if not is_active_state(state):continue
            with self.subTest(state=state),patch.object(executor,'snapshot',return_value=SimpleNamespace(state=state,execution_id='active')):
                workflow=self.get();self.assertFalse(workflow['editable'])
                response=self.put(draft,workflow['revision']);self.assertEqual(response.status_code,409,response.text)
                self.assertEqual(response.json()['detail']['code'],'workflow_locked')

    def test_materialization_failure_restores_persistence_and_instances(self):
        session=self.core.sessions.get('editor');original=self.get();old_swarm=session.swarm;old_agents=session.agents
        def fail(_):
            session.swarm=object();session.agents=[object()];raise RuntimeError('injected failure')
        with patch.object(self.core.swarm_graph,'materialize',side_effect=fail):
            response=self.put(self.two_nodes(),original['revision'])
        self.assertEqual(response.status_code,500,response.text)
        self.assertEqual(response.json()['detail']['code'],'materialization_failed')
        self.assertEqual(self.get()['revision'],original['revision'])
        self.assertIs(session.swarm,old_swarm);self.assertIs(session.agents,old_agents)

    def test_delete_keeps_context_and_execution_history(self):
        self.assertEqual(self.put(self.two_nodes()).status_code,200)
        root=self.core.workspaces.get('editor').state_path;context=root/'agents/researcher/retained.txt';context.parent.mkdir(parents=True,exist_ok=True);context.write_text('history')
        result=self.put({'nodes':[{'id':'coordinator'}],'edges':[],'mappers':{},'routers':{}})
        self.assertEqual(result.status_code,200,result.text);self.assertEqual(context.read_text(),'history')

    def test_execution_only_projection_does_not_overlay_current_workflow(self):
        self.assertEqual(self.put(self.two_nodes()).status_code,200)
        historical={'kind':'angelus.run-graph','execution_id':'old','state':'completed','nodes':[{'id':'coordinator','kind':'agent'}],'edges':[]}
        with patch.object(self.core.swarm_graph._projector,'project',return_value=historical):
            response=self.client.get('/api/sessions/editor/graph?execution_id=old&execution_only=true')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['edges'],[])
        self.assertEqual([node['id'] for node in response.json()['nodes']],['coordinator'])

    def _record_completed_execution(self, names):
        session=self.core.sessions.get('editor');executor=session.execution
        def seed(attempt):
            for name in names:
                attempt.journal.append('agent:completed',agent=name,data={'identity':{'origin':'blueprint','participation':'workflow','created_by':'user'}})
        executor.start(lambda controller:None,before_start=seed)
        self.assertTrue(executor.wait(5))
        return executor.snapshot().execution_id

    def test_workflow_save_refreshes_default_graph_and_agents_while_keeping_history(self):
        self.assertEqual(self.put(self.two_nodes()).status_code,200)
        execution_id=self._record_completed_execution(['coordinator','researcher'])
        before=self.client.get('/api/sessions/editor/graph').json()
        self.assertEqual({node['id'] for node in before['nodes']},{'coordinator','researcher'})
        current=self.get();draft=body(current)
        draft['nodes']=[{'id':'coordinator','system_prompt':''},{'id':'writer','system_prompt':'Write the final report'}]
        draft['edges']=[{'source':'coordinator','target':'writer'}]
        saved=self.put(draft,current['revision'])
        self.assertEqual(saved.status_code,200,saved.text)
        # Default idle projections must follow the saved blueprint even though a
        # completed attempt exists on disk.
        graph=self.client.get('/api/sessions/editor/graph').json()
        self.assertEqual([node['id'] for node in graph['nodes']],['coordinator','writer'])
        self.assertEqual(graph['edges'],[{'source':'coordinator','target':'writer','kind':'dependency'}])
        agents=self.client.get('/api/sessions/editor/agents').json()['agents']
        by_id={agent['id']:agent for agent in agents}
        self.assertEqual(set(by_id),{'coordinator','writer'})
        self.assertEqual(by_id['writer']['participation'],'workflow')
        self.assertEqual(by_id['writer']['origin'],'blueprint')
        # Existing agents keep their last execution state; new ones start idle.
        self.assertEqual(by_id['coordinator']['state'],'succeeded')
        self.assertIsNone(by_id['writer']['state'])
        # Explicit history queries still expose the completed attempt.
        for suffix in (f'?execution_id={execution_id}&execution_only=true',f'?execution_id={execution_id}'):
            historical=self.client.get('/api/sessions/editor/graph'+suffix).json()
            self.assertEqual({node['id'] for node in historical['nodes']},{'coordinator','researcher'})
            self.assertEqual(historical['execution_id'],execution_id)
        latest_only=self.client.get('/api/sessions/editor/graph?execution_only=true').json()
        self.assertEqual({node['id'] for node in latest_only['nodes']},{'coordinator','researcher'})

    def test_idle_edit_serializes_attempt_start(self):
        import threading
        executor=self.core.sessions.get('editor').execution
        started=threading.Event();errors=[]
        def start():
            try:
                executor.start(lambda controller:None);started.set()
            except Exception as exc:errors.append(exc)
        thread=threading.Thread(target=start)
        with executor.idle_edit():
            thread.start()
            self.assertFalse(started.wait(.05))
            self.assertIsNone(executor.attempt)
        thread.join(3)
        self.assertFalse(thread.is_alive());self.assertFalse(errors);self.assertTrue(started.is_set())
        self.assertTrue(executor.wait(3))

    def test_commit_materializes_workers_with_saved_instructions(self):
        connector=self.core.connectors.create({'name':'Fake endpoint','provider':'openai','model':'test-model','api_url':'https://example.test/v1','api_key':'test-key'})
        self.core.settings_service.set_default_connector('editor',connector.id)
        self.core.session_service.ensure_coordinator('editor')
        result=self.put(self.two_nodes())
        self.assertEqual(result.status_code,200,result.text)
        session=self.core.sessions.get('editor')
        worker=session.swarm.get_agent('researcher')
        self.assertEqual(worker.system_prompt,'Find evidence')
        previous_swarm=session.swarm
        draft=body(result.json());draft['nodes'][1]['system_prompt']='Updated evidence instructions'
        self.assertEqual(self.put(draft).status_code,200)
        self.assertIsNot(session.swarm,previous_swarm)
        self.assertEqual(session.swarm.get_agent('researcher').system_prompt,'Updated evidence instructions')
