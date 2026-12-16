"""Aggregate overview bounds and identity, independent from per-Agent timelines."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from angelus.core import AngelusCore
from llmfetcher.context_handlers.linear import ContextHandlerLinear

class AllAgentHistoryTests(unittest.TestCase):
    def test_overview_keeps_twenty_per_agent_and_single_view_keeps_two_hundred(self):
        with TemporaryDirectory() as directory:
            core=AngelusCore(state_root=Path(directory)/'state')
            core.session_service.create('demo','Demo',Path(directory))
            session=core.sessions.get('demo');session.console.add_worker('charlie','Review')
            root=core.workspaces.get('demo').state_path/'agents'
            for name in ['coordinator','charlie','dispatched-worker']:
                handler=ContextHandlerLinear(None)
                for index in range(205):handler.add_user_message(f'{name}-{index}')
                self.assertTrue(handler.save(root/name/'context.json'))
            overview=core.console_service.messages('demo','all',None,200)
            self.assertEqual(60,len(overview['messages']))
            self.assertEqual({'coordinator','charlie','dispatched-worker'},set(row['agent'] for row in overview['messages']))
            for name in ['coordinator','charlie','dispatched-worker']:
                entries=[row for row in overview['messages'] if row['agent']==name]
                self.assertEqual(20,len(entries));self.assertEqual(list(range(186,206)),[row['timeline'] for row in entries])
            self.assertFalse(overview['has_more']);self.assertIsNone(overview['next_cursor'])
            single=core.console_service.messages('demo','charlie',None,200)
            self.assertEqual(200,len(single['messages']));self.assertTrue(single['has_more'])
            self.assertEqual({'charlie'},set(row['agent'] for row in single['messages']))
