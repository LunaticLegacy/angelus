"""Real Chromium acceptance using a temporary workflow and no model calls."""
import base64,json,os,socket,subprocess,sys,tempfile,threading,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request,urlopen
sys.path.insert(0,os.getcwd())
from fastapi import FastAPI
import uvicorn
from angelus.core import AngelusCore
from angelus.api import include_api_routes
from angelus.modules.execution_module import ExecutionState


def freeport():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]


def req(url,data=None,method=None):
    request=Request(url,data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type':'application/json'},method=method)
    with urlopen(request,timeout=20) as response:return json.load(response)


with tempfile.TemporaryDirectory(prefix='trace-browser-') as temporary:
    core=AngelusCore(state_root=Path(temporary)/'state')
    core.session_service.create('editor','Trace demo',Path(temporary))
    from angelus.modules.execution_module.journal import ExecutionJournal
    root=core.workspaces.get('editor').state_path
    directory=root/'executions'/'run-one';directory.mkdir(parents=True)
    journal=ExecutionJournal(directory/'execution.events.ndjson','run-one')
    ids={'invocation_id':'inv','trace_call_id':'main','trace_attempt_id':'dispatch','round':1}
    journal.append('execution_started',{'message':'Find evidence'})
    journal.append('agent:start',{'invocation_id':'inv'},agent='coordinator')
    snapshot={'model':'fake-model','messages':[{'role':'system','content':'System instructions'},{'role':'user','content':'Find evidence 中文'}],'tools':[],'stream':True}
    journal.append('agent:remote_request',{**ids,'request_snapshot':snapshot},agent='coordinator')
    journal.append('agent:model_response',{**ids,'assistant_content':'Persisted answer 中文','reasoning_content':'Reasoning','usage':{'input':10,'output':2,'total':12}},agent='coordinator')
    journal.append('agent:usage',{**ids,'kind':'primary','usage':{'input':10,'output':2,'total':12}},agent='coordinator')
    journal.append('agent:complete',{'invocation_id':'inv'},agent='coordinator')
    journal.append('runtime:warning', {
        'severity':'warning', 'code':'connection_failed', 'source':'mcp',
        'message':'connection refused', 'details':{'server':'broken','transport':'stdio'},
    }, agent='coordinator', message='connection refused')
    journal.append('execution_completed',{})
    (directory/'execution-manifest.json').write_text(json.dumps({'execution_id':'run-one','attempt':1,'state':'completed','started_at':1,'finished_at':2}))
    app=FastAPI();include_api_routes(app,core)
    port=freeport();server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    driver_port=freeport();driver=subprocess.Popen(['chromedriver',f'--port={driver_port}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    sid=None
    try:
        for _ in range(100):
            try:req(f'http://127.0.0.1:{driver_port}/status');break
            except Exception:time.sleep(.1)
        base=f'http://127.0.0.1:{driver_port}'
        sid=req(base+'/session',{'capabilities':{'alwaysMatch':{'browserName':'chrome',
            'goog:chromeOptions':{'binary':'/usr/bin/chromium','args':['--headless=new','--no-sandbox','--disable-dev-shm-usage','--window-size=1500,1050']},
            'goog:loggingPrefs':{'browser':'ALL'}}}})['value']['sessionId']
        def command(path,data=None,method=None):return req(base+'/session/'+sid+path,data,method)['value']
        def js(script):return command('/execute/sync',{'script':script,'args':[]})
        def wait(script):
            for _ in range(100):
                if js(script):return
                time.sleep(.1)
            logs=command('/log',{'type':'browser'});print('Browser logs:',logs)
            raise AssertionError(script)
        def click(name):js(f"document.querySelector('#agent-workspace-dialog [data-aw=\"{name}\"]').click()")
        def escape():
            command('/actions',{'actions':[{'type':'key','id':'keyboard','actions':[
                {'type':'keyDown','value':'\ue00c'},{'type':'keyUp','value':'\ue00c'}]}]})
        def fill(selector,value,event='input'):
            js(f"{{const el=document.querySelector({json.dumps(selector)});el.value={json.dumps(value)};el.dispatchEvent(new Event('{event}',{{bubbles:true}}));}}")
        command('/url',{'url':f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN')");command('/refresh',{})
        wait("return document.querySelectorAll('#recent-sessions [data-session-select]').length===1")
        js("document.querySelector('[data-inspector-panel=inspector-trace]').click()")
        wait("return document.querySelectorAll('#trace .trace-event.kind-warning').length===1")
        assert js("return document.querySelector('#trace .trace-event.kind-warning').textContent.includes('MCP 服务器 broken 连接失败，已跳过')")
        assert js("return document.querySelector('#trace .trace-event.kind-warning').textContent.includes('connection refused')")
        assert js("return !document.getElementById('status').classList.contains('error')")
        def open_calls():
            js("document.querySelector('[data-inspector-panel=inspector-agents]').click()")
            wait("return !!document.querySelector('[data-context-agent=coordinator]')")
            js("document.querySelector('[data-context-agent=coordinator]').click()")
            wait("return document.getElementById('context-graph-dialog').open")
            js("document.querySelector('[data-context-dialog-tab=calls]').click()")
            wait("return !!document.querySelector('[data-call-id=main]')")
            wait("return document.querySelector('[data-cl=body]').textContent.includes('Find evidence 中文')")
        open_calls()
        assert js("return document.querySelector('[data-cl=counts]').textContent.includes('1')")
        js("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>{window.copiedRequest=text;}}})")
        js("[...document.querySelectorAll('[data-cl=body] button')].find(b=>b.textContent==='复制完整请求').click()")
        wait("return !!window.copiedRequest")
        assert json.loads(js('return window.copiedRequest'))==snapshot
        js("document.querySelector('[data-call-pane=output]').click()")
        wait("return document.querySelector('[data-cl=body]').textContent.includes('Persisted answer 中文')")
        command('/refresh',{})
        open_calls()
        js("document.querySelector('[data-call-pane=output]').click()")
        wait("return document.querySelector('[data-cl=body]').textContent.includes('Persisted answer 中文')")
        fill('[data-cl=search]','does-not-match')
        assert js("return document.querySelectorAll('[data-call-id]').length===0")
        fill('[data-cl=search]','fake-model')
        wait("return document.querySelectorAll('[data-call-id]').length===1")
        logs=command('/log',{'type':'browser'})
        assert not any(item['level']=='SEVERE' and 'Uncaught' in item['message'] for item in logs),logs
        assert not list(root.rglob('*.ndjson'))
        print('PASS: durable runtime warning trace, durable call list, lazy request/output, exact full request copy, browser refresh, search, no model APIs or NDJSON writes')
    finally:
        if sid:
            try:req(base+'/session/'+sid,method='DELETE')
            except Exception:pass
        driver.terminate();driver.wait(timeout=10);server.should_exit=True;thread.join(timeout=10)
