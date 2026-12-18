"""Private scope isolation, live policy inheritance and independent pin injection."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from angelus.modules.note_module.context_provider import NoteContextProvider
from angelus.modules.note_module.policy import NoteIndexPolicy
from angelus.modules.note_module.store import NoteError, NoteStore


class NoteScopeTests(unittest.TestCase):
    """Agent/Session/Project/Global storage boundaries and index policy."""

    def test_scope_boundaries_and_no_project_creation(self):
        """Unassigned Sessions have no Project store and Agent notes never leak."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            a = NoteStore(root / 's1', root / 'global', agent_name='a')
            b = NoteStore(root / 's1', root / 'global', agent_name='b')
            other = NoteStore(root / 's2', root / 'global', agent_name='a')
            private = a.create('agent', 'private', 'secret')
            shared = a.create('session', 'shared', 'session body')
            global_note = a.create('global', 'global', 'global body')
            self.assertEqual(b.list('agent'), [])
            with self.assertRaises(NoteError):
                b.read('agent', private.note_id)
            self.assertEqual(b.read('session', shared.note_id).title, 'shared')
            self.assertEqual(other.list('session'), [])
            self.assertEqual(other.read('global', global_note.note_id).title, 'global')
            self.assertFalse((root / 'projects').exists())
            with self.assertRaises(NoteError):
                a.list('project')

    def test_project_scope_follows_only_the_resolved_project_store(self):
        """Two Sessions sharing one Project store read it; another Project never does."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first = NoteStore(root / 's1', root / 'global', agent_name='a', project_root=root / 'projects' / 'p1')
            second = NoteStore(root / 's2', root / 'global', agent_name='a', project_root=root / 'projects' / 'p1')
            other = NoteStore(root / 's3', root / 'global', agent_name='a', project_root=root / 'projects' / 'p2')
            note = first.create('project', 'shared', 'project body')
            self.assertEqual(second.read('project', note.note_id).title, 'shared')
            self.assertEqual(other.list('project'), [])
            with self.assertRaises(NoteError):
                other.read('project', note.note_id)
            self.assertEqual(first.list('session'), [])
            self.assertEqual(second.list('session'), [])
            self.assertTrue((root / 'projects' / 'p1' / 'notes.sqlite3').is_file())
            self.assertNotIn(note.note_id, [item.note_id for item in other.list('project', include_inactive=True)])

    def test_defaults_overrides_live_refresh_and_pins(self):
        """Global injection needs an explicit read grant; pins stay independent."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            session = root / 'sessions' / 's'
            store = NoteStore(session, root / 'global', agent_name='a')
            note = store.create('global', 'global title', 'global body')
            policy = NoteIndexPolicy(root, session, 'a')
            denied = NoteContextProvider(store, 'a', policy=policy)
            self.assertEqual(denied.build_blocks(None), [])
            policy.update({'global': True}, global_default=True)
            self.assertEqual(denied.build_blocks(None), [])
            provider = NoteContextProvider(store, 'a', policy=policy, global_read=True)
            text = ''.join(block.content for block in provider.build_blocks(None))
            self.assertIn('global title', text)
            self.assertNotIn('global body', text)
            policy.update({'global': False})
            store.pin('a', 'global', note.note_id)
            text = ''.join(block.content for block in provider.build_blocks(None))
            self.assertIn('global body', text)
            self.assertNotIn('angelus_note_index', text)
            child = NoteIndexPolicy(root, session, 'child')
            self.assertTrue(child.view()['effective']['global'])
            policy.update({'global': None})
            self.assertTrue(policy.view()['effective']['global'])
            store.delete('global', note.note_id)
            self.assertEqual(provider.build_blocks(None), [])

    def test_api_scopes_project_notes_and_policy(self):
        """HTTP exposes Project notes for an assigned Session and keeps Agent rules."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from angelus.core import AngelusCore
        from angelus.api import include_api_routes
        with TemporaryDirectory() as directory:
            root = Path(directory)
            core = AngelusCore(state_root=root / 'state')
            core.project_service.create_project('Demo Project', 'demo-project')
            core.session_service.create('demo', 'Demo', root, 'demo-project')
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                base = '/api/sessions/demo'
                self.assertEqual(client.get(base + '/notes?scope=agent').status_code,422)
                self.assertEqual(client.get(base + '/notes?scope=agent&agent=missing').status_code,404)
                self.assertEqual(client.get(base + '/notes?scope=project').status_code,200)
                self.assertEqual(client.get(base + '/notes?scope=project&agent=all').status_code,200)
                created = client.post(base + '/notes?agent=all', json={'scope': 'project', 'title': 'shared', 'content': 'project body'})
                self.assertEqual(created.status_code,201, created.text)
                listed = client.get(base + '/notes?scope=project').json()
                self.assertEqual([note['title'] for note in listed['notes']], ['shared'])
                self.assertTrue(listed['index_enabled'])
                response = client.patch(base + '/note-index?global_default=true', json={'global': True})
                self.assertEqual(response.status_code,200)
                self.assertTrue(client.get(base + '/note-index?agent=coordinator').json()['effective']['global'])
                self.assertEqual(client.patch(base + '/note-index?agent=coordinator', json={'global': 'false'}).status_code,422)
                self.assertEqual(client.get(base + '/notes?scope=global&agent=').status_code,200)
                self.assertEqual(client.get(base + '/notes?scope=global&agent=all').status_code,200)
                self.assertEqual(client.get(base + '/notes?scope=session&agent=all').status_code,200)
                self.assertEqual(client.get(base + '/notes?scope=agent&agent=all').status_code,422)

    def test_api_list_includes_all_agent_pin_targets(self):
        """Note list exposes all Agent pin targets independently of current Agent."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from angelus.core import AngelusCore
        from angelus.api import include_api_routes
        with TemporaryDirectory() as directory:
            root = Path(directory)
            core = AngelusCore(state_root=root / "state")
            core.session_service.create("demo", "Demo", root)
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                base = "/api/sessions/demo"
                created = client.post(base + "/notes?agent=all", json={
                    "scope": "session", "title": "Shared", "content": "Body",
                })
                other = client.post(base + "/notes?agent=all", json={
                    "scope": "session", "title": "Other", "content": "Unpinned",
                })
                self.assertEqual(created.status_code,201, created.text)
                self.assertEqual(other.status_code,201, other.text)
                note_id = created.json()["note_id"]
                other_id = other.json()["note_id"]
                pinned = client.post(base + f"/notes/session/{note_id}/pin?agent=coordinator")
                self.assertEqual(pinned.status_code,200, pinned.text)
                workspace = core.workspaces.get("demo")
                second = NoteStore(workspace.state_path, core.state_root / "global", agent_name="researcher")
                second.pin("researcher", "session", note_id)

                listed = client.get(base + "/notes?scope=session&agent=all").json()
                by_id = {note["note_id"]: note for note in listed["notes"]}
                self.assertEqual(["coordinator", "researcher"], by_id[note_id]["pinned_agents"])
                self.assertEqual([], by_id[other_id]["pinned_agents"])
                self.assertEqual([], listed["pins"])

                current = client.get(base + "/notes?scope=session&agent=coordinator").json()
                current_by_id = {note["note_id"]: note for note in current["notes"]}
                self.assertEqual(["coordinator", "researcher"], current_by_id[note_id]["pinned_agents"])
                self.assertEqual([["session", note_id]], current["pins"])

    def test_api_rejects_project_scope_for_unassigned_session(self):
        """A legacy Session without project_id cannot use Project notes or policy."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from angelus.core import AngelusCore
        from angelus.api import include_api_routes
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / 'state'
            state.mkdir(parents=True)
            (state / 'workspaces.json').write_text(json.dumps({
                'schema_version':1,
                'legacy_workspace_imported': True,
                'workspaces': [{
                    'session_id': 'legacy',
                    'name': 'Legacy',
                    'project_path': None,
                    'state_path': str(state / 'sessions' / 'legacy'),
                    'created_at':1.0,
                    'updated_at':1.0,
                    'last_activity_at':1.0,
                }],
            }), encoding='utf-8')
            core = AngelusCore(state_root=state)
            app = FastAPI()
            include_api_routes(app, core)
            with TestClient(app) as client:
                base = '/api/sessions/legacy'
                self.assertEqual(client.get(base + '/notes?scope=project').status_code,422)
                created = client.post(base + '/notes?agent=all', json={'scope': 'project', 'title': 'x', 'content': 'y'})
                self.assertEqual(created.status_code,422)
                self.assertEqual(client.patch(base + '/note-index?project_default=true', json={'project': True}).status_code,422)
                policy = client.get(base + '/note-index?agent=coordinator').json()
                self.assertIsNone(policy['project_id'])
                self.assertEqual(policy['project_overrides'], {'agent': None, 'session': None, 'project': None, 'global': None})

    def test_private_owner_cannot_escape_agent_directory(self):
        """Agent names that would traverse the Session directory are rejected."""
        with TemporaryDirectory() as directory:
            for owner in ('..', '../other', 'a/b', '.', ''):
                with self.subTest(owner=owner), self.assertRaises(NoteError):
                    NoteStore(Path(directory), agent_name=owner)
