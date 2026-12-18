"""Chromium acceptance check using temporary sessions and mocked model discovery.

Requires local chromium and chromedriver binaries; run from the repository root.
No real model service is called. Screenshot is written to /tmp.
"""
import base64,json,os,subprocess,sys,tempfile,threading,time,socket
from pathlib import Path
from urllib.request import Request,urlopen
sys.path.insert(0,os.getcwd())
from fastapi import FastAPI
import uvicorn
from angelus.core import AngelusCore
from angelus.api import include_api_routes
from llmfetcher import LLMFetcher
from llmfetcher.model_discovery import ModelList,ModelInfo

def freeport():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def req(url,data=None,method=None):
 r=Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'},method=method)
 with urlopen(r,timeout=20) as f:return json.load(f)
with tempfile.TemporaryDirectory(prefix='connector-browser-') as tmp:
 core=AngelusCore(state_root=Path(tmp)/'state');app=FastAPI();include_api_routes(app,core)
 core.session_service.create('ui-check','UI check',Path(tmp))
 a=core.connectors.create(dict(name='DeepSeek · 日常',provider='anthropic',model='deepseek-flash',api_url='https://api.deepseek.com/anthropic',api_key='dummy-test-key'))
 b=core.connectors.create(dict(name='Claude · 开发',provider='anthropic',model='claude-custom',api_url='',api_key='dummy-test-key'))
 LLMFetcher.list_models=staticmethod(lambda *a,**kw:ModelList((ModelInfo('deepseek-flash','DeepSeek Flash'),ModelInfo('deepseek-v4-pro','DeepSeek Pro'))))
 port=freeport();server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'))
 thread=threading.Thread(target=server.run,daemon=True);thread.start()
 driverport=freeport();driver=subprocess.Popen(['chromedriver',f'--port={driverport}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 sid=None
 try:
  for _ in range(80):
   try:req(f'http://127.0.0.1:{driverport}/status');break
   except Exception:time.sleep(.1)
  base=f'http://127.0.0.1:{driverport}'
  sid=req(base+'/session',{'capabilities':{'alwaysMatch':{'browserName':'chrome','goog:chromeOptions':{'binary':'/usr/bin/chromium','args':['--headless=new','--no-sandbox','--disable-dev-shm-usage','--window-size=1400,1100']},'goog:loggingPrefs':{'browser':'ALL'}}}})['value']['sessionId']
  def command(path,data=None,method=None):return req(base+'/session/'+sid+path,data,method)['value']
  def js(script):return command('/execute/sync',{'script':script,'args':[]})
  def wait(script):
   for _ in range(70):
    if js(script):return
    time.sleep(.15)
   raise AssertionError(script)
  command('/url',{'url':f'http://127.0.0.1:{port}'})
  js("localStorage.setItem('angelusLocale','zh-CN')")
  command('/refresh',{})
  wait("return document.querySelectorAll('[data-edit-connector]').length===3")
  js("document.getElementById('open-settings').click()")
  wait("return document.getElementById('settings-dialog').open")
  js("document.getElementById('fetch-models').click()")
  wait("return document.querySelectorAll('.remote-model-option').length===2")
  js("document.querySelectorAll('.remote-model-option')[1].click()")
  assert js("return document.getElementById('model').value")=='deepseek-v4-pro'
  assert js("return document.querySelectorAll('.remote-model-option').length")==2
  assert js("return document.querySelectorAll('.remote-model-option[aria-pressed=\"true\"]').length")==1
  assert js("return document.getElementById('composer-connector').textContent").strip()=='临时连接'
  # Browsing another connector asks about the dirty draft.
  js(f"document.querySelector('[data-edit-connector=\"{b.id}\"]').click()")
  wait("return document.getElementById('connector-unsaved-dialog').open")
  js("document.getElementById('connector-keep-editing').click()")
  assert js("return document.getElementById('model').value")=='deepseek-v4-pro'
  assert js("return document.querySelectorAll('.remote-model-option').length")==2
  assert js("return document.querySelectorAll('.remote-model-option[aria-pressed=\"true\"]').length")==1
  js("document.getElementById('save-connector').click()")
  wait("return document.getElementById('connector-editor-feedback').dataset.state==='success'")
  assert core.connectors.config(a.id).model=='deepseek-v4-pro'
  assert js("return document.getElementById('composer-connector').textContent").strip()=='临时连接'
  js("document.getElementById('use-connector').click()")
  wait("return document.getElementById('composer-connector').textContent.includes('DeepSeek')")
  js("document.getElementById('model').value='deepseek-flash';document.getElementById('model').dispatchEvent(new Event('input',{bubbles:true}))")
  js(f"document.querySelector('[data-edit-connector=\"{b.id}\"]').click()")
  wait("return document.getElementById('connector-unsaved-dialog').open")
  js("document.getElementById('connector-save-continue').click()")
  wait("return document.getElementById('connector-editor-title').textContent.includes('Claude')")
  assert core.connectors.config(a.id).model=='deepseek-flash'
  assert js("return document.getElementById('composer-connector').textContent").strip()=='DeepSeek · 日常'
  js("document.getElementById('new-connector').click()")
  wait("return document.getElementById('connector-editor-title').textContent==='新建连接器'")
  js("document.getElementById('connector-name').value='Draft';document.getElementById('connector-name').dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('close-settings').click()")
  wait("return document.getElementById('connector-unsaved-dialog').open")
  js("document.getElementById('connector-discard').click()")
  wait("return !document.getElementById('settings-dialog').open")
  js("document.getElementById('open-settings').click()")
  js(f"document.querySelector('[data-edit-connector=\"{a.id}\"]').click()")
  wait("return document.getElementById('connector-editor-title').textContent.includes('DeepSeek')")
  js("document.getElementById('fetch-models').click()")
  wait("return document.querySelectorAll('.remote-model-option').length===2")
  Path('/tmp/angelus-connector-workspace.png').write_bytes(base64.b64decode(command('/screenshot')))
  # Check narrow layout and no horizontal overflow.
  command('/window/rect',{'width':600,'height':950})
  assert js("return document.getElementById('settings-dialog').scrollWidth<=document.getElementById('settings-dialog').clientWidth+2")
  logs=command('/log',{'type':'browser'})
  errors=[x['message'] for x in logs if x['level']=='SEVERE' and 'favicon' not in x['message']]
  print('BROWSER ERRORS:',errors)
  assert not any('Uncaught' in e for e in errors)
  print('PASS: visible models, selection, save separate from binding, dirty cancel/discard, explicit apply, desktop and narrow layout. Screenshot: /tmp/angelus-connector-workspace.png')
 finally:
  if sid:
   try:req(base+'/session/'+sid,method='DELETE')
   except Exception:pass
  driver.terminate();driver.wait(timeout=10);server.should_exit=True;thread.join(timeout=10)
