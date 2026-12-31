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
from fastapi.responses import HTMLResponse, Response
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


with tempfile.TemporaryDirectory(prefix='dual-pane-browser-') as temporary:
    core = AngelusCore(state_root=Path(temporary) / 'state')
    core.session_service.create('alpha', 'Alpha')
    core.session_service.create('beta', 'Beta')
    core.sessions.get('alpha').console.add_worker('charlie', 'Workflow test Agent')
    core.sessions.get('alpha').console.add_worker('builder', 'Delegated test Agent', origin='runtime', created_by='coordinator', participation='task')
    app = FastAPI()
    # Keep the previously served API in browser cache while loading the new
    # module graph. Cold-profile checks alone miss missing named exports.
    session_api = Path('frontend/static/runtime/session-api.js').read_text()
    legacy_api = session_api.replace(
        'export function renameSession(sessionId, name) {\n'
        ' return apiPatch(sessionPath(sessionId), { name });\n'
        '}\n',
        '',
    )
    assert 'export function renameSession' not in legacy_api
    legacy_file_composer = (
        'export function createFileComposer() { return {'
        'addFiles() {}, beginSend() { return []; }, finishSend() {},'
        'get files() { return []; } }; }'
    )
    legacy_image_composer = Path('frontend/static/components/image-composer.js').read_text().replace(
        'if (draft.sending) return null;', 'if (isRunning()) return null;').replace(
        'upload, resize })', 'upload, resize, isRunning })')
    cache_phase = {'legacy': True}

    @app.middleware('http')
    async def prime_legacy_module(request, call_next):
        """Prime the prior versioned API without touching real Session data."""
        if (cache_phase['legacy'] and request.url.path == '/static/runtime/session-api.js'
                and request.url.query == 'v=project-membership-1'):
            return Response(legacy_api, media_type='text/javascript',
                            headers={'Cache-Control': 'public, max-age=31536000'})
        if (cache_phase['legacy'] and request.url.path == '/static/components/file-composer.js'
                and not request.url.query):
            return Response(legacy_file_composer, media_type='text/javascript',
                            headers={'Cache-Control': 'public, max-age=31536000'})
        if (cache_phase['legacy'] and request.url.path == '/static/components/image-composer.js'
                and request.url.query == 'v=pane-drafts-1'):
            return Response(legacy_image_composer, media_type='text/javascript',
                            headers={'Cache-Control': 'public, max-age=31536000'})
        return await call_next(request)

    @app.get('/module-cache-primer', include_in_schema=False)
    def cache_primer():
        """Warm a cached module lacking the newly added rename export."""
        return HTMLResponse('<script type="module">'
                            'import * as api from "/static/runtime/session-api.js?v=project-membership-1";'
                            'import {createFileComposer} from "/static/components/file-composer.js";'
                            'import * as imageComposer from "/static/components/image-composer.js?v=pane-drafts-1";'
                            'window.__legacyImageCached = typeof imageComposer.createImageComposer === "function";'
                            'window.__legacyBootCacheReady = !("renameSession" in api)'
                            ' && typeof createFileComposer().setSession === "undefined";</script>')

    include_api_routes(app, core)
    port = freeport()
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            req(f'http://127.0.0.1:{port}/api/sessions')
            break
        except Exception:
            time.sleep(.1)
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

        command('/url', {'url': f'http://127.0.0.1:{port}/module-cache-primer'})
        wait('return window.__legacyBootCacheReady===true && window.__legacyImageCached===true')
        cache_phase['legacy'] = False
        command('/url', {'url': f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command('/refresh', {})
        wait("return !!window.matchMedia && window.matchMedia('(min-width:1021px)').matches")
        expand_all()
        wait("return ['alpha','beta'].every(id=>!!document.querySelector('[data-session-select=\"'+id+'\"]'))")
        wait("return document.getElementById('workspace-stage')?.dataset.paneCount==='1'")
        click('[data-session-select="alpha"]')
        wait("return (document.getElementById('agent-location')?.textContent||'').includes('Alpha')")

        # Probe submission without a real run/model. A rejected request retains
        # the draft and releases the sending lock, allowing a retry by Enter.
        js("""window.__sendProbes=[];
          const originalFetch=window.fetch;
          window.fetch=(url, options)=>{
            if(String(url)==='/api/runs' && options?.method==='POST') {
              window.__sendProbes.push(JSON.parse(options.body));
              return Promise.reject(new Error('Intentional send probe rejection'));
            }
            return originalFetch(url, options);
          };""")
        for send_kind in ('button', 'enter'):
            js("const e=document.getElementById('message');e.value='composer send probe';e.dispatchEvent(new Event('input',{bubbles:true}))")
            if send_kind == 'button':
                element = command('/element', {'using': 'css selector', 'value': '#composer button[type=submit]'})
                command('/element/' + element['element-6066-11e4-a52e-4f735466cecf'] + '/click', {})
            else:
                js("document.getElementById('message').focus()")
                command('/actions', {'actions':[{'type':'key','id':'send-keyboard','actions':[
                    {'type':'keyDown','value':'\ue007'},{'type':'keyUp','value':'\ue007'}]}]})
            count = 1 if send_kind == 'button' else 2
            wait(f"return window.__sendProbes.length==={count} && document.getElementById('status').classList.contains('error')")
            assert js("return document.getElementById('message').value==='composer send probe'")
        assert js("return window.__sendProbes.every(p=>p.session_id==='alpha' && p.message==='composer send probe')")
        js("const e=document.getElementById('message');e.value='';e.dispatchEvent(new Event('input',{bubbles:true}))")

        # The row exposes only one button; seven actions live in its top-layer menu.
        assert js("return document.querySelector('[data-session-id=alpha] .recent-session-actions').querySelectorAll(':scope > button').length===1")
        click('[data-session-id=alpha] [data-session-menu-toggle]')
        wait("return document.querySelector('[data-session-id=alpha] [data-session-menu]').matches(':popover-open')")
        assert js("const m=document.querySelector('[data-session-id=alpha] [data-session-menu]');const r=m.getBoundingClientRect();return m.querySelectorAll('button').length===7 && r.left>=0 && r.right<=innerWidth && r.bottom<=innerHeight")
        click('[data-session-id=alpha] [data-session-menu-toggle]')
        click('[data-inspector-panel=inspector-agents]')
        click('[data-session-id=alpha] [data-session-menu-toggle]')
        command('/actions', {'actions':[{'type':'key','id':'keyboard','actions':[{'type':'keyDown','value':'\ue00c'},{'type':'keyUp','value':'\ue00c'}]}]})
        wait("return !document.querySelector('[data-session-id=alpha] [data-session-menu]').matches(':popover-open')")
        assert js("return document.body.classList.contains('inspector-open') && document.activeElement.matches('[data-session-menu-toggle]')")
        click('[data-inspector-panel=inspector-agents]')
        click('[data-session-id=alpha] [data-session-menu-toggle]')
        click('[data-session-id=alpha] [data-pin-toggle]')
        wait("return !!document.querySelector('#pinned-items [data-pin-entry][data-target-id=alpha]')")
        click('[data-session-id=alpha] [data-session-menu-toggle]')
        assert js("return document.querySelector('[data-session-id=alpha] [data-pin-toggle]').getAttribute('aria-checked')==='true'")
        click('[data-session-id=alpha] [data-pin-toggle]')
        wait("return !document.querySelector('#pinned-items [data-pin-entry][data-target-id=alpha]')")

        # Split button opens a second independent pane mirroring the active Session.
        assert js("return !!document.getElementById('split-pane') && document.getElementById('pane-resizer').hidden===true")
        click('#split-pane')
        wait("return document.getElementById('workspace-stage').dataset.paneCount==='2' && !!document.querySelector('[data-pane=\"secondary\"]')")
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Alpha')")
        assert js("return (document.getElementById('agent-location')?.textContent||'').includes('Alpha')")
        assert js("return document.querySelector('[data-pane=\"secondary\"]').dataset.active==='true' && document.querySelector('[data-pane=\"primary\"]').dataset.active==='false'")

        # Sidebar open-in-right-pane opens a different Session in secondary only.
        click('[data-session-split="beta"]')
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Beta')")
        wait("return (document.getElementById('agent-location')?.textContent||'').includes('Alpha')")
        assert js("return document.querySelector('[data-pane=\"primary\"]').dataset.active==='false' && document.querySelector('[data-pane=\"secondary\"]').dataset.active==='true'")
        assert js("const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);return ids.length===new Set(ids).size")

        assert js("return document.querySelector('[data-pane=primary] .pane-position')?.textContent==='左屏' && document.querySelector('[data-pane=secondary] .pane-position')?.textContent==='右屏'")
        assert js("return document.querySelector('[data-pane=primary] .pane-view-target')?.textContent.includes('Alpha') && document.querySelector('[data-pane=secondary] .pane-view-target')?.textContent.includes('Beta') && !document.querySelector('.session-agent-item.other-pane-view')")

        # Each pane keeps its own composer draft.
        js("const p=document.querySelector('[data-pane=\"primary\"]');const s=document.querySelector('[data-pane=\"secondary\"]');p.querySelector('[data-pane-field=message]').value='draft-alpha';p.querySelector('[data-pane-field=message]').dispatchEvent(new Event('input',{bubbles:true}));s.querySelector('[data-pane-field=message]').value='draft-beta';s.querySelector('[data-pane-field=message]').dispatchEvent(new Event('input',{bubbles:true}));")
        js("const p=document.querySelector('[data-pane=\"primary\"]');p.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));")
        wait("return document.querySelector('[data-pane=\"primary\"]').dataset.active==='true' && document.querySelector('[data-pane=\"secondary\"]').dataset.active==='false'")
        assert js("return document.getElementById('message').value==='draft-alpha' && document.querySelector('[data-pane=\"secondary\"] [data-pane-field=message]').value==='draft-beta'")

        # Attachments use the new Session-local draft contract in each pane.
        js("for (const [id,name] of [['primary','alpha.txt'],['secondary','beta.txt']]) {const picker=document.querySelector('[data-pane=\"'+id+'\"] [data-pane-field=file-picker]');const transfer=new DataTransfer();transfer.items.add(new File(['draft'],name,{type:'text/plain'}));picker.files=transfer.files;picker.dispatchEvent(new Event('change',{bubbles:true}));}")
        assert js("return document.querySelector('[data-pane=primary] .composer-file').textContent.includes('alpha.txt') && document.querySelector('[data-pane=secondary] .composer-file').textContent.includes('beta.txt')")

        # Sidebar selection routes to the active pane; same-Session mirroring is allowed.
        click('[data-session-select="beta"]')
        wait("return (document.getElementById('agent-location')?.textContent||'').includes('Beta')")
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Beta')")
        assert js("return !document.querySelector('[data-pane=primary] .composer-file') && document.querySelector('[data-pane=secondary] .composer-file').textContent.includes('beta.txt')")
        assert js("return document.querySelectorAll('[data-pane]').length===2 && document.querySelectorAll('[data-pane][data-active=\"true\"]').length===1")
        assert js("return document.querySelector('.session-agent-item.selected .pane-peer-marker')?.textContent==='双屏'")
        js("const s=document.querySelector('[data-pane=\"secondary\"]');s.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));")
        wait("return document.querySelector('[data-pane=\"secondary\"]').dataset.active==='true'")
        click('[data-session-select="alpha"]')
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Alpha')")
        wait("return (document.getElementById('agent-location')?.textContent||'').includes('Beta')")

        # Shared Inspector follows the active pane's session/agent data.
        assert js("return !document.querySelector('[data-pane=secondary] .composer-file')")
        click('[data-inspector-panel="inspector-agents"]')
        wait("return document.getElementById('inspector-agents-list').textContent.length>0")
        js("const p=document.querySelector('[data-pane=\"primary\"]');p.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));")
        wait("return document.querySelector('[data-pane=\"primary\"]').dataset.active==='true'")
        wait("return document.querySelector('[data-pane=\"secondary\"]').dataset.active==='false'")
        click('[data-inspector-panel="inspector-agents"]')

        # Ratio drag via keyboard persists.
        js("const r=document.getElementById('pane-resizer');r.focus();r.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true,cancelable:true}));")
        wait("return localStorage.getItem('angelus.paneSplitRatio')==='0.4700'")
        assert js("return document.getElementById('workspace-stage').dataset.splitRatio==='0.4700' && document.getElementById('pane-resizer').getAttribute('aria-valuenow')==='47'")

        # Both pane Session bindings and split state survive a full reload.
        assert js("return localStorage.getItem('angelus.panePrimarySession')==='beta' && localStorage.getItem('angelus.paneSecondarySession')==='alpha'")
        command('/refresh', {})
        wait("return document.getElementById('workspace-stage').dataset.paneCount==='2' && !!document.querySelector('[data-pane=\"secondary\"]')")
        wait("return (document.getElementById('agent-location')?.textContent||'').includes('Beta')")
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Alpha')")
        assert js("return localStorage.getItem('angelus.paneSplitRatio')==='0.4700'")
        expand_all()

        # Narrow viewport falls back to a single visible pane and disables split.
        command('/window/rect', {'width':800, 'height':1000})
        wait("return document.getElementById('workspace-stage').dataset.narrowFallback==='true'")
        assert js("return getComputedStyle(document.querySelector('[data-pane=\"secondary\"]')).display==='none' && [...document.querySelectorAll('[data-pane-field=\"split-pane\"]')].every(b=>b.disabled)")
        command('/window/rect', {'width':1500, 'height':1050})
        wait("return document.getElementById('workspace-stage').dataset.narrowFallback==='false'")
        wait("return getComputedStyle(document.querySelector('[data-pane=\"secondary\"]')).display!=='none'")
        assert js("return [...document.querySelectorAll('[data-pane-field=\"split-pane\"]')].every(b=>b.getAttribute('aria-pressed')==='true')")

        # Closing the secondary pane destroys it and clears split persistence.
        click('[data-pane="secondary"] [data-pane-field="close-pane"]')
        wait("return document.getElementById('workspace-stage').dataset.paneCount==='1' && !document.querySelector('[data-pane=\"secondary\"]')")
        assert js("return localStorage.getItem('angelus.dualPane')==='false' && document.getElementById('pane-resizer').hidden===true && document.querySelector('[data-pane=\"primary\"]').dataset.active==='true'")
        assert js("return (document.getElementById('agent-location')?.textContent||'').includes('Beta')")

        # Reopening uses the remembered secondary Session.
        click('#split-pane')
        wait("return document.getElementById('workspace-stage').dataset.paneCount==='2'")
        wait("return (document.querySelector('[data-pane=\"secondary\"] [data-pane-field=\"agent-location\"]')?.textContent||'').includes('Alpha')")
        assert js("return localStorage.getItem('angelus.dualPane')==='true'")

        # Open a workflow Agent and a Subagent from one Session in the right pane.
        js("document.querySelector('[data-pane=primary]').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))")
        click('[data-session-select=alpha]')
        wait("return !!document.querySelector('[data-agent=charlie]') && !!document.querySelector('[data-agent=builder]')")
        click('[data-agent=coordinator]')
        wait("return document.getElementById('agent-location').textContent.includes('coordinator')")
        click('[data-agent-split=charlie]')
        wait("return document.querySelector('[data-pane=secondary] [data-pane-field=agent-location]').textContent.includes('charlie')")
        assert js("return document.getElementById('agent-location').textContent.includes('coordinator')")
        click('[data-agent-split=builder]')
        wait("return document.querySelector('[data-pane=secondary] [data-pane-field=agent-location]').textContent.includes('builder')")
        assert js("return document.getElementById('agent-location').textContent.includes('coordinator') && localStorage.getItem('angelus.paneSecondaryAgent')==='builder'")
        command('/refresh', {})
        wait("return document.getElementById('agent-location')?.textContent.includes('coordinator') && document.querySelector('[data-pane=secondary] [data-pane-field=agent-location]')?.textContent.includes('builder')")
        js("document.querySelector('[data-pane=primary]').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))")
        wait("return document.querySelector('.session-agent-item.other-pane-view [data-agent]')?.dataset.agent==='builder'")
        assert js("return document.querySelector('.session-agent-item.selected [data-agent]')?.dataset.agent==='coordinator' && document.querySelectorAll('.pane-focus-label').length===1 && !!document.querySelector('[data-pane=primary] .pane-focus-label')")
        click('[data-focus-pane=secondary]')
        wait("return document.querySelector('[data-pane=secondary]').dataset.active==='true' && document.querySelector('.session-agent-item.other-pane-view [data-agent]')?.dataset.agent==='coordinator'")
        assert js("return document.querySelector('[data-pane=primary] .pane-view-target').textContent.includes('coordinator') && document.querySelector('[data-pane=secondary] .pane-view-target').textContent.includes('builder')")

        # Collapsed Agent navigation offers the same action without changing the source pane.
        click('#toggle-sidebar')
        click('[data-rail-view=agent]')
        wait("return !!document.querySelector('[data-panel-agent-split=charlie]')")
        assert js("return document.querySelector('[data-panel-focus-pane=primary]')?.textContent==='另一屏'")
        click('[data-panel-agent-split=charlie]')
        wait("return document.querySelector('[data-pane=secondary] [data-pane-field=agent-location]').textContent.includes('charlie')")
        assert js("return document.getElementById('agent-location').textContent.includes('coordinator')")
        click('#toggle-sidebar')
        command('/window/rect', {'width':800, 'height':1000})
        wait("return [...document.querySelectorAll('[data-agent-split]')].every(b=>b.disabled && b.title.includes('窄屏'))")
        assert js("return !document.querySelector('.pane-peer-marker') && !document.querySelector('[data-pane=primary] .pane-position')")
        command('/window/rect', {'width':1500, 'height':1050})
        wait("return [...document.querySelectorAll('[data-agent-split]')].every(b=>!b.disabled)")

        # The no-ID right pane shares the chat/composer grid tracks. The button
        # belongs to the bottom of its own chat viewport, above its own composer.
        time.sleep(.2)
        js("document.querySelectorAll('[data-pane]').forEach(p=>{const c=p.querySelector('[data-pane-field=chat]');const content=document.createElement('div');content.className='test-scroll-content';content.style.height='2200px';content.textContent='Temporary scroll geometry fixture';c.append(content);c.scrollTop=100;c.dispatchEvent(new Event('scroll'));c.scrollTop=0;c.dispatchEvent(new Event('scroll'));})")
        wait("return [...document.querySelectorAll('[data-pane-field=scroll-to-bottom]')].every(b=>!b.hidden)")
        assert js("return [...document.querySelectorAll('[data-pane]')].every(p=>{const chat=p.querySelector('[data-pane-field=chat]').getBoundingClientRect(),button=p.querySelector('[data-pane-field=scroll-to-bottom]').getBoundingClientRect(),composer=p.querySelector('[data-pane-field=composer]').getBoundingClientRect();return button.bottom<=chat.bottom+1 && button.bottom>=chat.bottom-60 && button.left>=chat.left && button.right<=chat.right && composer.top>=chat.bottom-1;})")
        click('[data-pane=secondary] [data-pane-field=scroll-to-bottom]')
        wait("const c=document.querySelector('[data-pane=secondary] [data-pane-field=chat]');return c.scrollHeight-c.clientHeight-c.scrollTop<30")
        assert js("return document.querySelector('[data-pane=primary] [data-pane-field=chat]').scrollTop===0")
        js("document.querySelectorAll('.test-scroll-content').forEach(e=>e.remove())")

        # Negative control: the broken image module really remains cached.
        js("window.__legacyImageStillCached=null; import('/static/components/image-composer.js?v=pane-drafts-1').then(api=>{window.__legacyImageStillCached=api.createImageComposer.toString().includes('isRunning()');})")
        wait('return window.__legacyImageStillCached===true')
        # Negative control: the old URL still resolves to the cached module.
        js("window.__legacyStillCached=null; import('/static/runtime/session-api.js?v=project-membership-1').then(api=>{window.__legacyStillCached=!(\"renameSession\" in api);})")
        wait('return window.__legacyStillCached===true')
        js("window.__legacyFileStillCached=null; import('/static/components/file-composer.js').then(api=>{window.__legacyFileStillCached=typeof api.createFileComposer().setSession==='undefined';})")
        wait('return window.__legacyFileStillCached===true')
        assert not js("return (document.getElementById('trace')?.textContent||'').includes('工作空间/会话加载失败')")
        severe = [entry for entry in command('/log', {'type': 'browser'}) if entry.get('level') == 'SEVERE' and 'favicon' not in entry.get('message', '')]
        print('console severe errors:', severe)
        assert not severe, severe
        print('PASS: cached image module isolation, button/Enter send and retry, pane headings, other-pane and shared-Agent markers, focus ownership, cross-Session/narrow isolation, per-pane scroll geometry/click, menus, cached startup, drafts and refresh restoration')
    finally:
        try:
            if sid:
                req(base + '/session/' + sid, method='DELETE')
        except Exception:
            pass
        driver.terminate()
        server.should_exit = True
