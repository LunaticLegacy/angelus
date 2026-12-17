"""First-run graph preparation uses the actual connector and never caches an empty graph."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from llmfetcher import AgentSwarm, LLMFetcher, RemoteRequestSnapshot

from angelus.api import include_api_routes
from angelus.core import AngelusCore


class SessionMaterializationTests(unittest.TestCase):
    """Exercise real factories/graphs with temporary credentials and fake model I/O."""

    def setUp(self) -> None:
        """Create a fresh Session with a catalog connector and no default binding."""
        self.temporary = TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.core = AngelusCore(state_root=self.root / 'state')
        self.core.session_service.create('fresh', 'Fresh', self.root)
        self.connector = self.core.settings_service.create_connector({
            'name': 'Explicit', 'provider': 'openai', 'model': 'fake-explicit',
            'api_url': '', 'api_key': 'test-key',
        })
        self.session = self.core.sessions.get('fresh')

    def tearDown(self) -> None:
        """Remove temporary data; these tests never use the user's state root."""
        self.core.shutdown()
        self.temporary.cleanup()

    def test_explicit_connector_materializes_coordinator_without_default(self) -> None:
        """A per-run selection reaches graph assembly without becoming a saved default."""
        self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        self.assertIs(self.session.coordinator, self.session.swarm.get_agent('coordinator'))
        self.assertFalse(self.session.runtime_agents_dirty)
        self.assertIsNone(self.core.session_preferences.get('fresh').default_connector_id)

    def test_cached_role_with_empty_graph_is_repaired(self) -> None:
        """Recover the inconsistent in-memory state left by the original failure."""
        self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        coordinator = self.session.coordinator
        self.session.swarm = AgentSwarm()
        self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        self.assertIs(coordinator, self.session.swarm.get_agent('coordinator'))

    def test_failed_materialization_is_dirty_and_retry_rebuilds(self) -> None:
        """A graph construction error cannot mark a cached role ready for execution."""
        with patch.object(self.core.swarm_graph, 'materialize', side_effect=RuntimeError('build failed')):
            with self.assertRaisesRegex(RuntimeError, 'build failed'):
                self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        self.assertTrue(self.session.runtime_agents_dirty)
        failed_coordinator = self.session.coordinator
        self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        self.assertIsNot(failed_coordinator, self.session.coordinator)
        self.assertIs(self.session.coordinator, self.session.swarm.get_agent('coordinator'))
        self.assertFalse(self.session.runtime_agents_dirty)

    def test_explicit_connector_overrides_default_for_workers_too(self) -> None:
        """Every node in the prepared graph uses the same selected connector."""
        default = self.core.settings_service.create_connector({
            'name': 'Default', 'provider': 'openai', 'model': 'fake-default',
            'api_url': '', 'api_key': 'test-default',
        })
        self.core.settings_service.set_default_connector('fresh', default.id)
        self.session.console.add_worker('worker', 'Work')
        self.core.session_service.ensure_coordinator('fresh', connector_id=self.connector.id)
        for name in ('coordinator', 'worker'):
            agent = self.session.swarm.get_agent(name)
            self.assertIsNotNone(agent)
            self.assertEqual('fake-explicit', agent.llm_fetcher.default_backend_config.model)
        self.assertEqual(default.id, self.core.session_preferences.get('fresh').default_connector_id)

    def test_http_first_selected_coordinator_run_records_a_real_dispatch(self) -> None:
        """Submit the screenshot's flow through HTTP and require model and trace evidence."""
        def fake_stream(fetcher: LLMFetcher, **kwargs: object) -> Iterator[str]:
            """Publish the real request boundary, then return deterministic model text."""
            callback = kwargs['on_request']
            assert callable(callback)
            callback(RemoteRequestSnapshot(
                model=fetcher.default_backend_config.model,
                messages=[{'role': 'user', 'content': 'smoke'}],
                temperature=0, max_tokens=32, stream=True,
            ))
            yield 'Smoke completed'

        app = FastAPI()
        include_api_routes(app, self.core)
        with patch.object(LLMFetcher, 'fetch_stream', fake_stream), TestClient(app) as client:
            for target in ('coordinator', None):
                with self.subTest(target=target):
                    response = client.post('/api/runs', json={
                        'session_id': 'fresh', 'connector_id': self.connector.id,
                        'target_agent': target, 'message': 'smoke',
                    })
                    self.assertEqual(200, response.status_code, response.text)
                    self.assertTrue(self.session.execution.wait(5))
                    snapshot = self.session.execution.snapshot()
                    self.assertEqual('completed', snapshot.state, snapshot.error)
                    ledger = client.get('/api/sessions/fresh/agents/coordinator/calls').json()
                    self.assertEqual(1, ledger['stats']['primary'], ledger)
                    detail = client.get('/api/sessions/fresh/trace/calls/' + ledger['calls'][0]['id']).json()
                    self.assertEqual('Smoke completed', detail['assistant_content']['text'])
