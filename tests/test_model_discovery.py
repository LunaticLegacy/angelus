"""Remote discovery contract tests; no provider credentials or live requests."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from fastapi import FastAPI
from fastapi.testclient import TestClient
from angelus.api import include_api_routes
from angelus.core import AngelusCore
from llmfetcher import LLMFetcher
from llmfetcher.model_discovery import ModelDiscoveryError, ModelInfo, ModelList, list_models, model_list_url


class ModelDiscoveryTests(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(model_list_url('openai'), 'https://api.openai.com/v1/models')
        self.assertEqual(model_list_url('anthropic'), 'https://api.anthropic.com/v1/models')
        self.assertEqual(model_list_url('anthropic', 'http://localhost:1234/proxy/v1/'), 'http://localhost:1234/proxy/v1/models')
        self.assertEqual(model_list_url('anthropic', 'https://api.deepseek.com/anthropic'), 'https://api.deepseek.com/models')
        self.assertEqual(model_list_url('openai', 'http://localhost:1234/v1'), 'http://localhost:1234/v1/models')
        self.assertEqual(model_list_url('anthropic', models_url='https://proxy.test/catalog'), 'https://proxy.test/catalog')
        for args in [('onnxruntime', ''), ('openai', 'file:///etc/passwd'), ('openai', 'https://key@host.test')]:
            with self.assertRaises(ModelDiscoveryError):
                model_list_url(*args)

    @patch('llmfetcher.model_discovery.build_opener')
    def test_pagination_names_and_auth(self, build):
        def response(data):
            return io.BytesIO(json.dumps(data).encode())
        build.return_value.open.side_effect = [
            response({'data': [{'id':'b','display_name':'Bee'}], 'has_more':True,'last_id':'b'}),
            response({'data': [{'id':'a'}, {'id':'b','display_name':'Bee'}], 'has_more':False}),
        ]
        result = LLMFetcher.list_models('anthropic', 'secret')
        self.assertEqual(result, ModelList((ModelInfo('a','a'),ModelInfo('b','Bee'))))
        calls = build.return_value.open.call_args_list
        self.assertIn('after_id=b', calls[1].args[0].full_url)
        self.assertEqual(calls[0].args[0].get_header('X-api-key'), 'secret')
        self.assertEqual(calls[0].args[0].get_header('Anthropic-version'), '2023-06-01')

    @patch('llmfetcher.model_discovery.build_opener')
    def test_openai_auth_and_empty_list(self, build):
        build.return_value.open.return_value = io.BytesIO(b'{"data":[]}')
        self.assertEqual(list_models('openai', 'secret').models, ())
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'), 'Bearer secret')

    @patch('llmfetcher.model_discovery.build_opener')
    def test_deepseek_discovery_uses_bearer_despite_messages_protocol(self, build):
        build.return_value.open.return_value = io.BytesIO(b'{"data":[]}')
        list_models('anthropic', 'secret', 'https://api.deepseek.com/anthropic')
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, 'https://api.deepseek.com/models')
        self.assertEqual(request.get_header('Authorization'), 'Bearer secret')
        self.assertIsNone(request.get_header('X-api-key'))

    @patch('llmfetcher.model_discovery.build_opener')
    def test_invalid_results(self, build):
        for data in [b'no json', b'{}', b'{"data":[{}]}', b'{"data":[],"has_more":true}']:
            build.return_value.open.return_value = io.BytesIO(data)
            with self.assertRaises(ModelDiscoveryError) as caught:
                list_models('openai')
            self.assertEqual(caught.exception.status_code, 502)

    @patch('llmfetcher.model_discovery.build_opener')
    def test_safe_http_errors_and_timeout(self, build):
        for upstream, expected in [(401,401),(403,403),(404,422),(429,429),(500,502),(302,502)]:
            build.return_value.open.side_effect = HTTPError('https://secret.test',upstream,'secret',{},None)
            with self.assertRaises(ModelDiscoveryError) as caught:
                list_models('openai','secret')
            self.assertEqual(caught.exception.status_code,expected)
            self.assertNotIn('secret',str(caught.exception))
        build.return_value.open.side_effect = TimeoutError('secret')
        with self.assertRaises(ModelDiscoveryError) as caught:
            list_models('openai')
        self.assertEqual(caught.exception.status_code,504)


class DiscoveryApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.core = AngelusCore(state_root=Path(self.directory.name)/'state')
        self.app = FastAPI()
        include_api_routes(self.app,self.core)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.saved = self.client.post('/api/connectors',json={
            'name':'Test','provider':'openai','model':'keep-me',
            'api_url':'https://example.test/v1','api_key':'stored-secret'}).json()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.directory.cleanup()

    @patch.object(LLMFetcher,'list_models',return_value=ModelList((ModelInfo('m','Model M'),)))
    def test_saved_key_and_no_mutation(self, discovery):
        response=self.client.post('/api/connectors/models',json={
            'connector_id':self.saved['id'],'provider':'openai','api_url':'https://example.test/v1'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json(),{'models':[{'id':'m','name':'Model M'}],'has_more':False})
        self.assertEqual(discovery.call_args.kwargs['api_key'],'stored-secret')
        self.assertNotIn('stored-secret',response.text)
        self.assertEqual(self.client.get('/api/connectors').json()['connectors'],[self.saved])

    @patch.object(LLMFetcher,'list_models',return_value=ModelList(()))
    def test_changed_target_requires_explicit_key(self, discovery):
        draft={'connector_id':self.saved['id'],'provider':'openai','api_url':'https://other.test/v1'}
        self.assertEqual(self.client.post('/api/connectors/models',json=draft).status_code,422)
        discovery.assert_not_called()
        draft['api_key']='replacement'
        self.assertEqual(self.client.post('/api/connectors/models',json=draft).status_code,200)
        self.assertEqual(discovery.call_args.kwargs['api_key'],'replacement')

    @patch.object(LLMFetcher,'list_models',return_value=ModelList(()))
    def test_discovery_override_origin(self, discovery):
        draft={'connector_id':self.saved['id'],'provider':'openai','api_url':'https://example.test/v1',
               'models_url':'https://other.test/models'}
        self.assertEqual(self.client.post('/api/connectors/models',json=draft).status_code,422)
        discovery.assert_not_called()

    @patch.object(LLMFetcher,'list_models',side_effect=ModelDiscoveryError('Model discovery timed out',504))
    def test_draft_error(self, discovery):
        response=self.client.post('/api/connectors/models',json={'provider':'openai','api_key':'draft-secret'})
        self.assertEqual(response.status_code,504)
        self.assertNotIn('draft-secret',response.text)

    @patch.object(LLMFetcher,'fetch')
    def test_connection_probe_uses_draft_and_keeps_binding(self, fetch):
        from types import SimpleNamespace
        fetch.return_value=SimpleNamespace(content='OK',reasoning_content='')
        response=self.client.post('/api/connectors/test',json={
            'connector_id':self.saved['id'],'provider':'openai',
            'model':'probe-model','api_url':'https://example.test/v1'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json(),{'ok':True})
        self.assertEqual(fetch.call_args.kwargs['max_tokens'],32)
        self.assertEqual(self.client.get('/api/connectors').json()['connectors'],[self.saved])

    @patch.object(LLMFetcher,'fetch',side_effect=RuntimeError('private-key-and-body'))
    def test_connection_probe_does_not_expose_upstream_error(self, fetch):
        response=self.client.post('/api/connectors/test',json={
            'connector_id':self.saved['id'],'provider':'openai',
            'model':'probe-model','api_url':'https://example.test/v1'})
        self.assertEqual(response.status_code,502)
        self.assertNotIn('private-key',response.text)
