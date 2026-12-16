"""Real Chromium context-reader acceptance, with temporary data and mocked previews."""
import base64
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
import uvicorn
from angelus.api import include_api_routes
from angelus.core import AngelusCore


def freeport():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def req(url, data=None, method=None):
    with urlopen(Request(url, data=json.dumps(data).encode() if data is not None else None,
                         headers={'Content-Type':'application/json'}, method=method), timeout=20) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix='context-reader-browser-') as temporary:
    core=AngelusCore(state_root=Path(temporary)/'state')
    core.session_service.create('reader', 'Context reader', Path(temporary))
    app=FastAPI()
    mode={'fail':False, 'delay':0, 'version':1, 'calls':0}
    messages=[{'role':'system','content':'You are a careful researcher.\n'+('Long readable system prompt.\n'*120)},
              {'role':'system','content':'Compressed summary of earlier research.'},
              {'role':'user','content':'Find evidence about blue moons <script>window.bad=true</script>'},
              {'role':'assistant','content':'Inspecting the evidence.','tool_calls':[{'id':'c1','function':{'name':'read_file','arguments':'{"path":"notes.md"}'}}]},
              {'role':'tool','tool_call_id':'c1','content':'Evidence found in notes.'},
              {'role':'user','content':[{'type':'text','text':'Compare this image.'},{'type':'image_url','image_url':{'url':'attachment://sample'}}]}]
    messages += [{'role':'assistant' if i%2 else 'user','content':f'History message {i}'} for i in range(40)]
    @app.get('/api/sessions/{session_id}/agents/{agent}/context')
    def context(session_id: str, agent: str):
        return {'metadata':[{'index':90,'timeline':90,'source':'context','type':'user','length':123}], 'stats':{'messages':1}}
    @app.post('/api/sessions/{session_id}/agents/{agent}/context/request-preview')
    def preview(session_id: str, agent: str):
        mode['calls']+=1
        version=mode['version']
        time.sleep(mode['delay'])
        if mode['fail']: raise HTTPException(503,'Preview temporarily unavailable')
        request={'model':f'demo-v{version}','messages':messages,'temperature':0.4,'max_tokens':800,'stream':True,
                 'tools':[{'type':'function','function':{'name':'read_file','description':'Read a file','parameters':{'type':'object'}}}]}
        return {'request':request, 'stats':{'characters':len(json.dumps(messages)),'tool_schemas':1}}
    # Reproduce a browser retaining the previous positional tab translator.
    @app.get('/static/i18n.js')
    def old_translator():
        source=Path('frontend/static/i18n.js').read_text().replace(
            'for (const tab of ["prompt", "calls", "compaction", "graph"]) setText(`[data-context-dialog-tab="${tab}"]`, `context.${tab}`);',
            'setTexts("[data-context-dialog-tab]", ["context.graph", "context.prompt", "context.compaction", "context.calls"]);')
        return Response(source,media_type='text/javascript')
    include_api_routes(app,core)
    port=freeport();server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    driver_port=freeport();driver=subprocess.Popen(['chromedriver',f'--port={driver_port}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    sid=None
    try:
        base=f'http://127.0.0.1:{driver_port}'
        for _ in range(100):
            try:req(base+'/status');break
            except Exception:time.sleep(.1)
        sid=req(base+'/session',{'capabilities':{'alwaysMatch':{'browserName':'chrome','goog:chromeOptions':{
            'binary':'/usr/bin/chromium','args':['--headless=new','--no-sandbox','--disable-dev-shm-usage','--window-size=1440,1050']},'goog:loggingPrefs':{'browser':'ALL'}}}})['value']['sessionId']
        def command(path,data=None,method=None):return req(base+'/session/'+sid+path,data,method)['value']
        def js(script):return command('/execute/sync',{'script':script,'args':[]})
        def wait(script):
            for _ in range(100):
                if js(script):return
                time.sleep(.1)
            raise AssertionError(script)
        def native_click(selector):
            field=command('/element',{'using':'css selector','value':selector})
            command('/element/'+field['element-6066-11e4-a52e-4f735466cecf']+'/click',{})
        def clipboard():
            return command('/execute/async',{'script':"const done=arguments[arguments.length-1];navigator.clipboard.readText().then(done,error=>done('ERROR: '+error.message));",'args':[]})
        def locale(name):
            result=command('/execute/async',{'script':"const done=arguments[arguments.length-1];import('/static/i18n.js').then(module=>module.setLocale(arguments[0])).then(()=>done(true),error=>done(error.message));",'args':[name]})
            assert result is True,result
        def click(selector):js(f'document.querySelector({json.dumps(selector)}).click()')
        def search(value):js(f"{{const input=document.querySelector('[data-cr=search]');input.value={json.dumps(value)};input.dispatchEvent(new Event('input',{{bubbles:true}}));}}")
        command('/url',{'url':f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN');localStorage.removeItem('angelus.contextTab')")
        command('/refresh',{})
        wait("return document.querySelectorAll('#recent-sessions [data-session-select]').length===1")
        click('[data-inspector-panel=inspector-agents]')
        wait("return !!document.querySelector('[data-context-agent=coordinator]')")
        click('[data-context-agent=coordinator]')
        wait("return document.querySelectorAll('[data-context-entry]').length===47")
        assert js("return document.getElementById('context-tab-prompt').getAttribute('aria-selected')==='true' && document.getElementById('context-tab-prompt').textContent==='上下文'")
        # Every visible tab label must correspond to exactly its own panel.
        for tab,title in [('calls','调用'),('compaction','压缩输入'),('graph','实体图'),('prompt','上下文')]:
            click(f'#context-tab-{tab}')
            assert js(f"return document.getElementById('context-tab-{tab}').textContent==='{title}' && !document.getElementById('context-panel-{tab}').hidden")
            assert js("return [...document.querySelectorAll('.context-dialog-panel')].filter(panel=>!panel.hidden).length===1")
        locale('en')
        assert js("return [...document.querySelectorAll('[data-context-dialog-tab]')].map(el=>el.textContent).join('|')==='Context|Calls|Compaction input|Entity graph'")
        locale('zh-CN')
        assert js("return [...document.querySelectorAll('[data-context-dialog-tab]')].map(el=>el.textContent).join('|')==='上下文|调用|压缩输入|实体图'")
        assert js("return document.querySelector('[data-cr=title]').textContent.includes('系统')")
        assert js("return document.querySelector('[data-cr=body]').textContent.includes('careful researcher')")
        assert js("return !document.querySelector('[data-cr=body]').textContent.includes('"+'\"index\": 90'+"')")
        # Selection, filtering and safe text rendering do not reorder or mutate the request.
        click('[data-context-entry="message:2"]');assert js("return document.querySelector('[data-cr=body]').textContent.includes('<script>') && !window.bad")
        search('notes.md');assert js("return document.querySelectorAll('[data-context-entry]').length===1")
        click('[data-context-entry="message:3"]');assert js("return document.querySelector('[data-cr=body]').textContent.includes('tool_calls')")
        search('no-such-needle');assert js("return document.querySelector('[data-cr=list]').textContent.includes('没有匹配')")
        search('');click('[data-context-entry="tools"]');assert js("return document.querySelector('[data-cr=body]').textContent.includes('read_file')")
        click('[data-context-entry="message:5"]');assert js("return document.querySelector('[data-cr=body]').textContent.includes('attachment://sample')")
        click('[data-context-entry="message:0"]')
        js("document.querySelector('[data-cr=body]').scrollTop=220;document.querySelector('[data-cr=list]').scrollTop=90")
        click('[data-cr=refresh]');wait("return !document.querySelector('[data-cr=refresh]').disabled")
        assert js("return document.querySelector('[data-cr=body]').scrollTop===220 && document.querySelector('[data-cr=list]').scrollTop===90")
        assert js("return document.querySelector('[data-context-entry=\"message:0\"]').getAttribute('aria-pressed')==='true'")
        click('[data-cr=parameters] summary');assert js("return document.querySelector('[data-cr=parameters] pre').textContent.includes('demo-v1')")
        click('[data-cr=raw] summary');assert js("return JSON.parse(document.querySelector('[data-cr=raw] pre').textContent).messages.length===46")
        click('[data-cr=metadata] summary');assert js("return document.querySelector('[data-cr=metadata] pre').textContent.includes('90')")
        # Clipboard contains the complete JSON, independent of search/selection.
        command('/goog/cdp/execute',{'cmd':'Browser.grantPermissions','params':{
            'origin':f'http://127.0.0.1:{port}','permissions':['clipboardReadWrite','clipboardSanitizedWrite']}})
        expected=js("return document.querySelector('[data-cr=raw] pre').textContent")
        native_click('[data-cr=copy]');wait("return document.querySelector('[data-cr=copy-status]').textContent.includes('已复制')")
        assert clipboard()==expected
        assert len(json.loads(clipboard())['messages'])==46
        # Denied Clipboard API falls back to a selection inside the modal.
        js("window.savedWrite=navigator.clipboard.writeText.bind(navigator.clipboard);navigator.clipboard.writeText=()=>Promise.reject(new Error('denied'))")
        native_click('[data-cr=copy]');wait("return !document.querySelector('[data-cr=copy]').disabled")
        assert js("return document.querySelector('[data-cr=copy-status]').textContent.includes('已复制')")
        assert clipboard()==expected
        js("window.savedExec=document.execCommand;document.execCommand=()=>false")
        native_click('[data-cr=copy]');wait("return document.querySelector('[data-cr=copy-status]').textContent.includes('复制失败')")
        js("document.execCommand=window.savedExec;navigator.clipboard.writeText=window.savedWrite")

        # Failed refresh retains readable content and offers retry.
        mode['fail']=True;click('[data-cr=refresh]');wait("return document.querySelector('[data-cr=feedback]').textContent.includes('读取失败')")
        assert js("return document.querySelector('[data-cr=body]').textContent.includes('careful researcher')")
        mode['fail']=False;click('[data-cr=refresh]');wait("return !document.querySelector('[data-cr=refresh]').disabled")
        assert js("return !document.querySelector('[data-cr=feedback]').textContent")
        # Remember the tab; ignore an old request completing after close/reopen.
        click('#context-tab-compaction');click('#close-context-graph');click('[data-context-agent=coordinator]')
        assert js("return document.getElementById('context-tab-compaction').getAttribute('aria-selected')==='true'")
        click('#context-tab-prompt');wait("return document.querySelectorAll('[data-context-entry]').length===47")
        mode.update(delay=1.2,version=1);click('[data-cr=refresh]')
        wait("return document.querySelector('[data-cr=refresh]').disabled")
        time.sleep(.1);click('#close-context-graph');mode.update(delay=0,version=2)
        click('[data-context-agent=coordinator]');wait("return document.querySelector('[data-cr=parameters] pre').textContent.includes('demo-v2')")
        time.sleep(1.3);assert js("return document.querySelector('[data-cr=parameters] pre').textContent.includes('demo-v2')")
        # Desktop and narrow layout keep body and navigation usable.
        assert js("return document.querySelector('[data-cr=body]').clientHeight>200")
        Path('/tmp/angelus-context-reader.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/window/rect',{'width':600,'height':900})
        assert js("return document.getElementById('context-panel-prompt').scrollWidth<=document.getElementById('context-panel-prompt').clientWidth+2")
        assert js("return document.querySelector('[data-cr=body]').clientHeight>120 && document.querySelector('[data-cr=list]').clientHeight>30")
        Path('/tmp/angelus-context-reader-narrow.png').write_bytes(base64.b64decode(command('/screenshot')))
        errors=[item['message'] for item in command('/log',{'type':'browser'}) if item['level']=='SEVERE']
        assert not any('Uncaught' in error for error in errors),errors
        print('PASS: tab identity with cached legacy translator and locale switching, full JSON clipboard/fallback/failure, context navigation/search, tool and multimodal bodies, safe text, raw/parameters/metadata, scroll preservation, error/retry, remembered tab, stale response and narrow layout.')
    finally:
        if sid:
            try:req(base+'/session/'+sid,method='DELETE')
            except Exception:pass
        driver.terminate();driver.wait(timeout=10);server.should_exit=True;thread.join(timeout=10)
