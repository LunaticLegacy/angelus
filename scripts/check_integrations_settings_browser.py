"""Real Chromium acceptance for dual Session panes using temporary data."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, os.getcwd())
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response, JSONResponse
import uvicorn
from angelus.api import include_api_routes
from angelus.core import AngelusCore


def freeport():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]


def req(url, data=None, method=None):
    request = Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type': 'application/json'},
        method=method,
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix='integrations-browser-') as tmp:
    core=AngelusCore(state_root=Path(tmp)/'state')
    core.session_service.create('alpha','Alpha')
    core.session_service.create('beta','Beta')
    app=FastAPI()
    servers=[{'id':'server1','name':'filesystem','transport':'stdio','command':'echo','args':[],'headers':[],'env':[],'capabilities':{'tools':['read_file','list_files']}}]
    bindings={'alpha':[], 'beta':[]}
    agents={
        'alpha': [{'id':'charlie','kind':'workflow'},{'id':'builder','kind':'subagent'}],
        'beta': [{'id':'beta-only','kind':'workflow'}],
    }
    calls=[]
    plugin={'id':'demo','name':'demo','display_name':'Demo Plugin','version':'1.0.0','state':'inactive','enabled':False,'registered':True,'settings_available':True,'permissions_requested':[],'permissions_granted':[],'kind':'tool'}
    settings={'limit':2}
    @app.middleware('http')
    async def fixtures(request,call_next):
        path=request.url.path
        if path=='/api/mcp/servers':
            return JSONResponse({'servers':servers})
        if path=='/api/mcp/servers/server1' and request.method=='PUT':
            body=await request.json();calls.append(('config',body));servers[0].update(body);servers[0]['headers']=[];servers[0]['env']=[]
            return JSONResponse(servers[0])
        if path=='/api/mcp/servers/server1/probe' and request.method=='POST':
            servers[0]['probe']={'ok':False,'checked_at':time.time(),'error':'connection refused'}
            return JSONResponse(servers[0])
        if path.endswith('/mcp-bindings'):
            sid=path.split('/')[3]
            if request.method=='PUT':
                body=await request.json();bindings[sid]=body['bindings'];calls.append(('binding',sid))
            return JSONResponse({'bindings':bindings[sid], 'agents':agents[sid]})
        if path=='/api/plugins/status':return JSONResponse({'plugins':[plugin]})
        if path=='/api/plugins/demo/settings':
            if request.method=='PUT':settings.update(await request.json())
            return JSONResponse({'settings':settings,'settings_schema':[{'key':'limit','title':'Limit','type':'integer','default':2}]+[{'key':f'field{i}','title':f'Option {i}','type':'string','default':''} for i in range(20)]})
        return await call_next(request)
    include_api_routes(app,core)
    port=freeport()
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'))
    threading.Thread(target=server.run,daemon=True).start()
    for _ in range(100):
        try:req(f'http://127.0.0.1:{port}/api/sessions');break
        except Exception:time.sleep(.1)
    driver_port = freeport()
    driver = subprocess.Popen(
        ['chromedriver', f'--port={driver_port}'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sid = None
    try:
        base = f'http://127.0.0.1:{driver_port}'
        for _ in range(100):
            try:
                req(base + '/status')
                break
            except Exception:
                time.sleep(.1)
        sid = req(base + '/session', {'capabilities': {'alwaysMatch': {
            'browserName': 'chrome',
            'goog:chromeOptions': {
                'binary': '/usr/bin/chromium',
                'args': ['--headless=new', '--no-sandbox', '--disable-dev-shm-usage', '--window-size=1500,1050'],
            },
            'goog:loggingPrefs': {'browser': 'ALL'},
        }}})['value']['sessionId']

        def command(path, data=None, method=None):
            return req(base + '/session/' + sid + path, data, method)['value']

        def js(script):
            return command('/execute/sync', {'script': script, 'args': []})

        def wait(script):
            for _ in range(150):
                failure = js("return document.getElementById('status')?.classList.contains('error') && (document.getElementById('status')?.textContent||'').includes('加载失败') ? document.getElementById('status').textContent : null")
                if failure:
                    raise AssertionError(f'Workbench startup failed: {failure}')
                if js(script):
                    return
                time.sleep(.1)
            logs = command('/log', {'type': 'browser'})
            print('Browser logs:', logs)
            print('secondary DOM:', js("return document.querySelector('[data-pane=secondary]')?.innerText"))
            print('primary loc:', js("return document.getElementById('agent-location')?.textContent"))
            print('secondary dataset:', js("return JSON.stringify(document.querySelector('[data-pane=\"secondary\"]')?.dataset)"))
            raise AssertionError(script)

        def click(selector):
            js(f"document.querySelector({json.dumps(selector)}).click()")

        def expand_all():
            js("document.querySelectorAll('#recent-sessions [data-project-toggle][aria-expanded=\"false\"]').forEach(b=>b.click())")

        command('/url',{'url':f'http://127.0.0.1:{port}'})
        wait("return !!document.querySelector('[data-session-select=alpha]')")
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command('/refresh',{})
        wait("return !!document.querySelector('[data-session-select=alpha]')")
        click('[data-session-select=alpha]')
        wait("return document.getElementById('agent-location').textContent.includes('Alpha')")
        click('#open-settings');click('[data-settings-section=mcp]')
        wait("return document.getElementById('mcp-name').value==='filesystem'")
        assert js("return !document.getElementById('mcp-server-form').hidden && document.getElementById('mcp-binding-form').hidden")
        js("document.getElementById('mcp-name').value='edited'")
        click('[data-mcp-tab=binding]');click('[data-mcp-tab=connection]')
        assert js("return document.getElementById('mcp-name').value==='edited'")
        click('#save-mcp-server')
        wait("return document.getElementById('mcp-feedback').classList.contains('success')")
        assert [c[0] for c in calls]==['config'],calls
        click('#probe-mcp-server')
        wait("return document.getElementById('mcp-feedback').classList.contains('warning')")
        assert js("return !document.getElementById('mcp-feedback').classList.contains('error') && document.getElementById('mcp-feedback').textContent.includes('连接测试失败')")
        assert js("return document.querySelector('[data-mcp-server=server1] .plugin-status-dot')?.classList.contains('warning')")
        click('[data-mcp-tab=binding]')
        assert js("return document.getElementById('mcp-binding-session').textContent.includes('Alpha')")
        js("document.getElementById('mcp-feedback').className='plugin-settings-feedback'")
        click('[data-session-select=beta]')
        wait("return document.getElementById('agent-location').textContent.includes('Beta')")
        assert js("return document.getElementById('mcp-binding-session').textContent.includes('Alpha')")
        assert js("return document.querySelector('[data-mcp-tool]').disabled")
        assert js("return !document.getElementById('mcp-binding-access').hidden")
        click('.mcp-agent-targets summary')
        assert js("return !document.querySelector('[data-mcp-agent=beta-only]')")
        click('[data-mcp-agent=charlie]')
        assert js("return !document.querySelector('[data-mcp-tool]').disabled")
        click('#save-mcp-binding')
        wait("return document.getElementById('mcp-feedback').classList.contains('success')")
        assert calls[-1]==('binding','alpha') and not bindings['beta'],calls
        assert bindings['alpha']==[{
            'server_id':'server1','roles':[],'agent_ids':['charlie'],'tools':['read_file','list_files'],
        }]
        click('[data-mcp-agent=charlie]')
        click('[data-mcp-role=subagent]')
        click('#save-mcp-binding')
        wait("return document.getElementById('mcp-feedback').classList.contains('success') && !document.getElementById('save-mcp-binding').disabled")
        assert bindings['alpha'][0]['roles']==['subagent'] and not bindings['alpha'][0]['agent_ids']
        click('[data-mcp-role=subagent]')
        click('#save-mcp-binding')
        wait("return document.getElementById('mcp-feedback').classList.contains('success') && !document.getElementById('save-mcp-binding').disabled")
        assert not bindings['alpha']
        js("document.getElementById('mcp-search').value='nothing';document.getElementById('mcp-search').dispatchEvent(new Event('input',{bubbles:true}))")
        assert js("return document.querySelectorAll('[data-mcp-server]').length===0")
        click('[data-settings-section=plugins]')
        wait("return !!document.querySelector('[data-plugin-setting=limit]')")
        assert js("const b=document.querySelector('.plugin-settings-fields');const f=document.querySelector('#plugin-settings-form footer');return b.scrollHeight>b.clientHeight && b.getBoundingClientRect().bottom<=f.getBoundingClientRect().top+1")
        js("const b=document.querySelector('.plugin-settings-fields');b.scrollTop=b.scrollHeight")
        assert js("const b=document.querySelector('.plugin-settings-fields');const f=document.querySelector('#plugin-settings-form footer');return b.scrollTop>0 && f.getBoundingClientRect().bottom<=document.getElementById('settings-dialog').getBoundingClientRect().bottom")
        js("document.querySelector('.plugin-settings-fields').scrollTop=0")
        js("document.querySelector('[data-plugin-setting=limit]').value='7'")
        click('[data-plugin-tab=info]');click('[data-plugin-tab=settings]')
        assert js("return document.querySelector('[data-plugin-setting=limit]').value==='7'")
        js("document.getElementById('plugin-settings-form').requestSubmit()")
        wait("return document.getElementById('plugin-detail-feedback').classList.contains('success')")
        assert settings['limit']==7
        # A late plugin panel uses the same open/toggle state as built-in tabs.
        click('#close-settings')
        js("{const b=document.createElement('button');b.type='button';b.dataset.inspectorPanel='plugin-regression-late';b.textContent='Late panel';document.querySelector('.inspector-tabs').append(b);const p=document.createElement('section');p.id='plugin-regression-late';p.className='inspector-panel';p.textContent='Plugin content';document.querySelector('.inspector-panels').append(p);}")
        click('[data-inspector-panel=plugin-regression-late]')
        wait("return document.body.classList.contains('inspector-open') && document.getElementById('plugin-regression-late').classList.contains('active')")
        assert js("return document.querySelector('[data-inspector-panel=plugin-regression-late]').getAttribute('aria-pressed')==='true'")
        click('[data-inspector-panel=plugin-regression-late]')
        wait("return !document.body.classList.contains('inspector-open')")
        click('[data-inspector-panel=plugin-regression-late]')
        wait("return document.body.classList.contains('inspector-open')")
        click('[data-inspector-panel=inspector-agents]')
        wait("return document.getElementById('inspector-agents').classList.contains('active')")
        time.sleep(.2)
        js("const list=document.getElementById('inspector-agents-list');list.replaceChildren();for(let i=0;i<40;i++){const row=document.createElement('article');row.className='inspector-agent';row.style.minHeight='110px';row.textContent='Agent '+i;list.append(row)}")
        heading=js("return document.querySelector('#inspector-agents .section-title').getBoundingClientRect().top")
        entry=js("return document.querySelector('#inspector-agents .agent-workspace-entry').getBoundingClientRect().top")
        js("document.getElementById('inspector-agents-list').scrollTop=900")
        assert js("return document.getElementById('inspector-agents-list').scrollTop>0 && document.querySelector('.inspector-business').scrollTop===0")
        assert abs(js("return document.querySelector('#inspector-agents .section-title').getBoundingClientRect().top")-heading)<1
        assert abs(js("return document.querySelector('#inspector-agents .agent-workspace-entry').getBoundingClientRect().top")-entry)<1
        click('#open-settings');click('[data-settings-section=plugins]')
        wait("return !!document.querySelector('[data-plugin-key=demo]')")
        command('/window/rect',{'width':600,'height':950})
        click('[data-console-back=plugins]')
        assert js("return getComputedStyle(document.getElementById('plugin-settings-detail')).display==='none'")
        click('[data-plugin-key=demo]')
        wait("return getComputedStyle(document.getElementById('plugin-settings-detail')).display!=='none'")
        assert js("return document.getElementById('settings-dialog').getBoundingClientRect().right<=innerWidth")
        import base64
        Path('/tmp/angelus-integrations-narrow.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/window/rect',{'width':1500,'height':1050})
        Path('/tmp/angelus-integrations-desktop.png').write_bytes(base64.b64decode(command('/screenshot')))
        errors=[e for e in command('/log',{'type':'browser'}) if e.get('level')=='SEVERE' and 'favicon' not in e.get('message','')]
        assert not errors,errors
        print('PASS: independent MCP configuration/bindings, captured Session, preserved tab drafts, plugin settings, search, narrow list/detail late Inspector tabs, fixed Agent headings and no severe errors')
    finally:
        if sid:
            try:req(base+'/session/'+sid,method='DELETE')
            except Exception:pass
        driver.terminate();server.should_exit=True;core.shutdown()
