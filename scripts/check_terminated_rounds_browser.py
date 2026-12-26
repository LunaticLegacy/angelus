"""Chromium acceptance for terminated-round history and live SSE cards."""
from __future__ import annotations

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
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

from angelus.api import include_api_routes
from angelus.core import AngelusCore
from angelus.modules.execution_module.execution_attempt import ExecutionAttempt
from llmfetcher.context_handlers.linear import ContextHandlerLinear
from llmfetcher.llm_types import AssistantTurnInput, TokenUsage


def freeport() -> int:
    """Return one unused local TCP port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def req(url: str, data=None, method=None):
    """Send one JSON HTTP request to the driver or app."""
    with urlopen(
        Request(
            url,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type": "application/json"},
            method=method,
        ),
        timeout=20,
    ) as response:
        return json.load(response)


with tempfile.TemporaryDirectory(prefix="terminated-rounds-browser-") as temporary:
    root = Path(temporary)
    core = AngelusCore(state_root=root / "state")
    history_project = root / "history-project"
    live_project = root / "live-project"
    history_project.mkdir()
    live_project.mkdir()
    core.session_service.create("history", "History", history_project)
    core.session_service.create("live", "Live", live_project)

    # Seed one committed transcript plus one durable terminated round.
    history_workspace = core.workspaces.get("history")
    handler = ContextHandlerLinear(None)
    handler.add_user_message("history question")
    handler.add_assistant_message(
        AssistantTurnInput(
            content="history answer",
            reasoning="",
            tool_calls=(),
            usage=TokenUsage(),
            model_duration_ms=None,
            round_duration_ms=None,
            created_at=1.0,
        )
    )
    context_path = (
        history_workspace.state_path / "agents" / "coordinator" / "context.json"
    )
    context_path.parent.mkdir(parents=True, exist_ok=True)
    assert handler.save(context_path)
    # Seed enough live-session history to make the transcript scrollable so a
    # round-end history reload must preserve the reader's non-bottom position.
    live_workspace = core.workspaces.get("live")
    live_handler = ContextHandlerLinear(None)
    for index in range(14):
        live_handler.add_user_message(f"live history question {index} " + "q" * 80)
        live_handler.add_assistant_message(
            AssistantTurnInput(
                content=f"live history answer {index} " + "a" * 360,
                reasoning="",
                tool_calls=(),
                usage=TokenUsage(),
                model_duration_ms=None,
                round_duration_ms=None,
                created_at=float(index + 1),
            )
        )
    live_context_path = (
        live_workspace.state_path / "agents" / "coordinator" / "context.json"
    )
    live_context_path.parent.mkdir(parents=True, exist_ok=True)
    assert live_handler.save(live_context_path)
    history_attempt = ExecutionAttempt("history", 1, history_workspace.state_path)
    history_attempt.journal.append(
        "agent:round_terminated",
        {
            "invocation_id": "inv-history",
            "round": 2,
            "round_id": "inv-history:2",
            "phase": "tool_execution",
            "outcome": "stopped",
            "reason": "user force stop",
            "assistant_content": "partial history answer",
            "reasoning_content": "partial history reasoning",
            "tool_arguments": '{"path": "history.txt"',
            "tool_calls": [
                {
                    "name": "write_file",
                    "arguments": {"path": "history.txt"},
                    "status": "unconfirmed",
                    "call_id": "history-call",
                }
            ],
            "error": {"type": "RuntimeError", "message": "provider exploded"},
            "save_failed": True,
            "save_error": {"type": "OSError", "message": "disk full"},
            "context_timeline": 2,
            "timestamp": 2.5,
        },
        agent="coordinator",
        message="terminated history round",
    )

    app = FastAPI()
    template_path = Path(__file__).resolve().parents[1] / "frontend" / "templates" / "index.html"
    template = template_path.read_text(encoding="utf-8")
    fake_transport = """
<script>
window.__sources = [];
class FakeEventSource {
  constructor(url) {
    this.url = String(url);
    this.readyState = 1;
    this.onmessage = null;
    this.onerror = null;
    window.__sources.push(this);
  }
  close() { this.readyState = 2; }
}
window.EventSource = FakeEventSource;
window.__emitFrame = (payload) => {
  const live = window.__sources.filter((source) => source.readyState === 1);
  const source = [...live].reverse().find((item) => item.url.includes('/events/combined')) || live.at(-1);
  if (!source) throw new Error('no fake EventSource: ' + JSON.stringify(window.__sources.map((item) => item.url)));
  if (typeof source.onmessage === 'function') source.onmessage({ data: JSON.stringify(payload), lastEventId: '' });
};
const realFetch = window.fetch.bind(window);
window.fetch = (url, options = {}) => {
  if (String(url) === '/api/runs' && options.method === 'POST') {
    return Promise.resolve(new Response(JSON.stringify({ accepted: true, session_id: 'live' }), {
      status: 200, headers: { 'Content-Type': 'application/json' },
    }));
  }
  return realFetch(url, options);
};
</script>
"""
    live_template = template.replace(
        '<script type="module" src="/static/app-loader.js',
        fake_transport + '\n    <script type="module" src="/static/app-loader.js',
    )

    @app.get("/live-test", include_in_schema=False)
    def live_test() -> HTMLResponse:
        return HTMLResponse(live_template, headers={"Cache-Control": "no-store"})

    include_api_routes(app, core)
    port = freeport()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    driver_port = freeport()
    driver = subprocess.Popen(
        ["chromedriver", f"--port={driver_port}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sid = None
    try:
        base = f"http://127.0.0.1:{driver_port}"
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
                                "--window-size=1440,1050",
                            ],
                        },
                        "goog:loggingPrefs": {"browser": "ALL"},
                    }
                }
            },
        )["value"]["sessionId"]

        def command(path, data=None, method=None):
            return req(base + "/session/" + sid + path, data, method)["value"]

        def js(script):
            return command("/execute/sync", {"script": script, "args": []})

        def wait(script, timeout=15):
            deadline = time.time() + timeout
            while time.time() < deadline:
                if js(script):
                    return
                time.sleep(0.1)
            logs = command("/log", {"type": "browser"})
            raise AssertionError(f"timed out: {script}\nlogs={logs}")

        def click(selector):
            js(f"document.querySelector({json.dumps(selector)}).click()")

        command("/url", {"url": f"http://127.0.0.1:{port}/live-test"})
        js("localStorage.setItem('angelusLocale','zh-CN')")
        command("/refresh", {})
        wait("return document.querySelectorAll('[data-session-select]').length >= 2")
        js("document.querySelectorAll('[data-project-toggle][aria-expanded=\"false\"]').forEach(b=>b.click())")
        wait("return !!document.querySelector('[data-session-select=\"history\"]') && !!document.querySelector('[data-session-select=\"live\"]')")

        # 1. Restored terminated history renders partial content, tool status,
        #    readable error objects, and save failure without object coercion.
        click('[data-session-select="history"]')
        wait("return !!document.querySelector('.terminated-round')")
        assert js("""
          const card = document.querySelector('.terminated-round');
          const text = card.textContent;
          return card.classList.contains('stopped')
            && card.dataset.roundId === 'inv-history:2'
            && text.includes('partial history answer')
            && text.includes('partial history reasoning')
            && text.includes('工具执行')
            && text.includes('结果未确认')
            && text.includes('provider exploded')
            && text.includes('disk full')
            && text.includes('已收到的工具参数片段')
            && !document.getElementById('chat').textContent.includes('[object Object]');
        """), js("return document.querySelector('.terminated-round')?.textContent")

        # 2. Live stream card is replaced by the durable terminated card and a
        #    repeated termination frame does not duplicate it.
        click('[data-session-select="live"]')
        wait("return (document.getElementById('agent-location')?.textContent || '').includes('Live') && document.getElementById('status')?.textContent === '准备就绪'")
        time.sleep(0.3)
        js("""
          const input = document.getElementById('message');
          input.value = 'start live run';
          input.dispatchEvent(new Event('input', { bubbles: true }));
          document.getElementById('composer').requestSubmit();
        """)

        wait("return (window.__sources || []).some(s => String(s.url).includes('/events/combined') && s.readyState === 1)")

        js("""window.__emitFrame({ channel: 'lifecycle', cursor: 1, event: {
          event: 'lifecycle', type: 'agent:stream_delta', ephemeral: true,
          ephemeral_sequence: 1, agent: 'coordinator',
          data: { round: 1, invocation_id: 'inv-live', channel: 'content', delta: 'live partial' }
        }})""")
        wait("return document.querySelectorAll('.message.assistant.streaming').length === 1")
        wait("return document.querySelector('.message.assistant.streaming')?.textContent.includes('live partial')")

        # A round-level recovery attempt must remove the failed attempt's
        # transient card before the retry streams its own output.
        js("""window.__emitFrame({ channel: 'lifecycle', cursor: 2, event: {
          event: 'lifecycle', type: 'agent:retry', agent: 'coordinator',
          data: { round: 1, invocation_id: 'inv-live', attempt: 1, scope: 'round', recovery: true,
                  error: { type: 'LLMBackendError', message: 'temporary outage' } }
        }})""")
        wait("return document.querySelectorAll('.message.assistant.streaming').length === 0")

        js("""window.__emitFrame({ channel: 'lifecycle', cursor: 3, event: {
          event: 'lifecycle', type: 'agent:stream_delta', ephemeral: true,
          ephemeral_sequence: 2, agent: 'coordinator',
          data: { round: 1, invocation_id: 'inv-live', channel: 'content', delta: 'recovered partial' }
        }})""")
        wait("return document.querySelectorAll('.message.assistant.streaming').length === 1")
        wait("return document.querySelector('.message.assistant.streaming')?.textContent.includes('recovered partial')")

        termination_frame = """window.__emitFrame({ channel: 'lifecycle', cursor: 4, event: {
          event: 'lifecycle', type: 'agent:round_terminated', agent: 'coordinator',
          timestamp: 10.5,
          data: {
            invocation_id: 'inv-live', round: 1, round_id: 'inv-live:1',
            phase: 'model_generation', outcome: 'stopped', reason: 'force stopped',
            assistant_content: 'recovered partial final', reasoning_content: 'live thought',
            tool_arguments: '', context_timeline: 0,
            error: { type: 'RuntimeError', message: 'stream failed' },
            save_failed: true, save_error: { type: 'OSError', message: 'write failed' },
            tool_calls: [{ name: 'write_file', arguments: { path: 'live.txt' }, status: 'unconfirmed', call_id: 'live-call' }]
          }
        }})"""
        js(termination_frame)
        wait("return document.querySelectorAll('.terminated-round').length === 1 && document.querySelectorAll('.message.assistant.streaming').length === 0")
        assert js("""
          const card = document.querySelector('.terminated-round');
          const text = card.textContent;
          return card.dataset.roundId === 'inv-live:1'
            && text.includes('recovered partial final')
            && text.includes('live thought')
            && text.includes('结果未确认')
            && text.includes('stream failed')
            && text.includes('write failed')
            && !document.getElementById('chat').textContent.includes('[object Object]');
        """), js("return document.querySelector('.terminated-round')?.textContent")

        js(termination_frame)
        time.sleep(0.3)
        assert js("return document.querySelectorAll('.terminated-round').length === 1")

        # 3. A round-end history refresh from the aggregate view keeps a
        #    non-bottom reader anchored instead of jumping back to the top.
        wait("return (document.getElementById('chat')?.textContent || '').includes('live history answer 13')")
        wait("return document.getElementById('chat').scrollHeight > document.getElementById('chat').clientHeight + 200")
        js("""
          const chat = document.getElementById('chat');
          chat.scrollTop = 50;
          chat.dispatchEvent(new Event('scroll'));
        """)
        js("document.querySelector('#chat .message')?.setAttribute('data-scroll-regression', 'old')")
        emit_result = js("""
          try {
            window.__emitFrame({ channel: 'lifecycle', cursor: 100, event: {
              event: 'result', agent: 'coordinator', provider: 'fake', model: 'fake', usage: {}
            }});
            return 'ok';
          } catch (error) {
            return String(error && (error.stack || error));
          }
        """)
        assert emit_result == 'ok', emit_result
        wait("return !document.querySelector('[data-scroll-regression]') && document.getElementById('chat').textContent.includes('live history answer 13')")
        assert js("return Math.abs(document.getElementById('chat').scrollTop - 50) <= 2"), js("return document.getElementById('chat').scrollTop")

        errors = [
            item["message"]
            for item in command("/log", {"type": "browser"})
            if item["level"] == "SEVERE"
        ]
        assert not any("Uncaught" in error for error in errors), errors
        print(
            "PASS: terminated history card, readable error/save objects, partial tool status, "
            "round-recovery stream cleanup, live stream-card replacement, duplicate-frame suppression, "
            "and round-end scroll preservation."
        )
    finally:
        if sid:
            try:
                req(base + "/session/" + sid, method="DELETE")
            except Exception:
                pass
        driver.terminate()
        driver.wait(timeout=10)
        server.should_exit = True
        thread.join(timeout=10)
