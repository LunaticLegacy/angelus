"""Cross-layer identity/history invariants with no providers or real state."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from llmfetcher.swarm_module.execution_graph import ExecutionGraph
from angelus.modules.run_graph_module.models import RunGraph
from angelus.modules.run_graph_module.reducer import apply_live_snapshot, apply_journal_event
from angelus.modules.console_module.task_history import TaskHistoryStore

class Agent:
    system_prompt = 'offline'
    def add_hook(self, hook): pass

class AgentSemanticsTests(unittest.TestCase):
    def graph(self):
        graph=ExecutionGraph()
        for name in ('creator','dispatcher','recipient'):
            graph.add_agent(name,Agent())
        return graph

    def test_creation_dispatch_report_are_independent_and_state_cannot_overwrite(self):
        graph=self.graph()
        graph.execution_id='execution-1'
        task=graph.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='',
            reply_to='recipient',created_by='creator',dispatched_by='dispatcher')
        model=RunGraph('fixture','execution-1')
        apply_live_snapshot(model,graph.view_snapshot())
        node=model.nodes['worker']
        self.assertEqual((node.origin,node.created_by,node.dispatched_by,node.reply_to,node.participation),
            ('runtime','creator','dispatcher','recipient','task'))
        apply_journal_event(model,{'type':'agent:round','agent':'worker','data':{}},cursor=1)
        self.assertEqual(node.origin,'runtime')
        self.assertEqual(model.tasks[task.id]['execution_id'],'execution-1')

    def test_deleted_node_not_resurrected_by_task_audit(self):
        graph=self.graph()
        task=graph.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='',reply_to='recipient')
        graph.dynamic_remove_agent('worker')
        model=RunGraph('fixture',None)
        apply_live_snapshot(model,graph.view_snapshot())
        self.assertNotIn('worker',model.nodes)
        self.assertIn(task.id,model.tasks)

    def test_atomic_history_restore_never_queues_old_work_and_retains_origin(self):
        graph=self.graph()
        task=graph.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='',reply_to='recipient')
        graph.task_bus.claim_assignment(task.id)
        with TemporaryDirectory() as directory:
            store=TaskHistoryStore(Path(directory))
            store.capture(graph.task_history_snapshot)
            restored=self.graph()
            restored.add_agent('worker',Agent())
            restored.set_agent_identity('worker',origin='runtime',created_by='creator',participation='task')
            restored.restore_task_history(store.load())
            self.assertTrue(restored._dynamic_ready.empty())
            self.assertEqual(restored.task_bus.task_states()[task.id],'interrupted')
            self.assertEqual(restored.task_id_for_agent('worker'),task.id)
            new=restored.redispatch_task(agent_name='worker',objective='new',handoff='',reply_to='dispatcher',dispatched_by='creator')
            self.assertNotEqual(task.id,new.id)
            self.assertEqual(len(restored.view_snapshot().tasks),2)

    def test_runtime_workflow_node_is_not_task_participant(self):
        graph=self.graph()
        graph.dynamic_add_agent('worker',Agent(),created_by='creator')
        node=next(node for node in graph.view_snapshot().nodes if node.id=='worker')
        self.assertEqual((node.origin,node.participation),('runtime','workflow'))
        with self.assertRaises(ValueError):
            graph.redispatch_task(agent_name='worker',objective='new',handoff='',reply_to='recipient')

    def test_invalid_targets_leave_no_node_or_assignment(self):
        graph=self.graph()
        graph.add_routing_node('router',lambda _:[])
        for recipient in ('missing','worker','router'):
            with self.subTest(recipient=recipient), self.assertRaises(ValueError):
                graph.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='',reply_to=recipient)
            self.assertNotIn('worker',graph.agent_dict)
            self.assertFalse(graph.task_bus.task_states())

    def test_task_api_pages_details_and_restores_without_running(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from angelus.core import AngelusCore
        from angelus.api import include_api_routes
        from angelus.modules.application_module.task_history_service import persist_task_history
        with TemporaryDirectory() as directory:
            root=Path(directory)
            core=AngelusCore(state_root=root/'state')
            core.session_service.create('demo','Demo',root)
            session=core.sessions.get('demo')
            graph=self.graph()
            graph.execution_id='first'
            first=graph.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='bounded handoff',reply_to='recipient',created_by='creator',dispatched_by='dispatcher')
            graph.task_bus.set_terminal_state(first.id,'completed')
            graph.execution_id='second'
            second=graph.redispatch_task(agent_name='worker',objective='second objective',handoff='',reply_to='creator',dispatched_by='dispatcher')
            session.swarm=graph
            persist_task_history(session)
            session.swarm=None
            app=FastAPI();include_api_routes(app,core)
            with TestClient(app) as client:
                base='/api/sessions/demo/agents/worker/tasks'
                page=client.get(base+'?limit=1').json()
                self.assertEqual(page['tasks'][0]['id'],second.id)
                self.assertEqual(page['next_cursor'],1)
                old=client.get(base+'?before=1&limit=1').json()['tasks'][0]
                self.assertEqual(old['id'],first.id)
                detail=client.get(base+'/'+first.id).json()['task']
                self.assertEqual(detail['dispatched_by'],'dispatcher')
                self.assertEqual(detail['reply_to'],'recipient')
                self.assertEqual(detail['handoff'],'bounded handoff')
                self.assertEqual(client.get(base+'?limit=201').status_code,422)
                self.assertEqual(client.get(base+'/missing').status_code,404)
                self.assertIsNone(session.swarm)

    def test_fresh_core_rebuild_restores_task_identity_and_history_without_running(self):
        from angelus.core import AngelusCore
        from angelus.modules.application_module.task_history_service import persist_task_history
        with TemporaryDirectory() as directory:
            root=Path(directory)
            core=AngelusCore(state_root=root/'state')
            core.session_service.create('demo','Demo',root)
            connector=core.connectors.create({'name':'offline','provider':'openai','model':'test-model','api_url':'https://example.test/v1','api_key':'offline-test-key'})
            core.settings_service.set_default_connector('demo',connector.id)
            core.session_service.ensure_coordinator('demo')
            session=core.sessions.get('demo')
            session.console.add_worker('worker','offline instructions',origin='runtime',created_by='coordinator',participation='task')
            task=session.swarm.dispatch_task(agent_name='worker',agent_instance=Agent(),objective='inspect',handoff='',reply_to='coordinator',dispatched_by='coordinator')
            session.swarm._graph.task_bus.claim_assignment(task.id)
            persist_task_history(session)
            fresh=AngelusCore(state_root=root/'state')
            fresh.session_service.ensure_coordinator('demo')
            rebuilt=fresh.sessions.get('demo')
            snapshot=rebuilt.swarm.view_snapshot()
            node=next(node for node in snapshot.nodes if node.id=='worker')
            self.assertEqual((node.origin,node.created_by,node.participation),('runtime','coordinator','task'))
            self.assertEqual(snapshot.task_states[task.id],'interrupted')
            self.assertTrue(rebuilt.swarm._graph._dynamic_ready.empty())
            replacement=rebuilt.swarm.redispatch_task(agent_name='worker',objective='new',handoff='',reply_to='coordinator',dispatched_by='coordinator')
            self.assertNotEqual(replacement.id,task.id)
            self.assertEqual(len(rebuilt.swarm.view_snapshot().tasks),2)
