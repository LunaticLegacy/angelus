"""Real Chromium acceptance for the collapsed sidebar rail and navigation panel."""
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
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def start_server(core):
    app = FastAPI()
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
    return server, port


with tempfile.TemporaryDirectory(prefix='sidebar-navigation-browser-') as temporary:
    core = AngelusCore(state_root=Path(temporary) / 'state')
    core.project_service.create_project('Work', 'work')
    core.session_service.create('alpha', 'Alpha')
    core.session_service.create('beta', 'Beta', None, 'work')
    core.session_service.create('gamma', 'Gamma')
    core.project_service.move_session('gamma', None)
    for index in range(1,21):
        session_id = f'pin{index:02d}'
        core.session_service.create(session_id, f'Pin {index:02d}')
        core.project_service.set_pin('session', session_id, True)
    core.project_service.set_pin('session', 'alpha', True)
    core.project_service.set_pin('project', 'work', True)
    core.project_service.set_pin('session', 'beta', True)

    server, port = start_server(core)
    empty_core = AngelusCore(state_root=Path(temporary) / 'empty-state')
    empty_server, empty_port = start_server(empty_core)

    driver_port = freeport()
    driver = subprocess.Popen(
        ['chromedriver', f'--port={driver_port}'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sid = None
    base = None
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
                if js(script):
                    return
                time.sleep(.1)
            logs = command('/log', {'type': 'browser'})
            print('Browser logs:', logs)
            raise AssertionError(script)

        def press_escape():
            js("(document.activeElement||document.body).dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))")

        def open_via_rail(view):
            js(f"document.querySelector('[data-rail-view=\"{view}\"]').click()")
            wait(f"return !document.getElementById('navigation-panel').hidden && document.getElementById('navigation-panel').dataset.view==='{view}'")

        def close_panel_escape():
            press_escape()
            wait("return document.getElementById('navigation-panel').hidden")

        command('/url', {'url': f'http://127.0.0.1:{port}'})
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command('/refresh', {})
        wait("return document.querySelectorAll('#recent-sessions [data-project-group]').length>=2")
        wait("return !!document.querySelector('[data-rail-view=\"pinned\"] svg.icon')")

        js("document.getElementById('toggle-sidebar').click()")
        wait("return document.body.classList.contains('sidebar-collapsed')")
        assert js("return localStorage.getItem('angelus.sidebarCollapsed')==='true'")
        assert js("return Math.round(document.getElementById('sidebar').getBoundingClientRect().width)===56")
        assert js("return Math.round(document.querySelector('main.main-panel').getBoundingClientRect().left)===56")
        assert js("return getComputedStyle(document.querySelector('.brand')).display==='none' && getComputedStyle(document.querySelector('.side-block')).display==='none' && getComputedStyle(document.querySelector('.side-footer')).display==='none'")
        order = [
            '#toggle-sidebar',
            '[data-rail-action="new-session"]',
            '[data-rail-view="pinned"]',
            '[data-rail-view="projects"]',
            '[data-rail-view="sessions"]',
            '[data-rail-view="agent"]',
            '[data-rail-action="hub"]',
            '[data-rail-action="settings"]',
            '[data-rail-action="theme"]',
        ]
        assert js("return " + json.dumps(order) + ".map(sel=>{const e=document.querySelector(sel);const r=e.getBoundingClientRect();return {w:Math.round(r.width),h:Math.round(r.height),hidden:getComputedStyle(e).display==='none'}}).every(r=>r.w===40&&r.h===40&&!r.hidden)")
        assert js("const tops=" + json.dumps(order) + ".map(sel=>document.querySelector(sel).getBoundingClientRect().top);return tops.every((top,index)=>index===0||top>tops[index-1])")
        assert js("const b=document.getElementById('toggle-sidebar');const i=b.querySelector('[data-icon]');return b.getAttribute('aria-label')==='展开侧栏'&&i.dataset.icon==='expand'&&!!i.querySelector('svg.icon')")

        js("document.querySelector('[data-rail-view=\"pinned\"]').focus()")
        wait("return !document.getElementById('rail-tooltip').hidden && document.getElementById('rail-tooltip').textContent==='置顶'")
        js("document.activeElement.blur()")

        command('/actions', {'actions': [{'type': 'pointer', 'id': 'mouse', 'parameters': {'pointerType': 'mouse'}, 'actions': [
            {'type': 'pointerMove', 'duration':0, 'x':20, 'y':300, 'origin': 'viewport'},
            {'type': 'pause', 'duration':200},
            ]}]})
        assert js("return Math.round(document.getElementById('sidebar').getBoundingClientRect().width)===56 && document.body.classList.contains('sidebar-collapsed')")

        main_before = js("const r=document.querySelector('main.main-panel').getBoundingClientRect();return {left:r.left,width:r.width}")
        open_via_rail('pinned')
        panel_rect = js("const r=document.getElementById('navigation-panel').getBoundingClientRect();return {left:r.left,width:r.width}")
        assert panel_rect['left'] == 56 and 280 <= panel_rect['width'] <=320
        main_after = js("const r=document.querySelector('main.main-panel').getBoundingClientRect();return {left:r.left,width:r.width}")
        assert main_before == main_after
        assert js("return document.querySelector('#navigation-panel [data-panel-search]')?.value==='' && document.querySelectorAll('#navigation-panel [data-panel-pick]').length>=20")
        assert js("return document.querySelector('#navigation-panel h2').textContent==='置顶'")
        assert js("return document.activeElement.matches('[data-panel-search]')")

        js("{const s=document.querySelector('#navigation-panel [data-panel-search]');s.value='Alpha';s.dispatchEvent(new Event('input',{bubbles:true}));}")
        wait("return document.querySelectorAll('#navigation-panel [data-panel-pick]').length===1")
        js("document.getElementById('navigation-panel-backdrop').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        assert js("return document.activeElement===document.querySelector('[data-rail-view=\"pinned\"]')")
        assert js("return document.body.classList.contains('sidebar-collapsed') && localStorage.getItem('angelus.sidebarCollapsed')==='true'")
        open_via_rail('pinned')
        assert js("return document.querySelector('#navigation-panel [data-panel-search]').value==='Alpha'")
        js("{const s=document.querySelector('#navigation-panel [data-panel-search]');s.value='';s.dispatchEvent(new Event('input',{bubbles:true}));}")
        wait("return document.querySelectorAll('#navigation-panel [data-panel-pick]').length>=20")
        assert js("const b=document.querySelector('#navigation-panel [data-panel-body]');b.scrollTop=120;b.dispatchEvent(new Event('scroll'));return b.scrollTop===120")
        close_panel_escape()
        open_via_rail('pinned')
        assert js("return document.querySelector('#navigation-panel [data-panel-body]').scrollTop>=120")

        js("document.querySelector('[data-inspector-panel=\"inspector-plan\"]').click()")
        wait("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        open_via_rail('projects')
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")
        close_panel_escape()
        assert js("return document.querySelector('.activity').dataset.inspectorOpen==='true'")

        open_via_rail('projects')
        assert js("return !!document.querySelector('#navigation-panel [data-target-id=\"work\"]') && !!document.querySelector('#navigation-panel [data-panel-new-project]')")
        js("document.querySelector('#navigation-panel [data-target-id=\"work\"]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        wait("return document.querySelector('[data-project-group=\"work\"]').classList.contains('current')")
        assert js("return document.body.classList.contains('sidebar-collapsed') && localStorage.getItem('angelus.sidebarCollapsed')==='true'")

        open_via_rail('sessions')
        assert js("return document.querySelector('#navigation-panel [data-session-scope=\"current\"]').getAttribute('aria-pressed')==='true'")
        wait("return document.querySelector('#navigation-panel .navigation-panel-section-title')?.textContent==='Work'")
        assert js("const ids=[...document.querySelectorAll('#navigation-panel [data-panel-pick=\"session\"]')].map(e=>e.dataset.targetId);return ids.includes('beta')&&!ids.includes('alpha')&&!ids.includes('gamma')")
        js("document.querySelector('#navigation-panel [data-session-scope=\"all\"]').click()")
        wait("return document.querySelector('#navigation-panel [data-session-scope=\"all\"]').getAttribute('aria-pressed')==='true'")
        assert js("const ids=[...document.querySelectorAll('#navigation-panel [data-panel-pick=\"session\"]')].map(e=>e.dataset.targetId);return ids.includes('alpha')&&ids.includes('beta')&&ids.includes('gamma')")
        js("{const s=document.querySelector('#navigation-panel [data-panel-search]');s.value='beta';s.dispatchEvent(new Event('input',{bubbles:true}));}")
        wait("return document.querySelectorAll('#navigation-panel [data-panel-pick]').length===1")
        close_panel_escape()
        open_via_rail('sessions')
        assert js("return document.querySelector('#navigation-panel [data-panel-search]').value==='beta'")
        close_panel_escape()

        open_via_rail('pinned')
        js("document.querySelector('#navigation-panel [data-panel-pick=\"session\"][data-target-id=\"alpha\"]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        wait("return document.querySelector('#workspace').value==='alpha' && document.querySelector('[data-project-group=\"__unassigned__\"]').classList.contains('current')")
        assert js("return document.querySelector('[data-session-id=\"alpha\"]').classList.contains('active')")

        open_via_rail('agent')
        assert js("return !!document.querySelector('#navigation-panel [data-panel-search]') && !document.getElementById('navigation-panel').hidden")
        assert js("const ids=[...document.querySelectorAll('#navigation-panel [data-panel-pick=\"agent\"]')].map(e=>e.dataset.targetId);return ids[0]==='all'&&ids[1]==='coordinator'")
        js("document.querySelector('#navigation-panel [data-panel-pick=\"agent\"][data-target-id=\"coordinator\"]').click()")
        wait("return document.getElementById('navigation-panel').hidden")
        wait("return document.querySelector('#agent-row [data-agent=\"coordinator\"]')?.closest('.session-agent-item')?.classList.contains('selected')===true")

        open_via_rail('projects')
        js("document.querySelector('[data-rail-action=\"new-session\"]').click()")
        wait("return document.getElementById('navigation-panel').hidden && (!document.getElementById('new-session-editor').hidden)")
        assert js("return document.getElementById('new-session-project').value==='__unassigned__'")
        js("document.getElementById('cancel-new-session').click()")
        wait("return !(!document.getElementById('new-session-editor').hidden)")

        open_via_rail('pinned')
        js("document.querySelector('[data-rail-action=\"settings\"]').click()")
        wait("return document.getElementById('navigation-panel').hidden && document.getElementById('settings-dialog').open")
        assert js("return document.body.classList.contains('sidebar-collapsed')")
        js("document.getElementById('close-settings').click()")
        wait("return !document.getElementById('settings-dialog').open")
        assert js("return document.getElementById('navigation-panel').hidden")

        command('/window/rect', {'width':640, 'height':900})
        time.sleep(.3)
        assert js("return Math.round(document.getElementById('sidebar').getBoundingClientRect().height)===56")
        assert js("const a=document.querySelector('[data-rail-view=\"pinned\"]').getBoundingClientRect();const b=document.querySelector('[data-rail-view=\"projects\"]').getBoundingClientRect();return Math.abs(a.top-b.top)<2 && b.left>a.left")
        open_via_rail('pinned')
        assert js("const p=document.getElementById('navigation-panel').getBoundingClientRect();return p.left===8&&p.top===64&&Math.round(p.right)===632")
        assert js("return document.body.classList.contains('navigation-panel-open') && getComputedStyle(document.body).overflow==='hidden'")
        close_panel_escape()
        assert js("return !document.body.classList.contains('navigation-panel-open')")
        command('/window/rect', {'width':1500, 'height':1050})
        time.sleep(.2)

        command('/url', {'url': f'http://127.0.0.1:{empty_port}'})
        js("localStorage.setItem('angelusLocale','zh-CN');localStorage.setItem('angelus.sidebarCollapsed','true')")
        command('/refresh', {})
        wait("return document.body.classList.contains('sidebar-collapsed') && !!document.querySelector('[data-rail-view=\"agent\"]')")
        wait("return document.querySelector('[data-rail-view=\"agent\"]').disabled===true && document.querySelector('[data-rail-view=\"agent\"]').dataset.disabledReason==='请先选择会话后查看 Agent'")
        assert js("const b=document.querySelector('[data-rail-view=\"agent\"]');return b.title==='请先选择会话后查看 Agent' && b.getAttribute('aria-label')==='请先选择会话后查看 Agent' && b.dataset.disabledReason==='请先选择会话后查看 Agent'")
        js("document.querySelector('[data-rail-view=\"agent\"]').click()")
        time.sleep(.2)
        assert js("return document.getElementById('navigation-panel').hidden")

        logs = command('/log', {'type': 'browser'})
        errors = [entry for entry in logs if entry.get('level') == 'SEVERE']
        print('console severe errors:', errors)
        assert not errors
        print('PASS:56px vertical/horizontal rail, shared temporary panel views, scroll/query/focus persistence, Esc ownership, project/session/agent selection, narrow sheet and disabled Agent reason')
    finally:
        if sid and base:
            try:
                req(base + '/session/' + sid, method='DELETE')
            except Exception:
                pass
        driver.terminate()
        server.should_exit = True
        empty_server.should_exit = True
