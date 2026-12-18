"""Real Chromium acceptance for project-group membership moves using temp data."""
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
    request = Request(url, data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type': 'application/json'}, method=method)
    with urlopen(request, timeout=20) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix='project-membership-browser-') as temporary:
    core = AngelusCore(state_root=Path(temporary) / 'state')
    core.project_service.create_project('Personal', 'personal')
    core.project_service.create_project('Work', 'work')
    core.project_service.create_project('Archive Me', 'old')
    core.session_service.create('alpha', 'Alpha')
    core.project_service.move_session('alpha', 'personal')
    core.session_service.create('beta', 'Beta', None, 'work')
    core.session_service.create('gamma', 'Gamma')
    core.session_service.create('busy', 'Busy')
    core.project_service.move_session('gamma', None)
    core.project_service.archive_project('old')
    gate = threading.Event()
    busy = core.sessions.get('busy')
    busy.execution.start(lambda _control: gate.wait(120))
    app = FastAPI()
    # Prime the exact unversioned URL with a cacheable older module. A cold
    # profile cannot reproduce mixed old/new module graph linkage failures.
    session_api = Path('frontend/static/runtime/session-api.js').read_text()
    legacy_api = session_api.replace(
        'export function moveSessionProject(sessionId, projectId) {\n'
        '  return apiPatch(sessionPath(sessionId, "/project"), { project_id: projectId ?? null });\n'
        '}\n',
        '',
    )
    assert 'export function moveSessionProject' not in legacy_api
    cache_phase = {'legacy': True}
    faults = {'create_session': False, 'create_requests': 0}

    @app.middleware('http')
    async def prime_legacy_module(request, call_next):
        """Serve an intentionally stale module only while warming browser cache."""
        if request.url.path == '/api/workspace-directory/pick':
            return Response(json.dumps({'cancelled': True, 'path': ''}), media_type='application/json')
        if request.url.path == '/api/sessions' and request.method == 'POST':
            faults['create_requests'] += 1
            if faults['create_session']:
                return Response(json.dumps({'detail': 'simulated create failure'}), status_code=503, media_type='application/json')
        if (cache_phase['legacy'] and request.url.path == '/static/runtime/session-api.js'
                and not request.url.query):
            return Response(legacy_api, media_type='text/javascript',
                            headers={'Cache-Control': 'public, max-age=31536000'})
        return await call_next(request)

    @app.get('/module-cache-primer', include_in_schema=False)
    def cache_primer():
        """Warm the browser's old module cache without creating application state."""
        return HTMLResponse('<script type="module">import * as api from "/static/runtime/session-api.js";'
                            'window.__legacySessionApiReady = !("moveSessionProject" in api);</script>')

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
    driver = subprocess.Popen(['chromedriver', f'--port={driver_port}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sid = None
    try:
        for _ in range(100):
            try:
                req(f'http://127.0.0.1:{driver_port}/status')
                break
            except Exception:
                time.sleep(.1)
        base = f'http://127.0.0.1:{driver_port}'
        sid = req(base + '/session', {'capabilities': {'alwaysMatch': {
            'browserName': 'chrome',
            'goog:chromeOptions': {'binary': '/usr/bin/chromium', 'args': ['--headless=new', '--no-sandbox', '--disable-dev-shm-usage', '--window-size=1500,1050']},
            'goog:loggingPrefs': {'browser': 'ALL'}}}})['value']['sessionId']
        def command(path, data=None, method=None):
            return req(base + '/session/' + sid + path, data, method)['value']
        def js(script):
            return command('/execute/sync', {'script': script, 'args': []})
        def wait(script):
            for _ in range(120):
                if js(script):
                    return
                time.sleep(.1)
            logs = command('/log', {'type': 'browser'})
            print('Browser logs:', logs)
            raise AssertionError(script)
        def expand_all():
            js("document.querySelectorAll('#recent-sessions [data-project-toggle][aria-expanded=\"false\"]').forEach(b=>b.click())")
        def session_in(group, session):
            return js(f"return !!document.querySelector('[data-project-group=\"{group}\"] [data-session-id=\"{session}\"]')")
        command('/url', {'url': f'http://127.0.0.1:{port}/module-cache-primer'})
        wait('return window.__legacySessionApiReady === true')
        cache_phase['legacy'] = False
        command('/url', {'url': f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command('/refresh', {})
        wait("return ['personal','work'].every(id=>!!document.querySelector('[data-project-group=\"'+id+'\"]'))")
        expand_all()
        wait("return ['alpha','beta','gamma','busy'].every(id=>!!document.querySelector('[data-session-select=\"'+id+'\"]'))")
        assert session_in('personal', 'alpha') and session_in('work', 'beta') and session_in('__unassigned__', 'gamma')
        assert js("const b=document.querySelector('[data-session-move=\"alpha\"]');return !!b && !b.disabled && b.dataset.icon==='move' && !!b.querySelector('svg.icon')")
        wait("return document.querySelector('[data-session-move=\"busy\"]').disabled===true")
        assert js("const b=document.querySelector('[data-session-move=\"busy\"]');return b.title==='运行中的会话不能移动' && b.getAttribute('aria-label')==='运行中的会话不能移动'")
        # Move beta from Work to the explicit Personal project.
        js("document.querySelector('[data-session-move=\"beta\"]').click()")
        wait("return (!document.getElementById('move-session-editor').hidden)")
        assert js("const select=document.getElementById('move-session-target');const values=Array.from(select.options).map(o=>o.value);return values.length===3 && values.includes('personal') && values.includes('work') && values.includes('__unassigned__') && !values.includes('old')")
        assert js("const select=document.getElementById('move-session-target');const submit=document.getElementById('move-session-submit');const dialog=document.getElementById('move-session-editor');const summary=document.getElementById('move-session-summary').textContent;return select.value==='work' && submit.disabled===true && dialog.dataset.currentGroup==='work' && summary.includes('Beta') && summary.includes('Work')")
        js("{const s=document.getElementById('move-session-target');s.value='personal';s.dispatchEvent(new Event('change',{bubbles:true}));}")
        assert js("return document.getElementById('move-session-submit').disabled===false")
        js("document.getElementById('move-session-submit').click()")
        wait("return !(!document.getElementById('move-session-editor').hidden)")
        wait("return !!document.querySelector('[data-project-group=\"personal\"] [data-session-id=\"beta\"]') && !document.querySelector('[data-project-group=\"work\"] [data-session-id=\"beta\"]')")
        assert js("return document.getElementById('status').textContent.includes('已移动会话')")
        sessions = req(f'http://127.0.0.1:{port}/api/sessions')['sessions']
        assert next(item for item in sessions if item['id'] == 'beta')['project_id'] == 'personal'
        # Moving the selected Session carries the active project group with it.
        js("document.querySelector('[data-session-select=\"alpha\"]').click()")
        wait("return document.querySelector('[data-project-group=\"personal\"] [data-session-id=\"alpha\"]')?.classList.contains('active')===true")
        js("document.querySelector('[data-session-move=\"alpha\"]').click()")
        wait("return (!document.getElementById('move-session-editor').hidden)")
        js("{const s=document.getElementById('move-session-target');s.value='work';s.dispatchEvent(new Event('change',{bubbles:true}));}")
        js("document.getElementById('move-session-submit').click()")
        wait("return !(!document.getElementById('move-session-editor').hidden)")
        wait("return !!document.querySelector('[data-project-group=\"work\"] [data-session-id=\"alpha\"]') && document.querySelector('[data-project-group=\"work\"]').classList.contains('current')")
        assert js("return document.querySelector('[data-project-group=\"work\"] [data-session-id=\"alpha\"]').classList.contains('active') && !document.querySelector('[data-project-group=\"personal\"] [data-session-id=\"alpha\"]')")
        sessions = req(f'http://127.0.0.1:{port}/api/sessions')['sessions']
        assert next(item for item in sessions if item['id'] == 'alpha')['project_id'] == 'work'
        # Move gamma out of the unassigned group.
        js("{const b=document.querySelector('[data-project-toggle=\"__unassigned__\"]');if(b&&b.getAttribute('aria-expanded')!=='true')b.click();}")
        wait("return !!document.querySelector('[data-project-group=\"__unassigned__\"] [data-session-id=\"gamma\"]')")
        js("document.querySelector('[data-session-move=\"gamma\"]').click()")
        wait("return (!document.getElementById('move-session-editor').hidden)")
        assert js("return document.getElementById('move-session-target').value==='__unassigned__' && document.getElementById('move-session-summary').textContent.includes('未分组')")
        js("{const s=document.getElementById('move-session-target');s.value='work';s.dispatchEvent(new Event('change',{bubbles:true}));}")
        js("document.getElementById('move-session-submit').click()")
        wait("return !(!document.getElementById('move-session-editor').hidden)")
        wait("return !!document.querySelector('[data-project-group=\"work\"] [data-session-id=\"gamma\"]') && !document.querySelector('[data-project-group=\"__unassigned__\"] [data-session-id=\"gamma\"]')")
        sessions = req(f'http://127.0.0.1:{port}/api/sessions')['sessions']
        assert next(item for item in sessions if item['id'] == 'gamma')['project_id'] == 'work'
        # Cancel keeps membership untouched.
        js("document.querySelector('[data-session-move=\"alpha\"]').click()")
        wait("return (!document.getElementById('move-session-editor').hidden)")
        js("document.getElementById('cancel-move-session').click()")
        wait("return !(!document.getElementById('move-session-editor').hidden)")
        assert session_in('work', 'alpha') and session_in('personal', 'beta') and session_in('work', 'gamma')
        # Membership survives a full page reload.
        command('/refresh', {})
        wait("return ['personal','work'].every(id=>!!document.querySelector('[data-project-group=\"'+id+'\"]'))")
        expand_all()
        wait("return ['alpha','beta','gamma'].every(id=>!!document.querySelector('[data-session-select=\"'+id+'\"]'))")
        assert session_in('work', 'alpha') and session_in('personal', 'beta') and session_in('work', 'gamma')
        # All three operations live in the sidebar, without modal dialogs.
        js("document.getElementById('new-project').click()")
        wait("return !document.getElementById('new-project-editor').hidden")
        assert js("return document.getElementById('new-project-editor').closest('#sidebar')!==null && !document.querySelector('dialog[open]')")
        js("document.getElementById('new-project-name').value='Inline project';document.getElementById('new-project-id').value='inline-test';document.getElementById('new-project-form').requestSubmit()")
        wait("return document.getElementById('new-project-editor').hidden && !!document.querySelector('[data-project-group=\"inline-test\"]')")
        js("document.querySelector('[data-project-select=\"inline-test\"]').click();document.getElementById('new-workspace').click()")
        wait("return !document.getElementById('new-session-editor').hidden")
        assert js("return document.getElementById('new-session-project').value==='inline-test' && !document.querySelector('dialog[open]')")
        js("document.getElementById('new-session-name').value='Inline session';document.getElementById('choose-session-directory').click()")
        wait("return document.getElementById('new-session-editor').getAttribute('aria-busy')==='false'")
        assert js("return !document.getElementById('new-session-editor').hidden && document.getElementById('new-session-name').value==='Inline session'")
        faults['create_session'] = True
        js("document.getElementById('new-session-form').requestSubmit()")
        wait("return document.getElementById('new-session-feedback').textContent.includes('simulated create failure') && document.getElementById('new-session-editor').getAttribute('aria-busy')==='false'")
        assert js("return !document.getElementById('new-session-editor').hidden && document.getElementById('new-session-name').value==='Inline session' && !document.querySelector('dialog[open]')")
        faults['create_session'] = False
        before = faults['create_requests']
        js("document.getElementById('new-session-form').requestSubmit();document.getElementById('new-session-form').requestSubmit()")
        wait("return document.getElementById('new-session-editor').hidden && document.getElementById('agent-location').textContent.includes('Inline session')")
        assert faults['create_requests'] == before + 1
        created = [row for row in req(f'http://127.0.0.1:{port}/api/sessions')['sessions'] if row['name'] == 'Inline session']
        assert len(created) == 1 and created[0]['project_id'] == 'inline-test'
        command('/refresh', {})
        wait("return document.getElementById('agent-location')?.textContent.includes('Inline session')")
        assert js("return document.querySelectorAll('.sidebar-editor:not([hidden])').length===0 && !document.querySelector('dialog[open]')")
        # Esc cancels an inline form while retaining the open Inspector.
        js("document.querySelector('[data-inspector-panel=inspector-agents]').click();document.getElementById('new-workspace').click()")
        command('/actions', {'actions':[{'type':'key','id':'keyboard','actions':[{'type':'keyDown','value':'\ue00c'},{'type':'keyUp','value':'\ue00c'}]}]})
        wait("return document.getElementById('new-session-editor').hidden")
        assert js("return document.body.classList.contains('inspector-open')")
        js("import('/static/runtime/session-api.js').then(api=>{window.__legacyStillCached = !('moveSessionProject' in api);})")
        wait('return window.__legacyStillCached === true')
        logs = command('/log', {'type': 'browser'})
        errors = [entry for entry in logs if entry.get('level') == 'SEVERE' and not ('/api/sessions' in entry.get('message', '') and '503' in entry.get('message', ''))]
        print('console severe errors:', errors)
        assert not errors
        print('PASS: warm legacy module cache, frontend boot, inline Session/project creation, move form, retained errors, directory cancel, duplicate prevention, Escape and reload persistence')
    finally:
        gate.set()
        try:
            busy.execution.wait(5)
        except Exception:
            pass
        if sid:
            try:
                req(base + '/session/' + sid, method='DELETE')
            except Exception:
                pass
        driver.terminate()
        server.should_exit = True
