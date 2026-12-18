"""Real Chromium acceptance for Session archive export, preview, import and discard.

Uses a temporary Angelus state directory and a seeded Session holding one
workspace file. No real Sessions or model requests are touched.
"""

from __future__ import annotations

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


def freeport() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def req(url: str, data=None, method=None):
    request = Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix="session-archive-browser-") as temporary:
    root = Path(temporary)
    core = AngelusCore(state_root=root / "state")
    workspace = core.session_service.create("archive_source", "Archive Source")
    (workspace.state_path / "workspace" / "hello.txt").write_text("hello archive", encoding="utf-8")
    archive = core.session_archive.export_session("archive_source")
    archive_path = root / archive.filename
    archive_path.write_bytes(archive.data)
    invalid_path = root / "invalid.angelus-session"
    invalid_path.write_text("not a zip", encoding="utf-8")

    app = FastAPI()
    include_api_routes(app, core)
    port = freeport()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            req(f"http://127.0.0.1:{port}/api/sessions")
            break
        except Exception:
            time.sleep(0.1)

    driver_port = freeport()
    driver = subprocess.Popen(
        ["chromedriver", f"--port={driver_port}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sid = None
    base = f"http://127.0.0.1:{driver_port}"
    try:
        for _ in range(100):
            try:
                req(base + "/status")
                break
            except Exception:
                time.sleep(0.1)
        sid = req(
            base + "/session",
            {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "chrome",
                        "goog:chromeOptions": {
                            "binary": "/usr/bin/chromium",
                            "args": [
                                "--headless=new",
                                "--no-sandbox",
                                "--disable-dev-shm-usage",
                                "--window-size=1500,1050",
                            ],
                        },
                        "goog:loggingPrefs": {"browser": "ALL"},
                    }
                }
            },
        )["value"]["sessionId"]

        def command(path: str, data=None, method=None):
            return req(base + "/session/" + sid + path, data, method)["value"]

        def js(script: str):
            return command("/execute/sync", {"script": script, "args": []})

        def wait(script: str):
            for _ in range(120):
                if js(script):
                    return
                time.sleep(0.1)
            logs = command("/log", {"type": "browser"})
            print("Browser logs:", logs)
            raise AssertionError(script)

        def find(selector: str) -> str:
            return command("/element", {"using": "css selector", "value": selector})[
                "element-6066-11e4-a52e-4f735466cecf"
            ]

        def send_file(selector: str, path: Path) -> None:
            element_id = find(selector)
            command(
                f"/element/{element_id}/value",
                {"text": str(path), "value": [str(path)]},
            )

        command("/url", {"url": f"http://127.0.0.1:{port}"})
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command("/refresh", {})
        wait("return !!document.querySelector('[data-session-id=\"archive_source\"]')")
        js(
            "window.__exports=[];"
            "const originalClick=HTMLAnchorElement.prototype.click;"
            "HTMLAnchorElement.prototype.click=function(){"
            "  if(this.download){window.__exports.push({download:this.download,href:this.href});return;}"
            "  return originalClick.call(this);"
            "};"
            "const originalCreate=URL.createObjectURL.bind(URL);"
            "window.__exportSize=0;"
            "URL.createObjectURL=function(blob){window.__exportSize=blob.size;return originalCreate(blob);};"
        )

        # Export lives in the per-Session action menu with a real download glyph.
        assert js(
            "const b=document.querySelector('[data-session-export=\"archive_source\"]');"
            "return !!b && b.dataset.icon==='download' && !!b.querySelector('svg.icon')"
        )
        assert js(
            "const b=document.getElementById('import-session');"
            "return !!b && !!b.querySelector('[data-icon=\"upload\"] > svg.icon')"
        )
        js("document.querySelector('[data-session-id=\"archive_source\"] [data-session-menu-toggle]').click()")
        js("document.querySelector('[data-session-export=\"archive_source\"]').click()")
        wait("return window.__exports.length===1")
        assert js(
            "return window.__exports[0].download==='Archive Source.angelus-session' "
            "&& window.__exportSize>100 && document.getElementById('status').textContent.includes('已导出会话')"
        )

        # Invalid archives show preview feedback and leave the dialog usable.
        js("document.getElementById('import-session').click()")
        wait("return document.getElementById('import-session-dialog').open")
        send_file("#import-session-file", invalid_path)
        wait("return document.getElementById('import-session-feedback').textContent.includes('无法校验归档')")
        assert js("return document.getElementById('import-session-preview').hidden")

        # Valid archive previews metadata and conflict rewriting before commit.
        send_file("#import-session-file", archive_path)
        wait("return !document.getElementById('import-session-preview').hidden")
        assert js(
            "const summary=document.getElementById('import-session-summary').textContent;"
            "return summary.includes('archive_source') && summary.includes('1 个工作区文件') "
            "&& document.getElementById('import-session-name').value==='Archive Source'"
        )
        wait("return document.getElementById('import-session-warnings').textContent.includes('来源 ID 已存在')")
        assert js("return document.getElementById('import-session-submit').disabled===false")
        js("document.getElementById('import-session-name').value='Imported Copy'")
        js("document.getElementById('import-session-submit').click()")
        wait("return !document.getElementById('import-session-dialog').open")
        wait("return document.getElementById('status').textContent.includes('已导入会话')")
        wait("return document.querySelectorAll('#recent-sessions [data-session-id]').length>=2")
        sessions = req(f"http://127.0.0.1:{port}/api/sessions")["sessions"]
        created = next(item for item in sessions if item["name"] == "Imported Copy")
        assert created["id"] != "archive_source" and created["project_id"] is None
        assert created["status"] == "idle"

        # Cancel discards the staged upload and resets the form.
        js("document.getElementById('import-session').click()")
        wait("return document.getElementById('import-session-dialog').open")
        send_file("#import-session-file", archive_path)
        wait("return !document.getElementById('import-session-preview').hidden")
        js("document.getElementById('cancel-import-session').click()")
        wait("return !document.getElementById('import-session-dialog').open")
        assert js(
            "return document.getElementById('import-session-preview').hidden "
            "&& document.getElementById('import-session-file').value==='' "
            "&& document.getElementById('import-session-submit').disabled===true"
        )
        assert list((core.state_root / "import-staging").glob("*.angelus-session")) == []

        logs = command("/log", {"type": "browser"})
        errors = [
            entry
            for entry in logs
            if entry.get("level") == "SEVERE"
            and not (
                "/api/sessions/import/preview" in entry.get("message", "")
                and "422" in entry.get("message", "")
            )
        ]
        print("console severe errors:", errors)
        assert not errors
        print(
            "PASS: Session export menu/download, invalid-archive feedback, preview metadata, "
            "conflict commit, sidebar refresh and staged-upload discard"
        )
    finally:
        if sid:
            try:
                req(base + "/session/" + sid, method="DELETE")
            except Exception:
                pass
        driver.terminate()
        server.should_exit = True
