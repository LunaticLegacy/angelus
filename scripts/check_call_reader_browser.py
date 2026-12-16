"""Chromium acceptance for execution-scoped call browsing, using real temp journals."""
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
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI
import uvicorn
from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.execution_module import ExecutionJournal


def freeport():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]


def req(url,data=None,method=None):
    with urlopen(Request(url,data=json.dumps(data).encode() if data is not None else None,
                         headers={'Content-Type':'application/json'},method=method),timeout=20) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix='call-reader-browser-') as temporary:
    core=AngelusCore(state_root=Path(temporary)/'state')
    core.session_service.create('reader','Calls reader',Path(temporary))
    root=core.workspaces.get('reader').state_path/'executions'
    def journal(identity,started,count):
        directory=root/identity;directory.mkdir(parents=True)
        (directory/'execution-manifest.json').write_text(json.dumps({'execution_id':identity,'attempt':started,'state':'completed','started_at':started,'finished_at':started+1}))
        output=ExecutionJournal(directory/'execution.events.ndjson',identity)
        for index in range(1,count+1):
            if index==count:
                output.append('agent:internal_usage',{'kind':'compaction','usage':{'input':20,'output':3,'total':23}},agent='coordinator',message='Summarized earlier evidence')
            output.append('agent:llm_request',{'round':index,'system_prompt':f'Configuration of {identity}',
                'message':'Find evidence','backend':{'model':f'{identity}-model'},'temperature':0.4,
                'max_tokens':1200,'tools':[{'name':'read_file','description':'Read a document'}]},agent='coordinator')
            output.append('agent:remote_request',{'round':index,'request':{'round':index,'model':f'{identity}-model',
                'request_id':f'{identity}-{index}','message_count':2,'input_characters':2500,'estimated_input_tokens':625},
                'request_content':{'omitted_messages':3,'messages':[{'role':'user','content':f'{identity} input {index}\n'+'Evidence <script>window.bad=true</script>\n'*80}]}},agent='coordinator')
            if index==count:output.append('agent:retry',{'round':index},agent='coordinator')
            output.append('agent:usage',{'round':index,'kind':'primary','usage':{'input':100,'output':20,'cached':60,'reasoning':2,'total':120}},agent='coordinator')
            tool={'name':'read_file','call_id':f'{identity}-{index}','args':{'path':'notes.md'},'ok':False,'result':{'text':'Permission denied','images':[{}]},'duration_ms':12}
            output.append('agent:round',{'round':index,'assistant_content':f'{identity} answer {index}',
                'reasoning_content':'Compare sources carefully','duration_ms':450,'model_duration_ms':400,
                'tool_calls':[tool] if index==count else []},agent='coordinator')
            if index==count:output.append('agent:tools_completed',{'round':index,'tool_calls':[tool]},agent='coordinator')
        return output
    journal('history',1,2);latest=journal('latest',2,24)
    empty=root/'empty';empty.mkdir();(empty/'execution-manifest.json').write_text(json.dumps({'execution_id':'empty','started_at':0,'attempt':0,'state':'completed'}))
    # Fault injection wraps the actual disk projection, not a fabricated ledger.
    original=core.console_service.calls
    faults={'fail':False,'delay_id':None,'started':False}
    def calls(session_id,agent,limit=200,execution_id=None):
        if faults['fail']:raise RuntimeError('temporary ledger failure')
        if execution_id==faults['delay_id'] and execution_id is not None:
            faults['started']=True;time.sleep(1.2)
        return original(session_id,agent,limit,execution_id)
    core.console_service.calls=calls
    app=FastAPI();include_api_routes(app,core)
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
        def click(selector):js(f'document.querySelector({json.dumps(selector)}).click()')
        def execute(identity):js(f"{{const select=document.querySelector('[data-cl=execution]');select.value={json.dumps(identity)};select.dispatchEvent(new Event('change',{{bubbles:true}}));}}")
        def search(query):js(f"{{const field=document.querySelector('[data-cl=search]');field.value={json.dumps(query)};field.dispatchEvent(new Event('input',{{bubbles:true}}));}}")
        command('/url',{'url':f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN');localStorage.setItem('angelus.contextTab','calls')")
        command('/refresh',{})
        wait("return document.querySelectorAll('#recent-sessions [data-session-select]').length===1")
        click('[data-inspector-panel=inspector-agents]');wait("return !!document.querySelector('[data-context-agent=coordinator]')")
        click('[data-context-agent=coordinator]');wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===25")
        assert js("return document.querySelector('[data-cl=counts]').textContent.includes('主调用 24 轮')")
        assert js("return document.querySelector('[data-cl=list] button').dataset.callId==='coordinator:primary:24'")
        assert js("return document.querySelector('[data-cl=scope]').textContent.includes('latest')")
        assert js("return document.querySelector('[data-cl=body]').textContent.includes('已截断') && !window.bad")
        click('[data-call-pane=output]');assert js("return document.querySelector('[data-cl=body]').textContent.includes('latest answer 24') && document.querySelector('[data-cl=body]').textContent.includes('Compare sources')")
        click('[data-call-pane=tools]');assert js("return document.querySelector('[data-cl=body]').textContent.includes('notes.md') && document.querySelector('[data-cl=body]').textContent.includes('Permission denied') && document.querySelector('[data-cl=body]').textContent.includes('1 张图')")
        click('[data-call-pane=details]');assert js("return document.querySelector('[data-cl=body]').textContent.includes('latest-24')")
        # Kind/search filters do not alter execution-wide counters.
        click('[data-call-filter=internal]');assert js("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===1")
        click('[data-call-pane=input]');assert js("return document.querySelector('[data-cl=body]').textContent.includes('未保存独立')")
        assert js("return document.querySelector('[data-cl=counts]').textContent.includes('主调用 24 轮')")
        click('[data-call-filter=primary]');search('read_file');assert js("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===1")
        search('not-a-call');assert js("return document.querySelector('[data-cl=list]').textContent.includes('没有匹配')")
        search('');click('[data-call-filter=all]')
        # Reading position and selected row survive manual refresh.
        click('[data-call-pane=input]');js("document.querySelector('[data-cl=body]').scrollTop=80;document.querySelector('[data-cl=list]').scrollTop=100")
        click('[data-cl=refresh]');wait("return !document.querySelector('[data-cl=refresh]').disabled")
        assert js("return document.querySelector('[data-cl=body]').scrollTop===80 && document.querySelector('[data-cl=list]').scrollTop===100")
        click('[data-cl=config] summary');assert js("return document.querySelector('[data-cl=config-body]').textContent.includes('Configuration of latest')")
        # Querying a historical execution uses its own model/content/config.
        execute('history');wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===3")
        click('[data-call-pane=output]');assert js("return document.querySelector('[data-cl=body]').textContent.includes('history answer 2')")
        assert js("return document.querySelector('[data-cl=config-body]').textContent.includes('Configuration of history')")
        execute('empty');wait("return !document.querySelector('[data-cl=refresh]').disabled")
        assert js("return document.querySelector('[data-cl=list]').textContent.includes('尚无') && !document.querySelector('[data-cl=body]').textContent")
        # Failed refresh retains the selected execution's readable data.
        execute('latest');wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===25")
        faults['fail']=True;click('[data-cl=refresh]');wait("return document.querySelector('[data-cl=feedback]').textContent.includes('读取失败')")
        assert js("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===25")
        faults['fail']=False;click('[data-cl=refresh]');wait("return !document.querySelector('[data-cl=refresh]').disabled")
        assert js("return !document.querySelector('[data-cl=feedback]').textContent")
        # A slow history read cannot overwrite a newer selection.
        faults['delay_id']='history';execute('history')
        for _ in range(30):
            if faults['started']:break
            time.sleep(.05)
        execute('latest');wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===25")
        time.sleep(1.3);assert js("return document.querySelector('[data-cl=execution]').value==='latest' && document.querySelector('[data-cl=meta]').textContent.includes('latest-model')")
        faults['delay_id']=None
        # New durable events appear after refresh; restart of the page still reads disk.
        latest.append('agent:internal_usage',{'kind':'query','usage':{'total':4}},agent='coordinator',message='Lookup')
        click('[data-cl=refresh]');wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===26")
        click('[data-cl=config] summary') if js("return document.querySelector('[data-cl=config]').open") else None
        Path('/tmp/angelus-call-reader.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/window/rect',{'width':600,'height':950})
        assert js("return document.getElementById('context-panel-calls').scrollWidth<=document.getElementById('context-panel-calls').clientWidth+2")
        Path('/tmp/angelus-call-reader-narrow.png').write_bytes(base64.b64decode(command('/screenshot')))
        assert js("return document.querySelector('[data-cl=body]').clientHeight>120 && document.querySelector('[data-cl=list]').clientHeight>35"), js("return {body:document.querySelector('[data-cl=body]').clientHeight,list:document.querySelector('[data-cl=list]').clientHeight}")
        Path('/tmp/angelus-call-reader-narrow.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/execute/async',{'script':"const done=arguments[arguments.length-1];import('/static/i18n.js').then(m=>m.setLocale('en')).then(()=>done(true),e=>done(e.message));",'args':[]})
        assert js("return document.querySelector('[data-call-filter=all]').textContent==='All' && document.querySelector('[data-call-pane=input]').textContent==='Input'")
        click('#close-context-graph');click('[data-context-agent=coordinator]')
        wait("return document.querySelectorAll('[data-cl=list] [data-call-id]').length===26")
        assert js("return document.querySelector('[data-cl=execution]').value===''")
        errors=[item['message'] for item in command('/log',{'type':'browser'}) if item['level']=='SEVERE']
        assert not any('Uncaught' in error for error in errors),errors
        assert core.sessions.get('reader').execution.attempt is None
        print('PASS: durable execution selection, newest-first calls, kind/search filters, input/output/tools/details, truncation and missing-content notices, config, scroll retention, error/retry, stale-response protection, refresh, locale, reopen and narrow layout. No model calls.')
    finally:
        if sid:
            try:req(base+'/session/'+sid,method='DELETE')
            except Exception:pass
        driver.terminate();driver.wait(timeout=10);server.should_exit=True;thread.join(timeout=10)
