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


with tempfile.TemporaryDirectory(prefix='agent-workspace-browser-') as temporary:
    core=AngelusCore(state_root=Path(temporary)/'state')
    core.session_service.create('editor','Editor demo',Path(temporary))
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
        assert js("return !document.getElementById('graph-add-agent')")
        js("document.querySelector('[data-inspector-panel=inspector-agents]').click()")
        wait("return !document.getElementById('open-agent-workspace').disabled")
        # Esc belongs to the top floating surface, not the Inspector behind it.
        for dialog_id in ('settings-dialog','context-graph-dialog','notes-edit-dialog',
                          'external-agent-hub-dialog','mcp-approval-dialog'):
            js(f"document.getElementById('{dialog_id}').showModal()")
            escape();wait(f"return !document.getElementById('{dialog_id}').open")
            assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        assert js("return !!document.querySelector('.composer-box #send') && document.getElementById('composer-tools-summary').hidden && document.querySelectorAll('#send').length===1")
        assert js("const button=document.getElementById('send'),icons=button.querySelectorAll('svg');if(icons.length!==1)return false;const b=button.getBoundingClientRect(),i=icons[0].getBoundingClientRect();return Math.abs((i.left+i.width/2)-(b.left+b.width/2))<1 && Math.abs((i.top+i.height/2)-(b.top+b.height/2))<1 && i.width===19 && i.height===19")
        js("document.getElementById('composer-add').click()")
        wait("return !document.getElementById('composer-add-panel').hidden")
        assert js("return document.activeElement.id==='attach-image' && document.querySelectorAll('#composer-add-panel [role=menuitem]').length===2")
        escape();wait("return document.getElementById('composer-add-panel').hidden")
        assert js("return document.activeElement.id==='composer-add' && document.querySelector('.activity').dataset.inspectorOpen==='true'")
        fill('#message','line\n'*30)
        assert js("return document.getElementById('message').getBoundingClientRect().height<=231 && document.getElementById('message').scrollHeight>document.getElementById('message').clientHeight")
        fill('#message','')
        assert js("return document.getElementById('message').getBoundingClientRect().height<65")
        js("document.getElementById('composer-tools').click()")
        wait("return !document.getElementById('composer-tool-panel').hidden")
        escape();wait("return document.getElementById('composer-tool-panel').hidden")
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        js("{const input=document.getElementById('message');input.value='/';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();}")
        wait("return !document.getElementById('slash-palette').hidden")
        escape();wait("return document.getElementById('slash-palette').hidden")
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        js("{const input=document.getElementById('message');input.value='';input.dispatchEvent(new Event('input',{bubbles:true}));}")
        escape();wait("return document.querySelector('.activity').dataset.inspectorOpen==='false'")
        assert js("return document.querySelector('[data-inspector-panel=inspector-agents]').getAttribute('aria-pressed')==='false'")
        js("document.querySelector('[data-inspector-panel=inspector-agents]').click()")
        js("document.getElementById('open-agent-workspace').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===1")
        escape();wait("return !document.getElementById('agent-workspace-dialog').open")
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        js("document.getElementById('open-agent-workspace').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===1")
        click('add');fill('[data-aw="new-id"]','researcher');fill('[data-aw="detail"] textarea','Gather reliable evidence')
        js("[...document.querySelectorAll('[data-aw=detail] button')].find(b=>b.textContent==='添加到草稿').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===2")
        assert not core.sessions.get('editor').console.blueprint().workers
        click('connect');fill('[data-aw="detail"] select:first-of-type','coordinator','change')
        js("{const e=document.querySelectorAll('[data-aw=detail] select')[1];e.value='researcher';e.dispatchEvent(new Event('change',{bubbles:true}));}")
        js("[...document.querySelectorAll('[data-aw=detail] button')].find(b=>b.textContent==='添加到草稿').click()")
        wait("return document.querySelectorAll('.agent-graph-edge').length===1")
        js("document.querySelector('[data-agent-node=researcher]').click()")
        fill('[data-aw="detail"] select','json','change')
        click('save');wait("return document.querySelector('[data-aw=feedback]').dataset.state==='success'")
        blueprint=core.sessions.get('editor').console.blueprint()
        assert blueprint.workers['researcher'].system_prompt=='Gather reliable evidence'
        assert blueprint.mappers=={'researcher':'json'}
        assert len(blueprint.connections)==1
        wait("return !!document.querySelector('[data-context-agent=researcher]')")
        assert js("return document.querySelector('[data-context-agent=researcher]').textContent.includes('工作流 Agent')")
        assert js("return document.querySelector('[data-context-agent=researcher]').style.getPropertyValue('--agent-depth')==='0'")
        # Saving an idle workflow refreshes the shared sidebar, Inspector,
        # plan target, entry summary, and navigation panel on next open.
        click('close');wait("return !document.getElementById('agent-workspace-dialog').open")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return document.body.classList.contains('sidebar-collapsed')")
        js("document.querySelector('[data-rail-view=agent]').click()")
        wait("return !!document.querySelector('#navigation-panel [data-panel-pick=agent][data-target-id=researcher]')")
        js("document.querySelector('[data-panel-close]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return !document.body.classList.contains('sidebar-collapsed')")
        js("document.getElementById('open-agent-workspace').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===2")
        click('add');fill('[data-aw="new-id"]','auditor');fill('[data-aw="detail"] textarea','Audit evidence and write findings')
        js("[...document.querySelectorAll('[data-aw=detail] button')].find(b=>b.textContent==='添加到草稿').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===3")
        click('save');wait("return document.querySelector('[data-aw=feedback]').dataset.state==='success'")
        wait("return !!document.querySelector('#agent-row [data-agent=auditor]')")
        assert js("return !!document.querySelector('#inspector-agents-list [data-context-agent=auditor]')")
        assert js("return document.getElementById('plan-target-agent').textContent.length>0")
        assert js("return document.getElementById('agent-workspace-entry-summary').textContent.includes('3')")
        click('close');wait("return !document.getElementById('agent-workspace-dialog').open")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return document.body.classList.contains('sidebar-collapsed')")
        js("document.querySelector('[data-rail-view=agent]').click()")
        wait("return !!document.querySelector('#navigation-panel [data-panel-pick=agent][data-target-id=auditor]')")
        js("document.querySelector('[data-panel-close]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return !document.body.classList.contains('sidebar-collapsed')")
        js("document.getElementById('open-agent-workspace').click()")
        wait("return document.getElementById('agent-workspace-dialog').open && !!document.querySelector('#agent-workspace-dialog [data-agent-node=auditor]')")
        # Reset mapper and distinguish explicit empty Router from no Router.
        js("document.querySelector('[data-agent-node=coordinator]').click()")
        js("{const e=document.querySelectorAll('[data-aw=detail] select')[1];e.value='custom';e.dispatchEvent(new Event('change',{bubbles:true}));}")
        js("{const e=document.querySelector('.agent-workspace-check input');e.checked=false;e.dispatchEvent(new Event('change',{bubbles:true}));}")
        click('save');wait("return document.querySelector('[data-aw=feedback]').dataset.state==='success'")
        assert core.sessions.get('editor').console.blueprint().routers=={'coordinator':[]}
        js("{const e=document.querySelectorAll('[data-aw=detail] select')[1];e.value='default';e.dispatchEvent(new Event('change',{bubbles:true}));}")
        click('save');wait("return document.querySelector('[data-aw=feedback]').dataset.state==='success'")
        assert core.sessions.get('editor').console.blueprint().routers=={}
        # A concurrent edit must not overwrite or discard local instructions.
        js("document.querySelector('[data-agent-node=researcher]').click()")
        fill('[data-aw="detail"] textarea','Local unsaved instructions')
        field=command('/element',{'using':'css selector','value':'[data-aw=detail] textarea'})
        command('/element/'+field['element-6066-11e4-a52e-4f735466cecf']+'/click',{})
        escape();wait("return document.getElementById('agent-workspace-unsaved').open")
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        escape();wait("return !document.getElementById('agent-workspace-unsaved').open")
        assert js("return document.getElementById('agent-workspace-dialog').open && document.querySelector('.activity').dataset.inspectorOpen==='true'"), js("return {dialogs:[...document.querySelectorAll('dialog[open]')].map(e=>e.id),inspector:document.querySelector('.activity').dataset.inspectorOpen}")
        core.swarm_graph.add_agent('editor','external','External change')
        click('save');wait("return document.querySelector('[data-aw=feedback]').textContent.includes('草稿')")
        assert js("return document.querySelector('[data-aw=detail] textarea').value")=='Local unsaved instructions'
        assert core.sessions.get('editor').console.blueprint().workers['researcher'].system_prompt=='Gather reliable evidence'
        click('reload');wait("return document.getElementById('agent-workspace-unsaved').open")
        js("document.querySelector('#agent-workspace-unsaved [data-choice=cancel]').click()")
        assert js("return document.querySelector('[data-aw=detail] textarea').value")=='Local unsaved instructions'
        click('reload');wait("return document.getElementById('agent-workspace-unsaved').open")
        js("document.querySelector('#agent-workspace-unsaved [data-choice=discard]').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===4")
        # Active startup states lock editing while keeping an existing draft.
        fill('[data-aw="detail"] textarea','Keep across execution')
        executor=core.sessions.get('editor').execution
        from dataclasses import replace
        locked=replace(executor.snapshot(),state=ExecutionState.PREPARING,execution_id='active-check')
        with patch.object(executor,'snapshot',return_value=locked):
            wait("return document.querySelector('[data-aw=save]').disabled && document.querySelector('[data-aw=detail] textarea').disabled")
            assert js("return document.querySelector('[data-aw=detail] textarea').value")=='Keep across execution'
        wait("return !document.querySelector('[data-aw=save]').disabled")
        click('close');wait("return document.getElementById('agent-workspace-unsaved').open")
        js("document.querySelector('#agent-workspace-unsaved [data-choice=cancel]').click()")
        assert js("return document.getElementById('agent-workspace-dialog').open")
        click('close');wait("return document.getElementById('agent-workspace-unsaved').open")
        js("document.querySelector('#agent-workspace-unsaved [data-choice=save]').click()")
        wait("return !document.getElementById('agent-workspace-dialog').open")
        assert core.sessions.get('editor').console.blueprint().workers['researcher'].system_prompt=='Keep across execution'
        assert 'auditor' in core.sessions.get('editor').console.blueprint().workers
        # Record a tiny non-model operation to exercise execution history.
        def seed(attempt):
            attempt.journal.append('agent:completed',agent='coordinator')
            attempt.journal.append('agent:completed',agent='probe',data={'task_id':'probe-task','reply_to':'coordinator','identity':{'origin':'runtime','participation':'task','created_by':'coordinator'},'task':{'id':'probe-task','recipient':'probe','dispatched_by':'coordinator','reply_to':'coordinator','execution_id':attempt.execution_id,'objective':'offline inspection','created_at':1,'state':'completed','report':None}})
        attempt=executor.start(lambda controller:None,before_start=seed)
        assert executor.wait(5)
        js("document.getElementById('open-agent-workspace').click()")
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===4")
        click('run-tab');wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===2")
        assert js("return document.querySelector('[data-aw=add]').disabled && document.querySelector('[data-aw=save]').disabled")
        assert js("return document.querySelectorAll('.agent-graph-edge.delegation').length")>=1
        assert js("return document.querySelector('[data-agent-node=probe]').textContent.includes('Subagent')")
        js("document.querySelector('#agent-workspace-dialog .agent-graph-edge.creation').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        assert js("return document.querySelector('[data-aw=detail]').textContent.includes('创建关系') && !document.querySelector('[data-aw=delete-selection]')")

        js("document.querySelector('[data-agent-node=probe]').click()")
        assert js("return document.querySelector('[data-aw=detail]').textContent.includes('汇报给 coordinator') && document.querySelector('[data-aw=detail]').textContent.includes('probe-task')")
        wait("return !!document.querySelector('.agent-task-history select')")
        assert js("return document.querySelector('.agent-task-history select').value==='probe-task' && document.querySelector('.agent-task-history').textContent.includes('coordinator')")
        assert not js("return !!document.querySelector('#agent-workspace-dialog [data-agent-node=external]')")
        click('config-tab');wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===4")
        # The follow-up idle save kept the node added above in the shared graph.
        assert js("return !!document.querySelector('#agent-row [data-agent=auditor]')")
        # Branch and merge must remain a four-edge DAG, never a parent tree.
        current=core.swarm_graph.topology('editor')
        document={'nodes':[{'id':n['id'],'system_prompt':n.get('system_prompt','')} for n in current['nodes']]+[{'id':'writer','system_prompt':'Combine upstream findings'}],
            'edges':[{'source':a,'target':b} for a,b in [('coordinator','researcher'),('coordinator','external'),('researcher','writer'),('external','writer')]],'mappers':{'writer':'json'},'routers':{}}
        core.swarm_graph.replace_workflow('editor',current['revision'],**document)
        wait("return document.querySelectorAll('#agent-workspace-dialog [data-agent-node]').length===5 && document.querySelectorAll('.agent-graph-edge').length===4")
        js("document.querySelector('.agent-graph-edge').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        js("document.querySelector('[data-aw=delete-selection]').click()")
        assert js("return document.querySelectorAll('.agent-graph-edge').length")==3
        click('reload');wait("return document.getElementById('agent-workspace-unsaved').open")
        js("document.querySelector('#agent-workspace-unsaved [data-choice=discard]').click()")
        wait("return document.querySelectorAll('.agent-graph-edge').length===4")
        assert js("return document.querySelectorAll('#agent-row [data-agent]').length===5 && !!document.querySelector('#agent-row [data-agent=auditor]')")
        click('close');wait("return !document.getElementById('agent-workspace-dialog').open")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return document.body.classList.contains('sidebar-collapsed')")
        js("document.querySelector('[data-rail-view=agent]').click()")
        wait("return !!document.querySelector('#navigation-panel [data-panel-pick=agent][data-target-id=auditor]')")
        js("document.querySelector('[data-panel-close]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        js("document.getElementById('toggle-sidebar').click()")
        wait("return !document.body.classList.contains('sidebar-collapsed')")
        Path('/tmp/angelus-agent-workspace.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/window/rect',{'width':600,'height':950})
        assert js("return getComputedStyle(document.querySelector('.composer-meta')).display!=='none' && document.querySelector('#composer-add').getBoundingClientRect().width>0 && !!document.querySelector('.composer-box #send')")
        assert js("return document.getElementById('agent-workspace-dialog').scrollWidth<=document.getElementById('agent-workspace-dialog').clientWidth+2")
        # Native pointer holds must not move a centered node or lose its click
        # when a graph refresh arrives between pointerdown and pointerup.
        command('/window/rect',{'width':1500,'height':1050})
        result=command('/execute/async',{'script':"""
          const done=arguments[arguments.length-1];
          import('/static/components/agent-graph-view.js?v=pointer-selection-1').then(({createAgentGraphView})=>{
            const dialog=document.createElement('dialog');dialog.id='pointer-check';
            dialog.innerHTML='<div class="agent-workspace-shell" style="width:650px;height:500px"><div id="pointer-graph" style="width:650px;height:460px"></div></div>';
            document.body.appendChild(dialog);dialog.showModal();
            window.pointerDocument={nodes:[{id:'alpha'},{id:'beta'}],edges:[{source:'alpha',target:'beta'}]};
            window.pointerSelections=0;
            window.pointerView=createAgentGraphView({container:document.getElementById('pointer-graph'),onSelect:selection=>{
              dialog.dataset.selected=selection.id;window.pointerSelections++;
              window.pointerView.render({...window.pointerDocument,selection});
            }});window.pointerView.render(window.pointerDocument);done(true);
          }).catch(error=>done(error.message));
        """,'args':[]});assert result is True,result
        for hold in (0,.25,.65,2.2):
            selector='#pointer-check [data-agent-node=alpha]'
            element=command('/element',{'using':'css selector','value':selector})
            element_id=element['element-6066-11e4-a52e-4f735466cecf']
            before=js("window.pressedNode=document.querySelector('#pointer-check [data-agent-node=alpha]');const r=window.pressedNode.getBoundingClientRect();return {x:r.x,y:r.y}")
            count=js('return window.pointerSelections')
            command('/actions',{'actions':[{'type':'pointer','id':'mouse','parameters':{'pointerType':'mouse'},'actions':[
                {'type':'pointerMove','duration':0,'origin':{'element-6066-11e4-a52e-4f735466cecf':element_id},'x':-40,'y':-20},
                {'type':'pointerDown','button':0}]}]})
            if hold:time.sleep(hold)
            during=js('const r=window.pressedNode.getBoundingClientRect();return {x:r.x,y:r.y}')
            assert abs(during['x']-before['x'])<.1 and abs(during['y']-before['y'])<.1,(hold,before,during)
            js("window.pointerView.render({...window.pointerDocument,runtime:true});window.pointerView.render(window.pointerDocument)")
            assert js('return window.pressedNode.isConnected')
            command('/actions',{'actions':[{'type':'pointer','id':'mouse','parameters':{'pointerType':'mouse'},'actions':[{'type':'pointerUp','button':0}]}]})
            wait(f'return window.pointerSelections==={count+1}')
            assert js("return document.getElementById('pointer-check').dataset.selected==='alpha' && document.querySelector('#pointer-check [data-agent-node=alpha]').getAttribute('aria-pressed')==='true'")
        js("window.pointerView.render({nodes:[{id:'coordinator',participation:'workflow'},{id:'alpha',participation:'workflow'},{id:'orphan',participation:'workflow'},{id:'worker',participation:'task',created_by:'coordinator'}],edges:[{source:'coordinator',target:'alpha',kind:'dependency'}]})")
        assert js("const pos=id=>document.querySelector('#pointer-check [data-agent-node='+id+']').getBoundingClientRect();return pos('orphan').left>pos('alpha').left && pos('orphan').left>pos('worker').left && document.querySelector('#pointer-check [data-agent-node=orphan]').dataset.layoutGroup==='unconnected-workflow' && document.querySelectorAll('#pointer-check .agent-graph-edge.dependency').length===1 && document.querySelectorAll('#pointer-check .agent-graph-edge.creation').length===1")
        js("window.pointerView.render({nodes:[{id:'coordinator',participation:'workflow'},{id:'delta',participation:'task',created_by:'coordinator'},{id:'gamma',participation:'task',created_by:'coordinator'},{id:'nested',participation:'task',created_by:'delta'},{id:'unknown',participation:'task',reply_to:'coordinator'}],edges:[]})")
        assert js("const pos=id=>document.querySelector('#pointer-check [data-agent-node='+id+']').getBoundingClientRect();return document.querySelectorAll('#pointer-check .agent-graph-edge.creation').length===3 && pos('delta').top>pos('coordinator').top && pos('gamma').top>pos('coordinator').top && pos('nested').top>pos('delta').top && document.querySelectorAll('#pointer-check .agent-graph-edge.dependency').length===0")
        js("window.pointerView.render({nodes:[{id:'coordinator',participation:'workflow'},{id:'orphan',participation:'workflow'}],edges:[]})")
        assert js("return document.querySelector('#pointer-check [data-agent-node=orphan]').getBoundingClientRect().left>document.querySelector('#pointer-check [data-agent-node=coordinator]').getBoundingClientRect().left")
        js("window.pointerView.destroy();document.getElementById('pointer-check').close();document.getElementById('pointer-check').remove()")
        # Navigation belongs exclusively to the open Session, not the chat header.
        def seed_many(attempt):
            attempt.journal.append('agent:completed',agent='coordinator')
            attempt.journal.append('agent:completed',agent='researcher',data={'identity':{'origin':'blueprint','participation':'workflow','created_by':'user'}})
            attempt.journal.append('agent:completed',agent='probe',data={'task_id':'probe-task','reply_to':'coordinator','identity':{'origin':'runtime','participation':'task','created_by':'coordinator'},'task':{'id':'probe-task','recipient':'probe','dispatched_by':'coordinator','reply_to':'coordinator','execution_id':attempt.execution_id,'objective':'offline inspection','created_at':1,'state':'completed','report':None}})
            for index in range(40):
                attempt.journal.append('agent:completed',agent=f'helper-{index:02}',data={'task_id':f'task-{index}','reply_to':'coordinator','identity':{'origin':'runtime','participation':'task','created_by':'coordinator'},'task':{'id':f'task-{index}','recipient':f'helper-{index:02}','dispatched_by':'coordinator','reply_to':'coordinator','execution_id':attempt.execution_id,'objective':'offline helper','created_at':index+2,'state':'completed','report':None}})
        executor.start(lambda controller:None,before_start=seed_many)
        assert executor.wait(5)
        core.session_service.create('other','Other session',Path(temporary))
        command('/refresh',{})
        wait("return document.querySelectorAll('#recent-sessions [data-session-select]').length===2 && !!document.querySelector('#agent-row [data-agent=probe]')")
        assert js("return !document.querySelector('.main-panel [data-agent]') && document.querySelectorAll('#agent-row').length===1")
        assert js("return !document.querySelector('[data-session-id=other] [data-agent]')")
        wait("return document.querySelectorAll('.session-subagent-list [data-agent]').length===41")
        assert js("return document.getElementById('agent-search').getBoundingClientRect().height>0 && [...document.querySelectorAll('#agent-row [data-agent]')].slice(0,2).map(el=>el.dataset.agent).join(',')==='all,coordinator'")
        assert js("const list=document.querySelector('.session-subagent-list');const fixed=document.querySelector('#agent-row [data-agent=coordinator]');const before=fixed.getBoundingClientRect().top;list.scrollTop=200;return list.scrollTop>0 && list.scrollHeight>list.clientHeight && fixed.getBoundingClientRect().top===before && document.getElementById('agent-row').scrollTop===0")
        js("document.querySelector('#agent-row [data-agent=probe]').click()")
        wait("return document.getElementById('agent-location').textContent.includes('probe') && document.querySelector('#agent-row [data-agent=probe]').getAttribute('aria-pressed')==='true'")
        js("document.getElementById('agent-search').focus()")
        fill('#agent-search','probe')
        assert js("return document.activeElement.id==='agent-search' && document.querySelectorAll('.session-subagent-list .session-agent-item:not([hidden])').length===1 && document.querySelector('[data-agent-group=workflow]').hidden && document.querySelector('[data-agent-count]').textContent==='1 / 41'")
        js("window.previousProbe=document.querySelector('#agent-row [data-agent=probe]');document.getElementById('refresh-graph').click()")
        wait("return !window.previousProbe.isConnected")
        assert js("return document.activeElement.id==='agent-search' && document.getElementById('agent-search').value==='probe' && document.querySelector('[data-agent-count]').textContent==='1 / 41'")
        fill('#agent-search','no-such-agent')
        assert js("return !document.querySelector('.session-agent-empty').hidden && [...document.querySelectorAll('#agent-row [data-agent]')].filter(el=>!el.closest('.session-agent-item').hidden).map(el=>el.dataset.agent).join(',')==='all,coordinator' && document.querySelector('#agent-row [data-agent=probe]').getAttribute('aria-pressed')==='true' && document.getElementById('agent-location').textContent.includes('probe')")
        fill('#agent-search','probe')
        js("document.querySelector('[data-session-expand]').click()")
        assert js("return document.getElementById('session-agent-nav').hidden && document.getElementById('agent-location').textContent.includes('probe')")
        js("document.querySelector('[data-session-expand]').click()")
        assert js("return document.querySelector('#agent-row [data-agent=probe]').getAttribute('aria-pressed')==='true'")
        assert js("return document.getElementById('agent-search').value==='probe'")
        fill('#agent-search','researcher')
        assert js("return !document.querySelector('[data-agent-group=workflow]').hidden && document.querySelector('[data-agent-group=subagent]').hidden")
        fill('#agent-search','')
        # Filtering remains a Session-name search, not a search through child Agents.
        fill('#session-filter','probe')
        assert js("return [...document.querySelectorAll('.recent-session')].every(el=>el.hidden)")
        fill('#session-filter','')
        js("document.querySelector('[data-session-select=other]').click()")
        wait("return document.querySelector('.recent-session.active').dataset.sessionId==='other' && document.querySelector('#agent-row [data-agent=all]').getAttribute('aria-pressed')==='true'")
        assert js("return !document.querySelector('#agent-row [data-agent=probe]') && !document.querySelector('[data-session-id=editor] [data-agent]')")
        assert js("return document.getElementById('agent-search').value==='' && document.getElementById('agent-search').getBoundingClientRect().height>0")
        fill('#agent-search','other-query')
        js("document.querySelector('[data-session-select=editor]').click()")
        wait("return !!document.querySelector('#agent-row [data-agent=probe]') && document.querySelector('#agent-row [data-agent=all]').getAttribute('aria-pressed')==='true'")
        assert js("return document.getElementById('agent-search').value===''")
        Path('/tmp/angelus-session-agents.png').write_bytes(base64.b64decode(command('/screenshot')))
        command('/window/rect',{'width':600,'height':950})
        assert js("return document.documentElement.scrollWidth<=innerWidth && document.querySelector('#agent-row').getBoundingClientRect().width<=document.querySelector('.sidebar').getBoundingClientRect().width")
        assert js("return document.querySelector('#agent-row').getBoundingClientRect().right<=document.querySelector('.activity').getBoundingClientRect().left")
        assert js("return document.querySelector('.session-subagent-list').getBoundingClientRect().bottom<=document.getElementById('recent-sessions').getBoundingClientRect().bottom+1")
        Path('/tmp/angelus-session-agents-narrow.png').write_bytes(base64.b64decode(command('/screenshot')))
        print('PASS: Session-owned Agent navigation, selection, collapse, Session filtering/switching, always-visible Agent search, retained selection/query, 41 independently scrolling Subagents, no inactive Agent leakage and narrow layout.')
        command('/window/rect',{'width':1500,'height':1050})
        js("document.querySelector('[data-inspector-panel=inspector-notes]').click()")
        wait("return !!document.querySelector('#inspector-notes [data-scope=global]')")
        js("document.querySelector('#inspector-notes [data-scope=agent]').click()")
        wait("return document.querySelector('#inspector-notes .notes-list').textContent.includes('选择具体 Agent')")
        js("{const el=document.querySelector('#inspector-notes select');el.value='coordinator';el.dispatchEvent(new Event('change'));}")
        wait("return !document.querySelector('#inspector-notes .notes-new').disabled")
        js("{const el=document.querySelector('#inspector-notes select');el.value='';el.dispatchEvent(new Event('change'));}")
        wait("return document.querySelector('#inspector-notes .notes-list').textContent.includes('选择具体 Agent') && document.querySelector('#inspector-notes .notes-error').hidden")
        assert js("return document.querySelector('#inspector-notes .notes-new').disabled && !document.querySelector('#inspector-notes select option[value=all]')")
        js("document.querySelector('#inspector-notes [data-scope=session]').click()")
        wait("return !document.querySelector('#inspector-notes .notes-new').disabled && document.querySelector('#inspector-notes .notes-error').hidden")
        assert js("return [...document.querySelectorAll('#inspector-notes .notes-scope-tab,#inspector-notes select,#inspector-notes .notes-search')].every(el=>getComputedStyle(el).fontFamily===getComputedStyle(document.querySelector('#inspector-notes select')).fontFamily)")
        js("document.querySelector('#inspector-notes [data-scope=agent]').click();const el=document.querySelector('#inspector-notes select');el.value='coordinator';el.dispatchEvent(new Event('change'));")
        wait("return !document.querySelector('#inspector-notes .notes-new').disabled")
        js("document.querySelector('#inspector-notes .notes-new').click()")
        assert js("return document.querySelector('.notes-agent-owner > span').textContent==='当前 Agent' && document.getElementById('notes-pin').disabled && document.getElementById('notes-pin-hint').textContent.includes('先保存笔记')")
        assert js("return [...document.querySelectorAll('.notes-footer > button')].every(el=>Math.abs(el.getBoundingClientRect().height-document.getElementById('notes-edit-save').getBoundingClientRect().height)<1 && getComputedStyle(el).fontSize===getComputedStyle(document.getElementById('notes-edit-save')).fontSize)")
        fill('#notes-edit-title-input','Private browser note');fill('#notes-edit-content','Only coordinator')
        js("document.getElementById('notes-edit-save').click()")
        wait("return !document.getElementById('notes-edit-dialog').open && document.querySelector('#inspector-notes .notes-list').textContent.includes('Private browser note')")
        js("document.querySelector('#inspector-notes .notes-item').click()")
        assert js("return !document.getElementById('notes-pin').disabled && document.getElementById('notes-pin-hint').hidden")
        fill('#notes-edit-content', '# 标题\n\n## 小节\n\n' + '内容 `inline`\n\n' *60)
        js("document.querySelector('[data-notes-tab=preview]').click()")
        wait("return !document.querySelector('[data-notes-pane=preview]').hidden")
        command('/window/rect', {'width':1500,'height':1400})
        wait("return innerHeight >1200")
        assert js("return (()=>{const d=document.getElementById('notes-edit-dialog'),p=document.querySelector('[data-notes-pane=preview]'),f=document.querySelector('.notes-footer'),h1=p.querySelector('h1'),h2=p.querySelector('h2');const db=d.getBoundingClientRect(),pb=p.getBoundingClientRect(),fb=f.getBoundingClientRect();return db.bottom<=innerHeight && fb.bottom<=db.bottom && pb.bottom<=fb.top && d.scrollHeight<=d.clientHeight+1 && p.scrollHeight>p.clientHeight && h1 && Math.round(parseFloat(getComputedStyle(h1).fontSize))===22 && h2 && Math.round(parseFloat(getComputedStyle(h2).fontSize))===17})()")
        command('/window/rect', {'width':1500,'height':1050})
        js("document.querySelector('[data-notes-tab=write]').click()")
        escape()
        js("document.querySelector('#inspector-notes [data-scope=session]').click();const el=document.querySelector('#inspector-notes select');el.value='';el.dispatchEvent(new Event('change'));")
        wait("return !document.querySelector('#inspector-notes .notes-new').disabled")
        js("document.querySelector('#inspector-notes .notes-new').click()")
        assert js("return document.getElementById('notes-pin-hint').textContent.includes('选择具体 Agent') && document.getElementById('notes-pin').getAttribute('aria-describedby')==='notes-pin-hint'")
        escape()
        js("document.getElementById('settings-dialog').showModal()")
        wait("return !!document.querySelector('.note-index-settings select')")
        assert js("return document.querySelectorAll('.note-index-settings label[data-note-scope]').length===4")
        assert js("return [...document.querySelectorAll('.note-index-settings select')].some(el=>[...el.options].some(o=>o.value==='__project__'))")
        assert js("return document.querySelectorAll('.note-index-settings .note-index-access input[type=checkbox]').length===2")
        js("{const el=document.querySelector('.note-index-settings label[data-note-scope=global] select');el.value='true';el.dispatchEvent(new Event('change'));}")
        print('PASS: Agent/Session/Project/Global note tabs, required owner, private note save, four-layer index settings and Global authorization.')
        escape()
        print('PASS: Agent/Session/Global note tabs, required owner, private note save, live global index setting.')
        logs=command('/log',{'type':'browser'})
        errors=[item['message'] for item in logs if item['level']=='SEVERE' and 'favicon' not in item['message']]
        assert not any('Uncaught' in message for message in errors),errors
        print('PASS: real workflow add/connect/save/reset, conflicts, execution lock, unsaved choices, history/delegation, idle-save surface refresh, branch/merge DAG, edge removal, narrow layout, native node holds/refresh selection. Screenshot: /tmp/angelus-agent-workspace.png')
    finally:
        if sid:
            try:req(base+'/session/'+sid,method='DELETE')
            except Exception:pass
        driver.terminate();driver.wait(timeout=10);server.should_exit=True;thread.join(timeout=10)
