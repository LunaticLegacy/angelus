"""Private scope isolation, live policy inheritance and independent pin injection."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from angelus.modules.note_module.store import NoteStore, NoteError
from angelus.modules.note_module.policy import NoteIndexPolicy
from angelus.modules.note_module.context_provider import NoteContextProvider

class NoteScopeTests(unittest.TestCase):
 def test_scope_boundaries_and_no_project_creation(self):
  with TemporaryDirectory() as directory:
   root=Path(directory)
   a=NoteStore(root/'s1',root/'global',agent_name='a')
   b=NoteStore(root/'s1',root/'global',agent_name='b')
   other=NoteStore(root/'s2',root/'global',agent_name='a')
   private=a.create('agent','private','secret')
   shared=a.create('session','shared','session body')
   global_note=a.create('global','global','global body')
   self.assertEqual(b.list('agent'),[])
   with self.assertRaises(NoteError):b.read('agent',private.note_id)
   self.assertEqual(b.read('session',shared.note_id).title,'shared')
   self.assertEqual(other.list('session'),[])
   self.assertEqual(other.read('global',global_note.note_id).title,'global')
   self.assertFalse((root/'projects').exists())
   with self.assertRaises(NoteError):a.list('project')
 def test_defaults_overrides_live_refresh_and_pins(self):
  with TemporaryDirectory() as directory:
   root=Path(directory);session=root/'sessions'/'s'
   store=NoteStore(session,root/'global',agent_name='a')
   note=store.create('global','global title','global body')
   policy=NoteIndexPolicy(root,session,'a')
   provider=NoteContextProvider(store,'a',policy=policy)
   self.assertEqual(provider.build_blocks(None),[])
   policy.update({'global':True},global_default=True)
   text=''.join(block.content for block in provider.build_blocks(None))
   self.assertIn('global title',text);self.assertNotIn('global body',text)
   policy.update({'global':False})
   store.pin('a','global',note.note_id)
   text=''.join(block.content for block in provider.build_blocks(None))
   self.assertIn('global body',text);self.assertNotIn('angelus_note_index',text)
   child=NoteIndexPolicy(root,session,'child')
   self.assertTrue(child.view()['effective']['global'])
   policy.update({'global':None})
   self.assertTrue(policy.view()['effective']['global'])
   store.delete('global',note.note_id)
   self.assertEqual(provider.build_blocks(None),[])
 def test_api_rejects_unknown_agent_and_project_scope(self):
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  from angelus.core import AngelusCore
  from angelus.api import include_api_routes
  with TemporaryDirectory() as directory:
   root=Path(directory);core=AngelusCore(state_root=root/'state')
   core.session_service.create('demo','Demo',root)
   app=FastAPI();include_api_routes(app,core)
   with TestClient(app) as client:
    base='/api/sessions/demo'
    self.assertEqual(client.get(base+'/notes?scope=agent').status_code,422)
    self.assertEqual(client.get(base+'/notes?scope=agent&agent=missing').status_code,404)
    self.assertEqual(client.get(base+'/notes?scope=project').status_code,422)
    response=client.patch(base+'/note-index?global_default=true',json={'global':True})
    self.assertEqual(response.status_code,200)
    self.assertTrue(client.get(base+'/note-index?agent=coordinator').json()['effective']['global'])
    self.assertEqual(client.patch(base+'/note-index?agent=coordinator',json={'global':'false'}).status_code,422)
    self.assertEqual(client.get(base+'/notes?scope=global&agent=').status_code,200)
    self.assertEqual(client.get(base+'/notes?scope=global&agent=all').status_code,200)
    self.assertEqual(client.get(base+'/notes?scope=session&agent=all').status_code,200)
    self.assertEqual(client.get(base+'/notes?scope=agent&agent=all').status_code,422)

 def test_private_owner_cannot_escape_agent_directory(self):
  with TemporaryDirectory() as directory:
   for owner in ('..','../other','a/b','.', ''):
    with self.subTest(owner=owner),self.assertRaises(NoteError):
     NoteStore(Path(directory),agent_name=owner)
