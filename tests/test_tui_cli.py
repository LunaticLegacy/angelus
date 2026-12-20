"""CLI wiring tests for ``angelus tui``.

These tests never import Textual, httpx, the real FastAPI routes or bind a
socket.  The ``angelus.tui`` boundary, ``uvicorn`` and the reachability probe
are replaced with fakes, so the suite also passes where the optional ``tui``
extra is not installed.
"""

from __future__ import annotations

import importlib.util
import sys
import threading
import time
import tomllib
import types
from pathlib import Path

import pytest

from angelus import cli


class FakeCore:
    """Stand-in for ``AngelusCore`` that records ownership and shutdown."""

    def __init__(self, state_root: Path) -> None:
        self.state_root = state_root
        self.shutdown_calls = 0

    def shutdown(self) -> None:
        self.shutdown_calls += 1


class TuiBoundary:
    """Fake ``angelus.tui.client`` / ``angelus.tui.app`` installed in sys.modules."""

    def __init__(self) -> None:
        self.clients: list[object] = []
        self.runs: list[tuple[object, str | None]] = []
        self.run_kwargs: list[dict[str, object]] = []
        self.on_run: object = None
        self.run_error: BaseException | None = None
        self.exit_code = 0

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        boundary = self

        class FakeClient:
            def __init__(self, base_url: str) -> None:
                self.base_url = base_url
                self.closed = False
                boundary.clients.append(self)

            async def aclose(self) -> None:
                self.closed = True

        def fake_run_tui(
            client: object, *, session_id: str | None = None, **kwargs: object
        ) -> int:
            boundary.runs.append((client, session_id))
            boundary.run_kwargs.append(dict(kwargs))
            if boundary.on_run is not None:
                boundary.on_run(**kwargs)  # type: ignore[operator]
            if boundary.run_error is not None:
                raise boundary.run_error
            return boundary.exit_code

        client_module = types.ModuleType("angelus.tui.client")
        client_module.HttpBackendClient = FakeClient
        app_module = types.ModuleType("angelus.tui.app")
        app_module.run_tui = fake_run_tui
        monkeypatch.setitem(sys.modules, "angelus.tui.client", client_module)
        monkeypatch.setitem(sys.modules, "angelus.tui.app", app_module)


class FakeResponse:
    """Minimal ``urlopen`` response for probe tests."""

    def __init__(self, body: bytes, status: int = 200) -> None:
        self.status = status
        self._body = body

    def read(self, amount: int = -1) -> bytes:
        return self._body[:amount]

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class FakeOpener:
    """Records probe requests and replays one response or error."""

    def __init__(self, response: FakeResponse | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.requests: list[tuple[object, float | None]] = []

    def open(self, request: object, timeout: float | None = None) -> FakeResponse:
        self.requests.append((request, timeout))
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


class FakeConfig:
    """Stand-in for ``uvicorn.Config`` that never loads logging or sockets."""

    def __init__(self, app: object, *, host: str, port: int, log_level: str | None = None) -> None:
        self.app = app
        self.host = host
        self.port = port
        self.log_level = log_level


class FakeServer:
    """Stand-in for ``uvicorn.Server`` whose ``run`` blocks until shutdown."""

    def __init__(self, config: FakeConfig) -> None:
        self.config = config
        self._stop = threading.Event()
        self._should_exit = False
        self.thread: threading.Thread | None = None
        self.thread_name: str | None = None
        self.thread_daemon: bool | None = None
        self.signal_handler_installed = False

    @property
    def should_exit(self) -> bool:
        return self._should_exit

    @should_exit.setter
    def should_exit(self, value: bool) -> None:
        self._should_exit = value
        if value:
            self._stop.set()

    def install_signal_handlers(self) -> None:
        # Older Uvicorn releases call this from serve(); the CLI must replace
        # it before the daemon thread runs.
        self.signal_handler_installed = True

    def run(self) -> None:
        current = threading.current_thread()
        self.thread = current
        self.thread_name = current.name
        self.thread_daemon = current.daemon
        self._stop.wait(timeout=5.0)



@pytest.fixture
def tui(monkeypatch: pytest.MonkeyPatch) -> TuiBoundary:
    """Report Textual as installed and install the fake TUI boundary."""
    monkeypatch.setattr(cli, "_textual_available", lambda: True)
    boundary = TuiBoundary()
    boundary.install(monkeypatch)
    return boundary


@pytest.fixture
def forbid_core(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the test if anything constructs a local ``AngelusCore``."""

    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("AngelusCore must not be constructed on this path")

    monkeypatch.setattr(cli, "AngelusCore", fail)


# --- parser -----------------------------------------------------------------


def test_parser_tui_defaults() -> None:
    args = cli._parser().parse_args(["tui"])
    assert args.command == "tui"
    assert args.attach is None
    assert args.host == "127.0.0.1"
    assert args.port == 8765
    assert args.session is None


def test_parser_tui_options() -> None:
    args = cli._parser().parse_args(
        [
            "tui",
            "--attach",
            "http://127.0.0.1:9000",
            "--host",
            "0.0.0.0",
            "--port",
            "9001",
            "--session",
            "session-1",
        ]
    )
    assert args.attach == "http://127.0.0.1:9000"
    assert args.host == "0.0.0.0"
    assert args.port == 9001
    assert args.session == "session-1"


def test_parser_keeps_web_and_session_commands() -> None:
    web = cli._parser().parse_args(["web", "--host", "0.0.0.0", "--port", "9000"])
    assert (web.command, web.host, web.port) == ("web", "0.0.0.0", 9000)
    session = cli._parser().parse_args(["session", "list"])
    assert (session.command, session.session_command) == ("session", "list")


# --- attach path ------------------------------------------------------------


def test_attach_path_skips_core_and_forwards_url_and_session(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, forbid_core: None
) -> None:
    probes: list[tuple[str, float]] = []
    monkeypatch.setattr(
        cli,
        "_probe_version",
        lambda url, timeout: probes.append((url, timeout)) or True,
    )
    args = cli._parser().parse_args(
        ["tui", "--attach", "http://127.0.0.1:8765/", "--session", "session-7"]
    )

    assert cli._cmd_tui(args) == 0

    assert probes == [("http://127.0.0.1:8765", cli._ATTACH_PROBE_TIMEOUT)]
    assert [client.base_url for client in tui.clients] == ["http://127.0.0.1:8765"]
    assert tui.runs == [(tui.clients[0], "session-7")]
    # The Textual app owns the client once mounted and closes it on unmount.
    assert tui.clients[0].closed is False


def test_attach_path_unreachable_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, forbid_core: None
) -> None:
    monkeypatch.setattr(cli, "_probe_version", lambda url, timeout: False)
    args = cli._parser().parse_args(["tui", "--attach", "http://127.0.0.1:9999"])

    with pytest.raises(SystemExit) as excinfo:
        cli._cmd_tui(args)

    message = str(excinfo.value)
    assert "http://127.0.0.1:9999" in message
    assert "cannot reach Angelus" in message
    assert tui.clients == []
    assert tui.runs == []


@pytest.mark.parametrize(
    "value",
    ["127.0.0.1:8765", "ftp://127.0.0.1:8765", "http://", "", "   "],
)
def test_attach_rejects_invalid_urls(
    value: str, tui: TuiBoundary, forbid_core: None
) -> None:
    args = cli._parser().parse_args(["tui", "--attach", value])

    with pytest.raises(SystemExit) as excinfo:
        cli._cmd_tui(args)

    assert "invalid --attach URL" in str(excinfo.value)
    assert tui.clients == []


def test_missing_textual_reports_install_hint(
    monkeypatch: pytest.MonkeyPatch, forbid_core: None
) -> None:
    boundary = TuiBoundary()
    boundary.install(monkeypatch)
    real_find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *args, **kwargs: None
        if name == "textual"
        else real_find_spec(name, *args, **kwargs),
    )
    probes: list[str] = []
    monkeypatch.setattr(
        cli, "_probe_version", lambda url, timeout: probes.append(url) or True
    )
    args = cli._parser().parse_args(["tui", "--attach", "http://127.0.0.1:8765"])

    with pytest.raises(SystemExit) as excinfo:
        cli._cmd_tui(args)

    assert 'pip install "angelus[tui]"' in str(excinfo.value)
    assert probes == []
    assert boundary.clients == []


def test_local_probe_attaches_to_running_host_without_core(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, forbid_core: None
) -> None:
    probes: list[tuple[str, float]] = []
    monkeypatch.setattr(
        cli,
        "_probe_version",
        lambda url, timeout: probes.append((url, timeout)) or True,
    )
    args = cli._parser().parse_args(["tui", "--host", "127.0.0.1", "--port", "8790"])

    assert cli._cmd_tui(args) == 0

    assert probes == [("http://127.0.0.1:8790", cli._LOCAL_PROBE_TIMEOUT)]
    assert [client.base_url for client in tui.clients] == ["http://127.0.0.1:8790"]
    assert tui.runs == [(tui.clients[0], None)]


def test_run_tui_failure_closes_unowned_client(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, forbid_core: None
) -> None:
    monkeypatch.setattr(cli, "_probe_version", lambda url, timeout: True)
    tui.run_error = RuntimeError("boom")
    args = cli._parser().parse_args(["tui", "--attach", "http://127.0.0.1:8765"])

    with pytest.raises(RuntimeError, match="boom"):
        cli._cmd_tui(args)

    assert len(tui.clients) == 1
    assert tui.clients[0].closed is True


# --- embedded server path ---------------------------------------------------


def test_embedded_path_starts_server_thread_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, tmp_path: Path
) -> None:
    import uvicorn

    include_calls: list[tuple[object, object]] = []
    api_module = types.ModuleType("angelus.api")
    api_module.include_api_routes = lambda app, core: include_calls.append((app, core))
    monkeypatch.setitem(sys.modules, "angelus.api", api_module)

    configs: list[FakeConfig] = []
    servers: list[FakeServer] = []

    class RecordingConfig(FakeConfig):
        def __init__(self, app: object, **kwargs: object) -> None:
            super().__init__(app, **kwargs)  # type: ignore[arg-type]
            configs.append(self)

    class RecordingServer(FakeServer):
        def __init__(self, config: FakeConfig) -> None:
            super().__init__(config)
            servers.append(self)

    server_started = threading.Event()

    class ObservingServer(RecordingServer):
        def run(self) -> None:
            server_started.set()
            super().run()

    monkeypatch.setattr(uvicorn, "Config", RecordingConfig)
    monkeypatch.setattr(uvicorn, "Server", ObservingServer)

    cores: list[FakeCore] = []

    def fake_core(state_root: Path) -> FakeCore:
        core = FakeCore(state_root)
        cores.append(core)
        return core

    monkeypatch.setattr(cli, "AngelusCore", fake_core)

    probes: list[str] = []

    def fake_probe(url: str, timeout: float) -> bool:
        probes.append(url)
        return False

    monkeypatch.setattr(cli, "_probe_version", fake_probe)

    # The TUI must open before the daemon host finishes serving.  Wait here
    # until the server thread has entered ``run`` so the test proves that
    # ordering rather than merely relying on thread timing.
    entered_kwargs: list[dict[str, object]] = []

    def assert_host_started_in_background(**kwargs: object) -> None:
        assert server_started.wait(timeout=2.0), "embedded host never started"
        assert servers[0].thread is not None and servers[0].thread.is_alive()
        assert kwargs["startup_hint"] == cli._STARTING_HOST_HINT
        assert kwargs["startup_timeout"] == cli._READY_TIMEOUT
        assert kwargs["host_error"]() is None  # type: ignore[index]
        entered_kwargs.append(kwargs)

    tui.on_run = assert_host_started_in_background

    args = cli._parser().parse_args(
        [
            "--state-dir",
            str(tmp_path / "state"),
            "tui",
            "--port",
            "8799",
            "--session",
            "session-3",
        ]
    )

    assert cli._cmd_tui(args) == 0

    assert probes == ["http://127.0.0.1:8799"]
    assert len(cores) == 1
    core = cores[0]
    assert core.state_root == tmp_path / "state"
    assert core.shutdown_calls == 1

    assert len(include_calls) == 1
    app, included_core = include_calls[0]
    assert included_core is core
    assert app.title == "Angelus"

    assert len(configs) == 1
    config = configs[0]
    assert config.app is app
    assert config.host == "127.0.0.1"
    assert config.port == 8799
    assert config.log_level == "warning"

    assert len(servers) == 1
    server = servers[0]
    assert server.config is config
    assert server.thread_name == "angelus-tui-web"
    assert server.thread_daemon is True
    assert server.signal_handler_installed is False
    assert server.should_exit is True
    assert server.thread is not None and not server.thread.is_alive()

    assert [client.base_url for client in tui.clients] == ["http://127.0.0.1:8799"]
    assert tui.runs == [(tui.clients[0], "session-3")]
    assert len(entered_kwargs) == 1
    assert tui.run_kwargs[0]["startup_hint"] == cli._STARTING_HOST_HINT
    assert tui.run_kwargs[0]["startup_timeout"] == cli._READY_TIMEOUT


def test_embedded_host_reports_fatal_error_and_still_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tui: TuiBoundary, tmp_path: Path
) -> None:
    import uvicorn

    api_module = types.ModuleType("angelus.api")
    api_module.include_api_routes = lambda app, core: None
    monkeypatch.setitem(sys.modules, "angelus.api", api_module)

    class FailingServer(FakeServer):
        def run(self) -> None:
            raise OSError("address already in use")

    monkeypatch.setattr(uvicorn, "Config", FakeConfig)
    monkeypatch.setattr(uvicorn, "Server", FailingServer)
    monkeypatch.setattr(cli, "_probe_version", lambda url, timeout: False)

    cores: list[FakeCore] = []

    def fake_core(state_root: Path) -> FakeCore:
        core = FakeCore(state_root)
        cores.append(core)
        return core

    monkeypatch.setattr(cli, "AngelusCore", fake_core)

    args = cli._parser().parse_args(["--state-dir", str(tmp_path), "tui", "--port", "8798"])

    def assert_error_visible(**kwargs: object) -> None:
        host_error = kwargs["host_error"]
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if host_error() is not None:  # type: ignore[operator]
                break
            time.sleep(0.01)
        assert host_error() == "address already in use"  # type: ignore[operator]
        assert cores[0].shutdown_calls == 1

    tui.on_run = assert_error_visible

    assert cli._cmd_tui(args) == 0
    assert cores[0].shutdown_calls == 1
    assert tui.clients != []


# --- probe and URL helpers --------------------------------------------------


def test_probe_version_accepts_angelus_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FakeOpener(FakeResponse(b'{"angelus_version": "0.7.0"}'))
    monkeypatch.setattr(cli, "_PROBE_OPENER", opener)

    assert cli._probe_version("http://127.0.0.1:8765", 0.5) is True

    request, timeout = opener.requests[0]
    assert request.full_url == "http://127.0.0.1:8765/api/version"
    assert timeout == 0.5


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (FakeResponse(b'{"detail": "Not Found"}', status=404), None),
        (FakeResponse(b"<html>not json</html>"), None),
        (FakeResponse(b'{"unrelated": true}'), None),
        (None, OSError("connection refused")),
    ],
)
def test_probe_version_rejects_non_angelus_answers(
    monkeypatch: pytest.MonkeyPatch,
    response: FakeResponse | None,
    error: Exception | None,
) -> None:
    monkeypatch.setattr(cli, "_PROBE_OPENER", FakeOpener(response=response, error=error))
    assert cli._probe_version("http://127.0.0.1:8765", 0.5) is False


def test_local_base_url_maps_wildcard_bind_hosts_to_loopback() -> None:
    assert cli._local_base_url("127.0.0.1", 8765) == "http://127.0.0.1:8765"
    assert cli._local_base_url("0.0.0.0", 8765) == "http://127.0.0.1:8765"
    assert cli._local_base_url("::", 8765) == "http://127.0.0.1:8765"
    assert cli._local_base_url("::1", 8765) == "http://[::1]:8765"


# --- main dispatch and packaging -------------------------------------------


def test_main_dispatches_tui_without_constructing_core(
    monkeypatch: pytest.MonkeyPatch, forbid_core: None
) -> None:
    seen: list[object] = []
    monkeypatch.setattr(cli, "_cmd_tui", lambda args: seen.append(args) or 5)

    assert cli.main(["tui", "--session", "session-9"]) == 5

    args = seen[0]
    assert args.command == "tui"
    assert args.session == "session-9"


def test_main_still_constructs_core_for_web(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cores: list[FakeCore] = []

    def fake_core(state_root: Path) -> FakeCore:
        core = FakeCore(state_root)
        cores.append(core)
        return core

    monkeypatch.setattr(cli, "AngelusCore", fake_core)
    seen: list[tuple[object, object]] = []

    def fake_web(args: object, core: object) -> None:
        seen.append((args, core))
        raise SystemExit(0)

    monkeypatch.setattr(cli, "_cmd_web", fake_web)

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--state-dir", str(tmp_path / "state"), "web", "--port", "9001"])

    assert excinfo.value.code == 0
    args, core = seen[0]
    assert args.port == 9001
    assert core is cores[0]
    assert cores[0].state_root == tmp_path / "state"


def test_pyproject_declares_tui_extra_and_css_package_data() -> None:
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as handle:
        data = tomllib.load(handle)

    extra = data["project"]["optional-dependencies"]["tui"]
    assert any(item.startswith("textual>=") for item in extra)
    assert any(item.startswith("httpx>=") for item in extra)
    # Textual stays optional: core dependencies must not require it.
    assert not any("textual" in item for item in data["project"]["dependencies"])
    assert data["tool"]["setuptools"]["package-data"]["angelus.tui"] == ["*.tcss"]
